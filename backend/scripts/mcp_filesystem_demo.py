"""Read the trusted MCP fixture file through the local Filesystem MCP server.

Run from any working directory with the backend app virtualenv active:
    python -u backend/scripts/mcp_filesystem_demo.py

The server is intentionally restricted to ``mcp-test-workspace`` and npm is
offline-only so this smoke test cannot fetch an unreviewed package at runtime.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

TIMEOUT_SECONDS = 45
PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = PROJECT_ROOT / "mcp-test-workspace"
TEST_FILE = WORKSPACE / "hello.txt"


async def main() -> int:
    if not WORKSPACE.is_dir():
        print(f"Filesystem MCP test workspace not found: {WORKSPACE}", file=sys.stderr)
        return 2

    workspace = WORKSPACE.resolve(strict=True)
    try:
        test_file = TEST_FILE.resolve(strict=True)
        test_file.relative_to(workspace)
    except (OSError, ValueError):
        print("Filesystem MCP fixture file is missing or outside its configured workspace.", file=sys.stderr)
        return 2
    if not test_file.is_file():
        print("Filesystem MCP fixture is not a regular file.", file=sys.stderr)
        return 2

    try:
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client
    except ImportError:
        print(
            "The Python MCP SDK is unavailable. Run this script with the backend app virtualenv.",
            file=sys.stderr,
        )
        return 6

    print("Starting Filesystem MCP server...", flush=True)
    # npx.cmd is fixed here, never supplied from a request or user configuration.
    # --offline prevents package downloads during execution.
    parameters = StdioServerParameters(
        command="npx.cmd",
        args=["--offline", "--yes", "@modelcontextprotocol/server-filesystem@2.3.0", str(workspace)],
    )

    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with stdio_client(parameters) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    print("MCP connection successful!\n", flush=True)

                    result = await session.list_tools()
                    tools = result.tools
                    print("Available tools:")
                    for tool in tools:
                        print(f"- {tool.name}")

                    read_tool = next(
                        (tool for tool in tools if tool.name == "read_text_file"),
                        None,
                    )
                    if read_tool is None:
                        print("Filesystem MCP server does not expose read_text_file.", file=sys.stderr)
                        return 3

                    invocation = await session.call_tool(
                        read_tool.name,
                        {"path": str(test_file)},
                    )
                    if invocation.is_error:
                        print("Filesystem MCP read_text_file invocation returned an error.", file=sys.stderr)
                        return 4

                    contents = [
                        item.text
                        for item in invocation.content
                        if getattr(item, "type", None) == "text"
                    ]
                    if not contents:
                        print("Filesystem MCP read_text_file returned no text content.", file=sys.stderr)
                        return 4

                    print("\nFile content:")
                    print("\n".join(contents))
                    return 0

    except TimeoutError:
        print(f"Filesystem MCP operation timed out after {TIMEOUT_SECONDS} seconds.", file=sys.stderr)
        return 5
    except FileNotFoundError:
        print("Could not start npx.cmd. Install Node.js/npm and ensure npx.cmd is on PATH.", file=sys.stderr)
        return 6
    except Exception as exc:
        # Do not print arbitrary subprocess/protocol exception data, which can
        # include environment or command details.
        print(f"Filesystem MCP connection or invocation failed ({type(exc).__name__}).", file=sys.stderr)
        return 7


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
