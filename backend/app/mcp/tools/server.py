"""Compatibility entry point for the canonical, authorized STDIO server."""
from app.mcp.server import mcp, orbit_status


if __name__ == "__main__":
    mcp.run(transport="stdio")
