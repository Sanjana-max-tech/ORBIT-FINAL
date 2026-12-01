"""Narrow, server-specific policy for ORBIT's read-only Git MCP profile."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.models.mcp_server import MCPServerRegistration
from app.services.workspace import workspace_path

GIT_MCP_SERVER_NAME = "ORBIT Git MCP (read-only)"

# Exact tools verified against mcp-server-git 2026.11.11. Unknown tools are
# rejected even when their names sound read-only.
GIT_READ_ONLY_TOOLS = frozenset(
    {
        "git_status",
        "git_diff_unstaged",
        "git_diff_staged",
        "git_diff",
        "git_log",
        "git_show",
        "git_branch",
    }
)


def is_git_mcp_candidate(server: MCPServerRegistration) -> bool:
    command_text = " ".join(
        [(server.command if server.command is not None else ""), *(server.arguments if server.arguments is not None else [])]
    ).casefold()
    return (
        server.name == GIT_MCP_SERVER_NAME
        or "mcp_server_git" in command_text
        or Path(server.command if server.command is not None else "").name.casefold() == "mcp-server-git.exe"
    )


def project_repository(project_id: int, *, require_repository: bool = True) -> Path:
    repository = workspace_path(project_id).resolve()
    if not require_repository:
        return repository
    if not repository.is_dir():
        raise HTTPException(422, "The project workspace does not exist")
    if not (repository / ".git").exists():
        raise HTTPException(422, "The project workspace is not an initialized Git repository")

    env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_OPTIONAL_LOCKS": "0",
    }
    try:
        top_level = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        ).stdout.strip()
        git_dir = subprocess.run(
            ["git", "-C", str(repository), "rev-parse", "--absolute-git-dir"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
            env=env,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(422, "The project workspace is not a valid Git repository") from exc

    if Path(top_level).resolve() != repository:
        raise HTTPException(422, "The Git repository root must match the project workspace")
    resolved_git_dir = Path(git_dir).resolve()
    if resolved_git_dir != repository / ".git":
        raise HTTPException(422, "Git metadata must remain inside the project workspace")
    return repository


def git_server_configuration(project_id: int) -> dict[str, Any]:
    repository = project_repository(project_id)
    return {
        "name": GIT_MCP_SERVER_NAME,
        "transport": "stdio",
        "command": str(Path(sys.executable).resolve()),
        "arguments": [
            "-m",
            "mcp_server_git",
            "--repository",
            str(repository),
        ],
        "endpoint": None,
        "credential_reference": None,
    }


def is_canonical_git_server(server: MCPServerRegistration, project_id: int) -> bool:
    if server.name != GIT_MCP_SERVER_NAME or server.transport != "stdio":
        return False
    try:
        expected = git_server_configuration(project_id)
    except HTTPException:
        return False
    return (
        str(Path(server.command if server.command is not None else "").resolve()).casefold()
        == expected["command"].casefold()
        and list(server.arguments if server.arguments is not None else []) == expected["arguments"]
        and server.endpoint is None
        and server.credential_reference is None
    )


def prepare_git_tool_arguments(
    server: MCPServerRegistration,
    project_id: int,
    tool_name: str,
    arguments: dict[str, Any],
) -> tuple[str | None, dict[str, Any] | None]:
    """Return (denial reason, safe arguments) for the trusted Git profile."""
    if not is_canonical_git_server(server, project_id):
        return "Git MCP registration does not match the approved project configuration", None
    if tool_name not in GIT_READ_ONLY_TOOLS:
        return "Git MCP tool is not in the read-only allowlist", None

    expected_repository = str(project_repository(project_id).resolve())
    supplied = arguments.get("repo_path")
    if supplied is not None:
        try:
            requested = str(Path(str(supplied)).resolve(strict=True))
        except (OSError, RuntimeError):
            return "Git MCP repository path is invalid", None
        if os.path.normcase(requested) != os.path.normcase(expected_repository):
            return "Git MCP repository path is outside the authorized project workspace", None

    safe_arguments = dict(arguments)
    safe_arguments["repo_path"] = expected_repository
    return None, safe_arguments
