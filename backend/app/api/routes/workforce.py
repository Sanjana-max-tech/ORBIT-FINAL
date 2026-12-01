"""Project workforce, employee directory, and assignment lifecycle APIs."""
from datetime import date, datetime, timedelta
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import has_permission
from app.database.session import get_db
from app.models import AllocationDecision, ImplementationPlan, ImplementationTask, Project, TaskDependency
from app.models.workforce import (
    WorkforceActiveAssignment,
    WorkforceAssignment,
    WorkforceAssignmentEvent,
    WorkforceEmployee,
    WorkforceLeave,
    WorkforceMember,
    WorkforceProjectSettings,
)
from app.services.persistence import require_project
from app.services.workforce import (
    DEFAULT_SCORING_WEIGHTS,
    ACTIVE_ASSIGNMENT_STATUSES,
    capacity_summary,
    dependency_readiness,
    recommendations,
    validate_transition,
)
from app.services.project_planning import verify_task_allocation


router = APIRouter(prefix="/projects/{project_id}/workforce", tags=["Workforce Allocation"])
directory_router = APIRouter(prefix="/workforce", tags=["Workforce Directory"])


class EmployeeInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    actor_id: str | None = Field(default=None, min_length=1, max_length=160)
    role: str | None = Field(default=None, max_length=120)
    skills: list[str] = Field(default_factory=list)
    skill_proficiency: dict[str, int] = Field(default_factory=dict)
    relevant_experience_years: int | None = Field(default=None, ge=0, le=80)
    weekly_capacity: int = Field(default=40, ge=0, le=80)
    active: bool = True

    @field_validator("name", "actor_id", "role", mode="before")
    @classmethod
    def strip_optional_text(cls, value, info: ValidationInfo):
        if not isinstance(value, str):
            return value
        value = value.strip()
        return value or (None if info.field_name in {"actor_id", "role"} else value)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if value is None:
            return None
        normalized = value.strip().casefold()
        if not normalized:
            return None
        if len(normalized) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("A valid email address is required")
        return normalized

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, skills):
        cleaned = [item.strip() for item in skills if isinstance(item, str)]
        if len(cleaned) != len(skills) or any(not item for item in cleaned):
            raise ValueError("Skills must be non-empty and unique")
        if len({item.casefold() for item in cleaned}) != len(cleaned):
            raise ValueError("Skills must be non-empty and unique")
        return sorted(cleaned, key=str.casefold)

    @model_validator(mode="after")
    def validate_proficiency(self):
        skill_keys = {item.casefold() for item in self.skills}
        if any(key.casefold() not in skill_keys for key in self.skill_proficiency):
            raise ValueError("Proficiency can only be set for listed skills")
        if any(not 1 <= value <= 5 for value in self.skill_proficiency.values()):
            raise ValueError("Skill proficiency must be between 1 and 5")
        return self


class EmployeeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    actor_id: str | None = Field(default=None, max_length=160)
    role: str | None = Field(default=None, max_length=120)
    relevant_experience_years: int | None = Field(default=None, ge=0, le=80)
    weekly_capacity: int | None = Field(default=None, ge=0, le=80)
    active: bool | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if value is None:
            return None
        normalized = value.strip().casefold()
        if not normalized:
            return None
        if len(normalized) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized):
            raise ValueError("A valid email address is required")
        return normalized

    @field_validator("name", "actor_id", "role", mode="before")
    @classmethod
    def strip_text(cls, value, info: ValidationInfo):
        if not isinstance(value, str):
            return value
        value = value.strip()
        return value or (None if info.field_name in {"actor_id", "role"} else value)


class SkillUpdate(BaseModel):
    skills: list[str]
    skill_proficiency: dict[str, int] = Field(default_factory=dict)

    @field_validator("skills")
    @classmethod
    def unique_skills(cls, values):
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized) or len({value.casefold() for value in normalized}) != len(normalized):
            raise ValueError("Skills must be non-empty and unique")
        return normalized

    @model_validator(mode="after")
    def validate_levels(self):
        keys = {value.casefold() for value in self.skills}
        if any(key.casefold() not in keys for key in self.skill_proficiency):
            raise ValueError("Proficiency can only be set for listed skills")
        if any(not 1 <= value <= 5 for value in self.skill_proficiency.values()):
            raise ValueError("Skill proficiency must be between 1 and 5")
        return self


class DateRange(BaseModel):
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def check_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after start date")
        day_count = (self.end_date - self.start_date).days
        if day_count > 3650:
            raise ValueError("Scheduling date range cannot exceed ten years")
        if not any(day.weekday() < 5 for day in (self.start_date + timedelta(days=offset) for offset in range(day_count + 1))):
            raise ValueError("Scheduling dates must include at least one weekday")
        return self


class LeaveInput(DateRange):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def non_empty_leave_reason(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A meaningful leave reason is required")
        return value


class LeaveUpdate(BaseModel):
    start_date: date | None = None
    end_date: date | None = None
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def clean_leave_reason(cls, value):
        if value is None:
            return value
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A meaningful leave reason is required")
        return value


class SuggestInput(DateRange):
    estimated_hours: int = Field(gt=0, le=1000)


class AssignmentInput(SuggestInput):
    employee_id: int = Field(gt=0)


class ReassignmentInput(AssignmentInput):
    reason: str = Field(min_length=10, max_length=1000)


class WeightsInput(BaseModel):
    skill: float = Field(ge=0, le=100)
    availability: float = Field(ge=0, le=100)
    experience: float = Field(ge=0, le=100)
    workload: float = Field(ge=0, le=100)
    familiarity: float = Field(ge=0, le=100)

    @model_validator(mode="after")
    def weights_sum_to_100(self):
        if abs(sum(self.model_dump().values()) - 100) > 0.001:
            raise ValueError("Recommendation weights must sum to 100")
        return self


class ProgressInput(BaseModel):
    progress_percent: int = Field(ge=0, le=100)
    note: str = Field(min_length=1, max_length=2000)
    actual_hours: int | None = Field(default=None, ge=0, le=100000)

    @field_validator("note")
    @classmethod
    def non_empty_note(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("A progress note is required")
        return value


class BlockerInput(BaseModel):
    description: str = Field(min_length=10, max_length=2000)

    @field_validator("description")
    @classmethod
    def meaningful_blocker(cls, value):
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Blocker description must contain at least 10 non-space characters")
        return value


class ReviewNote(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)

    @field_validator("reason")
    @classmethod
    def non_empty_reason(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError("A meaningful reason is required")
        return value


class CompletionEvidence(BaseModel):
    evidence: str | None = Field(default=None, min_length=3, max_length=4000)

    @field_validator("evidence")
    @classmethod
    def clean_evidence(cls, value):
        value = value.strip() if value is not None else None
        if value is not None and len(value) < 3:
            raise ValueError("Completion evidence must contain at least 3 non-space characters")
        return value


class ProposalReviewInput(ReviewNote):
    capacity_override_reason: str | None = Field(default=None, min_length=10, max_length=1000)

    @field_validator("capacity_override_reason")
    @classmethod
    def clean_override_reason(cls, value):
        return value.strip() if value is not None else None


def actor_id_for(request: Request) -> str | None:
    principal = getattr(request.state, "orbit_principal", None)
    value = principal.get("actor_id") if isinstance(principal, dict) else None
    return str(value)[:160] if value else None


def require_project_permission(request: Request, project_id: int, permission: str):
    principal = getattr(request.state, "orbit_principal", None)
    if not has_permission(principal, project_id, permission):
        raise HTTPException(403, f"The API key lacks {permission} permission for this project")


def employee_response(employee: WorkforceEmployee, *, include_actor_id: bool = False) -> dict:
    response = {
        "id": employee.id,
        "name": employee.name,
        "email": employee.email,
        "role": employee.role,
        "skills": employee.skills or [],
        "skill_proficiency": employee.skill_proficiency or {},
        "relevant_experience_years": employee.relevant_experience_years,
        "weekly_capacity": employee.weekly_capacity,
        "active": bool(employee.active),
        "identity_linked": bool(employee.email or employee.actor_id),
    }
    if include_actor_id:
        response["actor_id"] = employee.actor_id
    return response


def _get_project_task(
    db: Session,
    project_id: int,
    task_id: int,
    *,
    lock: bool = False,
    require_approved: bool = True,
) -> ImplementationTask:
    query = (
        db.query(ImplementationTask)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(ImplementationTask.id == task_id, ImplementationPlan.project_id == project_id)
    )
    if lock:
        query = query.with_for_update()
    task = query.first()
    if task is None:
        raise HTTPException(404, "Task not found in this project")
    plan = db.get(ImplementationPlan, task.plan_id)
    if plan is None:
        raise HTTPException(404, "Task not found in this project")
    if require_approved and plan.status != "approved":
        raise HTTPException(409, "Implementation plan must be approved")
    project = db.get(Project, project_id)
    if require_approved and project is not None and project.intake_revision is not None:
        from app.services.project_planning import allocation_plan
        current = allocation_plan(db, project)
        if current is None or current.id != plan.id:
            raise HTTPException(409, "Only the current approved implementation plan can enter Workforce.")
    return task


def _record_event(
    db: Session,
    assignment: WorkforceAssignment,
    actor_id: str | None,
    event_type: str,
    *,
    from_status: str | None = None,
    to_status: str | None = None,
    progress_percent: int | None = None,
    note: str | None = None,
    reason: str | None = None,
):
    db.add(WorkforceAssignmentEvent(
        assignment_id=assignment.id,
        task_id=assignment.task_id,
        actor_id=actor_id,
        event_type=event_type,
        from_status=from_status,
        to_status=to_status,
        progress_percent=progress_percent,
        note=note,
        reason=reason,
    ))


def _set_task_status(task: ImplementationTask, assignment_status: str):
    # Assignment lifecycle is the detailed record; task_status remains the
    # project planner's synchronized summary used by dependency checks.
    mapping = {
        "in_progress": "in_progress",
        "blocked": "blocked",
        "in_review": "in_review",
        "changes_requested": "in_progress",
        "completed": "completed",
        "cancelled": "planned",
    }
    if assignment_status in mapping:
        task.task_status = mapping[assignment_status]


def _assignment_for_update(db: Session, project_id: int, assignment_id: int):
    reference = db.query(WorkforceAssignment).filter_by(id=assignment_id).first()
    if reference is None:
        raise HTTPException(404, "Assignment not found")
    task = _get_project_task(db, project_id, reference.task_id, lock=True, require_approved=False)
    assignment = (
        db.query(WorkforceAssignment)
        .filter_by(id=assignment_id, task_id=task.id)
        .with_for_update()
        .first()
    )
    if assignment is None:
        raise HTTPException(404, "Assignment not found")
    active_slot = (
        db.query(WorkforceActiveAssignment)
        .filter_by(task_id=task.id, assignment_id=assignment.id)
        .with_for_update()
        .first()
    )
    if active_slot is None:
        raise HTTPException(409, "Assignment is no longer active")
    return task, assignment, active_slot


def _require_assignment_actor(request: Request, project_id: int, assignment: WorkforceAssignment, db: Session):
    principal = getattr(request.state, "orbit_principal", None)
    if has_permission(principal, project_id, "approve"):
        return
    actor_id = actor_id_for(request)
    employee = db.get(WorkforceEmployee, assignment.employee_id)
    if not actor_id or employee is None or employee.actor_id != actor_id:
        raise HTTPException(403, "Only the assigned developer or an approver can perform this action")


def _assignment_response(
    assignment: WorkforceAssignment,
    task: ImplementationTask,
    employee: WorkforceEmployee,
    readiness: dict | None = None,
) -> dict:
    return {
        "assignment_id": assignment.id,
        "task_id": task.id,
        "task_code": task.task_code,
        "task_title": task.title,
        "priority": task.priority,
        "employee_id": employee.id,
        "employee_name": employee.name,
        "status": assignment.status,
        "progress_percent": assignment.progress_percent,
        "progress_note": assignment.progress_note,
        "blocker_description": assignment.blocker_description,
        "start_date": assignment.start_date,
        "end_date": assignment.end_date,
        "estimated_hours": assignment.estimated_hours,
        "actual_hours": assignment.actual_hours or 0,
        "completion_evidence": assignment.completion_evidence,
        "created_at": assignment.created_at,
        "updated_at": assignment.updated_at,
        "started_at": assignment.started_at,
        "submitted_at": assignment.submitted_at,
        "completed_at": assignment.completed_at,
        "reviewed_by": assignment.reviewed_by,
        "reviewed_at": assignment.reviewed_at,
        "review_note": assignment.review_note,
        "capacity_override_reason": assignment.capacity_override_reason,
        "dependency_readiness": readiness or {"state": "unknown", "ready": False},
    }


@directory_router.post("/employees")
def create_employee(body: EmployeeInput, db: Session = Depends(get_db)):
    employee = WorkforceEmployee(**body.model_dump())
    db.add(employee)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee identity already exists") from None
    db.refresh(employee)
    return employee_response(employee, include_actor_id=True)


@directory_router.get("/employees")
def list_employee_directory(active: bool | None = None, db: Session = Depends(get_db)):
    query = db.query(WorkforceEmployee)
    if active is not None:
        query = query.filter_by(active=active)
    return [employee_response(item, include_actor_id=True) for item in query.order_by(WorkforceEmployee.name, WorkforceEmployee.id).all()]


@directory_router.get("/employees/{employee_id}")
def get_employee(employee_id: int, db: Session = Depends(get_db)):
    employee = db.get(WorkforceEmployee, employee_id)
    if employee is None:
        raise HTTPException(404, "Employee not found")
    return employee_response(employee, include_actor_id=True)


@directory_router.patch("/employees/{employee_id}")
def update_employee(employee_id: int, body: EmployeeUpdate, db: Session = Depends(get_db)):
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    if employee is None:
        raise HTTPException(404, "Employee not found")
    if body.active is False:
        active_assignment = (
            db.query(WorkforceAssignment.id)
            .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
            .filter(WorkforceAssignment.employee_id == employee_id)
            .with_for_update()
            .first()
        )
        if active_assignment:
            raise HTTPException(409, "An employee with active assignments cannot be deactivated")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(employee, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee identity already exists") from None
    db.refresh(employee)
    return employee_response(employee, include_actor_id=True)


@directory_router.put("/employees/{employee_id}/skills")
def update_employee_skills(employee_id: int, body: SkillUpdate, db: Session = Depends(get_db)):
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    if employee is None:
        raise HTTPException(404, "Employee not found")
    employee.skills = body.skills
    employee.skill_proficiency = body.skill_proficiency
    db.commit()
    return employee_response(employee)


@directory_router.get("/employees/{employee_id}/projects")
def employee_projects(employee_id: int, db: Session = Depends(get_db)):
    employee = db.get(WorkforceEmployee, employee_id)
    if employee is None:
        raise HTTPException(404, "Employee not found")
    return [
        {"project_id": member.project_id}
        for member in db.query(WorkforceMember).filter_by(employee_id=employee_id).order_by(WorkforceMember.project_id).all()
    ]


@directory_router.get("/employees/{employee_id}/assignments")
def employee_assignment_history(employee_id: int, db: Session = Depends(get_db)):
    employee = db.get(WorkforceEmployee, employee_id)
    if employee is None:
        raise HTTPException(404, "Employee not found")
    rows = (
        db.query(WorkforceAssignment, ImplementationTask, ImplementationPlan)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(WorkforceAssignment.employee_id == employee_id)
        .order_by(WorkforceAssignment.created_at.desc(), WorkforceAssignment.id.desc())
        .all()
    )
    return [
        {
            "assignment_id": assignment.id,
            "project_id": plan.project_id,
            "task_id": task.id,
            "task_code": task.task_code,
            "task_title": task.title,
            "status": assignment.status,
            "start_date": assignment.start_date,
            "end_date": assignment.end_date,
            "estimated_hours": assignment.estimated_hours,
            "progress_percent": assignment.progress_percent,
            "created_at": assignment.created_at,
        }
        for assignment, task, plan in rows
    ]


@router.post("/employees")
def create_project_employee(project_id: int, body: EmployeeInput, db: Session = Depends(get_db)):
    """Compatibility endpoint: create a profile and its first project membership."""
    require_project(db, project_id)
    employee = WorkforceEmployee(**body.model_dump())
    db.add(employee)
    try:
        db.flush()
        db.add(WorkforceMember(project_id=project_id, employee_id=employee.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee identity already exists") from None
    db.refresh(employee)
    return {"employee_id": employee.id, "employee": employee_response(employee)}


@router.get("/employees")
def list_project_employees(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    memberships = db.query(WorkforceMember).filter_by(project_id=project_id).all()
    result = []
    for member in memberships:
        employee = db.get(WorkforceEmployee, member.employee_id)
        if employee:
            result.append(employee_response(employee))
    return sorted(result, key=lambda item: (item["name"].casefold(), item["id"]))


@router.post("/employees/{employee_id}/membership")
def add_project_membership(project_id: int, employee_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    if employee is None:
        raise HTTPException(404, "Employee not found")
    if not employee.active:
        raise HTTPException(409, "Inactive employees cannot be added to a project")
    db.add(WorkforceMember(project_id=project_id, employee_id=employee_id))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Employee is already a project member") from None
    return {"project_id": project_id, "employee_id": employee_id, "status": "active"}


@router.delete("/employees/{employee_id}/membership")
def remove_project_membership(project_id: int, employee_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    member = db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee_id).with_for_update().first()
    if employee is None or member is None:
        raise HTTPException(404, "Employee is not a member of this project")
    active_assignment = (
        db.query(WorkforceAssignment.id)
        .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(ImplementationPlan.project_id == project_id, WorkforceAssignment.employee_id == employee_id)
        .first()
    )
    if active_assignment:
        raise HTTPException(409, "Active assignments must be completed, cancelled, or reassigned first")
    db.delete(member)
    db.commit()
    return {"project_id": project_id, "employee_id": employee_id, "status": "removed"}


@router.post("/employees/{employee_id}/leave")
def add_leave(project_id: int, employee_id: int, body: LeaveInput, request: Request, db: Session = Depends(get_db)):
    require_project(db, project_id)
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    if employee is None or not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee_id).with_for_update().first():
        raise HTTPException(404, "Employee is not on the project")
    conflicting_assignment = (
        db.query(WorkforceAssignment.id)
        .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
        .filter(
            WorkforceAssignment.employee_id == employee_id,
            WorkforceAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
            WorkforceAssignment.start_date <= body.end_date,
            WorkforceAssignment.end_date >= body.start_date,
        )
        .with_for_update()
        .first()
    )
    if conflicting_assignment:
        raise HTTPException(409, "Approved leave cannot overlap an active assignment")
    leave = WorkforceLeave(
        employee_id=employee_id,
        start_date=body.start_date,
        end_date=body.end_date,
        reason=body.reason.strip(),
        created_by=actor_id_for(request),
    )
    db.add(leave)
    try:
        db.flush()
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Leave record conflicts with workforce data") from None
    return {"leave_id": leave.id, "status": "approved"}


@router.get("/employees/{employee_id}/leave")
def list_leave(project_id: int, employee_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    if not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee_id).first():
        raise HTTPException(404, "Employee is not on the project")
    return [
        {"id": item.id, "start_date": item.start_date, "end_date": item.end_date,
         "status": item.status, "reason": item.reason, "created_by": item.created_by}
        for item in db.query(WorkforceLeave).filter_by(employee_id=employee_id).order_by(WorkforceLeave.start_date).all()
    ]


@router.patch("/employees/{employee_id}/leave/{leave_id}")
def update_leave(project_id: int, employee_id: int, leave_id: int, body: LeaveUpdate, db: Session = Depends(get_db)):
    require_project(db, project_id)
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    member = db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee_id).first()
    leave = db.query(WorkforceLeave).filter_by(id=leave_id, employee_id=employee_id).with_for_update().first()
    if employee is None or member is None or leave is None:
        raise HTTPException(404, "Leave period not found for this project employee")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("start_date") is not None:
        leave.start_date = changes["start_date"]
    if changes.get("end_date") is not None:
        leave.end_date = changes["end_date"]
    if changes.get("reason") is not None:
        leave.reason = changes["reason"]
    if leave.end_date < leave.start_date:
        raise HTTPException(422, "End date must be on or after start date")
    if leave.status == "approved":
        overlapping = (
            db.query(WorkforceAssignment.id)
            .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
            .filter(
                WorkforceAssignment.employee_id == employee_id,
                WorkforceAssignment.status.in_(ACTIVE_ASSIGNMENT_STATUSES),
                WorkforceAssignment.start_date <= leave.end_date,
                WorkforceAssignment.end_date >= leave.start_date,
            )
            .with_for_update()
            .first()
        )
        if overlapping:
            raise HTTPException(409, "Approved leave cannot overlap an active assignment")
    db.commit()
    return {"id": leave.id, "start_date": leave.start_date, "end_date": leave.end_date, "status": leave.status, "reason": leave.reason}


@router.post("/employees/{employee_id}/leave/{leave_id}/cancel")
def cancel_leave(project_id: int, employee_id: int, leave_id: int, body: ReviewNote, request: Request, db: Session = Depends(get_db)):
    require_project(db, project_id)
    employee = db.query(WorkforceEmployee).filter_by(id=employee_id).with_for_update().first()
    member = db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee_id).first()
    leave = db.query(WorkforceLeave).filter_by(id=leave_id, employee_id=employee_id).with_for_update().first()
    if employee is None or member is None or leave is None:
        raise HTTPException(404, "Leave period not found for this project employee")
    if leave.status != "approved":
        raise HTTPException(409, "Only approved leave can be cancelled")
    leave.status = "cancelled"
    leave.reason = f"{leave.reason or 'Leave'} | Cancelled by {actor_id_for(request) or 'authorized project operator'}: {body.reason}"
    db.commit()
    return {"id": leave.id, "status": leave.status}


@router.put("/settings")
def update_project_settings(project_id: int, body: WeightsInput, db: Session = Depends(get_db)):
    require_project(db, project_id)
    row = db.query(WorkforceProjectSettings).filter_by(project_id=project_id).with_for_update().first()
    if row is None:
        row = WorkforceProjectSettings(project_id=project_id, scoring_weights=body.model_dump())
        db.add(row)
    else:
        row.scoring_weights = body.model_dump()
    db.commit()
    return {"project_id": project_id, "scoring_weights": row.scoring_weights}


@router.get("/settings")
def get_project_settings(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    row = db.get(WorkforceProjectSettings, project_id)
    return {"project_id": project_id, "scoring_weights": row.scoring_weights if row else DEFAULT_SCORING_WEIGHTS}


@router.get("/summary")
def workforce_summary(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    employees = (
        db.query(WorkforceEmployee)
        .join(WorkforceMember, WorkforceMember.employee_id == WorkforceEmployee.id)
        .filter(WorkforceMember.project_id == project_id)
        .all()
    )
    current = (
        db.query(WorkforceAssignment)
        .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(ImplementationPlan.project_id == project_id)
        .all()
    )
    pending_proposals = (
        db.query(WorkforceAssignment.id)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(ImplementationPlan.project_id == project_id, WorkforceAssignment.status == "proposed")
        .count()
    )
    active_employees = [employee for employee in employees if employee.active]
    period_start = date.today()
    period_end = period_start + timedelta(days=6)
    capacity_rows = [
        capacity_summary(db, employee, period_start, period_end)
        for employee in active_employees
    ]
    team_workload = []
    for employee, capacity in zip(active_employees, capacity_rows):
        utilization = (capacity["allocated_hours"] / capacity["capacity_hours"] * 100) if capacity["capacity_hours"] else 0.0
        team_workload.append({
            "employee_id": employee.id,
            "employee_name": employee.name,
            "role": employee.role,
            **capacity,
            "utilization_percent": round(utilization, 2),
            "resource_status": (
                "UNAVAILABLE" if capacity["capacity_hours"] <= 0 else
                "FULLY_ALLOCATED" if capacity["available_hours"] <= 0 else
                "AVAILABLE" if capacity["allocated_hours"] <= 0 else "PARTIALLY_ALLOCATED"
            ),
            "estimate": True,
        })
    approved_tasks = (
        db.query(ImplementationTask)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(ImplementationPlan.project_id == project_id, ImplementationPlan.status == "approved")
    )
    project = db.get(Project, project_id)
    if project is not None and project.intake_revision is not None:
        from app.services.project_planning import allocation_plan
        current_plan = allocation_plan(db, project)
        approved_tasks = (approved_tasks.filter(ImplementationPlan.id == current_plan.id)
                          if current_plan else approved_tasks.filter(False))
    approved_tasks = approved_tasks.all()
    active_task_ids = {assignment.task_id for assignment in current}
    unassigned_tasks = [
        {"task_id": task.id, "task_code": task.task_code, "title": task.title, "priority": task.priority}
        for task in approved_tasks
        if task.id not in active_task_ids and task.task_status.casefold() != "completed"
    ]
    overdue = [
        item for item in current
        if item.status not in {"completed", "cancelled"} and item.end_date < date.today()
    ]
    return {
        "total_employees": len(employees),
        "active_employees": len(active_employees),
        "available_employees": sum(row["resource_status"] == "AVAILABLE" for row in team_workload),
        "assigned_tasks": len(current),
        "pending_assignments": sum(item.status == "assigned" for item in current),
        "active_work": sum(item.status in {"in_progress", "blocked", "changes_requested"} for item in current),
        "blocked_tasks": sum(item.status == "blocked" for item in current),
        "pending_reviews": sum(item.status == "in_review" for item in current),
        "completed_tasks": sum(task.task_status.casefold() == "completed" for task in approved_tasks),
        "overdue_tasks": len(overdue),
        "unassigned_task_count": len(unassigned_tasks),
        "unassigned_tasks": unassigned_tasks,
        "overloaded_employees": sum(row["allocated_hours"] > row["capacity_hours"] for row in capacity_rows),
        "allocation_conflicts": sum(row["allocated_hours"] > row["capacity_hours"] for row in capacity_rows),
        "pending_proposals": pending_proposals,
        "available_capacity_hours": round(sum(row["available_hours"] for row in capacity_rows), 2),
        "capacity_estimate_period": {"start_date": period_start, "end_date": period_end, "weekdays_only": True},
        "team_workload": team_workload,
    }


@router.post("/tasks/{task_id}/recommendations")
def suggest(project_id: int, task_id: int, body: SuggestInput, db: Session = Depends(get_db)):
    require_project(db, project_id)
    task = _get_project_task(db, project_id, task_id)
    readiness = dependency_readiness(db, task)
    ranked = recommendations(db, project_id, task, body.start_date, body.end_date, body.estimated_hours,
                             include_ineligible=True)
    for item in ranked:
        item["dependency_readiness"] = readiness
        if readiness["state"] == "waiting_for_dependencies":
            item["validation_findings"].append({
                "severity": "INFORMATION", "code": "DEPENDENCIES_PENDING",
                "message": "Assignment may be planned, but work cannot start until prerequisites complete.",
            })
    return ranked


@router.post("/tasks/{task_id}/proposals")
def propose_assignment(project_id: int, task_id: int, body: AssignmentInput, request: Request,
                       db: Session = Depends(get_db)):
    task = _get_project_task(db, project_id, task_id, lock=True)
    verify_task_allocation(db, db.get(ImplementationPlan, task.plan_id), task)
    employee = db.query(WorkforceEmployee).filter_by(id=body.employee_id).with_for_update().first()
    if employee is None or not employee.active:
        raise HTTPException(409, "Employee is inactive or unavailable")
    if not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee.id).first():
        raise HTTPException(409, "Employee is not a member of this project")
    if db.query(WorkforceActiveAssignment).filter_by(task_id=task.id).with_for_update().first():
        raise HTTPException(409, "Task already has an active assignment")
    pending = db.query(WorkforceAssignment.id).filter_by(task_id=task.id, status="proposed").with_for_update().first()
    if pending:
        raise HTTPException(409, "Task already has a proposal awaiting review")
    assessment = recommendations(db, project_id, task, body.start_date, body.end_date,
                                 body.estimated_hours, include_ineligible=True)
    candidate = next((row for row in assessment if row["employee_id"] == employee.id), None)
    if candidate is None or candidate["eligibility_status"] == "ineligible":
        raise HTTPException(409, {"message": "Resource does not meet recorded skill requirements",
                                  "eligibility": candidate})
    assignment = WorkforceAssignment(
        task_id=task.id, employee_id=employee.id,
        allocation_decision_id=db.query(AllocationDecision.id).filter_by(task_id=task.id).scalar(),
        start_date=body.start_date, end_date=body.end_date, estimated_hours=body.estimated_hours,
        status="proposed", assigned_by=actor_id_for(request),
    )
    db.add(assignment)
    try:
        db.flush()
        _record_event(db, assignment, actor_id_for(request), "allocation_proposed", to_status="proposed",
                      reason=candidate["reason"])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Concurrent allocation proposal conflict") from None
    return _assignment_response(assignment, task, employee, dependency_readiness(db, task))


@router.get("/proposals")
def list_assignment_proposals(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    rows = (db.query(WorkforceAssignment, ImplementationTask, WorkforceEmployee)
            .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
            .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
            .join(WorkforceEmployee, WorkforceEmployee.id == WorkforceAssignment.employee_id)
            .filter(ImplementationPlan.project_id == project_id, WorkforceAssignment.status == "proposed")
            .order_by(WorkforceAssignment.created_at, WorkforceAssignment.id).all())
    return [_assignment_response(assignment, task, employee, dependency_readiness(db, task))
            for assignment, task, employee in rows]


@router.patch("/proposals/{assignment_id}")
def edit_assignment_proposal(project_id: int, assignment_id: int, body: AssignmentInput,
                             request: Request, db: Session = Depends(get_db)):
    reference = db.query(WorkforceAssignment).filter_by(id=assignment_id).first()
    if reference is None:
        raise HTTPException(404, "Proposal not found")
    task = _get_project_task(db, project_id, reference.task_id, lock=True)
    proposal = db.query(WorkforceAssignment).filter_by(id=assignment_id, task_id=task.id).with_for_update().first()
    if proposal is None or proposal.status != "proposed":
        raise HTTPException(409, "Only a pending proposal can be edited")
    employee = db.query(WorkforceEmployee).filter_by(id=body.employee_id).with_for_update().first()
    if employee is None or not employee.active:
        raise HTTPException(409, "Resource is inactive or unavailable")
    if not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee.id).first():
        raise HTTPException(409, "Resource is not a member of this project")
    option = next((row for row in recommendations(db, project_id, task, body.start_date,
                  body.end_date, body.estimated_hours, lock_records=True, include_ineligible=True)
                  if row["employee_id"] == employee.id), None)
    if option is None or option["eligibility_status"] == "ineligible":
        raise HTTPException(409, {"message": "Resource does not meet recorded skill requirements", "eligibility": option})
    previous_employee_id = proposal.employee_id
    proposal.employee_id = employee.id
    proposal.start_date = body.start_date
    proposal.end_date = body.end_date
    proposal.estimated_hours = body.estimated_hours
    _record_event(db, proposal, actor_id_for(request), "allocation_proposal_edited",
                  from_status="proposed", to_status="proposed",
                  reason=f"Resource {previous_employee_id} replaced by {employee.id}; {option['reason']}")
    db.commit()
    return _assignment_response(proposal, task, employee, dependency_readiness(db, task))


@router.get("/stage7-handoff")
def stage7_handoff(project_id: int, db: Session = Depends(get_db)):
    """Read-only approved allocation context for a future orchestration stage."""
    require_project(db, project_id)
    project = db.get(Project, project_id)
    plan_query = (db.query(ImplementationPlan)
                  .filter_by(project_id=project_id, status="approved")
                  .order_by(ImplementationPlan.revision.desc(), ImplementationPlan.id.desc()))
    plan = plan_query.first()
    if project is not None and project.intake_revision is not None:
        from app.services.project_planning import allocation_plan
        plan = allocation_plan(db, project)
    if plan is None or plan.status != "approved":
        raise HTTPException(409, "A current approved implementation plan is required")
    rows = (db.query(WorkforceAssignment, ImplementationTask, WorkforceEmployee)
            .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
            .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
            .join(WorkforceEmployee, WorkforceEmployee.id == WorkforceAssignment.employee_id)
            .filter(ImplementationTask.plan_id == plan.id)
            .order_by(ImplementationTask.execution_order, ImplementationTask.id).all())
    details = (plan.review.document or {}).get("task_details", {}) if plan.review else {}
    architecture = plan.architecture_link
    return {
        "project_id": project_id,
        "plan_id": plan.public_id,
        "plan_version": plan.revision,
        "architecture_id": architecture.architecture_id if architecture else None,
        "architecture_version": architecture.architecture.architecture_version if architecture and architecture.architecture else None,
        "assignments": [
            {
                "assignment_id": assignment.id,
                "plan_id": plan.public_id,
                "plan_version": plan.revision,
                "task_id": task.id,
                "task_code": task.task_code,
                "resource_id": employee.id,
                "resource_type": "human",
                "required_skills": task.required_skills or [],
                "dependencies": [edge.depends_on_task_id for edge in
                                 db.query(TaskDependency).filter_by(plan_id=plan.id, task_id=task.id).all()],
                "acceptance_criteria": task.acceptance_criteria or [],
                "architecture_references": details.get(task.task_code, {}).get("architecture_refs", []),
                "requirement_references": details.get(task.task_code, {}).get("requirement_codes", []),
                "requirement_ids": [task.requirement_id] if task.requirement_id is not None else [],
                "approval_status": "approved",
                "approved_by": assignment.reviewed_by,
                "approved_at": assignment.reviewed_at,
                "review_note": assignment.review_note,
                "execution_readiness": dependency_readiness(db, task),
            }
            for assignment, task, employee in rows if assignment.status == "assigned"
        ],
        "execution_started": False,
        "autonomous_execution_enabled": False,
    }


@router.post("/assignments/{assignment_id}/allocation-approve")
def approve_allocation(project_id: int, assignment_id: int, body: ProposalReviewInput,
                       request: Request, db: Session = Depends(get_db)):
    require_project_permission(request, project_id, "approve")
    reference = db.query(WorkforceAssignment).filter_by(id=assignment_id).first()
    if reference is None:
        raise HTTPException(404, "Proposal not found")
    task = _get_project_task(db, project_id, reference.task_id, lock=True)
    proposal = db.query(WorkforceAssignment).filter_by(id=assignment_id, task_id=task.id).with_for_update().first()
    if proposal is None or proposal.status != "proposed":
        raise HTTPException(409, "Only a pending allocation proposal can be approved")
    # Serialize approvals that can consume the same person's capacity.
    employee = db.query(WorkforceEmployee).filter_by(id=proposal.employee_id).with_for_update().first()
    if employee is None or not employee.active:
        raise HTTPException(409, "Resource is inactive or unavailable")
    verify_task_allocation(db, db.get(ImplementationPlan, task.plan_id), task)
    if db.query(WorkforceActiveAssignment).filter_by(task_id=task.id).with_for_update().first():
        raise HTTPException(409, "Task already has an active assignment")
    if not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=employee.id).first():
        raise HTTPException(409, "Resource is no longer a member of this project")
    candidate = next((row for row in recommendations(db, project_id, task, proposal.start_date,
                      proposal.end_date, proposal.estimated_hours, lock_records=True, include_ineligible=True)
                      if row["employee_id"] == employee.id), None)
    if candidate is None or candidate["eligibility_status"] == "ineligible":
        raise HTTPException(409, {"message": "Current resource skill eligibility failed", "eligibility": candidate})
    if not candidate["eligible"] and not body.capacity_override_reason:
        raise HTTPException(409, {"message": "Current capacity is insufficient; an approver must provide a justification",
                                  "eligibility": candidate})
    proposal.status = "assigned"
    proposal.reviewed_by = actor_id_for(request)
    proposal.reviewed_at = datetime.utcnow()
    proposal.review_note = body.reason
    proposal.capacity_override_reason = body.capacity_override_reason
    try:
        db.flush()
        db.add(WorkforceActiveAssignment(task_id=task.id, assignment_id=proposal.id))
        _record_event(db, proposal, actor_id_for(request), "allocation_approved", from_status="proposed",
                      to_status="assigned", reason=body.reason,
                      note=body.capacity_override_reason)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Concurrent allocation approval conflict") from None
    return _assignment_response(proposal, task, employee, dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/allocation-reject")
def reject_allocation(project_id: int, assignment_id: int, body: ReviewNote,
                      request: Request, db: Session = Depends(get_db)):
    require_project_permission(request, project_id, "approve")
    reference = db.query(WorkforceAssignment).filter_by(id=assignment_id).first()
    if reference is None:
        raise HTTPException(404, "Proposal not found")
    task = _get_project_task(db, project_id, reference.task_id, lock=True)
    proposal = db.query(WorkforceAssignment).filter_by(id=assignment_id, task_id=task.id).with_for_update().first()
    if proposal is None or proposal.status != "proposed":
        raise HTTPException(409, "Only a pending allocation proposal can be rejected")
    proposal.status = "rejected"
    proposal.reviewed_by = actor_id_for(request)
    proposal.reviewed_at = datetime.utcnow()
    proposal.review_note = body.reason
    _record_event(db, proposal, actor_id_for(request), "allocation_rejected", from_status="proposed",
                  to_status="rejected", reason=body.reason)
    db.commit()
    return _assignment_response(proposal, task, db.get(WorkforceEmployee, proposal.employee_id),
                                dependency_readiness(db, task))


@router.get("/tasks/{task_id}/readiness")
def get_task_readiness(project_id: int, task_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    task = _get_project_task(db, project_id, task_id)
    return dependency_readiness(db, task)


@router.post("/tasks/{task_id}/assign")
def assign(project_id: int, task_id: int, body: AssignmentInput, request: Request, db: Session = Depends(get_db)):
    task = _get_project_task(db, project_id, task_id, lock=True)
    verify_task_allocation(db, db.get(ImplementationPlan, task.plan_id), task)
    employee = db.query(WorkforceEmployee).filter_by(id=body.employee_id).with_for_update().first()
    if employee is None or not employee.active:
        raise HTTPException(409, "Employee is inactive or unavailable")
    member = (
        db.query(WorkforceMember)
        .filter_by(project_id=project_id, employee_id=employee.id)
        .with_for_update()
        .first()
    )
    if member is None:
        raise HTTPException(409, "Employee is not a member of this project")
    if db.query(WorkforceActiveAssignment).filter_by(task_id=task.id).with_for_update().first():
        raise HTTPException(409, "Task already has an active assignment")
    options = recommendations(
        db, project_id, task, body.start_date, body.end_date, body.estimated_hours,
        lock_records=True,
    )
    if not any(item["employee_id"] == employee.id for item in options):
        raise HTTPException(409, "Employee does not meet skill or capacity requirements")
    assignment = WorkforceAssignment(
        task_id=task.id,
        employee_id=employee.id,
        allocation_decision_id=(
            db.query(AllocationDecision.id).filter_by(task_id=task.id).scalar()
        ),
        start_date=body.start_date,
        end_date=body.end_date,
        estimated_hours=body.estimated_hours,
        status="assigned",
        assigned_by=actor_id_for(request),
    )
    db.add(assignment)
    try:
        db.flush()
        db.add(WorkforceActiveAssignment(task_id=task.id, assignment_id=assignment.id))
        _record_event(db, assignment, actor_id_for(request), "assignment_created", to_status="assigned")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Concurrent assignment conflict") from None
    return {
        "assignment_id": assignment.id,
        "task_id": task.id,
        "status": assignment.status,
        "dependency_readiness": dependency_readiness(db, task),
    }


@router.get("/assignments")
def list_assignments(project_id: int, status: str | None = None, db: Session = Depends(get_db)):
    require_project(db, project_id)
    query = (
        db.query(WorkforceAssignment, ImplementationTask, WorkforceEmployee)
        .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .join(WorkforceEmployee, WorkforceEmployee.id == WorkforceAssignment.employee_id)
        .filter(ImplementationPlan.project_id == project_id)
    )
    if status:
        query = query.filter(WorkforceAssignment.status == status)
    return [
        _assignment_response(assignment, task, employee, dependency_readiness(db, task))
        for assignment, task, employee in query.order_by(WorkforceAssignment.created_at.desc()).all()
    ]


@router.get("/assignments/history")
def project_assignment_history(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    rows = (
        db.query(WorkforceAssignment, ImplementationTask, WorkforceEmployee)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .join(WorkforceEmployee, WorkforceEmployee.id == WorkforceAssignment.employee_id)
        .filter(ImplementationPlan.project_id == project_id)
        .order_by(WorkforceAssignment.created_at.desc(), WorkforceAssignment.id.desc())
        .all()
    )
    return [
        _assignment_response(assignment, task, employee, dependency_readiness(db, task))
        for assignment, task, employee in rows
    ]


@router.get("/my-assignments")
def my_assignments(project_id: int, request: Request, db: Session = Depends(get_db)):
    require_project(db, project_id)
    actor_id = actor_id_for(request)
    if not actor_id:
        raise HTTPException(403, "This API identity is not linked to a workforce employee")
    employee = db.query(WorkforceEmployee).filter_by(actor_id=actor_id).first()
    if employee is None:
        raise HTTPException(404, "No employee profile is linked to this API identity")
    return [
        _assignment_response(assignment, task, employee, dependency_readiness(db, task))
        for assignment, task in db.query(WorkforceAssignment, ImplementationTask)
        .join(WorkforceActiveAssignment, WorkforceActiveAssignment.assignment_id == WorkforceAssignment.id)
        .join(ImplementationTask, ImplementationTask.id == WorkforceAssignment.task_id)
        .join(ImplementationPlan, ImplementationPlan.id == ImplementationTask.plan_id)
        .filter(ImplementationPlan.project_id == project_id, WorkforceAssignment.employee_id == employee.id)
        .order_by(WorkforceAssignment.start_date)
        .all()
    ]


@router.post("/assignments/{assignment_id}/start")
def start_assignment(project_id: int, assignment_id: int, request: Request, db: Session = Depends(get_db)):
    task, assignment, _slot = _assignment_for_update(db, project_id, assignment_id)
    _require_assignment_actor(request, project_id, assignment, db)
    if not validate_transition(assignment.status, "in_progress"):
        raise HTTPException(409, f"Cannot start an assignment in {assignment.status} state")
    plan = db.get(ImplementationPlan, task.plan_id)
    if plan is None or plan.status != "approved":
        raise HTTPException(409, "Implementation plan must remain approved to start work")
    readiness = dependency_readiness(db, task)
    if not readiness["ready"]:
        raise HTTPException(409, {"message": "Task is waiting for dependencies", "dependency_readiness": readiness})
    previous = assignment.status
    assignment.status = "in_progress"
    assignment.started_at = assignment.started_at or datetime.utcnow()
    _set_task_status(task, assignment.status)
    _record_event(db, assignment, actor_id_for(request), "started", from_status=previous, to_status=assignment.status)
    db.commit()
    return _assignment_response(assignment, task, db.get(WorkforceEmployee, assignment.employee_id), dependency_readiness(db, task))


@router.patch("/assignments/{assignment_id}/progress")
def update_progress(project_id: int, assignment_id: int, body: ProgressInput, request: Request, db: Session = Depends(get_db)):
    task, assignment, _slot = _assignment_for_update(db, project_id, assignment_id)
    _require_assignment_actor(request, project_id, assignment, db)
    if assignment.status != "in_progress":
        raise HTTPException(409, "Progress can only be updated while work is in progress")
    assignment.progress_percent = body.progress_percent
    assignment.progress_note = body.note.strip()
    if body.actual_hours is not None:
        assignment.actual_hours = body.actual_hours
    _record_event(
        db, assignment, actor_id_for(request), "progress_updated",
        from_status=assignment.status, to_status=assignment.status,
        progress_percent=assignment.progress_percent, note=assignment.progress_note,
    )
    db.commit()
    return _assignment_response(assignment, task, db.get(WorkforceEmployee, assignment.employee_id), dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/blocker")
def report_blocker(project_id: int, assignment_id: int, body: BlockerInput, request: Request, db: Session = Depends(get_db)):
    task, assignment, _slot = _assignment_for_update(db, project_id, assignment_id)
    _require_assignment_actor(request, project_id, assignment, db)
    if not validate_transition(assignment.status, "blocked"):
        raise HTTPException(409, f"Cannot report a blocker in {assignment.status} state")
    previous = assignment.status
    assignment.status = "blocked"
    assignment.blocker_description = body.description
    _set_task_status(task, assignment.status)
    _record_event(db, assignment, actor_id_for(request), "blocker_reported", from_status=previous,
                  to_status=assignment.status, reason=body.description)
    db.commit()
    return _assignment_response(assignment, task, db.get(WorkforceEmployee, assignment.employee_id), dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/resolve-blocker")
def resolve_blocker(project_id: int, assignment_id: int, body: ReviewNote, request: Request, db: Session = Depends(get_db)):
    task, assignment, _slot = _assignment_for_update(db, project_id, assignment_id)
    _require_assignment_actor(request, project_id, assignment, db)
    if assignment.status != "blocked":
        raise HTTPException(409, "Only a blocked assignment can resolve a blocker")
    readiness = dependency_readiness(db, task)
    if not readiness["ready"]:
        raise HTTPException(409, {"message": "Dependencies still block execution", "dependency_readiness": readiness})
    previous = assignment.status
    assignment.status = "in_progress"
    assignment.blocker_description = None
    assignment.progress_note = body.reason
    _set_task_status(task, assignment.status)
    _record_event(db, assignment, actor_id_for(request), "blocker_resolved", from_status=previous,
                  to_status=assignment.status, reason=body.reason)
    db.commit()
    return _assignment_response(assignment, task, db.get(WorkforceEmployee, assignment.employee_id), dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/submit")
def submit_for_review(project_id: int, assignment_id: int, request: Request,
                      body: CompletionEvidence | None = None, db: Session = Depends(get_db)):
    task, assignment, _slot = _assignment_for_update(db, project_id, assignment_id)
    _require_assignment_actor(request, project_id, assignment, db)
    if not validate_transition(assignment.status, "in_review"):
        raise HTTPException(409, f"Cannot submit an assignment in {assignment.status} state")
    if assignment.progress_percent != 100:
        raise HTTPException(409, "Set progress to 100 and add a completion note before review")
    previous = assignment.status
    assignment.status = "in_review"
    assignment.submitted_at = datetime.utcnow()
    assignment.completion_evidence = (body.evidence if body and body.evidence else assignment.progress_note)
    _set_task_status(task, assignment.status)
    _record_event(db, assignment, actor_id_for(request), "submitted_for_review", from_status=previous,
                  to_status=assignment.status, progress_percent=assignment.progress_percent,
                  note=assignment.progress_note)
    db.commit()
    return _assignment_response(assignment, task, db.get(WorkforceEmployee, assignment.employee_id), dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/request-changes")
def request_changes(project_id: int, assignment_id: int, body: ReviewNote, request: Request, db: Session = Depends(get_db)):
    require_project_permission(request, project_id, "approve")
    task, assignment, _slot = _assignment_for_update(db, project_id, assignment_id)
    if not validate_transition(assignment.status, "changes_requested"):
        raise HTTPException(409, f"Cannot request changes in {assignment.status} state")
    previous = assignment.status
    assignment.status = "changes_requested"
    assignment.progress_note = body.reason
    _set_task_status(task, assignment.status)
    _record_event(db, assignment, actor_id_for(request), "changes_requested", from_status=previous,
                  to_status=assignment.status, reason=body.reason)
    db.commit()
    return _assignment_response(assignment, task, db.get(WorkforceEmployee, assignment.employee_id), dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/approve")
def approve_completion(project_id: int, assignment_id: int, body: ReviewNote, request: Request, db: Session = Depends(get_db)):
    require_project_permission(request, project_id, "approve")
    task, assignment, slot = _assignment_for_update(db, project_id, assignment_id)
    employee = db.get(WorkforceEmployee, assignment.employee_id)
    if actor_id_for(request) and employee and employee.actor_id == actor_id_for(request):
        raise HTTPException(403, "Developers cannot approve their own work")
    if not validate_transition(assignment.status, "completed"):
        raise HTTPException(409, f"Cannot approve an assignment in {assignment.status} state")
    previous = assignment.status
    assignment.status = "completed"
    assignment.progress_percent = 100
    assignment.completed_at = datetime.utcnow()
    assignment.progress_note = body.reason
    _set_task_status(task, assignment.status)
    db.delete(slot)
    _record_event(db, assignment, actor_id_for(request), "completion_approved", from_status=previous,
                  to_status=assignment.status, progress_percent=100, reason=body.reason)
    db.commit()
    return _assignment_response(assignment, task, employee, dependency_readiness(db, task))


@router.post("/assignments/{assignment_id}/cancel")
def cancel_assignment(project_id: int, assignment_id: int, body: ReviewNote, request: Request, db: Session = Depends(get_db)):
    require_project_permission(request, project_id, "approve")
    task, assignment, slot = _assignment_for_update(db, project_id, assignment_id)
    if not validate_transition(assignment.status, "cancelled"):
        raise HTTPException(409, f"Cannot cancel an assignment in {assignment.status} state")
    previous = assignment.status
    assignment.status = "cancelled"
    assignment.blocker_description = None
    _set_task_status(task, assignment.status)
    db.delete(slot)
    _record_event(db, assignment, actor_id_for(request), "cancelled", from_status=previous,
                  to_status=assignment.status, reason=body.reason)
    db.commit()
    return {"assignment_id": assignment.id, "status": assignment.status}


@router.post("/assignments/{assignment_id}/reassign")
def reassign(project_id: int, assignment_id: int, body: ReassignmentInput, request: Request, db: Session = Depends(get_db)):
    require_project_permission(request, project_id, "approve")
    reference = db.query(WorkforceAssignment).filter_by(id=assignment_id).first()
    if reference is None:
        raise HTTPException(404, "Assignment not found")
    task = _get_project_task(db, project_id, reference.task_id, lock=True, require_approved=False)
    old_assignment = db.query(WorkforceAssignment).filter_by(id=assignment_id).with_for_update().first()
    slot = db.query(WorkforceActiveAssignment).filter_by(task_id=task.id).with_for_update().first()
    if old_assignment is None or slot is None or slot.assignment_id != assignment_id:
        raise HTTPException(409, "Assignment is no longer active")
    if old_assignment.status not in {"assigned", "in_progress", "blocked", "changes_requested"}:
        raise HTTPException(409, f"Cannot reassign an assignment in {old_assignment.status} state")
    employee_ids = sorted({old_assignment.employee_id, body.employee_id})
    employees = {
        employee.id: employee
        for employee in db.query(WorkforceEmployee).filter(WorkforceEmployee.id.in_(employee_ids)).order_by(WorkforceEmployee.id).with_for_update().all()
    }
    new_employee = employees.get(body.employee_id)
    if new_employee is None or not new_employee.active:
        raise HTTPException(409, "Replacement employee is inactive or unavailable")
    if new_employee.id == old_assignment.employee_id:
        raise HTTPException(409, "Replacement employee must be different from the current assignee")
    if not db.query(WorkforceMember).filter_by(project_id=project_id, employee_id=body.employee_id).with_for_update().first():
        raise HTTPException(409, "Replacement employee is not a member of this project")
    candidates = recommendations(
        db, project_id, task, body.start_date, body.end_date, body.estimated_hours,
        lock_records=True,
    )
    if not any(row["employee_id"] == body.employee_id for row in candidates):
        raise HTTPException(409, "Replacement employee does not meet skill or capacity requirements")

    previous_status = old_assignment.status
    old_assignment.status = "cancelled"
    old_assignment.blocker_description = None
    replacement = WorkforceAssignment(
        task_id=task.id,
        employee_id=new_employee.id,
        allocation_decision_id=old_assignment.allocation_decision_id,
        start_date=body.start_date,
        end_date=body.end_date,
        estimated_hours=body.estimated_hours,
        status="assigned",
        assigned_by=actor_id_for(request),
    )
    db.add(replacement)
    try:
        db.flush()
        slot.assignment_id = replacement.id
        _record_event(db, old_assignment, actor_id_for(request), "reassigned", from_status=previous_status,
                      to_status="cancelled", reason=body.reason)
        _record_event(db, replacement, actor_id_for(request), "assignment_created", to_status="assigned",
                      reason=f"Reassigned from assignment {old_assignment.id}: {body.reason}")
        task.task_status = "planned"
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Concurrent reassignment conflict") from None
    return {"previous_assignment_id": old_assignment.id, "assignment_id": replacement.id, "status": replacement.status}


@router.get("/assignments/{assignment_id}/history")
def assignment_history(project_id: int, assignment_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    reference = db.query(WorkforceAssignment).filter_by(id=assignment_id).first()
    if reference is None:
        raise HTTPException(404, "Assignment not found")
    _get_project_task(db, project_id, reference.task_id, require_approved=False)
    return [
        {
            "id": event.id,
            "event_type": event.event_type,
            "actor_id": event.actor_id,
            "from_status": event.from_status,
            "to_status": event.to_status,
            "progress_percent": event.progress_percent,
            "note": event.note,
            "reason": event.reason,
            "created_at": event.created_at,
        }
        for event in db.query(WorkforceAssignmentEvent)
        .filter_by(assignment_id=assignment_id)
        .order_by(WorkforceAssignmentEvent.created_at, WorkforceAssignmentEvent.id)
        .all()
    ]
