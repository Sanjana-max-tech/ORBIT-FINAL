"""Standalone worker process for durable ORBIT jobs.

Start with ``python -m app.worker`` from the backend directory after applying
the Alembic migrations. The database is the queue; no in-memory broker is used.
"""
import asyncio
import logging
import os
import signal
import socket
import threading
from typing import Callable
from uuid import uuid4

from app.core.config import settings
from app.database.session import SessionLocal, TEST_DATABASE_MODE, verify_test_database
from app.schemas.llm import AnalyzeProjectRequest
from app.services.jobs import (
    ARCHITECTURE_JOB,
    cancel_owned_job,
    claim_next_job,
    complete_job,
    fail_job,
    renew_lease,
)
from app.services.job_context import JobExecutionContext, current_job_context

logger = logging.getLogger("orbit.worker")


async def _run_existing_analysis(project_id: int, payload: dict, db):
    """Call the same project-analysis workflow exposed by the synchronous API."""
    # Import lazily so worker service initialization does not couple app startup
    # or API router registration to worker execution.
    from app.api.routes.analyses import analyze_project_endpoint
    from app.llm.policy import policy_scope

    with policy_scope(db):
        return await analyze_project_endpoint(
            project_id,
            AnalyzeProjectRequest.model_validate(payload),
            db,
        )


class JobWorker:
    def __init__(
        self,
        *,
        session_factory=SessionLocal,
        worker_id: str | None = None,
        analysis_runner: Callable | None = None,
        lease_seconds: int | None = None,
        heartbeat_seconds: float | None = None,
        execution_timeout_seconds: int | None = None,
        max_concurrent: int | None = None,
    ):
        self.session_factory = session_factory
        self.worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:8]}"
        self.analysis_runner = analysis_runner or _run_existing_analysis
        self.lease_seconds = lease_seconds or settings.ORBIT_JOB_LEASE_SECONDS
        self.heartbeat_seconds = heartbeat_seconds or settings.ORBIT_JOB_HEARTBEAT_SECONDS
        self.execution_timeout_seconds = execution_timeout_seconds or settings.ORBIT_JOB_TIMEOUT_SECONDS
        self.max_concurrent = max_concurrent or settings.ORBIT_JOB_MAX_CONCURRENT_AI

    def run_once(self) -> bool:
        """Claim and execute one job. Return False when no work is claimable."""
        db = self.session_factory()
        try:
            job = claim_next_job(
                db, self.worker_id, lease_seconds=self.lease_seconds,
                max_concurrent=self.max_concurrent,
            )
            if job is None:
                return False
            snapshot = {
                "job_id": job.job_id,
                "project_id": job.project_id,
                "job_type": job.job_type,
                "correlation_id": job.correlation_id,
                "trace_id": job.trace_id,
                "input_payload": dict(job.input_payload or {}),
            }
        finally:
            db.close()
        asyncio.run(self.execute_claimed(snapshot))
        return True

    async def execute_claimed(self, job: dict) -> str:
        """Run with lease heartbeats and cooperative cancellation polling."""
        execution_db = self.session_factory()
        try:
            return await self._execute_claimed(job, execution_db)
        finally:
            execution_db.close()

    async def _execute_claimed(self, job: dict, execution_db) -> str:
        task = asyncio.create_task(self._execute_analysis(job, execution_db))
        started = asyncio.get_running_loop().time()
        while not task.done():
            elapsed = asyncio.get_running_loop().time() - started
            remaining = max(0, self.execution_timeout_seconds - elapsed)
            done, _pending = await asyncio.wait({task}, timeout=min(self.heartbeat_seconds, remaining))
            if not done:
                if remaining <= 0:
                    task.cancel()
                    try:
                        await task
                    except BaseException:
                        pass
                    execution_db.rollback()
                    return fail_job(
                        execution_db, job["job_id"], self.worker_id,
                        TimeoutError("Configured background job timeout elapsed"),
                    )
                state_db = self.session_factory()
                try:
                    owned, cancellation_requested = renew_lease(
                        state_db, job["job_id"], self.worker_id, lease_seconds=self.lease_seconds,
                    )
                    if cancellation_requested:
                        cancel_owned_job(state_db, job["job_id"], self.worker_id)
                finally:
                    state_db.close()
                if not owned or cancellation_requested:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                    return "cancelled" if cancellation_requested else "lost"

        try:
            result = task.result()
            output = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
            if not isinstance(output, dict):
                raise TypeError("Project analysis did not return a structured object")
        except asyncio.CancelledError:
            # A shutdown signal does not cancel active work. This path is used
            # only after a cancellation request or a lost lease.
            execution_db.rollback()
            cancel_owned_job(execution_db, job["job_id"], self.worker_id)
            return "cancelled"
        except Exception as exc:
            logger.warning("Job %s failed with %s", job["job_id"], type(exc).__name__)
            execution_db.rollback()
            return fail_job(execution_db, job["job_id"], self.worker_id, exc)

        return complete_job(execution_db, job["job_id"], self.worker_id, output)

    async def _execute_analysis(self, job: dict, db):
        from app.services.trace_context import reset_trace_context, set_trace_context

        trace_tokens = set_trace_context(job.get("correlation_id"), job.get("trace_id"))
        context_token = current_job_context.set(JobExecutionContext(job["job_id"], self.worker_id))
        try:
            if job["job_type"] == ARCHITECTURE_JOB:
                from app.api.routes.architectures import execute_architecture_generation
                return await execute_architecture_generation(db, job)
            if job["job_type"] != "project_analysis":
                raise ValueError("Unsupported persisted job type")
            return await self.analysis_runner(job["project_id"], job["input_payload"], db)
        finally:
            current_job_context.reset(context_token)
            reset_trace_context(trace_tokens)

    def run_forever(self, stop_event: threading.Event | None = None) -> None:
        stop_event = stop_event or threading.Event()
        logger.info("ORBIT worker started (%s)", self.worker_id)
        while not stop_event.is_set():
            try:
                found = self.run_once()
            except Exception as exc:
                # Avoid writing raw exception messages that may include request
                # context. Job-level errors are persisted through fail_job.
                logger.error("Worker loop recovered from %s", type(exc).__name__)
                found = False
            if not found:
                stop_event.wait(settings.ORBIT_JOB_POLL_INTERVAL_SECONDS)
        logger.info("ORBIT worker stopped (%s)", self.worker_id)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    verify_test_database()
    if TEST_DATABASE_MODE == "sqlite":
        raise RuntimeError("A standalone test worker requires an isolated MySQL schema.")
    stop_event = threading.Event()

    def stop(_signum, _frame):
        # Stop claiming new jobs. run_once finishes the active operation first.
        stop_event.set()

    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, stop)
    JobWorker().run_forever(stop_event)


if __name__ == "__main__":
    main()
