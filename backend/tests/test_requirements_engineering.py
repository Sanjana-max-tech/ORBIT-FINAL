"""Managed requirements workflow. Provider calls are mocked and data is isolated."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.models import ProjectAnalysis
from app.schemas.requirement import AcceptanceCriteriaDraft

from test_managed_intake import approve_source, create, intake_api, mutation


def setup_project(call):
    base, draft = create(call, "Build a student leave portal. Students can submit leave requests.",
                         details={
                             "features": ["Students can submit leave requests.",
                                          "Only department heads can grant final approval."],
                             "users": ["Students", "Department heads"],
                             "stakeholders": ["Registrar"],
                             "objectives": ["Track and approve leave requests."],
                             "security": ["Encrypt approved leave records at rest."],
                             "operations": ["Response time should meet a documented latency target."],
                             "processes": ["Only department heads can grant final approval."],
                             "assumptions": ["Enrollment information is managed separately."],
                         })
    return base, draft


def confirm(call, base, snapshot):
    return mutation(call, base + "/intake/confirm", mutation(call, base + "/intake/review", snapshot))


def state(call, base):
    result = call("GET", base + "/requirements/engineering")
    assert result.status_code == 200, result.text
    return result.json()


def patch_requirement(call, base, row, **changes):
    trace = next(item for item in state(call, base)["traceability"] if item["id"] == row["id"])
    return call("PATCH", f"/api/v1/requirements/{row['id']}", json={"expected_revision": trace["revision"], **changes})


def criteria_for_all(call, base):
    rows = call("GET", base + "/requirements").json()
    for row in rows:
        if row["requirement_kind"] != "FR":
            continue
        text = "The system creates a leave record and displays its submission status." if "submit" in row["description"] else             "The system records final approval and displays the approving department head."
        edited = patch_requirement(call, base, row, acceptance_criteria=[{"description": text, "basis": row["description"]}])
        assert edited.status_code == 200, edited.text


def generate_srs(call, base):
    result = call("POST", base + "/specifications/generate")
    assert result.status_code == 201, result.text
    return result.json()


def approve_srs(call, base, spec):
    route = base + f"/specifications/{spec['specification_id']}"
    submitted = call("POST", route + "/submit", json={"review_note": "Scope checked."})
    assert submitted.status_code == 200, submitted.text
    approval = call("POST", route + "/approve", json={"review_note": "Verified against approved sources."})
    assert approval.status_code == 200, approval.text
    return approval.json()


def test_authoritative_generation_traceability_srs_and_architecture(intake_api):
    call, _, factory = intake_api
    base, draft = setup_project(call)
    assert call("POST", base + "/analyze").status_code == 409
    baseline = confirm(call, base, draft)
    assert call("POST", base + "/analyze").status_code == 409
    report = approve_source(call, base)
    generated = call("POST", base + "/analyze")
    assert generated.status_code == 201, generated.text
    run = generated.json()
    assert run["intake_version"] == baseline["version"]
    assert run["intelligence_report_version"] == report["version"]
    assert run["objectives"] == ["Track and approve leave requests."]
    assert any(row["requirement_kind"] == "NFR" for row in run["requirements"])
    assert any("department heads" in rule["description"] for rule in run["specification"]["business_rules"])
    assert call("POST", base + "/analyze").json()["analysis_id"] == run["analysis_id"]
    trace = state(call, base)
    assert trace["validation"]["status"] == "BLOCKED"
    assert any("unspecified measurement target" in warning for warning in trace["validation"]["warnings"])
    rows = call("GET", base + "/requirements").json()
    row = next(item for item in rows if "submit" in item["description"])
    links = [item["id"] for item in trace["catalog"] if item["kind"] in {"objective", "stakeholder"}]
    saved = patch_requirement(call, base, row, priority="high", links=links)
    assert saved.status_code == 200, saved.text
    assert call("POST", base + "/analyze").status_code == 201
    assert call("GET", f"/api/v1/requirements/{row['id']}").json()["priority"] == "high"
    criteria_for_all(call, base)
    spec = generate_srs(call, base)
    assert spec["engineering"]["validation"]["status"] == "READY_WITH_WARNINGS"
    assert {reference["kind"] for entry in spec["engineering"]["traceability"] if entry["id"] == row["id"]
            for reference in entry["references"]} >= {"objective", "stakeholder", "source"}
    assert call("POST", base + f"/analyses/{spec['specification_id']}/approve").status_code == 409
    approved = approve_srs(call, base, spec)
    assert approved["status"] == "approved"
    assert approved["workflow"]["review_note"] == "Verified against approved sources."
    assert approved["intelligence_report_version"] == report["version"]
    assert state(call, base)["approved_specification"]["id"] == approved["specification_id"]
    arch = call("POST", base + "/architectures/drafts", json={"revision_summary": "Initial traceable draft.", "architecture": {
        "system": {"overview": "Leave records", "components": [{
            "component_id": "leave", "name": "Leave submission", "description": "Stores leave requests.",
            "related_requirement_ids": [row["requirement_code"]],
        }]},
    }})
    assert arch.status_code == 201, arch.text
    assert arch.json()["source_specification_id"] == approved["specification_id"]
    traced = next(item for item in state(call, base)["traceability"] if item["id"] == row["id"])
    assert traced["architecture"][0]["component"] == "Leave submission"
    assert any(item["status"] == "approved" for item in traced["specifications"])
    with factory() as db:
        record = db.get(ProjectAnalysis, approved["specification_id"])
        assert record.analysis_result["engineering"]["digest"] == approved["engineering"]["digest"]
        assert record.original_input != draft["original_description"]


def test_conflicting_roles_keep_both_statements_and_block_approval(intake_api):
    call, _, _ = intake_api
    base, draft = setup_project(call)
    confirm(call, base, draft)
    approve_source(call, base)
    item = call("POST", base + "/requirements", json={
        "title": "All users approve", "description": "All users can grant final approval.", "category": "functional",
    }).json()
    draft_srs = generate_srs(call, base)
    assert draft_srs["engineering"]["validation"]["conflicts"]
    qs = call("GET", base + "/clarifications").json()
    conflict = next(value for value in qs if value["category"] == "engineering_conflict")
    answer = call("POST", f"/api/v1/clarifications/{conflict['id']}/answer", json={"answer": "Use the department head rule."})
    assert answer.status_code == 200
    assert call("POST", f"/api/v1/clarifications/{conflict['id']}/answer", json={"answer": answer.json()["answer"]}).status_code == 200
    still_blocked = generate_srs(call, base)
    assert still_blocked["engineering"]["validation"]["conflicts"]
    assert len(call("GET", base + "/clarifications").json()) == len(qs)
    assert patch_requirement(call, base, item, retire=True).status_code == 200
    assert not generate_srs(call, base)["engineering"]["validation"]["conflicts"]


def test_criteria_are_drafts_and_measurement_questions_are_bounded(intake_api, monkeypatch):
    call, _, _ = intake_api
    base, draft = setup_project(call)
    confirm(call, base, draft)
    approve_source(call, base)
    generate_srs(call, base)
    row = next(item for item in call("GET", base + "/requirements").json() if "submit" in item["description"])
    fake = AsyncMock(return_value=SimpleNamespace(value=AcceptanceCriteriaDraft(criteria=[
        "The system stores the submitted request and returns its identifier.",
        "The system confirms submission in 12 milliseconds.",
        "The system confirms submission in 15 milliseconds.",
    ], clarification_questions=["Can we add billing?"])))
    monkeypatch.setattr("app.api.routes.requirements.get_provider", lambda: SimpleNamespace(generate_structured=fake))
    path = base + f"/requirements/{row['requirement_code']}/acceptance-criteria/generate"
    first = call("POST", path)
    assert first.status_code == 200, first.text
    assert len(first.json()["criteria"]) == len(first.json()["clarification_questions"]) == 1
    assert not call("GET", f"/api/v1/requirements/{row['id']}").json()["acceptance_criteria"]
    assert call("POST", path).json()["clarification_questions"] == []
    question = call("GET", base + "/clarifications").json()[0]
    assert question["requirement_id"] == row["id"]
    assert call("POST", f"/api/v1/clarifications/{question['id']}/answer", json={"answer": "Measure only whether the identifier appears."}).status_code == 200
    value = {key: first.json()["criteria"][0][key] for key in ("description", "basis")}
    assert patch_requirement(call, base, row, acceptance_criteria=[value]).status_code == 200
    assert call("GET", f"/api/v1/requirements/{row['id']}").json()["acceptance_criteria"] == [value]
    assert patch_requirement(call, base, row, acceptance_criteria=[]).status_code == 200
    assert call("GET", f"/api/v1/requirements/{row['id']}").json()["acceptance_criteria"] == []


def test_role_sensitive_dedup_dependency_validation_and_concurrent_edit(intake_api):
    call, exchange, _ = intake_api
    base, draft = setup_project(call)
    confirm(call, base, draft)
    approve_source(call, base)
    generate_srs(call, base)
    def new(desc):
        return call("POST", base + "/requirements", json={"title": desc.rstrip("."), "description": desc, "category": "functional"}).json()
    student, teacher = new("Students can view attendance."), new("Teachers can update attendance.")
    assert student["id"] != teacher["id"]
    assert new("Students can view attendance")["id"] == student["id"]
    url = lambda left, right: f"/api/v1/requirements/{left}/dependencies?depends_on_requirement_id={right}"
    first = call("POST", url(student["id"], teacher["id"]))
    assert first.status_code == 201
    assert call("POST", url(student["id"], teacher["id"])).json()["id"] == first.json()["id"]
    assert call("POST", url(teacher["id"], student["id"])).status_code == 409
    assert call("DELETE", f"/api/v1/requirements/{student['id']}/dependencies/{first.json()['id']}").status_code == 204
    downstream = new("Publish the attendance summary depends on Teachers can update attendance.")
    assert generate_srs(call, base)["engineering"]["dependencies"][-1]["source"] == downstream["requirement_code"]
    incomplete = new("Export the archive depends on Audit retention service.")
    issue = generate_srs(call, base)["engineering"]["validation"]["missing_dependencies"]
    assert any(value["requirement"] == incomplete["requirement_code"] and value["prerequisite"] == "audit retention service"
               for value in issue)
    trace = next(item for item in state(call, base)["traceability"] if item["id"] == student["id"])
    async def change_twice():
        return await asyncio.gather(*(exchange(
            "PATCH", f"/api/v1/requirements/{student['id']}",
            json={"expected_revision": trace["revision"], "priority": priority},
        ) for priority in ["high", "low"]))
    assert sorted(item.status_code for item in asyncio.run(change_twice())) == [200, 409]


def test_report_and_intake_change_preserve_history_and_revoke_eligibility(intake_api):
    call, _, _ = intake_api
    base, draft = setup_project(call)
    baseline = confirm(call, base, draft)
    original_report = approve_source(call, base)
    generate_srs(call, base)
    criteria_for_all(call, base)
    original_spec = approve_srs(call, base, generate_srs(call, base))
    new_report = approve_source(call, base, original_report["version"])
    view = state(call, base)
    assert view["latest_specification"]["outdated"]
    assert view["approved_specification"] is None
    assert view["impact"]["source_changed"] and view["impact"]["review_criteria_for"]
    old_path = base + f"/specifications/{original_spec['version']}"
    assert call("GET", old_path).json() == original_spec
    assert call("POST", base + "/architectures/drafts", json={"revision_summary": "Check eligibility.", "architecture": {}}).status_code == 409
    next_spec = generate_srs(call, base)
    assert next_spec["intelligence_report_version"] == new_report["version"]
    assert next_spec["version"] > original_spec["version"]
    revised = call("PUT", base + "/intake", json={
        "expected_version": baseline["version"], "fields": {"objectives": ["Track attendance and leave."]},
    }).json()
    assert not state(call, base)["latest_specification"]["outdated"]
    confirm(call, base, revised)
    assert call("POST", base + "/specifications/generate").status_code == 409
    assert call("GET", old_path).json() == original_spec


def test_specification_rejection_and_unauthorized_approval(intake_api, monkeypatch):
    call, _, _ = intake_api
    base, draft = setup_project(call)
    confirm(call, base, draft)
    approve_source(call, base)
    generate_srs(call, base)
    criteria_for_all(call, base)
    spec = generate_srs(call, base)
    route = base + f"/specifications/{spec['specification_id']}"
    assert call("POST", route + "/submit").status_code == 200
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", '''{
      "editor":{"actor_id":"editor","projects":{"*":["editor"]}},
      "agent":{"actor_type":"agent","projects":{"*":["approver"]}},
      "reviewer":{"actor_id":"reviewer","projects":{"*":["approver"]}}
    }''')
    for key in ("editor", "agent"):
        assert call("POST", route + "/approve", headers={"x-orbit-api-key": key}).status_code == 403
    reviewer = {"x-orbit-api-key": "reviewer"}
    rejected = call("POST", route + "/reject", headers=reviewer, json={"review_note": "Recheck ownership"})
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "rejected"
    assert call("POST", base + "/specifications/generate", headers=reviewer).json()["version"] > spec["version"]
