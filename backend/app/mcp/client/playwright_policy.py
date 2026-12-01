"""Project-scoped, allow-listed policy for ORBIT's Playwright MCP profile.

This policy intentionally supports trusted disposable local applications only.
Playwright's origin options are defense in depth and are not a network sandbox.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from urllib.parse import urlsplit
from typing import Any

from fastapi import HTTPException

from app.core.config import settings
from app.models.mcp_server import MCPServerRegistration
from app.services.workspace import workspace_path

PLAYWRIGHT_MCP_SERVER_NAME = "ORBIT Playwright Testing"
PLAYWRIGHT_MCP_VERSION = "0.0.83"
PLAYWRIGHT_ALLOWED_TOOLS = frozenset({
    "browser_navigate",
    "browser_snapshot",
    "browser_click",
    "browser_type",
    "browser_fill_form",
    "browser_press_key",
    "browser_select_option",
    "browser_console_messages",
    "browser_take_screenshot",
    "browser_tabs",
    "browser_close",
    "browser_wait_for",
})
PLAYWRIGHT_BLOCKED_ORIGINS = (
    "http://169.254.169.254;https://169.254.169.254;"
    "http://metadata.google.internal;http://100.100.100.200"
)


def _origins_for(project_id: int) -> list[str]:
    try:
        configured = json.loads(settings.ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON)
    except (TypeError, ValueError):
        raise HTTPException(503, "Playwright test origins are not valid JSON") from None
    if not isinstance(configured, dict):
        raise HTTPException(503, "Playwright test origins must be a project map")
    values = configured.get(str(project_id), [])
    if not isinstance(values, list) or not values:
        raise HTTPException(409, "No approved Playwright test origin is configured for this project")
    origins = []
    for value in values:
        if not isinstance(value, str) or len(value) > 512:
            raise HTTPException(503, "Playwright test origin configuration is invalid")
        parsed = urlsplit(value)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
            or parsed.port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise HTTPException(503, "Only exact loopback HTTP origins with explicit ports are permitted")
        origins.append(f"http://{parsed.netloc.lower()}")
    return sorted(set(origins))


def playwright_server_configuration(project_id: int) -> dict[str, Any]:
    """Return a fixed executable and arguments; callers cannot choose commands."""
    package_root = Path(__file__).resolve().parents[3] / "mcp-tools" / "playwright"
    cli = package_root / "node_modules" / "@playwright" / "mcp" / "cli.js"
    try:
        installed_version = json.loads(cli.with_name("package.json").read_text(encoding="utf-8"))["version"]
    except (OSError, KeyError, TypeError, ValueError):
        raise HTTPException(503, "Pinned Playwright MCP runtime is not installed") from None
    if installed_version != PLAYWRIGHT_MCP_VERSION:
        raise HTTPException(503, "Installed Playwright MCP version does not match ORBIT's pinned version")
    node = shutil.which("node")
    if not node or not cli.is_file():
        raise HTTPException(503, "Pinned Playwright MCP runtime is not installed")
    try:
        browser_manifest = json.loads(
            (package_root / "node_modules" / "playwright-core" / "browsers.json").read_text(encoding="utf-8")
        )
        revision = next(item["revision"] for item in browser_manifest["browsers"] if item["name"] == "webkit")
    except (OSError, KeyError, StopIteration, TypeError, ValueError):
        raise HTTPException(503, "Pinned Playwright WebKit runtime is not installed") from None
    browser_directory = package_root / "browsers" / f"webkit-{revision}"
    browser_binary = browser_directory / ("Playwright.exe" if os.name == "nt" else "pw_run.sh")
    if not browser_binary.is_file():
        raise HTTPException(503, "Pinned Playwright WebKit browser is not installed")
    origins = _origins_for(project_id)
    workspace = workspace_path(project_id)
    artifact_directory = workspace / ".playwright-artifacts"
    if artifact_directory.is_symlink():
        raise HTTPException(422, "Playwright artifact directory cannot be a symbolic link")
    artifact_directory = artifact_directory.resolve()
    if artifact_directory.parent != workspace.resolve():
        raise HTTPException(422, "Playwright artifact directory must remain inside the project workspace")
    return {
        "name": PLAYWRIGHT_MCP_SERVER_NAME,
        "transport": "stdio",
        "command": str(Path(node).resolve()),
        "arguments": [
            str(cli.resolve()),
            "--browser",
            "webkit",
            "--headless",
            "--isolated",
            "--block-service-workers",
            "--allowed-origins",
            ";".join(origins),
            "--blocked-origins",
            PLAYWRIGHT_BLOCKED_ORIGINS,
            "--timeout-action",
            "5000",
            "--timeout-navigation",
            "10000",
            "--console-level",
            "error",
            "--output-dir",
            str(artifact_directory),
        ],
        "endpoint": None,
        "credential_reference": None,
    }


def is_playwright_mcp_candidate(server: MCPServerRegistration) -> bool:
    command_text = " ".join([(server.command if server.command is not None else ""), *(server.arguments if server.arguments is not None else [])]).casefold()
    return "@playwright/mcp" in command_text or "playwright-mcp" in command_text or (
        server.name.casefold() == PLAYWRIGHT_MCP_SERVER_NAME.casefold()
    )


def is_canonical_playwright_server(server: MCPServerRegistration, project_id: int) -> bool:
    try:
        expected = playwright_server_configuration(project_id)
    except HTTPException:
        return False
    return (
        server.project_id == project_id
        and server.name == expected["name"]
        and server.transport == expected["transport"]
        and str(Path(server.command if server.command is not None else "").resolve()) == expected["command"]
        and list(server.arguments if server.arguments is not None else []) == expected["arguments"]
        and server.endpoint is None
        and server.credential_reference is None
    )


def prepare_playwright_tool_arguments(
    server: MCPServerRegistration,
    project_id: int,
    tool_name: str,
    arguments: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    """Fail-closed tool and URL policy; unknown tools never execute."""
    if not is_canonical_playwright_server(server, project_id):
        return "Playwright MCP registration does not match the approved project profile", None
    if tool_name not in PLAYWRIGHT_ALLOWED_TOOLS:
        return f"Playwright tool '{tool_name}' is not permitted by ORBIT", None
    if not isinstance(arguments, dict):
        return "Playwright tool arguments must be an object", None
    try:
        origins = set(_origins_for(project_id))
    except HTTPException:
        return "No approved Playwright test origin is configured for this project", None
    safe = dict(arguments)
    if tool_name == "browser_navigate":
        target = safe.get("url")
        if not isinstance(target, str) or len(target) > 2048:
            return "Playwright navigation requires a bounded URL", None
        parsed = urlsplit(target)
        origin = f"{parsed.scheme}://{parsed.netloc.lower()}" if parsed.netloc else ""
        if (
            origin not in origins
            or parsed.username is not None
            or parsed.password is not None
            or parsed.scheme != "http"
        ):
            return "Playwright navigation is restricted to the project's approved local test origin", None
    if any("path" in str(key).casefold() or "file" in str(key).casefold() for key in safe):
        return "File and path arguments are not permitted for Playwright tools", None
    for value in safe.values():
        if isinstance(value, str) and (value.casefold().startswith("file:") or len(value) > 10000):
            return "Playwright tool argument is outside the allowed input limits", None
    return None, safe
