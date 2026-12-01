from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Clarification, Project, Requirement
from app.schemas.persistence import ClarificationAnswer, ClarificationCreate, ClarificationOut, ClarificationResolution
from app.services.persistence import require_project, save, answer_clarification, refresh_analysis_clarifications
from app.services.clarification_resolution import OPEN_CLARIFICATION_STATUSES, equivalent
from app.services.audit import record_event
from app.services.requirements_engineering import lock_project

router = APIRouter(tags=["Clarifications"])


@router.get("/projects/{project_id}/clarifications", response_model=list[ClarificationOut])
def list_clarifications(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    return db.query(Clarification).filter_by(project_id=project_id).order_by(Clarification.id).all()


@router.post("/projects/{project_id}/clarifications", response_model=ClarificationOut, status_code=status.HTTP_201_CREATED)
def create_clarification(project_id: int, payload: ClarificationCreate, db: Session = Depends(get_db)):
    require_project(db, project_id)
    db.query(Project).filter_by(id=project_id).with_for_update().first()
    if payload.requirement_id is not None:
        requirement = db.get(Requirement, payload.requirement_id)
        if requirement is None or requirement.project_id != project_id:
            raise HTTPException(status_code=422, detail="Requirement must belong to this project")
    existing = db.query(Clarification).filter_by(project_id=project_id).order_by(Clarification.id).with_for_update()
    for row in existing:
        if (row.requirement_id is None or payload.requirement_id is None or row.requirement_id == payload.requirement_id) and equivalent(row.question, payload.question):
            if row.requirement_id is None and payload.requirement_id is not None and row.status in OPEN_CLARIFICATION_STATUSES:
                row.requirement_id = payload.requirement_id
                refresh_analysis_clarifications(db, project_id)
                return save(db, row)
            refresh_analysis_clarifications(db, project_id)
            db.commit()
            db.refresh(row)
            return row
    row = Clarification(project_id=project_id, question=payload.question, category=payload.category,
                        requirement_id=payload.requirement_id)
    db.add(row)
    db.flush()
    refresh_analysis_clarifications(db, project_id)
    db.commit()
    db.refresh(row)
    return row


@router.post("/clarifications/{clarification_id}/answer", response_model=ClarificationOut)
def submit_answer(clarification_id: int, payload: ClarificationAnswer, request: Request, db: Session = Depends(get_db)):
    item = db.get(Clarification, clarification_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Clarification not found")
    if item.status == "answered":
        if item.answer == payload.answer.strip():
            return item
        raise HTTPException(status_code=409, detail="Clarification has already been answered")
    answer = payload.answer.strip()
    if not answer:
        raise HTTPException(status_code=422, detail="Clarification answer must contain text")
    principal = getattr(request.state, "orbit_principal", None) or {}
    return answer_clarification(db, item, answer, actor_id=str(principal.get("actor_id") or "local user")[:160])


@router.patch("/clarifications/{clarification_id}", response_model=ClarificationOut)
def revise_clarification(clarification_id: int, payload: ClarificationResolution, request: Request,
                         db: Session = Depends(get_db)):
    row = db.get(Clarification, clarification_id)
    if row is None:
        raise HTTPException(404, "Clarification not found.")
    lock_project(db, row.project_id)
    db.refresh(row, with_for_update=True)
    before = {"status": row.status, "answer": row.answer}
    if payload.action == "defer":
        if row.status not in OPEN_CLARIFICATION_STATUSES or row.category in {
            "engineering_conflict", "engineering_measurement", "engineering_dependency",
        }:
            raise HTTPException(409, "Only open questions without a critical engineering blocker can be deferred.")
        row.status, row.answer = "deferred", payload.reason
    else:
        if row.status not in {"closed", "deferred", "answered"}:
            raise HTTPException(409, "Only resolved questions can be reopened.")
        row.status, row.answer, row.answered_at = "unanswered", None, None
    principal = getattr(request.state, "orbit_principal", None) or {}
    record_event(db, action=f"clarification.{payload.action}", entity_type="clarification", entity_id=row.id,
                 project_id=row.project_id, actor_type="user", actor_id=str(principal.get("actor_id") or "local user")[:160],
                 category="requirements", changes={"before": before, "reason": payload.reason})
    refresh_analysis_clarifications(db, row.project_id)
    db.commit()
    db.refresh(row)
    return row
