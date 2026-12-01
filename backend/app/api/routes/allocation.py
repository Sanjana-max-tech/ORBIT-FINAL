from copy import deepcopy
from datetime import datetime
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.authorization import has_permission
from app.intelligence.allocation_engine import build_tasks, recommend_allocations
from app.llm.ollama_client import OllamaError, OllamaClient
from app.models import (
    AllocationDecision as AllocationDecisionRow,
    AllocationHistory,
    ImplementationPlan,
    ImplementationTask,
    ProjectAnalysis,
    Requirement,
    TaskDependency,
)
from app.services.persistence import require_project
from app.models.implementation_plan import ImplementationPlanArchitecture
from app.services.architecture_workflow import approved_planning_design, planning_receipt
from app.services.requirements_engineering import lock_project
from app.schemas.planning import PlanAction, PlanEdit
from app.services.project_planning import (
    analyze_saved_plan, edit_plan, generate_plan, latest_reviewed_plan,
    planning_event, source_current,
)
from app.models.implementation_plan import ImplementationPlanReview

router = APIRouter(tags=["Task Planning and Allocation"])
APPROVED_REQUIREMENT_ORIGINS = {"user_text", "llm_explicit", "confirmed_after_clarification"}


class AllocationDecisionRequest(BaseModel):
    status: Literal["approved", "rejected"]
    resource_type: Literal["human", "ai_model"] | None = None
    resource: str | None = Field(default=None, min_length=1, max_length=160)
    reason: str | None = Field(default=None, max_length=4000)
    analysis_id: int | None = Field(default=None, ge=1)
    plan_id: str | None = None

    @model_validator(mode="after")
    def validate_modified_resource(self):
        if (self.resource_type is None) != (self.resource is None):
            raise ValueError("resource_type and resource must be supplied together")
        if self.resource is not None:
            self.resource = self.resource.strip()
            if not self.resource:
                raise ValueError("resource cannot be blank")
        return self


class AllocationPlanRequest(BaseModel):
    mode: Literal["programmer", "non_programmer"] = "programmer"
    analysis_id: int | None = Field(default=None, ge=1)
    architecture_id: int | None = Field(default=None, ge=1)


def _validate_approved_analysis(analysis: ProjectAnalysis) -> dict[str, Any]:
    result = analysis.analysis_result or {}
    specification = result.get("specification") or {}
    if (analysis.analysis_status != "approved" or analysis.approved_at is None
            or specification.get("validation_status") != "approved"):
        raise HTTPException(status_code=409, detail="Approve the project specification before creating an allocation plan")
    if (result.get("readiness") or {}).get("status") != "ready_for_review":
        raise HTTPException(status_code=409, detail="Project specification needs clarification before task planning")
    return result


def _phase_rows(tasks: list[ImplementationTask]) -> list[dict[str, Any]]:
    labels = {
        "business": "Product and business", "technical": "Technical design",
        "infrastructure": "Infrastructure", "security": "Security",
        "functional": "Core implementation", "non_functional": "Quality and performance",
        "unclassified": "Unclassified requirements",
    }
    grouped: dict[str, list[str]] = {}
    for task in tasks:
        grouped.setdefault(task.category or "unclassified", []).append(task.task_code)
    return [{"phase": labels.get(category, category.title()), "task_ids": ids}
            for category, ids in grouped.items()]


def _complexity_summary(analysis: dict[str, Any]) -> dict[str, Any]:
    count = len(analysis.get("requirements", []))
    dependencies = sum(
        1 for item in analysis.get("dependencies", [])
        if item.get("origin") in APPROVED_REQUIREMENT_ORIGINS
    )
    integrations = len(analysis.get("external_integrations", []))
    level = "high" if count >= 12 or dependencies >= 8 or integrations >= 5 else (
        "medium" if count >= 5 or dependencies >= 3 or integrations >= 2 else "low")
    return {"level": level, "basis": {"confirmed_requirements": count,
            "declared_dependencies": dependencies, "external_integrations": integrations},
            "note": "Rule-based planning indicator; not an effort estimate."}


def _score_for_model(model: dict[str, Any] | None, required: list[str]) -> tuple[int | None, dict[str, Any]]:
    declared = model.get("capabilities", []) if model else []
    declared_set = {str(item).casefold() for item in declared if isinstance(item, str)}
    required_set = {str(item).casefold() for item in required}
    score = round(100 * len(required_set & declared_set) / len(required_set)) if required_set else None
    evidence = {
        "required_capabilities": sorted(required_set),
        "declared_capabilities": sorted(declared_set),
        "matched_capabilities": sorted(required_set & declared_set),
    }
    return score, evidence


def _decision_response(decision: AllocationDecisionRow | None) -> dict[str, Any] | None:
    if decision is None:
        return None
    reason = decision.allocation_reason
    if decision.approval_status == "approved":
        reason = f"{reason} Allocation approved." if reason else "Allocation approved."
    elif decision.approval_status == "rejected":
        reason = f"{reason} Allocation rejected." if reason else "Allocation rejected."
    return {
        "resource_type": decision.resource_type,
        "resource": decision.selected_resource,
        "reason": reason,
        "alternatives": decision.alternatives or [],
        "limitations": decision.limitations,
        "human_approval_required": decision.human_approval_required,
        "suitability_score": decision.suitability_score,
        "capability_evidence": decision.capability_evidence or {},
    }


def _task_response(task: ImplementationTask, dependencies: list[str], decision: AllocationDecisionRow | None):
    return {
        "task_id": task.task_code,
        "task_record_id": task.id,
        "name": task.title,
        "description": task.description,
        "requirement_ids": [task.requirement_id] if task.requirement_id is not None else [],
        "category": task.category,
        "acceptance_criteria": task.acceptance_criteria or [],
        "required_skills": task.required_skills or [],
        "required_input": task.required_input,
        "expected_output": task.expected_output,
        "dependencies": dependencies,
        "priority": task.priority,
        "complexity": task.complexity,
        "estimated_effort": None,
        "human_role": task.suggested_human_role,
        "execution_order": task.execution_order,
        "task_status": task.task_status,
        "recommendation": _decision_response(decision),
        "approval_status": decision.approval_status if decision else "pending",
    }


def _serialize_plan(db: Session, plan: ImplementationPlan) -> dict[str, Any]:
    tasks = (db.query(ImplementationTask).filter_by(plan_id=plan.id)
             .order_by(ImplementationTask.execution_order, ImplementationTask.id).all())
    task_codes = {task.id: task.task_code for task in tasks}
    edges = db.query(TaskDependency).filter_by(plan_id=plan.id).all()
    dependencies: dict[int, list[str]] = {task.id: [] for task in tasks}
    for edge in edges:
        if edge.depends_on_task_id in task_codes:
            dependencies[edge.task_id].append(task_codes[edge.depends_on_task_id])
    decisions = {
        row.task_id: row for row in db.query(AllocationDecisionRow)
        .filter(AllocationDecisionRow.task_id.in_(task_codes.keys())).all()
    } if task_codes else {}
    task_payloads = [_task_response(task, sorted(dependencies[task.id]), decisions.get(task.id)) for task in tasks]
    if plan.review:
        details = plan.review.document.get("task_details", {})
        for payload in task_payloads:
            payload.update({key: value for key, value in details.get(payload["task_id"], {}).items()
                            if key in {"estimated_effort", "architecture_refs", "requirement_codes", "objective_ids",
                                       "definition_of_done", "package_id", "package_name", "milestone_id",
                                       "milestone_name", "priority_reason", "priority_origin", "estimate_needs_review",
                                       "prior_execution"}})
    result = {
        "plan_id": plan.public_id,
        "revision": plan.revision,
        "analysis_id": plan.analysis_id,
        "architecture": planning_receipt(plan.architecture_link.architecture) if plan.architecture_link else None,
        "project_mode": plan.project_mode,
        "project_name": plan.project.name,
        "complexity": plan.complexity,
        "status": plan.status,
        "models": plan.model_snapshot or [],
        "model_registry_status": plan.model_registry_status,
        "phases": _phase_rows(tasks),
        "execution_order": [task.task_code for task in tasks],
        "tasks": task_payloads,
        "notice": plan.notice,
        "created_at": plan.created_at.isoformat() if plan.created_at else None,
        "updated_at": plan.updated_at.isoformat() if plan.updated_at else None,
    }
    if plan.review:
        _, design = approved_planning_design(db, plan.project)
        result["planning"] = analyze_saved_plan(db, plan, design)
    return result


def _get_plan(db: Session, project_id: int, analysis_id: int | None, public_id: str | None, *, lock=False):
    query = db.query(ImplementationPlan).join(ProjectAnalysis).filter(
        ImplementationPlan.project_id == project_id,
        ProjectAnalysis.project_id == project_id,
    )
    if public_id:
        query = query.filter(ImplementationPlan.public_id == public_id)
    if analysis_id is not None:
        query = query.filter(ImplementationPlan.analysis_id == analysis_id)
    if lock:
        query = query.with_for_update()
    if public_id:
        return query.first()
    return query.order_by(ProjectAnalysis.analysis_version.desc(), ImplementationPlan.revision.desc()).first()


@router.get("/models")
async def list_local_models():
    """Discover installed Ollama models and report only runtime-provided facts."""
    client = OllamaClient()
    try:
        names = await client.list_models()
        result = []
        for name in names:
            try:
                result.append(await client.model_details(name))
            except OllamaError:
                result.append({"name": name, "provider": "ollama", "available": True,
                               "capabilities": [], "details": {}, "context_window": None,
                               "limitations": "Metadata could not be verified."})
        return {"provider": "ollama", "models": result}
    except OllamaError as exc:
        raise HTTPException(status_code=503, detail=f"Ollama model registry is unavailable. {exc}") from exc


@router.post("/projects/{project_id}/allocation-plan")
async def create_allocation_plan(project_id: int, request: Request, payload: AllocationPlanRequest | None = None, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    managed = project.intake_revision is not None
    requested_architecture = payload.architecture_id if payload else None
    if managed or requested_architecture is not None:
        analysis, architecture = approved_planning_design(
            db, project, specification_id=payload.analysis_id if payload else None,
        )
        if architecture is None or (requested_architecture is not None and architecture.id != requested_architecture):
            raise HTTPException(409, "Planning requires the current approved architecture. Reload the project design.")
    else:
        query = db.query(ProjectAnalysis).filter_by(project_id=project_id)
        if payload and payload.analysis_id is not None:
            query = query.filter_by(id=payload.analysis_id)
        else:
            query = query.order_by(ProjectAnalysis.analysis_version.desc())
        analysis = query.first()
        _, architecture = approved_planning_design(db, project, specification_id=analysis.id) if analysis else (None, None)
    if analysis is None:
        raise HTTPException(status_code=409, detail="Analyze and approve the project before creating an allocation plan")
    if managed:
        plan = generate_plan(db, project_id, request=request, architecture_id=architecture.id,
                             analysis_id=analysis.id, mode=payload.mode if payload else "programmer")
        db.commit()
        return _serialize_plan(db, plan)
    result = deepcopy(_validate_approved_analysis(analysis))
    analysis_id = analysis.id
    architecture_id = architecture.id if architecture else None
    architecture_trace = planning_receipt(architecture)["traceability"] if architecture else {}

    persisted = (db.query(Requirement).filter_by(project_id=project_id)
                 .filter(Requirement.status != "superseded").all())
    by_description = {item.description.casefold().strip(): item.id for item in persisted}
    by_code = {item.requirement_code.casefold().strip(): item.id for item in persisted}
    for item in result.get("requirements", []):
        item["id"] = (by_code.get(str(item.get("requirement_id", "")).casefold().strip())
                      or by_description.get(str(item.get("description", "")).casefold().strip()))
        row = db.get(Requirement, item["id"]) if item["id"] is not None else None
        if row is None or row.project_id != project_id or row.status == "superseded":
            raise HTTPException(status_code=409, detail="A confirmed requirement is missing its persisted requirement record")
        if row.origin not in APPROVED_REQUIREMENT_ORIGINS:
            raise HTTPException(status_code=409, detail=f"Requirement {row.requirement_code} is not confirmed")

    try:
        task_specs = build_tasks(result)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    codes_by_id = {item["id"]: item["requirement_id"] for item in result.get("requirements", []) if item.get("requirement_id")}
    if architecture_id is not None:
        for task in task_specs:
            code = codes_by_id.get(task["requirement_ids"][0])
            links = architecture_trace.get(code, {})
            elements = [identifier for group in ("modules", "components", "apis", "entities", "security_controls",
                                                   "integrations", "runtime_services", "operational_controls", "decisions")
                        for identifier in links.get(group, [])]
            task["required_input"] = f"Approved architecture #{architecture_id}" + (
                f" ({', '.join(dict.fromkeys(elements))}) and approved requirement {code}." if elements
                else f" and approved requirement {code}."
            )

    db.rollback()

    try:
        names = await OllamaClient().list_models()
        registry_status = "available"
    except OllamaError:
        names = []
        registry_status = "unavailable"
    models = []
    if names:
        client = OllamaClient()
        for name in names:
            try:
                models.append(await client.model_details(name))
            except OllamaError:
                models.append({"name": name, "provider": "ollama", "available": True, "capabilities": []})
    task_specs = recommend_allocations(task_specs, models)

    try:
        # Serialize revision allocation per analysis without holding a lock over Ollama calls.
        if architecture_id is not None:
            project = lock_project(db, project_id)
            _, locked_architecture = approved_planning_design(db, project, specification_id=analysis_id)
            if locked_architecture is None or locked_architecture.id != architecture_id:
                raise HTTPException(409, "The approved architecture changed while planning. Reload and try again.")
        locked_analysis = (db.query(ProjectAnalysis).filter_by(id=analysis_id, project_id=project_id)
                           .with_for_update().first())
        if locked_analysis is None:
            raise HTTPException(status_code=409, detail="The approved analysis changed while planning")
        if not managed and requested_architecture is None and (payload is None or payload.analysis_id is None):
            latest_analysis_id = (db.query(ProjectAnalysis.id).filter_by(project_id=project_id)
                                  .order_by(ProjectAnalysis.analysis_version.desc()).limit(1).scalar())
            if latest_analysis_id != locked_analysis.id:
                raise HTTPException(status_code=409, detail="A newer analysis was created while planning; retry against the latest version")
        _validate_approved_analysis(locked_analysis)
        revision = (db.query(func.max(ImplementationPlan.revision))
                    .filter_by(analysis_id=locked_analysis.id).scalar() or 0) + 1
        plan = ImplementationPlan(
            public_id=str(uuid4()), project_id=project_id, analysis_id=locked_analysis.id,
            revision=revision, project_mode=payload.mode if payload else "programmer",
            complexity=_complexity_summary(result), status="awaiting_approval",
            model_registry_status=registry_status, model_snapshot=models,
            notice="No development tasks are executed by this API. Decisions only record allocation approval.",
        )
        db.add(plan)
        if architecture_id is not None:
            plan.architecture_link = ImplementationPlanArchitecture(architecture_id=architecture_id)
        db.flush()
        tasks_by_code = {}
        for spec in task_specs:
            requirement_id = spec["requirement_ids"][0]
            task = ImplementationTask(
                plan_id=plan.id, task_code=spec["task_id"], title=spec["name"],
                description=spec["description"], requirement_id=requirement_id,
                category=spec["category"], priority=spec["priority"], complexity=spec["complexity"],
                required_skills=spec["required_skills"], acceptance_criteria=spec["acceptance_criteria"],
                required_input=spec["required_input"], expected_output=spec["expected_output"],
                suggested_human_role=spec["human_role"], execution_order=spec["execution_order"],
                task_status="planned",
            )
            db.add(task)
            db.flush()
            tasks_by_code[task.task_code] = task

            recommendation = spec["recommendation"]
            evidence = recommendation.get("capability_evidence") or {
                "required_capabilities": spec["required_skills"], "matched_capabilities": [],
            }
            decision = AllocationDecisionRow(
                task_id=task.id, resource_type=recommendation["resource_type"],
                selected_resource=recommendation["resource"], allocation_reason=recommendation["reason"],
                capability_evidence=evidence,
                suitability_score=recommendation.get("suitability_score"),
                alternatives=recommendation.get("alternatives", []),
                limitations=recommendation.get("limitations"),
                human_approval_required=recommendation.get("human_approval_required", True),
                approval_status="pending",
            )
            db.add(decision)
            db.flush()
            db.add(AllocationHistory(
                task_id=task.id, decision_id=decision.id,
                new_resource_type=decision.resource_type, new_resource=decision.selected_resource,
                decision_action="recommended", reason="Initial recommendation generated from the approved plan.",
                approval_status="pending",
            ))

        for spec in task_specs:
            task = tasks_by_code[spec["task_id"]]
            for dependency_code in spec["dependencies"]:
                target = tasks_by_code.get(dependency_code)
                if target is None:
                    raise ValueError("Task dependency references a task outside the plan")
                db.add(TaskDependency(
                    plan_id=plan.id, task_id=task.id, depends_on_task_id=target.id,
                    dependency_type="depends_on",
                ))
        db.flush()
        response = _serialize_plan(db, plan)
        db.commit()
        return response
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        if isinstance(exc, ValueError):
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        raise


@router.get("/projects/{project_id}/allocation-plan")
def get_allocation_plan(project_id: int, analysis_id: int | None = None, plan_id: str | None = None, db: Session = Depends(get_db)):
    require_project(db, project_id)
    plan = _get_plan(db, project_id, analysis_id, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="No allocation plan exists for this project")
    return _serialize_plan(db, plan)


@router.get("/projects/{project_id}/allocation-handoff")
def get_allocation_handoff(project_id: int, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    if project.intake_revision is None:
        return {"required": False, "plan": None}
    _, design = approved_planning_design(db, project)
    plan = latest_reviewed_plan(db, project_id, approved_only=True)
    if not plan or not source_current(plan, design):
        return {"required": True, "plan": None}
    return {"required": True, "plan": _serialize_plan(db, plan)}


def _managed_plan(db, project_id, plan_id, request, permission="write"):
    principal = getattr(request.state, "orbit_principal", None)
    if not has_permission(principal, project_id, permission):
        raise HTTPException(403, f"The API key lacks {permission} permission for this project")
    project = lock_project(db, project_id)
    plan = _get_plan(db, project_id, None, plan_id, lock=True)
    if not plan or not plan.review or project.intake_revision is None:
        raise HTTPException(404, "Managed implementation plan not found")
    current = latest_reviewed_plan(db, project_id)
    if current is None or current.id != plan.id:
        raise HTTPException(409, "Only the current plan version can be changed. Reload the project.")
    return project, plan


@router.patch("/projects/{project_id}/implementation-plans/{plan_id}")
def patch_implementation_plan(project_id: int, plan_id: str, payload: PlanEdit,
                              request: Request, db: Session = Depends(get_db)):
    try:
        project, plan = _managed_plan(db, project_id, plan_id, request)
        if plan.status not in {"draft", "rejected"}:
            raise HTTPException(409, "Only a draft or rejected plan can be edited.")
        if payload.expected_revision != plan.review.edit_revision:
            raise HTTPException(409, "The plan changed since it was loaded. Reload before editing.")
        _, design = approved_planning_design(db, project, specification_id=plan.analysis_id)
        if not source_current(plan, design):
            raise HTTPException(409, "The approved architecture changed. Generate a new plan version.")
        edit_plan(db, plan, payload)
        plan.review.edit_revision += 1
        plan.status = "draft"
        planning_event(db, plan, request, "edited", _actor_id(request))
        db.commit()
        return _serialize_plan(db, plan)
    except HTTPException:
        db.rollback()
        raise


def _plan_action(project_id, plan_id, payload, request, db, action):
    permission = "approve" if action in {"approve", "reject"} else "write"
    project, plan = _managed_plan(db, project_id, plan_id, request, permission)
    if payload.expected_revision != plan.review.edit_revision:
        raise HTTPException(409, "The plan changed since it was loaded. Reload before reviewing.")
    _, design = approved_planning_design(db, project, specification_id=plan.analysis_id)
    summary = analyze_saved_plan(db, plan, design)
    actor = _actor_id(request)
    principal = getattr(request.state, "orbit_principal", None) or {}
    if principal.get("actor_type") in {"agent", "system", "automation", "service"}:
        raise HTTPException(403, "Only a human reviewer can change plan review status.")
    if action == "submit":
        if plan.status not in {"draft", "rejected"}:
            raise HTTPException(409, "Only a draft or rejected plan can be submitted.")
        if not summary["validation"]["ready"]:
            raise HTTPException(409, {"message": "Resolve the planning blockers before review.",
                                      "findings": summary["validation"]["findings"]})
        plan.status = "in_review"
    elif action == "approve":
        if plan.status != "in_review":
            raise HTTPException(409, "Submit the plan for review before approving it.")
        if not summary["validation"]["ready"]:
            raise HTTPException(409, "Plan validation must remain clear at approval time.")
        plan.status = "approved"
        plan.review.reviewer_id = actor
        plan.review.reviewed_at = datetime.utcnow()
        plan.review.review_note = payload.note
    else:
        if plan.status != "in_review":
            raise HTTPException(409, "Only a plan in review can be rejected.")
        if not payload.note or len(payload.note.strip()) < 3:
            raise HTTPException(422, "Provide a review note explaining the rejection.")
        plan.status = "rejected"
        plan.review.reviewer_id = actor
        plan.review.reviewed_at = datetime.utcnow()
        plan.review.review_note = payload.note.strip()
    planning_event(db, plan, request, action, actor, payload.note)
    db.commit()
    return _serialize_plan(db, plan)


def _actor_id(request):
    principal = getattr(request.state, "orbit_principal", None)
    actor = principal.get("actor_id") if isinstance(principal, dict) else None
    return str(actor)[:160] if actor else None


@router.post("/projects/{project_id}/implementation-plans/{plan_id}/submit")
def submit_implementation_plan(project_id: int, plan_id: str, payload: PlanAction,
                               request: Request, db: Session = Depends(get_db)):
    try: return _plan_action(project_id, plan_id, payload, request, db, "submit")
    except HTTPException: db.rollback(); raise


@router.post("/projects/{project_id}/implementation-plans/{plan_id}/approve")
def approve_implementation_plan(project_id: int, plan_id: str, payload: PlanAction,
                                request: Request, db: Session = Depends(get_db)):
    try: return _plan_action(project_id, plan_id, payload, request, db, "approve")
    except HTTPException: db.rollback(); raise


@router.post("/projects/{project_id}/implementation-plans/{plan_id}/reject")
def reject_implementation_plan(project_id: int, plan_id: str, payload: PlanAction,
                               request: Request, db: Session = Depends(get_db)):
    try: return _plan_action(project_id, plan_id, payload, request, db, "reject")
    except HTTPException: db.rollback(); raise


@router.get("/projects/{project_id}/allocation-plans")
def list_allocation_plans(project_id: int, analysis_id: int | None = None, db: Session = Depends(get_db)):
    require_project(db, project_id)
    query = db.query(ImplementationPlan).join(ProjectAnalysis).filter(
        ImplementationPlan.project_id == project_id,
        ProjectAnalysis.project_id == project_id,
    )
    if analysis_id is not None:
        query = query.filter_by(analysis_id=analysis_id)
    return [_serialize_plan(db, item) for item in query.order_by(
        ProjectAnalysis.analysis_version.desc(), ImplementationPlan.revision.desc()
    ).all()]


@router.get("/projects/{project_id}/allocation-plans/{plan_id}")
def get_individual_plan(project_id: int, plan_id: str, db: Session = Depends(get_db)):
    require_project(db, project_id)
    plan = _get_plan(db, project_id, None, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Allocation plan not found")
    return _serialize_plan(db, plan)


@router.get("/projects/{project_id}/allocation-plans/{plan_id}/tasks/{task_code}")
def get_plan_task(project_id: int, plan_id: str, task_code: str, db: Session = Depends(get_db)):
    require_project(db, project_id)
    plan = _get_plan(db, project_id, None, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Allocation plan not found")
    task = db.query(ImplementationTask).filter_by(plan_id=plan.id, task_code=task_code).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    dependencies = db.query(TaskDependency).filter_by(plan_id=plan.id, task_id=task.id).all()
    target_ids = [item.depends_on_task_id for item in dependencies]
    targets = db.query(ImplementationTask).filter(ImplementationTask.id.in_(target_ids)).all() if target_ids else []
    decision = db.query(AllocationDecisionRow).filter_by(task_id=task.id).first()
    return _task_response(task, sorted(item.task_code for item in targets), decision)


@router.get("/projects/{project_id}/allocation-plans/{plan_id}/tasks/{task_code}/history")
def get_task_allocation_history(project_id: int, plan_id: str, task_code: str, db: Session = Depends(get_db)):
    require_project(db, project_id)
    plan = _get_plan(db, project_id, None, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="Allocation plan not found")
    task = db.query(ImplementationTask).filter_by(plan_id=plan.id, task_code=task_code).first()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return [{
        "decision_id": item.decision_id,
        "previous_resource_type": item.previous_resource_type,
        "previous_resource": item.previous_resource,
        "new_resource_type": item.new_resource_type,
        "new_resource": item.new_resource,
        "decision_action": item.decision_action,
        "reason": item.reason,
        "approval_status": item.approval_status,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    } for item in db.query(AllocationHistory).filter_by(task_id=task.id).order_by(AllocationHistory.created_at, AllocationHistory.id).all()]


@router.patch("/projects/{project_id}/allocation-plan/tasks/{task_code}/decision")
def decide_allocation(project_id: int, task_code: str, payload: AllocationDecisionRequest, db: Session = Depends(get_db)):
    require_project(db, project_id)
    try:
        plan = _get_plan(db, project_id, payload.analysis_id, payload.plan_id, lock=True)
        if plan is None:
            raise HTTPException(status_code=404, detail="Allocation plan not found")
        if plan.review and plan.status != "approved":
            raise HTTPException(409, "Approve the implementation plan before reviewing task allocations.")
        task = (db.query(ImplementationTask).filter_by(plan_id=plan.id, task_code=task_code)
                .with_for_update().first())
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        decision = (db.query(AllocationDecisionRow).filter_by(task_id=task.id)
                    .with_for_update().first())
        if decision is None:
            raise HTTPException(status_code=409, detail="Task has no allocation recommendation")

        previous_type, previous_resource = decision.resource_type, decision.selected_resource
        if payload.resource_type and payload.resource:
            if payload.resource_type == "ai_model" and payload.resource not in {
                item.get("name") for item in (plan.model_snapshot or []) if item.get("available")
            }:
                raise HTTPException(status_code=422, detail="The selected AI model is not currently available in this plan")
            decision.resource_type = payload.resource_type
            decision.selected_resource = payload.resource
            if payload.resource_type == "ai_model":
                decision.suitability_score, decision.capability_evidence = _score_for_model(
                    next((item for item in (plan.model_snapshot or []) if item.get("name") == payload.resource), None),
                    task.required_skills or [],
                )
                decision.capability_evidence["user_selected"] = True
            else:
                decision.suitability_score = None
                decision.capability_evidence = {"user_selected": True, "basis": "Human role selected by reviewer."}
        changed = (previous_type != decision.resource_type or previous_resource != decision.selected_resource)
        if payload.reason:
            decision.allocation_reason = payload.reason
        decision.approval_status = payload.status
        action = "modified" if changed else payload.status
        db.add(AllocationHistory(
            task_id=task.id, decision_id=decision.id,
            previous_resource_type=previous_type, previous_resource=previous_resource,
            new_resource_type=decision.resource_type, new_resource=decision.selected_resource,
            decision_action=action,
            reason=payload.reason or ("Allocation changed by reviewer." if changed else None),
            approval_status=payload.status,
        ))
        statuses = [item.approval_status for item in db.query(AllocationDecisionRow)
                    .join(ImplementationTask, ImplementationTask.id == AllocationDecisionRow.task_id)
                    .filter(ImplementationTask.plan_id == plan.id).all()]
        if not plan.review:
            plan.status = "rejected" if "rejected" in statuses else (
                "approved" if statuses and all(value == "approved" for value in statuses) else "awaiting_approval")
        db.flush()
        response = _task_response(task, [
            target.task_code for target in db.query(ImplementationTask)
            .join(TaskDependency, TaskDependency.depends_on_task_id == ImplementationTask.id)
            .filter(TaskDependency.plan_id == plan.id, TaskDependency.task_id == task.id).all()
        ], decision)
        db.commit()
        return response
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
