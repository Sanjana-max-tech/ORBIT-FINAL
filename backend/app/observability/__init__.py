"""ORBIT Observability SDK – public surface.

Usage example (any ORBIT module)::

    from app.observability import get_logger, record_event, record_exception, record_metric, trace_operation, register_module

    register_module("my_module", display_name="My Module")
    logger = get_logger("my_module")

    with trace_operation("my_module", "do_work", project_id=42):
        logger.info("doing work")
        record_event("my_module", "work.completed", project_id=42, metadata={"items": 5})
        record_metric("my_module", "items_processed", 5, project_id=42)
"""

from app.observability.sdk import (
    get_logger,
    get_current_trace_id,
    get_current_span_id,
    record_event,
    record_exception,
    record_metric,
    trace_operation,
    register_module,
)
from app.observability.registry import module_registry

__all__ = [
    "get_logger",
    "get_current_trace_id",
    "get_current_span_id",
    "record_event",
    "record_exception",
    "record_metric",
    "trace_operation",
    "register_module",
    "module_registry",
]
