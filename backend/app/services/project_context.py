import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import Clarification, Project, ProjectAnalysis, ProjectDecision, Requirement
from app.models.requirement_dependency import RequirementDependency
from app.schemas.project_intelligence import ProjectContextResponse
from app.intelligence.intake import confirmed_context
from app.services.intake import analysis_intake_version, confirmed_intake
from app.services.business_reports import approved_report, requirements_report_context


class ProjectContextManager:
    """Build structured, project-scoped context from the existing records."""

    def get_context(
        self,
        db: Session,
        project_id: int,
        *,
        requirement_id: int | None = None,
        dependency_id: int | None = None,
        module: str | None = None,
        analysis_id: int | None = None,
    ) -> ProjectContextResponse:
        project = db.get(Project, project_id)
        if project is None:
            raise HTTPException(status_code=404, detail="Project not found")

        active = db.query(Requirement).filter_by(project_id=project_id).filter(Requirement.status != "superseded").order_by(Requirement.id).all()
        history_requirements = db.query(Requirement).filter_by(project_id=project_id, status="superseded").order_by(Requirement.id).all()
        all_by_id = {item.id: item for item in active + history_requirements}
        selected_ids: set[int] | None = None
        if requirement_id is not None:
            if requirement_id not in all_by_id:
                raise HTTPException(status_code=404, detail="Requirement not found in this project")
            selected_ids = {requirement_id}

        dependency_query = db.query(RequirementDependency).join(
            Requirement, Requirement.id == RequirementDependency.requirement_id
        ).filter(Requirement.project_id == project_id)
        all_dependencies = dependency_query.order_by(RequirementDependency.id).all()
        if dependency_id is not None:
            match = next((item for item in all_dependencies if item.id == dependency_id), None)
            if match is None:
                raise HTTPException(status_code=404, detail="Dependency not found in this project")
            selected_ids = {match.requirement_id, match.depends_on_requirement_id}

        all_analyses = db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(ProjectAnalysis.analysis_version.desc()).all()
        if analysis_id is not None:
            selected_analysis = next((item for item in all_analyses if item.id == analysis_id), None)
            if selected_analysis is None:
                raise HTTPException(status_code=404, detail="Analysis not found in this project")
            analyses = [selected_analysis]
        else:
            analyses = all_analyses

        if module:
            needle = module.casefold().strip()
            module_ids = {
                item.id for item in active + history_requirements
                if needle in " ".join((item.title, item.description, item.category, item.requirement_kind)).casefold()
            }
            selected_ids = module_ids if selected_ids is None else selected_ids & module_ids

        if analysis_id is not None and selected_ids is None:
            snapshot = selected_analysis.analysis_result if isinstance(selected_analysis.analysis_result, dict) else {}
            snapshot_items = snapshot.get("requirements", [])
            snapshot_codes = {
                str(item.get("requirement_id") or item.get("requirement_code")).casefold()
                for item in snapshot_items if isinstance(item, dict) and (item.get("requirement_id") or item.get("requirement_code"))
            } if isinstance(snapshot_items, list) else set()
            snapshot_titles = {
                " ".join(str(item.get("title", "")).casefold().split())
                for item in snapshot_items if isinstance(item, dict) and item.get("title")
            } if isinstance(snapshot_items, list) else set()
            selected_ids = {
                item.id for item in active + history_requirements
                if item.requirement_code.casefold() in snapshot_codes
                or " ".join(item.title.casefold().split()) in snapshot_titles
            }

        chosen_requirements = active + history_requirements
        if selected_ids is not None:
            chosen_requirements = [item for item in chosen_requirements if item.id in selected_ids]
        serialize_requirement = lambda item: {
            "id": item.id, "code": item.requirement_code, "title": item.title,
            "description": item.description, "category": item.category,
            "requirement_kind": item.requirement_kind, "priority": item.priority,
            "origin": item.origin, "status": item.status,
            "acceptance_criteria": item.acceptance_criteria or [],
            "source_text": item.source_text, "confirmation_note": item.confirmation_note,
            "created_at": item.created_at, "updated_at": item.updated_at,
        }
        requirement_values = [serialize_requirement(item) for item in chosen_requirements]
        functional = [item for item in requirement_values if item["category"] == "functional"]
        nonfunctional = [item for item in requirement_values if item["category"] == "non_functional" or item["requirement_kind"] == "NFR"]
        technical = [item for item in requirement_values if item["category"] in {"technical", "infrastructure", "security", "business"}]

        relevant_dependencies = [item for item in all_dependencies if selected_ids is None or item.requirement_id in selected_ids or item.depends_on_requirement_id in selected_ids]
        dependency_values = [{
            "id": item.id,
            "requirement_code": all_by_id[item.requirement_id].requirement_code if item.requirement_id in all_by_id else None,
            "depends_on_code": all_by_id[item.depends_on_requirement_id].requirement_code if item.depends_on_requirement_id in all_by_id else None,
            "dependency_type": item.dependency_type,
            "created_at": item.created_at,
        } for item in relevant_dependencies]

        clarifications = db.query(Clarification).filter_by(project_id=project_id).order_by(Clarification.id).all()
        if selected_ids is not None:
            selected_codes = {all_by_id[item].requirement_code for item in selected_ids if item in all_by_id}
            clarifications = [item for item in clarifications if item.requirement_id is None or item.requirement_id in selected_ids]
        else:
            selected_codes = {item.requirement_code for item in chosen_requirements}
        clarification_values = [{
            "id": item.id, "requirement_id": item.requirement_id,
            "question": item.question, "answer": item.answer,
            "category": item.category, "status": item.status,
            "created_at": item.created_at, "answered_at": item.answered_at,
        } for item in clarifications]

        analysis_values = []
        latest_result: dict[str, Any] = {}
        for item in analyses:
            result = item.analysis_result if isinstance(item.analysis_result, dict) else {}
            if not latest_result:
                latest_result = result
            overview = result.get("specification", {}).get("project_overview", {}) if isinstance(result.get("specification"), dict) else {}
            analysis_values.append({
                "id": item.id, "version": item.analysis_version,
                "intake_version": analysis_intake_version(item),
                "status": item.analysis_status, "model_provider": item.model_provider,
                "model_name": item.model_name, "created_at": item.created_at,
                "approved_at": item.approved_at,
                "objectives": result.get("objectives", []),
                "project_objective": overview.get("project_objective"),
                "requirement_changes": self._change_summary(result.get("requirement_changes", {})),
            })

        decisions = db.query(ProjectDecision).filter_by(project_id=project_id).order_by(ProjectDecision.created_at.desc()).all()
        if selected_ids is not None:
            decisions = [item for item in decisions if not item.related_requirement_codes or set(item.related_requirement_codes or []).intersection(selected_codes)]
        decision_values = [{
            "id": item.id, "analysis_id": item.analysis_id,
            "type": item.decision_type, "description": item.description,
            "reason": item.reason, "source": item.decision_source,
            "approval_status": item.approval_status, "impact": item.impact,
            "related_requirement_codes": item.related_requirement_codes or [],
            "reviewed_by": item.reviewed_by, "review_note": item.review_note,
            "created_at": item.created_at, "reviewed_at": item.reviewed_at,
        } for item in decisions]
        technologies = [item for item in decision_values if item["type"] == "technology" and item["approval_status"] == "approved"]

        objectives = latest_result.get("objectives", [])
        if not objectives and isinstance(latest_result.get("specification"), dict):
            overview = latest_result["specification"].get("project_overview", {})
            objective = overview.get("project_objective") if isinstance(overview, dict) else None
            objectives = [objective] if objective else []

        source_version = analysis_intake_version(selected_analysis) if analysis_id is not None else None
        baseline = confirmed_intake(
            db, project, required=False, version=source_version,
        ) if analysis_id is None or source_version is not None else None
        intake_context = confirmed_context(baseline) if baseline else None
        if analysis_id is None and intake_context:
            objectives = intake_context["fields"].get("objectives", [])
        intelligence = approved_report(db, project_id, baseline.version if baseline and analysis_id is None else None)
        return ProjectContextResponse(
            project={"id": project.id, "name": project.name, "description": project.description,
                     "project_type": project.project_type, "status": project.status,
                     "created_at": project.created_at, "updated_at": project.updated_at},
            objectives=objectives,
            functional_requirements=functional,
            non_functional_requirements=nonfunctional,
            technical_requirements=technical,
            dependencies=dependency_values,
            clarifications=clarification_values,
            analysis_history=analysis_values,
            decisions=decision_values,
            technology_decisions=technologies,
            confirmed_intake=intake_context,
            approved_intelligence=requirements_report_context(intelligence),
            filters_applied={"requirement_id": requirement_id, "dependency_id": dependency_id,
                             "module": module, "analysis_id": analysis_id},
        )

    @staticmethod
    def to_agent_context(context: ProjectContextResponse, *, limit: int = 20) -> str:
        """Render a bounded structured subset for an LLM/agent prompt."""
        payload = context.model_dump(mode="json")
        if context.confirmed_intake:
            payload["project"].pop("description", None)
        else:
            payload["project"]["description"] = payload["project"]["description"][:4000]
        for key in ("functional_requirements", "non_functional_requirements", "technical_requirements", "dependencies", "decisions"):
            payload[key] = payload[key][:limit]
        for key in ("functional_requirements", "non_functional_requirements", "technical_requirements"):
            for item in payload[key]:
                for field in ("title", "description", "source_text", "confirmation_note"):
                    if isinstance(item.get(field), str):
                        item[field] = item[field][:1200]
                item["acceptance_criteria"] = item.get("acceptance_criteria", [])[:8]
                for criterion in item["acceptance_criteria"]:
                    for field in ("description", "basis"):
                        if isinstance(criterion.get(field), str):
                            criterion[field] = criterion[field][:500]
        payload["clarifications"] = payload["clarifications"][-limit:]
        for item in payload["clarifications"]:
            item["question"] = item["question"][:1000]
            if item.get("answer"):
                item["answer"] = item["answer"][:1000]
        payload["analysis_history"] = payload["analysis_history"][:8]
        payload["decisions"] = payload["decisions"][:limit]
        for item in payload["decisions"]:
            for field in ("description", "reason", "impact", "review_note"):
                if isinstance(item.get(field), str):
                    item[field] = item[field][:1000]
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    @staticmethod
    def _change_summary(value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            return {}
        summary = {}
        for group in ("introduced", "modified", "removed", "duplicates", "conflicts", "affected_dependencies"):
            items = value.get(group, [])
            if isinstance(items, list):
                summary[group] = {
                    "count": len(items),
                    "items": [
                        {"description": str(item.get("description", ""))[:500],
                         "requirement_code": item.get("requirement_code"),
                         "requires_approval": bool(item.get("requires_approval", False))}
                        for item in items[:8] if isinstance(item, dict)
                    ],
                }
        return summary


project_context_manager = ProjectContextManager()
