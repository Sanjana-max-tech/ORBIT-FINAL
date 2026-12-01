import asyncio
import sys
from app.models.mcp_server import MCPServerRegistration
from app.mcp.client.manager import external_mcp_manager

FIXTURE_SERVER = (
    "from mcp.server.mcpserver import MCPServer\n"
    "m=MCPServer('fixture')\n"
    "@m.tool()\n"
    "def echo(value: str): return {'echo': value}\n"
    "m.run()\n"
)

server = MCPServerRegistration(
    id=1,
    project_id=1,
    name="fixture",
    transport="stdio",
    command=sys.executable,
    arguments=["-u", "-c", FIXTURE_SERVER],
    enabled=True
)

async def main():
    print("Starting session...")
    async with external_mcp_manager._session(server) as session:
        print("Session initialized, listing tools...")
        tools = await session.list_tools()
        print("Discovered tools:", [t.name for t in tools.tools])
        result = await session.call_tool("echo", {"value": "orbit_test"})
        print("Tool invocation result:", result)

if __name__ == "__main__":
    asyncio.run(main())
