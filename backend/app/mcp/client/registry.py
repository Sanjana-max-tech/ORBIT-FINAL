"""Project-scoped external MCP registry. Credentials are supplied only at connection time."""
from dataclasses import dataclass, replace
from urllib.parse import urlparse

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import require_permission
from app.core.config import settings
from app.mcp.client.git_policy import GIT_MCP_SERVER_NAME, git_server_configuration
from app.mcp.client.playwright_policy import (
    PLAYWRIGHT_MCP_SERVER_NAME,
    is_playwright_mcp_candidate,
    playwright_server_configuration,
)
from app.models.mcp_server import MCPServerRegistration


@dataclass(frozen=True)
class MCPServerDefinition:
    name: str
    transport: str
    command: str | None = None
    arguments: list[str] | None = None
    endpoint: str | None = None
    credential_reference: str | None = None


def _validate_definition(definition: MCPServerDefinition) -> None:
    if definition.transport not in {"stdio", "streamable_http"}:
        raise HTTPException(422, "MCP transport must be stdio or streamable_http")
    if definition.transport == "stdio":
        if not definition.command or definition.endpoint:
            raise HTTPException(422, "STDIO MCP servers require a command and cannot use an endpoint")
    else:
        if definition.command or not definition.endpoint:
            raise HTTPException(422, "Streamable HTTP MCP servers require an endpoint")
        parsed = urlparse(definition.endpoint)
        if parsed.scheme not in {"https", "http"} or not parsed.netloc:
            raise HTTPException(422, "MCP endpoint must be an absolute HTTP URL")
        if settings.ORBIT_ENVIRONMENT == "production" and parsed.scheme != "https":
            raise HTTPException(422, "Production MCP endpoints must use HTTPS")
    if definition.arguments and any(not isinstance(value, str) for value in definition.arguments):
        raise HTTPException(422, "MCP command arguments must be strings")


class MCPServerRegistry:
    def create(self, db: Session, principal: dict, project_id: int, definition: MCPServerDefinition) -> MCPServerRegistration:
        require_permission(principal, project_id, "manage")
        clean_name = definition.name.strip()
        if not clean_name:
            raise HTTPException(422, "MCP server name cannot be empty")
        definition = replace(definition, name=clean_name)
        command_text = " ".join([definition.command or "", *(definition.arguments or [])]).casefold()
        if "mcp_server_git" in command_text or definition.name == GIT_MCP_SERVER_NAME:
            expected = git_server_configuration(project_id)
            actual = {
                "name": definition.name,
                "transport": definition.transport,
                "command": definition.command,
                "arguments": definition.arguments or [],
                "endpoint": definition.endpoint,
                "credential_reference": definition.credential_reference,
            }
            if actual != expected:
                raise HTTPException(422, "Git MCP must use ORBIT's approved read-only project configuration")
        if is_playwright_mcp_candidate(definition):
            expected = playwright_server_configuration(project_id)
            actual = {
                "name": definition.name,
                "transport": definition.transport,
                "command": definition.command,
                "arguments": definition.arguments or [],
                "endpoint": definition.endpoint,
                "credential_reference": definition.credential_reference,
            }
            if actual != expected or definition.name != PLAYWRIGHT_MCP_SERVER_NAME:
                raise HTTPException(422, "Playwright MCP must use ORBIT's fixed isolated test profile")
        _validate_definition(definition)
        existing = db.query(MCPServerRegistration).filter_by(project_id=project_id, name=clean_name).first()
        if existing:
            same_configuration = (
                existing.transport == definition.transport
                and existing.command == definition.command
                and list(existing.arguments or []) == list(definition.arguments or [])
                and existing.endpoint == definition.endpoint
                and existing.credential_reference == definition.credential_reference
            )
            if not same_configuration:
                raise HTTPException(409, "An MCP server with this name is already registered with a different configuration")
            existing._orbit_created = False
            return existing
        row = MCPServerRegistration(
            project_id=project_id, name=definition.name.strip(), transport=definition.transport,
            command=definition.command, arguments=definition.arguments or [], endpoint=definition.endpoint,
            credential_reference=definition.credential_reference, created_by=str(principal.get("actor_id") or "")[:160] or None,
        )
        db.add(row)
        try:
            db.commit()
            db.refresh(row)
            row._orbit_created = True
            return row
        except IntegrityError:
            db.rollback()
            existing = db.query(MCPServerRegistration).filter_by(project_id=project_id, name=clean_name).first()
            if existing:
                same_configuration = (
                    existing.transport == definition.transport
                    and existing.command == definition.command
                    and list(existing.arguments or []) == list(definition.arguments or [])
                    and existing.endpoint == definition.endpoint
                    and existing.credential_reference == definition.credential_reference
                )
                if same_configuration:
                    existing._orbit_created = False
                    return existing
                raise HTTPException(409, "An MCP server with this name is already registered with a different configuration")
            raise

    def list(self, db: Session, principal: dict, project_id: int) -> list[MCPServerRegistration]:
        require_permission(principal, project_id, "read")
        return db.query(MCPServerRegistration).filter_by(project_id=project_id).order_by(MCPServerRegistration.id).all()

    def get(self, db: Session, principal: dict, project_id: int, server_id: int, *, permission="read") -> MCPServerRegistration:
        require_permission(principal, project_id, permission)
        row = db.query(MCPServerRegistration).filter_by(id=server_id, project_id=project_id).first()
        if row is None:
            raise HTTPException(404, "MCP server not found")
        return row

    def set_enabled(self, db: Session, principal: dict, project_id: int, server_id: int, enabled: bool) -> MCPServerRegistration:
        row = self.get(db, principal, project_id, server_id, permission="manage")
        row.enabled = enabled
        db.commit()
        db.refresh(row)
        return row


mcp_server_registry = MCPServerRegistry()
