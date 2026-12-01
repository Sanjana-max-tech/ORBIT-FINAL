from app.llm.provider import analysis_identity
from app.llm.policy import get_policy
import hashlib
import json
import logging
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.llm.gemini_client import GeminiError
from app.database.session import get_db
from app.intelligence.requirement_analyzer import requirement_analyzer
from app.llm.ollama_client import (
    OllamaInvalidResponse,
    OllamaModelNotFound,
    OllamaRequestTimeout,
    OllamaResourceError,
    OllamaUnavailable,
)
from app.models import Clarification, Project, ProjectAnalysis, ProjectDecision, Requirement
from app.schemas.llm import (
    AnalysisRunResponse,
    AnalyzeProjectRequest,
    AnalyzedRequirement,
    ProjectIntakeRequest,
    PrioritizedClarificationQuestion,
    ProjectOverview,
    SpecificationRejectionRequest,
    SpecificationReviewRequest,
    SpecificationReviewAction,
    SpecificationRejectRequest,
    SpecificationVersionOut,
    TechnicalConstraint,
    UnifiedAnalysis,
)
from app.schemas.persistence import AnalysisCreate, AnalysisOut
from app.services.persistence import persist_project_analysis, require_project, save
from app.services.intake import analysis_intake_version, confirmed_intake, project_requirements_input, require_current_intake_version
from app.services.business_reports import approved_report, requirements_report_context
from app.services.audit import record_event
from app.services.requirements_engineering import check_specification, generate_managed_analysis, lock_project, require_human
from app.intelligence.intake import confirmed_context
from app.services.clarification_resolution import OPEN_CLARIFICATION_STATUSES, reconcile_clarifications
from app.services.jobs import ensure_job_can_publish
from app.services.job_context import (
    JobCancellationRequested,
    JobExecutionNoLongerOwned,
    current_job_context,
)

router = APIRouter(tags=["Project Analysis"])
logger = logging.getLogger(__name__)


def _as_run_response(history: ProjectAnalysis) -> AnalysisRunResponse:
    return AnalysisRunResponse.model_validate({
        **(history.analysis_result or {}),
        "analysis_id": history.id,
        "analysis_version": history.analysis_version,
        "intake_version": analysis_intake_version(history),
        "intelligence_report_version": (history.analysis_result or {}).get("intelligence_report_version"),
    })


def _normalize_legacy_result(analysis: UnifiedAnalysis) -> UnifiedAnalysis:
    """Lift pre-specification analysis fields into the current editable shape."""
    overview = analysis.specification.project_overview
    if not overview.project_objective and analysis.objectives:
        overview = overview.model_copy(update={
            "project_objective": "; ".join(analysis.objectives),
            "business_objectives": analysis.objectives,
        })
    elif not overview.business_objectives and analysis.objectives:
        overview = overview.model_copy(update={"business_objectives": analysis.objectives})
    technical = analysis.specification.technical_specification
    technical_updates = {}
    for name, values in (
        ("integrations", analysis.external_integrations),
        ("security_privacy", analysis.security_requirements),
        ("infrastructure", analysis.infrastructure_requirements),
    ):
        if not getattr(technical, name) and values:
            technical_updates[name] = [
                TechnicalConstraint(description=value, origin="recommendation")
                for value in values
            ]
    if technical_updates:
        technical = technical.model_copy(update=technical_updates)
    specification = analysis.specification.model_copy(update={
        "project_overview": overview,
        "technical_specification": technical,
        "requirements": analysis.requirements,
        "non_functional_requirements": [
            item for item in analysis.requirements if item.requirement_kind == "NFR"
        ],
        "dependencies": analysis.dependencies,
        "risks": analysis.potential_risks,
        "missing_information": analysis.missing_information,
        "open_questions": analysis.clarification_questions,
        "critical_missing_information": analysis.critical_missing_information,
        "ambiguities": analysis.ambiguities,
        "contradictions": analysis.contradictions,
    })
    return analysis.model_copy(update={"specification": specification})


def _unified_result(history: ProjectAnalysis) -> UnifiedAnalysis | None:
    try:
        analysis = UnifiedAnalysis.model_validate(history.analysis_result)
        raw = history.analysis_result if isinstance(history.analysis_result, dict) else {}
        return _normalize_legacy_result(analysis) if not isinstance(raw.get("specification"), dict) else analysis
    except (ValidationError, TypeError, ValueError):
        return None


def _question_key(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _brief_context_items(values, limit: int = 6) -> list[dict | str]:
    """Keep context useful to the next model turn without replaying snapshots."""
    result = []
    for item in values if isinstance(values, list) else []:
        if isinstance(item, str):
            if item.strip():
                result.append(item.strip()[:300])
        elif isinstance(item, dict):
            compact = {
                key: str(item[key])[:300]
                for key in ("title", "description", "origin", "evidence", "source_text")
                if item.get(key) is not None and str(item[key]).strip()
            }
            if compact:
                result.append(compact)
        if len(result) >= limit:
            break
    return result


def _discovery_input(project, audience, context="", requirements=(), clarifications=()):
    """Reuse discovery only while user evidence and provider policy are unchanged."""
    evidence = [
        project.name, project.description, audience, context,
        [(item.requirement_code, item.title, item.description, item.priority, item.category, item.confirmation_note)
        for item in requirements if item.origin == "confirmed_after_clarification" or (
            item.origin == "user_text" and not (item.source_text and item.source_text in project.description)
        )],
        [(item.id, item.question, item.status, item.answer)
         for item in clarifications if item.status not in OPEN_CLARIFICATION_STATUSES],
        vars(get_policy()), settings.OLLAMA_MODEL, settings.GEMINI_MODEL,
    ]
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False).encode()).hexdigest()


def _sync_duplicate_field(name, base_top, base_nested, top, nested):
    top_changed = top != base_top
    nested_changed = nested != base_nested
    if top_changed and nested_changed and top != nested:
        raise HTTPException(
            status_code=422,
            detail=f"Edit either {name} or specification.{name}, then retry; both copies conflict.",
        )
    if nested_changed:
        return nested
    if top_changed:
        return top
    return nested


def _sync_string_objects(name, base_top, base_items, top, items):
    base_descriptions = [item.description for item in base_items]
    descriptions = [item.description for item in items]
    top_changed = top != base_top
    nested_changed = descriptions != base_descriptions
    if top_changed and nested_changed and top != descriptions:
        raise HTTPException(
            status_code=422,
            detail=f"Edit either {name} or its technical specification section, then retry; both copies conflict.",
        )
    if nested_changed:
        return descriptions, items
    if top_changed:
        from app.schemas.llm import TechnicalConstraint
        old_by_description = {item.description.casefold().strip(): item for item in items}
        rebuilt = []
        for description in top:
            known = old_by_description.get(description.casefold().strip())
            rebuilt.append(known or TechnicalConstraint(
                description=description,
                origin="confirmed_after_clarification",
            ))
        return top, rebuilt
    return top, items


def _sync_objective(base, current):
    base_top = base.objectives
    base_nested = base.specification.project_overview.project_objective
    top = current.objectives
    nested = current.specification.project_overview.project_objective
    top_changed = top != base_top
    nested_changed = nested != base_nested
    combined = "; ".join(top) if top else None
    if top_changed and nested_changed and nested != combined:
        raise HTTPException(
            status_code=422,
            detail="Edit either objectives or specification.project_overview.project_objective, then retry; both copies conflict.",
        )
    if nested_changed and not top_changed:
        return ([nested] if nested else []), current.specification.project_overview.model_copy(update={
            "business_objectives": [nested] if nested else [],
        })
    if top_changed and not nested_changed:
        from app.schemas.llm import ProjectOverview
        return top, current.specification.project_overview.model_copy(update={
            "project_objective": combined, "business_objectives": top,
        })
    return top, current.specification.project_overview


def _same_requirement(left: AnalyzedRequirement, right: AnalyzedRequirement) -> bool:
    if left.requirement_id and right.requirement_id and left.requirement_id == right.requirement_id:
        return True
    return (left.title.casefold().strip(), left.description.casefold().strip()) == (
        right.title.casefold().strip(), right.description.casefold().strip()
    )


def _display(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=lambda obj: obj.model_dump(mode="json"), sort_keys=True)


def _review_requirement_changes(previous, current, review_notes: str | None):
    old_requirements = previous.requirements if previous else []
    new_requirements = current.requirements
    changes: list[str] = []
    updated = []
    matched_old = set()

    for item in new_requirements:
        old_index = next((
            index for index, old in enumerate(old_requirements)
            if index not in matched_old and _same_requirement(old, item)
        ), None)
        if old_index is None:
            note = review_notes or "Added by the reviewer in the specification review."
            changes.append(f"Added requirement '{item.title}' during review.")
            updated.append(item.model_copy(update={
                "origin": "confirmed_after_clarification",
                "confirmation_note": note,
                "validation_status": "draft",
            }))
            continue

        matched_old.add(old_index)
        old = old_requirements[old_index]
        changed_fields = [
            field for field in ("title", "description", "category", "priority", "requirement_kind", "acceptance_criteria")
            if getattr(old, field) != getattr(item, field)
        ]
        if changed_fields:
            label = item.requirement_id or item.title
            changes.extend(
                f"{label}.{field}: {_display(getattr(old, field))} -> {_display(getattr(item, field))}."
                for field in changed_fields
            )
            updated.append(item.model_copy(update={
                "origin": "confirmed_after_clarification",
                "confirmation_note": review_notes or "Edited and confirmed during specification review.",
                "validation_status": "draft",
            }))
        else:
            updated.append(item.model_copy(update={
                "origin": old.origin,
                "confirmation_note": old.confirmation_note,
                "validation_status": old.validation_status,
            }))

    for index, old in enumerate(old_requirements):
        if index not in matched_old:
            changes.append(f"Removed requirement {old.requirement_id or old.title} from the current specification.")
    return updated, changes


def _reassess(analysis: UnifiedAnalysis) -> UnifiedAnalysis:
    questions = list(dict.fromkeys(
        [*analysis.clarification_questions, *analysis.specification.open_questions]
    ))
    missing = list(dict.fromkeys(
        [*analysis.missing_information, *analysis.specification.missing_information]
    ))
    critical = list(dict.fromkeys(
        [*analysis.critical_missing_information, *analysis.specification.critical_missing_information]
    ))
    ambiguities = analysis.specification.ambiguities or analysis.ambiguities
    contradictions = analysis.specification.contradictions or analysis.contradictions
    readiness = requirement_analyzer.assess_readiness(
        analysis.requirements,
        analysis.objectives,
        analysis.objective_clarity,
        missing,
        critical,
        questions,
        ambiguities,
        contradictions,
        problem_statement=analysis.specification.project_overview.problem_statement,
        proposed_solution=analysis.specification.project_overview.proposed_solution,
        intended_users=analysis.specification.project_overview.intended_users,
        expected_outcomes=analysis.specification.project_overview.expected_outcomes,
        validate_overview=True,
    )
    specification = analysis.specification.model_copy(update={
        "requirements": analysis.requirements,
        "non_functional_requirements": [
            item for item in analysis.requirements if item.requirement_kind == "NFR"
        ],
        "open_questions": questions,
        "missing_information": missing,
        "critical_missing_information": critical,
        "ambiguities": ambiguities,
        "contradictions": contradictions,
        "validation_status": "ready_for_review" if readiness.status == "ready_for_review" else "draft",
    })
    return analysis.model_copy(update={
        "requirements": analysis.requirements,
        "total_requirements": len(analysis.requirements),
        "clarification_questions": questions,
        "missing_information": missing,
        "critical_missing_information": critical,
        "ambiguities": ambiguities,
        "contradictions": contradictions,
        "readiness": readiness,
        "specification": specification,
    })


@router.post("/projects/{project_id}/analyze", response_model=AnalysisRunResponse, status_code=status.HTTP_201_CREATED)
async def analyze_project_endpoint(
    project_id: int,
    payload: AnalyzeProjectRequest | None = None,
    db: Session = Depends(get_db),
):
    project = require_project(db, project_id)
    try:
        if project.intake_revision is not None:
            db.rollback()
            return _as_run_response(generate_managed_analysis(db, project_id, commit=current_job_context.get() is None))
        brief, baseline = project_requirements_input(db, project)
        context_parts = [payload.context.strip()] if payload and payload.context and payload.context.strip() else []
        if baseline:
            context_parts.append("Confirmed intake (user-reviewed project data):\n" + json.dumps(
                confirmed_context(baseline), ensure_ascii=False
            ))
        evidence_parts = [brief]
        report = approved_report(db, project_id, baseline.version if baseline else None)
        report_version = report.version if report else None
        if report:
            context_parts.append("Approved project intelligence for context only. Preserve the intake and requirement evidence:\n"
                                 + json.dumps(requirements_report_context(report), ensure_ascii=False))
        if payload and payload.context and payload.context.strip():
            evidence_parts.append(payload.context.strip())

        existing_requirements = (
            db.query(Requirement).filter_by(project_id=project.id)
            .filter(Requirement.status != "superseded")
            .order_by(Requirement.id).all()
        )
        if existing_requirements:
            context_parts.append("Existing saved requirements and their provenance:\n" + "\n".join(
                f"- [{item.origin}] {item.title}: {item.description[:300]}"
                for item in existing_requirements[:8]
            ))
            evidence_parts.extend([
                (item.confirmation_note or item.source_text or item.description)[:600]
                for item in existing_requirements
                if item.origin in {"user_text", "confirmed_after_clarification"}
            ][:8])

        clarifications = db.query(Clarification).filter_by(project_id=project.id).order_by(Clarification.id).all()
        if clarifications:
            answered_context = [
                f"- Q: {item.question[:300]}\n  User answer: {item.answer[:600]}"
                for item in clarifications if item.status == "answered" and item.answer
            ][:8]
            unanswered_context = [
                f"- {item.question[:300]}"
                for item in clarifications if item.status in OPEN_CLARIFICATION_STATUSES
            ][:6]
            history_context = []
            if answered_context:
                history_context.append("Saved user clarification answers:\n" + "\n".join(answered_context))
            if unanswered_context:
                history_context.append("Still-unanswered questions:\n" + "\n".join(unanswered_context))
            if history_context:
                context_parts.append("\n".join(history_context))
            evidence_parts.extend(
                item.answer[:600] for item in [
                    row for row in clarifications if row.status == "answered" and row.answer
                ][:8]
            )

        previous = (db.query(ProjectAnalysis).filter_by(project_id=project.id)
                    .order_by(ProjectAnalysis.analysis_version.desc()).first())
        audience = payload.audience if payload else "beginner"
        request_context = (payload.context or "").strip() if payload else ""
        if baseline:
            request_context = json.dumps([baseline.version, report_version, request_context])
        discovery_input = _discovery_input(
            project, audience, request_context,
            existing_requirements, clarifications,
        )
        previous_raw = previous.analysis_result if previous and isinstance(previous.analysis_result, dict) else {}
        cached = _unified_result(previous) if previous_raw.get("discovery_input") == discovery_input else None
        if previous and (baseline is None or analysis_intake_version(previous) == baseline.version):
            prior = previous.analysis_result if isinstance(previous.analysis_result, dict) else {}
            prior_context = {
                "objectives": _brief_context_items(prior.get("objectives", []), 2),
                "requirements": _brief_context_items(prior.get("requirements", []), 3),
                "recommendations": _brief_context_items(prior.get("recommendations", []), 1),
                "review_decisions": prior.get("review_decisions", {}),
                "rejected_suggestions": prior.get("rejected_suggestions", {}),
                "review_notes": str(prior.get("review_notes") or "")[:500],
                "review_corrections": _brief_context_items(prior.get("review_corrections", []), 2),
            }
            context_parts.append(
                "Recent assistant findings for context only; they are not user approval. "
                "Honor explicit review decisions:\n" + json.dumps(prior_context, ensure_ascii=False)
            )

        context = "\n\n".join(context_parts) or None
        # The inference phase can take several minutes. Release the read-only
        # DB transaction/connection before model execution, then open a fresh
        # transaction for question sync and atomic analysis persistence.
        project_name = project.name
        db.rollback()
        analysis = cached or await requirement_analyzer.analyze_with_llm(
            project_id,
            brief,
            context,
            audience,
            evidence_text="\n".join(evidence_parts),
            project_name=project_name,
        )
        ensure_job_can_publish(db)
        saved = persist_project_analysis(
            db,
            project,
            analysis,
            **analysis_identity(analysis),
            supersedes_analysis_id=previous.id if previous else None,
            analysis_metadata={"discovery_input": discovery_input,
                               **({"intake_version": baseline.version} if baseline else {}),
                               **({"intelligence_report_version": report_version} if report_version else {})},
            discovery=True,
            commit=current_job_context.get() is None,
        )
        return _as_run_response(saved)
    except GeminiError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except OllamaRequestTimeout as exc:
        raise HTTPException(status_code=504, detail="Ollama analysis timed out") from exc
    except OllamaModelNotFound as exc:
        raise HTTPException(status_code=503, detail="Configured Ollama model is unavailable") from exc
    except OllamaResourceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OllamaUnavailable as exc:
        raise HTTPException(status_code=503, detail="Ollama is unavailable") from exc
    except (OllamaInvalidResponse, ValueError) as exc:
        raise HTTPException(status_code=502, detail="Ollama returned an invalid analysis") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail="Unable to persist project analysis") from exc
    except (JobCancellationRequested, JobExecutionNoLongerOwned):
        db.rollback()
        raise
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Unexpected project analysis failure (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to analyze project") from exc


@router.get("/projects/{project_id}/analyses", response_model=list[AnalysisOut])
def list_analyses(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    return db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(ProjectAnalysis.analysis_version.desc()).all()


def _latest_analysis(project_id: int, db: Session) -> ProjectAnalysis:
    require_project(db, project_id)
    history = (db.query(ProjectAnalysis).filter_by(project_id=project_id)
               .order_by(ProjectAnalysis.analysis_version.desc()).first())
    if history is None:
        raise HTTPException(status_code=404, detail="Project has not been analyzed")
    return history


def _specification_blockers(project_id: int, history: ProjectAnalysis, analysis: UnifiedAnalysis, db: Session) -> list[str]:
    """Return concrete blockers before a specification enters review or is approved."""
    analysis = _reassess(analysis)
    blockers = []
    if analysis.readiness.status != "ready_for_review":
        blockers.extend(analysis.readiness.rationale)
    if analysis.specification.open_questions:
        blockers.append("Resolve all open clarification questions before review.")
    if analysis.critical_missing_information:
        blockers.append("Resolve all critical missing information before review.")
    if analysis.contradictions:
        blockers.append("Resolve all contradictory requirements before review.")
    if analysis.ambiguities:
        blockers.append("Resolve all recorded ambiguities before review.")
    if analysis.specification.open_decisions:
        blockers.append("Resolve all open project decisions before review.")
    if db.query(ProjectDecision).filter_by(
        project_id=project_id, approval_status="pending",
    ).count():
        blockers.append("Resolve all pending project decisions for this project.")
    if analysis.inferred_requirements:
        blockers.append("Accept or reject every inference before review.")

    unresolved = []
    for field in ("user_roles", "workflows", "business_rules", "data_entities"):
        unresolved.extend(
            f"{field}: {getattr(item, 'name', getattr(item, 'description', 'unnamed item'))}"
            for item in getattr(analysis.specification, field)
            if getattr(item, "origin", "inferred") == "inferred"
        )
    for item in [*analysis.specification.scope.in_scope, *analysis.specification.scope.out_of_scope]:
        if item.origin == "inferred":
            unresolved.append(f"scope: {item.description}")
    for item in analysis.specification.risk_mitigations:
        if item.origin == "inferred":
            unresolved.append(f"risk mitigation: {item.risk}")
    technical_fields = (
        "programming_language", "frontend", "backend", "database", "ai_ml", "apis",
        "integrations", "infrastructure", "deployment", "authentication", "authorization",
        "security_privacy", "performance", "scalability", "reliability", "availability",
        "accessibility", "constraints",
    )
    for field in technical_fields:
        unresolved.extend(
            f"technical {field}: {item.description}"
            for item in getattr(analysis.specification.technical_specification, field)
            if item.origin not in {"user_text", "llm_explicit", "confirmed_after_clarification"}
        )
    unresolved.extend(
        f"dependency: {item.requirement_title} -> {item.depends_on_title}"
        for item in analysis.specification.dependencies
        if item.origin not in {"user_text", "llm_explicit", "confirmed_after_clarification"}
    )
    if unresolved:
        blockers.append("Confirm or remove inferred specification items: " + "; ".join(unresolved))
    missing_criteria = [
        item.requirement_id or item.title for item in analysis.requirements
        if item.requirement_kind == "FR" and item.priority != "low" and not item.acceptance_criteria
    ]
    if missing_criteria:
        blockers.append("Add measurable acceptance criteria for: " + ", ".join(missing_criteria))
    invalid_criteria = []
    for item in analysis.requirements:
        if item.requirement_kind != "FR" or item.priority == "low":
            continue
        for criterion in item.acceptance_criteria:
            feedback = requirement_analyzer.criterion_feedback(criterion.description)
            if feedback:
                invalid_criteria.append(f"{item.requirement_id or item.title}: {feedback}")
    blockers.extend(f"Revise acceptance criterion for {item}" for item in invalid_criteria)
    if any(item.origin == "unknown" for item in analysis.requirements):
        blockers.append("Resolve the provenance of every requirement marked unknown.")
    return list(dict.fromkeys(blockers))


def _generation_blockers(project_id: int, history: ProjectAnalysis, analysis: UnifiedAnalysis, db: Session) -> list[str]:
    analysis = reconcile_clarifications(analysis, db.query(Clarification).filter_by(project_id=project_id).all())
    blockers = []
    if analysis.readiness.status != "ready_for_review":
        blockers.extend(analysis.readiness.rationale)
    if analysis.specification.open_questions:
        blockers.append("Resolve the outstanding clarification questions before generating a reviewable specification.")
    if analysis.critical_missing_information:
        blockers.append("Resolve critical missing information before generating a reviewable specification.")
    if analysis.contradictions:
        blockers.append("Resolve contradictory requirements before generating a reviewable specification.")
    return list(dict.fromkeys(blockers))


@router.post("/projects/intake", response_model=AnalysisRunResponse, status_code=status.HTTP_201_CREATED)
async def submit_project_idea(payload: ProjectIntakeRequest, db: Session = Depends(get_db)):
    """Create a project from a natural-language idea and produce its first intake analysis."""
    name = payload.name
    if not name:
        seed = re.split(r"[.!?\n]", payload.description.strip(), maxsplit=1)[0]
        seed = re.sub(r"^(?:i want to|i would like to|we want to|build|create|develop)\s+", "", seed, flags=re.IGNORECASE)
        name = (seed[:145].strip().rstrip(" ,;:") or "New software project")
        if len(name) < 3:
            name = "New software project"
    project = Project(name=name, description=payload.description)
    db.add(project)
    try:
        db.flush()
        analysis = await requirement_analyzer.analyze_with_llm(
            project.id, project.description, audience=payload.audience,
            evidence_text=project.description, project_name=project.name,
        )
        saved = persist_project_analysis(
            db, project, analysis, **analysis_identity(analysis),
            analysis_metadata={"discovery_input": _discovery_input(project, payload.audience)},
            discovery=True,
        )
        return _as_run_response(saved)
    except GeminiError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except OllamaRequestTimeout as exc:
        db.rollback()
        raise HTTPException(status_code=504, detail="Ollama analysis timed out") from exc
    except OllamaModelNotFound as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Configured Ollama model is unavailable") from exc
    except OllamaResourceError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OllamaUnavailable as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Ollama is unavailable") from exc
    except (OllamaInvalidResponse, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail="Ollama returned an invalid analysis") from exc
    except RuntimeError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to persist project intake") from exc
    except Exception as exc:
        db.rollback()
        logger.error("Unexpected project intake failure (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to process project idea") from exc


@router.get("/projects/{project_id}/classification")
def get_project_classification(project_id: int, db: Session = Depends(get_db)):
    """Return the latest saved deterministic project classification."""
    history = _latest_analysis(project_id, db)
    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Latest analysis is not a structured intake result")
    return {"project_id": project_id, "analysis_id": history.id,
            "analysis_version": history.analysis_version,
            "classification": analysis.classification.model_dump(mode="json"),
            "complexity": analysis.complexity.model_dump(mode="json")}


@router.get("/projects/{project_id}/specification")
def get_project_specification(project_id: int, db: Session = Depends(get_db)):
    """Return the latest versioned project specification and intake status."""
    history = _latest_analysis(project_id, db)
    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Latest analysis is not a structured specification")
    return {"project_id": project_id, "analysis_id": history.id,
            "analysis_version": history.analysis_version, "analysis_status": history.analysis_status,
            "readiness": analysis.readiness.model_dump(mode="json"),
            "specification": analysis.specification.model_dump(mode="json")}


def _specification_payload(history: ProjectAnalysis) -> dict:
    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Analysis cannot be validated as a structured specification")
    return {
        "project_id": history.project_id,
        "specification_id": history.id,
        "version": history.analysis_version,
        "intake_version": analysis_intake_version(history),
        "intelligence_report_version": (history.analysis_result or {}).get("intelligence_report_version"),
        "engineering": (history.analysis_result or {}).get("engineering"),
        "status": history.analysis_status,
        "created_at": history.created_at,
        "approved_at": history.approved_at,
        "workflow": (history.analysis_result or {}).get("specification_workflow", {}),
        "readiness": analysis.readiness.model_dump(mode="json"),
        "specification": analysis.specification.model_dump(mode="json"),
        "analysis": analysis.model_dump(mode="json"),
    }


@router.post(
    "/projects/{project_id}/specifications/generate",
    status_code=status.HTTP_201_CREATED,
    response_model=SpecificationVersionOut,
)
async def generate_project_specification(
    project_id: int, payload: AnalyzeProjectRequest | None = None,
    db: Session = Depends(get_db),
):
    """Refresh discovery through the existing local LLM, then gate the reviewable spec."""
    project = require_project(db, project_id)
    if project.intake_revision is not None:
        db.rollback()
        return _specification_payload(generate_managed_analysis(db, project_id))
    previous = db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(
        ProjectAnalysis.analysis_version.desc()
    ).first()
    run = await analyze_project_endpoint(project_id, payload, db)
    history = db.get(ProjectAnalysis, run.analysis_id)
    if previous and previous.id != history.id and previous.analysis_status in {
        "draft", "updated_draft", "submitted_for_review", "completed", "pending_review",
    }:
        previous.analysis_status = "superseded"
        db.commit()
    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Generated analysis is not a structured specification")
    blockers = _generation_blockers(project_id, history, analysis, db)
    if blockers:
        raise HTTPException(status_code=409, detail={
            "message": "Specification generation is blocked until project discovery is sufficiently complete.",
            "analysis_id": history.id,
            "analysis_version": history.analysis_version,
            "readiness": analysis.readiness.model_dump(mode="json"),
            "outstanding_questions": analysis.specification.open_questions,
            "open_decisions": analysis.specification.open_decisions,
            "sections_requiring_information": analysis.specification.sections_requiring_information,
            "blockers": blockers,
        })
    history.analysis_status = "draft"
    db.commit()
    return _specification_payload(history)


@router.get("/projects/{project_id}/specifications/latest", response_model=SpecificationVersionOut)
def get_latest_project_specification(project_id: int, db: Session = Depends(get_db)):
    return _specification_payload(_latest_analysis(project_id, db))


@router.get("/projects/{project_id}/specifications/history", response_model=list[SpecificationVersionOut])
def list_project_specifications(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    versions = db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(
        ProjectAnalysis.analysis_version.desc()
    ).all()
    return [_specification_payload(item) for item in versions]


@router.get("/projects/{project_id}/specifications/{version}", response_model=SpecificationVersionOut)
def get_project_specification_version(project_id: int, version: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    history = db.query(ProjectAnalysis).filter_by(
        project_id=project_id, analysis_version=version,
    ).first()
    if history is None:
        raise HTTPException(status_code=404, detail="Specification version not found")
    return _specification_payload(history)


@router.put(
    "/projects/{project_id}/specifications/{analysis_id}",
    status_code=status.HTTP_201_CREATED,
    response_model=SpecificationVersionOut,
)
def update_project_specification_draft(
    project_id: int, analysis_id: int, payload: SpecificationReviewRequest,
    db: Session = Depends(get_db),
):
    base = db.get(ProjectAnalysis, analysis_id)
    if base is None or base.project_id != project_id:
        raise HTTPException(status_code=404, detail="Specification version not found")
    latest = _latest_analysis(project_id, db)
    if latest.id != base.id:
        raise HTTPException(status_code=409, detail="Only the latest specification version can be revised")
    if base.analysis_status not in {"draft", "updated_draft", "rejected", "approved"}:
        raise HTTPException(status_code=409, detail="Only a draft, rejected, or approved specification can be used as a revision base")
    result = review_analysis(project_id, analysis_id, payload, db)
    if result.intelligence_report_version is not None:
        return _specification_payload(db.get(ProjectAnalysis, result.analysis_id))
    updated = db.get(ProjectAnalysis, result.analysis_id)
    updated.analysis_status = "updated_draft"
    if base.analysis_status in {"draft", "updated_draft"}:
        base.analysis_status = "superseded"
    db.commit()
    return _specification_payload(updated)


@router.post("/projects/{project_id}/specifications/{analysis_id}/submit", response_model=SpecificationVersionOut)
def submit_project_specification_for_review(project_id: int, analysis_id: int, request: Request,
                                            payload: SpecificationReviewAction | None = None,
                                            db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    managed = project.intake_revision is not None
    if managed:
        db.rollback()
        project = lock_project(db, project_id)
    latest = _latest_analysis(project_id, db)
    if latest.id != analysis_id:
        raise HTTPException(status_code=409, detail="Only the latest specification version can be submitted")
    if latest.analysis_status not in {"draft", "updated_draft"}:
        raise HTTPException(status_code=409, detail="Only a draft specification can be submitted")
    require_current_intake_version(db, project, analysis_intake_version(latest))
    analysis = _unified_result(latest)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Specification is not in the supported structured format")
    blockers = (check_specification(db, project, latest)["validation"]["blockers"] if managed
                else _specification_blockers(project_id, latest, analysis, db))
    if blockers:
        raise HTTPException(status_code=409, detail={"submission_blockers": blockers})
    latest.analysis_result = {
        **(latest.analysis_result or {}),
        "specification_workflow": {"submitted_at": datetime.utcnow().isoformat(),
                                   "submission_note": payload.review_note if payload else None},
    }
    latest.analysis_status = "submitted_for_review"
    if managed:
        record_event(db, action="specification.submitted", entity_type="analysis", entity_id=latest.id,
                     project_id=project_id, actor_type="user", category="requirements")
    db.commit()
    return _specification_payload(latest)


@router.post("/projects/{project_id}/specifications/{analysis_id}/approve", response_model=SpecificationVersionOut)
def approve_project_specification(project_id: int, analysis_id: int, request: Request,
                                  payload: SpecificationReviewAction | None = None,
                                  db: Session = Depends(get_db)):
    history = db.get(ProjectAnalysis, analysis_id)
    if history is None or history.project_id != project_id:
        raise HTTPException(status_code=404, detail="Specification version not found")
    if history.analysis_status != "submitted_for_review":
        raise HTTPException(status_code=409, detail="Submit the latest draft for review before approval")
    analysis = _unified_result(history)
    managed = require_project(db, project_id).intake_revision is not None
    blockers = _specification_blockers(project_id, history, analysis, db) if analysis and not managed else [] if analysis else [
        "Specification is not in the supported structured format."
    ]
    if blockers:
        raise HTTPException(status_code=409, detail={"approval_blockers": blockers})
    approve_analysis(project_id, analysis_id, request, payload, db)
    return _specification_payload(db.get(ProjectAnalysis, analysis_id))


@router.post("/projects/{project_id}/specifications/{analysis_id}/reject", response_model=SpecificationVersionOut)
def reject_project_specification(
    project_id: int, analysis_id: int, payload: SpecificationRejectRequest, request: Request,
    db: Session = Depends(get_db),
):
    project = require_project(db, project_id)
    actor = require_human(request)
    if project.intake_revision is not None:
        db.rollback()
        lock_project(db, project_id)
    history = db.get(ProjectAnalysis, analysis_id)
    if history is None or history.project_id != project_id:
        raise HTTPException(status_code=404, detail="Specification version not found")
    latest = _latest_analysis(project_id, db)
    if latest.id != history.id or history.analysis_status != "submitted_for_review":
        raise HTTPException(status_code=409, detail="Only the submitted latest specification can be rejected")
    now = datetime.utcnow()
    workflow = dict((history.analysis_result or {}).get("specification_workflow", {}))
    workflow.update({"rejected_at": now.isoformat(), "rejection_note": payload.review_note})
    history.analysis_result = {**(history.analysis_result or {}), "specification_workflow": workflow}
    history.analysis_status = "rejected"
    db.add(ProjectDecision(
        project_id=project_id, analysis_id=history.id, decision_type="other",
        description=f"Specification version {history.analysis_version} rejected",
        reason=payload.review_note, decision_source="user", approval_status="rejected",
        related_requirement_codes=[], reviewed_by=actor, review_note=payload.review_note,
        reviewed_at=now,
    ))
    if project.intake_revision is not None:
        record_event(db, action="specification.rejected", entity_type="analysis", entity_id=history.id,
                     project_id=project_id, actor_type="user", actor_id=actor, category="requirements")
    db.commit()
    return _specification_payload(history)


@router.get("/projects/{project_id}/questions")
def get_project_intake_questions(project_id: int, db: Session = Depends(get_db)):
    """Return contextual questions with importance and current answer status."""
    history = _latest_analysis(project_id, db)
    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Latest analysis is not a structured intake result")
    saved = db.query(Clarification).filter_by(project_id=project_id).order_by(Clarification.id).all()
    analysis = reconcile_clarifications(analysis, saved)
    by_question = {_question_key(item.question): item for item in saved}
    questions = []
    prioritized = analysis.prioritized_questions or [
        PrioritizedClarificationQuestion(question=value)
        for value in analysis.clarification_questions
    ]
    included = set()
    for item in prioritized:
        row = by_question.get(_question_key(item.question))
        included.add(_question_key(item.question))
        questions.append({
            **item.model_dump(mode="json"),
            "clarification_id": row.id if row else None,
            "status": row.status if row else "unanswered",
            "answer": row.answer if row else None,
        })
    for row in saved:
        key = _question_key(row.question)
        if row.status == "answered" and key not in included:
            questions.append({
                "question": row.question, "priority": "important",
                "category": row.category or "scope", "clarification_id": row.id,
                "status": row.status, "answer": row.answer,
            })
            included.add(key)
    unresolved = [item for item in questions if item["status"] in OPEN_CLARIFICATION_STATUSES]
    return {
        "project_id": project_id,
        "analysis_id": history.id,
        "analysis_version": history.analysis_version,
        "missing_information": analysis.missing_information,
        "critical_missing_information": analysis.critical_missing_information,
        "questions": questions,
        "completion_status": "needs_clarification" if unresolved or analysis.readiness.status != "ready_for_review" else "complete",
        "unresolved_assumptions": analysis.specification.assumptions,
    }


@router.post("/projects/{project_id}/analyses/{analysis_id}/review", response_model=AnalysisRunResponse, status_code=status.HTTP_201_CREATED)
def review_analysis(
    project_id: int,
    analysis_id: int,
    payload: SpecificationReviewRequest,
    db: Session = Depends(get_db),
):
    project = require_project(db, project_id)
    base = db.get(ProjectAnalysis, analysis_id)
    if base is None or base.project_id != project_id:
        raise HTTPException(status_code=404, detail="Analysis not found for this project")
    if payload.analysis.project_id != project_id:
        raise HTTPException(status_code=422, detail="Reviewed specification project_id does not match the route")
    if project.intake_revision is not None:
        previous = _unified_result(base)
        if (previous is None or payload.decisions or payload.analysis.requirements != previous.requirements
                or payload.analysis.specification != previous.specification):
            raise HTTPException(409, "Edit managed requirements and acceptance criteria in the Requirements workspace, then regenerate the SRS.")
        db.rollback()
        lock_project(db, project_id)
        base = _latest_analysis(project_id, db)
        if base.id != analysis_id:
            raise HTTPException(409, "Only the latest specification can be revised.")
        return _as_run_response(generate_managed_analysis(db, project_id, note=payload.review_notes))

    for evidence in payload.analysis.specification.clarification_answers:
        clarification = db.get(Clarification, evidence.clarification_id)
        if clarification is None or clarification.project_id != project_id:
            raise HTTPException(status_code=422, detail="Clarification evidence must belong to this project")
        if clarification.status != "answered" or not clarification.answer:
            raise HTTPException(status_code=422, detail="Clarification evidence must reference an answered question")

    previous = _unified_result(base)
    current = payload.analysis.model_copy(update={"ai_processing": previous.ai_processing if previous else {}})
    if "specification" not in current.model_fields_set:
        current = _normalize_legacy_result(current)
    if not current.specification.project_overview.project_name:
        current = current.model_copy(update={
            "specification": current.specification.model_copy(update={
                "project_overview": current.specification.project_overview.model_copy(
                    update={"project_name": project.name}
                )
            })
        })
    if previous:
        requirements = _sync_duplicate_field(
            "requirements",
            previous.requirements,
            previous.specification.requirements,
            current.requirements,
            current.specification.requirements,
        )
        missing = _sync_duplicate_field(
            "missing_information", previous.missing_information,
            previous.specification.missing_information, current.missing_information,
            current.specification.missing_information,
        )
        questions = _sync_duplicate_field(
            "clarification_questions", previous.clarification_questions,
            previous.specification.open_questions, current.clarification_questions,
            current.specification.open_questions,
        )
        critical = _sync_duplicate_field(
            "critical_missing_information", previous.critical_missing_information,
            previous.specification.critical_missing_information, current.critical_missing_information,
            current.specification.critical_missing_information,
        )
        ambiguities = _sync_duplicate_field(
            "ambiguities", previous.ambiguities, previous.specification.ambiguities,
            current.ambiguities, current.specification.ambiguities,
        )
        contradictions = _sync_duplicate_field(
            "contradictions", previous.contradictions, previous.specification.contradictions,
            current.contradictions, current.specification.contradictions,
        )
        dependencies = _sync_duplicate_field(
            "dependencies", previous.dependencies, previous.specification.dependencies,
            current.dependencies, current.specification.dependencies,
        )
        risks = _sync_duplicate_field(
            "potential_risks", previous.potential_risks, previous.specification.risks,
            current.potential_risks, current.specification.risks,
        )
        objectives, overview = _sync_objective(previous, current)
        technical = current.specification.technical_specification
        external_integrations, integrations = _sync_string_objects(
            "external_integrations", previous.external_integrations,
            previous.specification.technical_specification.integrations,
            current.external_integrations, technical.integrations,
        )
        security_requirements, security_privacy = _sync_string_objects(
            "security_requirements", previous.security_requirements,
            previous.specification.technical_specification.security_privacy,
            current.security_requirements, technical.security_privacy,
        )
        infrastructure_requirements, infrastructure = _sync_string_objects(
            "infrastructure_requirements", previous.infrastructure_requirements,
            previous.specification.technical_specification.infrastructure,
            current.infrastructure_requirements, technical.infrastructure,
        )
        technical = technical.model_copy(update={
            "integrations": integrations,
            "security_privacy": security_privacy,
            "infrastructure": infrastructure,
        })
    else:
        requirements = current.specification.requirements or current.requirements
        missing = current.specification.missing_information or current.missing_information
        questions = current.specification.open_questions or current.clarification_questions
        critical = current.specification.critical_missing_information or current.critical_missing_information
        ambiguities = current.specification.ambiguities or current.ambiguities
        contradictions = current.specification.contradictions or current.contradictions
        dependencies = current.specification.dependencies or current.dependencies
        risks = current.specification.risks or current.potential_risks
        objectives = current.objectives
        overview = current.specification.project_overview
        technical = current.specification.technical_specification
        external_integrations = current.external_integrations
        security_requirements = current.security_requirements
        infrastructure_requirements = current.infrastructure_requirements

    current = current.model_copy(update={
        "objectives": objectives,
        "dependencies": dependencies,
        "potential_risks": risks,
        "external_integrations": external_integrations,
        "security_requirements": security_requirements,
        "infrastructure_requirements": infrastructure_requirements,
        "requirements": requirements,
        "missing_information": missing,
        "clarification_questions": questions,
        "critical_missing_information": critical,
        "ambiguities": ambiguities,
        "contradictions": contradictions,
        "specification": current.specification.model_copy(update={
            "project_overview": overview,
            "technical_specification": technical,
            "dependencies": dependencies,
            "risks": risks,
            "requirements": requirements,
            "missing_information": missing,
            "open_questions": questions,
            "critical_missing_information": critical,
            "ambiguities": ambiguities,
            "contradictions": contradictions,
        }),
    })

    candidates = {}
    if previous:
        for item in [*previous.inferred_requirements, *previous.recommendations]:
            if item.suggestion_id:
                candidates[item.suggestion_id] = item
    decision_ids = [decision.suggestion_id for decision in payload.decisions]
    if len(set(decision_ids)) != len(decision_ids):
        raise HTTPException(status_code=422, detail="A suggestion can only be decided once per review")
    unknown = [suggestion_id for suggestion_id in decision_ids if suggestion_id not in candidates]
    if unknown:
        raise HTTPException(status_code=422, detail={"unknown_suggestion_ids": unknown})

    decisions = dict(previous.review_decisions) if previous else {}
    for decision in payload.decisions:
        candidate = candidates[decision.suggestion_id]
        decisions[decision.suggestion_id] = decision.decision
        if decision.decision == "accepted":
            existing = next((item for item in current.requirements if (
                item.title.casefold().strip() == candidate.title.casefold().strip()
                and item.description.casefold().strip() == candidate.description.casefold().strip()
            )), None)
            if existing is None:
                current_requirements = [*current.requirements, AnalyzedRequirement(
                    title=candidate.title,
                    description=candidate.description,
                    category=candidate.category,
                    priority=candidate.priority or "medium",
                    requirement_kind=candidate.requirement_kind,
                    confidence=candidate.confidence,
                    source_text=candidate.source_text,
                    origin="confirmed_after_clarification",
                    acceptance_criteria=[],
                    confirmation_note=payload.review_notes or "Accepted by the reviewer in specification review.",
                )]
                current = current.model_copy(update={
                    "requirements": current_requirements,
                    "specification": current.specification.model_copy(update={"requirements": current_requirements}),
                })
        else:
            was_confirmed_before = bool(previous and any(
                item.title.casefold().strip() == candidate.title.casefold().strip()
                and item.description.casefold().strip() == candidate.description.casefold().strip()
                for item in previous.requirements
            ))
            if not was_confirmed_before:
                kept = [item for item in current.requirements if not (
                    item.title.casefold().strip() == candidate.title.casefold().strip()
                    and item.description.casefold().strip() == candidate.description.casefold().strip()
                )]
                current = current.model_copy(update={
                    "requirements": kept,
                    "specification": current.specification.model_copy(update={"requirements": kept}),
                })

    decided = set(decision_ids)
    current = current.model_copy(update={
        "inferred_requirements": [item for item in current.inferred_requirements if item.suggestion_id not in decided],
        "recommendations": [item for item in current.recommendations if item.suggestion_id not in decided],
        "review_decisions": decisions,
        "review_notes": payload.review_notes if payload.review_notes is not None else current.review_notes,
    })

    reviewed_requirements, requirement_changes = _review_requirement_changes(previous, current, payload.review_notes)
    changes = [*(previous.review_corrections if previous else []), *requirement_changes]
    if previous:
        for field in (
            "project_overview", "user_roles", "workflows", "business_rules", "technical_specification",
            "data_entities", "dependencies", "risks", "open_questions", "missing_information",
            "critical_missing_information", "ambiguities", "contradictions",
        ):
            if getattr(previous.specification, field) != getattr(current.specification, field):
                changes.append(
                    f"{field}: {_display(getattr(previous.specification, field))} -> "
                    f"{_display(getattr(current.specification, field))}."
                )
    for decision in payload.decisions:
        changes.append(f"{decision.decision.capitalize()} suggestion {decision.suggestion_id}.")

    current = current.model_copy(update={
        "requirements": reviewed_requirements,
        "specification": current.specification.model_copy(update={"requirements": reviewed_requirements}),
        "review_corrections": changes,
    })
    current = _reassess(current)
    try:
        saved = persist_project_analysis(
            db,
            project,
            current,
            model_name=base.model_name or settings.OLLAMA_MODEL,
            model_provider=base.model_provider or "ollama",
            analysis_status="draft",
            supersedes_analysis_id=base.id,
            replace_requirements=True,
            analysis_metadata={key: base.analysis_result[key] for key in ("intake_version", "intelligence_report_version")
                               if key in base.analysis_result} if project.intake_revision else None,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail="Unable to save reviewed specification") from exc
    return _as_run_response(saved)


@router.post("/projects/{project_id}/analyses/{analysis_id}/approve", response_model=AnalysisOut)
def approve_analysis(project_id: int, analysis_id: int, request: Request,
                     payload: SpecificationReviewAction | None = None, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    actor = require_human(request)
    managed = project.intake_revision is not None
    if managed:
        db.rollback()
        project = lock_project(db, project_id)
    history = db.get(ProjectAnalysis, analysis_id)
    if history is None or history.project_id != project_id:
        raise HTTPException(status_code=404, detail="Analysis not found for this project")
    latest_id = (db.query(ProjectAnalysis.id).filter_by(project_id=project_id)
                 .order_by(ProjectAnalysis.analysis_version.desc()).limit(1).scalar())
    if latest_id != history.id:
        raise HTTPException(status_code=409, detail="Only the latest specification version can be approved")
    if history.analysis_status == "approved":
        raise HTTPException(status_code=409, detail="This specification version is already approved")
    require_current_intake_version(db, project, analysis_intake_version(history))

    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Analysis cannot be validated as a structured specification")
    if managed:
        if history.analysis_status != "submitted_for_review":
            raise HTTPException(409, "Submit the SRS for review before approving it.")
        blockers = check_specification(db, project, history)["validation"]["blockers"]
        if blockers:
            raise HTTPException(409, {"approval_blockers": blockers})
        return _finalize_specification_approval(db, project_id, history, analysis, actor, payload)
    analysis = _reassess(analysis)
    blockers = []
    if analysis.readiness.status != "ready_for_review":
        blockers.extend(analysis.readiness.rationale)
    if analysis.specification.open_questions:
        blockers.append("Resolve all open clarification questions before approval.")
    if analysis.critical_missing_information:
        blockers.append("Resolve all critical missing information before approval.")
    if analysis.contradictions:
        blockers.append("Resolve all contradictory requirements before approval.")
    if analysis.ambiguities:
        blockers.append("Resolve all recorded ambiguities before approval.")
    if analysis.inferred_requirements:
        blockers.append("Accept or reject every inference before approval.")
    unresolved_structured = []
    for field in ("user_roles", "workflows", "business_rules", "data_entities"):
        unresolved_structured.extend(
            f"{field}: {getattr(item, 'name', getattr(item, 'description', 'unnamed item'))}"
            for item in getattr(analysis.specification, field)
            if getattr(item, "origin", "inferred") == "inferred"
        )
    technical_fields = (
        "frontend", "backend", "database", "apis", "integrations", "infrastructure",
        "authentication", "authorization", "security_privacy", "performance", "scalability",
        "reliability", "availability", "accessibility", "constraints",
    )
    for field in technical_fields:
        unresolved_structured.extend(
            f"technical {field}: {item.description}"
            for item in getattr(analysis.specification.technical_specification, field)
            if item.origin not in {"user_text", "llm_explicit", "confirmed_after_clarification"}
        )
    unresolved_structured.extend(
        f"dependency: {item.requirement_title} -> {item.depends_on_title}"
        for item in analysis.specification.dependencies
        if item.origin not in {"user_text", "llm_explicit", "confirmed_after_clarification"}
    )
    if unresolved_structured:
        blockers.append("Confirm or remove inferred specification items: " + "; ".join(unresolved_structured))
    missing_criteria = [
        item.requirement_id or item.title for item in analysis.requirements
        if item.requirement_kind == "FR" and item.priority != "low" and not item.acceptance_criteria
    ]
    if missing_criteria:
        blockers.append("Add measurable acceptance criteria for: " + ", ".join(missing_criteria))
    invalid_criteria = []
    for item in analysis.requirements:
        if item.requirement_kind != "FR" or item.priority == "low":
            continue
        for criterion in item.acceptance_criteria:
            feedback = requirement_analyzer.criterion_feedback(criterion.description)
            if feedback:
                invalid_criteria.append(f"{item.requirement_id or item.title}: {feedback}")
    blockers.extend(f"Revise acceptance criterion for {item}" for item in invalid_criteria)
    if any(item.origin == "unknown" for item in analysis.requirements):
        blockers.append("Resolve the provenance of every requirement marked unknown.")
    if blockers:
        raise HTTPException(status_code=409, detail={"approval_blockers": list(dict.fromkeys(blockers))})

    return _finalize_specification_approval(db, project_id, history, analysis, actor, payload)


def _finalize_specification_approval(db, project_id, history, analysis, actor, payload):
    validated = [item.model_copy(update={"validation_status": "validated"}) for item in analysis.requirements]
    approved_specification = analysis.specification.model_copy(update={
        "requirements": validated,
        "non_functional_requirements": [item for item in validated if item.requirement_kind == "NFR"],
        "validation_status": "approved",
    })
    analysis = analysis.model_copy(update={
        "requirements": validated,
        "total_requirements": len(validated),
        "specification": approved_specification,
        "readiness": analysis.readiness.model_copy(update={"status": "ready_for_review"}),
    })
    result = analysis.model_dump(mode="json")
    result.update({key: history.analysis_result[key] for key in ("intake_version", "intelligence_report_version", "engineering")
                   if key in history.analysis_result})
    workflow = (history.analysis_result or {}).get("specification_workflow")
    if workflow:
        workflow = dict(workflow)
        workflow["approved_at"] = datetime.utcnow().isoformat()
        workflow["reviewer"] = actor
        workflow["review_note"] = payload.review_note if payload else None
        result["specification_workflow"] = workflow
    history.analysis_result = result
    history.analysis_status = "approved"
    history.approved_at = datetime.utcnow()
    # Keep relational requirement status in the same approval transaction as
    # the reviewed document. Superseded history must retain its original state.
    validated_codes = {item.requirement_id for item in validated if item.requirement_id}
    if validated_codes:
        db.query(Requirement).filter(
            Requirement.project_id == project_id,
            Requirement.requirement_code.in_(validated_codes),
            Requirement.status != "superseded",
        ).update({Requirement.status: "validated"}, synchronize_session="fetch")
    try:
        if "engineering" in result:
            record_event(db, action="specification.approved", entity_type="analysis", entity_id=history.id,
                         project_id=project_id, actor_type="user", actor_id=actor, category="requirements",
                         metadata={"intake_version": result["intake_version"],
                                   "intelligence_report_version": result["intelligence_report_version"]})
        db.commit()
        db.refresh(history)
    except Exception as exc:
        db.rollback()
        logger.error("Failed to approve project specification (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to approve specification") from exc
    return history


@router.post("/projects/{project_id}/analyses/{analysis_id}/reject", response_model=AnalysisOut)
def reject_analysis(
    project_id: int,
    analysis_id: int,
    request: Request,
    payload: SpecificationRejectionRequest | None = None,
    db: Session = Depends(get_db),
):
    """Record the reviewer's rejection of the latest project specification."""
    project = require_project(db, project_id)
    require_human(request)
    if project.intake_revision is not None:
        raise HTTPException(409, "Reject managed specifications through the submitted SRS review workflow.")
    history = db.get(ProjectAnalysis, analysis_id)
    if history is None or history.project_id != project_id:
        raise HTTPException(status_code=404, detail="Analysis not found for this project")
    latest_id = (db.query(ProjectAnalysis.id).filter_by(project_id=project_id)
                 .order_by(ProjectAnalysis.analysis_version.desc()).limit(1).scalar())
    if latest_id != history.id:
        raise HTTPException(status_code=409, detail="Only the latest specification version can be rejected")
    if history.analysis_status == "approved":
        raise HTTPException(status_code=409, detail="An approved specification cannot be rejected")
    if history.analysis_status == "rejected":
        raise HTTPException(status_code=409, detail="This specification version is already rejected")
    analysis = _unified_result(history)
    if analysis is None:
        raise HTTPException(status_code=422, detail="Analysis cannot be rejected as a structured specification")
    note = (payload.review_notes if payload else None) or "Rejected by the reviewer."
    analysis = analysis.model_copy(update={
        "review_notes": note,
        "specification": analysis.specification.model_copy(update={"validation_status": "draft"}),
    })
    result = analysis.model_dump(mode="json")
    result.update({key: history.analysis_result[key] for key in ("intake_version", "intelligence_report_version")
                   if key in history.analysis_result})
    history.analysis_result = result
    history.analysis_status = "rejected"
    history.approved_at = None
    try:
        db.commit()
        db.refresh(history)
    except Exception as exc:
        db.rollback()
        logger.error("Failed to reject project specification (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to reject specification") from exc
    return history


@router.post("/projects/{project_id}/analyses", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED)
def create_analysis(project_id: int, payload: AnalysisCreate, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    if project.intake_revision is not None:
        raise HTTPException(409, "Generate a managed SRS from its approved Intelligence Report.")
    specification = payload.analysis_result.get("specification") if isinstance(payload.analysis_result, dict) else None
    if (payload.analysis_status in {"approved", "submitted_for_review", "pending_review"}
            or isinstance(specification, dict) and specification.get("validation_status") == "approved"):
        raise HTTPException(status_code=422, detail="Imported analyses cannot claim review or approval state")
    values = payload.model_dump()
    result = dict(values["analysis_result"])
    result.pop("intake_version", None)
    result.pop("intelligence_report_version", None)
    if project.intake_revision is not None:
        db.query(Project.id).filter_by(id=project_id).with_for_update().one()
        result["intake_version"] = confirmed_intake(db, project, lock=True).version
    values["analysis_result"] = result
    return save(db, ProjectAnalysis(project_id=project_id, **values))


@router.get("/analyses/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: int, db: Session = Depends(get_db)):
    item = db.get(ProjectAnalysis, analysis_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return item
