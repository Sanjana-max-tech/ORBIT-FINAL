"""Evidence-backed explanations; never stores private chain-of-thought."""
from uuid import uuid4
from sqlalchemy.orm import Session

from app.models import KnowledgeEvidence, ProjectAnalysis, ProjectDecision, Requirement


def record_analysis_evidence(db: Session, analysis: ProjectAnalysis) -> list[KnowledgeEvidence]:
    result = analysis.analysis_result if isinstance(analysis.analysis_result, dict) else {}
    requirements = db.query(Requirement).filter_by(project_id=analysis.project_id).all()
    by_code = {item.requirement_code: item for item in requirements}
    evidence_rows = []
    for finding in result.get("requirements", []):
        if not isinstance(finding, dict):
            continue
        code = finding.get("requirement_id") or finding.get("requirement_code")
        req = by_code.get(str(code)) if code else None
        if req is None:
            title = str(finding.get("title", "")).casefold().strip()
            req = next((item for item in requirements if item.title.casefold().strip() == title), None)
        if req is None:
            continue
        source = req.source_text or ""
        row = KnowledgeEvidence(
            finding_id=str(uuid4()), project_id=analysis.project_id, analysis_id=analysis.id,
            requirement_id=req.id, category="requirement", description=req.title,
            source_type={"user_text": "project_brief", "confirmed_after_clarification": "clarification",
                         "llm_explicit": "analysis"}.get(req.origin, "analysis"),
            source_reference=analysis.id.__str__(),
            evidence=[{"text": source[:2000], "basis": "Stored source text"}] if source else [],
            provenance=req.origin, confidence=str(req.confidence) if req.confidence is not None else None,
            model_name=analysis.model_name)
        db.add(row)
        evidence_rows.append(row)
    for decision in db.query(ProjectDecision).filter_by(project_id=analysis.project_id, analysis_id=analysis.id).all():
        db.add(KnowledgeEvidence(
            finding_id=str(uuid4()), project_id=analysis.project_id, analysis_id=analysis.id,
            decision_id=decision.id, category="recommendation" if decision.decision_source == "ai_recommendation" else "decision",
            description=decision.description, source_type="analysis", source_reference=str(analysis.id),
            evidence=[{"reason": decision.reason, "impact": decision.impact,
                       "related_requirements": decision.related_requirement_codes or []}],
            provenance="recommended" if decision.decision_source == "ai_recommendation" else "user",
            model_name=analysis.model_name))
    return evidence_rows


def list_evidence(db: Session, project_id: int, *, requirement_id: int | None = None,
                  analysis_id: int | None = None, decision_id: int | None = None, limit: int = 100):
    q = db.query(KnowledgeEvidence).filter_by(project_id=project_id)
    if requirement_id is not None:
        q = q.filter_by(requirement_id=requirement_id)
    if analysis_id is not None:
        q = q.filter_by(analysis_id=analysis_id)
    if decision_id is not None:
        q = q.filter_by(decision_id=decision_id)
    return q.order_by(KnowledgeEvidence.created_at.desc()).limit(min(max(limit, 1), 500)).all()
