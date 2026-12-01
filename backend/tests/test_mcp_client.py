"""Deterministic integration tests for the external MCP client boundary."""
import asyncio
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base
from app.core.config import settings
from app.models.project import Project
from app.models.mcp_server import MCPServerRegistration
from app.models.mcp_tool_execution import MCPToolExecution
from app.mcp.client.manager import ExternalMCPManager, RuntimeCredentialProvider, external_mcp_manager
from app.mcp.client.git_policy import GIT_MCP_SERVER_NAME, git_server_configuration
from app.mcp.client.registry import MCPServerDefinition, mcp_server_registry


FIXTURE_SERVER = (
    "from mcp.server.mcpserver import MCPServer\n"
    "m=MCPServer('fixture')\n"
    "@m.tool()\n"
    "def echo(value: str): return {'echo': value}\n"
    "m.run()\n"
)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    session.add_all([Project(id=1, name="One", description="one"), Project(id=2, name="Two", description="two")])
    session.commit()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


READER = {"actor_id": "reader", "projects": {"1": ["reader"]}}
EDITOR = {"actor_id": "editor", "projects": {"1": ["editor"]}}
ADMIN = {"actor_id": "admin", "projects": {"1": ["admin"]}}


def _server(db):
    row = MCPServerRegistration(project_id=1, name="fixture", transport="stdio", command=sys.executable,
                                arguments=["-u", "-c", FIXTURE_SERVER], enabled=True)
    db.add(row)
    db.commit()
    return row


def test_registry_requires_project_manage_and_never_accepts_credential_value(db):
    definition = MCPServerDefinition(name="fixture", transport="stdio", command=sys.executable, arguments=["-V"],
                                     credential_reference="vault:mcp/fixture")
    with pytest.raises(HTTPException) as denied:
        mcp_server_registry.create(db, EDITOR, 1, definition)
    assert denied.value.status_code == 403
    row = mcp_server_registry.create(db, ADMIN, 1, definition)
    assert row.credential_reference == "vault:mcp/fixture"
    assert "credential" not in row.__dict__


def test_registry_hides_other_project_server(db):
    server = _server(db)
    with pytest.raises(HTTPException) as denied:
        mcp_server_registry.get(db, ADMIN, 2, server.id)
    assert denied.value.status_code == 403


def test_stdio_tool_discovery_and_authorized_invocation_are_real(db):
    server = _server(db)
    tools = asyncio.run(external_mcp_manager.discover_tools(db, READER, 1, server))
    assert [tool["name"] for tool in tools] == ["echo"]
    payload = asyncio.run(external_mcp_manager.invoke_tool(db, EDITOR, 1, server, "echo", {"value": "orbit"}))
    assert payload["is_error"] is False
    assert payload["content"][0]["text"] == '{"echo":"orbit"}'
    audit = db.query(MCPToolExecution).one()
    assert audit.status == "success"
    assert audit.input_summary == {"value": "str"}


def test_stdio_health_check_is_real_and_project_scoped(db):
    server = _server(db)
    health = asyncio.run(external_mcp_manager.health_check(db, READER, 1, server))
    assert health == {"status": "healthy", "tool_count": 1}
    with pytest.raises(HTTPException) as denied:
        asyncio.run(external_mcp_manager.health_check(db, READER, 2, server))
    assert denied.value.status_code == 403


def test_runtime_credential_provider_keeps_secret_outside_records(db):
    server = _server(db)
    server.credential_reference = "vault:fixture"
    db.commit()
    manager = ExternalMCPManager(credential_provider=RuntimeCredentialProvider({"vault:fixture": "top-secret"}))
    assert asyncio.run(manager._credential(server, None)) == "top-secret"
    assert "top-secret" not in str(server.__dict__)
    assert "top-secret" not in str(db.query(MCPServerRegistration).one().__dict__)


def test_timeout_is_reported_without_exposing_connection_details(db, monkeypatch):
    server = _server(db)
    manager = ExternalMCPManager(timeout_seconds=0.001)
    @asynccontextmanager
    async def slow_session(*_args, **_kwargs):
        await asyncio.sleep(1)
        yield None
    monkeypatch.setattr(manager, "_session", slow_session)
    with pytest.raises(HTTPException) as timed_out:
        asyncio.run(manager.health_check(db, READER, 1, server))
    assert timed_out.value.status_code == 504


def test_invocation_requires_write_and_audits_connection_failure(db):
    server = _server(db)
    with pytest.raises(HTTPException) as denied:
        asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "echo", {"value": "x"}))
    assert denied.value.status_code == 403
    server.command = "this-command-does-not-exist"
    db.commit()
    with pytest.raises(HTTPException) as failed:
        asyncio.run(external_mcp_manager.invoke_tool(db, EDITOR, 1, server, "echo", {"value": "x"}))
    assert failed.value.status_code == 502
    assert db.query(MCPToolExecution).one().status == "error"


def test_streamable_http_definition_is_https_in_production(db, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "ORBIT_ENVIRONMENT", "production")
    definition = MCPServerDefinition(name="remote", transport="streamable_http", endpoint="http://example.test/mcp")
    with pytest.raises(HTTPException) as denied:
        mcp_server_registry.create(db, ADMIN, 1, definition)
    assert denied.value.status_code == 422


@pytest.mark.skipif(
    os.environ.get("ORBIT_RUN_FILESYSTEM_MCP_INTEGRATION") != "1",
    reason="set ORBIT_RUN_FILESYSTEM_MCP_INTEGRATION=1 to launch the local fixture MCP server",
)
def test_filesystem_server_through_existing_manager_is_workspace_scoped(db):
    """Opt-in live protocol check; server process is fixed and fixture-scoped."""
    workspace = Path(__file__).resolve().parents[2] / "mcp-test-workspace"
    fixture = workspace / "hello.txt"
    assert workspace.is_dir()
    assert fixture.is_file()

    server = mcp_server_registry.create(
        db,
        ADMIN,
        1,
        MCPServerDefinition(
            name="Fixture Filesystem MCP",
            transport="stdio",
            command="npx.cmd",
            arguments=[
                "--offline",
                "--yes",
                "@modelcontextprotocol/server-filesystem@2.3.0",
                str(workspace.resolve()),
            ],
        ),
    )

    health = asyncio.run(external_mcp_manager.health_check(db, READER, 1, server))
    assert health["status"] == "healthy"
    tools = asyncio.run(external_mcp_manager.discover_tools(db, READER, 1, server))
    assert "read_text_file" in {tool["name"] for tool in tools}

    result = asyncio.run(
        external_mcp_manager.invoke_tool(
            db, EDITOR, 1, server, "read_text_file", {"path": str(fixture.resolve())}
        )
    )
    assert result["is_error"] is False
    assert "Hello from ORBIT MCP!" in result["content"][0]["text"]

    with pytest.raises(HTTPException) as denied:
        asyncio.run(
            external_mcp_manager.invoke_tool(
                db, READER, 1, server, "write_file",
                {"path": str(workspace / "unauthorized.txt"), "content": "must not write"},
            )
        )
    assert denied.value.status_code == 403

    outside_path = str((workspace.parent / "ORBIT.zip").resolve())
    traversal = asyncio.run(
        external_mcp_manager.invoke_tool(
            db, EDITOR, 1, server, "read_text_file", {"path": outside_path}
        )
    )
    assert traversal["is_error"] is True
    audits = db.query(MCPToolExecution).order_by(MCPToolExecution.id).all()
    assert [audit.status for audit in audits] == ["success", "error"]


def _project_git_repository(tmp_path, monkeypatch):
    workspace_root = tmp_path / "workspaces"
    repository = workspace_root / "project_1"
    repository.mkdir(parents=True)
    env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    subprocess.run(["git", "-C", str(repository), "init"], check=True, capture_output=True, env=env)
    subprocess.run(["git", "-C", str(repository), "config", "user.name", "ORBIT Git MCP Test"], check=True, env=env)
    subprocess.run(["git", "-C", str(repository), "config", "user.email", "orbit-git-mcp-test@example.invalid"], check=True, env=env)
    (repository / "README.md").write_text("base fixture\n", encoding="utf-8")
    (repository / "staged.txt").write_text("base staged fixture\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repository), "add", "README.md", "staged.txt"], check=True, capture_output=True, env=env)
    subprocess.run(["git", "-C", str(repository), "commit", "-m", "Initial fixture"], check=True, capture_output=True, env=env)
    (repository / "README.md").write_text("base fixture\nunstaged change\n", encoding="utf-8")
    (repository / "staged.txt").write_text("base staged fixture\nstaged change\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repository), "add", "staged.txt"], check=True, capture_output=True, env=env)
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", workspace_root)
    return repository


def test_git_registration_requires_the_canonical_project_command(db, tmp_path, monkeypatch):
    _project_git_repository(tmp_path, monkeypatch)
    config = git_server_configuration(1)
    server = mcp_server_registry.create(db, ADMIN, 1, MCPServerDefinition(**config))
    assert server.name == GIT_MCP_SERVER_NAME

    injected = MCPServerDefinition(
        name=GIT_MCP_SERVER_NAME,
        transport="stdio",
        command="cmd.exe",
        arguments=["/c", "whoami"],
    )
    with pytest.raises(HTTPException) as denied:
        mcp_server_registry.create(db, ADMIN, 1, injected)
    assert denied.value.status_code == 422


def test_git_policy_injects_project_repo_and_rejects_unknown_and_write_tools(db, tmp_path, monkeypatch):
    repository = _project_git_repository(tmp_path, monkeypatch)
    config = git_server_configuration(1)
    server = mcp_server_registry.create(db, ADMIN, 1, MCPServerDefinition(**config))

    status = asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "git_status", {}))
    assert status["is_error"] is False
    assert "README.md" in status["content"][0]["text"]

    outside = tmp_path / "another-repository"
    outside.mkdir()
    subprocess.run(["git", "-C", str(outside), "init"], check=True, capture_output=True)
    with pytest.raises(HTTPException) as traversal:
        asyncio.run(external_mcp_manager.invoke_tool(
            db, READER, 1, server, "git_status", {"repo_path": str(outside)}
        ))
    assert traversal.value.status_code == 403

    for tool_name in ("git_commit", "git_add", "git_checkout", "future_unknown_tool"):
        with pytest.raises(HTTPException) as denied:
            asyncio.run(external_mcp_manager.invoke_tool(db, EDITOR, 1, server, tool_name, {}))
        assert denied.value.status_code == 403

    events = db.query(MCPToolExecution).order_by(MCPToolExecution.id).all()
    assert [event.status for event in events] == ["success", "denied", "denied", "denied", "denied", "denied"]
    assert events[0].input_summary["repo_path"] == "str"
    assert repository.is_dir()


@pytest.mark.skipif(
    os.environ.get("ORBIT_RUN_GIT_MCP_INTEGRATION") != "1",
    reason="set ORBIT_RUN_GIT_MCP_INTEGRATION=1 to launch the local Git MCP server",
)
def test_git_mcp_live_read_only_project_integration(db, tmp_path, monkeypatch):
    repository = _project_git_repository(tmp_path, monkeypatch)
    server = mcp_server_registry.create(
        db,
        ADMIN,
        1,
        MCPServerDefinition(**git_server_configuration(1)),
    )

    health = asyncio.run(external_mcp_manager.health_check(db, READER, 1, server))
    assert health["status"] == "healthy"
    tools = asyncio.run(external_mcp_manager.discover_tools(db, READER, 1, server))
    tool_names = {tool["name"] for tool in tools}
    assert {"git_status", "git_diff_unstaged", "git_diff_staged", "git_log"} <= tool_names

    status = asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "git_status", {}))
    unstaged = asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "git_diff_unstaged", {}))
    staged = asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "git_diff_staged", {}))
    history = asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "git_log", {"max_count": 2}))
    status_text = status["content"][0]["text"]
    assert "README.md" in status_text and "staged.txt" in status_text
    assert "unstaged change" in unstaged["content"][0]["text"]
    assert "staged change" in staged["content"][0]["text"]
    assert "Initial fixture" in history["content"][0]["text"]

    with pytest.raises(HTTPException) as write_denied:
        asyncio.run(external_mcp_manager.invoke_tool(db, EDITOR, 1, server, "git_commit", {"message": "must not commit"}))
    assert write_denied.value.status_code == 403

    outside = tmp_path / "another-repository"
    outside.mkdir()
    subprocess.run(["git", "-C", str(outside), "init"], check=True, capture_output=True)
    with pytest.raises(HTTPException) as path_denied:
        asyncio.run(external_mcp_manager.invoke_tool(db, READER, 1, server, "git_status", {"repo_path": str(outside)}))
    assert path_denied.value.status_code == 403

    audits = db.query(MCPToolExecution).order_by(MCPToolExecution.id).all()
    assert [record.status for record in audits] == ["success"] * 4 + ["denied", "denied"]
    assert repository.is_dir()
