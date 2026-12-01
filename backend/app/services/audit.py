"""Append-only audit helpers. Request bodies and secrets are never recorded."""
from datetime import datetime
from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.services.trace_context import ensure_context


def record_event(db: Session, *, action: str, entity_type: str, project_id: int | None = None,
                 entity_id: str | int | None = None, actor_type: str = "system", actor_id: str | None = None,
                 category: str = "activity", correlation_id: str | None = None,
                 trace_id: str | None = None,
                 changes: dict | None = None, metadata: dict | None = None) -> AuditEvent:
    generated_correlation, generated_trace = ensure_context(correlation_id, trace_id)
    event = AuditEvent(project_id=project_id, action=action, entity_type=entity_type,
                       entity_id=str(entity_id) if entity_id is not None else None,
                       actor_type=actor_type, actor_id=actor_id, category=category,
                       correlation_id=generated_correlation, trace_id=generated_trace, changes=changes,
                       metadata_json=metadata or {})
    db.add(event)
    db.flush()
    return event


def list_events(db: Session, project_id: int, *, category: str | None = None,
                entity_type: str | None = None, entity_id: str | None = None,
                since: datetime | None = None, until: datetime | None = None, limit: int = 100):
    query = db.query(AuditEvent).filter(AuditEvent.project_id == project_id)
    if category:
        query = query.filter(AuditEvent.category == category)
    if entity_type:
        query = query.filter(AuditEvent.entity_type == entity_type)
    if entity_id:
        query = query.filter(AuditEvent.entity_id == entity_id)
    if since:
        query = query.filter(AuditEvent.occurred_at >= since)
    if until:
        query = query.filter(AuditEvent.occurred_at <= until)
    return query.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(min(max(limit, 1), 500)).all()
