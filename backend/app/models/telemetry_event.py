"""TelemetryEvent – central store for SDK events, OTel spans and HTTP metrics.

This table is additive: existing tables (audit_events, ai_execution_traces,
background_jobs, agent_executions, agent_tasks) remain the canonical source
for their respective domains.  TelemetryEvent stores:

- source='sdk'    : business events recorded via record_event()
- source='trace'  : OTel spans exported by OrbitSpanExporter
- source='metric' : scalar metrics recorded via record_metric()
- source='http'   : per-request HTTP metrics from the middleware
"""
from sqlalchemy import Column, DateTime, Float, Index, Integer, JSON, String, Text
from sqlalchemy.sql import func

from app.database.session import Base


class TelemetryEvent(Base):
    __tablename__ = "telemetry_events"
    __table_args__ = (
        Index("ix_telemetry_project_time", "project_id", "occurred_at"),
        Index("ix_telemetry_module_time", "module_name", "occurred_at"),
        Index("ix_telemetry_source_type", "source", "event_type"),
        Index("ix_telemetry_trace_id", "trace_id"),
        Index("ix_telemetry_correlation_id", "correlation_id"),
        Index("ix_telemetry_severity", "severity"),
    )

    id = Column(Integer, primary_key=True)
    source = Column(String(32), nullable=False, index=True)          # sdk | trace | metric | http
    module_name = Column(String(80), nullable=False, index=True)
    event_type = Column(String(120), nullable=False, index=True)
    severity = Column(String(16), nullable=False, server_default="info")
    status = Column(String(32), nullable=False, server_default="recorded")
    title = Column(String(200), nullable=False)
    message = Column(Text, nullable=True)
    project_id = Column(Integer, nullable=True, index=True)          # no FK – cross-project telemetry
    correlation_id = Column(String(64), nullable=True)
    trace_id = Column(String(64), nullable=True)
    span_id = Column(String(32), nullable=True)
    duration_ms = Column(Float, nullable=True)
    occurred_at = Column(DateTime, nullable=False, server_default=func.now(), index=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
