"""HTTP regressions for the project-scoped MCP operational endpoints."""
import asyncio
import json
import os
import subprocess

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.models import MCPServerRegistration, Project
from app.models.mcp_tool_execution import MCPToolExecution
from app.mcp.client.git_policy import GIT_MCP_SERVER_NAME


@pytest.fixture
def mcp_api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "reader": {"actor_id": "reader", "projects": {"101": ["reader"]}},
        "admin": {"actor_id": "admin", "projects": {"101": ["admin"]}},
        "approver": {"actor_id": "approver", "projects": {"101": ["approver"]}},
        "other": {"actor_id": "other", "projects": {"202": ["admin"]}},
    }))

    def database():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = database
    with factory() as db:
        db.add_all([Project(id=101, name="One", description="One"), Project(id=202, name="Two", description="Two")])
        db.flush()
        db.add_all([
            MCPServerRegistration(id=11, project_id=101, name="One server", transport="stdio", command="fixture"),
            MCPServerRegistration(id=22, project_id=202, name="Two server", transport="stdio", command="fixture"),
        ])
        db.commit()

    def call(method, path, key="reader", **kwargs):
        async def request():
            headers = {} if key is None else {"x-orbit-api-key": key}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
                return await client.request(method, "/api/v1" + path, headers=headers, **kwargs)
        return asyncio.run(request())

    yield call, factory
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_mcp_health_is_read_scoped_and_has_an_explicit_policy(mcp_api, monkeypatch):
    call, _ = mcp_api

    async def healthy(*_args, **_kwargs):
        return {"status": "healthy", "tool_count": 3}

    monkeypatch.setattr("app.api.routes.mcp_integrations.external_mcp_manager.health_check", healthy)
    response = call("GET", "/projects/101/mcp-servers/11/health")
    assert response.status_code == 200, response.text
    assert response.json() == {"status": "healthy", "tool_count": 3}
    assert call("GET", "/projects/101/mcp-servers/11/health", key=None).status_code == 401
    # A server identifier cannot be used to reach a different project's registration.
    denied = call("GET", "/projects/101/mcp-servers/22/health", key="admin")
    assert denied.status_code == 404


def test_mcp_enablement_requires_manage_and_is_project_scoped(mcp_api):
    call, factory = mcp_api
    denied = call("PATCH", "/projects/101/mcp-servers/11", json={"enabled": False})
    assert denied.status_code == 403

    changed = call("PATCH", "/projects/101/mcp-servers/11", key="admin", json={"enabled": False})
    assert changed.status_code == 200, changed.text
    assert changed.json()["enabled"] is False
    with factory() as db:
        assert db.get(MCPServerRegistration, 11).enabled is False
        assert db.get(MCPServerRegistration, 22).enabled is True

    cross_project = call("PATCH", "/projects/101/mcp-servers/22", key="admin", json={"enabled": False})
    assert cross_project.status_code == 404


def test_mcp_registration_policy_matches_registry_manage_requirement(mcp_api):
    call, factory = mcp_api
    payload = {"name": " local fixture ", "transport": "stdio", "command": "fixture"}
    denied = call("POST", "/projects/101/mcp-servers", key="approver", json=payload)
    assert denied.status_code == 403
    allowed = call("POST", "/projects/101/mcp-servers", key="admin", json=payload)
    assert allowed.status_code == 201, allowed.text
    assert allowed.json()["name"] == "local fixture"

    # A retry with the same definition reuses the row instead of duplicating it.
    repeated = call("POST", "/projects/101/mcp-servers", key="admin", json={**payload, "name": "local fixture"})
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["id"] == allowed.json()["id"]

    # A different definition cannot overwrite or duplicate an existing server name.
    conflict = call("POST", "/projects/101/mcp-servers", key="admin", json={**payload, "command": "other"})
    assert conflict.status_code == 409, conflict.text
    with factory() as db:
        assert db.query(MCPServerRegistration).filter_by(project_id=101, name="local fixture").count() == 1


def test_non_git_mcp_invocations_still_require_write_permission(mcp_api):
    call, _ = mcp_api
    response = call(
        "POST",
        "/projects/101/mcp-servers/11/tools/fixture",
        key="reader",
        json={"arguments": {}},
    )
    assert response.status_code == 403


def test_git_profile_registration_uses_the_project_repository_and_fixed_command(mcp_api, monkeypatch, tmp_path):
    call, factory = mcp_api
    from pathlib import Path

    workspace_root = tmp_path / "orbit-workspaces"
    repository = workspace_root / "project_101"
    repository.mkdir(parents=True)
    subprocess.run(["git", "-C", str(repository), "init"], check=True, capture_output=True)
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", workspace_root)

    payload = {
        "name": GIT_MCP_SERVER_NAME,
        "transport": "stdio",
        "kind": "git_read_only",
    }
    denied = call("POST", "/projects/101/mcp-servers", key="reader", json=payload)
    assert denied.status_code == 403

    allowed = call("POST", "/projects/101/mcp-servers", key="admin", json=payload)
    assert allowed.status_code == 201, allowed.text
    body = allowed.json()
    assert body["name"] == GIT_MCP_SERVER_NAME
    assert body["transport"] == "stdio"
    assert body["arguments"] == ["-m", "mcp_server_git", "--repository", str(repository.resolve())]

    injected = call(
        "POST",
        "/projects/101/mcp-servers",
        key="admin",
        json={**payload, "command": "cmd.exe"},
    )
    assert injected.status_code == 422

    with factory() as db:
        registration = db.query(MCPServerRegistration).filter_by(name=GIT_MCP_SERVER_NAME).one()
        assert Path(registration.command).resolve() == Path(__import__("sys").executable).resolve()


def test_git_write_attempt_reaches_read_only_policy_and_is_audited(mcp_api, monkeypatch, tmp_path):
    call, factory = mcp_api
    from pathlib import Path

    workspace_root = tmp_path / "orbit-workspaces"
    repository = workspace_root / "project_101"
    repository.mkdir(parents=True)
    subprocess.run(["git", "-C", str(repository), "init"], check=True, capture_output=True)
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", workspace_root)
    created = call("POST", "/projects/101/mcp-servers", key="admin", json={
        "name": GIT_MCP_SERVER_NAME,
        "transport": "stdio",
        "kind": "git_read_only",
    })
    assert created.status_code == 201, created.text

    denied = call(
        "POST",
        f"/projects/101/mcp-servers/{created.json()['id']}/tools/git_commit",
        key="reader",
        json={"arguments": {"message": "must not commit"}},
    )
    assert denied.status_code == 403, denied.text
    with factory() as db:
        event = db.query(MCPToolExecution).one()
        assert event.tool_name == "git_commit"
        assert event.status == "denied"


@pytest.mark.skipif(
    os.environ.get("ORBIT_RUN_GIT_MCP_API_INTEGRATION") != "1",
    reason="set ORBIT_RUN_GIT_MCP_API_INTEGRATION=1 to launch the local Git MCP server through the HTTP API",
)
def test_git_mcp_live_http_workflow_is_read_only_and_audited(mcp_api, monkeypatch, tmp_path):
    call, factory = mcp_api
    from pathlib import Path

    workspace_root = tmp_path / "orbit-workspaces"
    repository = workspace_root / "project_101"
    repository.mkdir(parents=True)
    env = {**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    subprocess.run(["git", "-C", str(repository), "init"], check=True, capture_output=True, env=env)
    subprocess.run(["git", "-C", str(repository), "config", "user.name", "ORBIT API Git Test"], check=True, env=env)
    subprocess.run(["git", "-C", str(repository), "config", "user.email", "orbit-api-git@example.invalid"], check=True, env=env)
    (repository / "README.md").write_text("API fixture\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repository), "add", "README.md"], check=True, capture_output=True, env=env)
    subprocess.run(["git", "-C", str(repository), "commit", "-m", "API fixture commit"], check=True, capture_output=True, env=env)
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", workspace_root)

    created = call("POST", "/projects/101/mcp-servers", key="admin", json={
        "name": GIT_MCP_SERVER_NAME,
        "transport": "stdio",
        "kind": "git_read_only",
    })
    assert created.status_code == 201, created.text
    server_id = created.json()["id"]

    health = call("GET", f"/projects/101/mcp-servers/{server_id}/health", key="reader")
    assert health.status_code == 200, health.text
    assert health.json()["status"] == "healthy"
    discovery = call("GET", f"/projects/101/mcp-servers/{server_id}/tools", key="reader")
    assert discovery.status_code == 200, discovery.text
    assert "git_status" in {tool["name"] for tool in discovery.json()}

    status = call(
        "POST",
        f"/projects/101/mcp-servers/{server_id}/tools/git_status",
        key="reader",
        json={"arguments": {}},
    )
    assert status.status_code == 200, status.text
    assert "README.md" not in status.json()["content"][0]["text"]

    write_denied = call(
        "POST",
        f"/projects/101/mcp-servers/{server_id}/tools/git_commit",
        key="reader",
        json={"arguments": {"message": "must not commit"}},
    )
    assert write_denied.status_code == 403
    other_repository = tmp_path / "other-repository"
    other_repository.mkdir()
    path_denied = call(
        "POST",
        f"/projects/101/mcp-servers/{server_id}/tools/git_status",
        key="reader",
        json={"arguments": {"repo_path": str(other_repository)}},
    )
    assert path_denied.status_code == 403

    with factory() as db:
        events = db.query(MCPToolExecution).order_by(MCPToolExecution.id).all()
        assert [event.status for event in events] == ["success", "denied", "denied"]
    assert Path(repository / ".git").is_dir()

