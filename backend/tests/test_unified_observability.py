"""Unified log event API tests use isolated in-memory SQLite persistence."""
import asyncio
import json
from datetime import datetime, timedelta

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
def event_api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "reader": {"actor_id": "reader", "projects": {"101": ["reader"]}},
    }))

    def database():
        with factory() as session:
            yield session

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = database
    now = datetime(2026, 1, 1, 12, 0, 0)
    with factory() as db:
        for pid in (101, 202):
            db.add(Project(id=pid, name=f"Project {pid}", description="Test"))
            db.flush()
            definition = AgentDefinition(project_id=pid, slug="test-agent", name="Test", description="Test")
            db.add(definition)
            db.flush()
            execution = AgentExecution(project_id=pid, definition_id=definition.id, status="completed",
                                      created_at=now - timedelta(minutes=3))
            db.add(execution)
            db.flush()
            task = AgentTask(execution_id=execution.id, sequence=1, task_type="step", status="completed",
                             created_at=now - timedelta(minutes=2))
            db.add(task)
            db.add(AuditEvent(project_id=pid, actor_type="user", actor_id="reader", category="project",
                              action="project.updated", entity_type="project", entity_id=str(pid),
                              correlation_id="corr-1", metadata_json={"private": "excluded"},
                              occurred_at=now - timedelta(minutes=5)))
            db.add(AIExecutionTrace(project_id=pid, execution_id=f"trace-{pid}", operation="summarize",
                provider="local", model_name="test-model", started_at=now - timedelta(minutes=4),
                response_status="failed", error_category="provider_error", error_message="SECRET exception detail",
                duration_ms=120.0, metadata_json={"private": "excluded"}))
            db.add(BackgroundJob(job_id=f"00000000-0000-0000-0000-{pid:012d}", project_id=pid,
                job_type="project_analysis", status="failed", initiated_by="reader", input_payload={},
                error_message="SECRET job exception", created_at=now - timedelta(minutes=1)))
        db.commit()

    def call(path, *, key="reader"):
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


def test_normalizes_every_existing_source_and_omits_exception_details(event_api):
    response = event_api("/projects/101/logs/events?limit=20")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 5
    assert {item["source"] for item in data["items"]} == {"audit", "ai", "job", "agent", "agent_task"}
    required = {"event_id", "source", "event_type", "timestamp", "severity", "status", "title",
                "message", "project_id", "correlation_id", "trace_id", "duration_ms", "context"}
    assert all(set(item) == required for item in data["items"])
    rendered = response.text
    assert "SECRET" not in rendered
    trace = next(item for item in data["items"] if item["source"] == "ai")
    assert trace["trace_id"] == "trace-101" and trace["duration_ms"] == 120
    assert trace["context"]["provider"] == "local"
    assert "private" not in trace["context"]


def test_project_scope_empty_filter_search_and_pagination(event_api):
    assert event_api("/projects/101/logs/events?source=job&q=analysis").json()["total"] == 1
    assert event_api("/projects/101/logs/events?source=ai&severity=error&status=failed").json()["total"] == 1
    assert event_api("/projects/101/logs/events?q=no-match").json()["items"] == []
    page = event_api("/projects/101/logs/events?sort_by=timestamp&sort_order=asc&limit=2&offset=1").json()
    assert page["total"] == 5 and len(page["items"]) == 2 and page["has_more"] is True
    assert all(item["project_id"] == 101 for item in page["items"])


@pytest.mark.parametrize("query", [
    "limit=0", "limit=201", "offset=-1", "source=unknown", "severity=fatal",
    "sort_by=message", "sort_order=up", "from=not-a-date",
    "from=2026-02-01T00:00:00&to=2026-01-01T00:00:00",
])
def test_invalid_parameters_are_rejected(event_api, query):
    assert event_api(f"/projects/101/logs/events?{query}").status_code == 422


def test_authentication_and_cross_project_access_are_enforced(event_api):
    assert event_api("/projects/101/logs/events", key=None).status_code == 401
    assert event_api("/projects/202/logs/events").status_code in {403, 404}


def test_null_optional_fields_have_consistent_response_shape(event_api):
    # Existing rows with null correlation and duration retain stable nullable fields.
    result = event_api("/projects/101/logs/events?source=agent").json()["items"][0]
    assert result["correlation_id"] is None
    assert result["duration_ms"] is None
    assert isinstance(result["context"], dict)
