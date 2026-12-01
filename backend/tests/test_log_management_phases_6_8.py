import asyncio
from datetime import datetime
import json

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base
from app.models import (AgentDefinition, AgentExecution, AgentTask, AIExecutionTrace,
                        AuditEvent, BackgroundJob, Incident, Project)
from app.services.incident_management import detect_incidents
from app.services.live_events import LiveEventHub
from app.services.trace_context import reset_trace_context, set_trace_context
from app.core.api_policy import policy_for
from app.core.config import settings
from app.database.session import get_db
from app.main import app


def test_incident_detection_groups_failures_and_is_repeat_safe():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add_all([Project(id=801, name="P", description=""), Project(id=802, name="Other", description="")])
        db.commit()
        db.add(BackgroundJob(job_id="job-1", project_id=801, job_type="analysis", status="failed",
            initiated_by="test", input_payload={}, next_attempt_at=datetime.utcnow(), created_at=datetime.utcnow()))
        db.add(BackgroundJob(job_id="job-2", project_id=802, job_type="analysis", status="failed",
            initiated_by="test", input_payload={}, next_attempt_at=datetime.utcnow(), created_at=datetime.utcnow()))
        db.commit()
        assert detect_incidents(db, 801) == 1
        incident = db.query(Incident).filter_by(project_id=801).one()
        assert incident.status == "open" and incident.occurrence_count == 1
        assert db.query(Incident).filter_by(project_id=802).count() == 0
        assert detect_incidents(db, 801) == 0
        db.refresh(incident)
        assert incident.occurrence_count == 1
    engine.dispose()


def test_live_event_hub_is_project_scoped_bounded_and_replays():
    async def scenario():
        hub = LiveEventHub(max_connections=2, max_per_project=1, queue_size=1, history_size=2)
        subscriber, missed = hub.subscribe(10)
        assert not missed
        hub.publish({"project_id": 10, "source": "audit", "event_id": "1"})
        hub.publish({"project_id": 20, "source": "audit", "event_id": "2"})
        item = await subscriber.queue.get()
        assert item["project_id"] == 10
        hub.unsubscribe(subscriber)
        replay, missed = hub.subscribe(10, item["id"])
        assert not missed
        hub.publish({"project_id": 10, "source": "audit", "event_id": "3"})
        assert (await replay.queue.get())["project_id"] == 10
        hub.unsubscribe(replay)
    asyncio.run(scenario())


def test_trace_context_propagates_across_supported_records_and_task_parent():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tokens = set_trace_context("request-correlation", "request-trace")
    try:
        with factory() as db:
            db.add(Project(id=802, name="P", description=""))
            db.flush()
            definition = AgentDefinition(project_id=802, slug="worker", name="Worker", description="")
            db.add(definition)
            db.flush()
            execution = AgentExecution(project_id=802, definition_id=definition.id)
            db.add(execution)
            db.flush()
            records = [
                AuditEvent(project_id=802, category="test", action="test", entity_type="test"),
                AIExecutionTrace(execution_id="ai-trace-1", project_id=802, operation="test", provider="test",
                    model_name="test", started_at=datetime.utcnow(), response_status="success"),
                BackgroundJob(job_id="job-trace-1", project_id=802, job_type="analysis", status="queued",
                    initiated_by="test", input_payload={}, next_attempt_at=datetime.utcnow()),
                execution,
                AgentTask(execution_id=execution.id, sequence=1, task_type="step"),
            ]
            db.add_all(records)
            db.commit()
            assert all(row.correlation_id == "request-correlation" for row in records)
            assert all(row.trace_id == "request-trace" for row in records)
    finally:
        reset_trace_context(tokens)
        engine.dispose()


def test_new_stream_and_incident_routes_have_explicit_project_policies():
    assert policy_for("GET", "/api/v1/projects/5/logs/tail").permission == "read"
    assert policy_for("GET", "/api/v1/projects/5/logs/incidents/9").permission == "read"
    assert policy_for("POST", "/api/v1/projects/5/logs/incidents/detect").permission == "analyze"
    assert policy_for("POST", "/api/v1/projects/5/logs/incidents/9/resolve").permission == "write"


@pytest.mark.asyncio
async def test_incident_routes_enforce_auth_role_and_project_scope(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "reader-key": {"actor_id": "reader", "projects": {"801": ["reader"]}},
        "admin-key": {"actor_id": "admin", "projects": {"801": ["admin"]}},
    }))
    with factory() as db:
        db.add_all([Project(id=801, name="P", description=""), Project(id=802, name="Other", description="")])
        db.add(BackgroundJob(job_id="api-failed-job", project_id=801, job_type="analysis", status="failed",
            initiated_by="test", input_payload={}, next_attempt_at=datetime.utcnow(), created_at=datetime.utcnow()))
        db.commit()

    def database():
        with factory() as db:
            yield db

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = database
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            assert (await client.get("/api/v1/projects/801/logs/incidents")).status_code == 401
            reader = {"x-orbit-api-key": "reader-key"}
            assert (await client.get("/api/v1/projects/801/logs/incidents", headers=reader)).status_code == 200
            assert (await client.get("/api/v1/projects/802/logs/incidents", headers=reader)).status_code == 404
            denied = await client.post("/api/v1/projects/801/logs/incidents/detect", headers=reader)
            assert denied.status_code == 403
            admin = {"x-orbit-api-key": "admin-key"}
            detected = await client.post("/api/v1/projects/801/logs/incidents/detect", headers=admin)
            assert detected.status_code == 200 and detected.json()["evaluation_status"] == "evaluated"
            listed = await client.get("/api/v1/projects/801/logs/incidents", headers=reader)
            incident_id = listed.json()["items"][0]["id"]
            details = await client.get(f"/api/v1/projects/801/logs/incidents/{incident_id}", headers=reader)
            assert details.status_code == 200 and len(details.json()["related_events"]) == 1
            acknowledged = await client.post(
                f"/api/v1/projects/801/logs/incidents/{incident_id}/acknowledge", headers=admin)
            assert acknowledged.status_code == 200 and acknowledged.json()["status"] == "acknowledged"
            resolved = await client.post(
                f"/api/v1/projects/801/logs/incidents/{incident_id}/resolve", headers=admin)
            assert resolved.status_code == 200 and resolved.json()["status"] == "resolved"
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous
        engine.dispose()
