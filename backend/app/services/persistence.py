from datetime import datetime
import hashlib
import logging
import re
import uuid
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Clarification, Project, ProjectAnalysis, ProjectDecision, Requirement
from app.models.requirement_dependency import RequirementDependency
from app.services.clarification_resolution import (
    OPEN_CLARIFICATION_STATUSES, close_resolved_duplicates, equivalent, mentions_scope,
    reconcile_clarifications, scope_exclusions,
)

logger = logging.getLogger(__name__)


def require_project(db: Session, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


def save(db: Session, obj):
    try:
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Conflicting or invalid relationship") from exc
    except Exception:
        db.rollback()
        raise


def _next_requirement_code(db: Session, project_id: int, kind: str) -> str:
    prefix = kind + "-"
    numbers = []
    for (code,) in db.query(Requirement.requirement_code).filter_by(project_id=project_id).all():
        if code and code.startswith(prefix):
            try:
                numbers.append(int(code[len(prefix):]))
            except ValueError:
                continue
    return f"{kind}-{max(numbers, default=0) + 1:03d}"


def create_user_requirement(db: Session, project_id: int, values: dict, *,
                            commit: bool = True, origin: str = "user_text") -> Requirement:
    kind = values.pop("requirement_kind", None)
    if kind is None:
        kind = {
            "functional": "FR",
            "non_functional": "NFR",
            "security": "NFR",
            "infrastructure": "NFR",
            "business": "BR",
        }.get(values.get("category"), "REQ")
    row = Requirement(
        project_id=project_id,
        requirement_code=f"{kind}-T{uuid.uuid4().hex[:10].upper()}",
        requirement_kind=kind,
        status="identified",
        origin=origin,
        **values,
    )
    try:
        db.query(Project).filter_by(id=project_id).with_for_update().first()
        existing = db.query(Requirement).filter_by(project_id=project_id).order_by(Requirement.id).with_for_update().all()
        match = _find_existing_requirement(existing, SimpleNamespace(requirement_id=None, **values))
        if match is not None:
            if not commit:
                if (match.confirmation_note and match.confirmation_note.startswith("Confirmed in intake version ")
                        and match.description == match.source_text and not match.acceptance_criteria):
                    match.confirmation_note = values["confirmation_note"]
                return match
            if not equivalent(match.description, values["description"]):
                match.description = values["description"]
            match.origin = "user_text"
            return save(db, match)
        db.add(row)
        db.flush()
        row.requirement_code = _next_requirement_code(db, project_id, kind)
        if commit:
            db.commit()
            db.refresh(row)
        else:
            db.flush()
        return row
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Conflicting or invalid requirement") from exc
    except Exception:
        db.rollback()
        raise


def answer_clarification(db: Session, item: Clarification, answer: str, *, actor_id=None):
    db.query(Project).filter_by(id=item.project_id).with_for_update().first()
    db.refresh(item, with_for_update=True)
    if item.status not in OPEN_CLARIFICATION_STATUSES:
        raise HTTPException(status_code=409, detail="Clarification is already resolved")
    item.answer = answer
    item.status = "answered"
    item.answered_at = datetime.utcnow()
    requirement = db.get(Requirement, item.requirement_id) if item.requirement_id is not None else None
    if requirement is not None and requirement.project_id == item.project_id and requirement.status != "superseded":
        note = f"Clarification #{item.id}: {item.question}\nAnswer: {answer}"
        requirement.confirmation_note = "\n\n".join(filter(None, [requirement.confirmation_note, note]))
        requirement.origin = "confirmed_after_clarification"
    project = db.get(Project, item.project_id)
    rows = db.query(Clarification).filter_by(project_id=item.project_id).order_by(
        Clarification.id
    ).with_for_update().all()
    examination_text = project.description
    if project.intake_revision is not None:
        from app.intelligence.intake import confirmed_context
        from app.services.intake import confirmed_intake
        baseline = confirmed_intake(db, project, required=False)
        examination_text = "\n".join(
            value for values in confirmed_context(baseline)["fields"].values() for value in values
        ) if baseline else ""
    close_resolved_duplicates(rows, scope_exclusions(examination_text), examination_text)
    refresh_analysis_clarifications(db, item.project_id, rows=rows, project=project)
    from app.services.audit import record_event
    record_event(db, action="requirements.clarification_answered", entity_type="clarification", entity_id=item.id,
                 project_id=item.project_id, actor_type="user", actor_id=actor_id, category="requirements",
                 metadata={"requirement_id": item.requirement_id})
    return save(db, item)


def refresh_analysis_clarifications(db: Session, project_id: int, *, rows=None, project=None):
    """Synchronize saved clarification states and readiness into the latest analysis."""
    from pydantic import ValidationError
    from app.schemas.llm import UnifiedAnalysis

    latest = db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(
        ProjectAnalysis.analysis_version.desc()
    ).first()
    raw = latest.analysis_result if latest else None
    if not (
        latest and latest.analysis_status in {"draft", "updated_draft", "completed", "pending_review"}
        and isinstance(raw, dict) and "specification" in raw
    ):
        return
    if "engineering" in raw:
        return
    try:
        analysis = UnifiedAnalysis.model_validate(raw)
    except ValidationError:
        return  # Legacy drafts can be refreshed through the normal analysis endpoint.
    project = project or db.get(Project, project_id)
    rows = rows if rows is not None else db.query(Clarification).filter_by(
        project_id=project_id
    ).order_by(Clarification.id).all()
    requirements = list(analysis.requirements)
    for requirement_id in {row.requirement_id for row in rows if row.status == "answered" and row.requirement_id}:
        requirement = db.get(Requirement, requirement_id)
        if requirement is None or requirement.project_id != project_id:
            continue
        requirements = [
            value.model_copy(update={
                "confirmation_note": requirement.confirmation_note, "origin": requirement.origin,
            }) if value.requirement_id == requirement.requirement_code else value
            for value in requirements
        ]
    if requirements != analysis.requirements:
        analysis = analysis.model_copy(update={
            "requirements": requirements,
            "specification": analysis.specification.model_copy(update={
                "requirements": requirements,
                "non_functional_requirements": [value for value in requirements if value.requirement_kind == "NFR"],
            }),
        })
    refreshed = reconcile_clarifications(analysis, rows, evidence=project.description if project else "")
    latest.analysis_result = {**raw, **refreshed.model_dump(mode="json")}


def add_dependency(db: Session, requirement_id: int, depends_on_id: int, dependency_type: str, *, commit=True):
    if requirement_id == depends_on_id:
        raise HTTPException(status_code=422, detail="A requirement cannot depend on itself")
    left, right = db.get(Requirement, requirement_id), db.get(Requirement, depends_on_id)
    if left is None or right is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    if left.project_id != right.project_id:
        raise HTTPException(status_code=422, detail="Dependencies must belong to the same project")
    from app.services.requirements_engineering import dependency_path, lock_project, project_dependencies
    lock_project(db, left.project_id)
    db.refresh(left, with_for_update=True)
    db.refresh(right, with_for_update=True)
    if left.status == "superseded" or right.status == "superseded":
        raise HTTPException(409, "Dependencies require active requirements")
    graph = {}
    for edge in project_dependencies(db, left.project_id):
        if edge.requirement_id == left.id and edge.depends_on_requirement_id == right.id:
            if commit:
                db.commit()
            return edge
        graph.setdefault(edge.requirement_id, []).append(edge.depends_on_requirement_id)
    if dependency_path(right.id, left.id, graph):
        raise HTTPException(409, {"blockers": ["This dependency would create a circular requirement dependency."]})
    edge = RequirementDependency(
        requirement_id=requirement_id,
        depends_on_requirement_id=depends_on_id,
        dependency_type=dependency_type,
    )
    if commit:
        return save(db, edge)
    db.add(edge)
    db.flush()
    return edge


def _normalized(value: str | None) -> str:
    return " ".join((value or "").casefold().split())


def _find_existing_requirement(existing: list[Requirement], item) -> Requirement | None:
    from app.services.requirements_engineering import duplicate_requirement
    if item.requirement_id:
        for row in existing:
            if row.requirement_code.casefold() == item.requirement_id.casefold():
                return row
    for row in existing:
        if row.status != "superseded" and (
            duplicate_requirement(row.description, item.description)
        ):
            return row
    return None


def _criteria_dicts(item):
    return [criterion.model_dump(mode="json") for criterion in item.acceptance_criteria]


def _merge_criteria(existing: list, incoming: list) -> list:
    result = list(existing or [])
    known = {
        (_normalized(item.get("description")), _normalized(item.get("basis")))
        for item in result if isinstance(item, dict)
    }
    for item in incoming:
        key = (_normalized(item.get("description")), _normalized(item.get("basis")))
        if key not in known:
            result.append(item)
            known.add(key)
    return result


def persist_project_analysis(
    db: Session,
    project: Project,
    analysis,
    model_name: str,
    model_provider: str = "ollama",
    *,
    analysis_status: str = "draft",
    supersedes_analysis_id: int | None = None,
    replace_requirements: bool = False,
    deferred_requirement_keys: set[str] | None = None,
    analysis_metadata: dict | None = None,
    pending_decisions: list[dict] | None = None,
    commit: bool = True,
    discovery: bool = False,
    original_input: str | None = None,
) -> ProjectAnalysis:
    """Persist a version snapshot and confirmed requirement records atomically."""
    from app.schemas.llm import AnalyzedRequirement, UnifiedAnalysis

    result = analysis if isinstance(analysis, UnifiedAnalysis) else UnifiedAnalysis.model_validate(analysis)
    try:
        db.query(Project).filter_by(id=project.id).with_for_update().first()
        existing = db.query(Requirement).filter_by(project_id=project.id).order_by(Requirement.id).with_for_update().all()
        previous = db.query(ProjectAnalysis).filter_by(project_id=project.id).order_by(
            ProjectAnalysis.analysis_version.desc()
        ).with_for_update().first()
        previous_data = previous.analysis_result if previous and isinstance(previous.analysis_result, dict) else {}
        saved_rejections = previous_data.get("rejected_suggestions")
        rejected = dict(saved_rejections) if isinstance(saved_rejections, dict) else {}
        saved_decisions = previous_data.get("review_decisions")
        previous_decisions = saved_decisions if isinstance(saved_decisions, dict) else {}
        previous_suggestions = [
            suggestion for field in ("recommendations", "inferred_requirements")
            for suggestion in (previous_data.get(field) if isinstance(previous_data.get(field), list) else [])
        ]
        for suggestion in previous_suggestions:
            if not isinstance(suggestion, dict):
                continue
            suggestion_id = suggestion.get("suggestion_id")
            title = suggestion.get("title")
            if isinstance(suggestion_id, str) and isinstance(title, str) and result.review_decisions.get(suggestion_id) == "rejected":
                rejected[suggestion_id] = title
        for suggestion_id, decision in result.review_decisions.items():
            if decision == "accepted":
                rejected.pop(suggestion_id, None)

        engineering = (analysis_metadata or {}).get("engineering")
        baseline_version = (analysis_metadata or {}).get("intake_version")
        excluded = scope_exclusions(project.description)
        if project.intake_revision is not None:
            from app.intelligence.intake import OUT_OF_SCOPE_PREFIX, field_text
            from app.services.intake import require_current_intake_version
            baseline = require_current_intake_version(db, project, baseline_version)
            excluded = [
                scope[len(OUT_OF_SCOPE_PREFIX):] for scope in field_text(baseline, "scope", authoritative=True)
                if scope.startswith(OUT_OF_SCOPE_PREFIX)
            ]
        rejected_topics = [
            re.sub(r"^(?:add|introduce|enable|implement|support|provide)\s+", "", title, flags=re.IGNORECASE)
            for title in rejected.values() if isinstance(title, str)
        ]
        if discovery:
            def allowed_suggestion(item):
                return item.suggestion_id not in rejected and not mentions_scope(item.title, [*excluded, *rejected_topics])

            inferred = [item for item in result.inferred_requirements if allowed_suggestion(item)]
            recommendations = [item for item in result.recommendations if allowed_suggestion(item)]
            result = result.model_copy(update={
                "inferred_requirements": inferred, "recommendations": recommendations,
                "review_decisions": {**previous_decisions, **result.review_decisions},
                "specification": result.specification.model_copy(update={
                    "inferred_requirements": inferred, "recommendations": recommendations,
                }),
            })
        requirements_by_title: dict[str, Requirement] = {}
        active_codes: set[str] = set()
        saved_requirements = []

        for item in result.requirements:
            row = _find_existing_requirement(existing, item)
            if engineering is not None and row is not None:
                active_codes.add(row.requirement_code)
                requirements_by_title[_normalized(item.title)] = row
                saved_requirements.append(item.model_copy(update={"requirement_id": row.requirement_code}))
                continue
            if discovery and row is None and item.origin not in {"user_text", "confirmed_after_clarification"} and (
                mentions_scope(item.title, excluded) or mentions_scope(item.title, rejected_topics)
            ):
                continue
            if row is not None and row.requirement_code in active_codes:
                continue
            deferred_keys = {key.casefold() for key in (deferred_requirement_keys or set())}
            is_deferred = _normalized(item.title) in deferred_keys or (
                row is not None and row.requirement_code.casefold() in deferred_keys
            )
            if is_deferred:
                if row is not None:
                    active_codes.add(row.requirement_code)
                    requirements_by_title[_normalized(item.title)] = row
                saved_requirements.append(item.model_copy(update={
                    "requirement_id": row.requirement_code if row is not None else item.requirement_id,
                }))
                continue
            # Model refreshes cannot overwrite a reviewer's confirmed requirement.
            # Explicit review changes arrive with confirmed_after_clarification origin.
            if (discovery and row is not None
                    and row.origin in {"user_text", "confirmed_after_clarification"}
                    and not replace_requirements):
                item = AnalyzedRequirement.model_validate({
                    **item.model_dump(),
                    "title": row.title, "description": row.description,
                    "category": row.category, "priority": row.priority,
                    "requirement_kind": row.requirement_kind,
                    "acceptance_criteria": row.acceptance_criteria or [],
                    "source_text": row.source_text, "origin": row.origin,
                    "confirmation_note": row.confirmation_note,
                })
            incoming_criteria = _criteria_dicts(item)
            if row is None:
                code_kind = item.requirement_kind or "REQ"
                row = Requirement(
                    project_id=project.id,
                    title=item.title,
                    description=item.description,
                    category=item.category,
                    priority=item.priority,
                    confidence=item.confidence,
                    source_text=item.source_text,
                    origin=item.origin,
                    confirmation_note=item.confirmation_note,
                    requirement_code=f"{code_kind}-T{uuid.uuid4().hex[:10].upper()}",
                    requirement_kind=code_kind,
                    acceptance_criteria=incoming_criteria,
                    status="identified" if item.origin != "unknown" else "needs_review",
                )
                db.add(row)
                db.flush()
                row.requirement_code = _next_requirement_code(db, project.id, code_kind)
                existing.append(row)
            else:
                row.title = item.title
                row.description = item.description
                row.category = item.category
                row.priority = item.priority
                row.confidence = item.confidence if item.confidence is not None else row.confidence
                row.source_text = item.source_text or row.source_text
                # A stored user statement or reviewer confirmation remains the
                # stronger source if a later model run paraphrases it.
                if item.origin == "confirmed_after_clarification" or row.origin not in {
                    "user_text", "confirmed_after_clarification"
                }:
                    row.origin = item.origin
                row.confirmation_note = item.confirmation_note or row.confirmation_note
                row.requirement_kind = item.requirement_kind
                row.acceptance_criteria = (
                    incoming_criteria if replace_requirements
                    else _merge_criteria(row.acceptance_criteria, incoming_criteria)
                )
                row.status = "identified" if item.origin != "unknown" else "needs_review"

            active_codes.add(row.requirement_code)
            requirements_by_title[_normalized(item.title)] = row
            saved_requirements.append(item.model_copy(update={"requirement_id": row.requirement_code}))

        if discovery:
            # A model omission is not a user decision to remove a requirement.
            for row in existing:
                if row.status == "superseded" or row.requirement_code in active_codes:
                    continue
                saved_requirements.append(AnalyzedRequirement(
                    requirement_id=row.requirement_code, title=row.title, description=row.description,
                    category=row.category, priority=row.priority, requirement_kind=row.requirement_kind,
                    acceptance_criteria=row.acceptance_criteria or [], source_text=row.source_text,
                    origin=row.origin, confirmation_note=row.confirmation_note, confidence=row.confidence,
                ))

        if replace_requirements:
            for row in existing:
                if row.requirement_code not in active_codes:
                    row.status = "superseded"

        nested_spec = result.specification.model_copy(update={
            "requirements": saved_requirements,
            "inferred_requirements": result.inferred_requirements,
            "recommendations": result.recommendations,
            "non_functional_requirements": [
                item for item in saved_requirements if item.requirement_kind == "NFR"
            ],
        })
        result = result.model_copy(update={
            "requirements": saved_requirements,
            "total_requirements": len(saved_requirements),
            "specification": nested_spec,
        })

        db.flush()
        existing_questions = db.query(Clarification).filter_by(project_id=project.id).order_by(
            Clarification.id
        ).with_for_update().all()
        evidence = "\n".join([
            project.description if baseline_version is None else "",
            *(item.description for item in saved_requirements if item.origin in {
                "user_text", "llm_explicit", "confirmed_after_clarification",
            }),
            *(row.answer for row in existing_questions if row.status == "answered" and row.answer),
        ])
        if engineering is None:
            close_resolved_duplicates(
                existing_questions, [*excluded, *rejected_topics], evidence,
                conflict_questions=[issue.clarification_question for issue in result.contradictions
                                    if issue.clarification_question],
            )
            result = reconcile_clarifications(
                result, existing_questions, excluded=[*excluded, *rejected_topics], evidence=evidence,
            )
        for question in result.prioritized_questions:
            if any(equivalent(question.question, row.question) for row in existing_questions):
                continue
            titles = [
                title for issue in [*result.ambiguities, *result.contradictions]
                if issue.clarification_question and equivalent(issue.clarification_question, question.question)
                for title in issue.related_requirement_titles
            ]
            linked = {requirements_by_title[_normalized(title)].id for title in titles
                      if _normalized(title) in requirements_by_title}
            db.add(Clarification(
                project_id=project.id, question=question.question, category=question.category,
                requirement_id=next(iter(linked)) if len(linked) == 1 else None, status="unanswered",
            ))

        existing_pairs = {
            (item.requirement_id, item.depends_on_requirement_id)
            for item in db.query(RequirementDependency)
            .join(Requirement, Requirement.id == RequirementDependency.requirement_id)
            .filter(Requirement.project_id == project.id).all()
        }
        from app.services.requirements_engineering import dependency_path
        dependency_graph = {}
        for first_id, second_id in existing_pairs:
            dependency_graph.setdefault(first_id, []).append(second_id)
        saved_dependencies = []
        for dependency in result.dependencies:
            source = requirements_by_title.get(_normalized(dependency.requirement_title))
            target = requirements_by_title.get(_normalized(dependency.depends_on_title))
            if source is not None and target is not None:
                seed = f"{source.requirement_code}->{target.requirement_code}"
                dependency = dependency.model_copy(update={
                    "dependency_id": f"DEP-{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:12].upper()}"
                })
            saved_dependencies.append(dependency)

            if (
                dependency.origin in {"user_text", "llm_explicit", "confirmed_after_clarification"}
                and source is not None and target is not None and source.id != target.id
            ):
                pair = (source.id, target.id)
                if pair not in existing_pairs:
                    if dependency_path(target.id, source.id, dependency_graph):
                        saved_dependencies[-1] = dependency.model_copy(update={"origin": "unknown"})
                        continue
                    db.add(RequirementDependency(
                        requirement_id=source.id,
                        depends_on_requirement_id=target.id,
                    ))
                    existing_pairs.add(pair)
                    dependency_graph.setdefault(source.id, []).append(target.id)

        result = result.model_copy(update={
            "dependencies": saved_dependencies,
            "specification": result.specification.model_copy(update={"dependencies": saved_dependencies}),
        })

        version = (db.query(func.max(ProjectAnalysis.analysis_version))
                   .filter(ProjectAnalysis.project_id == project.id).scalar() or 0) + 1
        history_result = result.model_dump(mode="json")
        if rejected:
            history_result["rejected_suggestions"] = rejected
        if analysis_metadata:
            history_result.update(analysis_metadata)
        history = ProjectAnalysis(
            project_id=project.id,
            analysis_version=version,
            model_provider=model_provider,
            model_name=model_name,
            analysis_status=analysis_status,
            original_input=original_input if original_input is not None else project.description,
            analysis_result=history_result,
            supersedes_analysis_id=supersedes_analysis_id,
        )
        db.add(history)
        db.flush()
        for decision in pending_decisions or []:
            db.add(ProjectDecision(
                project_id=project.id,
                analysis_id=history.id,
                decision_type=decision["decision_type"],
                description=decision["description"],
                reason=decision.get("reason"),
                decision_source=decision.get("decision_source", "ai_recommendation"),
                approval_status="pending",
                impact=decision.get("impact"),
                related_requirement_codes=decision.get("related_requirement_codes", []),
                change_payload=decision.get("change_payload"),
            ))
        db.flush()
        from app.services.knowledge import record_analysis_evidence
        record_analysis_evidence(db, history)
        from app.services.observability import link_analysis_executions
        link_analysis_executions(db, project.id, history.id)
        if commit:
            db.commit()
            db.refresh(history)
        else:
            # A durable job commits the analysis rows and terminal job state
            # together so cancellation cannot leave a published partial result.
            db.flush()
        return history
    except (IntegrityError, SQLAlchemyError) as exc:
        db.rollback()
        logger.error("Database persistence failed for project analysis (%s)", type(exc).__name__)
        raise RuntimeError("Unable to persist project analysis") from exc
    except Exception:
        db.rollback()
        raise
