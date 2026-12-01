"""Dashboard summary aggregates are tested against isolated SQLite records."""
import asyncio
import json
from datetime import datetime

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.models import (AgentDefinition, AgentExecution, AgentTask, AIExecutionTrace,
                        AuditEvent, BackgroundJob, Project)


@pytest.fixture
def summary_api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "reader": {"actor_id": "reader", "projects": {"451": ["reader"], "453": ["reader"]}},
    }))

    def database():
        with factory() as session:
            yield session

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = database
    first = datetime(2026, 3, 1, 10, 0, 0)
    second = datetime(2026, 3, 2, 10, 0, 0)
    with factory() as db:
        for pid in (451, 452, 453):
            db.add(Project(id=pid, name=f"Project {pid}", description="Summary test"))
        db.flush()
        db.add_all([
            AuditEvent(project_id=451, actor_type="user", category="project", action="updated",
                       entity_type="project", occurred_at=first),
            AuditEvent(project_id=451, actor_type="user", category="project", action="created",
                       entity_type="project", occurred_at=second),
            AuditEvent(project_id=452, actor_type="user", category="project", action="private",
                       entity_type="project", occurred_at=first),
            AIExecutionTrace(project_id=451, execution_id="sum-success", operation="project_chat",
                provider="local", model_name="m", started_at=first, response_status="success"),
            AIExecutionTrace(project_id=451, execution_id="sum-failure", operation="project_understanding",
                provider="local", model_name="m", started_at=second, response_status="error"),
        ])
        job_states = ["completed", "failed", "running", "queued", "cancelled"]
        for index, job_status in enumerate(job_states):
            db.add(BackgroundJob(job_id=f"00000000-0000-0000-0000-{451:012d}"[:-1] + str(index),
                project_id=451, job_type="project_analysis", status=job_status, initiated_by="reader",
                input_payload={}, created_at=first if index < 2 else second))
        definition = AgentDefinition(project_id=451, slug="summary-agent", name="Agent", description="Test")
        db.add(definition)
        db.flush()
        execution = AgentExecution(project_id=451, definition_id=definition.id, status="completed", created_at=first)
        db.add(execution)
        db.flush()
        db.add(AgentTask(execution_id=execution.id, sequence=1, task_type="step", status="completed",
                         created_at=first))
        db.commit()

    def call(path, key="reader"):
        async def invoke():
            headers = {} if key is None else {"x-orbit-api-key": key}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://testserver") as client:
                return await client.get("/api/v1" + path, headers=headers)
        return asyncio.run(invoke())

    yield call
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_summary_aggregates_counts_rates_and_operation_breakdown(summary_api):
    response = summary_api("/projects/451/logs/summary")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["project_id"] == 451
    assert data["window"] == {"from": None, "to": None}
    assert data["activity"] == {"total": 2}
    assert data["ai_executions"] == {
        "total": 2, "successful": 1, "failed": 1, "success_rate": 50.0, "failure_rate": 50.0,
    }
    assert data["background_jobs"] == {
        "total": 5, "completed": 1, "failed": 1, "running": 1, "pending": 1, "cancelled": 1,
    }
    assert {item["category"] for item in data["execution_breakdown"]} == {
        "Project Chat", "Project Understanding",
    }
    assert all(item["count"] == 1 for item in data["execution_breakdown"])
    assert data["incidents"] == {"count": None, "evaluation_status": "not_evaluated"}
    assert data["telemetry"]["sources"]["agents"] == 1
    assert data["telemetry"]["sources"]["agent_tasks"] == 1
    assert "incidents" in data["telemetry"]["unavailable_sources"]


def test_summary_applies_inclusive_time_window_to_every_source(summary_api):
    data = summary_api("/projects/451/logs/summary?from=2026-03-01T00:00:00&to=2026-03-01T23:59:59").json()
    assert data["window"]["from"] == "2026-03-01T00:00:00"
    assert data["window"]["to"] == "2026-03-01T23:59:59"
    assert data["activity"]["total"] == 1
    assert data["ai_executions"]["total"] == 1
    assert data["background_jobs"]["total"] == 2
    assert data["telemetry"]["sources"]["agents"] == 1


def test_empty_project_and_zero_denominator(summary_api):
    response = summary_api("/projects/453/logs/summary")
    assert response.status_code == 200
    data = response.json()
    assert data["activity"]["total"] == 0
    assert data["ai_executions"] == {
        "total": 0, "successful": 0, "failed": 0, "success_rate": 0.0, "failure_rate": 0.0,
    }
    assert data["background_jobs"]["total"] == 0
    assert data["execution_breakdown"] == []
    assert data["incidents"]["count"] is None


def test_summary_authentication_and_project_isolation(summary_api):
    assert summary_api("/projects/451/logs/summary", key=None).status_code == 401
    assert summary_api("/projects/452/logs/summary").status_code in {403, 404}


def test_summary_rejects_reversed_time_range(summary_api):
    response = summary_api("/projects/451/logs/summary?from=2026-03-03T00:00:00&to=2026-03-01T00:00:00")
    assert response.status_code == 422
