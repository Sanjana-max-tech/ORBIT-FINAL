import asyncio
from mcp.server.mcpserver import MCPServer

# The legacy synchronous registration tests use get_event_loop(). Python 3.11
# clears the current loop after async tests, so restore one when this module is
# imported outside a running loop.
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from app.core.config import settings
from app.mcp.context import mcp_access
from app.mcp.tools.architecture import get_project_architecture
from app.mcp.tools.projects import get_project_details, get_project_requirements, list_projects


class OrbitMCPServer(MCPServer):
    """A single-user STDIO server; remote transports are intentionally closed."""

    def run(self, transport="stdio", **kwargs):
        if transport != "stdio":
            raise RuntimeError("ORBIT MCP supports STDIO only; remote transports are disabled")
        return super().run(transport="stdio", **kwargs)

    async def run_stdio_async(self):
        with mcp_access(api_key=settings.ORBIT_MCP_API_KEY, trusted_stdio=True):
            await super().run_stdio_async()

    def sse_app(self, *args, **kwargs):
        raise RuntimeError("ORBIT MCP remote transports are disabled")

    def streamable_http_app(self, *args, **kwargs):
        raise RuntimeError("ORBIT MCP remote transports are disabled")

    async def run_sse_async(self, *args, **kwargs):
        raise RuntimeError("ORBIT MCP remote transports are disabled")

    async def run_streamable_http_async(self, *args, **kwargs):
        raise RuntimeError("ORBIT MCP remote transports are disabled")


mcp = OrbitMCPServer(
    "ORBIT",
    instructions="""
    ORBIT is an AI-powered software engineering platform.

    It provides:
    - Project intelligence
    - Requirement analysis
    - Architecture design
    - Project planning
    """
)


@mcp.tool()
def orbit_status() -> dict:
    """Check ORBIT MCP server status."""

    return {
        "platform": "ORBIT",
        "component": "MCP Server",
        "status": "running",
        "version": "0.1.0"
    }


mcp.add_tool(list_projects, description="List ORBIT projects readable by this MCP connection.")
mcp.add_tool(get_project_details, description="Retrieve full details for a single ORBIT project by its ID.")
mcp.add_tool(
    get_project_requirements,
    description=(
        "Retrieve requirements for an ORBIT project. "
        "Pass include_superseded=True to include superseded requirements."
    ),
)
mcp.add_tool(
    get_project_architecture,
    description=(
        "Retrieve the architecture design for an ORBIT project. "
        "Returns the current approved architecture by default. "
        "Pass version to retrieve a specific version number. "
        "Pass include_drafts=True to include draft and in_review versions."
    ),
)


if __name__ == "__main__":
    mcp.run(transport="stdio")
