"""Idempotent project-scoped grouping of persisted failure events."""
from datetime import datetime, timedelta
from hashlib import sha256
import json

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models import AgentExecution, AgentTask, AIExecutionTrace, BackgroundJob, Incident, Project


def detect_incidents(db: Session, project_id: int, *, hours: int = 24, max_records: int = 2000):
    now = datetime.utcnow()
    project = db.query(Project).filter(Project.id == project_id).with_for_update().one()
    failures = []
    sources = [
        ("ai", db.query(AIExecutionTrace).filter(AIExecutionTrace.project_id == project_id,
             AIExecutionTrace.started_at > (project.incident_scan_at or now - timedelta(hours=hours)),
             or_(AIExecutionTrace.response_status.in_(("failed", "error", "failure")), AIExecutionTrace.error_category.is_not(None)))),
        ("job", db.query(BackgroundJob).filter(BackgroundJob.project_id == project_id,
             BackgroundJob.created_at > (project.incident_scan_at or now - timedelta(hours=hours)), BackgroundJob.status == "failed")),
        ("agent", db.query(AgentExecution).filter(AgentExecution.project_id == project_id,
             AgentExecution.created_at > (project.incident_scan_at or now - timedelta(hours=hours)), AgentExecution.status == "failed")),
        ("agent_task", db.query(AgentTask).join(AgentExecution, AgentExecution.id == AgentTask.execution_id).filter(
             AgentExecution.project_id == project_id, AgentTask.created_at > (project.incident_scan_at or now - timedelta(hours=hours)), AgentTask.status == "failed")),
    ]
    for source, query in sources:
        rows = query.limit(max_records + 1).all()
        if len(rows) > max_records:
            raise OverflowError("Incident detection window contains too many failures; narrow the time window")
        for row in rows:
            if source == "ai":
                event_id = row.execution_id
                pattern = f"{row.operation}:{row.error_category or row.response_status}"
                title = f"AI execution failure: {row.operation}"
            elif source == "job":
                event_id = row.job_id
                pattern = row.job_type
                title = f"Background job failure: {row.job_type}"
            elif source == "agent":
                event_id = str(row.id)
                pattern = row.failure_code or "agent_execution_failed"
                title = "Agent execution failure"
            else:
                event_id = str(row.id)
                pattern = f"{row.task_type}:{row.error_code or 'failed'}"
                title = f"Agent task failure: {row.task_type}"
            fingerprint = sha256(f"{source}:{pattern}".encode()).hexdigest()
            failures.append((source, str(event_id), fingerprint, title,
                             row.started_at if source == "ai" else row.created_at))

    grouped = {}
    for source, event_id, fingerprint, title, occurred in failures:
        grouped.setdefault(fingerprint, {"title": title, "refs": [], "times": []})
        grouped[fingerprint]["refs"].append({"source": source, "event_id": event_id})
        grouped[fingerprint]["times"].append(occurred or now)
    for fingerprint, group in grouped.items():
        incident = db.query(Incident).filter(Incident.project_id == project_id,
                    Incident.fingerprint == fingerprint).with_for_update().one_or_none()
        unique_refs = {json.dumps(ref, sort_keys=True): ref for ref in group["refs"]}
        if incident is None:
            times = group["times"]
            incident = Incident(project_id=project_id, fingerprint=fingerprint, title=group["title"],
                summary="Repeated failures grouped by source and operation/error category.", severity="error",
                status="open", occurrence_count=len(unique_refs), event_references=list(unique_refs.values())[-500:],
                first_seen_at=min(times), last_seen_at=max(times))
            db.add(incident)
        else:
            existing = {json.dumps(ref, sort_keys=True) for ref in (incident.event_references or [])}
            new_refs = [ref for key, ref in unique_refs.items() if key not in existing]
            incident.occurrence_count += len(new_refs)
            incident.event_references = (list(incident.event_references or []) + new_refs)[-500:]
            incident.last_seen_at = max(incident.last_seen_at, max(group["times"]))
            if new_refs and incident.status == "resolved":
                incident.status = "open"
                incident.resolved_at = incident.resolved_by = None
    project.incident_scan_at = now
    db.commit()
    return len(grouped)
