"""Explicit MCP access scopes, independent of FastAPI request middleware.

Tool calls without a scope fail closed. The trusted scope is reserved for a
single-user development STDIO process; all authenticated scopes use the same
configured API keys and project permissions as the HTTP API.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import HTTPException

from app.core.authorization import authenticate_api_key, filter_projects, require_permission
from app.core.config import settings


@dataclass(frozen=True)
class _Access:
    principal: dict | None = None
    trusted_stdio: bool = False


_access: ContextVar[_Access | None] = ContextVar("orbit_mcp_access", default=None)


def _local_trust_allowed() -> bool:
    return settings.ORBIT_ENVIRONMENT == "development" and not settings.ORBIT_AUTH_REQUIRED


@contextmanager
def mcp_access(*, api_key: str | None = None, trusted_stdio: bool = False):
    """Establish a scope from credentials, never from caller-provided claims."""
    if api_key is not None:
        principal = authenticate_api_key(api_key)
        if principal is None:
            raise HTTPException(status_code=401, detail="A valid ORBIT API key is required")
        access = _Access(principal=principal)
    elif trusted_stdio and _local_trust_allowed():
        access = _Access(trusted_stdio=True)
    else:
        raise HTTPException(status_code=401, detail="Authenticated MCP access is required")
    token = _access.set(access)
    try:
        yield
    finally:
        _access.reset(token)


def _current_access() -> _Access:
    access = _access.get()
    if access is None or (access.trusted_stdio and not _local_trust_allowed()):
        raise HTTPException(status_code=401, detail="Authenticated MCP access is required")
    return access


def authorize_mcp_project(project_id: int) -> None:
    access = _current_access()
    if not access.trusted_stdio:
        require_permission(access.principal, project_id, "read")


def authorize_mcp_listing() -> None:
    _current_access()


def filter_mcp_projects(query):
    access = _current_access()
    return query if access.trusted_stdio else filter_projects(query, access.principal)
