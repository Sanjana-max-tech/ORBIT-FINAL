"""Authorization regressions against isolated persistence; no live database or LLM."""
import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.api_policy import policy_for
from app.database.session import Base, get_db
from app.main import app
from app.models import (
    ArchitectureDesign, Clarification, ImplementationPlan, ImplementationTask,
    Project, ProjectAnalysis, ProjectDecision, Requirement,
)


@pytest.fixture
def secured_api(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    principals = {
        role: {"actor_id": role, "projects": {"101": [role]}}
        for role in ("reader", "analyst", "editor", "approver", "admin")
    }
    principals.update({
        "wildcard": {"actor_id": "wildcard", "projects": {"*": ["reader"]}},
        "override": {"actor_id": "override", "projects": {"*": ["reader"], "202": []}},
        "empty": {"actor_id": "empty", "projects": {}},
        "global-admin": {"actor_id": "global-admin", "projects": {"*": ["admin"]}},
    })
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps(principals))
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", tmp_path)
    monkeypatch.setattr("app.database.session.SessionLocal", factory)
    monkeypatch.setattr("app.services.observability.SessionLocal", factory)

    def database():
        with factory() as session:
            yield session

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = database
    with factory() as db:
        for project_id, offset in ((101, 1000), (202, 2000)):
            db.add(Project(id=project_id, name=f"Project {project_id}", description=f"Private project {project_id}"))
            db.flush()
            db.add(Requirement(id=offset + 1, project_id=project_id, requirement_code="FR-001",
                               requirement_kind="FR", title="Private requirement", description="Users can save records.",
                               category="functional", priority="medium", origin="user_text", acceptance_criteria=[]))
            db.add(ProjectAnalysis(id=offset + 2, project_id=project_id, analysis_version=1,
                                   original_input="Users can save records.", analysis_result={}, analysis_status="completed"))
            db.flush()
            db.add(Clarification(id=offset + 3, project_id=project_id, requirement_id=offset + 1,
                                 question="Which records?"))
            db.add(ArchitectureDesign(id=offset + 4, project_id=project_id, source_specification_id=offset + 2,
                                      architecture_version=1, architecture_content={}, validation_results={}, diagrams=[], decisions=[]))
            db.add(ProjectDecision(id=offset + 5, project_id=project_id, decision_type="other",
                                   description="Private decision", decision_source="user", related_requirement_codes=[]))
            db.add(ImplementationPlan(id=offset + 6, project_id=project_id, analysis_id=offset + 2,
                                      public_id=f"plan-{project_id}", revision=1, complexity={}))
            db.flush()
            db.add(ImplementationTask(id=offset + 7, plan_id=offset + 6, task_code="TASK-001",
                                      title="Private task", description="Implement save", execution_order=1))
        db.commit()

    def call(method, path, key="reader", **kwargs):
        async def invoke():
            headers = {} if key is None else {"x-orbit-api-key": key}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                return await client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        return asyncio.run(invoke())

    yield call, factory
    if previous_override is None:
        app.dependency_overrides.pop(get_db, None)
    else:
        app.dependency_overrides[get_db] = previous_override
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.mark.parametrize("key", [None, "invalid-key", ""])
@pytest.mark.parametrize("method,path", [
    ("GET", "/projects/"), ("GET", "/projects/101"), ("GET", "/requirements/1001"),
    ("GET", "/analyses/1002"), ("GET", "/architectures/1004/validation"),
    ("POST", "/projects/101/requirements"), ("POST", "/clarifications/1003/answer"),
    ("DELETE", "/projects/101/workspace/file?path=README.md"),
])
def test_missing_or_invalid_credentials_are_rejected(secured_api, key, method, path):
    call, _ = secured_api
    response = call(method, path, key=key, json={})
    assert response.status_code == 401, response.text


@pytest.mark.parametrize("path", [
    "/projects/202", "/projects/202/requirements", "/requirements/2001", "/analyses/2002",
    "/projects/202/analyses", "/projects/202/clarifications", "/projects/202/specification",
    "/projects/202/specifications/history", "/projects/202/classification", "/projects/202/questions",
    "/projects/202/architectures", "/architectures/2004", "/architectures/2004/validation",
    "/projects/202/intelligence/context", "/projects/202/intelligence/agent-context",
    "/projects/202/intelligence/decisions", "/projects/202/intelligence/changes",
    "/projects/202/allocation-plans", "/projects/202/allocation-plans/plan-202/tasks/TASK-001/history",
    "/projects/202/activity", "/projects/202/ai-executions", "/projects/202/logs/events",
    "/projects/202/logs/summary", "/projects/202/knowledge/evidence",
    "/projects/202/workspace/files", "/projects/202/workspace/file?path=README.md",
])
def test_unauthorized_project_reads_are_rejected(secured_api, path):
    call, _ = secured_api
    response = call("GET", path, key="admin")
    assert response.status_code in {403, 404}, response.text
    assert "Private project 202" not in response.text


@pytest.mark.parametrize("method,path", [
    ("POST", "/projects/202/requirements"), ("POST", "/requirements/2001/dependencies?depends_on_requirement_id=1001"),
    ("POST", "/projects/202/analyze"), ("POST", "/projects/202/analyses"),
    ("POST", "/clarifications/2003/answer"), ("POST", "/projects/202/specifications/2002/approve"),
    ("POST", "/architectures/2004/approve"), ("POST", "/architectures/2004/revise"),
    ("POST", "/projects/202/intelligence/refresh"), ("PATCH", "/projects/202/intelligence/decisions/2005"),
    ("PATCH", "/projects/202/allocation-plan/tasks/TASK-001/decision"),
    ("POST", "/projects/202/workspace/file"), ("PUT", "/projects/202/workspace/file?path=README.md"),
    ("DELETE", "/projects/202/workspace/file?path=README.md"),
])
def test_unauthorized_project_writes_are_rejected(secured_api, method, path):
    call, factory = secured_api
    response = call(method, path, key="admin", json={})
    assert response.status_code in {403, 404}, response.text
    with factory() as db:
        assert db.get(Clarification, 2003).answer is None
        assert db.get(ProjectDecision, 2005).approval_status == "pending"


@pytest.mark.parametrize("key,method,path", [
    ("reader", "POST", "/projects/101/requirements"),
    ("reader", "POST", "/projects/101/analyze"),
    ("analyst", "POST", "/projects/101/workspace/file"),
    ("editor", "POST", "/projects/101/specifications/1002/approve"),
    ("editor", "POST", "/projects/101/analyses/1002/approve"),
    ("editor", "POST", "/architectures/1004/approve"),
    ("editor", "PATCH", "/projects/101/intelligence/decisions/1005"),
    ("editor", "PATCH", "/projects/101/allocation-plan/tasks/TASK-001/decision"),
])
def test_roles_cannot_escalate_permissions(secured_api, key, method, path):
    call, _ = secured_api
    response = call(method, path, key=key, json={})
    assert response.status_code == 403, response.text


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/projects/101/analyses/2002/approve", {}),
    ("POST", "/projects/101/specifications/2002/approve", {}),
    ("PATCH", "/projects/101/intelligence/decisions/2005", {"approval_status": "approved"}),
    ("GET", "/projects/101/allocation-plans/plan-202/tasks/TASK-001", None),
    ("GET", "/projects/101/allocation-plan?plan_id=plan-202", None),
    ("GET", "/projects/101/intelligence/context?analysis_id=2002", None),
    ("GET", "/projects/101/intelligence/context?requirement_id=2001", None),
])
def test_nested_resource_owner_must_match_path_project(secured_api, method, path, body):
    call, _ = secured_api
    response = call(method, path, key="admin", **({"json": body} if body is not None else {}))
    assert response.status_code in {403, 404}, response.text


@pytest.mark.parametrize("method,path,body", [
    ("POST", "/projects/101/clarifications", {"question": "Which records?", "requirement_id": 2001}),
    ("POST", "/requirements/1001/dependencies?depends_on_requirement_id=2001", None),
    ("POST", "/projects/101/architectures/generate", {"source_specification_id": 2002}),
])
def test_foreign_owner_in_secondary_identifiers_is_rejected(secured_api, method, path, body):
    call, _ = secured_api
    response = call(method, path, key="admin", **({"json": body} if body is not None else {}))
    assert response.status_code in {403, 404, 422}, response.text


def test_imported_analysis_cannot_bypass_approval(secured_api):
    call, factory = secured_api
    response = call("POST", "/projects/101/analyses", key="editor", json={
        "analysis_version": 2, "analysis_status": "approved", "original_input": "Forged approval",
        "analysis_result": {"specification": {"validation_status": "approved"}},
    })
    assert response.status_code in {403, 422}, response.text
    with factory() as db:
        assert db.query(ProjectAnalysis).filter_by(project_id=101, analysis_status="approved").count() == 0


def test_project_lists_honor_scope_wildcard_and_explicit_override(secured_api):
    call, _ = secured_api
    for key, expected in (("reader", {101}), ("wildcard", {101, 202}), ("override", {101}), ("empty", set())):
        response = call("GET", "/projects/", key=key)
        assert response.status_code == 200, response.text
        assert {row["id"] for row in response.json()} == expected
    assert call("GET", "/projects/202", key="override").status_code in {403, 404}


@pytest.mark.parametrize("resource,foreign_id", [("requirements", 2001), ("analyses", 2002), ("architectures", 2004)])
def test_direct_resource_ids_do_not_reveal_existence(secured_api, resource, foreign_id):
    call, _ = secured_api
    foreign = call("GET", f"/{resource}/{foreign_id}")
    missing = call("GET", f"/{resource}/999999")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()


def test_project_admin_cannot_read_global_evaluations(secured_api):
    call, _ = secured_api
    assert call("GET", "/evaluations/runs", key="admin").status_code == 403
    assert call("GET", "/evaluations/runs", key="global-admin").status_code == 200


def test_authorized_reader_and_editor_workflows_still_work(secured_api):
    call, _ = secured_api
    assert call("GET", "/projects/101", key="reader").status_code == 200
    assert call("GET", "/requirements/1001", key="reader").status_code == 200
    created = call("POST", "/projects/101/requirements", key="editor", json={
        "title": "Export records", "description": "Users can export records.", "category": "functional",
    })
    assert created.status_code == 201, created.text
    assert created.json()["project_id"] == 101
    answered = call("POST", "/clarifications/1003/answer", key="editor", json={"answer": "Customer records."})
    assert answered.status_code == 200, answered.text


@pytest.mark.parametrize("required,keys", [
    (False, "{}"), (False, '{"key":{"projects":{"*":["admin"]}}}'),
    (True, "{}"), (True, "[]"), (True, "not-json"),
])
def test_production_configuration_rejects_disabled_or_unusable_auth(required, keys):
    from app.core.config import Settings
    with pytest.raises((ValidationError, ValueError, RuntimeError)):
        Settings(_env_file=None, DB_HOST="localhost", DB_USER="test", DB_PASSWORD="test", DB_NAME="test",
                 ORBIT_ENVIRONMENT="production", ORBIT_AUTH_REQUIRED=required, ORBIT_API_KEYS_JSON=keys)


def test_production_configuration_accepts_explicit_authentication():
    from app.core.config import Settings
    configured = Settings(_env_file=None, DB_HOST="localhost", DB_USER="test", DB_PASSWORD="test", DB_NAME="test",
                          ORBIT_ENVIRONMENT="production", ORBIT_AUTH_REQUIRED=True,
                          ORBIT_API_KEYS_JSON='{"key":{"actor_id":"operator","projects":{"*":["admin"]}}}')
    assert configured.ORBIT_AUTH_REQUIRED is True


def test_startup_rechecks_production_authentication(monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", False)

    async def start():
        async with app.router.lifespan_context(app):
            pytest.fail("Production startup accepted authentication disabled")

    with pytest.raises((ValidationError, ValueError, RuntimeError)):
        asyncio.run(start())


def test_acceptance_criteria_generation_requires_project_write_permission():
    policy = policy_for(
        "POST", "/api/v1/projects/101/requirements/FR-001/acceptance-criteria/generate",
    )
    assert policy is not None
    assert policy.permission == "write"
