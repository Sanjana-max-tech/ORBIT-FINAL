"""Telemetry event queries over TelemetryEvent table."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.telemetry_event import TelemetryEvent


def list_telemetry_events(
    db: Session, *,
    project_id: int | None = None,
    module_name: str | None = None,
    source: str | None = None,
    severity: str | None = None,
    event_type: str | None = None,
    q: str | None = None,
    trace_id: str | None = None,
    correlation_id: str | None = None,
    from_time: datetime | None = None,
    to_time: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    query = select(TelemetryEvent)
    count_q = select(func.count()).select_from(TelemetryEvent)

    filters = []
    if project_id is not None:
        filters.append(TelemetryEvent.project_id == project_id)
    if module_name:
        filters.append(TelemetryEvent.module_name == module_name)
    if source:
        filters.append(TelemetryEvent.source == source)
    if severity:
        filters.append(TelemetryEvent.severity == severity)
    if event_type:
        filters.append(func.lower(TelemetryEvent.event_type) == event_type.lower())
    if trace_id:
        filters.append(TelemetryEvent.trace_id == trace_id)
    if correlation_id:
        filters.append(TelemetryEvent.correlation_id == correlation_id)
    if from_time:
        filters.append(TelemetryEvent.occurred_at >= from_time)
    if to_time:
        filters.append(TelemetryEvent.occurred_at <= to_time)
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(
            TelemetryEvent.title.ilike(pattern),
            TelemetryEvent.message.ilike(pattern),
            TelemetryEvent.event_type.ilike(pattern),
            TelemetryEvent.module_name.ilike(pattern),
        ))

    if filters:
        query = query.where(*filters)
        count_q = count_q.where(*filters)

    total = db.execute(count_q).scalar_one()
    rows = db.execute(
        query.order_by(TelemetryEvent.occurred_at.desc(), TelemetryEvent.id.desc())
        .limit(limit).offset(offset)
    ).scalars().all()

    return {
        "items": [_row_to_dict(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(rows) < total,
    }


def get_module_stats(db: Session, *, project_id: int | None = None,
                     from_time: datetime | None = None,
                     to_time: datetime | None = None) -> list[dict]:
    """Per-module event counts, error counts and last-seen timestamp."""
    q = db.query(
        TelemetryEvent.module_name,
        func.count(TelemetryEvent.id).label("total"),
        func.sum(
            func.IF(TelemetryEvent.severity == "error", 1, 0)
            if db.bind and "mysql" in str(db.bind.dialect.name) else
            func.cast(TelemetryEvent.severity == "error", func.Integer())
        ).label("errors"),
        func.max(TelemetryEvent.occurred_at).label("last_seen"),
    )
    if project_id is not None:
        q = q.filter(TelemetryEvent.project_id == project_id)
    if from_time:
        q = q.filter(TelemetryEvent.occurred_at >= from_time)
    if to_time:
        q = q.filter(TelemetryEvent.occurred_at <= to_time)
    rows = q.group_by(TelemetryEvent.module_name).all()
    return [
        {
            "module_name": r.module_name,
            "total": r.total or 0,
            "errors": int(r.errors or 0),
            "last_seen": r.last_seen.isoformat() if r.last_seen else None,
        }
        for r in rows
    ]


def get_http_metrics(db: Session, *, project_id: int | None = None,
                     module_name: str | None = None,
                     from_time: datetime | None = None,
                     to_time: datetime | None = None) -> dict:
    """Aggregate HTTP request metrics from TelemetryEvent(source='http')."""
    q = db.query(
        func.count(TelemetryEvent.id).label("total_requests"),
        func.avg(TelemetryEvent.duration_ms).label("avg_duration_ms"),
        func.max(TelemetryEvent.duration_ms).label("max_duration_ms"),
        func.sum(
            func.IF(TelemetryEvent.severity == "error", 1, 0)
            if db.bind and "mysql" in str(db.bind.dialect.name) else
            func.cast(TelemetryEvent.severity == "error", func.Integer())
        ).label("errors"),
    ).filter(TelemetryEvent.source == "http")
    if project_id is not None:
        q = q.filter(TelemetryEvent.project_id == project_id)
    if module_name:
        q = q.filter(TelemetryEvent.module_name == module_name)
    if from_time:
        q = q.filter(TelemetryEvent.occurred_at >= from_time)
    if to_time:
        q = q.filter(TelemetryEvent.occurred_at <= to_time)
    row = q.one()
    total = row.total_requests or 0
    errors = int(row.errors or 0)
    return {
        "total_requests": total,
        "avg_duration_ms": round(float(row.avg_duration_ms or 0), 2),
        "max_duration_ms": round(float(row.max_duration_ms or 0), 2),
        "error_count": errors,
        "error_rate": round(errors * 100.0 / total, 2) if total else 0.0,
    }


def get_trace_spans(db: Session, *, trace_id: str,
                    project_id: int | None = None) -> list[dict]:
    """Return all spans for a given trace_id."""
    q = db.query(TelemetryEvent).filter(
        TelemetryEvent.trace_id == trace_id,
        TelemetryEvent.source == "trace",
    )
    if project_id is not None:
        q = q.filter(TelemetryEvent.project_id == project_id)
    rows = q.order_by(TelemetryEvent.occurred_at.asc()).all()
    return [_row_to_dict(r) for r in rows]


def _row_to_dict(r: TelemetryEvent) -> dict:
    return {
        "id": r.id,
        "source": r.source,
        "module_name": r.module_name,
        "event_type": r.event_type,
        "severity": r.severity,
        "status": r.status,
        "title": r.title,
        "message": r.message,
        "project_id": r.project_id,
        "correlation_id": r.correlation_id,
        "trace_id": r.trace_id,
        "span_id": r.span_id,
        "duration_ms": r.duration_ms,
        "occurred_at": r.occurred_at.isoformat() if r.occurred_at else None,
        "metadata": r.metadata_json or {},
    }
