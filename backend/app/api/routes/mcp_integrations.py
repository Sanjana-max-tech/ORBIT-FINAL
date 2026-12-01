from typing import Any, Literal
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.core.authorization import require_permission
from app.mcp.client.git_policy import GIT_MCP_SERVER_NAME, git_server_configuration, is_git_mcp_candidate
from app.mcp.client.registry import MCPServerDefinition, mcp_server_registry
from app.mcp.client.manager import external_mcp_manager
from app.mcp.client.playwright_policy import PLAYWRIGHT_MCP_SERVER_NAME, playwright_server_configuration

router = APIRouter(prefix="/projects/{project_id}/mcp-servers", tags=["MCP Integrations"])
class ServerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    transport: Literal["stdio", "streamable_http"]
    kind: Literal["external", "git_read_only", "playwright_testing"] = "external"
    command: str | None = Field(default=None, max_length=500)
    arguments: list[str] = Field(default_factory=list)
    endpoint: str | None = Field(default=None, max_length=2048)
    credential_reference: str | None = Field(default=None, max_length=255)
class ToolCall(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)
    credential: str | None = Field(default=None, exclude=True)


class ServerEnabledUpdate(BaseModel):
    """Administrative lifecycle control; registry records never contain secrets."""
    enabled: bool
def _principal(request):
    value = getattr(request.state, "orbit_principal", None)
    if not isinstance(value, dict):
        raise HTTPException(401, "A valid ORBIT API key is required")
    return value
def _out(row):
    return {"id":row.id,"project_id":row.project_id,"name":row.name,"transport":row.transport,"command":row.command,"arguments":row.arguments or [],"endpoint":row.endpoint,"credential_reference":row.credential_reference,"enabled":row.enabled}
@router.get("")
def list_servers(project_id:int, request:Request, db:Session=Depends(get_db)):
    return [_out(row) for row in mcp_server_registry.list(db,_principal(request),project_id)]
@router.post("",status_code=status.HTTP_201_CREATED)
def create_server(project_id:int,payload:ServerCreate,request:Request,response:Response,db:Session=Depends(get_db)):
    principal = _principal(request)
    require_permission(principal, project_id, "manage")
    if payload.kind == "git_read_only":
        if (
            payload.name != GIT_MCP_SERVER_NAME
            or payload.transport != "stdio"
            or payload.command is not None
            or payload.arguments
            or payload.endpoint is not None
            or payload.credential_reference is not None
        ):
            raise HTTPException(422, "Git MCP uses ORBIT's fixed read-only executable and project repository")
        definition = MCPServerDefinition(**git_server_configuration(project_id))
    elif payload.kind == "playwright_testing":
        if (
            payload.name != PLAYWRIGHT_MCP_SERVER_NAME
            or payload.transport != "stdio"
            or payload.command is not None
            or payload.arguments
            or payload.endpoint is not None
            or payload.credential_reference is not None
        ):
            raise HTTPException(422, "Playwright MCP uses ORBIT's fixed isolated local test profile")
        definition = MCPServerDefinition(**playwright_server_configuration(project_id))
    else:
        definition = MCPServerDefinition(
            name=payload.name,
            transport=payload.transport,
            command=payload.command,
            arguments=payload.arguments,
            endpoint=payload.endpoint,
            credential_reference=payload.credential_reference,
        )
    row = mcp_server_registry.create(db, principal, project_id, definition)
    response.status_code = status.HTTP_201_CREATED if getattr(row, "_orbit_created", True) else status.HTTP_200_OK
    return _out(row)
@router.get("/{server_id}/tools")
async def discover(project_id:int,server_id:int,request:Request,db:Session=Depends(get_db)):
    row=mcp_server_registry.get(db,_principal(request),project_id,server_id)
    return await external_mcp_manager.discover_tools(db,_principal(request),project_id,row)


@router.get("/{server_id}/health")
async def health(project_id: int, server_id: int, request: Request, db: Session = Depends(get_db)):
    """Test the configured connection without invoking a remote tool."""
    principal = _principal(request)
    row = mcp_server_registry.get(db, principal, project_id, server_id)
    return await external_mcp_manager.health_check(db, principal, project_id, row)


@router.patch("/{server_id}")
def set_enabled(
    project_id: int,
    server_id: int,
    payload: ServerEnabledUpdate,
    request: Request,
    db: Session = Depends(get_db),
):
    """Enable or disable a project server; managing server lifecycle requires manage."""
    return _out(mcp_server_registry.set_enabled(
        db, _principal(request), project_id, server_id, payload.enabled,
    ))


@router.post("/{server_id}/tools/{tool_name}")
async def invoke(project_id:int,server_id:int,tool_name:str,payload:ToolCall,request:Request,db:Session=Depends(get_db)):
    principal = _principal(request)
    row = mcp_server_registry.get(db, principal, project_id, server_id, permission="read")
    if not is_git_mcp_candidate(row):
        row = mcp_server_registry.get(db, principal, project_id, server_id, permission="write")
    return await external_mcp_manager.invoke_tool(db, principal, project_id, row, tool_name, payload.arguments, credential=payload.credential)
