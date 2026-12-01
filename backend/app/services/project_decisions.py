from datetime import datetime
import logging

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Project, ProjectAnalysis, ProjectDecision, Requirement
from app.models.requirement_dependency import RequirementDependency
from app.services.persistence import _next_requirement_code, require_project

logger = logging.getLogger(__name__)


def create_user_decision(db: Session, project_id: int, payload) -> ProjectDecision:
    require_project(db, project_id)
    valid_codes = {
        row.requirement_code for row in db.query(Requirement).filter_by(project_id=project_id).all()
    }
    missing = set(payload.related_requirement_codes) - valid_codes
    if missing:
        raise HTTPException(status_code=422, detail="Every related requirement must belong to this project")
    status = getattr(payload, "approval_status", "approved")
    is_approved = status == "approved"
    row = ProjectDecision(
        project_id=project_id,
        decision_type=payload.decision_type,
        description=payload.description,
        reason=payload.reason,
        decision_source="user",
        approval_status=status,
        impact=payload.impact,
        related_requirement_codes=payload.related_requirement_codes,
        reviewed_by="user" if is_approved else None,
        reviewed_at=datetime.utcnow() if is_approved else None,
    )
    db.add(row)
    try:
        db.commit()
        db.refresh(row)
        return row
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save project decision")
        raise HTTPException(status_code=500, detail="Unable to save project decision") from exc


def _find_requirement(db: Session, project_id: int, code: str | None) -> Requirement | None:
    if not code:
        return None
    if code.startswith("NEW:"):
        title = code[4:]
        return next((item for item in db.query(Requirement).filter_by(project_id=project_id).all()
                     if " ".join(item.title.casefold().split()) == " ".join(title.casefold().split())), None)
    direct = db.query(Requirement).filter_by(project_id=project_id, requirement_code=code).first()
    if direct is not None:
        return direct
    return next((item for item in db.query(Requirement).filter_by(project_id=project_id).all()
                 if item.requirement_code.casefold() == code.casefold()), None)


def _apply_change(db: Session, project_id: int, payload: dict, review_note: str | None) -> None:
    change_type = payload.get("change_type")
    before, after = payload.get("before") or {}, payload.get("after") or {}
    code = payload.get("requirement_code") or before.get("requirement_code") or before.get("requirement_id")
    if change_type == "introduced":
        kind = after.get("requirement_kind") or "REQ"
        row = Requirement(
            project_id=project_id,
            requirement_code=_next_requirement_code(db, project_id, kind),
            requirement_kind=kind,
            title=after["title"], description=after["description"],
            category=after.get("category", "unclassified"),
            priority=after.get("priority", "medium"), confidence=after.get("confidence"),
            source_text=after.get("source_text"),
            acceptance_criteria=after.get("acceptance_criteria", []),
            origin="confirmed_after_clarification",
            confirmation_note=review_note,
            status="identified",
        )
        db.add(row)
    elif change_type == "modified":
        row = _find_requirement(db, project_id, code)
        if row is None:
            raise HTTPException(status_code=409, detail="The requirement changed since this decision was proposed")
        for field in ("title", "description", "category", "priority", "requirement_kind", "confidence", "source_text"):
            if after.get(field) is not None:
                setattr(row, field, after[field])
        if "acceptance_criteria" in after:
            row.acceptance_criteria = after["acceptance_criteria"]
        row.origin = "confirmed_after_clarification"
        row.confirmation_note = review_note or row.confirmation_note
        row.status = "identified"
    elif change_type == "removed":
        row = _find_requirement(db, project_id, code)
        if row is None:
            raise HTTPException(status_code=409, detail="The requirement changed since this decision was proposed")
        row.status = "superseded"
    elif change_type == "dependency_added":
        source = _find_requirement(db, project_id, after.get("requirement_code") or after.get("requirement_title"))
        target = _find_requirement(db, project_id, after.get("depends_on_code") or after.get("depends_on_title"))
        if source is None or target is None:
            raise HTTPException(status_code=409, detail="A dependency endpoint is no longer available")
        from app.services.persistence import add_dependency
        add_dependency(db, source.id, target.id, "depends_on", commit=False)
    elif change_type == "dependency_removed":
        source = _find_requirement(db, project_id, before.get("requirement_code"))
        target = _find_requirement(db, project_id, before.get("depends_on_code"))
        if source and target:
            edge = db.query(RequirementDependency).filter_by(
                requirement_id=source.id, depends_on_requirement_id=target.id
            ).first()
            if edge:
                db.delete(edge)


def review_project_decision(
    db: Session, project_id: int, decision_id: int, approval_status: str, review_note: str | None = None,
) -> ProjectDecision:
    require_project(db, project_id)
    row = db.query(ProjectDecision).filter_by(id=decision_id, project_id=project_id).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Project decision not found")
    if row.decision_type in {"intake_baseline", "project_intelligence_report"}:
        raise HTTPException(409, "Use the dedicated intake or report workflow to review this record.")
    if row.approval_status != "pending":
        raise HTTPException(status_code=409, detail="Project decision has already been reviewed")
    try:
        if approval_status == "approved" and row.change_payload:
            _apply_change(db, project_id, row.change_payload, review_note)
        row.approval_status = approval_status
        row.reviewed_by = "user"
        row.review_note = review_note
        row.reviewed_at = datetime.utcnow()
        if row.analysis_id is not None:
            history = db.get(ProjectAnalysis, row.analysis_id)
            siblings = db.query(ProjectDecision).filter_by(
                project_id=project_id, analysis_id=row.analysis_id
            ).all()
            if history is not None and history.analysis_status == "pending_review" and all(
                item.approval_status != "pending" for item in siblings
            ):
                history.analysis_status = (
                    "reviewed_with_rejections"
                    if any(item.approval_status == "rejected" for item in siblings)
                    else "reviewed"
                )
                if history.analysis_status == "reviewed":
                    history.approved_at = datetime.utcnow()
        db.commit()
        db.refresh(row)
        return row
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to review project decision")
        raise HTTPException(status_code=500, detail="Unable to review project decision") from exc
