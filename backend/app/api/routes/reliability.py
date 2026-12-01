from datetime import datetime
import csv
import io
import json
from typing import Literal
import asyncio
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.config import settings
from app.models import AuditEvent, Project
from app.services.audit import list_events
from app.services.knowledge import list_evidence
from app.services.observability import list_executions
from app.services.unified_observability import get_related_events, get_unified_event, list_unified_events
from app.schemas.observability import (EventDetail, ProjectLogSummary, RelatedEventPage,
                                       UnifiedEventPage)
from app.services.log_summary import get_project_log_summary
from app.models import Incident
from app.services.incident_management import detect_incidents
from app.services.live_events import live_event_hub

router = APIRouter(tags=["Reliability and Traceability"])


def _require_project(db: Session, project_id: int):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")


@router.get("/projects/{project_id}/activity")
def project_activity(project_id: int, category: str | None = None, entity_type: str | None = None,
                     entity_id: str | None = None, since: datetime | None = None,
                     until: datetime | None = None, limit: int = Query(100, ge=1, le=500),
                     db: Session = Depends(get_db)):
    _require_project(db, project_id)
    rows = list_events(db, project_id, category=category, entity_type=entity_type,
                       entity_id=entity_id, since=since, until=until, limit=limit)
    return [{"id": x.id, "project_id": x.project_id, "actor_type": x.actor_type, "actor_id": x.actor_id,
             "category": x.category, "action": x.action, "entity_type": x.entity_type,
             "entity_id": x.entity_id, "changes": x.changes, "correlation_id": x.correlation_id,
             "metadata": x.metadata_json, "occurred_at": x.occurred_at} for x in rows]


@router.get("/projects/{project_id}/logs/events", response_model=UnifiedEventPage)
def project_log_events(
    project_id: int,
    source: Literal["all", "audit", "ai", "job", "agent", "agent_task"] = "all",
    severity: Literal["error", "warning", "info"] | None = None,
    status: str | None = Query(default=None, min_length=1, max_length=32),
    q: str | None = Query(default=None, max_length=200),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    event_type: str | None = Query(default=None, min_length=1, max_length=120),
    correlation_id: str | None = Query(default=None, min_length=1, max_length=64),
    trace_id: str | None = Query(default=None, min_length=1, max_length=64),
    sort_by: Literal["timestamp", "severity", "source", "status", "event_type", "title"] = "timestamp",
    sort_order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    if from_time is not None and to_time is not None and from_time > to_time:
        raise HTTPException(status_code=422, detail="from must be before or equal to to")
    return list_unified_events(
        db, project_id=project_id, source=source, severity=severity, status=status,
        q=q, from_time=from_time, to_time=to_time, sort_by=sort_by,
        sort_order=sort_order, limit=limit, offset=offset, event_type=event_type,
        correlation_id=correlation_id, trace_id=trace_id,
    )


@router.get("/projects/{project_id}/logs/events/{source}/{event_id}/related",
            response_model=RelatedEventPage)
def project_log_related_events(
    project_id: int, source: str, event_id: str,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    if source not in {"audit", "ai", "job", "agent", "agent_task"}:
        raise HTTPException(status_code=404, detail="Event not found")
    related = get_related_events(db, project_id=project_id, source=source, event_id=event_id, limit=limit)
    if related is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return RelatedEventPage(event_id=f"{source}:{event_id}",
        related_events=[{"event_id": f"{event.source}:{event.event_id}", "source": event.source,
                         "relationship": relationship} for event, relationship in related],
        total=len(related))


@router.get("/projects/{project_id}/logs/events/{source}/{event_id}", response_model=EventDetail)
def project_log_event_detail(project_id: int, source: str, event_id: str,
                             db: Session = Depends(get_db)):
    _require_project(db, project_id)
    if source not in {"audit", "ai", "job", "agent", "agent_task"}:
        raise HTTPException(status_code=404, detail="Event not found")
    event = get_unified_event(db, project_id=project_id, source=source, event_id=event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    # Raw exception messages and payload fields are intentionally never exposed.
    return event


@router.get("/projects/{project_id}/logs/export")
def export_project_logs(
    project_id: int,
    format: Literal["csv", "json"] = "json",
    source: Literal["all", "audit", "ai", "job", "agent", "agent_task"] = "all",
    severity: Literal["error", "warning", "info"] | None = None,
    status: str | None = Query(default=None, min_length=1, max_length=32),
    event_type: str | None = Query(default=None, min_length=1, max_length=120),
    q: str | None = Query(default=None, max_length=200),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    correlation_id: str | None = Query(default=None, min_length=1, max_length=64),
    trace_id: str | None = Query(default=None, min_length=1, max_length=64),
    sort_by: Literal["timestamp", "severity", "source", "status", "event_type", "title"] = "timestamp",
    sort_order: Literal["asc", "desc"] = "desc",
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    if from_time is not None and to_time is not None and from_time > to_time:
        raise HTTPException(status_code=422, detail="from must be before or equal to to")
    max_records = settings.ORBIT_LOG_EXPORT_MAX_RECORDS
    page = list_unified_events(
        db, project_id=project_id, source=source, severity=severity, status=status,
        q=q, from_time=from_time, to_time=to_time, sort_by=sort_by, sort_order=sort_order,
        limit=max_records + 1, offset=0, event_type=event_type,
        correlation_id=correlation_id, trace_id=trace_id,
    )
    if page.total > max_records:
        raise HTTPException(status_code=413, detail=f"Export exceeds the {max_records} record limit")

    applied_filters = {
        "source": source, "severity": severity, "status": status, "event_type": event_type,
        "q": q, "from": from_time, "to": to_time,
        "correlation_id": correlation_id, "trace_id": trace_id,
        "sort_by": sort_by, "sort_order": sort_order,
    }
    filename = f"orbit-project-{project_id}-logs.{format}"
    if format == "json":
        metadata = json.dumps(jsonable_encoder({
            "project_id": project_id, "exported_at": datetime.utcnow(),
            "filters": applied_filters, "record_count": len(page.items),
        }), ensure_ascii=False, separators=(",", ":"))

        def json_chunks():
            yield "{" + metadata[1:-1] + ',"records":['
            for index, item in enumerate(page.items):
                if index:
                    yield ","
                yield json.dumps(item.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))
            yield "]}"

        return StreamingResponse(json_chunks(), media_type="application/json",
                                 headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    columns = ("Event ID", "Timestamp", "Source", "Event type", "Severity", "Status", "Title",
               "Message", "Correlation ID", "Trace ID", "Duration", "Project ID")

    def csv_value(value):
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    def csv_chunks():
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\r\n")
        writer.writerow(columns)
        yield buffer.getvalue()
        for item in page.items:
            buffer.seek(0)
            buffer.truncate(0)
            writer.writerow([csv_value(value) for value in (
                item.event_id, item.timestamp.isoformat(), item.source, item.event_type,
                item.severity, item.status, item.title, item.message, item.correlation_id,
                item.trace_id, item.duration_ms, item.project_id,
            )])
            yield buffer.getvalue()

    return StreamingResponse(csv_chunks(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/projects/{project_id}/logs/summary", response_model=ProjectLogSummary)
def project_log_summary(
    project_id: int,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    if from_time is not None and to_time is not None and from_time > to_time:
        raise HTTPException(status_code=422, detail="from must be before or equal to to")
    return get_project_log_summary(db, project_id=project_id, from_time=from_time, to_time=to_time)


@router.get("/projects/{project_id}/logs/tail")
async def project_log_live_tail(project_id: int, request: Request,
                                last_event_id: str | None = Query(default=None, alias="lastEventId"),
                                db: Session = Depends(get_db)):
    _require_project(db, project_id)
    cursor = request.headers.get("last-event-id") or last_event_id
    try:
        subscription, missed = live_event_hub.subscribe(project_id, cursor)
    except OverflowError:
        raise HTTPException(status_code=429, detail="Live Tail connection limit reached")

    async def stream():
        try:
            yield 'retry: 3000\nevent: status\ndata: {"status":"connected"}\n\n'
            if missed:
                yield 'event: status\ndata: {"status":"replay_gap"}\n\n'
            while not await request.is_disconnected():
                try:
                    item = await asyncio.wait_for(subscription.queue.get(), timeout=15)
                    yield f"id: {item['id']}\nevent: event\ndata: {json.dumps(item, separators=(',', ':'))}\n\n"
                except asyncio.TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            live_event_hub.unsubscribe(subscription)
    return StreamingResponse(stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _incident_json(item: Incident):
    return {"id": item.id, "project_id": item.project_id, "title": item.title,
        "summary": item.summary, "severity": item.severity, "status": item.status,
        "occurrence_count": item.occurrence_count, "first_seen_at": item.first_seen_at,
        "last_seen_at": item.last_seen_at, "event_references": item.event_references or [],
        "acknowledged_at": item.acknowledged_at, "resolved_at": item.resolved_at}


@router.get("/projects/{project_id}/logs/incidents")
def project_incidents(project_id: int, status: str | None = Query(default=None, pattern="^(open|acknowledged|resolved)$"),
                      limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
                      db: Session = Depends(get_db)):
    _require_project(db, project_id)
    query = db.query(Incident).filter(Incident.project_id == project_id)
    if status:
        query = query.filter(Incident.status == status)
    total = query.count()
    items = query.order_by(Incident.last_seen_at.desc(), Incident.id.desc()).offset(offset).limit(limit).all()
    return {"items": [_incident_json(item) for item in items], "total": total, "limit": limit, "offset": offset}


@router.post("/projects/{project_id}/logs/incidents/detect")
def project_incident_detection(project_id: int, hours: int = Query(default=24, ge=1, le=168),
                               db: Session = Depends(get_db)):
    _require_project(db, project_id)
    try:
        grouped = detect_incidents(db, project_id, hours=hours)
    except OverflowError as exc:
        raise HTTPException(status_code=413, detail=str(exc))
    return {"project_id": project_id, "grouped_patterns": grouped, "evaluation_status": "evaluated"}


@router.get("/projects/{project_id}/logs/incidents/{incident_id}")
def project_incident_detail(project_id: int, incident_id: int, db: Session = Depends(get_db)):
    _require_project(db, project_id)
    item = db.query(Incident).filter(Incident.project_id == project_id, Incident.id == incident_id).one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    result = _incident_json(item)
    result["related_events"] = [event.model_dump(mode="json") for ref in result["event_references"][:100]
        if (event := get_unified_event(db, project_id=project_id, source=ref["source"], event_id=ref["event_id"]))]
    return result


def _change_incident(project_id: int, incident_id: int, action: str, request: Request, db: Session):
    _require_project(db, project_id)
    item = db.query(Incident).filter(Incident.project_id == project_id, Incident.id == incident_id).with_for_update().one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if action == "acknowledge" and item.status != "resolved":
        item.status, item.acknowledged_at = "acknowledged", datetime.utcnow()
        principal = getattr(request.state, "orbit_principal", None)
        item.acknowledged_by = str(principal.get("actor_id"))[:160] if principal else None
    elif action == "resolve":
        item.status, item.resolved_at = "resolved", datetime.utcnow()
        principal = getattr(request.state, "orbit_principal", None)
        item.resolved_by = str(principal.get("actor_id"))[:160] if principal else None
    else:
        return _incident_json(item)
    principal = getattr(request.state, "orbit_principal", None)
    db.add(AuditEvent(project_id=project_id, actor_type="user" if principal else "system",
        actor_id=str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else None,
        category="incident", action=f"incident.{action}", entity_type="incident", entity_id=str(item.id),
        metadata_json={"status": item.status}))
    db.commit()
    return _incident_json(item)


@router.post("/projects/{project_id}/logs/incidents/{incident_id}/acknowledge")
def acknowledge_project_incident(project_id: int, incident_id: int, request: Request, db: Session = Depends(get_db)):
    return _change_incident(project_id, incident_id, "acknowledge", request, db)


@router.post("/projects/{project_id}/logs/incidents/{incident_id}/resolve")
def resolve_project_incident(project_id: int, incident_id: int, request: Request, db: Session = Depends(get_db)):
    return _change_incident(project_id, incident_id, "resolve", request, db)


@router.get("/projects/{project_id}/ai-executions")
def project_ai_executions(project_id: int, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    _require_project(db, project_id)
    rows = list_executions(db, project_id, limit)
    return [{"execution_id": x.execution_id, "operation": x.operation, "provider": x.provider,
             "model_name": x.model_name, "prompt_template": x.prompt_template, "prompt_version": x.prompt_version,
             "started_at": x.started_at, "ended_at": x.ended_at, "duration_ms": x.duration_ms,
             "input_tokens": x.input_tokens, "output_tokens": x.output_tokens,
             "response_status": x.response_status, "validation_status": x.validation_status,
             "retry_count": x.retry_count, "error_category": x.error_category,
             "error_message": x.error_message,
             "metadata": {key: value for key, value in (x.metadata_json or {}).items()
                          if key in {"selected_mode", "review_status", "fallback_reason", "processing_status", "human_review_required"}}} for x in rows]


@router.get("/projects/{project_id}/knowledge/evidence")
def project_knowledge_evidence(project_id: int, requirement_id: int | None = None,
                               analysis_id: int | None = None, decision_id: int | None = None,
                               limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    _require_project(db, project_id)
    rows = list_evidence(db, project_id, requirement_id=requirement_id,
                         analysis_id=analysis_id, decision_id=decision_id, limit=limit)
    return [{"finding_id": x.finding_id, "project_id": x.project_id, "analysis_id": x.analysis_id,
             "requirement_id": x.requirement_id, "decision_id": x.decision_id, "category": x.category,
             "description": x.description, "source_type": x.source_type, "source_reference": x.source_reference,
             "evidence": x.evidence, "provenance": x.provenance, "confidence": x.confidence,
             "model_name": x.model_name, "created_at": x.created_at} for x in rows]
