"""Frontend entry points for bounded OpenHands code editing."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.routes.agents import _out
from app.database.session import get_db
from app.models import AgentDefinition, AgentExecution, ArchitectureDesign, ImplementationPlan, ImplementationTask, Project, ProjectAnalysis, Requirement
from app.services.coding import apply_coding, run_coding, start_coding
from app.services.delivery import delivery_status, run_checks, start_preview, stop_preview
from app.services.audit import record_event

router = APIRouter(prefix="/projects/{project_id}/development", tags=["Development"])


class CodingRequest(BaseModel):
    task: str = Field(min_length=20, max_length=12000)
    files: list[str] = Field(min_length=1, max_length=8)
    model: str | None = Field(default=None, min_length=1, max_length=120)


def actor_for(request):
    principal = getattr(request.state, "orbit_principal", None)
    return str((principal or {}).get("actor_id") or "local-operator")[:160]


@router.get("/coding-runs")
def list_runs(project_id: int, db: Session = Depends(get_db)):
    rows = db.query(AgentExecution).join(AgentDefinition).filter(AgentExecution.project_id == project_id, AgentDefinition.slug == "openhands-coder").order_by(AgentExecution.id.desc()).limit(30).all()
    return [_out(row) for row in rows]


@router.post("/coding-runs", status_code=201)
def create_run(project_id: int, payload: CodingRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    execution = start_coding(db, project_id, payload.task, list(dict.fromkeys(payload.files)), actor_for(request), model=payload.model)
    background.add_task(run_coding, execution.id)
    return _out(execution)


@router.post("/coding-runs/{execution_id}/apply")
def apply_run(project_id: int, execution_id: int, request: Request, db: Session = Depends(get_db)):
    return _out(apply_coding(db, project_id, execution_id, actor_for(request)))


@router.get("/delivery")
def get_delivery(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    return {**delivery_status(project_id), "project_status": project.status}


@router.post("/checks")
def check_project(project_id: int, request: Request, db: Session = Depends(get_db)):
    result = run_checks(project_id)
    record_event(db, project_id=project_id, category="testing", action="project.checks.completed", entity_type="project", entity_id=project_id, actor_type="user", actor_id=actor_for(request), metadata={"passed": result["checks"]["passed"], "count": result["checks"]["count"]})
    db.commit()
    return result


@router.post("/preview/start")
def open_preview(project_id: int, request: Request, db: Session = Depends(get_db)):
    result = start_preview(project_id)
    record_event(db, project_id=project_id, category="deployment", action="project.preview.started", entity_type="project", entity_id=project_id, actor_type="user", actor_id=actor_for(request))
    db.commit()
    return result


@router.post("/preview/stop")
def close_preview(project_id: int):
    return stop_preview(project_id)


@router.post("/complete")
def finish_project(project_id: int, request: Request, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found")
    result = delivery_status(project_id)
    if not result["checks_current"] or not result["preview"] or not result["preview"]["running"] or not result["preview"]["current"]:
        raise HTTPException(409, "Pass checks and start the current local app before finishing the project")
    specification = db.query(ProjectAnalysis).filter_by(project_id=project_id).order_by(ProjectAnalysis.id.desc()).first()
    architecture = db.query(ArchitectureDesign).filter_by(project_id=project_id).order_by(ArchitectureDesign.id.desc()).first()
    plan = db.query(ImplementationPlan).filter_by(project_id=project_id).order_by(ImplementationPlan.id.desc()).first()
    if not specification or specification.analysis_status != "approved" or not architecture or architecture.status != "approved" or not plan or plan.status != "approved":
        raise HTTPException(409, "Approve the current specification, architecture and allocations before finishing")
    if architecture.source_specification_id != specification.id or plan.analysis_id != specification.id:
        raise HTTPException(409, "The design and plan must match the approved specification")
    tasks = db.query(ImplementationTask).filter_by(plan_id=plan.id).all()
    if not tasks or any(task.task_status != "completed" for task in tasks):
        raise HTTPException(409, "Complete and review all implementation tasks before finishing")
    coding = db.query(AgentExecution).join(AgentDefinition).filter(AgentExecution.project_id == project_id, AgentDefinition.slug == "openhands-coder").order_by(AgentExecution.id.desc()).first()
    if coding and coding.status != "completed":
        raise HTTPException(409, "Review and complete the latest coding run before finishing")
    # Older approvals stored validation in the document only. Repair matching
    # requirement rows without approving later additions or superseded history.
    approved_requirements = (specification.analysis_result or {}).get("requirements", [])
    for requirement in db.query(Requirement).filter(
        Requirement.project_id == project_id, Requirement.status == "identified"
    ).all():
        for approved in approved_requirements:
            if (approved.get("requirement_id") == requirement.requirement_code
                    and approved.get("title") == requirement.title
                    and approved.get("description") == requirement.description):
                requirement.status = "validated"
                break
    project.status = "completed"
    record_event(db, project_id=project_id, category="project", action="project.completed", entity_type="project", entity_id=project_id, actor_type="user", actor_id=actor_for(request), metadata={"test_count": result["checks"]["count"], "source_revision": result["source_revision"]})
    db.commit()
    return {**result, "project_status": "completed"}
