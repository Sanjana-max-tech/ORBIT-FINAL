"""Workforce profiles, project membership, task assignments, and event history."""
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.database.session import Base


class WorkforceEmployee(Base):
    __tablename__ = "workforce_employees"
    __table_args__ = (
        CheckConstraint(
            "weekly_capacity >= 0 AND weekly_capacity <= 80",
            name="ck_workforce_capacity",
        ),
        CheckConstraint(
            "relevant_experience_years IS NULL OR relevant_experience_years >= 0",
            name="ck_workforce_experience_years",
        ),
    )

    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(254), nullable=True)
    actor_id = Column(String(160), nullable=True)
    role = Column(String(120), nullable=True)
    skills = Column(JSON, nullable=False, default=list)
    # Skill name to level (1-5). Null keeps legacy records explicitly unresolved.
    skill_proficiency = Column(JSON, nullable=True)
    relevant_experience_years = Column(Integer, nullable=True)
    weekly_capacity = Column(Integer, nullable=False, default=40)
    active = Column(Boolean, nullable=False, default=True)
    __table_args__ += (
        UniqueConstraint("email", name="uq_workforce_employee_email"),
        UniqueConstraint("actor_id", name="uq_workforce_employee_actor"),
    )


class WorkforceMember(Base):
    __tablename__ = "workforce_members"
    __table_args__ = (
        UniqueConstraint("project_id", "employee_id", name="uq_workforce_member"),
    )

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    employee_id = Column(Integer, ForeignKey("workforce_employees.id", ondelete="CASCADE"), nullable=False)


class WorkforceLeave(Base):
    __tablename__ = "workforce_leave"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_workforce_leave_dates"),
    )

    id = Column(Integer, primary_key=True)
    employee_id = Column(Integer, ForeignKey("workforce_employees.id", ondelete="CASCADE"), nullable=False, index=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    status = Column(String(16), nullable=False, default="approved", server_default="approved")
    reason = Column(Text, nullable=True)
    created_by = Column(String(160), nullable=True)


class WorkforceAssignment(Base):
    __tablename__ = "workforce_assignments"
    __table_args__ = (
        UniqueConstraint("id", "task_id", name="uq_workforce_assignment_id_task"),
        Index("ix_workforce_assignment_status", "status"),
        Index("ix_workforce_assignment_allocation_decision", "allocation_decision_id"),
        CheckConstraint("end_date >= start_date", name="ck_workforce_assignment_dates"),
        CheckConstraint("estimated_hours > 0", name="ck_workforce_assignment_hours"),
        CheckConstraint("progress_percent >= 0 AND progress_percent <= 100", name="ck_workforce_assignment_progress"),
        CheckConstraint(
            "status IN ('proposed','rejected','assigned','in_progress','blocked','in_review','changes_requested','completed','cancelled')",
            name="ck_workforce_assignment_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("implementation_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    employee_id = Column(Integer, ForeignKey("workforce_employees.id"), nullable=False, index=True)
    allocation_decision_id = Column(Integer, ForeignKey("allocation_decisions.id", ondelete="SET NULL"), nullable=True)
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    estimated_hours = Column(Integer, nullable=False)
    actual_hours = Column(Integer, nullable=False, default=0, server_default="0")
    status = Column(String(24), nullable=False, default="assigned", server_default="assigned")
    progress_percent = Column(Integer, nullable=False, default=0, server_default="0")
    progress_note = Column(Text, nullable=True)
    blocker_description = Column(Text, nullable=True)
    assigned_by = Column(String(160), nullable=True)
    reviewed_by = Column(String(160), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)
    capacity_override_reason = Column(Text, nullable=True)
    completion_evidence = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class WorkforceActiveAssignment(Base):
    """One active assignment pointer per task, enforced by the database."""

    __tablename__ = "workforce_active_assignments"
    __table_args__ = (
        UniqueConstraint("assignment_id", name="uq_workforce_active_assignment_id"),
        ForeignKeyConstraint(
            ["assignment_id", "task_id"],
            ["workforce_assignments.id", "workforce_assignments.task_id"],
            ondelete="CASCADE",
            name="fk_workforce_active_assignment_task",
        ),
    )

    task_id = Column(Integer, ForeignKey("implementation_tasks.id", ondelete="CASCADE"), primary_key=True)
    assignment_id = Column(Integer, nullable=False)


class WorkforceAssignmentEvent(Base):
    """Append-only audit history for all assignment lifecycle changes."""

    __tablename__ = "workforce_assignment_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["assignment_id", "task_id"],
            ["workforce_assignments.id", "workforce_assignments.task_id"],
            ondelete="CASCADE",
            name="fk_workforce_event_assignment_task",
        ),
        CheckConstraint(
            "progress_percent IS NULL OR (progress_percent >= 0 AND progress_percent <= 100)",
            name="ck_workforce_event_progress",
        ),
    )

    id = Column(Integer, primary_key=True)
    assignment_id = Column(Integer, nullable=False)
    task_id = Column(Integer, nullable=False)
    actor_id = Column(String(160), nullable=True)
    event_type = Column(String(40), nullable=False)
    from_status = Column(String(24), nullable=True)
    to_status = Column(String(24), nullable=True)
    progress_percent = Column(Integer, nullable=True)
    note = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    __table_args__ += (
        Index("ix_workforce_event_task_time", "task_id", "created_at"),
        Index("ix_workforce_event_assignment", "assignment_id"),
    )


class WorkforceProjectSettings(Base):
    __tablename__ = "workforce_project_settings"

    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    scoring_weights = Column(JSON, nullable=False)
