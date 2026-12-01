"""Public API regression for the reviewed specification to planning lifecycle.

Model calls are mocked so this test exercises ORBIT's workflow and persistence,
not the availability or quality of a local inference server.
"""
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base, get_db
from app.main import app
from app.models import AgentExecution, AgentTask, ArchitectureDesign, ImplementationPlan, Project
from app.schemas.architecture import (
    ArchitectureComponent, ArchitectureDecision, ArchitectureDocument,
    DeploymentArchitecture, SecurityArchitecture, SystemArchitecture,
)
from app.schemas.llm import AnalyzedRequirement, ProjectOverview, ProjectSpecification, UnifiedAnalysis


class ProjectLifecycleE2ETests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)

        def override_get_db():
            db = self.Session()
            try:
                yield db
            finally:
                db.close()

        self.original_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_db] = override_get_db
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.original_overrides)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    async def test_reviewed_specification_to_approved_architecture_plan_and_agent(self):
        project_response = await self.client.post("/api/v1/projects/", json={
            "name": f"Lifecycle {uuid4()}",
            "description": "Patients book clinic appointments and clinicians manage availability.",
        })
        self.assertEqual(project_response.status_code, 201, project_response.text)
        project_id = project_response.json()["id"]

        requirement = AnalyzedRequirement(
            title="Book clinic appointments", description="Patients can book clinic appointments.",
            category="functional", priority="low", requirement_kind="FR", origin="user_text",
            source_text="Patients can book clinic appointments.",
        )
        analysis = UnifiedAnalysis(
            project_id=project_id, objectives=["Patients can book clinic appointments"],
            objective_clarity="clear", total_requirements=1, requirements=[requirement],
            specification=ProjectSpecification(
                project_overview=ProjectOverview(
                    project_name=project_response.json()["name"],
                    problem_statement="Patients and clinics need a shared appointment booking process.",
                    project_objective="Enable patients to book clinic appointments.",
                    business_objectives=["Enable patients to book clinic appointments."],
                    proposed_solution="A clinic scheduling application.", intended_users=["Patients", "Clinicians"],
                    expected_outcomes=["Patients can book and review clinic appointments."],
                ), requirements=[requirement],
            ),
        )
        created = await self.client.post(f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1, "analysis_status": "draft",
            "original_input": "Patients can book clinic appointments.",
            "analysis_result": analysis.model_dump(mode="json"),
        })
        self.assertEqual(created.status_code, 201, created.text)
        spec_id = created.json()["id"]

        # Both protected downstream operations must stop before approval.
        blocked_arch = await self.client.post(f"/api/v1/projects/{project_id}/architectures/generate")
        blocked_plan = await self.client.post(f"/api/v1/projects/{project_id}/allocation-plan")
        self.assertEqual(blocked_arch.status_code, 409, blocked_arch.text)
        self.assertEqual(blocked_plan.status_code, 409, blocked_plan.text)

        submitted = await self.client.post(f"/api/v1/projects/{project_id}/specifications/{spec_id}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        rejected = await self.client.post(
            f"/api/v1/projects/{project_id}/specifications/{spec_id}/reject",
            json={"review_note": "Simulated QA fixture rejection: confirm the booking outcome."},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")
        revised = await self.client.put(
            f"/api/v1/projects/{project_id}/specifications/{spec_id}",
            json={"analysis": rejected.json()["analysis"],
                  "review_notes": "Simulated QA reviewer confirmed the booking outcome in this disposable fixture."},
        )
        self.assertEqual(revised.status_code, 201, revised.text)
        new_spec_id = revised.json()["specification_id"]
        submitted = await self.client.post(f"/api/v1/projects/{project_id}/specifications/{new_spec_id}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        approved = await self.client.post(f"/api/v1/projects/{project_id}/specifications/{new_spec_id}/approve")
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "approved")

        architecture = ArchitectureDocument(
            system=SystemArchitecture(
                overview="A clinic appointment booking application.", application_type="Web application",
                architectural_style="Modular monolith",
                components=[ArchitectureComponent(
                    component_id="booking", name="Booking", description="Manages appointment bookings.",
                    responsibilities=["Create and retrieve bookings"], related_requirement_ids=["FR-001"],
                )],
            ),
            security=SecurityArchitecture(
                authentication=["Authenticate patients and staff."], authorization=["Enforce role permissions."],
                data_protection=["Protect appointment data."], input_validation=["Validate booking inputs."],
                api_security=["Require authenticated API requests."], secret_management=["Use protected configuration."],
                trust_boundaries=["Separate clients, API, and database."],
                threat_considerations=["Prevent unauthorized access to bookings."],
            ),
            deployment=DeploymentArchitecture(
                topology="Web client, API, and database.", runtime_requirements=["Python runtime"],
                environment_configuration=["Configure secrets outside source control."],
            ),
            decisions=[ArchitectureDecision(
                decision_id="ADR-001", title="Use a modular monolith", decision="Keep booking logic in one service.",
                related_requirement_ids=["FR-001"],
            )],
        )
        with patch(
            "app.api.routes.architectures.generate_architecture_document",
            new=AsyncMock(return_value=(architecture, {"FR-001"}, "test-fixture", {})),
        ), patch("app.services.architecture_generation.save_execution"):
            generated = await self.client.post(f"/api/v1/projects/{project_id}/architectures/generate")
        self.assertEqual(generated.status_code, 201, generated.text)
        self.assertTrue(generated.json()["validation"]["ready_for_review"])
        arch_id = generated.json()["id"]
        arch_submit = await self.client.post(f"/api/v1/architectures/{arch_id}/submit")
        self.assertEqual(arch_submit.status_code, 200, arch_submit.text)
        arch_approve = await self.client.post(f"/api/v1/architectures/{arch_id}/approve", json={
            "review_note": "Simulated QA approval for disposable lifecycle fixture.",
        })
        self.assertEqual(arch_approve.status_code, 200, arch_approve.text)
        self.assertEqual(arch_approve.json()["status"], "approved")

        class NoModels:
            async def list_models(self):
                return []

        with patch("app.api.routes.allocation.OllamaClient", NoModels):
            plan_response = await self.client.post(f"/api/v1/projects/{project_id}/allocation-plan")
        self.assertEqual(plan_response.status_code, 200, plan_response.text)
        plan = plan_response.json()
        self.assertTrue(plan["tasks"])
        self.assertTrue(plan["tasks"][0]["requirement_ids"])
        persisted_plan = await self.client.get(f"/api/v1/projects/{project_id}/allocation-plans/{plan['plan_id']}")
        self.assertEqual(persisted_plan.status_code, 200, persisted_plan.text)

        execution = await self.client.post(
            f"/api/v1/projects/{project_id}/agents/project-planner/executions",
            json={"input": {}, "mode": "deterministic"},
        )
        self.assertEqual(execution.status_code, 201, execution.text)
        self.assertEqual(execution.json()["status"], "waiting_for_approval")
        execution_id = execution.json()["id"]
        checkpoint = await self.client.post(
            f"/api/v1/projects/{project_id}/agents/executions/{execution_id}/approve"
        )
        self.assertEqual(checkpoint.status_code, 200, checkpoint.text)
        self.assertEqual(checkpoint.json()["status"], "completed")

        db = self.Session()
        try:
            self.assertEqual(db.query(ArchitectureDesign).filter_by(project_id=project_id, status="approved").count(), 1)
            self.assertEqual(db.query(ImplementationPlan).filter_by(project_id=project_id).count(), 1)
            saved_execution = db.query(AgentExecution).filter_by(id=execution_id).one()
            self.assertEqual(saved_execution.status, "completed")
            self.assertEqual(db.query(AgentTask).filter_by(execution_id=execution_id, status="completed").count(), 2)
            self.assertIsNotNone(db.query(Project).filter_by(id=project_id).one())
        finally:
            db.close()

