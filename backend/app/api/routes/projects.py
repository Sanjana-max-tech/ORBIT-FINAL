import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectResponse
from app.services.workspace import ensure_workspace
from app.core.config import settings
from app.core.authorization import filter_projects

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/projects",
    tags=["Projects"]
)


@router.post("/", response_model=ProjectResponse, status_code=201)
def create_project(
    project_data: ProjectCreate,
    db: Session = Depends(get_db)
):

    try:

        new_project = Project(
            name=project_data.name,
            description=project_data.description,
            project_type=project_data.project_type
        )

        db.add(new_project)
        db.flush()
        ensure_workspace(new_project.id)
        db.commit()
        db.refresh(new_project)

        return new_project

    except Exception:
        db.rollback()
        logger.exception("Failed to create project")
        raise HTTPException(
            status_code=500,
            detail="Unable to create project"
        )


@router.get("/", response_model=list[ProjectResponse])
def get_projects(request: Request, db: Session = Depends(get_db)):
    if settings.ORBIT_AUTH_REQUIRED:
        principal = getattr(request.state, "orbit_principal", None)
        return filter_projects(db.query(Project), principal).all()

    projects = db.query(Project).all()

    return projects


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(project_id: int, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return project
