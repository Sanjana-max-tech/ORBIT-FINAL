"""Architecture generation and repair for an isolated SRS v40 snapshot."""
import json

import httpx
import pytest

from app.llm.gemini_client import GeminiClient, GeminiError
from app.llm.ollama_client import OllamaClient
from app.llm.provider import DraftReview
from app.main import app
from app.models import AIConfiguration, ArchitectureDesign, Project, ProjectAnalysis, ProjectDecision
from app.services.architecture_generation import _ArchitectureGenerationOutput
from app.services.architecture_sections import MAX_CONTEXT_CHARS, STAGES
from test_ai_provider_system import isolated
from test_architecture_stage4 import example_design, section_response


REQUIREMENTS = {
    "FR-001": "Help users organize and track daily tasks.",
    "FR-002": "Create, view, update and delete tasks with priority and progress.",
    "NFR-001": "It follows REST API principles to ensure efficient communication between the application and database.",
    "FR-003": "Support CRUD operations, data validation, database integration and error handling.",
    "FR-004": "Create, view, update and delete tasks.",
    "FR-019": "Assign Low, Medium or High priority to tasks.",
    "FR-020": "Monitor task progress through Pending, In Progress and Completed statuses.",
    "REQ-014": "Use Python, FastAPI, MySQL and SQLAlchemy.",
    "NFR-002": "Secure access to individual task lists through user accounts and authentication.",
    "NFR-005": "Secure REST endpoints with JSON Web Tokens to protect user-specific task data.",
    "FR-017": "Assign task priorities and monitor progress through statuses.",
    "REQ-013": "The application follows REST API principles.",
    "FR-018": "Create, view, update and delete tasks.",
    "NFR-008": "Implement authentication and authorization per user.",
    "REQ-015": "Use FastAPI, MySQL and SQLAlchemy following REST API principles.",
    "REQ-016": "Consider building a frontend interface (such as with React or Vue) to consume the FastAPI backend since only the backend is currently specified.",
    "FR-021": "Support CRUD, validation, database integration and error handling according to REST API standards.",
    "FR-022": "Create, retrieve, update and delete individual tasks and list tasks.",
    "NFR-009": "Follow REST API principles to ensure efficient communication.",
    "NFR-010": "Implement unit and integration tests using pytest to ensure API reliability.",
    "NFR-011": "Implement user authentication and authorization to secure individual task data.",
    "REQ-017": "Validate task requests using FastAPI and Pydantic.",
    "REQ-018": "Use FastAPI's built-in Swagger UI and ReDoc.",
    "FR-025": "Handle database exceptions and validation errors centrally.",
}
REST = ["NFR-001", "NFR-005", "REQ-013", "REQ-015", "FR-021", "NFR-009"]
DATA = ["REQ-014", "REQ-015"]
SECURITY = ["NFR-002", "NFR-005", "NFR-008", "NFR-011"]
TEST = "Run pytest unit tests for validation and integration tests for REST task lifecycle and ownership."


def seed_taskflow(factory, mode):
    requirements = [
        {"requirement_id": code, "description": description, "requirement_kind": code.split("-")[0],
         "category": "security" if code in SECURITY else "functional",
         "acceptance_criteria": [{"description": "Reject any priority besides Low, Medium or High."}]
         if code == "FR-019" else []}
        for code, description in REQUIREMENTS.items()
    ]
    # The three observed gaps have no acceptance criteria in both copies of SRS #686.
    specification = {
        "validation_status": "approved", "requirements": requirements,
        "project_overview": {"description": "Task lifecycle per authenticated user."},
        "user_roles": [{"name": "User", "role_id": "ROLE-USER", "permissions": []}],
        "modules": [{"name": "Tasks"}],
    }
    with factory() as db:
        project = Project(name="TaskFlow", description="Isolated TaskFlow fixture")
        db.add(project)
        db.flush()
        db.add_all([
            ProjectAnalysis(id=686, analysis_version=40, project_id=project.id, analysis_status="approved",
                            original_input=project.description, analysis_result={
                                "requirements": requirements, "specification": specification,
                            }),
            ProjectDecision(project_id=project.id, decision_type="architecture", approval_status="approved",
                            decision_source="user", description="Keep the API and task lifecycle in one deployable service."),
            AIConfiguration(id=1, mode=mode, cloud_enabled=mode != "local", updated_by="fixture"),
        ])
        db.flush()
        old = ArchitectureDesign(project_id=project.id, source_specification_id=686, architecture_version=1,
                                 status="approved", architecture_content={"snapshot": "approved before regeneration"},
                                 decisions=[{"decision_id": "existing-adr", "status": "accepted"}])
        db.add(old)
        db.commit()
        return project.id, old.id


def design_responses():
    base = example_design([])
    task_action = "Expose task CRUD, list, priority, and progress operations with API validation and error handling."
    access_action = "Authorize authenticated users to read and update only their own tasks."
    data_action = "Store task owner, status and priority in MySQL via SQLAlchemy."
    others = set(REQUIREMENTS) - {"NFR-010", "REQ-016", *SECURITY, *DATA}
    coverage = {code: task_action for code in sorted(others - {"NFR-001"})}
    coverage.update(dict.fromkeys(SECURITY, access_action))
    coverage["REQ-014"] = data_action
    coverage["REQ-015"] = data_action
    component = {
        "component_id": "COMP-API", "name": "Task API", "description": "Own TaskFlow REST behavior.",
        "responsibilities": [task_action, access_action, data_action],
        "related_requirement_ids": list(coverage), "requirement_coverage": coverage,
    }
    core = {key: base[key] for key in ("system", "security", "deployment", "decisions")}
    core["system"].update(overview="TaskFlow task lifecycle.", components=[component, {
        "component_id": "COMP-003", "name": "Persistence", "description": "Access task storage.",
        "responsibilities": ["Persist owner-scoped task records"],
        "related_requirement_ids": ["NFR-001", "NFR-010", "REQ-016"],
    }])
    core["security"]["role_permissions"] = []
    core["decisions"] = [{"decision_id": "ADR-CORE", "title": "Task service boundary", "decision": "Single API service."}]
    details = {key: value for key, value in base.items() if key not in core}
    details.update(security=core["security"], deployment=core["deployment"])
    details["api_auth_scheme"] = "bearer"
    details["session_cookie_name"] = None
    for item in details["interfaces"] + details["apis"] + details["placements"]:
        key = "component_id" if "component_id" in item else "owner_component_id"
        item[key] = "COMP-API"
    details["placements"].append({"component_id": "COMP-003", "module_id": "MOD-LEAVE",
                                   "runtime_boundary": "Application process", "component_type": "repository"})
    details["runtime_services"][0]["component_ids"] = ["COMP-API", "COMP-003"]
    details["security_controls"][0].update(name="Task ownership", policy="Scope task access to JWT subject.",
                                          related_requirement_ids=SECURITY)
    api = details["apis"][0]
    api.update(endpoint="/tasks", purpose="Create an owner-scoped task", related_requirement_ids=REST)
    details["apis"].append({
        **api, "api_id": "API-TASK-DETAIL", "method": "GET", "endpoint": "/tasks/{task_id}",
        "purpose": "Read an owner-scoped task", "request_schema": {}, "related_requirement_ids": ["FR-022"],
        "path_parameters": {"task_id": {"type": "integer"}},
    })
    details["database"]["entities"][0].update(name="Task", related_requirement_ids=DATA)

    sections = {stage.name: section_response(stage.name, details, role="User") for stage in STAGES}
    sections["application"]["decisions"] = [{
        "decision_id": "ADR-UI", "title": "Frontend boundary", "decision": "Defer the frontend pending review.",
        "rationale": "The approved backend scope can ship independently.",
        "alternatives_considered": ["A separate browser client consuming the task API"],
        "related_requirement_ids": ["REQ-016"],
    }]
    sections["security"]["role_permissions"] = ["User: create, list, update and delete tasks owned by their account."]
    sections["operations"]["operational_controls"].append({
        "id": "OPS-TEST", "name": "API verification", "kind": "testing", "description": TEST,
        "responsibility": "API maintainers", "service_ids": ["RUN-APP"], "related_requirement_ids": ["NFR-010"],
        "verification": {"tool": "pytest", "unit_boundaries": ["Validate task priorities in isolation"],
                         "integration_boundaries": ["Exercise API ownership and database persistence"],
                         "integration_approach": "Use a disposable database and call the FastAPI application through its HTTP boundary."},
    })
    return core, sections


@pytest.mark.asyncio
@pytest.mark.parametrize(("mode", "fault"), [
    ("local", None), ("gemini", "truncated_api"), ("hybrid", None),
    ("gemini", "truncated_data"), ("local", "unknown_entity"), ("local", "duplicate_route"),
    ("local", "bad_responsibility_index"), ("local", "persistent_bad_responsibility_index"),
    ("gemini", "invalid_api_json"), ("local", "interface_dependencies"),
    ("gemini", "security_retry"), ("local", "testing_repair"), ("local", "regressing_repair"),
])
async def test_taskflow_section_generation(isolated, monkeypatch, mode, fault):
    project_id, old_id = seed_taskflow(isolated, mode)
    core, sections = design_responses()
    calls = []
    schemas = {stage.schema.__name__: stage.name for stage in STAGES}

    def respond(name, prompt):
        if name == "review":
            return {}
        calls.append(name)
        if name == "core":
            context = json.loads(prompt)
            approved = context.get("approved_input", context)
            assert {item["requirement_id"] for item in approved["requirements"]} == REQUIREMENTS.keys()
            assert approved["roles"][0]["name"] == "User"
            assert all("acceptance_criteria" not in item for item in approved["requirements"])
            return core
        payload = json.loads(prompt)
        assert payload["section"] == name
        assert set(payload["requirement_ids"]) <= REQUIREMENTS.keys()
        if name == "application" and calls.count(name) == 1:
            criteria = {item["requirement_id"]: item.get("acceptance_criteria", []) for item in payload["requirements"]}
            assert criteria["FR-019"] == ["Reject any priority besides Low, Medium or High."]
        assert len(prompt) < MAX_CONTEXT_CHARS
        assert ("retry" in payload or "coverage_repair" in payload) == (calls.count(name) > 1)
        assert "architecture_core" not in payload
        answer = json.loads(json.dumps(sections[name]))
        if name == "api":
            assert payload["entities"][0]["id"] == "ENT-LEAVE"
            if fault == "truncated_api" and calls.count(name) == 1:
                raise GeminiError("output_truncated", 502)
            if fault == "unknown_entity" and calls.count(name) == 1:
                answer["apis"][0]["entity_ids"] = ["UNKNOWN"]
            if fault == "invalid_api_json" and calls.count(name) == 1:
                answer["apis"][0]["response_schema"] = "{invalid JSON"
            if fault == "duplicate_route":
                answer["apis"].append({**answer["apis"][0], "api_id": "API-DUPLICATE"})
        if name == "data" and fault == "truncated_data":
            raise GeminiError("output_truncated", 502)
        if name == "security" and not payload["apis"]:
            answer["api_authorization"] = []
            answer["security_controls"][0]["entity_ids"] = []
            answer["security_controls"][0]["ownership_rules"] = []
        if name == "security" and fault == "security_retry":
            assert payload["apis"][0]["owner_component_id"] == "COMP-API"
            assert payload["apis"][0]["entity_ids"] == ["ENT-LEAVE"]
            assert payload["apis"][0]["security_requirement_ids"] == ["NFR-005"]
            if calls.count(name) == 1:
                answer["security_controls"][0]["permission_ids"] = ["INVALID"]
            else:
                assert "security_contract_permission_reference" in {i["code"] for i in payload["retry"]["issues"]}
        if name == "application" and fault in {"bad_responsibility_index", "persistent_bad_responsibility_index"}:
            answer["placements"][0]["responsibility_links"] = [{
                "requirement_id": "NFR-001", "responsibility_index": 999
                if calls.count(name) == 1 or fault == "persistent_bad_responsibility_index" else 0,
            }]
        if name == "application" and fault == "interface_dependencies":
            answer["interfaces"].append({"id": "INT-STORE", "name": "Task storage", "owner_component_id": "COMP-003",
                                         "contract": "Load the task scoped to its owner."})
            answer["placements"][0]["required_interfaces"] = ["INT-STORE", "INT-LEAVE"]
        if name == "operations":
            assert {s["id"] for s in payload["services"]} == {"RUN-APP", "RUN-DB"}
            if fault in {"testing_repair", "regressing_repair"}:
                if calls.count(name) == 1:
                    answer["operational_controls"] = answer["operational_controls"][:-1]
                else:
                    assert payload["coverage_repair"]["issues"] == [{
                        "code": "testing_design_evidence_missing", "requirement_ids": ["NFR-010"],
                    }]
                    if fault == "regressing_repair":
                        answer["operational_controls"][0]["description"] = "Overwrite the accepted logging control."
        return answer

    async def local(_self, messages, response_format=None, options=None):
        title = response_format["title"]
        name = "core" if title == "_CoreOnlyOutput" else schemas[title]
        return json.dumps(respond(name, messages[-1]["content"])), {}

    async def cloud(_self, **kwargs):
        schema = kwargs["schema"]
        name = "review" if schema is DraftReview else "core" if schema.__name__ == "_CoreOnlyOutput" else schemas[schema.__name__]
        return schema.model_validate(respond(name, kwargs["prompt"]))

    monkeypatch.setattr(OllamaClient, "chat_with_metrics", local)
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test",
                                headers={"x-orbit-api-key": "admin"}) as api:
        response = await api.post(f"/api/v1/projects/{project_id}/architectures/generate",
                                  json={"source_specification_id": 686})
        assert response.status_code == 201, response.text
        row = response.json()
        assert row["status"] == "draft" and row["version"] == 2
        validation = row["validation"]
        assert set(validation["traceability"]) == REQUIREMENTS.keys()
        report = validation["source"]["generation_sections"]
        assert list(report) == ["core", *(stage.name for stage in STAGES)]
        assert calls.count("core") == 1
        assert calls.count("application") == (2 if fault and "responsibility_index" in fault else 1)
        assert row["architecture"]["modules"][0]["id"] == "MOD-LEAVE"
        assert row["architecture"]["system"]["components"][0]["description"] == "Own TaskFlow REST behavior."
        assert any(item["status"] == "accepted" and item["decision_source"] == "user_decision" for item in row["decisions"])
        if fault == "truncated_data":
            assert calls[:5] == ["core", "application", "data", "data", "security"]
            assert report["api"]["blocked_by"] == report["deployment"]["blocked_by"] == ["data"]
            assert report["operations"]["blocked_by"] == ["deployment"]
            assert report["security"]["status"] == "completed"
            assert not row["architecture"]["database"]["entities"]
        elif fault == "duplicate_route":
            assert report["api"]["status"] == "failed"
            assert "duplicate_api_endpoint" in {issue["code"] for issue in report["api"]["attempts"][1]["issues"]}
            assert report["operations"]["status"] == "completed"
            assert row["architecture"]["database"]["entities"]
            assert not row["architecture"]["apis"]
        elif fault != "regressing_repair":
            assert {d["diagram_type"] for d in row["diagrams"]} == {"system", "component", "deployment", "database", "sequence"}
            assert validation["ready_for_review"], validation["errors"]
            assert validation["traceability"]["NFR-001"]["apis"] == ["API-LEAVE"]
            assert validation["traceability"]["NFR-010"]["operational_controls"] == ["OPS-TEST"]
            assert validation["traceability"]["REQ-016"]["decisions"] == ["ADR-UI"]
            assert not validation["traceability"]["REQ-016"]["components"]
            assert row["architecture"]["apis"][0]["authorization_control_id"] == "SEC-LEAVE"
            assert row["architecture"]["apis"][1]["path_parameters"] == {"task_id": {"type": "integer"}}
            assert validation["api_contract"]["paths"]["/tasks/{task_id}"]["get"]["parameters"][0]["name"] == "task_id"
            assert row["architecture"]["security"]["role_permissions"][0].startswith("User:")
            assert report["api"]["status"] == "completed"
            if fault in {"bad_responsibility_index", "persistent_bad_responsibility_index"}:
                assert report["application"]["attempts"][0]["issues"][0]["code"] == "invalid_responsibility_reference"
                if fault == "persistent_bad_responsibility_index":
                    assert report["application"]["attempts"][1]["issues"][0]["code"] == "invalid_responsibility_reference"
                    assert not validation["traceability"]["NFR-001"]["components"]
            elif fault == "interface_dependencies":
                component = row["architecture"]["system"]["components"][0]
                assert component["required_interfaces"] == ["INT-STORE"]
                assert component["dependencies"] == ["COMP-003"]
                assert report["application"]["attempts"][0]["issues"][0]["code"] == "self_interface_reference"
            elif fault == "security_retry":
                assert calls.count("security") == 2
                assert calls.count("api") == 1
                assert report["security"]["attempts"][0]["category"] == "section_validation_failed"
            elif fault == "testing_repair":
                assert calls.count("operations") == 2
                assert report["operations"]["attempts"][1]["kind"] == "coverage_repair"
                assert report["operations"]["attempts"][1]["status"] == "success"
            elif fault:
                assert calls.count("api") == 2
                assert report["api"]["attempts"][0]["category"] == {
                    "truncated_api": "output_truncated", "invalid_api_json": "invalid_section_output",
                    "unknown_entity": "section_validation_failed",
                }[fault]
        if fault in {"truncated_data", "duplicate_route"}:
            assert not validation["ready_for_review"]
            assert "NFR-001" in validation["uncovered_requirement_ids"]
            assert (await api.post(f"/api/v1/architectures/{row['id']}/submit")).status_code == 409
            fetched = await api.get(f"/api/v1/architectures/{row['id']}/validation")
            assert fetched.json()["source"]["generation_sections"] == report
        if fault == "regressing_repair":
            assert "NFR-010" in validation["uncovered_requirement_ids"]
            assert not validation["ready_for_review"]
            assert report["operations"]["status"] == "completed"
            assert report["operations"]["attempts"][1]["status"] == "error"
            assert row["architecture"]["operational_controls"][0]["description"].startswith("Record request IDs")
    with isolated() as db:
        old = db.get(ArchitectureDesign, old_id)
        assert old.status == "approved"
        assert old.architecture_content == {"snapshot": "approved before regeneration"}
        assert old.decisions == [{"decision_id": "existing-adr", "status": "accepted"}]
