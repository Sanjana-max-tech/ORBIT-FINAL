"""Telemetry API: module registry, telemetry events, HTTP metrics, traces.

All endpoints are project-scoped or global-read.  They integrate with the
existing Log Management dashboard without replacing any existing APIs.
"""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Project
from app.observability.registry import module_registry
from app.services.telemetry import (
    get_http_metrics,
    get_module_stats,
    get_trace_spans,
    list_telemetry_events,
)

router = APIRouter(tags=["Telemetry"])


def _require_project(db: Session, project_id: int):
    if db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")


# ── Module registry ────────────────────────────────────────────────────────────

@router.get("/telemetry/modules")
def list_modules():
    """Return all registered ORBIT modules (auto-discovered + explicitly registered)."""
    return [
        {
            "name": m.name,
            "display_name": m.display_name,
            "description": m.description,
            "registered_at": m.registered_at.isoformat(),
            "metadata": m.metadata,
        }
        for m in module_registry.all()
    ]


@router.get("/projects/{project_id}/telemetry/modules")
def project_module_stats(
    project_id: int,
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
):
    """Per-module event counts and health for a project."""
    _require_project(db, project_id)
    stats = get_module_stats(db, project_id=project_id,
                             from_time=from_time, to_time=to_time)
    # Merge with registry so modules with zero events still appear
    registry_names = {m.name: m for m in module_registry.all()}
    stats_by_name = {s["module_name"]: s for s in stats}
    result = []
    for name, info in registry_names.items():
        s = stats_by_name.get(name, {"total": 0, "errors": 0, "last_seen": None})
        total = s["total"]
        errors = s["errors"]
        result.append({
            "name": name,
            "display_name": info.display_name,
            "description": info.description,
            "total_events": total,
            "error_count": errors,
            "error_rate": round(errors * 100.0 / total, 2) if total else 0.0,
            "last_seen": s["last_seen"],
            "health": "error" if errors > 0 and total > 0 and errors / total > 0.1 else "ok",
        })
    # Also include modules that have events but aren't in the registry
    for name, s in stats_by_name.items():
        if name not in registry_names:
            total = s["total"]
            errors = s["errors"]
            result.append({
                "name": name,
                "display_name": name.replace("_", " ").title(),
                "description": "",
                "total_events": total,
                "error_count": errors,
                "error_rate": round(errors * 100.0 / total, 2) if total else 0.0,
                "last_seen": s["last_seen"],
                "health": "error" if errors > 0 and total > 0 and errors / total > 0.1 else "ok",
            })
    return {"items": result, "total": len(result)}


# ── Telemetry events ───────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/telemetry/events")
def project_telemetry_events(
    project_id: int,
    module_name: str | None = Query(default=None),
    source: Literal["sdk", "trace", "metric", "http"] | None = None,
    severity: Literal["error", "warning", "info"] | None = None,
    event_type: str | None = Query(default=None, max_length=120),
    q: str | None = Query(default=None, max_length=200),
    trace_id: str | None = Query(default=None, max_length=64),
    correlation_id: str | None = Query(default=None, max_length=64),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    return list_telemetry_events(
        db, project_id=project_id, module_name=module_name, source=source,
        severity=severity, event_type=event_type, q=q, trace_id=trace_id,
        correlation_id=correlation_id, from_time=from_time, to_time=to_time,
        limit=limit, offset=offset,
    )


# ── HTTP metrics ───────────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/telemetry/http-metrics")
def project_http_metrics(
    project_id: int,
    module_name: str | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    return get_http_metrics(db, project_id=project_id, module_name=module_name,
                            from_time=from_time, to_time=to_time)


@router.get("/telemetry/http-metrics")
def global_http_metrics(
    module_name: str | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    db: Session = Depends(get_db),
):
    """Global HTTP metrics (admin/observability overview)."""
    return get_http_metrics(db, module_name=module_name,
                            from_time=from_time, to_time=to_time)


# ── Trace explorer ─────────────────────────────────────────────────────────────

@router.get("/projects/{project_id}/telemetry/traces/{trace_id}")
def project_trace_detail(
    project_id: int,
    trace_id: str,
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    spans = get_trace_spans(db, trace_id=trace_id, project_id=project_id)
    return {"trace_id": trace_id, "spans": spans, "span_count": len(spans)}


@router.get("/projects/{project_id}/telemetry/traces")
def project_traces(
    project_id: int,
    module_name: str | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    _require_project(db, project_id)
    return list_telemetry_events(
        db, project_id=project_id, source="trace", module_name=module_name,
        from_time=from_time, to_time=to_time, limit=limit, offset=offset,
    )


# ── Ingestion health ───────────────────────────────────────────────────────────

@router.get("/telemetry/health")
def telemetry_health(db: Session = Depends(get_db)):
    """Check that the telemetry_events table is reachable."""
    try:
        from app.models.telemetry_event import TelemetryEvent
        from sqlalchemy import func
        count = db.query(func.count(TelemetryEvent.id)).scalar()
        return {"status": "ok", "total_events": count}
    except Exception as exc:
        return {"status": "error", "detail": type(exc).__name__}
