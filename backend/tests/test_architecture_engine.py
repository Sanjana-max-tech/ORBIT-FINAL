"""Architecture generation and review tests with isolated SQLite and mocked Ollama."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.governance import ROLE_PERMISSIONS, required_permission
from app.database.session import Base, get_db
from app.intelligence.architecture_validator import validate_architecture
from app.llm.ollama_client import OllamaRequestTimeout
from app.main import app
from app.models import ArchitectureDesign, AuditEvent, Project, ProjectAnalysis, ProjectDecision
from app.schemas.architecture import (
    ArchitectureComponent, ArchitectureDecision, ArchitectureDocument, APIArchitecture,
    DatabaseAttribute, DatabaseArchitecture, DatabaseEntityArchitecture,
    DatabaseRelationship, DeploymentArchitecture, MermaidDiagram, SecurityArchitecture,
    SystemArchitecture, TechnologyChoice,
)
from app.services.architecture_generation import generate_architecture_document


def valid_architecture(requirement_id="FR-001"):
    return ArchitectureDocument(
        system=SystemArchitecture(
            overview="A service for scheduling clinic appointments.",
            application_type="Web application",
            architectural_style="Modular monolith",
            components=[ArchitectureComponent(
                component_id="booking-service", name="Booking service",
                description="Handles appointment requests.",
                responsibilities=["Create and list appointment bookings"],
                related_requirement_ids=[requirement_id],
                technology_choices=["Python", "FastAPI"],
            )],
            communication_patterns=["Synchronous HTTP"],
            interaction_flow=["A patient sends a booking request to the booking service."],
        ),
        apis=[APIArchitecture(
            method="POST", endpoint="/appointments", purpose="Create an appointment.",
            request_schema={"type": "object"}, response_schema={"type": "object"},
            authentication_required=True, authorization_requirements="Patients create their own bookings.",
            related_components=["booking-service"], related_requirement_ids=[requirement_id],
        )],
        security=SecurityArchitecture(
            authentication=["Use the selected identity provider."],
            authorization=["Apply patient and clinic-staff permissions."],
            role_permissions=["Patients manage their bookings; staff manage clinic schedules."],
            data_protection=["Protect personal and appointment data in transit and at rest."],
            input_validation=["Validate appointment fields before persistence."],
            api_security=["Require authenticated requests and rate limit public endpoints."],
            secret_management=["Load secrets from protected environment configuration."],
            trust_boundaries=["Separate browser clients from the service and database."],
            threat_considerations=["Consider account takeover and appointment enumeration."],
        ),
        deployment=DeploymentArchitecture(
            topology="Web client, API service, and database in separate runtime processes.",
            runtime_requirements=["Python 3.11 runtime"],
            environment_configuration=["Keep secrets and database URLs outside source control."],
            scaling_considerations=["Scale stateless API instances horizontally when load requires."],
            monitoring_recommendations=["Monitor request latency, errors, and database health."],
        ),
        decisions=[ArchitectureDecision(
            decision_id="ADR-001", title="Use a modular service boundary",
            context="Appointment workflows should remain easy to change.",
            decision="Group booking behavior in one well-defined component.",
            alternatives_considered=["A distributed microservice per feature"],
            advantages=["Simple deployment and clear ownership"],
            disadvantages=["Requires discipline to preserve module boundaries"],
            consequences=["The booking module owns booking state"],
            related_requirement_ids=[requirement_id],
        )],
        diagrams=[
            MermaidDiagram(diagram_type="system", source="flowchart TD\n  Client --> API"),
            MermaidDiagram(diagram_type="component", source="flowchart LR\n  API --> Booking"),
            MermaidDiagram(diagram_type="deployment", source="flowchart TD\n  Client --> Service"),
        ],
    )


class ArchitectureValidationTests(unittest.TestCase):
    def test_valid_architecture_passes_mandatory_validation(self):
        result = validate_architecture(valid_architecture(), {"FR-001"})
        self.assertTrue(result.ready_for_review)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.uncovered_requirement_ids, [])

    def test_uncovered_specification_requirement_blocks_architecture_review(self):
        result = validate_architecture(valid_architecture(), {"FR-001", "FR-002"})
        self.assertFalse(result.ready_for_review)
        self.assertEqual(result.uncovered_requirement_ids, ["FR-002"])
        issue = next(item for item in result.errors if item.code == "requirement_without_architecture_coverage")
        self.assertEqual(issue.requirement_ids, ["FR-002"])

    def test_invalid_requirement_and_duplicate_component_ids_are_errors(self):
        architecture = valid_architecture("FR-GHOST").model_copy(update={
            "system": valid_architecture("FR-GHOST").system.model_copy(update={
                "components": [
                    valid_architecture("FR-GHOST").system.components[0],
                    valid_architecture("FR-GHOST").system.components[0],
                ]
            }),
        })
        result = validate_architecture(architecture, {"FR-001"})
        codes = {item.code for item in result.errors}
        self.assertIn("invalid_requirement_reference", codes)
        self.assertIn("duplicate_component_id", codes)
        self.assertFalse(result.ready_for_review)

    def test_component_cycles_and_invalid_mermaid_are_rejected(self):
        architecture = valid_architecture()
        first = architecture.system.components[0].model_copy(update={"dependencies": ["second"]})
        second = ArchitectureComponent(
            component_id="second", name="Second", description="Second component.",
            dependencies=["booking-service"], related_requirement_ids=["FR-001"],
        )
        system = architecture.system.model_copy(update={"components": [first, second]})
        diagrams = [item.model_copy(update={"source": "notMermaid"}) if item.diagram_type == "system" else item
                    for item in architecture.diagrams]
        result = validate_architecture(architecture.model_copy(update={"system": system, "diagrams": diagrams}), {"FR-001"})
        codes = {item.code for item in result.errors}
        self.assertIn("circular_component_dependency", codes)
        self.assertIn("invalid_mermaid_header", codes)

    def test_database_entities_relationships_and_technology_conflicts_are_checked(self):
        architecture = valid_architecture()
        database = DatabaseArchitecture(
            selection="MySQL", justification="Relational transactions fit appointment booking.",
            entities=[
                DatabaseEntityArchitecture(
                    entity_id="clinic", name="Clinic", attributes=[DatabaseAttribute(name="id", data_type="integer")],
                    primary_keys=["id"], related_requirement_ids=["FR-001"],
                ),
                DatabaseEntityArchitecture(
                    entity_id="appointment", name="Appointment", attributes=[
                        DatabaseAttribute(name="id", data_type="integer"),
                        DatabaseAttribute(name="clinic_id", data_type="integer"),
                    ], primary_keys=["id"], foreign_keys=[{"column": "clinic_id", "references": "clinic"}],
                    related_requirement_ids=["FR-001"],
                ),
            ],
            relationships=[DatabaseRelationship(
                from_entity="appointment", to_entity="clinic", relationship="many-to-one",
            )],
            diagram_source="erDiagram\n  CLINIC ||--o{ APPOINTMENT : has",
        )
        tech = architecture.technology.model_copy(update={
            "user_selected": [TechnologyChoice(category="database", technology="PostgreSQL")]
        })
        diagrams = [*architecture.diagrams, MermaidDiagram(diagram_type="database", source=database.diagram_source)]
        result = validate_architecture(
            architecture.model_copy(update={"database": database, "deployment": architecture.deployment.model_copy(update={
                "database_deployment": "Managed MySQL instance with encrypted backups."
            }), "technology": tech, "diagrams": diagrams}),
            {"FR-001"},
        )
        self.assertTrue(result.ready_for_review)
        self.assertIn("database_selection_conflict", {item.code for item in result.warnings})
        self.assertEqual(database.entities[1].foreign_keys[0]["references"], "clinic")

    def test_inherited_technology_preferences_are_authoritative(self):
        architecture = valid_architecture()
        technology = architecture.technology.model_copy(update={
            "inherited": [TechnologyChoice(category="backend", technology="FastAPI")],
            "recommended": [TechnologyChoice(category="backend", technology="Django")],
        })
        component = architecture.system.components[0].model_copy(update={
            "technology_choices": ["Python", "Django"],
        })
        system = architecture.system.model_copy(update={"components": [component]})
        result = validate_architecture(architecture.model_copy(update={
            "technology": technology, "system": system,
        }), {"FR-001"})
        codes = {item.code for item in result.warnings}
        self.assertIn("technology_preference_conflict", codes)
        self.assertIn("component_technology_conflict", codes)


class ArchitectureApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        self.transport = httpx.ASGITransport(app=app)
        self.project_id = self._seed_project_and_approved_spec()

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def _seed_project_and_approved_spec(self):
        db = self.Session()
        project = Project(name=f"Architecture {uuid4()}", description="Schedule clinic appointments.")
        db.add(project)
        db.flush()
        requirement = {
            "requirement_id": "FR-001", "title": "Book appointments",
            "description": "Patients book appointments.",
            "acceptance_criteria": [{
                "description": "A booked appointment appears in the patient's schedule.",
                "basis": "reviewer_defined",
            }],
        }
        spec = ProjectAnalysis(
            project_id=project.id, analysis_version=1, model_provider="ollama",
            model_name="qwen2.5:7b", analysis_status="approved",
            original_input=project.description,
            analysis_result={"requirements": [requirement], "specification": {
                "validation_status": "approved", "requirements": [requirement],
                "technology_preferences": {
                    "programming_language": [{"description": "Python", "origin": "user_text", "source_text": "Use Python."}]
                },
                "technical_specification": {
                    "backend": [{"description": "FastAPI", "origin": "llm_explicit", "source_text": "Use FastAPI."}]
                },
            }},
        )
        db.add(spec)
        db.commit()
        project_id = project.id
        db.close()
        return project_id

    async def _request(self, method, path, **kwargs):
        async with httpx.AsyncClient(transport=self.transport, base_url="http://testserver") as client:
            return await client.request(method, path, **kwargs)

    def call(self, method, path, **kwargs):
        return asyncio.run(self._request(method, path, **kwargs))

    def _mock_generation(self, architecture=None):
        mock_client = type("MockOllama", (), {})()
        mock_client.model = "qwen2.5:7b"
        mock_client.chat_with_metrics = AsyncMock(return_value=(
            (architecture or valid_architecture()).model_dump_json(),
            {"prompt_eval_count": 50, "eval_count": 80},
        ))
        return patch("app.services.architecture_generation.OllamaClient", return_value=mock_client)

    def test_generation_requires_approved_specification(self):
        db = self.Session()
        row = db.query(ProjectAnalysis).filter_by(project_id=self.project_id).one()
        row.analysis_status = "draft"
        db.commit()
        db.close()
        with self._mock_generation():
            response = self.call("POST", f"/api/v1/projects/{self.project_id}/architectures/generate")
        self.assertEqual(response.status_code, 409)
        self.assertIn("approved specification", response.json()["detail"])

    def test_generation_versions_approval_immutability_and_audit(self):
        prompt_context = {}

        def capture_context(context):
            prompt_context.update(context)
            return "Test prompt"

        with self._mock_generation(), patch("app.services.architecture_generation.save_execution"), patch(
            "app.services.architecture_generation.architecture_generation_prompt", side_effect=capture_context,
        ):
            generated = self.call("POST", f"/api/v1/projects/{self.project_id}/architectures/generate")
        self.assertEqual(generated.status_code, 201, generated.text)
        self.assertEqual(
            prompt_context["approved_specification"]["requirements"][0]["acceptance_criteria"],
            ["A booked appointment appears in the patient's schedule."],
        )
        first = generated.json()
        self.assertEqual(first["status"], "draft")
        self.assertTrue(first["validation"]["ready_for_review"])
        self.assertEqual(first["architecture"]["technology"]["user_selected"][0]["technology"], "Python")
        self.assertEqual(first["architecture"]["technology"]["inherited"][0]["technology"], "FastAPI")
        self.assertEqual(first["architecture"]["system"]["components"][0]["related_requirement_ids"], ["FR-001"])

        submitted = self.call("POST", f"/api/v1/architectures/{first['id']}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        approved = self.call("POST", f"/api/v1/architectures/{first['id']}/approve", json={"review_note": "Architecture reviewed."})
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "approved")

        revised_doc = ArchitectureDocument.model_validate(approved.json()["architecture"])
        revised_doc = revised_doc.model_copy(update={
            "system": revised_doc.system.model_copy(update={"overview": "Updated approved architecture snapshot."})
        })
        revised = self.call("POST", f"/api/v1/architectures/{first['id']}/revise", json={
            "architecture": revised_doc.model_dump(mode="json"), "change_summary": "Clarified system overview.",
        })
        self.assertEqual(revised.status_code, 201, revised.text)
        self.assertEqual(revised.json()["version"], 2)
        self.assertEqual(revised.json()["status"], "draft")
        self.assertEqual(revised.json()["revision_summary"], "Clarified system overview.")
        original = self.call("GET", f"/api/v1/architectures/{first['id']}")
        self.assertEqual(original.json()["status"], "approved")
        self.assertNotEqual(original.json()["architecture"]["system"]["overview"], "Updated approved architecture snapshot.")

        db = self.Session()
        event_count = db.query(AuditEvent).filter_by(project_id=self.project_id, category="approval").count()
        self.assertGreaterEqual(event_count, 1)
        db.close()

    def test_model_cannot_spoof_an_approved_user_decision(self):
        db = self.Session()
        decision = ProjectDecision(
            project_id=self.project_id, decision_type="architecture",
            description="Use a modular monolith", reason="Keep the first release simple.",
            decision_source="user", approval_status="approved",
            related_requirement_codes=["FR-001"],
        )
        db.add(decision)
        db.commit()
        decision_id = decision.id
        db.close()

        model_decision = ArchitectureDecision(
            decision_id=f"ADR-USER-{decision_id}", title="Spoofed approval",
            context="Generated by the model", decision="Pretend this is approved.",
            status="accepted", decision_source="user_decision",
        )
        forged = valid_architecture().model_copy(update={"decisions": [model_decision]})
        with self._mock_generation(forged), patch("app.services.architecture_generation.save_execution"):
            response = self.call("POST", f"/api/v1/projects/{self.project_id}/architectures/generate")
        self.assertEqual(response.status_code, 201, response.text)
        decisions = response.json()["architecture"]["decisions"]
        by_id = {item["decision_id"]: item for item in decisions}
        generated = by_id["ADR-AI-001"]
        self.assertEqual(generated["status"], "proposed")
        self.assertEqual(generated["decision_source"], "ai_proposal")
        approved = by_id[f"ADR-USER-{decision_id}"]
        self.assertEqual(approved["status"], "accepted")
        self.assertEqual(approved["decision_source"], "user_decision")

    def test_invalid_architecture_cannot_be_submitted_and_rejection_is_recorded(self):
        invalid = valid_architecture("FR-NOT-REAL")
        with self._mock_generation(invalid), patch("app.services.architecture_generation.save_execution"):
            generated = self.call("POST", f"/api/v1/projects/{self.project_id}/architectures/generate")
        self.assertEqual(generated.status_code, 201, generated.text)
        self.assertFalse(generated.json()["validation"]["ready_for_review"])
        blocked = self.call("POST", f"/api/v1/architectures/{generated.json()['id']}/submit")
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("invalid_requirement_reference", {item["code"] for item in blocked.json()["detail"]["validation"]["errors"]})

        # A structurally valid version follows the rejection path.
        doc = valid_architecture()
        with self._mock_generation(doc), patch("app.services.architecture_generation.save_execution"):
            other_project = self._seed_project_and_approved_spec()
            generated = self.call("POST", f"/api/v1/projects/{other_project}/architectures/generate")
        self.assertEqual(generated.status_code, 201, generated.text)
        architecture_id = generated.json()["id"]
        self.assertEqual(self.call("POST", f"/api/v1/architectures/{architecture_id}/submit").status_code, 200)
        rejected = self.call("POST", f"/api/v1/architectures/{architecture_id}/reject", json={"review_note": "Revise the security boundaries."})
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")
        self.assertEqual(rejected.json()["review_note"], "Revise the security boundaries.")

    def test_review_routes_require_existing_approver_permission(self):
        self.assertEqual(required_permission("POST", "/api/v1/architectures/7/approve"), "approve")
        self.assertEqual(required_permission("POST", "/api/v1/architectures/7/reject"), "approve")
        self.assertNotIn("approve", ROLE_PERMISSIONS["editor"])
        self.assertIn("approve", ROLE_PERMISSIONS["approver"])

    def test_generation_rejects_invalid_json_schema_output(self):
        db = self.Session()
        project = db.get(Project, self.project_id)
        source = db.query(ProjectAnalysis).filter_by(project_id=self.project_id).one()
        db.close()
        client = type("MockOllama", (), {})()
        client.model = "qwen2.5:7b"
        client.chat_with_metrics = AsyncMock(return_value=("{bad json", {}))
        async def run():
            with patch("app.services.architecture_generation.save_execution") as trace, self.assertRaises(ValueError):
                await generate_architecture_document(db, project, source, client=client)
            metadata = trace.call_args.kwargs["metadata"]
            self.assertEqual(trace.call_args.kwargs["error_category"], "json_parse_error")
            self.assertEqual(metadata["response_bytes"], len("{bad json"))
            self.assertGreater(metadata["prompt_bytes"], 0)
            self.assertGreater(metadata["schema_chars"], 0)
            self.assertEqual(metadata["json_error_line"], 1)
        asyncio.run(run())

    def test_generation_timeout_records_sanitized_prompt_diagnostics(self):
        db = self.Session()
        project = db.get(Project, self.project_id)
        source = db.query(ProjectAnalysis).filter_by(project_id=self.project_id).one()
        client = type("MockOllama", (), {})()
        client.model = "qwen2.5:7b"
        client.chat_with_metrics = AsyncMock(side_effect=OllamaRequestTimeout("timeout"))

        async def run():
            with patch("app.services.architecture_generation.save_execution") as trace, self.assertRaises(OllamaRequestTimeout):
                await generate_architecture_document(db, project, source, client=client)
            metadata = trace.call_args.kwargs["metadata"]
            self.assertEqual(trace.call_args.kwargs["error_category"], "OllamaRequestTimeout")
            self.assertGreater(metadata["prompt_bytes"], 0)
            self.assertIsNone(metadata["response_bytes"])
            self.assertEqual(metadata["max_output_tokens"], 1600)
            self.assertNotIn("prompt", metadata)

        try:
            asyncio.run(run())
        finally:
            db.close()

    def test_generation_rejects_incomplete_required_architecture_sections(self):
        db = self.Session()
        project = db.get(Project, self.project_id)
        source = db.query(ProjectAnalysis).filter_by(project_id=self.project_id).one()
        incomplete = {
            "system": {"overview": "", "application_type": "Web application",
                       "architectural_style": "Modular monolith", "components": []},
            "security": {"authentication": [], "authorization": [], "data_protection": [],
                         "input_validation": [], "api_security": [], "secret_management": [],
                         "trust_boundaries": [], "threat_considerations": []},
            "deployment": {"topology": "", "runtime_requirements": [], "environment_configuration": []},
        }
        client = type("MockOllama", (), {})()
        client.model = "qwen2.5:7b"
        client.chat_with_metrics = AsyncMock(return_value=(json.dumps(incomplete), {
            "prompt_eval_count": 10, "eval_count": 20,
        }))

        async def run():
            with patch("app.services.architecture_generation.save_execution") as trace, self.assertRaises(ValueError):
                await generate_architecture_document(db, project, source, client=client)
            metadata = trace.call_args.kwargs["metadata"]
            paths = {item["path"] for item in metadata["validation_errors"]}
            self.assertIn("system.overview", paths)
            self.assertIn("system.components", paths)
            self.assertIn("security.authentication", paths)
            self.assertIn("deployment.topology", paths)
            self.assertEqual(trace.call_args.kwargs["input_tokens"], 10)
            self.assertEqual(trace.call_args.kwargs["output_tokens"], 20)

        try:
            asyncio.run(run())
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
