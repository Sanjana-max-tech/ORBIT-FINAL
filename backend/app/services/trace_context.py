"""Request and record correlation/trace propagation with commit-safe live events."""
from contextvars import ContextVar, Token
from uuid import uuid4

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

correlation_id_var: ContextVar[str | None] = ContextVar("orbit_correlation_id", default=None)
trace_id_var: ContextVar[str | None] = ContextVar("orbit_trace_id", default=None)


def new_id() -> str:
    return str(uuid4())


def ensure_context(correlation_id: str | None = None, trace_id: str | None = None) -> tuple[str, str]:
    return correlation_id or correlation_id_var.get() or new_id(), trace_id or trace_id_var.get() or new_id()


def set_trace_context(correlation_id: str | None = None, trace_id: str | None = None):
    correlation_id, trace_id = ensure_context(correlation_id, trace_id)
    return correlation_id_var.set(correlation_id), trace_id_var.set(trace_id)


def reset_trace_context(tokens: tuple[Token, Token]) -> None:
    correlation_id_var.reset(tokens[0])
    trace_id_var.reset(tokens[1])


def _event_for_record(record, session=None):
    from app.models import AgentExecution, AgentTask, AIExecutionTrace, AuditEvent, BackgroundJob, Incident

    if isinstance(record, AuditEvent):
        return {"source": "audit", "event_id": f"audit:{record.id}", "event_type": record.category,
                "timestamp": record.occurred_at.isoformat() if record.occurred_at else None,
                "severity": "info", "status": "recorded", "title": record.action,
                "message": record.entity_type, "project_id": record.project_id,
                "correlation_id": record.correlation_id, "trace_id": record.trace_id}
    if isinstance(record, AIExecutionTrace):
        failed = record.response_status in {"error", "failed", "failure"} or bool(record.error_category)
        return {"source": "ai", "event_id": f"ai:{record.execution_id}", "event_type": "ai.execution",
                "timestamp": record.started_at.isoformat(), "severity": "error" if failed else "info",
                "status": record.response_status, "title": record.operation,
                "message": "AI execution failed" if failed else "AI execution recorded",
                "project_id": record.project_id, "correlation_id": record.correlation_id,
                "trace_id": record.trace_id, "duration_ms": record.duration_ms}
    if isinstance(record, BackgroundJob):
        failed = record.status == "failed"
        return {"source": "job", "event_id": f"job:{record.job_id}", "event_type": "job.state",
                "timestamp": (record.completed_at or record.started_at or record.created_at).isoformat(),
                "severity": "error" if failed else "info", "status": record.status,
                "title": record.job_type, "message": "Background job failed" if failed else "Background job state changed",
                "project_id": record.project_id, "correlation_id": record.correlation_id,
                "trace_id": record.trace_id}
    if isinstance(record, AgentExecution):
        failed = record.status == "failed"
        return {"source": "agent", "event_id": f"agent:{record.id}", "event_type": "agent.execution",
                "timestamp": record.updated_at.isoformat() if record.updated_at else record.created_at.isoformat(),
                "severity": "error" if failed else "info", "status": record.status,
                "title": "Agent execution", "message": "Agent execution failed" if failed else "Agent execution state changed",
                "project_id": record.project_id, "correlation_id": record.correlation_id,
                "trace_id": record.trace_id}
    if isinstance(record, AgentTask):
        parent = session.get(AgentExecution, record.execution_id) if session is not None else None
        failed = record.status == "failed"
        return {"source": "agent_task", "event_id": f"agent_task:{record.id}", "event_type": "agent.task",
                "timestamp": record.updated_at.isoformat() if record.updated_at else record.created_at.isoformat(),
                "severity": "error" if failed else "info", "status": record.status,
                "title": record.task_type, "message": "Agent task failed" if failed else "Agent task state changed",
                "project_id": parent.project_id if parent else None, "correlation_id": record.correlation_id,
                "trace_id": record.trace_id}
    if isinstance(record, Incident):
        return {"source": "incident", "event_id": f"incident:{record.id}", "event_type": "incident.lifecycle",
                "timestamp": record.updated_at.isoformat() if record.updated_at else record.created_at.isoformat(),
                "severity": record.severity, "status": record.status, "title": record.title,
                "message": "Incident lifecycle changed", "project_id": record.project_id,
                "correlation_id": None, "trace_id": None}
    return None


@event.listens_for(Session, "before_flush")
def propagate_trace_ids(session, _flush_context, _instances):
    from app.models import AgentExecution, AgentTask, AIExecutionTrace, AuditEvent, BackgroundJob, Incident

    request_correlation = correlation_id_var.get()
    request_trace = trace_id_var.get()
    correlation_id, trace_id = request_correlation, request_trace
    relevant = (AgentExecution, AgentTask, AIExecutionTrace, AuditEvent, BackgroundJob)
    staged = session.info.setdefault("orbit_live_events", {})
    for row in list(session.new):
        if isinstance(row, relevant):
            # API and worker entry points establish these context values. Leave
            # legacy/offline imports nullable instead of correlating an unrelated batch.
            correlation_id, trace_id = request_correlation, request_trace
            parent = None
            if isinstance(row, AgentTask):
                parent = next((candidate for candidate in session.new
                               if isinstance(candidate, AgentExecution) and candidate.id == row.execution_id), None)
                if parent is None and row.execution_id is not None:
                    parent = session.get(AgentExecution, row.execution_id)
            row.correlation_id = row.correlation_id or (getattr(parent, "correlation_id", None)) or correlation_id
            row.trace_id = row.trace_id or (getattr(parent, "trace_id", None)) or trace_id
            staged[id(row)] = row
        elif isinstance(row, Incident):
            staged[id(row)] = row
    for row in list(session.dirty):
        if isinstance(row, relevant) or isinstance(row, Incident):
            state = inspect(row)
            if isinstance(row, (AuditEvent, AIExecutionTrace)):
                continue
            if not state.attrs.status.history.has_changes():
                continue
            if isinstance(row, (AgentExecution, AgentTask, BackgroundJob)):
                row.correlation_id = row.correlation_id or correlation_id
                row.trace_id = row.trace_id or trace_id
            staged[id(row)] = row


@event.listens_for(Session, "after_flush_postexec")
def prepare_live_events(session, _flush_context):
    staged = session.info.pop("orbit_live_events", {})
    pending = session.info.setdefault("orbit_events_after_commit", {})
    for row in staged.values():
        rendered = _event_for_record(row, session)
        if rendered and rendered.get("project_id"):
            pending[(rendered["source"], rendered["event_id"])] = rendered


@event.listens_for(Session, "after_commit")
def publish_committed_events(session):
    from app.services.live_events import live_event_hub

    for rendered in session.info.pop("orbit_events_after_commit", {}).values():
        live_event_hub.publish(rendered)


@event.listens_for(Session, "after_rollback")
def discard_uncommitted_events(session):
    session.info.pop("orbit_live_events", None)
    session.info.pop("orbit_events_after_commit", None)
