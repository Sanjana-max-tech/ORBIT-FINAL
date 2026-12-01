"""HTTP request metrics middleware.

Records one TelemetryEvent(source='http') per completed request with:
- module_name derived from the URL path
- duration_ms
- HTTP status code
- project_id extracted from path parameters
- trace_id / correlation_id from ORBIT ContextVars

Sensitive paths (auth headers, request bodies) are never recorded.
Only status codes and durations are stored.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime

logger = logging.getLogger(__name__)

_PROJECT_RE = re.compile(r"/projects/(\d+)")
_MODULE_MAP = [
    (re.compile(r"/api/v1/projects/\d+/logs"), "observability"),
    (re.compile(r"/api/v1/projects/\d+/ai-executions"), "observability"),
    (re.compile(r"/api/v1/projects/\d+/activity"), "observability"),
    (re.compile(r"/api/v1/projects/\d+/requirements"), "requirements"),
    (re.compile(r"/api/v1/projects/\d+/clarifications"), "requirements"),
    (re.compile(r"/api/v1/projects/\d+/analyses"), "analyses"),
    (re.compile(r"/api/v1/projects/\d+/specifications"), "analyses"),
    (re.compile(r"/api/v1/projects/\d+/architectures"), "architecture"),
    (re.compile(r"/api/v1/projects/\d+/allocation"), "allocation"),
    (re.compile(r"/api/v1/projects/\d+/implementation"), "planning"),
    (re.compile(r"/api/v1/projects/\d+/workforce"), "workforce"),
    (re.compile(r"/api/v1/projects/\d+/agents"), "agents"),
    (re.compile(r"/api/v1/projects/\d+/jobs"), "jobs"),
    (re.compile(r"/api/v1/projects/\d+/mcp"), "mcp"),
    (re.compile(r"/api/v1/projects/\d+/chat"), "chat"),
    (re.compile(r"/api/v1/projects/\d+/intake"), "intake"),
    (re.compile(r"/api/v1/projects/\d+/intelligence"), "intelligence"),
    (re.compile(r"/api/v1/projects/\d+/development"), "development"),
    (re.compile(r"/api/v1/projects/\d+/workspace"), "workspace"),
    (re.compile(r"/api/v1/projects/\d+/knowledge"), "knowledge"),
    (re.compile(r"/api/v1/projects"), "projects"),
    (re.compile(r"/api/v1/evaluations"), "evaluations"),
    (re.compile(r"/api/v1/governance"), "governance"),
    (re.compile(r"/api/v1/ai"), "governance"),
    (re.compile(r"/api/v1/admin"), "admin"),
    (re.compile(r"/api/v1/workforce"), "workforce"),
    (re.compile(r"/api/v1/health"), "observability"),
]

_SKIP_PATHS = frozenset({"/", "/docs", "/redoc", "/openapi.json", "/pui/evaluation"})


def _module_for_path(path: str) -> str:
    for pattern, module in _MODULE_MAP:
        if pattern.match(path):
            return module
    return "orbit"


def _project_id_for_path(path: str) -> int | None:
    m = _PROJECT_RE.search(path)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return None


class HttpMetricsMiddleware:
    """ASGI middleware that records per-request HTTP metrics."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in _SKIP_PATHS or path.startswith("/static"):
            await self.app(scope, receive, send)
            return

        started = time.monotonic()
        status_code = 500
        response_started = False

        async def capture_send(message):
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = message.get("status", 500)
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, capture_send)
        finally:
            if response_started:
                duration_ms = (time.monotonic() - started) * 1000
                _record_http_metric(path, scope.get("method", "GET"),
                                    status_code, duration_ms)


def _record_http_metric(path: str, method: str, status_code: int,
                        duration_ms: float) -> None:
    try:
        from app.database.session import SessionLocal
        from app.models.telemetry_event import TelemetryEvent
        from app.services.trace_context import correlation_id_var, trace_id_var

        module_name = _module_for_path(path)
        project_id = _project_id_for_path(path)
        severity = "error" if status_code >= 500 else ("warning" if status_code >= 400 else "info")
        event_type = f"http.{method.lower()}"
        title = f"{method} {path}"

        row = TelemetryEvent(
            source="http",
            module_name=module_name,
            event_type=event_type,
            severity=severity,
            status=str(status_code),
            title=title[:200],
            message=f"HTTP {status_code}",
            project_id=project_id,
            correlation_id=correlation_id_var.get(),
            trace_id=trace_id_var.get(),
            duration_ms=duration_ms,
            occurred_at=datetime.utcnow(),
            metadata_json={"status_code": status_code, "method": method,
                           "path": path, "duration_ms": round(duration_ms, 2)},
        )
        db = SessionLocal()
        try:
            db.add(row)
            db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception:
        logger.debug("HTTP metric record failed", exc_info=True)
