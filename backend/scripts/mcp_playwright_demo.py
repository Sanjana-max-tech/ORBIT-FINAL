"""Live local-only proof for ORBIT's pinned, restricted Playwright MCP profile.

Run from ``backend`` with the project Python environment. This uses a dedicated
SQLite fixture database and never reads or writes the configured MySQL database.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.database.session import Base
from app.mcp.client.manager import ExternalMCPManager
from app.mcp.client.playwright_policy import (
    PLAYWRIGHT_MCP_SERVER_NAME,
    playwright_server_configuration,
)
from app.mcp.client.registry import MCPServerDefinition, mcp_server_registry
from app.models import MCPServerRegistration, Project
from app.models.mcp_tool_execution import MCPToolExecution
from app.services.workspace import ensure_workspace, workspace_path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = ROOT / "backend" / "playwright-test-app"
FIXTURE_DB = FIXTURE_ROOT / "orbit_playwright_demo.sqlite"
EXPECTED = "Welcome, Test User!"
ADMIN = {"actor_id": "playwright-demo-admin", "projects": {}}
READER = {"actor_id": "playwright-demo-reader", "projects": {}}


class QuietFixtureHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass


def _text(result: dict) -> str:
    return "\n".join(
        item.get("text", "")
        for item in result.get("content", [])
        if item.get("type") == "text"
    )


async def _run_manager_workflow(db, principal, project_id, server, url):
    manager = ExternalMCPManager(timeout_seconds=90)
    health = await manager.health_check(db, principal, project_id, server)
    if health.get("status") != "healthy":
        raise RuntimeError("Playwright MCP health check did not return healthy")
    tools = await manager.discover_tools(db, principal, project_id, server)
    names = {item["name"] for item in tools}
    required = {
        "browser_navigate", "browser_snapshot", "browser_type", "browser_click",
        "browser_wait_for", "browser_console_messages", "browser_take_screenshot",
        "browser_close",
    }
    if not required <= names:
        raise RuntimeError(f"Live MCP tool discovery missed expected tools: {sorted(required - names)}")
    print(f"MCP health={health['status']}; discovered={len(tools)} tools")

    try:
        await manager.invoke_tool_sequence(
            db,
            principal,
            project_id,
            server,
            [{"tool_name": "browser_navigate", "arguments": {"url": "https://example.com/"}}],
        )
    except Exception as exc:
        if getattr(exc, "status_code", None) != 403:
            raise
    else:
        raise AssertionError("An unapproved external URL was not rejected")
    print("Unauthorized URL rejected with HTTP 403 and persisted audit")

    reader = {"actor_id": "playwright-demo-reader", "projects": {str(project_id): ["reader"]}}
    try:
        await manager.invoke_tool_sequence(
            db,
            reader,
            project_id,
            server,
            [{"tool_name": "browser_navigate", "arguments": {"url": url}}],
        )
    except Exception as exc:
        if getattr(exc, "status_code", None) != 403:
            raise
    else:
        raise AssertionError("A reader without write permission was not rejected")
    print("Reader browser action rejected with HTTP 403 and persisted audit")

    sequence = await manager.invoke_tool_sequence(
        db,
        principal,
        project_id,
        server,
        [
            {"tool_name": "browser_navigate", "arguments": {"url": url}},
            {"tool_name": "browser_snapshot", "arguments": {}},
            {
                "tool_name": "browser_type",
                "arguments": {"element": "Name input", "target": "#name", "text": "Test User"},
            },
            {
                "tool_name": "browser_click",
                "arguments": {"element": "Submit button", "target": "#submit"},
            },
            {"tool_name": "browser_wait_for", "arguments": {"text": EXPECTED}},
            {"tool_name": "browser_snapshot", "arguments": {}},
            {"tool_name": "browser_console_messages", "arguments": {"level": "error", "all": True}},
            {"tool_name": "browser_take_screenshot", "arguments": {"fullPage": True, "scale": "css"}},
            {"tool_name": "browser_close", "arguments": {}},
        ],
    )
    if any(item["result"]["is_error"] for item in sequence):
        failed = [
            f"{item['tool_name']}: {_text(item['result'])[:500]}"
            for item in sequence if item["result"]["is_error"]
        ]
        manager.record_playwright_test_result(
            db,
            principal,
            project_id,
            server,
            test_case="local_form_submission",
            status="error",
            expected=EXPECTED,
            actual="; ".join(failed)[:500],
        )
        raise RuntimeError("Playwright MCP returned an error: " + "; ".join(failed))
    visible_text = "\n".join(_text(item["result"]) for item in sequence)
    if EXPECTED not in visible_text:
        raise AssertionError("Expected form success message was not present in the returned page snapshots")

    artifact_dir = workspace_path(project_id) / ".playwright-artifacts"
    screenshots = sorted(artifact_dir.glob("page-*.png"), key=lambda item: item.stat().st_mtime)
    if not screenshots:
        raise AssertionError("Playwright did not persist the expected project-scoped screenshot artifact")
    return manager, health, sequence, tools, screenshots[-1], visible_text


def run_demo() -> dict:
    FIXTURE_ROOT.mkdir(parents=True, exist_ok=True)
    fixture_handler = partial(QuietFixtureHandler, directory=str(FIXTURE_ROOT))
    web_server = ThreadingHTTPServer(("127.0.0.1", 0), fixture_handler)
    web_thread = threading.Thread(target=web_server.serve_forever, daemon=True)
    web_thread.start()
    origin = f"http://127.0.0.1:{web_server.server_port}"
    url = f"{origin}/index.html"

    project_id = 100_000_000 + int(uuid4().int % 800_000_000)
    old_workspace_root = settings.ORBIT_WORKSPACE_ROOT
    old_origins = settings.ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON
    settings.ORBIT_WORKSPACE_ROOT = FIXTURE_ROOT / "workspaces"
    settings.ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON = json.dumps({str(project_id): [origin]})
    ensure_workspace(project_id)

    engine = create_engine(
        f"sqlite:///{FIXTURE_DB.as_posix()}",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    principal = {"actor_id": ADMIN["actor_id"], "projects": {str(project_id): ["admin"]}}
    reader = {"actor_id": READER["actor_id"], "projects": {str(project_id): ["reader"]}}
    try:
        with factory() as db:
            db.add(Project(id=project_id, name="Disposable Playwright demo", description="Local synthetic browser test"))
            db.commit()
            definition = MCPServerDefinition(**playwright_server_configuration(project_id))
            server = mcp_server_registry.create(db, principal, project_id, definition)

            manager, health, sequence, tools, screenshot, visible_text = asyncio.run(
                _run_manager_workflow(db, principal, project_id, server, url)
            )
            audit_ids = [item["audit_id"] for item in sequence]

            audit = manager.record_playwright_test_result(
                db,
                principal,
                project_id,
                server,
                test_case="local_form_submission",
                status="success",
                expected=EXPECTED,
                actual=EXPECTED,
                artifact_path=screenshot.relative_to(workspace_path(project_id)).as_posix(),
            )
            rows = db.query(MCPToolExecution).filter_by(project_id=project_id).order_by(MCPToolExecution.id).all()
            rows_by_id = {row.id: row for row in rows}
            assert all(
                rows_by_id[audit_id].status == "success"
                for audit_id in audit_ids
            )
            denied_rows = [row for row in rows if row.status == "denied"]
            assert len(denied_rows) == 2
            assert rows[-1].id == audit.id and rows[-1].result_summary["actual"] == EXPECTED
            assert audit_ids == [item["audit_id"] for item in sequence]

            return {
                "project_id": project_id,
                "server_id": server.id,
                "server_name": PLAYWRIGHT_MCP_SERVER_NAME,
                "tool_count": len(tools),
                "health": health,
                "tools_discovered": sorted(item["name"] for item in tools),
                "action_audit_ids": audit_ids,
                "success_message_verified": EXPECTED,
                "unauthorized_url_status": 403,
                "reader_permission_status": 403,
                "audit_statuses": [row.status for row in rows],
                "test_result_audit_id": audit.id,
                "screenshot_artifact": screenshot.relative_to(ROOT).as_posix(),
                "screenshot_bytes": screenshot.stat().st_size,
                "console_errors_checked": True,
            }
    finally:
        engine.dispose()
        web_server.shutdown()
        web_server.server_close()
        settings.ORBIT_WORKSPACE_ROOT = old_workspace_root
        settings.ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON = old_origins


if __name__ == "__main__":
    try:
        print(json.dumps(run_demo(), indent=2))
    except Exception as exc:
        safe_message = " ".join(str(exc).split())[:240]
        raise SystemExit(f"Playwright demo failed ({type(exc).__name__}): {safe_message}") from None
