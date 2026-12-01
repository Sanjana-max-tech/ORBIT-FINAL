"""Controlled Streamable HTTP MCP interoperability tests.

The harness starts the installed SDK's server on loopback only. It never uses
production credentials or exposes a remote ORBIT MCP endpoint.
"""
import asyncio
import socket
import subprocess
import sys
import time

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base
from app.models.mcp_server import MCPServerRegistration
from app.models.mcp_tool_execution import MCPToolExecution
from app.models.project import Project
from app.mcp.client.manager import ExternalMCPManager


SERVER = '''
from mcp.server.mcpserver import MCPServer
import time
m=MCPServer("controlled-http")
@m.tool()
def echo(value: str): return {"echo": value}
@m.tool()
def wait(seconds: float):
    time.sleep(seconds)
    return {"waited": seconds}
m.run("streamable-http", host="127.0.0.1", port={port}, streamable_http_path="/mcp")
'''


def _port():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    value = sock.getsockname()[1]
    sock.close()
    return value


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, expire_on_commit=False)()
    session.add(Project(id=1, name="HTTP", description="controlled MCP")); session.commit()
    try: yield session
    finally: session.close(); Base.metadata.drop_all(engine); engine.dispose()


@pytest.fixture
def http_server():
    port = _port()
    process = subprocess.Popen([sys.executable, "-u", "-c", SERVER.replace("{port}", str(port))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # TCP readiness is sufficient; MCP initialization remains the client test.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.2): break
        except OSError: time.sleep(.05)
    else:
        process.terminate(); raise RuntimeError("Controlled MCP HTTP server did not start")
    try: yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        try: process.wait(timeout=5)
        except subprocess.TimeoutExpired: process.kill()


def _server(db, endpoint):
    row=MCPServerRegistration(project_id=1,name="controlled",transport="streamable_http",endpoint=endpoint,arguments=[],enabled=True)
    db.add(row);db.commit();return row


ADMIN={"actor_id":"admin","projects":{"1":["admin"]}}
READER={"actor_id":"reader","projects":{"1":["reader"]}}


def test_streamable_http_initialize_discover_invoke_health_and_audit(db, http_server):
    # First protocol initialization can include a cold Python/SDK server start on
    # Windows CI; retain a finite bound while allowing the local handshake to finish.
    manager=ExternalMCPManager(timeout_seconds=15); server=_server(db,http_server)
    health=asyncio.run(manager.health_check(db,READER,1,server))
    assert health["status"]=="healthy" and health["tool_count"]==2
    tools=asyncio.run(manager.discover_tools(db,READER,1,server))
    assert {item["name"] for item in tools}=={"echo","wait"}
    result=asyncio.run(manager.invoke_tool(db,ADMIN,1,server,"echo",{"value":"orbit"}))
    assert result["is_error"] is False and "orbit" in result["content"][0]["text"]
    audit=db.query(MCPToolExecution).one()
    assert audit.status=="success" and audit.input_summary=={"value":"str"}


def test_streamable_http_timeout_disconnect_and_authorization(db, http_server):
    server=_server(db,http_server)
    with pytest.raises(HTTPException) as denied:
        asyncio.run(ExternalMCPManager().invoke_tool(db,READER,1,server,"echo",{"value":"x"}))
    assert denied.value.status_code==403
    with pytest.raises(HTTPException) as timed:
        asyncio.run(ExternalMCPManager(timeout_seconds=.05).invoke_tool(db,ADMIN,1,server,"wait",{"seconds":.3}))
    assert timed.value.status_code==504
    assert db.query(MCPToolExecution).order_by(MCPToolExecution.id.desc()).first().status=="timeout"
    server.endpoint="http://127.0.0.1:1/mcp";db.commit()
    with pytest.raises(HTTPException) as disconnected:
        asyncio.run(ExternalMCPManager(timeout_seconds=.2).health_check(db,READER,1,server))
    # The SDK may block during its HTTP handshake until the manager timeout;
    # either an immediate disconnect (503) or bounded timeout (504) is safe.
    assert disconnected.value.status_code in {503,504}
