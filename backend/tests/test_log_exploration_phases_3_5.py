"""Inspector, advanced event query, and export API tests."""
import asyncio
import csv
import io
import json
from datetime import datetime

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.models import AgentDefinition, AgentExecution, AgentTask, AIExecutionTrace, AuditEvent, BackgroundJob, Project


@pytest.fixture
def logs_api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "reader": {"actor_id": "reader", "projects": {"801": ["reader"]}},
        "admin": {"actor_id": "admin", "projects": {"801": ["admin"]}},
    }))

    def database():
        with factory() as session:
            yield session

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = database
    stamp = datetime(2026, 5, 1, 12, 0, 0)
    with factory() as db:
        db.add_all([Project(id=801, name="Logs", description="Test"),
                    Project(id=802, name="Other", description="Test")])
        db.flush()
        definition = AgentDefinition(project_id=801, slug="logs-agent", name="Agent", description="Test")
        other_definition = AgentDefinition(project_id=802, slug="other-agent", name="Agent", description="Test")
        db.add_all([definition, other_definition])
        db.flush()
        agent = AgentExecution(project_id=801, definition_id=definition.id, status="completed", created_at=stamp)
        other_agent = AgentExecution(project_id=802, definition_id=other_definition.id,
                                     status="completed", created_at=stamp)
        db.add_all([agent, other_agent])
        db.flush()
        task = AgentTask(execution_id=agent.id, sequence=1, task_type="review", status="completed",
                         tool_name="review_tool", created_at=stamp)
        db.add(task)
        audit_one = AuditEvent(project_id=801, actor_type="user", category="testing",
            action="=SUM(1,1)", entity_type="Unicode, 世界\nsecond line", entity_id="1",
            correlation_id="shared-correlation", occurred_at=stamp, metadata_json={"secret": "must not export"})
        audit_two = AuditEvent(project_id=801, actor_type="system", category="testing",
            action="second event", entity_type="project", entity_id="2",
            correlation_id="shared-correlation", occurred_at=stamp)
        audit_other = AuditEvent(project_id=802, actor_type="system", category="testing",
            action="foreign event", entity_type="project", entity_id="3",
            correlation_id="shared-correlation", occurred_at=stamp)
        db.add_all([task, audit_one, audit_two, audit_other])
        trace = AIExecutionTrace(project_id=801, execution_id="trace-801", operation="project_chat",
            provider="local", model_name="test", started_at=stamp, response_status="error",
            error_category="provider_error", error_message="SECRET stack details",
            metadata_json={"agent_execution_id": agent.id, "prompt": "private user content"})
        db.add(trace)
        job = BackgroundJob(job_id="00000000-0000-0000-0000-000000000801", project_id=801,
            job_type="project_analysis", status="failed", initiated_by="reader", input_payload={},
            error_message="SECRET job error", created_at=stamp)
        db.add(job)
        db.commit()
        ids = {"audit": audit_one.id, "audit_two": audit_two.id, "agent": agent.id,
               "agent_task": task.id, "foreign_agent": other_agent.id}

    def call(path, key="reader"):
        async def invoke():
            headers = {} if key is None else {"x-orbit-api-key": key}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url="http://testserver") as client:
                return await client.get("/api/v1" + path, headers=headers)
        return asyncio.run(invoke())

    yield call, ids, engine
    if previous is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.mark.parametrize("source,event_id_key", [
    ("audit", "audit"), ("ai", None), ("job", None), ("agent", "agent"), ("agent_task", "agent_task"),
])
def test_event_detail_for_each_source_and_safe_json(logs_api, source, event_id_key):
    call, ids, _ = logs_api
    event_id = ids[event_id_key] if event_id_key else {
        "ai": "trace-801", "job": "00000000-0000-0000-0000-000000000801",
    }[source]
    response = call(f"/projects/801/logs/events/{source}/{event_id}")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["source"] == source and data["event_id"] == str(event_id)
    assert data["project_id"] == 801 and isinstance(data["context"], dict)
    assert isinstance(data["json"], dict)
    assert "SECRET" not in response.text and "private user content" not in response.text
    assert "secret" not in response.text


def test_detail_missing_invalid_source_and_foreign_event_are_not_found(logs_api):
    call, ids, _ = logs_api
    assert call("/projects/801/logs/events/audit/999999").status_code == 404
    assert call("/projects/801/logs/events/nope/1").status_code == 404
    assert call(f"/projects/801/logs/events/agent/{ids['foreign_agent']}").status_code == 404


def test_related_events_use_correlation_and_explicit_agent_trace_links(logs_api):
    call, ids, _ = logs_api
    related = call(f"/projects/801/logs/events/audit/{ids['audit']}/related").json()
    assert related["total"] == 1
    assert related["related_events"] == [{"event_id": f"audit:{ids['audit_two']}",
                                           "source": "audit", "relationship": "shared_correlation_id"}]
    trace_related = call("/projects/801/logs/events/ai/trace-801/related").json()
    assert {item["event_id"] for item in trace_related["related_events"]} == {
        f"agent:{ids['agent']}", f"agent_task:{ids['agent_task']}"}
    assert len({item["event_id"] for item in trace_related["related_events"]}) == trace_related["total"]
    agent_related = call(f"/projects/801/logs/events/agent/{ids['agent']}/related").json()
    assert any(item["event_id"] == "ai:trace-801" and item["relationship"] == "execution_reference"
               for item in agent_related["related_events"])


def test_advanced_filters_search_sort_and_stable_pagination(logs_api):
    call, ids, _ = logs_api
    base = "/projects/801/logs/events"
    filtered = call(base + "?source=audit&event_type=testing&correlation_id=shared-correlation&q=second%20event")
    assert filtered.status_code == 200 and filtered.json()["total"] == 1
    assert call(base + "?trace_id=trace-801").json()["total"] == 1
    assert call(base + "?q=AI%20execution").json()["total"] == 1
    first = call(base + "?source=audit&sort_order=asc&limit=1&offset=0").json()
    second = call(base + "?source=audit&sort_order=asc&limit=1&offset=1").json()
    descending = call(base + "?source=audit&sort_order=desc&limit=1&offset=0").json()
    assert first["items"][0]["timestamp"] == second["items"][0]["timestamp"]
    assert first["items"][0]["event_id"] != second["items"][0]["event_id"]
    assert descending["items"][0]["event_id"] == first["items"][0]["event_id"]
    title_asc = call(base + "?source=audit&sort_by=title&sort_order=asc&limit=1").json()
    title_desc = call(base + "?source=audit&sort_by=title&sort_order=desc&limit=1").json()
    assert title_asc["items"][0]["event_id"] != title_desc["items"][0]["event_id"]
    assert call(base + "?limit=201").status_code == 422


def test_listing_batches_safe_context_queries(logs_api):
    call, _, engine = logs_api
    statements = []
    def capture(*args):
        statements.append(args[2])
    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = call("/projects/801/logs/events?limit=20")
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert response.status_code == 200
    # Authorization/project checks, one count, one page query, and batched source contexts.
    assert len(statements) <= 9


def test_json_and_csv_exports_filter_and_sanitize(logs_api):
    call, _, _ = logs_api
    denied = call("/projects/801/logs/export?format=csv", key="reader")
    assert denied.status_code == 403
    response = call("/projects/801/logs/export?format=json&source=audit&event_type=testing", key="admin")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert "orbit-project-801-logs.json" in response.headers["content-disposition"]
    data = response.json()
    assert data["record_count"] == 2 and data["filters"]["event_type"] == "testing"
    assert "SECRET" not in response.text and "must not export" not in response.text

    csv_response = call("/projects/801/logs/export?format=csv&source=audit", key="admin")
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "orbit-project-801-logs.csv" in csv_response.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(csv_response.text)))
    assert rows[0][0:4] == ["Event ID", "Timestamp", "Source", "Event type"]
    formula_row = next(row for row in rows[1:] if "SUM" in row[6])
    assert formula_row[6] == "'=SUM(1,1)"
    assert "世界" in csv_response.text and "second line" in csv_response.text
    assert "SECRET" not in csv_response.text


def test_exports_are_project_scoped_and_capped(logs_api, monkeypatch):
    call, _, _ = logs_api
    assert call("/projects/802/logs/export?format=json", key="admin").status_code in {403, 404}
    monkeypatch.setattr(settings, "ORBIT_LOG_EXPORT_MAX_RECORDS", 1)
    response = call("/projects/801/logs/export?format=json", key="admin")
    assert response.status_code == 413


def test_empty_exports_have_valid_csv_and_json_shapes(logs_api):
    call, _, _ = logs_api
    json_response = call("/projects/801/logs/export?format=json&q=no-matching-event", key="admin")
    assert json_response.status_code == 200
    assert json_response.json()["record_count"] == 0
    assert json_response.json()["records"] == []
    csv_response = call("/projects/801/logs/export?format=csv&q=no-matching-event", key="admin")
    assert csv_response.status_code == 200
    assert len(list(csv.reader(io.StringIO(csv_response.text)))) == 1


def test_related_and_detail_require_authentication(logs_api):
    call, ids, _ = logs_api
    assert call(f"/projects/801/logs/events/audit/{ids['audit']}", key=None).status_code == 401
    assert call(f"/projects/801/logs/events/audit/{ids['audit']}/related", key=None).status_code == 401
