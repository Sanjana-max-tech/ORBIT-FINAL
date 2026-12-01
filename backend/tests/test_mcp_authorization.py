"""MCP permissions apply to direct tools as well as the STDIO entry point."""
import asyncio
import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base
from app.mcp.context import mcp_access
from app.mcp.tools.architecture import get_project_architecture
from app.mcp.tools.projects import get_project_details, get_project_requirements, list_projects
from app.models import ArchitectureDesign, Project, ProjectAnalysis


@pytest.fixture
def mcp_database(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine)
    monkeypatch.setattr(settings, "ORBIT_ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", False)
    monkeypatch.setattr(settings, "ORBIT_MCP_API_KEY", None)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "one": {"actor_id": "one", "projects": {"101": ["reader"]}},
        "two": {"actor_id": "two", "projects": {"202": ["reader"]}},
        "all": {"actor_id": "all", "projects": {"*": ["reader"]}},
        "except-two": {"projects": {"*": ["reader"], "202": []}},
        "no-grants": {"projects": {}},
    }))
    monkeypatch.setattr("app.mcp.tools.projects.SessionLocal", session_factory)
    monkeypatch.setattr("app.mcp.tools.architecture.SessionLocal", session_factory)
    with session_factory() as db:
        db.add_all([
            Project(id=101, name="One", description="First project"),
            Project(id=202, name="Two", description="Second project"),
            ProjectAnalysis(id=1, project_id=101, analysis_version=1,
                            original_input="Test", analysis_result={}),
        ])
        db.flush()
        db.add_all([
            ArchitectureDesign(project_id=101, source_specification_id=1, architecture_version=1,
                               status="approved", architecture_content={}),
            ArchitectureDesign(project_id=101, source_specification_id=1, architecture_version=2,
                               status="rejected", architecture_content={}),
        ])
        db.commit()
    yield
    engine.dispose()


@pytest.mark.parametrize("invoke", [
    list_projects, lambda: get_project_details(101),
    lambda: get_project_requirements(101), lambda: get_project_architecture(101),
])
def test_tools_fail_closed_without_scope(mcp_database, invoke):
    with pytest.raises(HTTPException) as error:
        invoke()
    assert error.value.status_code == 401


@pytest.mark.parametrize("key", [None, "", "invalid"])
def test_invalid_or_missing_credentials(mcp_database, key):
    with pytest.raises(HTTPException) as error:
        with mcp_access(api_key=key):
            list_projects()
    assert error.value.status_code == 401


@pytest.mark.parametrize("invoke", [get_project_details, get_project_requirements, get_project_architecture])
def test_unauthorized_resources_cannot_be_enumerated(mcp_database, invoke):
    with mcp_access(api_key="one"):
        for project_id in (202, 999999):
            with pytest.raises(HTTPException) as error:
                invoke(project_id)
            assert error.value.status_code == 403


@pytest.mark.parametrize("key,expected", [
    ("one", {101}), ("two", {202}), ("all", {101, 202}),
    ("except-two", {101}), ("no-grants", set()),
])
def test_listing_obeys_same_grants_as_detail_access(mcp_database, key, expected):
    with mcp_access(api_key=key):
        result = list_projects()
        assert {item["id"] for item in result["projects"]} == expected
        assert result["total_projects"] == len(expected)


def test_local_development_stdio_and_scope_cleanup(mcp_database):
    with mcp_access(trusted_stdio=True):
        assert list_projects()["total_projects"] == 2
    with pytest.raises(HTTPException):
        list_projects()


@pytest.mark.parametrize("environment,auth", [("production", False), ("development", True)])
def test_trusted_stdio_cannot_bypass_authentication(mcp_database, monkeypatch, environment, auth):
    monkeypatch.setattr(settings, "ORBIT_ENVIRONMENT", environment)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", auth)
    with pytest.raises(HTTPException) as error:
        with mcp_access(trusted_stdio=True):
            list_projects()
    assert error.value.status_code == 401
    with mcp_access(api_key="one"):
        assert list_projects()["total_projects"] == 1


def test_overlapping_contexts_do_not_share_principals(mcp_database):
    async def read_as(key, own_id, other_id):
        with mcp_access(api_key=key):
            await asyncio.sleep(0)
            assert get_project_details(own_id)["found"]
            with pytest.raises(HTTPException):
                get_project_details(other_id)

    async def run():
        await asyncio.gather(read_as("one", 101, 202), read_as("two", 202, 101))

    asyncio.run(run())


def test_architecture_default_returns_only_approved(mcp_database):
    with mcp_access(api_key="one"):
        assert get_project_architecture(101)["architecture"]["status"] == "approved"
        assert not get_project_architecture(101, version=2)["found"]
        assert get_project_architecture(101, include_drafts=True)["architecture"]["status"] == "rejected"


def test_all_remote_server_entrypoints_are_disabled(mcp_database):
    from app.mcp.server import mcp
    for transport in ("sse", "streamable-http"):
        with pytest.raises(RuntimeError, match="disabled"):
            mcp.run(transport=transport)
    for factory in (mcp.sse_app, mcp.streamable_http_app):
        with pytest.raises(RuntimeError, match="disabled"):
            factory()
    for runner in (mcp.run_sse_async, mcp.run_streamable_http_async):
        with pytest.raises(RuntimeError, match="disabled"):
            asyncio.run(runner())


def test_stdio_entrypoint_uses_configured_key(mcp_database, monkeypatch):
    from app.mcp.server import mcp
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_MCP_API_KEY", "one")

    async def read_inside_server():
        assert list_projects()["total_projects"] == 1

    with patch("mcp.server.mcpserver.MCPServer.run_stdio_async", new=AsyncMock(side_effect=read_inside_server)) as runner:
        asyncio.run(mcp.run_stdio_async())
        runner.assert_awaited_once()
    with pytest.raises(HTTPException):
        list_projects()


def test_stdio_entrypoint_rejects_missing_key_when_auth_enabled(mcp_database, monkeypatch):
    from app.mcp.server import mcp
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    with patch("mcp.server.mcpserver.MCPServer.run_stdio_async", new=AsyncMock()) as runner:
        with pytest.raises(HTTPException):
            asyncio.run(mcp.run_stdio_async())
        runner.assert_not_awaited()
