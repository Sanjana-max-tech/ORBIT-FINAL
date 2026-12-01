"""Versioned architecture generation and review APIs."""
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.core.authorization import has_permission
from app.api.routes.jobs import JobOut, _actor_id
from app.llm.gemini_client import GeminiError
from app.llm.ollama_client import (
    OllamaInvalidResponse, OllamaModelNotFound, OllamaRequestTimeout,
    OllamaResourceError, OllamaUnavailable,
)
from app.models import ArchitectureDesign, BackgroundJob, ProjectAnalysis, ProjectDecision
from app.schemas.architecture import (
    ArchitectureDocument, ArchitectureGenerationRequest, ArchitectureRevisionRequest,
    ArchitectureReviewRequest, ArchitectureVersionOut,
)
from app.services.architecture_generation import (
    approved_specification_record, generate_architecture_document,
)
from app.services.architecture_workflow import (
    approved_planning_design, change_context, change_impact, evaluate_design, planning_receipt,
    prepare_design, receipt_is_current, source_receipt,
)
from app.services.audit import record_event
from app.services.jobs import ARCHITECTURE_JOB, ArchitectureSourceChanged, ensure_job_can_publish, get_job, submit_job
from app.services.persistence import require_project
from pydantic import BaseModel, Field
from app.services.requirements_engineering import fingerprint, lock_project, require_human

router = APIRouter(tags=["Architecture Design"])
logger = logging.getLogger(__name__)


class ManualArchitectureDraft(BaseModel):
    architecture: ArchitectureDocument
    revision_summary: str = Field(min_length=10, max_length=2000)


@router.post("/projects/{project_id}/architectures/drafts", response_model=ArchitectureVersionOut, status_code=201)
def create_architecture_draft(project_id: int, payload: ManualArchitectureDraft, request: Request, db: Session = Depends(get_db)):
    """Allow a reviewed design to be entered when AI generation is unavailable."""
    require_project(db, project_id)
    db.rollback()
    project = lock_project(db, project_id)
    source = approved_specification_record(db, project_id)
    if source is None:
        raise HTTPException(409, "Approve the project specification before adding an architecture draft")
    row = _save_version(db, project, source, payload.architecture, request,
                        "architecture.manual_draft_created", payload.revision_summary)
    return _version_out(row, source_current=True)


def _get_architecture(db: Session, architecture_id: int) -> ArchitectureDesign:
    item = db.get(ArchitectureDesign, architecture_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Architecture version not found")
    return item


def _version_out(item: ArchitectureDesign, *, source_current: bool, impact=None) -> ArchitectureVersionOut:
    return ArchitectureVersionOut(
        id=item.id,
        project_id=item.project_id,
        version=item.architecture_version,
        source_specification_id=item.source_specification_id,
        source_current=source_current,
        change_impact=impact or {},
        status=item.status,
        architecture=item.architecture_content,
        diagrams=item.diagrams or [],
        validation=item.validation_results or {},
        decisions=item.decisions or [],
        revision_summary=item.revision_summary,
        reviewer_id=item.reviewer_id,
        review_note=item.review_note,
        reviewed_at=item.reviewed_at,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


def _latest(db, project_id):
    return db.query(ArchitectureDesign).filter_by(project_id=project_id).order_by(
        ArchitectureDesign.architecture_version.desc(),
    ).populate_existing().first()


def _save_version(
    db: Session, project, source: ProjectAnalysis, architecture: ArchitectureDocument,
    request: Request | None, action: str, revision_summary: str | None = None, *, sections=None,
    actor_id: str | None = None, commit=True, advisory=None,
) -> ArchitectureDesign:
    latest = _latest(db, project.id)
    if project.intake_revision is not None and latest and latest.status == "in_review":
        raise HTTPException(409, "Complete or reject the architecture currently in review before creating a version.")
    version = latest.architecture_version + 1 if latest else 1
    architecture = prepare_design(db, project, source, architecture)
    validation = evaluate_design(project, source, architecture, sections=sections).model_dump(mode="json")
    if advisory is not None:
        validation["source"]["architecture_v2_advisory"] = advisory
    row = ArchitectureDesign(
        project_id=project.id,
        source_specification_id=source.id,
        architecture_version=version,
        status="draft",
        architecture_content=architecture.model_dump(mode="json"),
        diagrams=[item.model_dump(mode="json") for item in architecture.diagrams],
        validation_results=validation,
        decisions=[item.model_dump(mode="json") for item in architecture.decisions],
        revision_summary=revision_summary,
    )
    db.add(row)
    db.flush()
    principal = getattr(request.state, "orbit_principal", None) if request else None
    actor_id = actor_id or (str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else None)
    record_event(
        db, action=action, entity_type="architecture", project_id=project.id,
        entity_id=row.id, actor_type="user" if actor_id else "system",
        actor_id=actor_id, category="architecture", correlation_id=request.headers.get("x-correlation-id") if request else None,
        metadata={"architecture_version": version, "source_specification_id": source.id,
                  "requirement_fingerprint": validation["source"]["requirement_fingerprint"],
                  "validation_ready": validation.get("ready_for_review", False),
                  "revision_summary": revision_summary,
                  **({"generation_sections": {name: value["status"] for name, value in sections.items()}} if sections else {})},
    )
    if commit:
        db.commit()
        db.refresh(row)
    return row


def _lock_for_update(db, architecture_id):
    row = _get_architecture(db, architecture_id)
    project_id = row.project_id
    db.rollback()
    project = lock_project(db, project_id)
    latest = _latest(db, project_id)
    if latest is None or latest.id != architecture_id:
        raise HTTPException(409, "The architecture version changed. Reload the latest version.")
    return project, latest


def _current_source(db, project, source_id):
    source = approved_specification_record(db, project.id, source_id if project.intake_revision is None else None)
    if source is None or source.id != source_id:
        raise HTTPException(409, "The source SRS is outdated. Approve a current specification before continuing.")
    return source


def _review_validation(db, project, row):
    source = _current_source(db, project, row.source_specification_id)
    if project.intake_revision is not None and not receipt_is_current(row, source):
        raise HTTPException(409, "The source receipt or design changed. Generate a new architecture version.")
    validation = _validate_saved_design(project, source, row)
    if not validation.ready_for_review:
        raise HTTPException(409, {"message": "Resolve architecture blockers before review.",
                                  "validation": validation.model_dump(mode="json")})
    return validation.model_dump(mode="json")


def _validate_saved_design(project, source, row):
    sections = (row.validation_results or {}).get("source", {}).get("generation_sections")
    result = evaluate_design(project, source, ArchitectureDocument.model_validate(row.architecture_content), sections=sections)
    advisory = (row.validation_results or {}).get("source", {}).get("architecture_v2_advisory")
    if advisory is not None:
        result.source["architecture_v2_advisory"] = advisory
    return result


def _read_versions(db, project, rows):
    if not rows:
        return []
    managed = project.intake_revision is not None
    current = approved_specification_record(db, project.id) if managed else None
    current_state = None
    versions = []
    for row in rows:
        current_source = receipt_is_current(row, current) if managed else True
        impact = {}
        if managed and not current_source:
            if current_state is None:
                current_state = change_context(db, project)
            impact = change_impact(row, db.get(ProjectAnalysis, row.source_specification_id), current_state, False)
        versions.append(_version_out(row, source_current=current_source, impact=impact))
    return versions


@router.post(
    "/projects/{project_id}/architectures/generate",
    response_model=ArchitectureVersionOut,
    status_code=status.HTTP_201_CREATED,
)
async def generate_project_architecture(
    project_id: int,
    request: Request,
    payload: ArchitectureGenerationRequest | None = None,
    db: Session = Depends(get_db),
):
    project = require_project(db, project_id)
    source_id = payload.source_specification_id if payload else None
    source = approved_specification_record(db, project_id, source_id)
    if source is None:
        raise HTTPException(status_code=409, detail="Architecture generation requires an approved specification for this project")
    try:
        receipt = source_receipt(source)
        if project.intake_revision is not None:
            _current_source(db, project, source.id)
        architecture, _, _, generation_validation = await generate_architecture_document(db, project, source)
        db.rollback()
        project = lock_project(db, project_id)
        source = _current_source(db, project, receipt["specification_id"])
        if source_receipt(source) != receipt:
            raise HTTPException(409, "The approved specification changed during design generation. Retry with the current SRS.")
        sections = generation_validation.get("source", {}).get("generation_sections")
        row = _save_version(db, project, source, architecture, request, "architecture.generated", sections=sections,
                            advisory=generation_validation.get("source", {}).get("architecture_v2_advisory"))
        return _version_out(row, source_current=True)
    except GeminiError as exc:
        db.rollback()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from None
    except OllamaRequestTimeout as exc:
        raise HTTPException(status_code=504, detail="Ollama architecture generation timed out") from exc
    except OllamaModelNotFound as exc:
        raise HTTPException(status_code=503, detail="Configured Ollama model is unavailable") from exc
    except OllamaResourceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except OllamaUnavailable as exc:
        raise HTTPException(status_code=503, detail="Ollama is unavailable") from exc
    except (OllamaInvalidResponse, ValueError) as exc:
        raise HTTPException(status_code=502, detail="The provider returned an invalid architecture") from exc
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.error("Unexpected architecture generation failure (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Unable to save project architecture") from exc


class QueueArchitecture(BaseModel):
    resume_job_id: str | None = Field(default=None, min_length=36, max_length=36)


def _generation_jobs(db, project_id):
    return db.query(BackgroundJob).filter_by(project_id=project_id, job_type=ARCHITECTURE_JOB)


def _approved_decisions_fingerprint(db, project_id):
    decisions = (db.query(ProjectDecision).filter_by(project_id=project_id, approval_status="approved")
                 .filter(ProjectDecision.decision_type.in_(("architecture", "technology")))
                 .order_by(ProjectDecision.id).all())
    return fingerprint([[item.id, item.decision_type, item.description, item.reason, item.impact,
                         item.related_requirement_codes] for item in decisions])


@router.get("/projects/{project_id}/architectures/generation", response_model=JobOut | None)
def get_architecture_generation(project_id: int, db: Session = Depends(get_db)):
    require_project(db, project_id)
    return _generation_jobs(db, project_id).order_by(BackgroundJob.created_at.desc(), BackgroundJob.job_id.desc()).first()


@router.post("/projects/{project_id}/architectures/generation", response_model=JobOut, status_code=202)
def queue_architecture_generation(project_id: int, payload: QueueArchitecture, request: Request,
                                  db: Session = Depends(get_db)):
    require_project(db, project_id)
    project = lock_project(db, project_id)
    source = approved_specification_record(db, project_id)
    if source is None:
        raise HTTPException(409, "Approve the current specification before generating architecture.")
    latest = _latest(db, project.id)
    if latest and latest.status == "in_review":
        raise HTTPException(409, "Complete the architecture already in review before starting another version.")
    active = _generation_jobs(db, project_id).filter(BackgroundJob.status.in_(("queued", "running"))).first()
    if active:
        return active
    receipt = source_receipt(source)
    input_payload = {"source_id": source.id, "source_fingerprint": receipt["specification_fingerprint"],
                     "base_architecture_id": latest.id if latest else None,
                     "decisions_fingerprint": _approved_decisions_fingerprint(db, project_id)}
    previous = None
    if payload.resume_job_id:
        previous = get_job(db, project_id, payload.resume_job_id)
        principal = getattr(request.state, "orbit_principal", None)
        if (previous is None or previous.job_type != ARCHITECTURE_JOB
                or previous.initiated_by != _actor_id(request) and not has_permission(principal, project_id, "manage")):
            raise HTTPException(404, "Architecture generation run not found.")
        prior_input = dict(previous.input_payload or {})
        prior_input.setdefault("decisions_fingerprint", input_payload["decisions_fingerprint"])
        if previous.status not in {"failed", "cancelled"} or prior_input != input_payload:
            raise HTTPException(409, "The source specification or architecture version changed. Start a new generation run.")
    return submit_job(db, project_id=project_id, job_type=ARCHITECTURE_JOB, initiated_by=_actor_id(request),
                      input_payload=input_payload, initial_output=previous.output_payload if previous else None)


async def execute_architecture_generation(db: Session, job):
    """Run the same validators and publish the draft atomically with its job result."""
    from app.llm.policy import policy_scope

    project_id = job["project_id"]
    requested = dict(job["input_payload"])
    if "decisions_fingerprint" not in requested:
        requested["decisions_fingerprint"] = _approved_decisions_fingerprint(db, project_id)

    def current_inputs():
        source = approved_specification_record(db, project_id)
        latest = _latest(db, project_id)
        if (source is None or source.id != requested["source_id"]
                or source_receipt(source)["specification_fingerprint"] != requested["source_fingerprint"]
                or (latest.id if latest else None) != requested["base_architecture_id"]
                or _approved_decisions_fingerprint(db, project_id) != requested["decisions_fingerprint"]
                or latest and latest.status == "in_review"):
            raise ArchitectureSourceChanged()
        return source

    project = require_project(db, project_id)
    source = current_inputs()
    owned = ensure_job_can_publish(db)
    checkpoint_state, actor_id = owned.output_payload, owned.initiated_by
    db.commit()  # Release the lease row while the model is running.

    def checkpoint(output, stage):
        row = ensure_job_can_publish(db)
        row.output_payload = {**output, "current_stage": stage}
        db.commit()

    with policy_scope(db):
        architecture, _, _, validation = await generate_architecture_document(
            db, project, source, checkpoint_state=checkpoint_state, publish=checkpoint,
        )
    sections = validation["source"].get("generation_sections", {})
    from app.services.architecture_checkpoints import SECTION_NAMES
    if any(sections.get(section, {}).get("status") != "completed" for section in SECTION_NAMES):
        raise ValueError("One or more architecture sections require retry.")

    db.rollback()
    project = lock_project(db, project_id)
    source = current_inputs()
    ensure_job_can_publish(db)
    row = _save_version(db, project, source, architecture, None, "architecture.generated",
                        sections=sections, actor_id=actor_id, commit=False,
                        advisory=validation.get("source", {}).get("architecture_v2_advisory"))
    return {"architecture_id": row.id, "validation_status": "ready_for_review" if row.validation_results["ready_for_review"]
            else "needs_revision", "sections": sections}


@router.get("/projects/{project_id}/architectures", response_model=list[ArchitectureVersionOut])
def list_project_architectures(project_id: int, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    rows = db.query(ArchitectureDesign).filter_by(project_id=project_id).order_by(
        ArchitectureDesign.architecture_version.desc(),
    ).all()
    return _read_versions(db, project, rows)


@router.get("/projects/{project_id}/architectures/planning-handoff")
def get_planning_handoff(project_id: int, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    source, design = approved_planning_design(db, project)
    return {"required": project.intake_revision is not None, "source_specification_id": source.id if source else None,
            "architecture": planning_receipt(design, include_design=True) if design else None}


@router.get("/projects/{project_id}/architectures/latest", response_model=ArchitectureVersionOut)
def get_latest_project_architecture(project_id: int, db: Session = Depends(get_db)):
    project = require_project(db, project_id)
    row = db.query(ArchitectureDesign).filter_by(project_id=project_id).order_by(
        ArchitectureDesign.architecture_version.desc(),
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Project has no generated architecture")
    return _read_versions(db, project, [row])[0]


@router.get("/architectures/{architecture_id}", response_model=ArchitectureVersionOut)
def get_architecture(architecture_id: int, db: Session = Depends(get_db)):
    row = _get_architecture(db, architecture_id)
    return _read_versions(db, require_project(db, row.project_id), [row])[0]


@router.get("/architectures/{architecture_id}/validation")
def get_architecture_validation(architecture_id: int, db: Session = Depends(get_db)):
    row = _get_architecture(db, architecture_id)
    project = require_project(db, row.project_id)
    source = db.get(ProjectAnalysis, row.source_specification_id)
    if source is None:
        raise HTTPException(409, "The source SRS is unavailable.")
    return _validate_saved_design(project, source, row).model_dump(mode="json")


@router.post(
    "/architectures/{architecture_id}/revise",
    response_model=ArchitectureVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def revise_architecture(
    architecture_id: int, payload: ArchitectureRevisionRequest,
    request: Request, db: Session = Depends(get_db),
):
    project, base = _lock_for_update(db, architecture_id)
    if base.status not in {"draft", "approved", "rejected"}:
        raise HTTPException(status_code=409, detail="Only a draft, approved, or rejected architecture can be revised")
    source = _current_source(db, project, base.source_specification_id)
    content = payload.architecture or ArchitectureDocument.model_validate(base.architecture_content)
    row = _save_version(db, project, source, content, request, "architecture.revised", payload.change_summary)
    return _version_out(row, source_current=True)


@router.post("/architectures/{architecture_id}/submit", response_model=ArchitectureVersionOut)
def submit_architecture_for_review(
    architecture_id: int, request: Request, payload: ArchitectureReviewRequest | None = None,
    db: Session = Depends(get_db),
):
    project, row = _lock_for_update(db, architecture_id)
    if row.status != "draft":
        raise HTTPException(status_code=409, detail="Only a draft architecture can be submitted")
    row.validation_results = _review_validation(db, project, row)
    row.status = "in_review"
    row.review_note = payload.review_note if payload else None
    principal = getattr(request.state, "orbit_principal", None)
    record_event(db, action="architecture.submitted", entity_type="architecture",
                 project_id=row.project_id, entity_id=row.id, category="architecture",
                 correlation_id=request.headers.get("x-correlation-id"),
                 actor_type="user" if principal else "system",
                 actor_id=str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else None,
                 metadata={"version": row.architecture_version, "review_note": row.review_note})
    db.commit()
    db.refresh(row)
    return _version_out(row, source_current=True)


@router.post("/architectures/{architecture_id}/approve", response_model=ArchitectureVersionOut)
def approve_architecture(
    architecture_id: int, request: Request, payload: ArchitectureReviewRequest | None = None,
    db: Session = Depends(get_db),
):
    reviewer = require_human(request, subject="Architecture decisions")
    project, row = _lock_for_update(db, architecture_id)
    if row.status != "in_review":
        raise HTTPException(status_code=409, detail="Submit the architecture for review before approval")
    row.validation_results = _review_validation(db, project, row)
    principal = getattr(request.state, "orbit_principal", None)
    row.status = "approved"
    row.reviewer_id = reviewer
    row.review_note = payload.review_note if payload and payload.review_note is not None else row.review_note
    row.reviewed_at = datetime.utcnow()
    record_event(db, action="architecture.approved", entity_type="architecture",
                 project_id=row.project_id, entity_id=row.id, category="approval",
                 actor_type="user" if principal else "system", actor_id=row.reviewer_id,
                 correlation_id=request.headers.get("x-correlation-id"),
                 metadata={"version": row.architecture_version, "review_note": row.review_note,
                           "source_specification_id": row.source_specification_id})
    db.commit()
    db.refresh(row)
    return _version_out(row, source_current=True)


@router.post("/architectures/{architecture_id}/reject", response_model=ArchitectureVersionOut)
def reject_architecture(
    architecture_id: int, payload: ArchitectureReviewRequest,
    request: Request, db: Session = Depends(get_db),
):
    reviewer = require_human(request, subject="Architecture decisions")
    project, row = _lock_for_update(db, architecture_id)
    if row.status != "in_review":
        raise HTTPException(status_code=409, detail="Only an architecture in review can be rejected")
    if not (payload.review_note or "").strip():
        raise HTTPException(status_code=422, detail="A review note is required when rejecting an architecture")
    principal = getattr(request.state, "orbit_principal", None)
    row.status = "rejected"
    row.reviewer_id = reviewer
    row.review_note = payload.review_note
    row.reviewed_at = datetime.utcnow()
    record_event(db, action="architecture.rejected", entity_type="architecture",
                 project_id=row.project_id, entity_id=row.id, category="approval",
                 actor_type="user" if principal else "system", actor_id=row.reviewer_id,
                 correlation_id=request.headers.get("x-correlation-id"),
                 metadata={"version": row.architecture_version, "review_note": row.review_note})
    db.commit()
    db.refresh(row)
    return _read_versions(db, project, [row])[0]


@router.get("/architectures/{architecture_id}/visualizations")
def get_saved_architecture_visualizations(
    architecture_id: int,
    request: Request,
    view_id: str | None = None,
    db: Session = Depends(get_db),
):
    """Build validated, read-only views from the saved architecture version."""
    from app.services.architecture_v2_integration import build_saved_visualizations
    from app.services.architecture_workflow import approved_requirements

    row = _get_architecture(db, architecture_id)
    principal = getattr(request.state, "orbit_principal", None)
    if not has_permission(principal, row.project_id, "read"):
        raise HTTPException(403, "Architecture access denied")
    project = require_project(db, row.project_id)
    source = db.get(ProjectAnalysis, row.source_specification_id)
    if source is None or source.project_id != row.project_id:
        raise HTTPException(409, "Source specification unavailable")
    try:
        result = build_saved_visualizations(
            ArchitectureDocument.model_validate(row.architecture_content),
            project_id=project.id,
            project_name=project.name,
            specification_id=source.id,
            specification_version=source.analysis_version,
            requirement_ids=approved_requirements(source),
            architecture_id=row.id,
            architecture_version=row.architecture_version,
            view_id=view_id,
        )
    except ValueError as exc:
        raise HTTPException(422, "Saved architecture cannot be projected into canonical views") from exc
    if view_id and not result["views"]:
        raise HTTPException(404, "Architecture view not found")
    result["source_current"] = receipt_is_current(row, approved_specification_record(db, project.id))
    result["architecture_status"] = row.status
    return result
