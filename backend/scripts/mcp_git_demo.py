"""Read status, diffs, and history from the disposable Git MCP fixture."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path

TIMEOUT_SECONDS = 45
PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = PROJECT_ROOT / "mcp-git-test"


def validate_repository() -> Path:
    if not REPOSITORY.is_dir():
        raise ValueError(f"Test repository not found: {REPOSITORY}")

    repository = REPOSITORY.resolve(strict=True)
    if not (repository / ".git").exists():
        raise ValueError("The configured Git MCP fixture is not a Git repository.")

    result = subprocess.run(
        ["git", "-C", str(repository), "rev-parse", "--show-toplevel"],
        check=True,
        capture_output=True,
        text=True,
        timeout=5,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
    )
    top_level = Path(result.stdout.strip()).resolve(strict=True)
    if top_level != repository:
        raise ValueError("The Git MCP fixture path must be the repository root.")
    return repository


async def _read_tool(session, tools_by_name: dict, name: str, repo_path: str) -> str:
    if name not in tools_by_name:
        raise RuntimeError(f"The installed Git MCP server does not provide {name}.")
    result = await session.call_tool(name, {"repo_path": repo_path})
    if result.is_error:
        raise RuntimeError(f"Git MCP tool {name} returned an error.")
    return "\n".join(
        item.text
        for item in result.content
        if getattr(item, "type", None) == "text"
    )


async def main() -> int:
    try:
        repository = validate_repository()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Git MCP repository validation failed: {exc}", file=sys.stderr)
        return 2

    try:
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client
    except ImportError:
        print("The Python MCP SDK is unavailable in this environment.", file=sys.stderr)
        return 3

    print("Starting Git MCP server...\n", flush=True)
    server_env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server_git", "--repository", str(repository)],
        env=server_env,
    )

    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with stdio_client(parameters) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    print("Git MCP connection successful.\n", flush=True)

                    discovery = await session.list_tools()
                    tools_by_name = {tool.name: tool for tool in discovery.tools}
                    print("Discovered tools:")
                    for tool in discovery.tools:
                        print(f"- {tool.name}")

                    repo_path = str(repository)
                    status = await _read_tool(session, tools_by_name, "git_status", repo_path)
                    unstaged = await _read_tool(session, tools_by_name, "git_diff_unstaged", repo_path)
                    staged = await _read_tool(session, tools_by_name, "git_diff_staged", repo_path)
                    history = await _read_tool(session, tools_by_name, "git_log", repo_path)

                    print("\nRepository status:")
                    print(status or "Clean working tree.")
                    print("\nUnstaged diff:")
                    print(unstaged or "No unstaged changes.")
                    print("\nStaged diff:")
                    print(staged or "No staged changes.")
                    print("\nRecent commits:")
                    print(history or "No commits found.")
        return 0
    except TimeoutError:
        print(f"Git MCP operation timed out after {TIMEOUT_SECONDS} seconds.", file=sys.stderr)
        return 4
    except Exception as exc:
        print(f"Git MCP connection or tool execution failed ({type(exc).__name__}).", file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
