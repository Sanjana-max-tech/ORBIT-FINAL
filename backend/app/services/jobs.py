"""Persistence and state transitions for database-backed background work.

Claims are serialized through one small database row, then guarded again by a
conditional status update. MySQL row locks coordinate independent workers;
SQLite uses the same write transaction semantics for the test suite.
"""
from datetime import datetime, timedelta
import uuid

from sqlalchemy import and_, func, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import BackgroundJob, JobClaimGuard, Project
from app.services.job_context import (
    JobCancellationRequested,
    JobExecutionNoLongerOwned,
    current_job_context,
)
from app.services.trace_context import ensure_context

ARCHITECTURE_JOB = "architecture_generation"
SUPPORTED_JOB_TYPES = frozenset({"project_analysis", ARCHITECTURE_JOB})
TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})
ALLOWED_TRANSITIONS = {
    "queued": {"running", "cancelled"},
    "running": {"queued", "completed", "failed", "cancelled"},
    "completed": set(),
    "failed": set(),
    "cancelled": set(),
}


class InvalidJobTransition(ValueError):
    pass


class ArchitectureSourceChanged(ValueError):
    """The queued specification receipt no longer identifies the approved source."""


def transition_job(job: BackgroundJob, new_status: str, **changes) -> BackgroundJob:
    """Apply one legal lifecycle transition or reject it."""
    if new_status not in ALLOWED_TRANSITIONS.get(job.status, set()):
        raise InvalidJobTransition(f"Invalid job transition: {job.status} -> {new_status}")
    job.status = new_status
    for key, value in changes.items():
        if not hasattr(job, key):
            raise AttributeError(f"Unknown job field: {key}")
        setattr(job, key, value)
    return job


def submit_job(
    db: Session,
    *,
    project_id: int,
    job_type: str,
    initiated_by: str,
    input_payload: dict,
    initial_output: dict | None = None,
) -> BackgroundJob:
    if job_type not in SUPPORTED_JOB_TYPES:
        raise ValueError("Unsupported job type")
    if db.get(Project, project_id) is None:
        raise ValueError("Project not found")
    if not isinstance(input_payload, dict):
        raise ValueError("Job input must be an object")
    correlation_id, trace_id = ensure_context()
    job = BackgroundJob(
        job_id=str(uuid.uuid4()),
        project_id=project_id,
        job_type=job_type,
        correlation_id=correlation_id,
        trace_id=trace_id,
        status="queued",
        initiated_by=(initiated_by or "local-development")[:255],
        input_payload=input_payload,
        output_payload=initial_output,
        max_attempts=settings.ORBIT_JOB_MAX_ATTEMPTS,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_job(db: Session, project_id: int, job_id: str) -> BackgroundJob | None:
    return db.query(BackgroundJob).filter_by(job_id=job_id, project_id=project_id).first()


def list_project_jobs(db: Session, project_id: int, *, limit: int = 50, offset: int = 0) -> list[BackgroundJob]:
    return (db.query(BackgroundJob).filter_by(project_id=project_id)
            .order_by(BackgroundJob.created_at.desc(), BackgroundJob.job_id.desc())
            .offset(offset).limit(limit).all())


def request_job_cancellation(db: Session, project_id: int, job_id: str) -> BackgroundJob | None:
    job = (db.query(BackgroundJob).filter_by(job_id=job_id, project_id=project_id)
           .with_for_update().first())
    if job is None:
        return None
    if job.status == "queued":
        transition_job(
            job, "cancelled", cancellation_requested=True,
            completed_at=datetime.utcnow(), worker_id=None, lease_expires_at=None,
        )
    elif job.status == "running":
        job.cancellation_requested = True
    db.commit()
    db.refresh(job)
    return job


def _lock_claim_guard(db: Session) -> JobClaimGuard:
    guard = db.query(JobClaimGuard).filter_by(id=1).with_for_update().first()
    if guard is None:
        # Migrations seed this row. This also supports metadata-created test DBs.
        guard = JobClaimGuard(id=1, revision=0)
        db.add(guard)
        db.flush()
    guard.revision += 1
    db.flush()  # The write lock serializes claimers before the running count.
    return guard


def _recover_expired_leases(db: Session, now: datetime) -> None:
    expired = (db.query(BackgroundJob)
               .filter(BackgroundJob.status == "running", BackgroundJob.lease_expires_at <= now)
               .with_for_update().all())
    for job in expired:
        common = {"worker_id": None, "lease_expires_at": None}
        if job.cancellation_requested:
            transition_job(job, "cancelled", completed_at=now, error_message=None, **common)
        elif job.attempt_count < job.max_attempts:
            transition_job(
                job, "queued", next_attempt_at=now, error_message="Worker lease expired; retry scheduled.",
                completed_at=None, **common,
            )
        else:
            transition_job(
                job, "failed", completed_at=now, error_message="Worker lease expired; retry limit reached.",
                **common,
            )


def claim_next_job(
    db: Session,
    worker_id: str,
    *,
    lease_seconds: int | None = None,
    max_concurrent: int | None = None,
    now: datetime | None = None,
) -> BackgroundJob | None:
    """Atomically lease one queued job, recovering expired leases first."""
    now = now or datetime.utcnow()
    lease_seconds = lease_seconds or settings.ORBIT_JOB_LEASE_SECONDS
    max_concurrent = max_concurrent or settings.ORBIT_JOB_MAX_CONCURRENT_AI
    try:
        _lock_claim_guard(db)
        _recover_expired_leases(db, now)
        db.flush()
        active_count = (db.query(func.count(BackgroundJob.job_id))
                        .filter(BackgroundJob.status == "running").scalar() or 0)
        if active_count >= max_concurrent:
            db.commit()
            return None

        candidate = (db.query(BackgroundJob)
                     .filter(
                         BackgroundJob.status == "queued",
                         BackgroundJob.cancellation_requested.is_(False),
                         BackgroundJob.next_attempt_at <= now,
                     )
                     .order_by(BackgroundJob.created_at, BackgroundJob.job_id)
                     .with_for_update().first())
        if candidate is None:
            db.commit()
            return None

        result = db.execute(
            update(BackgroundJob)
            .where(BackgroundJob.job_id == candidate.job_id, BackgroundJob.status == "queued")
            .values(
                status="running",
                worker_id=worker_id,
                attempt_count=BackgroundJob.attempt_count + 1,
                started_at=func.coalesce(BackgroundJob.started_at, now),
                lease_expires_at=now + timedelta(seconds=lease_seconds),
                error_message=None,
            )
        )
        if result.rowcount != 1:
            db.rollback()
            return None
        db.commit()
        return db.query(BackgroundJob).filter_by(job_id=candidate.job_id).one()
    except Exception:
        db.rollback()
        raise


def renew_lease(db: Session, job_id: str, worker_id: str, *, lease_seconds: int | None = None,
                now: datetime | None = None) -> tuple[bool, bool]:
    """Extend an owned lease; return (owned, cancellation_requested)."""
    supplied_now = now
    lease_seconds = lease_seconds or settings.ORBIT_JOB_LEASE_SECONDS
    job = db.query(BackgroundJob).filter_by(job_id=job_id).with_for_update().first()
    if job is None or job.status != "running" or job.worker_id != worker_id:
        db.rollback()
        return False, False
    now = supplied_now or datetime.utcnow()
    if job.lease_expires_at is None or job.lease_expires_at <= now:
        # An expired owner cannot resurrect a lease. Another worker's recovery
        # transaction gets the next chance to requeue and claim the job.
        db.rollback()
        return False, False
    if job.cancellation_requested:
        db.commit()
        return True, True
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    db.commit()
    return True, False


def complete_job(db: Session, job_id: str, worker_id: str, output_payload: dict,
                 *, now: datetime | None = None) -> str:
    """Persist results only while this worker owns a live, uncancelled lease."""
    now = now or datetime.utcnow()
    job = db.query(BackgroundJob).filter_by(job_id=job_id).with_for_update().first()
    if job is None or job.status != "running" or job.worker_id != worker_id:
        db.rollback()
        return "lost"
    if job.cancellation_requested:
        transition_job(job, "cancelled", completed_at=now, output_payload=None,
                       error_message=None, worker_id=None, lease_expires_at=None)
        db.commit()
        return "cancelled"
    if job.lease_expires_at is None or job.lease_expires_at <= now:
        db.rollback()
        return "lost"
    transition_job(job, "completed", completed_at=now, output_payload=output_payload,
                   error_message=None, worker_id=None, lease_expires_at=None)
    db.commit()
    return "completed"


def cancel_owned_job(db: Session, job_id: str, worker_id: str, *, now: datetime | None = None) -> bool:
    now = now or datetime.utcnow()
    job = db.query(BackgroundJob).filter_by(job_id=job_id).with_for_update().first()
    if job is None or job.status != "running" or job.worker_id != worker_id:
        db.rollback()
        return False
    transition_job(job, "cancelled", completed_at=now,
                   output_payload=job.output_payload if job.job_type == ARCHITECTURE_JOB else None, error_message=None,
                   worker_id=None, lease_expires_at=None)
    db.commit()
    return True


def safe_job_error(exc: BaseException) -> str:
    """Return an allow-listed error summary; never expose raw exception text."""
    from fastapi import HTTPException
    from app.llm.ollama_client import (
        OllamaModelNotFound, OllamaRequestTimeout, OllamaResourceError, OllamaUnavailable,
    )
    if isinstance(exc, OllamaRequestTimeout):
        return "Project analysis timed out."
    if isinstance(exc, TimeoutError):
        return "Project analysis exceeded the configured job timeout."
    if isinstance(exc, OllamaResourceError):
        return "Ollama could not load the model because host resources are insufficient."
    if isinstance(exc, OllamaModelNotFound):
        return "The configured Ollama model is unavailable."
    if isinstance(exc, OllamaUnavailable):
        return "Ollama is unavailable."
    if isinstance(exc, HTTPException):
        if exc.status_code == 504:
            return "Project analysis timed out."
        if exc.status_code == 503:
            if exc.detail == "Ollama is unavailable":
                return "Ollama is unavailable."
            if exc.detail == "Configured Ollama model is unavailable":
                return "The configured Ollama model is unavailable."
            if isinstance(exc.detail, str) and exc.detail.startswith(
                "Ollama could not load the configured model with currently available resources."
            ):
                return "Ollama could not load the model because host resources are insufficient."
            return "The analysis service is unavailable or lacks resources."
        if exc.status_code == 502:
            return "The analysis service returned an invalid structured response."
    return "Project analysis failed. The worker may retry this operation."


def fail_job(db: Session, job_id: str, worker_id: str, exc: BaseException,
             *, now: datetime | None = None) -> str:
    now = now or datetime.utcnow()
    job = db.query(BackgroundJob).filter_by(job_id=job_id).with_for_update().first()
    if job is None or job.status != "running" or job.worker_id != worker_id:
        db.rollback()
        return "lost"
    output = job.output_payload if job.job_type == ARCHITECTURE_JOB else None
    if job.cancellation_requested:
        transition_job(job, "cancelled", completed_at=now, output_payload=output,
                       error_message=None, worker_id=None, lease_expires_at=None)
        db.commit()
        return "cancelled"
    if job.job_type == ARCHITECTURE_JOB:
        message = ("The approved specification changed. Start generation from the current specification."
                   if isinstance(exc, ArchitectureSourceChanged) else
                   "Architecture generation paused. Resume to reuse validated sections.")
        retry = isinstance(exc, TimeoutError)
    else:
        message = safe_job_error(exc)
        retry = True
    if retry and job.attempt_count < job.max_attempts:
        delay = settings.ORBIT_JOB_RETRY_BACKOFF_SECONDS * max(1, job.attempt_count)
        transition_job(job, "queued", error_message=message, next_attempt_at=now + timedelta(seconds=delay),
                       output_payload=output, completed_at=None, worker_id=None, lease_expires_at=None)
        result = "queued"
    else:
        transition_job(job, "failed", error_message=message, output_payload=output,
                       completed_at=now, worker_id=None, lease_expires_at=None)
        result = "failed"
    db.commit()
    return result


def get_owned_job_state(db: Session, job_id: str, worker_id: str) -> tuple[str | None, bool]:
    job = db.query(BackgroundJob).filter_by(job_id=job_id).first()
    if job is None or job.status != "running" or job.worker_id != worker_id:
        return None, False
    return job.status, bool(job.cancellation_requested)


def ensure_job_can_publish(db: Session) -> BackgroundJob | None:
    """Hold the job row lock across analysis persistence, rejecting cancelled work."""
    context = current_job_context.get()
    if context is None:
        return
    job = (db.query(BackgroundJob).filter_by(job_id=context.job_id).populate_existing()
           .with_for_update().first())
    if job is None or job.status != "running" or job.worker_id != context.worker_id:
        raise JobExecutionNoLongerOwned("The worker no longer owns this job")
    if job.cancellation_requested:
        raise JobCancellationRequested("Cancellation requested before analysis persistence")
    if job.lease_expires_at is None or job.lease_expires_at <= datetime.utcnow():
        raise JobExecutionNoLongerOwned("The worker lease expired before analysis persistence")
    return job
