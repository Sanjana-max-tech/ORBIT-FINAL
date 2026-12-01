"""Durable job lifecycle tests use isolated SQLite and deterministic analysis doubles."""
import asyncio
from datetime import datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.api_policy import policy_for
from app.database.session import Base, get_db
from app.main import app
from app.models import AuditEvent, BackgroundJob, Project, ProjectAnalysis
from app.schemas.llm import AnalyzedRequirement, ProjectOverview, ProjectSpecification, UnifiedAnalysis
from app.services.jobs import (
    InvalidJobTransition,
    claim_next_job,
    get_job,
    request_job_cancellation,
    renew_lease,
    submit_job,
    transition_job,
)
from app.services.job_context import JobCancellationRequested, current_job_context, JobExecutionContext
from app.llm.ollama_client import OllamaRequestTimeout, OllamaResourceError, OllamaUnavailable
from app.worker import JobWorker


@pytest.fixture
def database(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    import app.main as main_module

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    db = factory()
    project = Project(name="Background job project", description="A project description for analysis.")
    db.add(project)
    db.commit()
    project_id = project.id
    db.close()
    yield engine, factory, project_id
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(engine)
    engine.dispose()


def submit(factory, project_id, **kwargs):
    db = factory()
    try:
        return submit_job(
            db, project_id=project_id, job_type="project_analysis", initiated_by="tester",
            input_payload={}, **kwargs,
        )
    finally:
        db.close()


def test_job_creation_and_invalid_state_transition(database):
    _, factory, project_id = database
    db = factory()
    job = submit_job(db, project_id=project_id, job_type="project_analysis", initiated_by="alice", input_payload={})
    assert job.status == "queued"
    assert job.attempt_count == 0
    assert job.initiated_by == "alice"
    with pytest.raises(InvalidJobTransition):
        transition_job(job, "completed")
    db.close()


def test_atomic_claim_and_global_ai_slot_limit(database):
    _, factory, project_id = database
    submit(factory, project_id)
    submit(factory, project_id)
    first_db, second_db = factory(), factory()
    first = claim_next_job(first_db, "worker-a", max_concurrent=1)
    second = claim_next_job(second_db, "worker-b", max_concurrent=1)
    assert first is not None and first.status == "running"
    assert second is None
    assert first.attempt_count == 1
    first_db.close()
    second_db.close()


def test_one_job_is_never_claimed_by_two_workers(database):
    _, factory, project_id = database
    job = submit(factory, project_id)
    first_db, second_db = factory(), factory()
    first = claim_next_job(first_db, "worker-a", max_concurrent=2)
    duplicate = claim_next_job(second_db, "worker-b", max_concurrent=2)
    assert first.job_id == job.job_id
    assert duplicate is None
    first_db.close()
    second_db.close()


def test_expired_lease_is_recovered_after_worker_restart(database):
    _, factory, project_id = database
    created = submit(factory, project_id)
    first_db = factory()
    original_now = datetime.utcnow()
    first = claim_next_job(first_db, "crashed-worker", lease_seconds=1, now=original_now)
    assert first and first.job_id == created.job_id
    first_db.close()

    restarted_db = factory()
    recovered = claim_next_job(
        restarted_db, "restarted-worker", lease_seconds=60, max_concurrent=1,
        now=original_now + timedelta(seconds=2),
    )
    assert recovered and recovered.job_id == created.job_id
    assert recovered.worker_id == "restarted-worker"
    assert recovered.attempt_count == 2
    restarted_db.close()


def test_lease_heartbeat_renews_owned_lease_and_expired_owner_cannot_resurrect(database):
    _, factory, project_id = database
    submit(factory, project_id)
    db = factory()
    now = datetime.utcnow()
    job = claim_next_job(db, "heartbeat-worker", lease_seconds=2, now=now)
    assert job is not None
    owned, cancelled = renew_lease(
        db, job.job_id, "heartbeat-worker", lease_seconds=5, now=now + timedelta(seconds=1),
    )
    assert owned is True and cancelled is False
    refreshed = get_job(db, project_id, job.job_id)
    assert refreshed.lease_expires_at == now + timedelta(seconds=6)
    owned, cancelled = renew_lease(
        db, job.job_id, "heartbeat-worker", lease_seconds=5, now=now + timedelta(seconds=7),
    )
    assert owned is False and cancelled is False
    db.close()


def test_worker_shutdown_event_stops_idle_polling(database):
    import threading
    import time
    _, factory, _ = database
    worker = JobWorker(session_factory=factory, worker_id="shutdown-worker")
    stop = threading.Event()
    thread = threading.Thread(target=worker.run_forever, args=(stop,))
    thread.start()
    time.sleep(0.05)
    stop.set()
    thread.join(timeout=3)
    assert not thread.is_alive()


def test_worker_persists_success_and_retries_then_completes(database):
    _, factory, project_id = database
    job = submit(factory, project_id)
    calls = 0

    async def runner(_project_id, _payload, _db):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("access_token=should-not-be-persisted")
        return {"project_id": project_id, "analysis_id": 42, "analysis_version": 1}

    worker = JobWorker(
        session_factory=factory, worker_id="test-worker", analysis_runner=runner,
        heartbeat_seconds=0.01, lease_seconds=30,
    )
    with patch.object(settings, "ORBIT_JOB_RETRY_BACKOFF_SECONDS", 0):
        assert worker.run_once() is True
        check = factory()
        after_retry = get_job(check, project_id, job.job_id)
        assert after_retry.status == "queued"
        assert after_retry.attempt_count == 1
        assert "should-not-be-persisted" not in after_retry.error_message
        check.close()

        assert worker.run_once() is True
    check = factory()
    completed = get_job(check, project_id, job.job_id)
    assert completed.status == "completed"
    assert completed.attempt_count == 2
    assert completed.output_payload["analysis_id"] == 42
    assert completed.completed_at is not None
    check.close()


def test_running_cancellation_stops_worker_and_discards_result(database):
    _, factory, project_id = database
    queued = submit(factory, project_id)
    claim_db = factory()
    claimed = claim_next_job(claim_db, "cancel-worker", lease_seconds=60)
    claim_db.close()
    started = asyncio.Event()

    async def runner(_project_id, _payload, _db):
        started.set()
        await asyncio.sleep(5)
        return {"analysis_id": 99}

    worker = JobWorker(
        session_factory=factory, worker_id="cancel-worker", analysis_runner=runner,
        heartbeat_seconds=0.01, lease_seconds=60,
    )
    snapshot = {"job_id": claimed.job_id, "project_id": project_id, "job_type": "project_analysis", "input_payload": {}}

    async def scenario():
        running = asyncio.create_task(worker.execute_claimed(snapshot))
        await started.wait()
        cancellation_db = factory()
        request_job_cancellation(cancellation_db, project_id, queued.job_id)
        cancellation_db.close()
        return await running

    assert asyncio.run(scenario()) == "cancelled"
    check = factory()
    cancelled = get_job(check, project_id, queued.job_id)
    assert cancelled.status == "cancelled"
    assert cancelled.output_payload is None
    check.close()


def test_cancelled_job_is_rejected_before_analysis_persistence(database):
    _, factory, project_id = database
    job = submit(factory, project_id)
    db = factory()
    claimed = claim_next_job(db, "cancel-worker", lease_seconds=60)
    request_job_cancellation(db, project_id, job.job_id)
    token = current_job_context.set(JobExecutionContext(job.job_id, "cancel-worker"))
    try:
        with pytest.raises(JobCancellationRequested):
            from app.services.jobs import ensure_job_can_publish
            ensure_job_can_publish(db)
    finally:
        current_job_context.reset(token)
        db.close()


def test_api_auth_scopes_jobs_and_rejects_cross_project_access(database):
    _, factory, project_id = database
    other_db = factory()
    other = Project(name="Other project", description="A separate project.")
    other_db.add(other)
    other_db.commit()
    other_id = other.id
    other_db.close()

    principals = {
        "analyst-key": {"actor_id": "alice", "projects": {str(project_id): ["analyst"]}},
        "reader-key": {"actor_id": "reader", "projects": {str(project_id): ["reader"]}},
        "other-analyst-key": {"actor_id": "bob", "projects": {str(project_id): ["analyst"]}},
    }
    old_required, old_keys = settings.ORBIT_AUTH_REQUIRED, settings.ORBIT_API_KEYS_JSON
    settings.ORBIT_AUTH_REQUIRED = True
    settings.ORBIT_API_KEYS_JSON = json.dumps(principals)

    async def request(method, path, **kwargs):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    async def scenario():
        created = await request("POST", f"/api/v1/projects/{project_id}/jobs", headers={"X-ORBIT-API-KEY": "analyst-key"},
                                json={"job_type": "project_analysis", "input": {"audience": "beginner"}})
        assert created.status_code == 202, created.text
        job_id = created.json()["job_id"]
        denied = await request("POST", f"/api/v1/projects/{project_id}/jobs", headers={"X-ORBIT-API-KEY": "reader-key"},
                               json={"job_type": "project_analysis"})
        assert denied.status_code == 403
        cross_project = await request("GET", f"/api/v1/projects/{other_id}/jobs/{job_id}",
                                      headers={"X-ORBIT-API-KEY": "analyst-key"})
        assert cross_project.status_code == 404
        other_owner_cancel = await request(
            "POST", f"/api/v1/projects/{project_id}/jobs/{job_id}/cancel",
            headers={"X-ORBIT-API-KEY": "other-analyst-key"},
        )
        assert other_owner_cancel.status_code == 404
        bad_secret = await request("POST", f"/api/v1/projects/{project_id}/jobs", headers={"X-ORBIT-API-KEY": "analyst-key"},
                                   json={"job_type": "project_analysis", "input": {"context": "api_key=super-secret"}})
        assert bad_secret.status_code == 422
        return created

    try:
        response = asyncio.run(scenario())
    finally:
        settings.ORBIT_AUTH_REQUIRED = old_required
        settings.ORBIT_API_KEYS_JSON = old_keys
    assert policy_for("POST", f"/api/v1/projects/{project_id}/jobs").permission == "analyze"
    assert policy_for("GET", f"/api/v1/projects/{project_id}/jobs/{response.json()['job_id']}/result").permission == "read"


def test_job_submission_and_cancellation_are_audited(database):
    _, factory, project_id = database

    async def request(method, path, **kwargs):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    async def scenario():
        submitted = await request(
            "POST", f"/api/v1/projects/{project_id}/jobs",
            json={"job_type": "project_analysis", "input": {}},
        )
        assert submitted.status_code == 202, submitted.text
        job_id = submitted.json()["job_id"]
        cancelled = await request("POST", f"/api/v1/projects/{project_id}/jobs/{job_id}/cancel")
        assert cancelled.status_code == 200, cancelled.text
        return job_id

    job_id = asyncio.run(scenario())
    db = factory()
    events = db.query(AuditEvent).filter_by(project_id=project_id, entity_type="background_job").order_by(AuditEvent.id).all()
    assert [(item.action, item.entity_id) for item in events] == [
        ("job.submitted", None), ("job.cancellation_requested", job_id),
    ]
    db.close()


def test_worker_execution_timeout_is_bounded_and_reported(database):
    _, factory, project_id = database
    job = submit(factory, project_id)

    async def runner(_project_id, _payload, _db):
        await asyncio.sleep(1)
        return {"analysis_id": 1}

    worker = JobWorker(
        session_factory=factory, worker_id="timeout-worker", analysis_runner=runner,
        heartbeat_seconds=0.005, execution_timeout_seconds=0.01,
    )
    with patch.object(settings, "ORBIT_JOB_RETRY_BACKOFF_SECONDS", 0):
        assert worker.run_once()
    db = factory()
    timed_out = get_job(db, project_id, job.job_id)
    assert timed_out.status == "queued"
    assert timed_out.error_message == "Project analysis exceeded the configured job timeout."
    assert timed_out.output_payload is None
    db.close()


def test_submit_worker_status_and_result_complete_existing_analysis_workflow(database):
    _, factory, project_id = database

    async def request(method, path, **kwargs):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    submitted = asyncio.run(request(
        "POST", f"/api/v1/projects/{project_id}/jobs",
        json={"job_type": "project_analysis", "input": {"audience": "beginner"}},
    ))
    assert submitted.status_code == 202, submitted.text
    job_id = submitted.json()["job_id"]
    requirement = AnalyzedRequirement(
        title="Manage project members", description="Project owners can manage members.",
        category="functional", priority="medium", requirement_kind="FR", origin="user_text",
        source_text="Project owners can manage members.",
    )
    analysis = UnifiedAnalysis(
        project_id=project_id,
        objectives=["Coordinate project members"],
        objective_clarity="clear",
        total_requirements=1,
        requirements=[requirement],
        specification=ProjectSpecification(
            project_overview=ProjectOverview(
                project_objective="Coordinate project members",
                proposed_solution="A project management application",
                intended_users=["Project owners"],
                expected_outcomes=["Members can collaborate"],
            ),
            requirements=[requirement],
        ),
    )
    worker = JobWorker(session_factory=factory, worker_id="integration-worker", heartbeat_seconds=0.01)
    with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=analysis)):
        assert worker.run_once() is True

    async def get_status_and_result():
        status_response = await request("GET", f"/api/v1/projects/{project_id}/jobs/{job_id}")
        result_response = await request("GET", f"/api/v1/projects/{project_id}/jobs/{job_id}/result")
        return status_response, result_response

    status_response, result_response = asyncio.run(get_status_and_result())
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "completed"
    assert result_response.status_code == 200
    assert result_response.json()["result"]["analysis_version"] == 1
    db = factory()
    assert db.query(ProjectAnalysis).filter_by(project_id=project_id).count() == 1
    db.close()


def test_cancellation_during_inference_rolls_back_all_analysis_publication(database):
    _, factory, project_id = database
    submitted_db = factory()
    job = submit_job(
        submitted_db, project_id=project_id, job_type="project_analysis", initiated_by="tester", input_payload={},
    )
    submitted_db.close()
    requirement = AnalyzedRequirement(
        title="Manage project members", description="Project owners can manage members.",
        category="functional", priority="medium", requirement_kind="FR", origin="user_text",
        source_text="Project owners can manage members.",
    )
    analysis = UnifiedAnalysis(
        project_id=project_id,
        objectives=["Coordinate project members"], objective_clarity="clear", total_requirements=1,
        requirements=[requirement],
        specification=ProjectSpecification(
            project_overview=ProjectOverview(
                project_objective="Coordinate project members",
                proposed_solution="A project management application",
                intended_users=["Project owners"], expected_outcomes=["Members can collaborate"],
            ),
            requirements=[requirement],
        ),
    )

    async def cancel_then_return_analysis(*_args, **_kwargs):
        cancel_db = factory()
        request_job_cancellation(cancel_db, project_id, job.job_id)
        cancel_db.close()
        return analysis

    worker = JobWorker(session_factory=factory, worker_id="race-worker", heartbeat_seconds=0.01)
    with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(side_effect=cancel_then_return_analysis)):
        assert worker.run_once()

    db = factory()
    cancelled = get_job(db, project_id, job.job_id)
    assert cancelled.status == "cancelled"
    assert cancelled.output_payload is None
    assert db.query(ProjectAnalysis).filter_by(project_id=project_id).count() == 0
    db.close()


def test_separate_worker_process_persists_job_result_across_process_boundary(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'worker.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = factory()
    project = Project(name="Cross-process", description="A description for durable processing.")
    db.add(project)
    db.commit()
    job = submit_job(
        db, project_id=project.id, job_type="project_analysis", initiated_by="test-process", input_payload={},
    )
    project_id, job_id = project.id, job.job_id
    db.close()
    engine.dispose()

    database_url = f"sqlite:///{(tmp_path / 'worker.db').as_posix()}"
    child = f'''from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.worker import JobWorker
engine = create_engine({database_url!r}, connect_args={{"check_same_thread": False}})
Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
async def runner(project_id, payload, db):
    return {{"project_id": project_id, "analysis_id": 77, "analysis_version": 1}}
worker = JobWorker(session_factory=Session, worker_id="separate-process", analysis_runner=runner)
assert worker.run_once()
engine.dispose()
'''
    result = subprocess.run(
        [sys.executable, "-c", child], cwd=Path(__file__).parents[1],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr

    verify_engine = create_engine(database_url)
    verify = sessionmaker(bind=verify_engine, expire_on_commit=False)()
    completed = get_job(verify, project_id, job_id)
    assert completed.status == "completed"
    assert completed.worker_id is None
    assert completed.output_payload["analysis_id"] == 77
    verify.close()
    verify_engine.dispose()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (OllamaRequestTimeout("timeout with secret=raw"), "Project analysis timed out."),
        (OllamaResourceError("memory failure secret=raw"), "Ollama could not load the model because host resources are insufficient."),
        (OllamaUnavailable("connection failure with secret=raw"), "Ollama is unavailable."),
        (HTTPException(503, detail="Ollama is unavailable"), "Ollama is unavailable."),
    ],
)
def test_ollama_timeout_and_resource_errors_are_redacted_and_terminal(database, error, expected):
    _, factory, project_id = database
    job = submit(factory, project_id)

    async def runner(_project_id, _payload, _db):
        raise error

    worker = JobWorker(session_factory=factory, worker_id="error-worker", analysis_runner=runner, heartbeat_seconds=0.01)
    with patch.object(settings, "ORBIT_JOB_RETRY_BACKOFF_SECONDS", 0):
        assert worker.run_once()
        assert worker.run_once()
    db = factory()
    terminal = get_job(db, project_id, job.job_id)
    assert terminal.status == "failed"
    assert terminal.error_message == expected
    assert "secret=raw" not in terminal.error_message
    db.close()


def test_migration_upgrade_and_data_safe_downgrade():
    import importlib.util
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import Column, Integer, MetaData, Table, create_engine, inspect, insert

    path = Path(__file__).parents[1] / "migrations" / "versions" / "0010_durable_background_jobs.py"
    spec = importlib.util.spec_from_file_location("durable_jobs_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    connection = engine.connect()
    metadata = MetaData()
    projects = Table("projects", metadata, Column("id", Integer, primary_key=True))
    metadata.create_all(connection)
    connection.execute(insert(projects).values(id=8))

    def run(function):
        with Operations.context(MigrationContext.configure(connection)):
            function()

    run(migration.upgrade)
    run(migration.upgrade)
    assert {"background_jobs", "job_claim_guard"}.issubset(inspect(connection).get_table_names())
    assert connection.exec_driver_sql("SELECT count(*) FROM job_claim_guard").scalar_one() == 1
    jobs = migration.Base.metadata.tables["background_jobs"]
    connection.execute(jobs.insert().values(
        job_id=str(uuid4()), project_id=8, job_type="project_analysis", status="queued",
        initiated_by="tester", input_payload={},
    ))
    with pytest.raises(RuntimeError, match="Downgrade refused"):
        run(migration.downgrade)
    connection.execute(jobs.delete())
    run(migration.downgrade)
    assert "background_jobs" not in inspect(connection).get_table_names()
    connection.close()
    engine.dispose()
