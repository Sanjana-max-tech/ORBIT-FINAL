"""Architecture contracts and governance over an isolated managed project."""
import asyncio
import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from jsonschema import Draft202012Validator

from app.core.config import settings
from app.intelligence.architecture_artifacts import diagrams_for
from app.intelligence.architecture_readiness import architecture_scope, assess_design
from app.llm.ollama_client import OllamaRequestTimeout
from app.llm.provider import GenerationResult
from app.mcp.context import mcp_access
from app.mcp.tools import architecture as mcp_architecture
from app.models import AuditEvent, ImplementationPlan, ImplementationTask
from app.models.workforce import WorkforceActiveAssignment, WorkforceAssignment, WorkforceEmployee
from app.schemas.architecture import ArchitectureDocument
from app.services.architecture_generation import architectural_drivers
from test_managed_intake import approve_source, intake_api
from test_requirements_engineering import approve_srs, confirm, criteria_for_all, generate_srs, patch_requirement, setup_project, state


def example_design(codes):
    authorization = {"id": "SEC-LEAVE", "name": "Leave access", "policy": "Students can access only their own requests. Department heads can approve.",
                     "related_requirement_ids": codes}
    return {
        "system": {"overview": "Review and store student leave requests.", "application_type": "Leave portal",
                   "architectural_style": "Modular monolith",
                   "components": [{"component_id": "COMP-LEAVE", "name": "Leave request handler", "description": "Store and approve requests.",
                                   "responsibilities": ["Validate and persist leave requests"], "related_requirement_ids": codes,
                                   "requirement_coverage": dict.fromkeys(codes, "Validate and persist leave requests")}]},
        "modules": [{"id": "MOD-LEAVE", "name": "Leave module", "description": "Own the leave workflow.",
                     "interfaces": ["INT-LEAVE"], "data_ownership": ["ENT-LEAVE"], "related_requirement_ids": codes}],
        "placements": [{"component_id": "COMP-LEAVE", "module_id": "MOD-LEAVE", "component_type": "application service",
                        "runtime_boundary": "Application process", "provided_interfaces": ["INT-LEAVE"]}],
        "interfaces": [{"id": "INT-LEAVE", "name": "Leave submission", "owner_component_id": "COMP-LEAVE",
                        "contract": "Validate and record a request from an authorized student.", "related_requirement_ids": codes}],
        "apis": [{"api_id": "API-LEAVE", "owner_component_id": "COMP-LEAVE", "method": "POST", "endpoint": "/leave",
                  "purpose": "Submit a leave request", "authorization_requirements": "Student opens a request for their own account.",
                  "authorization_control_id": "SEC-LEAVE", "entity_ids": ["ENT-LEAVE"], "related_requirement_ids": codes,
                  "request_schema": {"type": "object", "required": ["reason"], "properties": {"reason": {"type": "string"}}},
                  "response_schema": {"type": "object", "properties": {"request_id": {"type": "integer"}}},
                  "error_responses": {"401": "Authentication required", "403": "Request forbidden", "422": "Invalid reason"},
                  "validation_rules": ["Require a reason."]}],
        "database": {"selection": "MySQL", "justification": "Transactional requests and approval state.",
                     "entities": [{"entity_id": "ENT-LEAVE", "name": "Leave Request", "primary_keys": ["request_id"],
                                   "data_owner": "MOD-LEAVE", "sensitivity": "internal", "related_requirement_ids": codes,
                                   "attributes": [{"name": "request_id", "data_type": "integer", "nullable": False},
                                                  {"name": "owner_id", "data_type": "integer", "nullable": False},
                                                  {"name": "reason", "data_type": "text"}]}]},
        "security": {"authentication": ["Require a signed session."], "authorization": ["Check leave ownership."],
                     "role_permissions": ["Department heads decide final approval."], "data_protection": ["Protect durable leave records."],
                     "input_validation": ["Reject blank reasons."], "api_security": ["Check CSRF tokens for browser mutations."],
                     "secret_management": ["Load the session signing key from the deployment secret store."],
                     "trust_boundaries": ["Browser, application and private database."],
                     "threat_considerations": ["Cross-account leave history access."]},
        "security_controls": [authorization],
        "deployment": {"topology": "Docker application with a private MySQL service.",
                       "runtime_requirements": ["Application container and MySQL"], "environment_configuration": ["DATABASE_URL"],
                       "database_deployment": "Isolated durable volume", "scaling_considerations": ["Reassess using observed queue depth."],
                       "monitoring_recommendations": ["Alert when the database is unavailable."]},
        "runtime_services": [
            {"id": "RUN-APP", "name": "Leave application", "kind": "application", "component_ids": ["COMP-LEAVE"],
             "dependencies": ["RUN-DB"], "environments": ["local", "production"], "network_boundary": "Browser-facing gateway",
             "secret_references": ["SESSION_SIGNING_KEY"], "health_check": "Check database readiness.",
             "failure_behavior": "Return an unavailable response while dependencies are unhealthy.", "related_requirement_ids": codes},
            {"id": "RUN-DB", "name": "MySQL", "kind": "database", "environments": ["local", "production"],
             "network_boundary": "Private application network", "storage": "Persistent volume",
             "health_check": "Check connectivity and readiness.", "failure_behavior": "Escalate failures before accepting writes."},
        ],
        "operational_controls": [
            {"id": f"OPS-{kind}", "name": kind.replace("_", " ").title(), "kind": kind, "description": text,
             "responsibility": "Operations team", "service_ids": ["RUN-APP", "RUN-DB"], "related_requirement_ids": codes}
            for kind, text in {
                "logging": "Record request IDs and status without leave reasons.", "health": "Check service and database health.",
                "error_monitoring": "Alert owners on sustained errors.", "maintenance": "Review and apply dependency patches.",
                "incident_response": "Operations owns triage and escalates data incidents.",
                "metrics": "Track response latency and request errors.", "backup": "Keep tested backups of the leave data.",
                "recovery": "Rehearse database restores and confirm recovery targets with owners.",
            }.items()
        ],
        "integrations": [],
        "decisions": [{"decision_id": "ADR-LEAVE", "title": "Deploy one application service", "context": "Single leave workflow.",
                       "decision": "Modular monolith", "rationale": "Independent deployability is outside approved scope.",
                       "alternatives_considered": ["Separate workflow service"], "consequences": ["Operate one deployable application."],
                       "related_requirement_ids": codes, "status": "accepted", "decision_source": "user_decision"}],
        "api_auth_scheme": "session_cookie", "session_cookie_name": "leave_session",
    }


def section_response(section, design, *, role=None, action="Manage owned records"):
    if section == "application":
        modules = [{**item, "data_ownership": []} for item in design["modules"]]
        placements = [{key: value for key, value in item.items() if key != "provided_interfaces"}
                      for item in design["placements"]]
        return {"modules": modules, "placements": placements, "interfaces": design["interfaces"]}
    if section == "data":
        return {"database": design["database"]}
    if section == "api":
        return {"apis": [{
            **{key: value for key, value in item.items() if key != "authorization_control_id"},
            "request_schema": json.dumps(item["request_schema"]) if item.get("request_schema") else None,
            "response_schema": json.dumps(item["response_schema"]),
            "path_parameters": [{"name": name, "schema_json": json.dumps(value)}
                                for name, value in item.get("path_parameters", {}).items()],
            "error_responses": [{"status_code": code, "description": value}
                                for code, value in item.get("error_responses", {}).items()],
        } for item in design["apis"]], "integrations": design["integrations"],
                "api_conventions": [{
                    "id": "REST-DESIGN", "name": "Resource and response conventions",
                    "api_ids": [item["api_id"] for item in design["apis"]],
                    "resources": "Use collection paths for requests and identifiers for individual records.",
                    "methods": "Use POST to create and GET to read without mutating records.",
                    "responses_and_errors": "Return typed success responses and documented authentication and validation errors.",
                    "related_requirement_ids": sorted({code for item in design["apis"] for code in item["related_requirement_ids"]}),
                }]}
    if section == "security":
        entity_ids = sorted({value for api in design["apis"] for value in api["entity_ids"]})
        owners = sorted({api["owner_component_id"] for api in design["apis"]})
        controls = [{**item, "permission_ids": ["PERM-OWNER"], "entity_ids": entity_ids,
                     "enforcement_component_ids": owners, "ownership_rules": [
                         {"entity_id": identifier, "owner_attribute": "owner_id", "subject": "authenticated_principal",
                          "rule": "Compare the record owner to the authenticated principal."} for identifier in entity_ids
                     ]} for item in design["security_controls"]]
        return {"security_controls": controls, "api_auth_scheme": design["api_auth_scheme"],
                "security": design["security"],
                "permissions": [{"id": "PERM-OWNER", "name": action, "action": action, "role": role,
                                 "description": "Allow the approved actor to manage records within their scope.",
                                 "related_requirement_ids": controls[0]["related_requirement_ids"]}],
                "session_cookie_name": design["session_cookie_name"],
                "api_authorization": [{"api_id": item["api_id"], "control_id": item["authorization_control_id"]}
                                      for item in design["apis"] if item.get("authorization_control_id")]}
    if section == "deployment":
        return {"runtime_services": design["runtime_services"], "deployment": design["deployment"]}
    if section == "operations":
        return {"operational_controls": design["operational_controls"]}
    raise AssertionError(section)


def mock_architecture_provider(*, details_error=None, messages=None, mode="local"):
    requirement_codes = []
    async def generate(**request):
        prompt = request["prompt"]
        operation = request["operation"]
        if messages is not None:
            messages[operation] = prompt
        if operation == "architecture_generation":
            requirement_codes[:] = [item["requirement_id"] for item in json.loads(prompt)["requirements"]]
            design = example_design(requirement_codes)
            raw = {key: design[key] for key in ("system", "security", "deployment", "decisions")}
        else:
            payload = json.loads(prompt)
            section = payload["section"]
            if details_error and section == "data":
                raise details_error
            role = next(iter(payload["srs"].get("user_roles", [])), {})
            raw = section_response(section, example_design(requirement_codes), role=role.get("name"),
                                   action=next(iter(role.get("permissions", [])), "Manage owned records"))
        return GenerationResult(request["schema"].model_validate(raw), mode, "fixture",
                                raw_text=json.dumps(raw) if mode == "local" else None)
    return SimpleNamespace(provider=mode, model="fixture", policy=SimpleNamespace(mode=mode, cloud_enabled=mode != "local",
                           allow_cloud_fallback=False, allow_degraded=True), generate_structured=generate, last_response=None)

def approved_project(call):
    base, draft = setup_project(call)
    baseline = confirm(call, base, draft)
    report = approve_source(call, base)
    assert call("POST", base + "/analyze").status_code == 201
    criteria_for_all(call, base)
    traces = state(call, base)
    objective = next(item["id"] for item in traces["catalog"] if item["kind"] == "objective")
    requirement = next(item for item in call("GET", base + "/requirements").json() if item["requirement_kind"] == "FR")
    assert patch_requirement(call, base, requirement, links=[objective]).status_code == 200
    return base, baseline, report, approve_srs(call, base, generate_srs(call, base)), requirement


def generated(call, base):
    result = call("POST", base + "/architectures/generate")
    assert result.status_code == 201, result.text
    design = result.json()
    assert design["validation"]["ready_for_review"], design["validation"]
    return design


def test_durable_generation_resumes_the_failed_section_only(intake_api, monkeypatch):
    from app.llm.ollama_client import OllamaRequestTimeout
    from app.worker import JobWorker

    call, _, factory = intake_api
    base, *_ = approved_project(call)
    provider = mock_architecture_provider()
    original = provider.generate_structured
    calls = []
    fail_operations = True

    async def generate(**request):
        operation = request["operation"]
        calls.append(operation)
        if fail_operations and operation == "architecture_section_operations":
            raise OllamaRequestTimeout("fixture timeout")
        return await original(**request)

    provider.generate_structured = generate
    monkeypatch.setattr("app.services.architecture_generation.get_provider", lambda **_: provider)
    route = base + "/architectures/generation"
    first = call("POST", route, json={})
    assert first.status_code == 202, first.text
    first_id = first.json()["job_id"]
    assert call("POST", route, json={}).json()["job_id"] == first_id
    worker = JobWorker(session_factory=factory)
    assert worker.run_once()

    paused = call("GET", route).json()
    assert paused["status"] == "failed"
    assert paused["generation"]["sections"]["operations"]["status"] == "failed"
    assert "checkpoints" not in paused and "internal_output" not in paused
    assert call("GET", base + "/architectures").json() == []

    calls.clear()
    fail_operations = False
    second = call("POST", route, json={"resume_job_id": first_id})
    assert second.status_code == 202, second.text
    assert second.json()["job_id"] != first_id
    assert worker.run_once()
    assert calls == ["architecture_section_operations"]
    result = call("GET", route).json()
    assert result["status"] == "completed"
    assert result["generation"]["sections"]["core"]["reused"]
    assert result["generation"]["validation_status"] == "ready_for_review", result
    saved = call("GET", base + "/architectures").json()
    assert len(saved) == 1 and saved[0]["status"] == "draft"


def test_architecture_resume_rejects_changed_approved_decisions(intake_api):
    from app.models import ProjectDecision

    call, _, factory = intake_api
    base, *_ = approved_project(call)
    route = base + "/architectures/generation"
    original = call("POST", route, json={}).json()
    job_id = original["job_id"]
    assert call("POST", base + f"/jobs/{job_id}/cancel").json()["status"] == "cancelled"
    with factory() as db:
        db.add(ProjectDecision(project_id=original["project_id"], decision_type="architecture",
                               description="Keep a single application boundary.", decision_source="user",
                               approval_status="approved"))
        db.commit()
    result = call("POST", route, json={"resume_job_id": job_id})
    assert result.status_code == 409
    assert call("GET", base + "/architectures").json() == []


def test_managed_generation_review_change_impact_and_planning(intake_api, monkeypatch):
    call, exchange, factory = intake_api
    messages = {}
    monkeypatch.setattr("app.services.architecture_generation.get_provider", lambda **_: mock_architecture_provider(messages=messages))
    monkeypatch.setattr("app.api.routes.allocation.OllamaClient.list_models", no_models)
    base, baseline, report, spec, requirement = approved_project(call)
    drafts = base + "/architectures"
    assert call("GET", drafts + "/planning-handoff").json()["architecture"] is None
    assert call("POST", base + "/allocation-plan").status_code == 409
    design = generated(call, base)
    route = f"/api/v1/architectures/{design['id']}"
    receipt = design["validation"]["source"]
    assert receipt["specification_id"] == spec["specification_id"]
    assert receipt["intake_version"] == baseline["version"]
    assert receipt["intelligence_report_version"] == report["version"]
    assert receipt["requirement_fingerprint"] == spec["engineering"]["digest"]
    assert list(messages) == ["architecture_generation", *(
        f"architecture_section_{name}" for name in ("application", "data", "api", "security", "deployment", "operations")
    )]
    assert baseline["original_description"] not in messages["architecture_generation"]
    assert "approved_intelligence" not in json.loads(messages["architecture_generation"])
    assert "acceptance_criteria" not in json.loads(messages["architecture_generation"])["requirements"][0]
    assert design["decisions"][0]["status"] == "proposed"
    assert design["architecture"]["drivers"]
    assert design["architecture"]["modules"][0]["id"] == "MOD-LEAVE"
    assert design["architecture"]["system"]["components"][0]["provided_interfaces"] == ["INT-LEAVE"]
    assert design["validation"]["traceability"][requirement["requirement_code"]]["objectives"]
    assert {item["diagram_type"] for item in design["diagrams"]} == {"system", "component", "database", "deployment", "sequence"}
    paths = design["validation"]["api_contract"]["paths"]
    assert paths["/leave"]["post"]["security"] == [{"applicationAuth": []}]
    Draft202012Validator.check_schema(paths["/leave"]["post"]["requestBody"]["content"]["application/json"]["schema"])

    assert call("POST", route + "/submit", json={"review_note": "Checked modules and boundaries."}).status_code == 200
    assert call("POST", base + "/allocation-plan", json={"architecture_id": design["id"]}).status_code == 409
    project_id = design["project_id"]
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "stage4-fixture-reader": {"actor_id": "reader", "projects": {str(project_id): ["reader"]}},
        "stage4-fixture-agent": {"actor_id": "agent", "actor_type": "agent", "projects": {str(project_id): ["approver"]}},
    }))
    with monkeypatch.context() as strict:
        strict.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
        for key in ("stage4-fixture-reader", "stage4-fixture-agent"):
            assert call("POST", route + "/approve", headers={"X-Orbit-Api-Key": key}).status_code == 403

    async def decide_twice():
        return await asyncio.gather(*(exchange("POST", route + "/approve") for _ in range(2)))
    assert sorted(item.status_code for item in asyncio.run(decide_twice())) == [200, 409]
    approved = call("GET", route).json()
    assert approved["review_note"] == "Checked modules and boundaries."
    handoff = call("GET", drafts + "/planning-handoff").json()["architecture"]
    assert handoff["architecture_id"] == design["id"] and handoff["design"]["apis"]
    assert call("POST", base + "/allocation-plan", json={"architecture_id": design["id"] + 10}).status_code == 409
    plan = call("POST", base + "/allocation-plan", json={"architecture_id": design["id"]})
    assert plan.status_code == 200, plan.text
    assert plan.json()["architecture"]["architecture_id"] == design["id"]
    assert any("COMP-LEAVE" in item["required_input"] for item in plan.json()["tasks"])
    managed = plan.json()
    assert managed["status"] == "draft"
    assert managed["planning"]["source_current"] is True
    assert managed["planning"]["milestones"]
    assert managed["planning"]["critical_path"]
    task_ids = [task["task_id"] for task in managed["tasks"]]
    assert len(task_ids) == len(set(task_ids))
    assert all(task["task_id"] not in task["dependencies"]
               and set(task["dependencies"]) <= set(task_ids)
               and task["acceptance_criteria"]
               and task["estimated_effort"]["maximum_hours"] >= task["estimated_effort"]["minimum_hours"]
               for task in managed["tasks"])
    assert set(managed["planning"]["critical_path"]["critical_path"]) <= set(task_ids)
    assert managed["planning"]["validation"]["ready"] is True
    assert {item["type"] for item in managed["planning"]["dependencies"]} >= {"database", "infrastructure", "authentication"}
    assert managed["architecture"]["architecture_version"] == design["version"]
    assert all(set(milestone["task_ids"]) <= set(task_ids) for milestone in managed["planning"]["milestones"])
    risk_ids = [risk["id"] for risk in managed["planning"]["risks"]]
    assert len(risk_ids) == len(set(risk_ids))
    assert all({"category", "likelihood", "impact", "severity", "status", "evidence", "mitigation"} <= risk.keys()
               for risk in managed["planning"]["risks"])
    assert managed["tasks"][0]["recommendation"]["human_approval_required"] is True
    assert managed["tasks"][0]["estimated_effort"]["minimum_hours"] > 0
    assert call("GET", base + "/allocation-handoff").json() == {"required": True, "plan": None}
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "stage4-fixture-reader": {"actor_id": "reader", "projects": {str(project_id): ["reader"]}},
        "stage4-fixture-agent": {"actor_id": "agent", "actor_type": "agent", "projects": {str(project_id): ["approver"]}},
        "stage5-fixture-reviewer": {"actor_id": "reviewer", "projects": {str(project_id): ["editor", "approver"]}},
    }))
    reviewer_headers = {"X-Orbit-Api-Key": "stage5-fixture-reviewer"}
    first_task = managed["tasks"][0]
    saved = call("PATCH", base + f"/implementation-plans/{managed['plan_id']}", json={
        "expected_revision": managed["planning"]["edit_revision"],
        "tasks": {first_task["task_id"]: {"title": "Reviewed " + first_task["name"]}},
    }, headers=reviewer_headers)
    assert saved.status_code == 200, saved.text
    assert saved.json()["planning"]["edit_revision"] == managed["planning"]["edit_revision"] + 1
    assert call("PATCH", base + f"/implementation-plans/{managed['plan_id']}", json={
        "expected_revision": managed["planning"]["edit_revision"], "title": "stale edit",
    }, headers=reviewer_headers).status_code == 409
    review_url = base + f"/implementation-plans/{managed['plan_id']}"
    revision = saved.json()["planning"]["edit_revision"]
    submitted = call("POST", review_url + "/submit", json={"expected_revision": revision}, headers=reviewer_headers)
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "in_review"
    assert call("POST", review_url + "/approve", json={"expected_revision": revision},
                headers={"X-Orbit-Api-Key": "stage4-fixture-reader"}).status_code == 403
    assert call("POST", review_url + "/approve", json={"expected_revision": revision},
                headers={"X-Orbit-Api-Key": "stage4-fixture-agent"}).status_code == 403
    rejected_plan = call("POST", review_url + "/reject", json={"expected_revision": revision, "note": "Clarify the task wording."}, headers=reviewer_headers)
    assert rejected_plan.status_code == 200 and rejected_plan.json()["status"] == "rejected"
    resubmitted = call("POST", review_url + "/submit", json={"expected_revision": revision}, headers=reviewer_headers)
    assert resubmitted.status_code == 200 and resubmitted.json()["status"] == "in_review"
    approved_plan = call("POST", review_url + "/approve", json={"expected_revision": revision, "note": "Plan reviewed."}, headers=reviewer_headers)
    assert approved_plan.status_code == 200, approved_plan.text
    assert approved_plan.json()["status"] == "approved"
    assert call("PATCH", base + f"/implementation-plans/{managed['plan_id']}", json={
        "expected_revision": revision, "title": "must stay immutable",
    }, headers=reviewer_headers).status_code == 409
    allocation_handoff = call("GET", base + "/allocation-handoff").json()
    assert allocation_handoff["required"] is True
    assert allocation_handoff["plan"]["plan_id"] == managed["plan_id"]
    assert allocation_handoff["plan"]["status"] == "approved"
    allocation_decision = call("PATCH", base + f"/allocation-plan/tasks/{first_task['task_id']}/decision",
        json={"plan_id": managed["plan_id"], "status": "approved"}, headers=reviewer_headers)
    assert allocation_decision.status_code == 200, allocation_decision.text
    assert call("GET", base + f"/allocation-plans/{managed['plan_id']}").json()["status"] == "approved"
    repeated = call("POST", base + "/allocation-plan", json={"architecture_id": design["id"]})
    assert repeated.status_code == 200 and repeated.json()["plan_id"] == managed["plan_id"]

    monkeypatch.setattr(mcp_architecture, "SessionLocal", factory)
    with pytest.raises(HTTPException) as denied:
        mcp_architecture.get_project_architecture(project_id)
    assert denied.value.status_code == 401
    with mcp_access(api_key="stage4-fixture-reader"):
        assert mcp_architecture.get_project_architecture(project_id)["architecture"]["id"] == design["id"]

    revised = call("POST", route + "/revise", json={"change_summary": "Refresh diagram notes."})
    assert revised.status_code == 201, revised.text
    assert revised.json()["version"] == design["version"] + 1
    assert call("GET", route).json() == approved
    revised_route = f"/api/v1/architectures/{revised.json()['id']}"
    assert call("POST", revised_route + "/submit").status_code == 200
    assert patch_requirement(call, base, requirement, priority="high").status_code == 200
    outdated = call("GET", route).json()
    assert outdated["status"] == "approved" and not outdated["source_current"]
    assert outdated["change_impact"]["changed"] == [requirement["requirement_code"]]
    for group in ("components", "apis", "entities", "security_controls", "runtime_services", "decisions"):
        assert outdated["change_impact"]["affected"][group]
    assert call("POST", revised_route + "/approve").status_code == 409
    assert call("POST", base + "/allocation-plan").status_code == 409
    assert call("POST", drafts + "/generate").status_code == 409
    rejection = call("POST", revised_route + "/reject", json={"review_note": "The approved requirements changed."})
    assert rejection.status_code == 200 and rejection.json()["status"] == "rejected"
    with mcp_access(api_key="stage4-fixture-reader"):
        assert not mcp_architecture.get_project_architecture(project_id)["found"]
        assert mcp_architecture.get_project_architecture(project_id, version=1)["architecture"]["source_current"] is False
    assert call("GET", base + "/allocation-plans").json()[0]["architecture"]["architecture_id"] == design["id"]
    with factory() as db:
        assert db.query(AuditEvent).filter_by(project_id=project_id, action="architecture.approved").count() == 1


def test_submitted_plan_cannot_be_approved_after_architecture_changes(intake_api, monkeypatch):
    call, _, factory = intake_api
    monkeypatch.setattr("app.services.architecture_generation.get_provider", lambda **_: mock_architecture_provider())
    base, *_ = approved_project(call)
    design = generated(call, base)
    architecture_url = f"/api/v1/architectures/{design['id']}"
    assert call("POST", architecture_url + "/submit").status_code == 200
    assert call("POST", architecture_url + "/approve").status_code == 200

    project_id = design["project_id"]
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "planning-reviewer": {"actor_id": "reviewer", "projects": {str(project_id): ["editor", "approver"]}},
    }))
    headers = {"X-Orbit-Api-Key": "planning-reviewer"}
    first = call("POST", base + "/allocation-plan", json={"architecture_id": design["id"]})
    assert first.status_code == 200, first.text
    first_plan = first.json()
    task_codes = {task["task_id"] for task in first_plan["tasks"]}
    assert len(task_codes) == len(first_plan["tasks"])
    submitted = call("POST", base + f"/implementation-plans/{first_plan['plan_id']}/submit",
                     json={"expected_revision": first_plan["planning"]["edit_revision"]}, headers=headers)
    assert submitted.status_code == 200
    approved = call("POST", base + f"/implementation-plans/{first_plan['plan_id']}/approve",
                    json={"expected_revision": first_plan["planning"]["edit_revision"]}, headers=headers)
    assert approved.status_code == 200

    with factory() as db:
        original_plan = db.query(ImplementationPlan).filter_by(public_id=first_plan["plan_id"]).one()
        original_tasks = (db.query(ImplementationTask).filter_by(plan_id=original_plan.id)
                          .order_by(ImplementationTask.execution_order).all())
        completed_task, active_task = original_tasks[:2]
        completed_task.task_status = "completed"
        active_task.task_status = "in_progress"
        employee = WorkforceEmployee(name="Planning regression fixture", skills=["backend"], weekly_capacity=40)
        db.add(employee)
        db.flush()
        assignment = WorkforceAssignment(task_id=active_task.id, employee_id=employee.id,
            start_date=date.today(), end_date=date.today() + timedelta(days=3), estimated_hours=4,
            status="in_progress")
        db.add(assignment)
        db.flush()
        db.add(WorkforceActiveAssignment(task_id=active_task.id, assignment_id=assignment.id))
        completed_code, active_code = completed_task.task_code, active_task.task_code
        completed_id, active_id, assignment_id = completed_task.id, active_task.id, assignment.id
        db.commit()

    second_arch = call("POST", architecture_url + "/revise", json={"change_summary": "Clarify the runtime boundaries."})
    assert second_arch.status_code == 201, second_arch.text
    second_arch_url = f"/api/v1/architectures/{second_arch.json()['id']}"
    assert second_arch.json()["version"] == design["version"] + 1
    assert call("POST", second_arch_url + "/submit").status_code == 200
    assert call("POST", second_arch_url + "/approve").status_code == 200

    second_plan_response = call("POST", base + "/allocation-plan", json={"architecture_id": second_arch.json()["id"]})
    assert second_plan_response.status_code == 200, second_plan_response.text
    second_plan = second_plan_response.json()
    assert second_plan["plan_id"] != first_plan["plan_id"]
    assert second_plan["architecture"]["architecture_id"] == second_arch.json()["id"]
    assert second_plan["revision"] == first_plan["revision"] + 1
    assert {task["task_id"] for task in second_plan["tasks"]} == task_codes
    next_tasks = {task["task_id"]: task for task in second_plan["tasks"]}
    assert next_tasks[completed_code]["task_status"] == "completed"
    assert next_tasks[active_code]["prior_execution"]["task_record_id"] == active_id
    assert next_tasks[active_code]["prior_execution"]["status"] == "in_progress"
    submit_second = call("POST", base + f"/implementation-plans/{second_plan['plan_id']}/submit",
                         json={"expected_revision": second_plan["planning"]["edit_revision"]}, headers=headers)
    assert submit_second.status_code == 200
    approve_second = call("POST", base + f"/implementation-plans/{second_plan['plan_id']}/approve",
                          json={"expected_revision": second_plan["planning"]["edit_revision"]}, headers=headers)
    assert approve_second.status_code == 200
    reassignment_guard = call("POST", base + f"/workforce/tasks/{next_tasks[active_code]['task_record_id']}/assign",
        json={"employee_id": 9999, "start_date": str(date.today()),
              "end_date": str(date.today() + timedelta(days=3)), "estimated_hours": 4}, headers=headers)
    assert reassignment_guard.status_code == 409
    assert "earlier version" in reassignment_guard.json()["detail"]
    with factory() as db:
        old_assignment = db.get(WorkforceAssignment, assignment_id)
        old_assignment.status = "completed"
        db.get(ImplementationTask, active_id).task_status = "completed"
        db.delete(db.get(WorkforceActiveAssignment, active_id))
        db.commit()
    completed_guard = call("POST", base + f"/workforce/tasks/{next_tasks[active_code]['task_record_id']}/assign",
        json={"employee_id": 9999, "start_date": str(date.today()),
              "end_date": str(date.today() + timedelta(days=3)), "estimated_hours": 4}, headers=headers)
    assert completed_guard.status_code == 409
    assert "already complete" in completed_guard.json()["detail"]

    third_arch = call("POST", second_arch_url + "/revise", json={"change_summary": "Update the data boundary."})
    assert third_arch.status_code == 201, third_arch.text
    third_arch_url = f"/api/v1/architectures/{third_arch.json()['id']}"
    assert call("POST", third_arch_url + "/submit").status_code == 200
    assert call("POST", third_arch_url + "/approve").status_code == 200
    stale_approval = call("POST", base + f"/implementation-plans/{second_plan['plan_id']}/approve",
                          json={"expected_revision": second_plan["planning"]["edit_revision"]}, headers=headers)
    assert stale_approval.status_code == 409
    assert call("GET", base + "/allocation-handoff").json() == {"required": True, "plan": None}
    assert call("GET", base + f"/allocation-plans/{first_plan['plan_id']}").json()["status"] == "approved"
    assert call("GET", base + f"/allocation-plans/{second_plan['plan_id']}").status_code == 200
    history = call("GET", base + f"/workforce/assignments/{assignment_id}/history", headers=headers)
    assert history.status_code == 200, history.text
    summary = call("GET", base + "/workforce/summary", headers=headers)
    assert summary.status_code == 200 and summary.json()["unassigned_task_count"] == 0


async def no_models(_client):
    return []


@pytest.mark.parametrize("error", [OllamaRequestTimeout("timeout"), ValueError("invalid")])
def test_managed_section_failures_save_an_incomplete_draft(intake_api, monkeypatch, error):
    call, _, _ = intake_api
    base, *_ = approved_project(call)
    monkeypatch.setattr("app.services.architecture_generation.get_provider", lambda **_: mock_architecture_provider(details_error=error))
    response = call("POST", base + "/architectures/generate")
    assert response.status_code == 201, response.text
    draft = response.json()
    statuses = draft["validation"]["source"]["generation_sections"]
    assert draft["status"] == "draft"
    assert statuses["application"]["status"] == "completed"
    assert statuses["data"]["status"] == "failed"
    assert not draft["validation"]["ready_for_review"]
    assert call("POST", f"/api/v1/architectures/{draft['id']}/submit").status_code == 409


def test_managed_gemini_structured_core_preserves_database_deployment(intake_api, monkeypatch):
    call, _, _ = intake_api
    base, *_ = approved_project(call)
    monkeypatch.setattr("app.services.architecture_generation.get_provider", lambda **_: mock_architecture_provider(mode="gemini"))
    design = generated(call, base)
    assert design["architecture"]["deployment"]["database_deployment"] == "Isolated durable volume"
    assert design["validation"]["api_contract"]["paths"]["/leave"]["post"]["operationId"] == "API-LEAVE"


def test_automated_reviewer_is_rejected_by_review_route():
    from app.api.routes.architectures import approve_architecture

    request = SimpleNamespace(state=SimpleNamespace(orbit_principal={"actor_id": "planner", "actor_type": "agent"}))
    with pytest.raises(HTTPException) as failure:
        approve_architecture(1, request, db=None)
    assert failure.value.status_code == 403


def unit_design():
    value = example_design(["FR-001", "NFR-002"])
    value["system"]["components"][0].update({key: val for key, val in value.pop("placements")[0].items() if key != "component_id"})
    for key in ("api_auth_scheme", "session_cookie_name"):
        value["security"][key] = value.pop(key)
    value["decisions"][0].update(status="proposed", decision_source="ai_proposal")
    document = ArchitectureDocument.model_validate(value)
    document.drivers, _ = architectural_drivers({"requirements": [
        {"requirement_id": "FR-001", "description": "Record a leave request.", "priority": "high"},
    ]})
    document.diagrams = diagrams_for(document)
    return document


def test_application_response_schema_requires_responsibilities_and_real_component_owners():
    from app.services.architecture_sections import STAGES, _response_schema

    design = unit_design()
    approved = example_design(["FR-001", "NFR-002"])
    schema = _response_schema(STAGES[0], design, False)
    validator = Draft202012Validator(schema)
    application = section_response("application", approved)
    assert validator.is_valid(application)
    application["interfaces"][0]["owner_component_id"] = "invented-module-id"
    assert not validator.is_valid(application)
    application = section_response("application", approved)
    application["modules"][0]["description"] = ""
    assert not validator.is_valid(application)


@pytest.mark.parametrize(("path", "value", "code"), [
    (("system", "components", 0, "required_interfaces"), ["unknown"], "unknown_design_reference"),
    (("apis", 0, "owner_component_id"), "unknown", "api_owner_missing"),
    (("apis", 0, "authorization_control_id"), None, "api_authorization_missing"),
    (("apis", 0, "response_schema"), {"type": "invented"}, "invalid_api_contract"),
    (("apis", 0, "endpoint"), "/leave/{id}", "invalid_api_contract"),
    (("apis", 0, "error_responses"), {}, "invalid_api_contract"),
    (("database", "entities", 0, "primary_keys"), ["invalid"], "invalid_primary_key"),
    (("database", "entities", 0, "foreign_keys"), [{"attribute": "reason", "target_entity": "ENT-LEAVE",
                                                   "target_attribute": "request_id"}], "invalid_foreign_key_fields"),
    (("database", "relationships"), [{"from_entity": "ENT-LEAVE", "to_entity": "ENT-LEAVE",
                                       "relationship": "several"}], "invalid_cardinality"),
    (("system", "components", 0, "related_requirement_ids"), ["NFR-002"], "component_coverage_missing"),
    (("security_controls",), [], "security_requirement_unmapped"),
    (("runtime_services", 0, "health_check"), "", "critical_service_unhealthy"),
    (("operational_controls",), [], "operational_coverage_missing"),
    (("diagrams",), [{"diagram_type": "system", "source": "flowchart LR\nUnknown --> Invented"}], "diagram_source_mismatch"),
    (("integrations",), [{"id": "INT-EXT", "name": "Calendar", "external_system": "Calendar",
                          "status": "confirmed", "evidence_reference": "invented"}], "unverified_integration"),
])
def test_managed_validation_blockers(path, value, code):
    document = unit_design()
    body = document.model_dump()
    location = body
    for key in path[:-1]:
        location = location[key]
    location[path[-1]] = value
    validation = assess_design(ArchitectureDocument.model_validate(body), UNIT_SOURCE, UNIT_REQUIREMENTS, managed=True)
    assert not validation.ready_for_review
    assert code in {item.code for item in validation.errors}


UNIT_REQUIREMENTS = {"FR-001": {"requirement_kind": "FR", "priority": "high"}, "NFR-002": {"category": "security"}}
UNIT_SOURCE = {"requirement_sources": {code: {} for code in UNIT_REQUIREMENTS}, "risk_ids": [], "confirmed_dependencies": {}}


def test_design_artifacts_derive_from_structural_records():
    document = unit_design()
    assert assess_design(document, UNIT_SOURCE, UNIT_REQUIREMENTS, managed=True).ready_for_review
    second = document.apis[0].model_copy(update={"api_id": "SECOND"})
    document.apis.append(second)
    assert "duplicate_api_endpoint" in {issue.code for issue in assess_design(document, UNIT_SOURCE, UNIT_REQUIREMENTS, managed=True).errors}
    second.endpoint = "/leave/archive"
    document.system.components[0].name = '<script> x; click C1 "https://invalid.test"'
    diagrams = diagrams_for(document)
    assert all("<script>" not in item.source and "https://" not in item.source for item in diagrams)
    assert "Leave Request" in next(item.source for item in diagrams if item.diagram_type == "database")
    assert "S1 --> S2" in next(item.source for item in diagrams if item.diagram_type == "deployment")
    assert "Client->>C1" in next(item.source for item in diagrams if item.diagram_type == "sequence")
    assert [item.title for item in diagrams if item.diagram_type == "sequence"] == ["POST /leave", "POST /leave/archive"]


def test_approved_constraints_block_conflicting_technology():
    source = {**UNIT_SOURCE, "technology_constraints": ["Avoid MySQL"],
              "deployment_constraints": ["The system must work offline."]}
    document = unit_design()
    document.deployment.topology = "The application must deploy in the cloud."
    validation = assess_design(document, source, UNIT_REQUIREMENTS, managed=True)
    assert {"restricted_technology", "offline_deployment_conflict"} <= {item.code for item in validation.errors}


def test_confirmed_and_proposed_integrations_keep_distinct_evidence():
    value = unit_design().model_dump()
    details = {"name": "Calendar", "external_system": "Calendar", "description": "Publish approved dates",
               "authentication": "Service account", "data_exchanged": ["Approved date"],
               "failure_behavior": "Queue manual reconciliation", "retry": "Retry transient errors",
               "timeout": "Set a configurable request timeout", "related_requirement_ids": ["FR-001"]}
    value["integrations"] = [{**details, "id": "INT-1", "status": "confirmed", "evidence_reference": "dep-1"},
                             {**details, "id": "INT-2", "status": "proposed"}]
    design = ArchitectureDocument.model_validate(value)
    design.diagrams = diagrams_for(design)
    source = {**UNIT_SOURCE, "confirmed_dependencies": {"dep-1": "Calendar"}}
    checked = assess_design(design, source, UNIT_REQUIREMENTS, managed=True)
    assert checked.ready_for_review
    assert checked.traceability["FR-001"]["integrations"] == ["INT-1", "INT-2"]


def test_approved_data_and_operational_requirements_need_relevant_design_mappings():
    requirements = {"FR-001": {"requirement_kind": "DATA"},
                    "NFR-002": {"requirement_kind": "NFR", "description": "Maintain tested backups."}}
    design = unit_design()
    design.database.entities[0].related_requirement_ids = []
    for control in design.operational_controls:
        control.related_requirement_ids = []
    validation = assess_design(design, UNIT_SOURCE, requirements, managed=True)
    assert {"data_requirement_unmapped", "operational_requirement_unmapped"} <= {item.code for item in validation.errors}


def test_driver_preserves_unspecified_targets():
    result = {"requirements": [{"requirement_id": "NFR-002", "title": "Latency", "description": "Keep latency within an agreed target.",
                                "priority": "high", "requirement_kind": "NFR"}]}
    drivers, assumptions = architectural_drivers(result)
    assert drivers[0].related_requirement_ids == ["NFR-002"]
    assert assumptions == ["NFR-002: confirm the measurable latency target before sizing or committing service levels."]


def test_optional_frontend_does_not_require_a_new_rest_contract():
    scope = architecture_scope({"REQ-016": {
        "description": "Consider a frontend consuming the REST API.",
    }}, {})
    assert scope["optional_frontend"] == {"REQ-016"}
    assert scope["api"] == set()
