"""Authorization logic and API-key checking for ORBIT.

This module helps verify who is making an API or MCP request and checks
if they have the right permission (reader, analyst, editor, approver, admin)
to view or modify a project.
"""
import json
from hmac import compare_digest
from fastapi import HTTPException
from sqlalchemy import false
from app.core.config import settings

# Maps each user role to the set of allowed permissions
ROLE_PERMISSIONS = {
    "reader": {"read"},
    "analyst": {"read", "analyze"},
    "editor": {"read", "analyze", "write"},
    "approver": {"read", "analyze", "write", "approve"},
    "admin": {"read", "analyze", "write", "approve", "manage"},
}


def configured_principals() -> dict:
    """Load the configured API keys and their assigned roles from configuration."""
    principals_data = json.loads(settings.ORBIT_API_KEYS_JSON)
    if not isinstance(principals_data, dict):
        raise ValueError("ORBIT_API_KEYS_JSON must be a valid JSON object")
    return principals_data


def authenticate_api_key(provided_key: str | None) -> dict | None:
    """Authenticate an incoming API key using constant-time comparison.
    
    Returns the user/principal information dictionary if valid, or None.
    """
    if not isinstance(provided_key, str) or not provided_key:
        return None

    # Compare against all known configured API keys safely
    for configured_key, principal in configured_principals().items():
        if compare_digest(configured_key.encode("utf-8"), provided_key.encode("utf-8")):
            if isinstance(principal, dict):
                return principal
            else:
                return None
    return None


def permissions_for(principal: dict | None, project_id) -> set[str]:
    """Calculate the set of allowed actions for a principal on a specific project."""
    if not isinstance(principal, dict):
        return set()

    projects_map = principal.get("projects", {})
    if not isinstance(projects_map, dict):
        return set()

    # Look for exact project ID match first; fall back to wildcard '*' if present
    project_key = str(project_id)
    roles_list = projects_map.get(project_key, projects_map.get("*", []))
    if not isinstance(roles_list, list):
        return set()

    # Collect all actions allowed by the assigned roles
    allowed_permissions = set()
    for role_name in roles_list:
        if isinstance(role_name, str):
            permissions_for_role = ROLE_PERMISSIONS.get(role_name, set())
            allowed_permissions.update(permissions_for_role)

    return allowed_permissions


def has_permission(principal: dict | None, project_id, required_permission: str) -> bool:
    """Check if the principal has a specific permission or has full admin management."""
    allowed_permissions = permissions_for(principal, project_id)
    if required_permission in allowed_permissions or "manage" in allowed_permissions:
        return True
    return False


def require_permission(principal: dict | None, project_id, required_permission: str) -> None:
    """Enforce permission, raising HTTP 401 or HTTP 403 if unauthorized."""
    if principal is None:
        raise HTTPException(
            status_code=401,
            detail="A valid ORBIT API key is required"
        )
    if not has_permission(principal, project_id, required_permission):
        raise HTTPException(
            status_code=403,
            detail="The API key lacks permission for this action"
        )


def filter_projects(query, principal: dict | None):
    """Filter project queries in SQL based on the authenticated principal's grants."""
    from app.models import Project

    if not isinstance(principal, dict):
        return query.filter(false())

    projects_map = principal.get("projects", {})
    if not isinstance(projects_map, dict):
        return query.filter(false())

    # Collect project IDs explicitly mentioned in grants
    explicit_project_ids = set()
    for key in projects_map:
        if isinstance(key, str) and key.isascii() and key.isdecimal():
            if len(key) <= 10 and str(int(key)) == key and 0 < int(key) <= 2147483647:
                explicit_project_ids.add(int(key))

    # If principal has wildcard access, exclude only explicitly denied projects
    if has_permission(principal, "*", "read"):
        denied_project_ids = []
        for project_id in explicit_project_ids:
            if not has_permission(principal, project_id, "read"):
                denied_project_ids.append(project_id)
        if denied_project_ids:
            return query.filter(Project.id.notin_(denied_project_ids))
        return query

    # Otherwise, include only explicitly granted projects
    allowed_project_ids = []
    for project_id in explicit_project_ids:
        if has_permission(principal, project_id, "read"):
            allowed_project_ids.append(project_id)

    if allowed_project_ids:
        return query.filter(Project.id.in_(allowed_project_ids))
    return query.filter(false())

