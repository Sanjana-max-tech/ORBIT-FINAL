"""Project-scoped durable background job endpoints."""
import re
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator
from sqlalchemy.orm import Session

from app.core.authorization import has_permission
from app.core.config import settings
from app.database.session import get_db
from app.services.jobs import (
    ARCHITECTURE_JOB,
    get_job,
    list_project_jobs,
    request_job_cancellation,
    submit_job,
)
from app.services.persistence import require_project
from app.services.architecture_checkpoints import SECTION_NAMES

router = APIRouter(prefix="/projects", tags=["Background Jobs"])


class ProjectAnalysisJobInput(BaseModel):
    """Only the supported analysis options can be persisted in a job payload."""

    model_config = ConfigDict(extra="forbid")
    context: str | None = Field(default=None, max_length=6000)
    audience: Literal["beginner", "professional"] = "beginner"

    @field_validator("context")
    @classmethod
    def reject_embedded_secrets(cls, value: str | None) -> str | None:
        if value is None:
            return value
        secret_patterns = (
            r"(?i)\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|passwd)\s*[:=]\s*\S+",
            r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}",
            r"\bsk-[A-Za-z0-9]{20,}\b",
            r"\bgh[pousr]_[A-Za-z0-9]{20,}\b",
            r"\bAKIA[A-Z0-9]{16}\b",
        )
        if any(re.search(pattern, value) for pattern in secret_patterns):
            raise ValueError("Context must not contain credentials or secrets")
        return value


class SubmitJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_type: Literal["project_analysis"]
    input: ProjectAnalysisJobInput = Field(default_factory=ProjectAnalysisJobInput)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    project_id: int
    job_type: Literal["project_analysis", "architecture_generation"]
    status: Literal["queued", "running", "completed", "failed", "cancelled"]
    attempt_count: int
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    cancellation_requested: bool
    error: str | None = Field(default=None, validation_alias="error_message")
    internal_output: dict | None = Field(default=None, validation_alias="output_payload", exclude=True, repr=False)

    @computed_field
    @property
    def generation(self) -> dict | None:
        if self.job_type != ARCHITECTURE_JOB:
            return None
        output = self.internal_output or {}
        sections = output.get("sections", {})
        progress = {}
        for name in SECTION_NAMES:
            section = sections.get(name, {})
            attempts = section.get("attempts", [])
            last = attempts[-1] if attempts else {}
            status = section.get("status", "pending")
            if status == "running" and self.status in {"cancelled", "failed", "queued"}:
                status = "interrupted"
            progress[name] = {"status": status, "category": last.get("category"),
                              "issues": list(dict.fromkeys(issue["code"] for issue in last.get("issues", []) if issue.get("code"))),
                              "reused": bool(last.get("reused")), "blocked_by": section.get("blocked_by", [])}
        validation_status = output.get("validation_status")
        if validation_status == "checking" and self.status != "running":
            validation_status = "incomplete"
        return {"sections": progress, "current_stage": output.get("current_stage") if self.status == "running" else None,
                "validation_status": validation_status, "architecture_id": output.get("architecture_id")}


class JobResultOut(BaseModel):
    job_id: str
    status: Literal["completed"]
    result: dict[str, Any]


def _actor_id(request: Request) -> str:
    principal = getattr(request.state, "orbit_principal", None)
    if isinstance(principal, dict) and principal.get("actor_id"):
        return str(principal["actor_id"])[:160]
    # Authentication can intentionally be disabled for local development.
    return "local-development" if not settings.ORBIT_AUTH_REQUIRED else "unknown-authenticated-actor"


def _required_job(db: Session, project_id: int, job_id: str):
    job = get_job(db, project_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found for this project")
    return job


@router.post("/{project_id}/jobs", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def create_project_job(
    project_id: int,
    payload: SubmitJobRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Queue an analysis using only the explicit project-analysis operation."""
    try:
        job = submit_job(
            db,
            project_id=project_id,
            job_type=payload.job_type,
            initiated_by=_actor_id(request),
            input_payload=payload.input.model_dump(exclude_none=True),
        )
    except ValueError as exc:
        # The service uses ValueError for a missing project or a configured
        # resource/concurrency limit. Keep the detail sanitized.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return job


@router.get("/{project_id}/jobs", response_model=list[JobOut])
def get_project_jobs(
    project_id: int,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    require_project(db, project_id)
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(status_code=422, detail="limit must be 1..100 and offset must be non-negative")
    return list_project_jobs(db, project_id, limit=limit, offset=offset)


@router.get("/{project_id}/jobs/{job_id}", response_model=JobOut)
def get_project_job(project_id: int, job_id: str, db: Session = Depends(get_db)):
    return _required_job(db, project_id, job_id)


@router.post("/{project_id}/jobs/{job_id}/cancel", response_model=JobOut)
def cancel_project_job(project_id: int, job_id: str, request: Request, db: Session = Depends(get_db)):
    existing = _required_job(db, project_id, job_id)
    principal = getattr(request.state, "orbit_principal", None)
    if existing.initiated_by != _actor_id(request) and not has_permission(principal, project_id, "manage"):
        # Match the cross-project response to avoid revealing another actor's job.
        raise HTTPException(status_code=404, detail="Job not found for this project")
    job = request_job_cancellation(db, project_id, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found for this project")
    return job


@router.get("/{project_id}/jobs/{job_id}/result", response_model=JobResultOut)
def get_project_job_result(project_id: int, job_id: str, db: Session = Depends(get_db)):
    job = _required_job(db, project_id, job_id)
    if job.status != "completed":
        raise HTTPException(status_code=409, detail=f"Job result is unavailable while status is {job.status}")
    if not isinstance(job.output_payload, dict):
        # A completed job must have a persisted structured result.
        raise HTTPException(status_code=500, detail="Completed job has no structured result")
    result = job.output_payload
    if job.job_type == ARCHITECTURE_JOB:
        result = {key: result.get(key) for key in ("architecture_id", "validation_status")}
    return JobResultOut(job_id=job.job_id, status="completed", result=result)
