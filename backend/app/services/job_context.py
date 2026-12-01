"""Execution context used to guard job-owned analysis persistence."""
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass(frozen=True)
class JobExecutionContext:
    job_id: str
    worker_id: str


current_job_context: ContextVar[JobExecutionContext | None] = ContextVar(
    "orbit_current_job_context", default=None,
)


class JobCancellationRequested(Exception):
    """Raised before side effects when the current durable job was cancelled."""


class JobExecutionNoLongerOwned(Exception):
    """Raised when this worker lost its lease before persisting analysis."""
