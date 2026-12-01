"""Explicitly approved local protocol fixture: echo text, with no I/O tools."""
from mcp.server.mcpserver import MCPServer

server = MCPServer('CampusFlow campaign echo fixture')


@server.tool()
def echo(value: str) -> dict[str, str]:
    """Return the supplied text without reading files or contacting services."""
    return {'echo': value}


if __name__ == '__main__':
    server.run()
