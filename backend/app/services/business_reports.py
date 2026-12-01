"""Version intelligence reports through the project decision ledger."""
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import update

from app.intelligence.business_analysis import DIMENSIONS
from app.intelligence.intake import confirmed_context
from app.models import Project, ProjectDecision
from app.schemas.business_analysis import ChangeImpact, IntelligenceReport
from app.services.audit import record_event
from app.services.intake import confirmed_intake

REPORT_TYPE = "project_intelligence_report"
REVIEW_STATES = {"DRAFT": "recorded", "IN_REVIEW": "in_review", "APPROVED": "approved", "REJECTED": "rejected"}

IMPACTS = {
    "objectives": ("business outcomes", "success metrics", "schedule feasibility"),
    "features": ("scope", "schedule feasibility", "financial feasibility"),
    "scope": ("scope", "schedule feasibility", "financial feasibility"),
    "integrations": ("dependency register", "integration risks", "technical feasibility", "schedule feasibility"),
    "security": ("security risks", "technical feasibility", "risk register"),
    "compliance": ("compliance risks", "technical feasibility", "risk register"),
    "deployment": ("infrastructure assumptions", "dependency register", "financial feasibility", "technical feasibility"),
    "technology_preferences": ("technical feasibility", "dependency register", "financial feasibility"),
    "technology_restrictions": ("technical feasibility", "risk register"),
}


def report_rows(db, project_id):
    return db.query(ProjectDecision).filter_by(project_id=project_id, decision_type=REPORT_TYPE).order_by(ProjectDecision.id.desc())


def read_report(row):
    return IntelligenceReport.model_validate(row.change_payload["report"])


def compare_intakes(before, after):
    changes = []
    for field in sorted(before.keys() | after.keys()):
        old, new = before.get(field, []), after.get(field, [])
        if set(old) == set(new):
            continue
        affects = list(IMPACTS.get(field, (field.replace("_", " "),)))
        affects.extend(f"{name} feasibility" for name, fields in DIMENSIONS.items()
                       if field in fields and f"{name} feasibility" not in affects)
        changes.append(ChangeImpact(field=field, added=[item for item in new if item not in old],
                                    removed=[item for item in old if item not in new], affects=affects))
    return changes


def basis_fields(snapshot):
    source = confirmed_context(snapshot)
    return {
        **source["fields"], "unresolved_information": source["unresolved_information"],
        "deferred_assumptions": source["deferred_assumptions"],
    }


def present_report(row, baseline):
    report = read_report(row)
    if baseline and report.intake_version != baseline.version:
        report.outdated = True
        report.change_impact = compare_intakes(row.change_payload["basis_fields"], basis_fields(baseline))
    return report


def approved_report(db, project_id, intake_version):
    if intake_version is None:
        return None
    row = report_rows(db, project_id).filter(
        ProjectDecision.approval_status == "approved",
        ProjectDecision.change_payload["report"]["intake_version"].as_integer() == intake_version,
    ).first()
    return read_report(row) if row else None


def requirements_report_context(report):
    if report is None:
        return None
    return {
        "version": report.version, "intake_version": report.intake_version, "overall": report.overall,
        "summary": report.executive_summary.model_dump(mode="json"),
        "business": {key: [item.model_dump(mode="json") for item in values
                           if item.origin in {"confirmed_intake", "user_evidence"}][:8]
                     for key, values in report.business.items()},
        "constraints": [item.model_dump(mode="json") for item in report.constraints[:15]],
        "feasibility": {key: {"status": entry.status, "explanation": entry.explanation[:300]}
                        for key, entry in report.feasibility.items()},
        "dependencies": [{"id": item.id, "name": item.name, "kind": item.kind, "confirmed": item.confirmed,
                          "reference": item.evidence.reference} for item in report.dependencies[:10]],
        "missing_information": [item.text for item in report.missing_information[:10]],
        "risk_register": [{"id": item.id, "description": item.description, "status": item.status,
                           "mitigation": item.mitigation.model_dump(mode="json")} for item in report.risks[:10]],
    }


def lock_report(db, project_id, expected_version):
    # SQLite has no SELECT FOR UPDATE. A no-op write acquires its transaction lock.
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(Project).where(Project.id == project_id).values(updated_at=Project.updated_at))
    project = db.query(Project).filter_by(id=project_id).populate_existing().with_for_update().first()
    if project is None:
        raise HTTPException(404, "Project not found")
    baseline = confirmed_intake(db, project, lock=True)
    if baseline is None:
        raise HTTPException(409, "Confirm project intake before generating intelligence reports.")
    latest = report_rows(db, project_id).with_for_update().first()
    if (read_report(latest).version if latest else 0) != expected_version:
        raise HTTPException(409, "The report changed. Reload it and try again.")
    return baseline, latest


def check_report_source(report, baseline):
    if report.intake_version != baseline.version:
        raise HTTPException(409, "The intake changed. Generate a report from the current confirmed intake.")


def store_report(db, report, baseline, actor, action):
    report.updated_at = datetime.now(timezone.utc)
    row = ProjectDecision(
        project_id=report.project_id, decision_type=REPORT_TYPE, decision_source="user",
        description=f"Project intelligence report v{report.version} · {report.status}",
        approval_status=REVIEW_STATES[report.status], reviewed_by=report.reviewer,
        reviewed_at=report.updated_at.replace(tzinfo=None) if report.reviewer else None,
        review_note=report.review_note, related_requirement_codes=[],
        change_payload={"report": report.model_dump(mode="json"), "basis_fields": basis_fields(baseline)},
    )
    db.add(row)
    db.flush()
    record_event(db, project_id=report.project_id, entity_id=row.id, entity_type="project_decision",
                 action=f"intelligence.report_{action}", category="intelligence", actor_type="user", actor_id=actor,
                 metadata={"version": report.version, "intake_version": report.intake_version, "status": report.status})
    db.commit()
    return report
