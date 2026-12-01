"""ORBIT Observability SDK – developer-facing API.

All methods are safe to call even when OTel is not installed or the database
is unavailable.  Telemetry failures never raise exceptions to callers.

Automatic context attachment
-----------------------------
Every event automatically receives:
- module_name
- environment (from settings)
- timestamp
- severity
- trace_id / span_id (from OTel context when available, else from ORBIT ContextVar)
- correlation_id (from ORBIT ContextVar)
- project_id (when supplied)

Developer contract
------------------
Automatic instrumentation captures HTTP requests, SQL queries and agent/job
lifecycle events.  It cannot infer business-specific semantics from arbitrary
code.  Use record_event() for business events such as:

    record_event("workforce", "task.assignment.completed", project_id=42,
                 metadata={"task_id": 7, "employee_id": 3})

    record_event("agents", "agent.tool.invocation.failed", project_id=42,
                 metadata={"tool": "git_read", "error": "timeout"})
"""
from __future__ import annotations

import logging
import traceback as _traceback
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Generator

from app.observability.registry import module_registry

_REDACT_KEYS = frozenset({
    "password", "secret", "token", "api_key", "apikey", "authorization",
    "credential", "private_key", "access_key", "auth",
})


def _redact(d: dict) -> dict:
    return {k: "[REDACTED]" if any(r in k.lower() for r in _REDACT_KEYS) else v
            for k, v in d.items()}


def get_logger(module_name: str) -> logging.Logger:
    """Return a standard Python logger namespaced under orbit.<module_name>."""
    return logging.getLogger(f"orbit.{module_name}")


def get_current_trace_id() -> str | None:
    """Return the active OTel trace ID hex string, falling back to ORBIT ContextVar."""
    try:
        from opentelemetry import trace
        ctx = trace.get_current_span().get_span_context()
        if ctx and ctx.is_valid:
            return format(ctx.trace_id, "032x")
    except Exception:
        pass
    from app.services.trace_context import trace_id_var
    return trace_id_var.get()


def get_current_span_id() -> str | None:
    """Return the active OTel span ID hex string."""
    try:
        from opentelemetry import trace
        ctx = trace.get_current_span().get_span_context()
        if ctx and ctx.is_valid:
            return format(ctx.span_id, "016x")
    except Exception:
        pass
    return None


def register_module(name: str, *, display_name: str | None = None,
                    description: str = "", metadata: dict | None = None) -> None:
    """Register a module with the ORBIT module registry.

    Call this once at module import time::

        from app.observability import register_module
        register_module("my_module", display_name="My Module", description="...")
    """
    module_registry.register(name, display_name=display_name,
                              description=description, metadata=metadata or {})


def record_event(module_name: str, event_type: str, *,
                 project_id: int | None = None,
                 severity: str = "info",
                 status: str = "recorded",
                 title: str | None = None,
                 message: str = "",
                 metadata: dict | None = None,
                 correlation_id: str | None = None,
                 trace_id: str | None = None) -> None:
    """Persist a business or operational event to TelemetryEvent.

    This is the primary SDK method for business-level events that automatic
    instrumentation cannot infer.  Examples::

        record_event("workforce", "task.assignment.completed",
                     project_id=42, metadata={"task_id": 7})

        record_event("agents", "agent.tool.invocation.failed",
                     project_id=42, severity="error",
                     metadata={"tool": "git_read", "error": "timeout"})
    """
    _write_telemetry_event(
        source="sdk",
        module_name=module_name,
        event_type=event_type,
        severity=severity,
        status=status,
        title=title or event_type,
        message=message,
        project_id=project_id,
        metadata=metadata,
        correlation_id=correlation_id,
        trace_id=trace_id,
    )


def record_exception(module_name: str, exc: BaseException, *,
                     project_id: int | None = None,
                     event_type: str = "exception",
                     metadata: dict | None = None) -> None:
    """Record a sanitised exception (no raw stack frames in the message field)."""
    safe_type = type(exc).__name__
    # Truncate to avoid storing large stack traces in the DB.
    tb_lines = _traceback.format_exception(type(exc), exc, exc.__traceback__)
    safe_tb = "".join(tb_lines)[:2000]
    _write_telemetry_event(
        source="sdk",
        module_name=module_name,
        event_type=event_type,
        severity="error",
        status="error",
        title=f"{safe_type}: {str(exc)[:200]}",
        message=safe_type,
        project_id=project_id,
        metadata={**(metadata or {}), "exception_type": safe_type, "traceback": safe_tb},
    )


def record_metric(module_name: str, metric_name: str, value: float, *,
                  project_id: int | None = None,
                  unit: str = "",
                  metadata: dict | None = None) -> None:
    """Record a scalar metric observation."""
    _write_telemetry_event(
        source="metric",
        module_name=module_name,
        event_type=f"metric.{metric_name}",
        severity="info",
        status="recorded",
        title=metric_name,
        message=f"{metric_name}={value}{' ' + unit if unit else ''}",
        project_id=project_id,
        metadata={**(metadata or {}), "metric_name": metric_name,
                  "value": value, "unit": unit},
    )


@contextmanager
def trace_operation(module_name: str, operation: str, *,
                    project_id: int | None = None,
                    metadata: dict | None = None) -> Generator[None, None, None]:
    """Context manager that creates an OTel span and records start/end events.

    Usage::

        with trace_operation("workforce", "assign_task", project_id=42):
            do_work()
    """
    import time
    started = time.monotonic()
    _start_otel_span = _get_otel_span_cm(module_name, operation, project_id)
    span_cm = _start_otel_span()
    try:
        with span_cm:
            yield
        duration_ms = (time.monotonic() - started) * 1000
        _write_telemetry_event(
            source="sdk",
            module_name=module_name,
            event_type=f"{module_name}.{operation}",
            severity="info",
            status="success",
            title=operation,
            message=f"{operation} completed",
            project_id=project_id,
            duration_ms=duration_ms,
            metadata=metadata,
        )
    except Exception as exc:
        duration_ms = (time.monotonic() - started) * 1000
        _write_telemetry_event(
            source="sdk",
            module_name=module_name,
            event_type=f"{module_name}.{operation}",
            severity="error",
            status="error",
            title=operation,
            message=f"{operation} failed: {type(exc).__name__}",
            project_id=project_id,
            duration_ms=duration_ms,
            metadata=metadata,
        )
        raise


def _get_otel_span_cm(module_name: str, operation: str, project_id: int | None):
    """Return a context-manager factory for an OTel span (no-op if unavailable)."""
    from contextlib import nullcontext
    try:
        from opentelemetry import trace
        tracer = trace.get_tracer(f"orbit.{module_name}")

        def _cm():
            span = tracer.start_as_current_span(operation)
            if project_id is not None:
                try:
                    span.__enter__()
                    trace.get_current_span().set_attribute("orbit.project_id", project_id)
                    trace.get_current_span().set_attribute("orbit.module", module_name)
                    span.__exit__(None, None, None)
                except Exception:
                    pass
            return tracer.start_as_current_span(
                operation,
                attributes={"orbit.module": module_name,
                            **({"orbit.project_id": project_id} if project_id else {})},
            )
        return _cm
    except Exception:
        return nullcontext


def _write_telemetry_event(*, source: str, module_name: str, event_type: str,
                           severity: str, status: str, title: str, message: str,
                           project_id: int | None = None,
                           duration_ms: float | None = None,
                           metadata: dict | None = None,
                           correlation_id: str | None = None,
                           trace_id: str | None = None) -> None:
    """Best-effort write to TelemetryEvent; never raises."""
    try:
        from app.database.session import SessionLocal
        from app.models.telemetry_event import TelemetryEvent
        from app.services.trace_context import ensure_context

        resolved_correlation, resolved_trace = ensure_context(correlation_id, trace_id)
        span_id = get_current_span_id()
        safe_meta = _redact(metadata or {})

        row = TelemetryEvent(
            source=source,
            module_name=module_name,
            event_type=event_type,
            severity=severity,
            status=status,
            title=title[:200],
            message=message[:500],
            project_id=project_id,
            correlation_id=resolved_correlation,
            trace_id=resolved_trace,
            span_id=span_id,
            duration_ms=duration_ms,
            occurred_at=datetime.utcnow(),
            metadata_json=safe_meta,
        )
        db = SessionLocal()
        try:
            db.add(row)
            db.commit()
        except Exception:
            db.rollback()
            logging.getLogger(__name__).debug("TelemetryEvent write failed", exc_info=True)
        finally:
            db.close()
    except Exception:
        logging.getLogger(__name__).debug("_write_telemetry_event failed", exc_info=True)
