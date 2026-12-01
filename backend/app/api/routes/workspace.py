"""API routes for project workspace file and folder management.

This router allows the frontend (such as the Monaco code editor) to list files,
read file content, create files, edit files, create folders, and delete files
within an isolated project workspace directory.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Project
from app.schemas.workspace import WorkspaceFileCreate, WorkspaceFileUpdate, WorkspaceFolderCreate
from app.services import workspace

router = APIRouter(
    prefix="/projects/{project_id}/workspace",
    tags=["Project Workspace"]
)


def verify_project_exists(db: Session, project_id: int) -> None:
    """Verify the project exists in the database, raising 404 if missing."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=404,
            detail="Project not found"
        )


@router.get("/files")
def get_workspace_files(project_id: int, db: Session = Depends(get_db)):
    """List all files and folders in the project's isolated workspace."""
    verify_project_exists(db, project_id)
    files = workspace.list_files(project_id)
    return {
        "project_id": project_id,
        "files": files
    }


@router.get("/file")
def get_workspace_file(
    project_id: int,
    path: str = Query(min_length=1, max_length=512),
    db: Session = Depends(get_db)
):
    """Read and return text contents of a specific file."""
    verify_project_exists(db, project_id)
    file_data = workspace.read_file(project_id, path)
    return file_data


@router.post("/file", status_code=status.HTTP_201_CREATED)
def create_workspace_file(
    project_id: int,
    payload: WorkspaceFileCreate,
    db: Session = Depends(get_db)
):
    """Create a new file in the workspace (fails if file already exists)."""
    verify_project_exists(db, project_id)
    result = workspace.write_file(
        project_id,
        payload.path,
        payload.content,
        overwrite=False
    )
    return result


@router.put("/file")
def update_workspace_file(
    project_id: int,
    payload: WorkspaceFileUpdate,
    path: str = Query(min_length=1, max_length=512),
    db: Session = Depends(get_db)
):
    """Update existing file contents in the workspace."""
    verify_project_exists(db, project_id)
    target_file = workspace.safe_path(project_id, path)
    if not target_file.exists():
        raise HTTPException(
            status_code=404,
            detail="Workspace file not found"
        )
    result = workspace.write_file(
        project_id,
        path,
        payload.content,
        overwrite=True
    )
    return result


@router.post("/folder", status_code=status.HTTP_201_CREATED)
def create_workspace_folder(
    project_id: int,
    payload: WorkspaceFolderCreate,
    db: Session = Depends(get_db)
):
    """Create a new folder in the workspace."""
    verify_project_exists(db, project_id)
    result = workspace.create_folder(project_id, payload.path)
    return result


@router.delete("/file", status_code=status.HTTP_204_NO_CONTENT)
def remove_workspace_file(
    project_id: int,
    path: str = Query(min_length=1, max_length=512),
    db: Session = Depends(get_db)
):
    """Delete a file from the workspace."""
    verify_project_exists(db, project_id)
    workspace.delete_file(project_id, path)

