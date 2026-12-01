from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


EventSource = Literal["audit", "ai", "job", "agent", "agent_task"]
EventSeverity = Literal["error", "warning", "info"]


class UnifiedEvent(BaseModel):
    """Safe, source-neutral representation of a project event."""

    model_config = ConfigDict(extra="forbid")

    event_id: str
    source: EventSource
    event_type: str
    timestamp: datetime
    severity: EventSeverity
    status: str
    title: str
    message: str
    project_id: int
    correlation_id: str | None = None
    trace_id: str | None = None
    duration_ms: float | None = None
    context: dict[str, object] = Field(default_factory=dict)


class UnifiedEventPage(BaseModel):
    items: list[UnifiedEvent]
    total: int
    limit: int
    offset: int
    has_more: bool


class EventDetail(UnifiedEvent):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    json_view: dict[str, object] = Field(alias="json")


class RelatedEvent(BaseModel):
    event_id: str
    source: EventSource
    relationship: Literal["shared_correlation_id", "shared_trace_id", "execution_reference"]


class RelatedEventPage(BaseModel):
    event_id: str
    related_events: list[RelatedEvent]
    total: int


class SummaryWindow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: datetime | None = Field(default=None, alias="from")
    to: datetime | None = None


class ActivitySummary(BaseModel):
    total: int


class AIExecutionSummary(BaseModel):
    total: int
    successful: int
    failed: int
    success_rate: float
    failure_rate: float


class BackgroundJobSummary(BaseModel):
    total: int
    completed: int
    failed: int
    running: int
    pending: int
    cancelled: int


class IncidentSummary(BaseModel):
    count: int | None
    evaluation_status: Literal["not_evaluated", "evaluated"]


class ExecutionBreakdownItem(BaseModel):
    operation: str
    category: str
    count: int


class TelemetrySummary(BaseModel):
    sources: dict[str, int | None]
    available_sources: list[str]
    unavailable_sources: list[str]


class ProjectLogSummary(BaseModel):
    project_id: int
    window: SummaryWindow
    activity: ActivitySummary
    ai_executions: AIExecutionSummary
    background_jobs: BackgroundJobSummary
    incidents: IncidentSummary
    execution_breakdown: list[ExecutionBreakdownItem]
    telemetry: TelemetrySummary
