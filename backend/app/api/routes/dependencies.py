from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.services.persistence import add_dependency
from app.models import Requirement
from app.models.requirement_dependency import RequirementDependency
from app.services.requirements_engineering import lock_project
from app.services.audit import record_event

router = APIRouter(prefix="/requirements", tags=["Requirement Dependencies"])


@router.post("/{requirement_id}/dependencies", status_code=status.HTTP_201_CREATED)
def create_dependency(requirement_id: int, depends_on_requirement_id: int, request: Request,
                      dependency_type: str = "depends_on", db: Session = Depends(get_db)):
    item = add_dependency(db, requirement_id, depends_on_requirement_id, dependency_type, commit=False)
    row = db.get(Requirement, requirement_id)
    principal = getattr(request.state, "orbit_principal", None) or {}
    record_event(db, action="requirement.dependency_confirmed", entity_type="requirement", entity_id=requirement_id,
                 project_id=row.project_id, actor_type="user", actor_id=str(principal.get("actor_id") or "local user")[:160],
                 category="requirements", metadata={"dependency_id": item.id, "prerequisite": depends_on_requirement_id})
    db.commit()
    return {"id": item.id, "requirement_id": item.requirement_id, "depends_on_requirement_id": item.depends_on_requirement_id, "dependency_type": item.dependency_type, "created_at": item.created_at}


@router.delete("/{requirement_id}/dependencies/{dependency_id}", status_code=204)
def delete_dependency(requirement_id: int, dependency_id: int, request: Request, db: Session = Depends(get_db)):
    requirement = db.get(Requirement, requirement_id)
    if requirement is None:
        raise HTTPException(404, "Requirement not found.")
    lock_project(db, requirement.project_id)
    edge = db.query(RequirementDependency).filter_by(id=dependency_id, requirement_id=requirement_id).with_for_update().first()
    if edge is None:
        raise HTTPException(404, "Dependency not found.")
    principal = getattr(request.state, "orbit_principal", None) or {}
    record_event(db, action="requirement.dependency_removed", entity_type="requirement", entity_id=requirement_id,
                 project_id=requirement.project_id, actor_type="user", actor_id=str(principal.get("actor_id") or "local user")[:160],
                 category="requirements", metadata={"dependency_id": edge.id, "prerequisite": edge.depends_on_requirement_id})
    db.delete(edge)
    db.commit()
