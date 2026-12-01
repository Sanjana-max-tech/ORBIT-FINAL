"""Store immutable intake revisions in the existing decision ledger."""
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.intelligence.intake import confirmed_context, field_text, substantive
from app.models import Project, ProjectAnalysis, ProjectDecision, Requirement
from app.schemas.intake import IntakeSnapshot
from app.services.audit import record_event
from app.services.clarification_resolution import equivalent
from app.services.persistence import create_user_requirement

DECISION_TYPE = "intake_baseline"


def intake_history(db: Session, project_id: int):
    return db.query(ProjectDecision).filter_by(
        project_id=project_id, decision_type=DECISION_TYPE,
    ).order_by(ProjectDecision.id.desc())


def saved_intake(row: ProjectDecision) -> IntakeSnapshot:
    return IntakeSnapshot.model_validate(row.change_payload["snapshot"])


def current_intake(db: Session, project_id: int) -> IntakeSnapshot:
    row = intake_history(db, project_id).first()
    if row is None:
        raise HTTPException(404, "This project has no intake draft")
    return saved_intake(row)


def confirmed_intake(db: Session, project: Project, *, required: bool = True, lock: bool = False,
                     version: int | None = None) -> IntakeSnapshot | None:
    if project.intake_revision is None:
        return None
    query = intake_history(db, project.id).filter_by(approval_status="approved")
    if version is not None:
        query = query.filter(ProjectDecision.change_payload["snapshot"]["version"].as_integer() == version)
    row = (query.with_for_update() if lock else query).first()
    if row is None and required:
        raise HTTPException(409, "Confirm the project intake before running Requirements analysis")
    return saved_intake(row) if row else None


def analysis_intake_version(analysis: ProjectAnalysis) -> int | None:
    raw = analysis.analysis_result
    value = raw.get("intake_version") if isinstance(raw, dict) else None
    return value if type(value) is int and value > 0 else None


def require_current_intake_version(db: Session, project: Project, version: int | None) -> IntakeSnapshot | None:
    """Check the source baseline while holding the same project lock used by confirmation."""
    if project.intake_revision is None:
        return None
    db.query(Project.id).filter_by(id=project.id).with_for_update().one()
    baseline = confirmed_intake(db, project, lock=True)
    if baseline.version != version:
        raise HTTPException(409, "This analysis does not use the current confirmed intake. Run Requirements analysis again.")
    return baseline


def store_intake(db: Session, snapshot: IntakeSnapshot, *, actor: str | None, event: str,
                 submission_fingerprint: str | None = None):
    confirmed = snapshot.state == "CONFIRMED"
    payload = {"snapshot": snapshot.model_dump(mode="json")}
    if submission_fingerprint:
        payload["submission_fingerprint"] = submission_fingerprint
    row = ProjectDecision(
        project_id=snapshot.project_id, decision_type=DECISION_TYPE,
        description=f"Intake {snapshot.state.lower()} · version {snapshot.version}",
        decision_source="user", approval_status="approved" if confirmed else "recorded",
        reviewed_by=(actor or "local user")[:80] if confirmed else None,
        reviewed_at=datetime.utcnow() if confirmed else None, change_payload=payload,
    )
    db.add(row)
    db.flush()
    record_event(db, project_id=snapshot.project_id, actor_type="user", actor_id=actor,
                 category="intake", action="intake." + event, entity_type="project_decision",
                 entity_id=row.id, metadata={"version": snapshot.version, "state": snapshot.state})
    return row


def advance_intake(db: Session, snapshot: IntakeSnapshot, *, actor: str | None, event: str):
    expected = snapshot.version
    next_version = expected + 1
    values = {"intake_revision": next_version}
    if snapshot.state == "CONFIRMED":
        snapshot.confirmed_version = next_version
        values["name"] = field_text(snapshot, "name")[0]
        kinds = field_text(snapshot, "project_type", authoritative=True)
        values["project_type"] = kinds[0] if kinds else None
    result = db.execute(update(Project).where(
        Project.id == snapshot.project_id, Project.intake_revision == expected,
    ).values(**values).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "This intake changed. Reload it and try again.")
    snapshot.version = next_version
    if snapshot.state == "CONFIRMED":
        previous = intake_history(db, snapshot.project_id).filter_by(approval_status="approved").with_for_update().first()
    row = store_intake(db, snapshot, actor=actor, event=event)
    if snapshot.state == "CONFIRMED":
        codes, question_links = publish_features(db, snapshot)
        row.related_requirement_codes = codes
        row.change_payload = {**row.change_payload, "question_requirement_links": question_links}
        if previous:
            withdraw_replaced_seeds(db, snapshot.project_id, previous, row.related_requirement_codes)
    db.commit()
    return snapshot


def publish_features(db: Session, snapshot: IntakeSnapshot) -> tuple[list[str], dict[str, str]]:
    codes = []
    question_links = {}
    for feature in field_text(snapshot, "features", authoritative=True):
        if not substantive(feature):
            continue
        title = feature if len(feature) <= 250 else feature[:247].rstrip() + "..."
        row = create_user_requirement(db, snapshot.project_id, {
            "title": title, "description": feature, "category": "functional", "priority": "medium",
            "source_text": feature, "confirmation_note": f"Confirmed in intake version {snapshot.version}.",
        }, commit=False, origin="confirmed_after_clarification")
        codes.append(row.requirement_code)
        for question in snapshot.questions:
            if (question.field == "features" and question.status == "answered" and question.answer
                    and equivalent(question.answer, feature)):
                question_links[question.id] = row.requirement_code
    return list(dict.fromkeys(codes)), question_links


def withdraw_replaced_seeds(db: Session, project_id: int, previous: ProjectDecision, codes: list[str]):
    removed = set(previous.related_requirement_codes) - set(codes)
    if not removed:
        return
    prior_version = saved_intake(previous).version
    rows = db.query(Requirement).filter(
        Requirement.project_id == project_id, Requirement.requirement_code.in_(removed),
    ).with_for_update().all()
    for row in rows:
        if (row.status == "identified" and row.origin == "confirmed_after_clarification"
                and row.confirmation_note == f"Confirmed in intake version {prior_version}."
                and row.description == row.source_text and not row.acceptance_criteria):
            row.status = "superseded"


def project_requirements_input(db: Session, project: Project):
    baseline = confirmed_intake(db, project)
    if baseline is None:
        return project.description, None
    fields = confirmed_context(baseline)["fields"]
    # Use reviewed values as evidence. The original brief remains in the audit
    # history and may contain scope or technologies changed during review.
    evidence = "\n".join(f"{key.replace('_', ' ')}: {'; '.join(values)}" for key, values in fields.items())
    return evidence, baseline
