"""OTel SpanExporter that writes completed spans to TelemetryEvent.

This exporter runs inside the BatchSpanProcessor thread.  It opens its own
short-lived database session per batch to avoid interfering with request
sessions.  Failures are logged and swallowed so telemetry outages never
affect normal business operations.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Sequence

logger = logging.getLogger(__name__)

_REDACT_KEYS = frozenset({
    "password", "secret", "token", "api_key", "apikey", "authorization",
    "credential", "private_key", "access_key", "auth",
})


def _redact(attrs: dict) -> dict:
    return {
        k: "[REDACTED]" if any(r in k.lower() for r in _REDACT_KEYS) else v
        for k, v in attrs.items()
    }


class OrbitSpanExporter:
    """Writes OTel spans as TelemetryEvent rows (source='trace')."""

    def export(self, spans: Sequence) -> int:  # returns SpanExportResult int
        try:
            from opentelemetry.sdk.trace.export import SpanExportResult
            self._write_spans(spans)
            return SpanExportResult.SUCCESS
        except Exception:
            logger.debug("OrbitSpanExporter batch failed", exc_info=True)
            try:
                from opentelemetry.sdk.trace.export import SpanExportResult
                return SpanExportResult.FAILURE
            except Exception:
                return 1  # FAILURE

    def _write_spans(self, spans: Sequence) -> None:
        from app.database.session import SessionLocal
        from app.models.telemetry_event import TelemetryEvent

        rows = []
        for span in spans:
            try:
                rows.append(self._span_to_row(span))
            except Exception:
                logger.debug("Span conversion failed", exc_info=True)

        if not rows:
            return

        db = SessionLocal()
        try:
            db.bulk_save_objects(rows)
            db.commit()
        except Exception:
            db.rollback()
            logger.warning("TelemetryEvent bulk insert failed")
        finally:
            db.close()

    def _span_to_row(self, span) -> "TelemetryEvent":
        from app.models.telemetry_event import TelemetryEvent

        ctx = span.get_span_context()
        trace_id_hex = format(ctx.trace_id, "032x") if ctx else None
        span_id_hex = format(ctx.span_id, "016x") if ctx else None

        attrs = dict(span.attributes or {})
        project_id_raw = attrs.get("orbit.project_id") or attrs.get("project_id")
        try:
            project_id = int(project_id_raw) if project_id_raw is not None else None
        except (TypeError, ValueError):
            project_id = None

        module_name = (attrs.get("orbit.module") or attrs.get("http.route", "")
                       .lstrip("/").split("/")[0] or "orbit")

        status_code = getattr(getattr(span, "status", None), "status_code", None)
        status_name = status_code.name.lower() if status_code else "ok"
        severity = "error" if status_name == "error" else "info"

        started_ns = span.start_time or 0
        ended_ns = span.end_time or started_ns
        duration_ms = max(0.0, (ended_ns - started_ns) / 1_000_000)

        started_at = datetime.fromtimestamp(started_ns / 1e9, tz=timezone.utc).replace(tzinfo=None)

        safe_attrs = _redact(attrs)

        return TelemetryEvent(
            source="trace",
            module_name=module_name,
            event_type="span",
            severity=severity,
            status=status_name,
            title=span.name,
            message=f"Span: {span.name}",
            project_id=project_id,
            trace_id=trace_id_hex,
            span_id=span_id_hex,
            duration_ms=duration_ms,
            occurred_at=started_at,
            metadata_json=safe_attrs,
        )

    def shutdown(self) -> None:
        pass

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
