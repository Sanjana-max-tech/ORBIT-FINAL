"""Database-derived, project-scoped log dashboard analytics."""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AgentExecution, AgentTask, AIExecutionTrace, AuditEvent, BackgroundJob
from app.models import Incident, Project
from app.schemas.observability import (
    ActivitySummary,
    AIExecutionSummary,
    BackgroundJobSummary,
    ExecutionBreakdownItem,
    IncidentSummary,
    ProjectLogSummary,
    SummaryWindow,
    TelemetrySummary,
)

SUCCESS_STATUSES = ("success",)
FAILURE_STATUSES = ("error", "failed", "failure")


def _within_window(query, timestamp_column, from_time: datetime | None, to_time: datetime | None):
    if from_time is not None:
        query = query.filter(timestamp_column >= from_time)
    if to_time is not None:
        query = query.filter(timestamp_column <= to_time)
    return query


def _count(db: Session, model, project_id: int, timestamp_column,
           from_time: datetime | None, to_time: datetime | None, *conditions) -> int:
    query = db.query(func.count()).select_from(model).filter(model.project_id == project_id, *conditions)
    return int(_within_window(query, timestamp_column, from_time, to_time).scalar() or 0)


def _execution_category(operation: str) -> str:
    normalized = operation.lower()
    if normalized == "project_chat":
        return "Project Chat"
    if normalized in {"project_understanding", "gemini_project_understanding"}:
        return "Project Understanding"
    return operation.replace("_", " ").strip().title()


def get_project_log_summary(db: Session, *, project_id: int,
                            from_time: datetime | None = None,
                            to_time: datetime | None = None) -> ProjectLogSummary:
    """Aggregate existing telemetry without joining or duplicating source rows."""
    audit_total = _count(db, AuditEvent, project_id, AuditEvent.occurred_at, from_time, to_time)
    ai_total = _count(db, AIExecutionTrace, project_id, AIExecutionTrace.started_at, from_time, to_time)
    ai_success = _count(
        db, AIExecutionTrace, project_id, AIExecutionTrace.started_at, from_time, to_time,
        func.lower(AIExecutionTrace.response_status).in_(SUCCESS_STATUSES),
    )
    ai_failed = _count(
        db, AIExecutionTrace, project_id, AIExecutionTrace.started_at, from_time, to_time,
        func.lower(AIExecutionTrace.response_status).in_(FAILURE_STATUSES),
    )

    job_total = _count(db, BackgroundJob, project_id, BackgroundJob.created_at, from_time, to_time)
    job_completed = _count(db, BackgroundJob, project_id, BackgroundJob.created_at, from_time, to_time,
                           BackgroundJob.status == "completed")
    job_failed = _count(db, BackgroundJob, project_id, BackgroundJob.created_at, from_time, to_time,
                        BackgroundJob.status == "failed")
    job_running = _count(db, BackgroundJob, project_id, BackgroundJob.created_at, from_time, to_time,
                         BackgroundJob.status == "running")
    job_pending = _count(db, BackgroundJob, project_id, BackgroundJob.created_at, from_time, to_time,
                         BackgroundJob.status == "queued")
    job_cancelled = _count(db, BackgroundJob, project_id, BackgroundJob.created_at, from_time, to_time,
                           BackgroundJob.status == "cancelled")

    ai_query = db.query(AIExecutionTrace.operation, func.count(AIExecutionTrace.id)).filter(
        AIExecutionTrace.project_id == project_id)
    ai_query = _within_window(ai_query, AIExecutionTrace.started_at, from_time, to_time)
    groups = ai_query.group_by(AIExecutionTrace.operation).order_by(AIExecutionTrace.operation).all()
    breakdown = [ExecutionBreakdownItem(operation=operation, category=_execution_category(operation), count=count)
                 for operation, count in groups]

    agent_total = _count(db, AgentExecution, project_id, AgentExecution.created_at, from_time, to_time)
    task_query = db.query(func.count(AgentTask.id)).join(
        AgentExecution, AgentExecution.id == AgentTask.execution_id,
    ).filter(AgentExecution.project_id == project_id)
    task_query = _within_window(task_query, AgentTask.created_at, from_time, to_time)
    task_total = int(task_query.scalar() or 0)

    denominator = ai_total
    success_rate = round(ai_success * 100.0 / denominator, 1) if denominator else 0.0
    failure_rate = round(ai_failed * 100.0 / denominator, 1) if denominator else 0.0

    available = ["audit", "ai", "jobs", "agents", "agent_tasks"]
    unavailable = ["application_logs"]
    project = db.query(Project).filter(Project.id == project_id).one()
    if project.incident_scan_at is None:
        incident_summary = IncidentSummary(count=None, evaluation_status="not_evaluated")
        unavailable.append("incidents")
        incident_count = None
    else:
        incident_query = db.query(func.count(Incident.id)).filter(Incident.project_id == project_id)
        incident_query = _within_window(incident_query, Incident.created_at, from_time, to_time)
        incident_count = int(incident_query.scalar() or 0)
        incident_summary = IncidentSummary(count=incident_count, evaluation_status="evaluated")
        available.append("incidents")

    return ProjectLogSummary(
        project_id=project_id,
        window=SummaryWindow(from_=from_time, to=to_time),
        activity=ActivitySummary(total=audit_total),
        ai_executions=AIExecutionSummary(total=ai_total, successful=ai_success, failed=ai_failed,
                                         success_rate=success_rate, failure_rate=failure_rate),
        background_jobs=BackgroundJobSummary(total=job_total, completed=job_completed, failed=job_failed,
                                             running=job_running, pending=job_pending, cancelled=job_cancelled),
        incidents=incident_summary,
        execution_breakdown=breakdown,
        telemetry=TelemetrySummary(
            sources={"audit": audit_total, "ai": ai_total, "jobs": job_total,
                     "agents": agent_total, "agent_tasks": task_total,
                     "application_logs": None, "incidents": incident_count},
            available_sources=available,
            unavailable_sources=unavailable,
        ),
    )
