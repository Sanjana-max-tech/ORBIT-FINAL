"""MCP tools for inspecting project records and requirements.

These tools allow external AI models or MCP clients to:
  1. List projects accessible to the client
  2. Get details of a single project by ID
  3. Get requirements belonging to a project

Every tool checks access permissions, opens a clean database session,
validates inputs, and returns a clear dictionary result.
"""

import logging
from sqlalchemy.exc import SQLAlchemyError

from app.database.session import SessionLocal
from app.models.project import Project
from app.models.requirement import Requirement
from app.mcp.context import authorize_mcp_listing, authorize_mcp_project, filter_mcp_projects

logger = logging.getLogger(__name__)


def serialize_project_to_dict(project: Project) -> dict:
    """Convert a Project SQLAlchemy model into a clean JSON-serializable dictionary."""
    created_str = None
    if project.created_at:
        created_str = project.created_at.isoformat()

    updated_str = None
    if project.updated_at:
        updated_str = project.updated_at.isoformat()

    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "project_type": project.project_type,
        "status": project.status,
        "created_at": created_str,
        "updated_at": updated_str,
    }


def serialize_requirement_to_dict(requirement: Requirement) -> dict:
    """Convert a Requirement SQLAlchemy model into a clean JSON-serializable dictionary."""
    created_str = None
    if requirement.created_at:
        created_str = requirement.created_at.isoformat()

    updated_str = None
    if requirement.updated_at:
        updated_str = requirement.updated_at.isoformat()

    return {
        "id": requirement.id,
        "requirement_code": requirement.requirement_code,
        "requirement_kind": requirement.requirement_kind,
        "title": requirement.title,
        "description": requirement.description,
        "category": requirement.category,
        "priority": requirement.priority,
        "status": requirement.status,
        "origin": requirement.origin,
        "confidence": requirement.confidence,
        "source_text": requirement.source_text,
        "confirmation_note": requirement.confirmation_note,
        "acceptance_criteria": requirement.acceptance_criteria or [],
        "created_at": created_str,
        "updated_at": updated_str,
    }


def validate_project_id(project_id: int) -> dict | None:
    """Return an error dictionary if project_id is invalid (less than 1 or not integer)."""
    if not isinstance(project_id, int) or project_id < 1:
        return {
            "found": False,
            "project": None,
            "message": f"Invalid project_id: must be a positive integer, got {project_id!r}.",
        }
    return None


def list_projects() -> dict:
    """List projects readable by the current MCP client access scope."""
    authorize_mcp_listing()
    db = SessionLocal()

    try:
        projects_query = filter_mcp_projects(db.query(Project))
        projects_list = projects_query.all()

        formatted_projects = []
        for project in projects_list:
            created_str = None
            if project.created_at:
                created_str = project.created_at.isoformat()

            updated_str = None
            if project.updated_at:
                updated_str = project.updated_at.isoformat()

            formatted_projects.append({
                "id": project.id,
                "name": project.name,
                "project_type": project.project_type,
                "status": project.status,
                "created_at": created_str,
                "updated_at": updated_str,
            })

        return {
            "total_projects": len(formatted_projects),
            "projects": formatted_projects,
        }

    except SQLAlchemyError:
        logger.exception("Database error in list_projects")
        raise RuntimeError("Unable to retrieve projects. Please try again later.")

    finally:
        db.close()


def get_project_details(project_id: int) -> dict:
    """Retrieve full details for a single ORBIT project by its ID."""
    authorize_mcp_project(project_id)
    validation_error = validate_project_id(project_id)
    if validation_error:
        return validation_error

    db = SessionLocal()

    try:
        project = db.get(Project, project_id)

        if project is None:
            return {
                "found": False,
                "project": None,
                "message": f"Project with ID {project_id} was not found.",
            }

        return {
            "found": True,
            "project": serialize_project_to_dict(project),
        }

    except SQLAlchemyError:
        logger.exception("Database error in get_project_details")
        raise RuntimeError("Unable to retrieve project details. Please try again later.")

    finally:
        db.close()


def get_project_requirements(project_id: int, include_superseded: bool = False) -> dict:
    """Retrieve requirements for a single ORBIT project."""
    authorize_mcp_project(project_id)
    validation_error = validate_project_id(project_id)
    if validation_error:
        return validation_error

    db = SessionLocal()

    try:
        project = db.get(Project, project_id)

        if project is None:
            return {
                "found": False,
                "project_id": project_id,
                "project_name": None,
                "total_requirements": 0,
                "requirements": [],
                "message": f"Project with ID {project_id} was not found.",
            }

        query = db.query(Requirement).filter(Requirement.project_id == project_id)

        if not include_superseded:
            query = query.filter(Requirement.status != "superseded")

        requirements_records = query.order_by(Requirement.id).all()

        serialized_requirements = []
        for req in requirements_records:
            serialized_requirements.append(serialize_requirement_to_dict(req))

        return {
            "found": True,
            "project_id": project.id,
            "project_name": project.name,
            "total_requirements": len(serialized_requirements),
            "include_superseded": include_superseded,
            "requirements": serialized_requirements,
        }

    except SQLAlchemyError:
        logger.exception("Database error in get_project_requirements")
        raise RuntimeError("Unable to retrieve project requirements. Please try again later.")

    finally:
        db.close()

