"""Native, optional-persistence AI execution tracing."""
import logging
from datetime import datetime, timezone
from uuid import uuid4

from app.database.session import SessionLocal
from app.models import AIExecutionTrace, Project
from app.services.trace_context import ensure_context, trace_id_var

logger = logging.getLogger(__name__)


def new_execution_id() -> str:
    return str(uuid4())


def save_execution(*, execution_id: str, operation: str, provider: str, model_name: str,
                   started_at: datetime, ended_at: datetime, status: str, project_id: int | None = None,
                   analysis_id: int | None = None, validation_status: str | None = None,
                   error_category: str | None = None, error_message: str | None = None,
                   prompt_template: str | None = None, prompt_version: str | None = None,
                   retry_count: int = 0, input_tokens: int | None = None,
                   output_tokens: int | None = None, metadata: dict | None = None) -> None:
    """Best-effort trace write; observability outages must not fail project work."""
    duration = max(0.0, (ended_at - started_at).total_seconds() * 1000)
    correlation_id, trace_id = ensure_context(trace_id=trace_id_var.get() or execution_id)
    from app.llm.policy import get_policy, current_execution_ids
    metadata = {"selected_mode": get_policy().mode, "human_review_required": True, **(metadata or {})}
    logger.info("ai_execution", extra={"execution_id": execution_id, "operation": operation,
                 "provider": provider, "model": model_name, "status": status, "duration_ms": duration,
                 "project_id": project_id, "error_category": error_category})
    from app.services.langfuse_adapter import langfuse_adapter
    langfuse_adapter.emit_execution({"execution_id": execution_id, "operation": operation,
                                     "status": status, "project_id": project_id})
    db = None
    try:
        db = SessionLocal()
        # An intake project may still belong to another uncommitted transaction.
        # Checking visibility first avoids waiting on its MySQL foreign-key lock.
        saved_project_id = project_id
        if project_id is not None and db.get(Project, project_id) is None:
            saved_project_id = None
            metadata = {**metadata, "pending_project_id": project_id}
        db.add(AIExecutionTrace(execution_id=execution_id, operation=operation, provider=provider,
            model_name=model_name, started_at=started_at, ended_at=ended_at, duration_ms=duration,
            response_status=status, project_id=saved_project_id, analysis_id=analysis_id,
            correlation_id=correlation_id, trace_id=trace_id,
            validation_status=validation_status, error_category=error_category,
            error_message=(error_message or "")[:1000] or None,
            prompt_template=prompt_template, prompt_version=prompt_version,
            retry_count=retry_count, input_tokens=input_tokens, output_tokens=output_tokens,
            metadata_json=metadata or {}))
        db.commit()
        execution_ids = current_execution_ids.get()
        if execution_ids is not None:
            execution_ids.append(execution_id)
    except Exception:
        if db is not None:
            db.rollback()
        logger.warning("Unable to persist AI execution trace")
    finally:
        if db is not None:
            db.close()


def link_analysis_executions(db, project_id, analysis_id):
    """Attach this operation's traces when its project and analysis can be saved."""
    from app.llm.policy import current_execution_ids
    execution_ids = current_execution_ids.get()
    if not execution_ids:
        return
    try:
        with db.begin_nested():
            db.query(AIExecutionTrace).filter(
                AIExecutionTrace.execution_id.in_(execution_ids),
                AIExecutionTrace.analysis_id.is_(None),
            ).update({"project_id": project_id, "analysis_id": analysis_id}, synchronize_session=False)
    except Exception:
        logger.warning("Unable to link AI execution traces to analysis")


def list_executions(db, project_id: int, limit: int = 100):
    return db.query(AIExecutionTrace).filter_by(project_id=project_id).order_by(
        AIExecutionTrace.started_at.desc()).limit(min(max(limit, 1), 500)).all()
