"""
MCP tool for architecture design data.

Requires an explicit MCP access scope and the shared project read permission.
"""

import logging

from sqlalchemy.exc import SQLAlchemyError

from app.database.session import SessionLocal
from app.models.architecture_design import ArchitectureDesign
from app.models.project import Project
from app.mcp.context import authorize_mcp_project
from app.services.architecture_workflow import approved_planning_design, receipt_is_current

logger = logging.getLogger(__name__)

def _validate_project_id(project_id: int) -> dict | None:
    if not isinstance(project_id, int) or project_id < 1:
        return {
            "found": False,
            "project_id": project_id,
            "architecture": None,
            "message": f"Invalid project_id: must be a positive integer, got {project_id!r}.",
        }
    return None


def _serialize_architecture(row: ArchitectureDesign) -> dict:
    return {
        "id": row.id,
        "version": row.architecture_version,
        "source_specification_id": row.source_specification_id,
        "status": row.status,
        "architecture_content": row.architecture_content or {},
        "diagrams": row.diagrams or [],
        "decisions": row.decisions or [],
        "validation_results": row.validation_results or {},
        "revision_summary": row.revision_summary,
        "reviewer_id": row.reviewer_id,
        "review_note": row.review_note,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def get_project_architecture(
    project_id: int,
    version: int | None = None,
    include_drafts: bool = False,
) -> dict:
    """
    Retrieve an architecture design for a single ORBIT project.

    Returns the current approved architecture by default. Pass include_drafts=True
    to also consider draft and in_review versions. Pass version to retrieve
    a specific architecture version number.

    Status values:
      - draft: AI-generated, not yet submitted for review.
      - in_review: Submitted for human review, not yet decided.
      - approved: Explicitly approved by a human reviewer.
      - rejected: Rejected during review.

    Requires read permission for the project in the current MCP access scope.
    """
    authorize_mcp_project(project_id)
    error = _validate_project_id(project_id)
    if error:
        return error

    db = SessionLocal()

    try:
        project = db.get(Project, project_id)

        if project is None:
            return {
                "found": False,
                "project_id": project_id,
                "project_name": None,
                "architecture": None,
                "message": f"Project with ID {project_id} was not found.",
            }

        query = db.query(ArchitectureDesign).filter(
            ArchitectureDesign.project_id == project_id
        )

        if version is not None:
            query = query.filter(ArchitectureDesign.architecture_version == version)
        else:
            query = query.order_by(ArchitectureDesign.architecture_version.desc())

        if not include_drafts:
            query = query.filter(ArchitectureDesign.status == "approved")

        managed = project.intake_revision is not None
        if managed and not include_drafts and version is None:
            current_source, row = approved_planning_design(db, project)
        else:
            row = query.first()
            current_source = approved_planning_design(db, project)[0] if managed and row else None

        if row is None:
            msg = (
                f"No architecture version {version} found for project {project_id}."
                if version is not None
                else f"Project {project_id} has no {'architecture' if include_drafts else 'approved architecture'}."
            )
            return {
                "found": False,
                "project_id": project.id,
                "project_name": project.name,
                "architecture": None,
                "include_drafts": include_drafts,
                "message": msg,
            }

        data = _serialize_architecture(row)
        if managed:
            data["source_current"] = receipt_is_current(row, current_source)
        return {
            "found": True,
            "project_id": project.id,
            "project_name": project.name,
            "include_drafts": include_drafts,
            "architecture": data,
        }

    except SQLAlchemyError:
        logger.exception("Database error in get_project_architecture")
        raise RuntimeError("Unable to retrieve project architecture. Please try again later.")

    finally:
        db.close()
