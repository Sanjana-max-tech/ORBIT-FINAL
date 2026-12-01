"""Stage 1 regressions use a disposable database and mocked model calls."""
import asyncio
from importlib import import_module
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app import main
from app.core.config import settings
from app.database import session
from app.llm.ollama_client import OllamaRequestTimeout, OllamaUnavailable
from app.models import AuditEvent, Project, ProjectAnalysis, ProjectDecision, Requirement
from app.schemas.llm import UnifiedAnalysis
from app.services import observability

CREATE = "/api/v1/projects/intakes"


@pytest.fixture
def intake_api(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'intake.sqlite'}")
    session.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(session, "SessionLocal", factory)
    monkeypatch.setattr(observability, "SessionLocal", factory)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", False)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", "{}")
    monkeypatch.setattr(settings, "ORBIT_WORKSPACE_ROOT", tmp_path / "workspaces")

    async def exchange(method, path, **kwargs):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=main.app), base_url="http://test",
        ) as client:
            return await client.request(method, path, **kwargs)

    def call(method, path, **kwargs):
        return asyncio.run(exchange(method, path, **kwargs))

    yield call, exchange, factory
    engine.dispose()


def create(call, description="Build a web app for household budgets. Users can track expenses.", **kwargs):
    result = call("POST", CREATE, json={
        "submission_id": str(uuid4()), "description": description, **kwargs,
    })
    assert result.status_code == 201, result.text
    snapshot = result.json()
    return f"/api/v1/projects/{snapshot['project_id']}", snapshot


def mutation(call, path, snapshot, **body):
    result = call("POST", path, json={"expected_version": snapshot["version"], **body})
    assert result.status_code == 200, result.text
    return result.json()


def values(snapshot, field):
    return [item["text"] for item in snapshot["fields"].get(field, [])]


def approve_source(call, base, expected_version=0):
    path = base + "/intelligence/reports"
    created = call("POST", path + "/generate", json={"expected_version": expected_version})
    assert created.status_code == 201, created.text
    submitted = mutation(call, path + "/submit", created.json())
    return mutation(call, path + "/approve", submitted)


@pytest.mark.parametrize("description, mode, project_type, domain", [
    ("Build a web app for household budgets. Users can track expenses.", "quick", "web application", "Finance"),
    ("Build a college management portal. Students can register for courses.", "professional", "web application", "Education"),
    ("Build an AI chatbot. Customers can ask about orders.", "quick", "AI application", "Other"),
    ("Build a desktop application. It must operate offline. Users can manage inventory.", "quick", "desktop application", "Other"),
    ("Build a multi-tenant SaaS platform. Teams can store reports.", "professional", "SaaS platform", "Other"),
    ("Build a mobile app and a web app. Teams can review reports.", "quick", "hybrid application", "Other"),
    ("Build a marketing website. Visitors can browse products.", "quick", "website", "Other"),
    ("Build a REST API service. Clients can fetch invoices.", "quick", "API/backend system", "Other"),
    ("Build a data platform. Staff can import data.", "quick", "data platform", "Other"),
    ("Build an automation system. Staff can schedule imports.", "quick", "automation system", "Other"),
    ("Build an enterprise application. Staff can manage purchase requests.", "professional", "enterprise application", "Enterprise"),
])
def test_classification_and_mode(intake_api, description, mode, project_type, domain):
    call, _, _ = intake_api
    _, draft = create(call, description, mode=mode)
    assert values(draft, "project_type") == [project_type]
    assert values(draft, "domain") == [domain]
    assert draft["fields"]["project_type"][0]["evidence"]
    assert len(draft["questions"]) <= (3 if mode == "quick" else 8)
    assert values(draft, "objectives")
    assert values(draft, "features")
    assert draft["complexity_factors"]
    if "tenant" in description:
        assert {"security", "deployment"} <= {q["id"] for q in draft["questions"]}


def test_conflicting_technology_preserves_original_evidence(intake_api):
    call, _, _ = intake_api
    description = "Build a desktop app. Users can save notes. It must work fully offline and use Firebase. Build the backend using Spring Boot and MySQL, avoid PostgreSQL."
    base, draft = create(call, description)
    assert draft["original_description"] == description
    assert set(values(draft, "technology_preferences")) == {"Spring Boot", "MySQL", "Firebase"}
    assert values(draft, "technology_restrictions") == ["PostgreSQL"]
    assert all(value["origin"] == "user_explicit" for value in draft["fields"]["technology_preferences"])
    assert draft["readiness"] == "BLOCKED"
    assert any(q["id"] == "offline_cloud" and q["priority"] == "critical" for q in draft["questions"])
    review = mutation(call, base + "/intake/review", draft)
    blocked = call("POST", base + "/intake/confirm", json={"expected_version": review["version"]})
    assert blocked.status_code == 409
    edited = call("PUT", base + "/intake", json={
        "expected_version": review["version"],
        "fields": {"technology_preferences": ["Spring Boot", "MySQL"]},
    }).json()
    assert edited["readiness"] == "READY_WITH_ASSUMPTIONS"
    assert next(q for q in edited["questions"] if q["id"] == "offline_cloud")["status"] == "resolved"
    assert edited["original_description"] == description


@pytest.mark.parametrize("description", ["", " " * 30, "x" * 12001])
def test_invalid_description(intake_api, description):
    call, _, factory = intake_api
    result = call("POST", CREATE, json={"description": description, "submission_id": str(uuid4())})
    assert result.status_code == 422
    with factory() as db:
        assert db.query(Project).count() == 0


def test_duplicate_submission_and_draft_resume(intake_api):
    call, exchange, factory = intake_api
    payload = {"submission_id": str(uuid4()), "description": "An expense tracker for households."}

    async def submit_twice():
        return await asyncio.gather(*(exchange("POST", CREATE, json=payload) for _ in range(2)))

    results = asyncio.run(submit_twice())
    assert [item.status_code for item in results] == [201, 201]
    assert results[0].json() == results[1].json()
    snapshot = results[0].json()
    resumed = call("GET", f"/api/v1/projects/{snapshot['project_id']}/intake")
    assert resumed.json() == snapshot
    assert call("POST", CREATE, json={**payload, "description": "An unrelated billing service."}).status_code == 409
    with factory() as db:
        assert db.query(Project).count() == db.query(ProjectDecision).count() == db.query(AuditEvent).count() == 1


@pytest.mark.parametrize("failure,state", [
    (OllamaRequestTimeout("test timeout"), "timeout"),
    (OllamaUnavailable("test unavailable"), "unavailable"),
    ({"objectives": 17}, "invalid"),
])
def test_provider_failure_retains_draft_and_supports_retry(intake_api, monkeypatch, failure, state):
    call, _, factory = intake_api
    base, draft = create(call)
    analyzer = AsyncMock(side_effect=[failure, UnifiedAnalysis(
        project_id=draft["project_id"], total_requirements=0, requirements=[],
    )])
    monkeypatch.setattr("app.api.routes.intake.requirement_analyzer.analyze_with_llm", analyzer)
    persisted = mutation(call, base + "/intake/analyze", draft)
    assert persisted["analysis_status"] == state
    assert persisted["original_description"] == draft["original_description"]
    assert "test timeout" not in str(persisted)
    assert mutation(call, base + "/intake/analyze", persisted)["analysis_status"] == "completed"
    assert analyzer.await_count == 2
    with factory() as db:
        assert db.query(ProjectAnalysis).count() == db.query(Requirement).count() == 0


def test_answer_maps_scope_and_reopening_is_explicit(intake_api):
    call, _, factory = intake_api
    base, draft = create(call, "A personal finance tool for households.")
    originally_open = {q["id"] for q in draft["questions"]}
    assert originally_open == {"objective", "initial_scope", "target_users"}
    answered = mutation(call, base + "/intake/questions/initial_scope", draft, answer="Record a purchase.")
    again = mutation(call, base + "/intake/questions/initial_scope", draft, answer="Record a purchase.")
    assert again == answered
    assert values(answered, "features") == ["Record a purchase."]
    assert {q["id"] for q in answered["questions"]} == originally_open
    assert next(q for q in answered["questions"] if q["id"] == "initial_scope")["status"] == "answered"
    status = mutation(call, base + "/intake/questions/target_users", answered, action="defer")
    assert "Defer users until Requirements review." in status["deferred_assumptions"]
    reopened = mutation(call, base + "/intake/questions/initial_scope", status, action="reopen")
    assert next(q for q in reopened["questions"] if q["id"] == "initial_scope")["status"] == "open"
    assert values(reopened, "features") == []
    with factory() as db:
        assert db.query(Requirement).count() == db.query(ProjectAnalysis).count() == 0


def test_analysis_review_confirmation_handoff_and_revision(intake_api, monkeypatch):
    call, _, factory = intake_api
    base, draft = create(call, "A web application for household expenses. Build the backend using Spring Boot and MySQL.")
    extracted = UnifiedAnalysis.model_validate({
        "project_id": draft["project_id"], "objectives": ["Understand household spending."],
        "total_requirements": 0, "requirements": [],
        "clarification_questions": ["Who uses it?", "Who will use it first?", "Should we add cloud sync?"],
        "inferred_requirements": [
            {"title": "Record a purchase", "description": "Record a purchase.", "category": "functional", "evidence": "inferred"},
            {"title": "Record purchase", "description": "Record a purchase", "category": "functional", "evidence": "inferred"},
            {"title": "Cloud sync", "description": "Sync data to a cloud service.", "category": "functional", "evidence": "inferred"},
        ],
    })
    analyzer = AsyncMock(return_value=extracted)
    monkeypatch.setattr("app.api.routes.intake.requirement_analyzer.analyze_with_llm", analyzer)

    assert call("POST", base + "/analyze").status_code == 409
    analyzed = mutation(call, base + "/intake/analyze", draft)
    assert mutation(call, base + "/intake/analyze", draft) == analyzed
    assert analyzer.await_count == 1
    assert values(analyzed, "features") == ["Record a purchase.", "Sync data to a cloud service."]
    assert {q["id"] for q in analyzed["questions"]} == {"objective", "target_users", "initial_scope"}
    assert analyzed["fields"]["features"][0]["origin"] == "ai_inferred"
    analyzed = mutation(call, base + "/intake/suggestions", analyzed, action="reject",
                        field="features", text="Sync data to a cloud service.")
    analyzed = mutation(call, base + "/intake/suggestions", analyzed, action="accept",
                        field="objectives", text="Understand household spending.")
    answered = mutation(call, base + "/intake/questions/initial_scope", analyzed, answer="Record a purchase.")
    answered = mutation(call, base + "/intake/questions/target_users", answered, answer="Household members.")
    assert answered["readiness"] == "READY"
    assert call("GET", base + "/requirements").json() == []
    review = mutation(call, base + "/intake/review", answered)
    confirmed = mutation(call, base + "/intake/confirm", review)
    assert mutation(call, base + "/intake/confirm", review) == confirmed
    assert confirmed["confirmed_version"] == confirmed["version"]
    requirements = call("GET", base + "/requirements").json()
    assert [row["description"] for row in requirements] == ["Record a purchase."]
    assert requirements[0]["origin"] == "confirmed_after_clarification"
    assert call("GET", base + "/specifications/latest").status_code == 404
    context = call("GET", base + "/intelligence/context").json()["confirmed_intake"]
    assert set(context["fields"]["technology_preferences"]) == {"Spring Boot", "MySQL"}
    assert context["fields"]["users"] == ["Household members."]
    assert "Sync data" not in str(context)
    with factory() as db:
        assert db.query(ProjectAnalysis).count() == 0
        assert db.query(AuditEvent).filter_by(action="intake.confirmed").count() == 1
        baseline = db.query(ProjectDecision).filter_by(approval_status="approved").one()
        assert baseline.change_payload["question_requirement_links"] == {
            "initial_scope": requirements[0]["requirement_code"],
        }
    assert call("POST", base + "/analyze").status_code == 409
    report = approve_source(call, base)
    response = call("POST", base + "/analyze")
    assert response.status_code == 201, response.text
    assert response.json()["intelligence_report_version"] == report["version"]
    assert "Record a purchase." in str(response.json()["requirements"])
    assert "Sync data" not in str(response.json())
    assert analyzer.await_count == 1
    edited = call("PUT", base + "/intake", json={
        "expected_version": confirmed["version"], "fields": {"features": ["Categorize a purchase."]},
    }).json()
    assert edited["state"] == "DRAFT"
    assert call("GET", base + "/intelligence/context").json()["confirmed_intake"]["version"] == confirmed["version"]
    revised = mutation(call, base + "/intake/review", edited)
    updated = mutation(call, base + "/intake/confirm", revised)
    history = call("GET", base + "/intake/history").json()
    assert confirmed in history and draft in history and history[0] == updated
    previous_page = call("GET", base + f"/intake/history?before={confirmed['version']}&limit=1").json()
    assert previous_page[0]["version"] == confirmed["version"] - 1
    assert [row["description"] for row in call("GET", base + "/requirements").json()] == ["Categorize a purchase."]


def test_concurrent_updates_reject_stale_revision(intake_api):
    call, exchange, _ = intake_api
    base, draft = create(call)

    async def edit_twice():
        return await asyncio.gather(*(
            exchange("PUT", base + "/intake", json={
                "expected_version": draft["version"], "fields": {"users": [value]},
            }) for value in ["Accountants", "Families"]
        ))

    results = asyncio.run(edit_twice())
    assert sorted(response.status_code for response in results) == [200, 409]
    latest = call("GET", base + "/intake").json()
    assert latest["version"] == draft["version"] + 1
    assert latest == next(response.json() for response in results if response.status_code == 200)


def test_concurrent_confirmation_is_idempotent(intake_api):
    call, exchange, factory = intake_api
    base, draft = create(call)
    review = mutation(call, base + "/intake/review", draft)

    async def confirm_twice():
        return await asyncio.gather(*(
            exchange("POST", base + "/intake/confirm", json={"expected_version": review["version"]})
            for _ in range(2)
        ))

    results = asyncio.run(confirm_twice())
    assert [result.status_code for result in results] == [200, 200]
    assert results[0].json() == results[1].json()
    with factory() as db:
        assert db.query(Requirement).count() == 1
        assert db.query(AuditEvent).filter_by(action="intake.confirmed").count() == 1


def test_confirmation_rolls_back_when_audit_persistence_fails(intake_api, monkeypatch):
    call, _, factory = intake_api
    base, draft = create(call)
    review = mutation(call, base + "/intake/review", draft)

    def failed_audit(*args, **kwargs):
        raise SQLAlchemyError("internal error from the audit store")

    with monkeypatch.context() as patches:
        patches.setattr("app.services.intake.record_event", failed_audit)
        failure = call("POST", base + "/intake/confirm", json={"expected_version": review["version"]})
        assert failure.status_code == 503
        assert "internal error" not in failure.text
    assert call("GET", base + "/intake").json() == review
    with factory() as db:
        assert db.query(Requirement).count() == 0
        assert db.query(ProjectDecision).filter_by(approval_status="approved").count() == 0
    assert mutation(call, base + "/intake/confirm", review)["state"] == "CONFIRMED"


def test_professional_gap_limit_does_not_refill_after_an_answer(intake_api):
    call, _, _ = intake_api
    base, draft = create(call, "Multi-tenant enterprise software with external integrations and cloud deployment.",
                         mode="professional")
    ids = {question["id"] for question in draft["questions"]}
    assert len(ids) == 8
    assert len(draft["missing_information"]) > 8
    answered = mutation(call, base + "/intake/questions/objective", draft,
                        answer="Create a shared reporting system for finance teams.")
    assert {question["id"] for question in answered["questions"]} == ids


def test_project_permissions_and_legacy_compatibility(intake_api, monkeypatch):
    call, _, factory = intake_api
    base, draft = create(call)
    standard = call("POST", "/api/v1/projects/", json={"name": "Legacy project", "description": "Existing records"}).json()
    assert standard["intake_revision"] is None
    assert call("GET", f"/api/v1/projects/{standard['id']}/intake").status_code == 404
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", '{"reader":{"projects":{"*":["reader"]}},'
                        '"other":{"projects":{"999":["admin"]}},'
                        '"editor":{"projects":{"*":["editor"]}},'
                        '"approver":{"actor_id":"reviewer","projects":{"*":["approver"]}}}')
    assert call("GET", base + "/intake").status_code == 401
    assert call("PUT", base + "/intake", headers={"x-orbit-api-key": "other"}, json={
        "expected_version": draft["version"], "fields": {"users": ["Changed"]},
    }).status_code == 404
    assert call("PUT", base + "/intake", headers={"x-orbit-api-key": "reader"}, json={
        "expected_version": draft["version"], "fields": {"users": ["Changed"]},
    }).status_code == 403
    assert call("POST", base + "/intake/confirm", headers={"x-orbit-api-key": "editor"}, json={
        "expected_version": draft["version"],
    }).status_code == 403
    assert call("GET", base + "/intake", headers={"x-orbit-api-key": "reader"}).status_code == 200
    headers = {"x-orbit-api-key": "approver"}
    review = call("POST", base + "/intake/review", headers=headers, json={"expected_version": draft["version"]})
    assert review.status_code == 200
    confirmed = call("POST", base + "/intake/confirm", headers=headers,
                     json={"expected_version": review.json()["version"]})
    assert confirmed.status_code == 200
    with factory() as db:
        assert db.query(AuditEvent).filter_by(action="intake.confirmed").one().actor_id == "reviewer"


def test_intake_migration_preserves_existing_projects():
    revision = import_module("migrations.versions.0015_project_intake")
    engine = create_engine("sqlite://")
    with engine.begin() as db:
        db.execute(text("CREATE TABLE projects (id INTEGER PRIMARY KEY, name VARCHAR(150))"))
        db.execute(text("INSERT INTO projects VALUES (1, 'Existing project')"))
        with Operations.context(MigrationContext.configure(db)):
            revision.upgrade()
            revision.upgrade()
            assert db.execute(text("SELECT name, intake_revision FROM projects WHERE id=1")).one() == ("Existing project", None)
            assert inspect(db).get_indexes("projects")[0]["unique"]
            db.execute(text("UPDATE projects SET intake_submission_key='receipt', intake_revision=1 WHERE id=1"))
            with pytest.raises(RuntimeError, match="Intake projects exist"):
                revision.downgrade()
            assert db.execute(text("SELECT name FROM projects")).scalar_one() == "Existing project"
    engine.dispose()


def test_analysis_review_preserves_source_and_blocks_old_baseline(intake_api, monkeypatch):
    call, _, _ = intake_api
    base, draft = create(call)
    reviewed = mutation(call, base + "/intake/review", draft)
    original = mutation(call, base + "/intake/confirm", reviewed)
    approve_source(call, base)
    analyzer = AsyncMock(return_value=UnifiedAnalysis(project_id=draft["project_id"], total_requirements=0, requirements=[]))
    monkeypatch.setattr("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", analyzer)
    analysis = call("POST", base + "/analyze")
    assert analysis.status_code == 201, analysis.text
    payload = analysis.json()
    assert payload["intake_version"] == original["version"]
    edit = call("POST", base + f"/analyses/{payload['analysis_id']}/review", json={"analysis": payload})
    assert edit.status_code == 201, edit.text
    analysis_id = edit.json()["analysis_id"]
    assert edit.json()["intake_version"] == original["version"]
    revised = call("PUT", base + "/intake", json={"expected_version": original["version"],
                                                 "fields": {"objectives": ["Audit household spending."]}}).json()
    review = mutation(call, base + "/intake/review", revised)
    updated = mutation(call, base + "/intake/confirm", review)
    assert updated["original_description"] == original["original_description"]
    assert original in call("GET", base + "/intake/history").json()
    assert call("POST", base + f"/analyses/{analysis_id}/approve").status_code == 409
    assert call("POST", base + f"/specifications/{analysis_id}/submit").status_code == 409
    context = call("GET", base + "/intelligence/context").json()
    assert context["objectives"] == ["Audit household spending."]
    assert context["analysis_history"][0]["intake_version"] == original["version"]
    historical = call("GET", base + f"/intelligence/context?analysis_id={analysis_id}").json()
    assert historical["confirmed_intake"]["version"] == original["version"]


def test_retained_ai_suggestion_is_never_authoritative(intake_api, monkeypatch):
    call, _, _ = intake_api
    base, draft = create(call)
    result = UnifiedAnalysis.model_validate({
        "project_id": draft["project_id"], "total_requirements": 0, "requirements": [],
        "inferred_requirements": [{"title": "Offer bank syncing", "description": "Offer bank syncing.",
                                   "category": "functional", "evidence": "inferred"}],
    })
    monkeypatch.setattr("app.api.routes.intake.requirement_analyzer.analyze_with_llm", AsyncMock(return_value=result))
    analyzed = mutation(call, base + "/intake/analyze", draft)
    reviewed = mutation(call, base + "/intake/review", analyzed)
    confirmed = mutation(call, base + "/intake/confirm", reviewed)
    assert any(item["origin"] == "ai_inferred" for item in confirmed["fields"]["features"])
    assert all("bank syncing" not in row["description"] for row in call("GET", base + "/requirements").json())
    assert "bank syncing" not in str(call("GET", base + "/intelligence/context").json()["confirmed_intake"])
