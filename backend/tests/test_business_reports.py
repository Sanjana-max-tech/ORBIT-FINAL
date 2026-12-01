"""Project intelligence workflow and source integrity tests against disposable SQLite."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.intelligence.business_analysis import build_report
from app.intelligence.intake import confirmed_context
from app.llm.ollama_client import OllamaRequestTimeout, OllamaUnavailable
from app.models import AuditEvent, ProjectAnalysis, ProjectDecision
from app.schemas.intake import IntakeSnapshot, IntakeValue
from app.schemas.llm import UnifiedAnalysis

from test_managed_intake import create, intake_api, mutation


DETAILS = {
    "business_problem": ["Staff reconcile enrollment manually."],
    "stakeholders": ["Registrar"],
    "users": ["Enrollment staff"],
    "outcomes": ["Shorter reconciliation time."],
    "processes": ["Review and reconcile new enrollments."],
    "success_metrics": ["Reconciliation time | |"],
    "scope": ["Enrollment reconciliation only."],
    "integrations": ["Campus enrollment API", "Campus enrollment API."],
    "security": ["Campus SSO"],
    "deployment": ["On-premises hosting"],
    "operations": ["Registrar signs off on changes"],
}


def confirm(call, base, draft):
    review = mutation(call, base + "/intake/review", draft)
    return mutation(call, base + "/intake/confirm", review)


def start(call):
    base, draft = create(call, "Build a web app. Users can reconcile enrollment.", details=DETAILS)
    return base, base + "/intelligence/reports", draft


def post(call, path, version, want=200, **fields):
    response = call("POST", path, json={"expected_version": version, **fields})
    assert response.status_code == want, response.text
    return response.json()


def test_report_lifecycle_and_requirements_handoff(intake_api, monkeypatch):
    call, _, factory = intake_api
    base, reports, draft = start(call)
    assert call("GET", reports).json()["confirmed_intake_version"] is None
    post(call, reports + "/generate", 0, want=409)
    baseline = confirm(call, base, draft)
    first = post(call, reports + "/generate", 0, want=201)
    assert first["intake_version"] == baseline["version"]
    assert first["business"]["business_problem"][0]["text"] == DETAILS["business_problem"][0]
    assert first["business"]["stakeholders"][0]["origin"] == "confirmed_intake"
    assert first["business"]["outcomes"][0]["text"] == DETAILS["outcomes"][0]
    assert first["feasibility"]["technical"]["status"] == "FEASIBLE_WITH_CONDITIONS"
    assert first["feasibility"]["financial"]["status"] == "INSUFFICIENT_INFORMATION"
    assert first["feasibility"]["schedule"]["status"] == "INSUFFICIENT_INFORMATION"
    missing = [item["text"] for item in first["missing_information"]]
    assert any("baseline for Reconciliation time" in item for item in missing)
    assert any("target for Reconciliation time" in item for item in missing)
    assert {item["kind"] for item in first["dependencies"]} >= {"external_api", "authentication", "infrastructure", "approval"}
    assert len([item for item in first["dependencies"] if item["kind"] == "external_api"]) == 1
    assert any(item["category"] == "security" and item["severity"] == "high" for item in first["risks"])
    assert call("GET", base + "/intelligence/context").json()["approved_intelligence"] is None

    risk_id = first["risks"][0]["id"]
    edit = call("PUT", reports + "/current", json={
        "expected_version": first["version"], "executive_summary": "Review work with the registrar.",
        "evidence": {"challenges": ["Two intake workflows require reconciliation."]},
        "risks": {risk_id: {"owner": "Registrar", "status": "monitoring"}},
    })
    assert edit.status_code == 200, edit.text
    revised = edit.json()
    assert revised["executive_summary"]["origin"] == "user_evidence"
    assert revised["risks"][0]["owner"] == "Registrar"
    assert revised["business"]["challenges"][0]["origin"] == "user_evidence"
    submitted = post(call, reports + "/submit", revised["version"], note="Ready for business review")
    post(call, reports + "/reject", submitted["version"], want=422)
    rejected = post(call, reports + "/reject", submitted["version"], note="Update operational ownership.")
    assert rejected["status"] == "REJECTED"
    assert rejected["review_note"] == "Update operational ownership."
    assert call("GET", reports + "/1").json() == first

    fresh = post(call, reports + "/generate", rejected["version"], want=201)
    assert {item["id"] for item in fresh["risks"]} == {item["id"] for item in first["risks"]}
    assert fresh["risks"][0]["owner"] == "Registrar"
    submitted = post(call, reports + "/submit", fresh["version"])
    approved = post(call, reports + "/approve", submitted["version"], note="Approved as a feasibility assessment.")
    assert approved["status"] == "APPROVED"
    assert call("GET", reports).json()["approved_report_version"] == approved["version"]
    assert call("PUT", reports + "/current", json={"expected_version": approved["version"]}).status_code == 409
    ctx = call("GET", base + "/intelligence/context").json()["approved_intelligence"]
    assert ctx["version"] == approved["version"] and ctx["intake_version"] == baseline["version"]
    assert call("GET", base + "/specifications/latest").status_code == 404

    analyzer = AsyncMock(return_value=UnifiedAnalysis(project_id=baseline["project_id"], total_requirements=0, requirements=[]))
    monkeypatch.setattr("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", analyzer)
    response = call("POST", base + "/analyze")
    assert response.status_code == 201, response.text
    assert response.json()["intelligence_report_version"] == approved["version"]
    assert response.json()["specification"]["project_overview"]["problem_statement"] == DETAILS["business_problem"][0]
    analyzer.assert_not_awaited()
    with factory() as db:
        raw = db.query(ProjectAnalysis).one().analysis_result
        assert raw["intelligence_report_version"] == approved["version"]
        assert raw["intake_version"] == baseline["version"]
        assert db.query(AuditEvent).filter_by(action="intelligence.report_approved").count() == 1


def test_new_confirmation_marks_previous_reports_outdated_without_rewriting(intake_api):
    call, _, factory = intake_api
    base, reports, draft = start(call)
    initial = confirm(call, base, draft)
    report = post(call, reports + "/generate", 0, want=201)
    submitted = post(call, reports + "/submit", report["version"])
    approved = post(call, reports + "/approve", submitted["version"])
    modified = call("PUT", base + "/intake", json={
        "expected_version": initial["version"], "fields": {
            "technology_preferences": ["PostgreSQL"], "deployment": ["Managed hosting"],
            "security": ["Campus SSO", "Encrypt stored records"], "integrations": ["Directory API"],
        },
    }).json()
    assert call("GET", reports + f"/{approved['version']}").json()["outdated"] is False
    changed = confirm(call, base, modified)
    view = call("GET", reports + f"/{approved['version']}").json()
    assert view["outdated"] and view["status"] == "APPROVED"
    impacts = {item["field"]: item for item in view["change_impact"]}
    assert "technical feasibility" in impacts["technology_preferences"]["affects"]
    assert "dependency register" in impacts["integrations"]["affects"]
    assert "risk register" in impacts["security"]["affects"]
    assert "infrastructure assumptions" in impacts["deployment"]["affects"]
    assert call("GET", base + "/intelligence/context").json()["approved_intelligence"] is None
    with factory() as db:
        stored = db.query(ProjectDecision).filter_by(
            decision_type="project_intelligence_report", approval_status="approved",
        ).one().change_payload["report"]
        assert not stored["outdated"] and stored["intake_version"] == initial["version"]
    generated = post(call, reports + "/generate", approved["version"], want=201)
    assert generated["intake_version"] == changed["version"]
    assert generated["change_impact"] == view["change_impact"]


@pytest.mark.parametrize("outcome,status", [
    (OllamaRequestTimeout("detail"), "timeout"),
    (OllamaUnavailable("detail"), "unavailable"),
    (SimpleNamespace(value={"items": "invalid"}), "invalid"),
    (SimpleNamespace(value={"items": [
        {"evidence_field": "security", "recommendation": "Validate permissions with the registrar.", "risk": "Excess access could expose enrollment data.", "category": "security"},
        {"evidence_field": "security", "recommendation": "Validate permissions with the registrar.", "risk": "Excess access could expose enrollment data.", "category": "security"},
        {"evidence_field": "unconfirmed", "recommendation": "Do not include this unsupported suggestion."},
        {"evidence_field": "security", "recommendation": "Spend $500 on access."},
    ]}), "completed"),
])
def test_ai_advice_validation_and_failures(intake_api, monkeypatch, outcome, status):
    call, _, _ = intake_api
    base, reports, draft = start(call)
    confirmed = confirm(call, base, draft)
    provider = AsyncMock(side_effect=[outcome])
    monkeypatch.setattr("app.api.routes.business_reports.get_provider",
                        lambda: SimpleNamespace(generate_structured=provider))
    report = post(call, reports + "/generate", 0, want=201, ai_assistance=True)
    assert report["ai_status"] == status
    assert report["intake_version"] == confirmed["version"]
    assert "detail" not in str(report) and "$500" not in str(report) and "unsupported suggestion" not in str(report)
    assert provider.await_count == 1
    assert call("GET", reports + "/1").status_code == 200
    if status == "completed":
        advice = [item for item in report["recommendations"] if item["origin"] == "ai_inference"]
        assert len(advice) == 1 and advice[0]["reference"].endswith("security")
        advisory_risks = [risk for risk in report["risks"] if risk["mitigation"]["origin"] == "ai_inference"]
        assert len(advisory_risks) == 1
        assert advisory_risks[0]["id"] in report["feasibility"]["technical"]["risks"]
        provider.side_effect = None
        provider.return_value = SimpleNamespace(value={"items": [{
            "evidence_field": "security", "category": "security",
            "risk": "Enrollment data may be exposed by excessive permissions.",
            "recommendation": "Review identity provider permissions with the registrar.",
        }]})
        repeated = post(call, reports + "/generate", 1, want=201, ai_assistance=True)
        new_ids = {risk["id"] for risk in repeated["risks"]}
        assert advisory_risks[0]["id"] in new_ids


def test_conflicting_technical_evidence_is_at_risk():
    snapshot = IntakeSnapshot(project_id=1, version=3, mode="professional", original_description="Unreviewed draft.",
                              fields={"deployment": [IntakeValue(text="Fully offline", origin="user_confirmed")],
                                      "technology_preferences": [IntakeValue(text="Firebase", origin="user_confirmed")]})
    ctx = SimpleNamespace(project={"name": "Fixture"}, functional_requirements=[], non_functional_requirements=[],
                          technical_requirements=[], decisions=[], dependencies=[])
    result = build_report(snapshot, confirmed_context(snapshot), ctx)
    assert result["feasibility"]["technical"].status == "AT_RISK"
    assert result["overall"] == "AT_RISK"
    assert result["risks"][0].severity == "high"


def test_report_review_permissions_and_concurrent_updates(intake_api, monkeypatch):
    from app.core.config import settings

    call, exchange, factory = intake_api
    base, reports, draft = start(call)
    confirm(call, base, draft)
    first = post(call, reports + "/generate", 0, want=201)

    async def edit_twice():
        return await asyncio.gather(*(exchange("PUT", reports + "/current", json={
            "expected_version": first["version"], "executive_summary": title,
        }) for title in ["Capacity review", "Schedule review"]))

    results = asyncio.run(edit_twice())
    assert sorted(result.status_code for result in results) == [200, 409]
    edited = next(result.json() for result in results if result.status_code == 200)
    submitted = post(call, reports + "/submit", edited["version"])
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", '''{
      "author":{"actor_id":"author","projects":{"*":["editor"]}},
      "reviewer":{"actor_id":"reviewer","projects":{"*":["approver"]}},
      "agent":{"actor_type":"agent","projects":{"*":["approver"]}},
      "outsider":{"projects":{"99999":["admin"]}}
    }''')
    payload = {"expected_version": submitted["version"]}
    for credential, expected in [("author", 403), ("agent", 403), ("outsider", 404)]:
        assert call("POST", reports + "/approve", json=payload, headers={"x-orbit-api-key": credential}).status_code == expected
    with factory() as db:
        decision = db.query(ProjectDecision).filter_by(approval_status="in_review").one()
    reviewer = {"x-orbit-api-key": "reviewer"}
    assert call("PATCH", base + f"/intelligence/decisions/{decision.id}", headers=reviewer,
                json={"approval_status": "approved"}).status_code == 409
    assert call("POST", reports + "/approve", json=payload, headers=reviewer).json()["reviewer"] == "reviewer"
