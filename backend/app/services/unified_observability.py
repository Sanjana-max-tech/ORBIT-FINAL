"""Project-scoped unified event queries over existing ORBIT records."""
from datetime import datetime
from typing import Any, Sequence

from sqlalchemy import String, case, cast, func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.models import AgentExecution, AgentTask, AIExecutionTrace, AuditEvent, BackgroundJob
from app.schemas.observability import EventDetail, UnifiedEvent, UnifiedEventPage

_FAILURES = ("failed", "error", "failure")


def _severity(status, error=None):
    lowered = func.lower(func.coalesce(status, ""))
    failed = or_(lowered.in_(_FAILURES), error.is_not(None)) if error is not None else lowered.in_(_FAILURES)
    return case((failed, literal("error")), (lowered == "cancelled", literal("warning")),
                else_=literal("info"))


def _branch(model, *, source: str, id_column, time_column, status_column, title_column,
            message_column, project_column, correlation_column=None, trace_column=None,
            duration_column=None, error_column=None, event_type_column=None,
            extra_filters=()):
    status = cast(status_column, String)
    title = cast(title_column, String)
    message = cast(message_column, String)
    fields = [
        cast(id_column, String).label("event_id"), literal(source).label("source"),
        cast(event_type_column if event_type_column is not None else title_column, String).label("event_type"),
        time_column.label("timestamp"), _severity(status, error_column).label("severity"),
        status.label("status"), title.label("title"), message.label("message"),
        project_column.label("project_id"),
        (cast(correlation_column, String) if correlation_column is not None else literal(None, type_=String())).label("correlation_id"),
        (cast(trace_column, String) if trace_column is not None else literal(None, type_=String())).label("trace_id"),
        (duration_column if duration_column is not None else literal(None)).label("duration_ms"),
    ]
    return select(*fields).select_from(model).where(*extra_filters)


def _event_contexts(db: Session, rows, project_id: int) -> dict[tuple[str, str], dict[str, Any]]:
    """Batch-load allowlisted context for a page, always retaining project predicates."""
    ids = {source: [row["event_id"] for row in rows if row["source"] == source]
           for source in ("audit", "ai", "job", "agent", "agent_task")}
    contexts: dict[tuple[str, str], dict[str, Any]] = {}
    if ids["audit"]:
        records = db.query(AuditEvent.id, AuditEvent.category, AuditEvent.entity_type,
                           AuditEvent.entity_id, AuditEvent.actor_type).filter(
            AuditEvent.project_id == project_id, AuditEvent.id.in_(ids["audit"])).all()
        contexts.update({("audit", str(r.id)): {k: v for k, v in {
            "category": r.category, "entity_type": r.entity_type, "entity_id": r.entity_id,
            "actor_type": r.actor_type}.items() if v is not None} for r in records})
    if ids["ai"]:
        records = db.query(AIExecutionTrace.execution_id, AIExecutionTrace.provider, AIExecutionTrace.model_name,
                           AIExecutionTrace.validation_status, AIExecutionTrace.retry_count,
                           AIExecutionTrace.metadata_json).filter(
            AIExecutionTrace.project_id == project_id, AIExecutionTrace.execution_id.in_(ids["ai"])).all()
        contexts.update({("ai", r.execution_id): {k: v for k, v in {
            "provider": r.provider, "model": r.model_name, "validation_status": r.validation_status,
            "retry_count": r.retry_count,
            "agent_execution_id": (r.metadata_json or {}).get("agent_execution_id")}.items()
            if v is not None} for r in records})
    if ids["job"]:
        records = db.query(BackgroundJob.job_id, BackgroundJob.job_type,
                           BackgroundJob.attempt_count).filter(
            BackgroundJob.project_id == project_id, BackgroundJob.job_id.in_(ids["job"])).all()
        contexts.update({("job", r.job_id): {"job_type": r.job_type, "attempt_count": r.attempt_count}
                         for r in records})
    if ids["agent"]:
        numeric_ids = [int(value) for value in ids["agent"]]
        records = db.query(AgentExecution.id, AgentExecution.definition_id).filter(
            AgentExecution.project_id == project_id, AgentExecution.id.in_(numeric_ids)).all()
        contexts.update({("agent", str(r.id)): {"definition_id": r.definition_id} for r in records})
    if ids["agent_task"]:
        numeric_ids = [int(value) for value in ids["agent_task"]]
        records = db.query(AgentTask.id, AgentTask.task_type, AgentTask.sequence,
                           AgentTask.tool_name).join(AgentExecution,
            AgentExecution.id == AgentTask.execution_id).filter(
            AgentExecution.project_id == project_id, AgentTask.id.in_(numeric_ids)).all()
        contexts.update({("agent_task", str(r.id)): {k: v for k, v in {
            "task_type": r.task_type, "sequence": r.sequence, "tool_name": r.tool_name}.items()
            if v is not None} for r in records})
    return contexts


def list_unified_events(db: Session, *, project_id: int, source: str = "all",
                        severity: str | None = None, status: str | None = None,
                        q: str | None = None, from_time: datetime | None = None,
                        to_time: datetime | None = None, sort_by: str = "timestamp",
                        sort_order: str = "desc", limit: int = 50, offset: int = 0,
                        event_type: str | None = None, correlation_id: str | None = None,
                        trace_id: str | None = None, event_id: str | None = None,
                        event_ids: Sequence[str] | None = None,
                        include_total: bool = True) -> UnifiedEventPage:
    """Union source rows in SQL, applying project isolation before filters/paging."""
    branches = []
    if source in ("all", "audit"):
        branch = _branch(AuditEvent, source="audit", id_column=AuditEvent.id,
            time_column=AuditEvent.occurred_at, status_column=literal("recorded"),
            title_column=AuditEvent.action, message_column=AuditEvent.entity_type,
            project_column=AuditEvent.project_id, correlation_column=AuditEvent.correlation_id,
            trace_column=AuditEvent.trace_id,
            event_type_column=AuditEvent.category,
            extra_filters=(AuditEvent.project_id == project_id,))
        branches.append(branch)
    if source in ("all", "ai"):
        branch = _branch(AIExecutionTrace, source="ai", id_column=AIExecutionTrace.execution_id,
            time_column=AIExecutionTrace.started_at, status_column=AIExecutionTrace.response_status,
            title_column=AIExecutionTrace.operation, message_column=literal("AI execution"),
            project_column=AIExecutionTrace.project_id, correlation_column=AIExecutionTrace.correlation_id,
            trace_column=func.coalesce(AIExecutionTrace.trace_id, AIExecutionTrace.execution_id),
            duration_column=AIExecutionTrace.duration_ms, error_column=AIExecutionTrace.error_category,
            event_type_column=literal("ai.execution"),
            extra_filters=(AIExecutionTrace.project_id == project_id,))
        branches.append(branch)
    if source in ("all", "job"):
        safe_message = case((BackgroundJob.status == "failed", literal("Background job failed")),
                            else_=literal("Background job state"))
        branch = _branch(BackgroundJob, source="job", id_column=BackgroundJob.job_id,
            time_column=BackgroundJob.created_at, status_column=BackgroundJob.status,
            title_column=BackgroundJob.job_type, message_column=safe_message,
            project_column=BackgroundJob.project_id, correlation_column=BackgroundJob.correlation_id,
            trace_column=BackgroundJob.trace_id,
            extra_filters=(BackgroundJob.project_id == project_id,))
        branches.append(branch)
    if source in ("all", "agent"):
        safe_message = case((AgentExecution.status == "failed", literal("Agent execution failed")),
                            else_=literal("Agent execution state"))
        branch = _branch(AgentExecution, source="agent", id_column=AgentExecution.id,
            time_column=AgentExecution.created_at, status_column=AgentExecution.status,
            title_column=literal("Agent execution"), message_column=safe_message,
            project_column=AgentExecution.project_id, correlation_column=AgentExecution.correlation_id,
            trace_column=func.coalesce(AgentExecution.trace_id, cast(AgentExecution.id, String)),
            event_type_column=literal("agent.execution"),
            extra_filters=(AgentExecution.project_id == project_id,),
            )
        branches.append(branch)
    if source in ("all", "agent_task"):
        safe_message = case((AgentTask.status == "failed", literal("Agent task failed")),
                            else_=literal("Agent task state"))
        branch = _branch(AgentTask, source="agent_task", id_column=AgentTask.id,
            time_column=AgentTask.created_at, status_column=AgentTask.status,
            title_column=AgentTask.task_type, message_column=safe_message,
            project_column=AgentExecution.project_id, correlation_column=AgentTask.correlation_id,
            trace_column=func.coalesce(AgentTask.trace_id, AgentExecution.trace_id, cast(AgentTask.execution_id, String)),
            event_type_column=literal("agent.task"),
            extra_filters=(AgentTask.execution_id == AgentExecution.id,
                           AgentExecution.project_id == project_id),
            )
        branches.append(branch)

    events = union_all(*branches).subquery("project_events")
    query = select(events)
    count_query = select(func.count()).select_from(events)
    filters = []
    if from_time is not None:
        filters.append(events.c.timestamp >= from_time)
    if to_time is not None:
        filters.append(events.c.timestamp <= to_time)
    if severity is not None:
        filters.append(events.c.severity == severity)
    if status is not None:
        filters.append(func.lower(events.c.status) == status.lower())
    if event_type is not None:
        filters.append(func.lower(events.c.event_type) == event_type.lower())
    if correlation_id is not None:
        filters.append(events.c.correlation_id == correlation_id)
    if trace_id is not None:
        filters.append(events.c.trace_id == trace_id)
    if event_id is not None:
        filters.append(events.c.event_id == event_id)
    if event_ids is not None:
        filters.append(events.c.event_id.in_(event_ids))
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(*[events.c[name].ilike(pattern) for name in
                             ("title", "message", "event_type", "source", "status",
                              "correlation_id", "trace_id")]))
    if filters:
        query = query.where(*filters)
        count_query = count_query.where(*filters)

    total = db.execute(count_query).scalar_one() if include_total else None
    sort_column = events.c[sort_by]
    ordering = sort_column.asc() if sort_order == "asc" else sort_column.desc()
    rows = db.execute(query.order_by(ordering, events.c.source.asc(), events.c.event_id.asc())
                      .limit(limit).offset(offset)).mappings().all()
    if total is None:
        total = len(rows)
    contexts = _event_contexts(db, rows, project_id)
    items = [UnifiedEvent(**dict(row), context=contexts.get((row["source"], row["event_id"]), {}))
             for row in rows]
    return UnifiedEventPage(items=items, total=total, limit=limit, offset=offset,
                            has_more=offset + len(items) < total)


def get_unified_event(db: Session, *, project_id: int, source: str, event_id: str) -> EventDetail | None:
    page = list_unified_events(db, project_id=project_id, source=source, event_id=event_id,
                               limit=1, include_total=False)
    if not page.items:
        return None
    event = page.items[0]
    return EventDetail(**event.model_dump(), json_view=event.model_dump(mode="json"))


def get_related_events(db: Session, *, project_id: int, source: str,
                       event_id: str, limit: int = 50) -> list[tuple[UnifiedEvent, str]] | None:
    """Find explicitly linked rows; no time-proximity inference is used."""
    selected = get_unified_event(db, project_id=project_id, source=source, event_id=event_id)
    if selected is None:
        return None
    candidates: dict[tuple[str, str], str] = {}
    if selected.correlation_id:
        page = list_unified_events(db, project_id=project_id, source="audit",
                                   correlation_id=selected.correlation_id, limit=limit + 1)
        for event in page.items:
            key = (event.source, event.event_id)
            if key != (source, event_id):
                candidates.setdefault(key, "shared_correlation_id")
    if selected.trace_id:
        page = list_unified_events(db, project_id=project_id, trace_id=selected.trace_id, limit=limit + 1)
        for event in page.items:
            key = (event.source, event.event_id)
            if key != (source, event_id):
                candidates.setdefault(key, "shared_trace_id")

    linked_agent_id = selected.context.get("agent_execution_id")
    if source == "agent":
        linked_agent_id = int(event_id)
    try:
        linked_agent_id = int(linked_agent_id) if linked_agent_id is not None else None
    except (TypeError, ValueError):
        linked_agent_id = None
    if linked_agent_id is not None:
        linked_trace = list_unified_events(db, project_id=project_id, trace_id=str(linked_agent_id),
                                           limit=limit + 1)
        for event in linked_trace.items:
            key = (event.source, event.event_id)
            if key != (source, event_id):
                relationship = "execution_reference" if event.source == "agent" else "shared_trace_id"
                candidates.setdefault(key, relationship)
        traces = db.query(AIExecutionTrace.execution_id).filter(
            AIExecutionTrace.project_id == project_id,
            AIExecutionTrace.metadata_json["agent_execution_id"].as_integer() == int(linked_agent_id),
        ).limit(limit + 1).all()
        for (execution_id,) in traces:
            key = ("ai", execution_id)
            if key != (source, event_id):
                candidates.setdefault(key, "execution_reference")
        agent = list_unified_events(db, project_id=project_id, source="agent",
                                   event_id=str(linked_agent_id), limit=1)
        if agent.items and ("agent", str(linked_agent_id)) != (source, event_id):
            candidates.setdefault(("agent", str(linked_agent_id)), "execution_reference")

    found: list[tuple[UnifiedEvent, str]] = []
    bounded = list(candidates.items())[:limit]
    by_source: dict[str, list[str]] = {}
    relationships = {}
    for (related_source, related_id), relationship in bounded:
        by_source.setdefault(related_source, []).append(related_id)
        relationships[(related_source, related_id)] = relationship
    for related_source, related_ids in by_source.items():
        page = list_unified_events(db, project_id=project_id, source=related_source,
                                   event_ids=related_ids, limit=len(related_ids), include_total=False)
        found.extend((event, relationships[(event.source, event.event_id)]) for event in page.items)
    return found
