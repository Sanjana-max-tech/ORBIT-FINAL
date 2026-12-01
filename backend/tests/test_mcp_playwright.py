"""Policy and audit regressions for ORBIT's Playwright MCP profile."""
import asyncio
import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
import httpx
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.mcp.client.manager import ExternalMCPManager
from app.mcp.client.playwright_policy import (
    PLAYWRIGHT_MCP_SERVER_NAME,
    is_canonical_playwright_server,
    playwright_server_configuration,
    prepare_playwright_tool_arguments,
)
from app.mcp.client.registry import MCPServerDefinition, MCPServerRegistry
from app.models import MCPServerRegistration, Project
from app.models.mcp_tool_execution import MCPToolExecution
from app.services.workspace import ensure_workspace
from app.services.workspace import workspace_path


@pytest.fixture
def playwright_db(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    project_id = 101
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", tmp_path / "workspaces")
    monkeypatch.setattr(settings, "ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON", json.dumps({
        str(project_id): ["http://127.0.0.1:4177"],
    }))
    ensure_workspace(project_id)
    with factory() as db:
        db.add_all([
            Project(id=project_id, name="Playwright Test", description="Disposable fixture"),
            Project(id=202, name="Other Project", description="Separate scope"),
        ])
        db.commit()
        principal = {"actor_id": "test-admin", "projects": {str(project_id): ["admin"]}}
        definition = MCPServerDefinition(**playwright_server_configuration(project_id))
        server = MCPServerRegistry().create(db, principal, project_id, definition)
        yield db, project_id, server, principal, factory
    engine.dispose()


def test_playwright_profile_is_fixed_and_loopback_scoped(playwright_db):
    _db, project_id, server, _principal, _factory = playwright_db
    assert server.name == PLAYWRIGHT_MCP_SERVER_NAME
    assert is_canonical_playwright_server(server, project_id)
    assert "--headless" in server.arguments
    assert "--isolated" in server.arguments

    denial, safe = prepare_playwright_tool_arguments(
        server, project_id, "browser_navigate", {"url": "http://127.0.0.1:4177/index.html"},
    )
    assert denial is None
    assert safe["url"].endswith("/index.html")

    for url in (
        "https://example.com/",
        "http://127.0.0.1/",
        "http://127.0.0.1:4177.evil.invalid/",
        "file:///C:/Windows/win.ini",
        "http://user:password@127.0.0.1:4177/",
    ):
        denial, _ = prepare_playwright_tool_arguments(server, project_id, "browser_navigate", {"url": url})
        assert denial

    denial, _ = prepare_playwright_tool_arguments(server, project_id, "browser_evaluate", {"expression": "1+1"})
    assert denial and "not permitted" in denial
    denial, _ = prepare_playwright_tool_arguments(server, project_id, "browser_take_screenshot", {"filename": "../../outside.png"})
    assert denial and "File and path" in denial


def test_registry_rejects_custom_playwright_commands(playwright_db):
    db, project_id, _server, principal, _factory = playwright_db
    with pytest.raises(HTTPException) as error:
        MCPServerRegistry().create(db, principal, project_id, MCPServerDefinition(
            name=PLAYWRIGHT_MCP_SERVER_NAME,
            transport="stdio",
            command="cmd.exe",
            arguments=["/c", "echo unsafe"],
        ))
    assert error.value.status_code == 422


def test_sequence_preserves_session_and_audits_success_and_denials(playwright_db, monkeypatch):
    db, project_id, server, principal, _factory = playwright_db
    manager = ExternalMCPManager(timeout_seconds=2)
    calls = []

    class Content:
        def model_dump(self, mode="json"):
            return {"type": "text", "text": "synthetic page result"}

    class Session:
        async def call_tool(self, name, arguments):
            calls.append((name, arguments))
            return SimpleNamespace(is_error=False, content=[Content()])

    @asynccontextmanager
    async def fake_session(*_args, **_kwargs):
        yield Session()

    monkeypatch.setattr(manager, "_session", fake_session)
    results = asyncio.run(manager.invoke_tool_sequence(
        db, principal, project_id, server, [
            {"tool_name": "browser_navigate", "arguments": {"url": "http://127.0.0.1:4177/"}},
            {"tool_name": "browser_snapshot", "arguments": {}},
        ],
    ))
    assert [item["tool_name"] for item in results] == ["browser_navigate", "browser_snapshot"]
    assert len(calls) == 2
    successful = db.query(MCPToolExecution).filter_by(status="success").all()
    assert len(successful) == 2

    with pytest.raises(HTTPException) as error:
        asyncio.run(manager.invoke_tool_sequence(
            db, principal, project_id, server, [
                {"tool_name": "browser_navigate", "arguments": {"url": "https://example.com/"}},
            ],
        ))
    assert error.value.status_code == 403
    denied = db.query(MCPToolExecution).filter_by(status="denied").one()
    assert "approved local test origin" in denied.error_message

    with pytest.raises(HTTPException) as cross_project:
        asyncio.run(manager.invoke_tool_sequence(
            db, principal, 202, server, [{"tool_name": "browser_snapshot", "arguments": {}}],
        ))
    assert cross_project.value.status_code == 404


def test_sequence_timeout_is_persisted(playwright_db, monkeypatch):
    db, project_id, server, principal, _factory = playwright_db
    manager = ExternalMCPManager(timeout_seconds=1)

    class Content:
        def model_dump(self, mode="json"):
            return {"type": "text", "text": "unused"}

    class Session:
        async def call_tool(self, _name, _arguments):
            await asyncio.sleep(0.2)
            return SimpleNamespace(is_error=False, content=[Content()])

    @asynccontextmanager
    async def fake_session(*_args, **_kwargs):
        yield Session()

    monkeypatch.setattr(manager, "_session", fake_session)
    with pytest.raises(HTTPException) as error:
        asyncio.run(manager.invoke_tool_sequence(
            db,
            principal,
            project_id,
            server,
            [{"tool_name": "browser_snapshot", "arguments": {}}],
            timeout_seconds=0.05,
        ))
    assert error.value.status_code == 504
    assert db.query(MCPToolExecution).one().status == "timeout"


def test_tool_failure_cancels_remaining_sequence_audits(playwright_db, monkeypatch):
    db, project_id, server, principal, _factory = playwright_db
    manager = ExternalMCPManager(timeout_seconds=2)

    class Content:
        def model_dump(self, mode="json"):
            return {"type": "text", "text": "synthetic tool failure"}

    class Session:
        async def call_tool(self, _name, _arguments):
            return SimpleNamespace(is_error=True, content=[Content()])

    @asynccontextmanager
    async def fake_session(*_args, **_kwargs):
        yield Session()

    monkeypatch.setattr(manager, "_session", fake_session)
    results = asyncio.run(manager.invoke_tool_sequence(
        db,
        principal,
        project_id,
        server,
        [
            {"tool_name": "browser_snapshot", "arguments": {}},
            {"tool_name": "browser_close", "arguments": {}},
        ],
    ))
    assert len(results) == 1 and results[0]["result"]["is_error"]
    assert [row.status for row in db.query(MCPToolExecution).order_by(MCPToolExecution.id)] == [
        "error", "cancelled",
    ]


def test_reader_cannot_run_browser_test_and_denial_is_audited(playwright_db, monkeypatch):
    db, project_id, server, _principal, _factory = playwright_db
    reader = {"actor_id": "reader", "projects": {str(project_id): ["reader"]}}
    manager = ExternalMCPManager(timeout_seconds=2)

    with pytest.raises(HTTPException) as error:
        asyncio.run(manager.invoke_tool_sequence(
            db,
            reader,
            project_id,
            server,
            [{"tool_name": "browser_snapshot", "arguments": {}}],
        ))
    assert error.value.status_code == 403
    audit = db.query(MCPToolExecution).one()
    assert audit.status == "denied"
    assert audit.actor_id == "reader"


def test_test_result_and_artifact_reference_are_persisted_inside_project(playwright_db, tmp_path):
    db, project_id, server, principal, _factory = playwright_db
    artifact = workspace_path(project_id) / ".playwright-artifacts" / "proof.png"
    artifact.parent.mkdir(parents=True, exist_ok=True)
    artifact.write_bytes(b"synthetic screenshot fixture")
    manager = ExternalMCPManager()
    row = manager.record_playwright_test_result(
        db,
        principal,
        project_id,
        server,
        test_case="local_form_submission",
        status="success",
        expected="Welcome, Test User!",
        actual="Welcome, Test User!",
        artifact_path=".playwright-artifacts/proof.png",
    )
    assert row.status == "success"
    assert row.result_summary == {
        "actual": "Welcome, Test User!",
        "artifact_path": ".playwright-artifacts/proof.png",
    }

    outside = tmp_path / "outside.png"
    outside.write_bytes(b"outside project")
    with pytest.raises(HTTPException) as error:
        manager.record_playwright_test_result(
            db,
            principal,
            project_id,
            server,
            test_case="invalid_artifact",
            status="success",
            expected="x",
            actual="x",
            artifact_path=str(outside),
        )
    assert error.value.status_code == 422


def test_playwright_profile_registration_api_is_project_admin_only(tmp_path, monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "admin-key": {"actor_id": "admin", "projects": {"101": ["admin"]}},
        "reader-key": {"actor_id": "reader", "projects": {"101": ["reader"]}},
    }))
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", tmp_path / "workspaces")
    monkeypatch.setattr(settings, "ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON", json.dumps({
        "101": ["http://127.0.0.1:4177"],
    }))

    def database():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = database
    with factory() as db:
        db.add(Project(id=101, name="API Fixture", description="Local fixture"))
        db.commit()

    async def request(key, body):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver",
        ) as client:
            return await client.post(
                "/api/v1/projects/101/mcp-servers",
                headers={"x-orbit-api-key": key},
                json=body,
            )

    try:
        denied = asyncio.run(request("reader-key", {
            "name": PLAYWRIGHT_MCP_SERVER_NAME,
            "transport": "stdio",
            "kind": "playwright_testing",
        }))
        assert denied.status_code == 403

        created = asyncio.run(request("admin-key", {
            "name": PLAYWRIGHT_MCP_SERVER_NAME,
            "transport": "stdio",
            "kind": "playwright_testing",
        }))
        assert created.status_code == 201, created.text
        assert "--headless" in created.json()["arguments"]
        assert "--isolated" in created.json()["arguments"]

        injected = asyncio.run(request("admin-key", {
            "name": PLAYWRIGHT_MCP_SERVER_NAME,
            "transport": "stdio",
            "kind": "playwright_testing",
            "command": "cmd.exe",
        }))
        assert injected.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()
