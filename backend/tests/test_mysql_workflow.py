"""Persistence integration checks in a verified disposable MySQL schema."""
import uuid
import unittest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.database.session import SessionLocal, TEST_DATABASE_MODE, engine, verify_test_database
from app.llm.ollama_client import OllamaModelNotFound
from app.main import app
from app.models import (
    AllocationDecision, AllocationHistory, ImplementationPlan, ImplementationTask,
    Project, ProjectAnalysis, TaskDependency,
)
from app.models.requirement import Requirement
from app.models.requirement_dependency import RequirementDependency
from app.schemas.llm import AnalyzedRequirement, RequirementDependencyItem, UnifiedAnalysis


class ASGIClient:
    """Synchronous test facade over standard httpx and the FastAPI ASGI app."""

    def __init__(self, application):
        self.transport = httpx.ASGITransport(app=application)

    async def _request(self, method, url, **kwargs):
        async with httpx.AsyncClient(transport=self.transport, base_url="http://testserver") as client:
            return await client.request(method, url, **kwargs)

    def request(self, method, url, **kwargs):
        return asyncio.run(self._request(method, url, **kwargs))

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def patch(self, url, **kwargs):
        return self.request("PATCH", url, **kwargs)


pytestmark = pytest.mark.mysql_workflow


@unittest.skipUnless(TEST_DATABASE_MODE == "mysql", "requires an explicitly configured isolated MySQL schema")
class MySQLWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        verify_test_database()
        cls.client = ASGIClient(app)
        cls.project_name = f"ORBIT integration {uuid.uuid4()}"
        with engine.connect() as connection:
            cls.preexisting_project_ids = set(connection.exec_driver_sql("SELECT id FROM projects").scalars())
        cls.project_id = None
        cls.created_project_ids = set()

    @classmethod
    def tearDownClass(cls):
        with engine.connect() as connection:
            final_ids = set(connection.exec_driver_sql("SELECT id FROM projects").scalars())
        if final_ids != cls.preexisting_project_ids | cls.created_project_ids:
            raise AssertionError("Unexpected project set in the disposable integration schema")

    def test_mysql_schema_and_health(self):
        inspector = inspect(engine)
        expected = {"projects", "requirements", "clarifications", "project_analysis", "requirement_dependencies"}
        self.assertTrue(expected.issubset(set(inspector.get_table_names())))
        self.assertIn("updated_at", {column["name"] for column in inspector.get_columns("requirements")})
        self.assertIn("origin", {column["name"] for column in inspector.get_columns("requirements")})
        self.assertIn("requirement_code", {column["name"] for column in inspector.get_columns("requirements")})
        self.assertIn("confirmation_note", {column["name"] for column in inspector.get_columns("requirements")})
        self.assertIn("approved_at", {column["name"] for column in inspector.get_columns("project_analysis")})
        for table in expected - {"projects"}:
            self.assertTrue(inspector.get_foreign_keys(table), f"{table} must have foreign keys")
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["database"], "connected")

    def test_mysql_relational_allocation_api(self):
        project_response = self.client.post("/api/v1/projects/", json={
            "name": f"ORBIT relational allocation {uuid.uuid4()}",
            "description": "Approved MySQL allocation test project",
        })
        self.assertEqual(project_response.status_code, 201, project_response.text)
        project_id = project_response.json()["id"]
        type(self).created_project_ids.add(project_id)

        db = SessionLocal()
        try:
            first = Requirement(
                project_id=project_id, title="Build Python API", description="Build a Python API.",
                category="technical", priority="high", origin="user_text", requirement_code="FR-001",
                requirement_kind="FR", acceptance_criteria=[], status="identified",
            )
            second = Requirement(
                project_id=project_id, title="Write API guide", description="Document the Python API.",
                category="functional", priority="medium", origin="user_text", requirement_code="FR-002",
                requirement_kind="FR", acceptance_criteria=[], status="identified",
            )
            db.add_all([first, second])
            db.flush()
            result = {
                "readiness": {"status": "ready_for_review"},
                "specification": {"validation_status": "approved"},
                "requirements": [
                    {"requirement_id": "FR-001", "title": first.title, "description": first.description,
                     "category": first.category, "priority": first.priority, "acceptance_criteria": []},
                    {"requirement_id": "FR-002", "title": second.title, "description": second.description,
                     "category": second.category, "priority": second.priority, "acceptance_criteria": []},
                ],
                "dependencies": [{"requirement_title": second.title, "depends_on_title": first.title,
                                  "origin": "user_text"}],
                "external_integrations": [],
            }
            analysis = ProjectAnalysis(
                project_id=project_id, analysis_version=1, analysis_status="approved",
                approved_at=datetime.utcnow(), original_input="approved MySQL test",
                analysis_result=result,
            )
            db.add(analysis)
            db.commit()
        finally:
            db.close()

        with patch("app.api.routes.allocation.OllamaClient") as ollama_class:
            ollama_class.return_value.list_models = AsyncMock(return_value=[])
            created = self.client.post(f"/api/v1/projects/{project_id}/allocation-plan")
        self.assertEqual(created.status_code, 200, created.text)
        plan = created.json()
        self.assertEqual(plan["execution_order"], ["TASK-001", "TASK-002"])
        self.assertEqual(plan["tasks"][1]["dependencies"], ["TASK-001"])

        with patch("app.api.routes.allocation.OllamaClient") as ollama_class:
            ollama_class.return_value.list_models = AsyncMock(return_value=[])
            regenerated = self.client.post(f"/api/v1/projects/{project_id}/allocation-plan")
        self.assertEqual(regenerated.status_code, 200, regenerated.text)
        self.assertEqual(regenerated.json()["revision"], 2)
        self.assertNotEqual(regenerated.json()["plan_id"], plan["plan_id"])

        fetched = self.client.get(
            f"/api/v1/projects/{project_id}/allocation-plan",
            params={"analysis_id": plan["analysis_id"], "plan_id": plan["plan_id"]},
        )
        self.assertEqual(fetched.status_code, 200, fetched.text)
        self.assertEqual(fetched.json()["plan_id"], plan["plan_id"])
        approve = self.client.patch(
            f"/api/v1/projects/{project_id}/allocation-plan/tasks/TASK-001/decision",
            json={"status": "approved", "analysis_id": plan["analysis_id"], "plan_id": plan["plan_id"]},
        )
        self.assertEqual(approve.status_code, 200, approve.text)
        reject = self.client.patch(
            f"/api/v1/projects/{project_id}/allocation-plan/tasks/TASK-002/decision",
            json={"status": "rejected", "analysis_id": plan["analysis_id"], "plan_id": plan["plan_id"]},
        )
        self.assertEqual(reject.status_code, 200, reject.text)
        history = self.client.get(
            f"/api/v1/projects/{project_id}/allocation-plans/{plan['plan_id']}/tasks/TASK-002/history"
        )
        self.assertEqual([item["decision_action"] for item in history.json()], ["recommended", "rejected"])

        db = SessionLocal()
        try:
            stored = db.query(ImplementationPlan).filter_by(public_id=plan["plan_id"]).one()
            self.assertEqual(db.query(ImplementationPlan).filter_by(analysis_id=plan["analysis_id"]).count(), 2)
            self.assertEqual(stored.status, "rejected")
            self.assertEqual(db.query(ImplementationTask).filter_by(plan_id=stored.id).count(), 2)
            self.assertEqual(db.query(TaskDependency).filter_by(plan_id=stored.id).count(), 1)
            self.assertEqual(db.query(AllocationDecision).join(ImplementationTask).filter(ImplementationTask.plan_id == stored.id).count(), 2)
            self.assertEqual(db.query(AllocationHistory).join(ImplementationTask).filter(ImplementationTask.plan_id == stored.id).count(), 4)
        finally:
            db.close()

    def test_persistence_workflow_and_missing_records(self):
        project = self.client.post("/api/v1/projects/", json={"name": self.project_name, "description": "Integration workflow project description"})
        self.assertEqual(project.status_code, 201, project.text)
        type(self).project_id = project.json()["id"]
        type(self).created_project_ids.add(self.project_id)
        project_id = self.project_id
        self.assertEqual(self.client.get(f"/api/v1/projects/{project_id}").status_code, 200)
        self.assertIn(project_id, {p["id"] for p in self.client.get("/api/v1/projects/").json()})
        self.assertEqual(self.client.get("/api/v1/projects/2147483000").status_code, 404)

        requirements = []
        for title, category in (("Login", "functional"), ("Encrypted storage", "security")):
            response = self.client.post(f"/api/v1/projects/{project_id}/requirements", json={"title": title, "description": f"Requirement {title}", "category": category})
            self.assertEqual(response.status_code, 201, response.text)
            requirements.append(response.json())
        listed = self.client.get(f"/api/v1/projects/{project_id}/requirements")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 2)
        self.assertTrue(all(item["origin"] == "user_text" for item in listed.json()))
        self.assertEqual(self.client.get(f"/api/v1/requirements/{requirements[0]['id']}").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/requirements/2147483000").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/projects/2147483000/requirements").status_code, 404)

        question = self.client.post(f"/api/v1/projects/{project_id}/clarifications", json={"requirement_id": requirements[0]["id"], "question": "Which identity provider?"})
        self.assertEqual(question.status_code, 201, question.text)
        question_id = question.json()["id"]
        self.assertEqual(self.client.get(f"/api/v1/projects/{project_id}/clarifications").json()[0]["status"], "unanswered")
        answered = self.client.post(f"/api/v1/clarifications/{question_id}/answer", json={"answer": "OIDC"})
        self.assertEqual(answered.status_code, 200, answered.text)
        self.assertEqual(answered.json()["status"], "answered")
        self.assertEqual(answered.json()["answer"], "OIDC")
        self.assertEqual(self.client.post("/api/v1/clarifications/2147483000/answer", json={"answer": "none"}).status_code, 404)

        for version in (1, 2):
            response = self.client.post(f"/api/v1/projects/{project_id}/analyses", json={"analysis_version": version, "original_input": "Initial user brief", "analysis_result": {"version": version}})
            self.assertEqual(response.status_code, 201, response.text)
        history = self.client.get(f"/api/v1/projects/{project_id}/analyses")
        self.assertEqual([record["analysis_version"] for record in history.json()], [2, 1])
        self.assertEqual(self.client.get(f"/api/v1/analyses/{history.json()[0]['id']}").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/analyses/2147483000").status_code, 404)

        dependency_url = f"/api/v1/requirements/{requirements[0]['id']}/dependencies"
        params = {"depends_on_requirement_id": requirements[1]["id"]}
        first_dependency = self.client.post(dependency_url, params=params)
        self.assertEqual(first_dependency.status_code, 201)
        duplicate_dependency = self.client.post(dependency_url, params=params)
        self.assertEqual(duplicate_dependency.status_code, 201)
        self.assertEqual(duplicate_dependency.json()["id"], first_dependency.json()["id"])
        self.assertEqual(self.client.post(dependency_url, params={"depends_on_requirement_id": requirements[0]["id"]}).status_code, 422)

        db = SessionLocal()
        try:
            db.add(Requirement(project_id=2147483000, title="Invalid FK", description="Should fail", category="technical"))
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()
        finally:
            db.close()

    def test_mocked_analysis_api_persists_results(self):
        project = self.client.post("/api/v1/projects/", json={"name": f"ORBIT mocked analysis {uuid.uuid4()}", "description": "Users must book appointments and receive alerts."})
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        type(self).created_project_ids.add(project_id)
        analysis = UnifiedAnalysis(
            project_id=project_id,
            project_type="booking application",
            objectives=["Manage appointments"],
            total_requirements=2,
            requirements=[
                AnalyzedRequirement(title="Manage appointments", description="Users must book appointments", category="functional", priority="medium", confidence=1.0, source_text="Users must book appointments", origin="user_text"),
                AnalyzedRequirement(title="Send alerts", description="The system must send alerts", category="functional", priority="medium", confidence=0.9, source_text="send alerts", origin="llm_explicit"),
            ],
        dependencies=[RequirementDependencyItem(
            requirement_title="Send alerts", depends_on_title="Manage appointments",
            origin="confirmed_after_clarification",
        )],
            clarification_questions=["What appointment time zones are supported?"],
        )
        prior_question = self.client.post(f"/api/v1/projects/{project_id}/clarifications", json={"question": "Which calendar is authoritative?"})
        self.assertEqual(prior_question.status_code, 201)
        self.assertEqual(self.client.post(f"/api/v1/clarifications/{prior_question.json()['id']}/answer", json={"answer": "The company calendar"}).status_code, 200)
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=analysis)) as mocked_analyze:
            response = self.client.post(f"/api/v1/projects/{project_id}/analyze", json={"context": "Use enterprise terminology"})
        mocked_analyze.assert_awaited_once()
        analysis_context = mocked_analyze.await_args.args[2]
        self.assertIn("Use enterprise terminology", analysis_context)
        self.assertIn("The company calendar", analysis_context)
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["analysis_version"], 1)
        self.assertEqual(body["total_requirements"], 2)
        stored = self.client.get(f"/api/v1/projects/{project_id}/analyses")
        self.assertEqual(len(stored.json()), 1)
        saved_requirements = self.client.get(f"/api/v1/projects/{project_id}/requirements").json()
        self.assertEqual(len(saved_requirements), 2)
        self.assertEqual({item["origin"] for item in saved_requirements}, {"user_text", "llm_explicit"})
        saved_questions = {item["question"] for item in self.client.get(f"/api/v1/projects/{project_id}/clarifications").json()}
        self.assertIn("What appointment time zones are supported?", saved_questions)
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(side_effect=OllamaModelNotFound("secret model configuration"))):
            failed = self.client.post(f"/api/v1/projects/{project_id}/analyze")
        self.assertEqual(failed.status_code, 503)
        self.assertNotIn("secret", failed.text)
        db = SessionLocal()
        try:
            self.assertEqual(db.query(ProjectAnalysis).filter_by(project_id=project_id).count(), 1)
            self.assertEqual(db.query(RequirementDependency).join(Requirement, Requirement.id == RequirementDependency.requirement_id).filter(Requirement.project_id == project_id).count(), 1)
        finally:
            db.close()

    def test_specification_review_keeps_versions_codes_and_requires_user_approval(self):
        from app.schemas.llm import (
            AcceptanceCriterion,
            LLMRequirement,
            ProjectOverview,
            ProjectReadiness,
            ProjectSpecification,
        )

        project = self.client.post("/api/v1/projects/", json={
            "name": f"ORBIT specification review {uuid.uuid4()}",
            "description": "Farmers need to manage crop listings.",
        })
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        type(self).created_project_ids.add(project_id)
        requirement = AnalyzedRequirement(
            title="Manage crop listings",
            description="Farmers can manage crop listings.",
            category="functional",
            priority="medium",
            requirement_kind="FR",
            source_text="Farmers need to manage crop listings.",
            origin="user_text",
            acceptance_criteria=[AcceptanceCriterion(
                description="Farmers can manage crop listings.",
                basis="Farmers need to manage crop listings.",
            )],
        )
        analysis = UnifiedAnalysis(
            project_id=project_id,
            project_type="marketplace",
            objectives=["Help farmers manage crop listings"],
            total_requirements=1,
            requirements=[requirement],
            inferred_requirements=[LLMRequirement(
                title="Farmer inventory", description="Farmers can update available quantities.",
                category="functional", requirement_kind="BR", evidence="inferred",
                suggestion_id="INF-inventory-123",
            )],
            recommendations=[LLMRequirement(
                title="Online payments", description="Offer online payment processing.",
                category="technical", requirement_kind="API", evidence="recommendation",
                suggestion_id="REC-payments-123",
            )],
            readiness=ProjectReadiness(score=90, status="ready_for_review"),
            specification=ProjectSpecification(
                project_overview=ProjectOverview(
                    project_name=project.json()["name"],
                    problem_statement="Farmers need to manage crop listings.",
                    project_objective="Help farmers manage crop listings",
                    proposed_solution="A project to manage crop listings.",
                    intended_users=["Farmers"],
                    expected_outcomes=["Farmers manage listings"],
                ),
                requirements=[requirement],
                validation_status="ready_for_review",
            ),
        )
        created = self.client.post(f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1,
            "analysis_status": "draft",
            "original_input": project.json()["description"],
            "analysis_result": analysis.model_dump(mode="json"),
        })
        self.assertEqual(created.status_code, 201, created.text)
        base_id = created.json()["id"]

        reviewed = self.client.post(f"/api/v1/projects/{project_id}/analyses/{base_id}/review", json={
            "analysis": analysis.model_dump(mode="json"),
            "decisions": [
                {"suggestion_id": "INF-inventory-123", "decision": "accepted"},
                {"suggestion_id": "REC-payments-123", "decision": "rejected"},
            ],
            "review_notes": "Farmers confirmed inventory management; defer payments.",
        })
        self.assertEqual(reviewed.status_code, 201, reviewed.text)
        first_review = reviewed.json()
        self.assertEqual(first_review["analysis_version"], 2)
        self.assertEqual(first_review["review_decisions"], {
            "INF-inventory-123": "accepted", "REC-payments-123": "rejected",
        })
        self.assertEqual(first_review["recommendations"], [])
        self.assertEqual(first_review["inferred_requirements"], [])
        accepted = next(item for item in first_review["requirements"] if item["title"] == "Farmer inventory")
        self.assertEqual(accepted["origin"], "confirmed_after_clarification")
        self.assertIsNotNone(accepted["requirement_id"])
        stable_code = first_review["requirements"][0]["requirement_id"]
        self.assertTrue(any("Accepted suggestion" in item for item in first_review["review_corrections"]))

        second_review = self.client.post(
            f"/api/v1/projects/{project_id}/analyses/{first_review['analysis_id']}/review",
            json={"analysis": first_review, "decisions": [], "review_notes": "Final stakeholder review."},
        )
        self.assertEqual(second_review.status_code, 201, second_review.text)
        final_draft = second_review.json()
        self.assertEqual(final_draft["analysis_version"], 3)
        self.assertEqual(final_draft["requirements"][0]["requirement_id"], stable_code)
        self.assertEqual(final_draft["review_corrections"], first_review["review_corrections"])

        approved = self.client.post(
            f"/api/v1/projects/{project_id}/analyses/{final_draft['analysis_id']}/approve"
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["analysis_status"], "approved")
        self.assertIsNotNone(approved.json()["approved_at"])
        self.assertEqual(approved.json()["analysis_result"]["specification"]["validation_status"], "approved")
        versions = self.client.get(f"/api/v1/projects/{project_id}/analyses").json()
        self.assertEqual(versions[0]["supersedes_analysis_id"], first_review["analysis_id"])
        self.assertEqual(versions[-1]["analysis_status"], "draft")
        self.assertEqual(self.client.get("/pui/evaluation").status_code, 200)

    def test_approval_is_blocked_by_open_clarification_and_unresolved_suggestion(self):
        project = self.client.post("/api/v1/projects/", json={
            "name": f"ORBIT approval gate {uuid.uuid4()}",
            "description": "A project that needs clarification.",
        })
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        type(self).created_project_ids.add(project_id)
        analysis = UnifiedAnalysis(
            project_id=project_id, objectives=["Help farmers"], total_requirements=0, requirements=[],
            clarification_questions=["Should farmers sell directly to customers?"],
            specification={"open_questions": ["Should farmers sell directly to customers?"]},
        )
        created = self.client.post(f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1, "analysis_status": "draft", "original_input": project.json()["description"],
            "analysis_result": analysis.model_dump(mode="json"),
        })
        self.assertEqual(created.status_code, 201, created.text)
        blocked = self.client.post(
            f"/api/v1/projects/{project_id}/analyses/{created.json()['id']}/approve"
        )
        self.assertEqual(blocked.status_code, 409, blocked.text)
        self.assertIn("approval_blockers", blocked.json()["detail"])

    def test_analyze_missing_project_does_not_call_llm(self):
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock()) as analyze:
            response = self.client.post("/api/v1/projects/2147483000/analyze")
        self.assertEqual(response.status_code, 404)
        analyze.assert_not_awaited()

    def test_analysis_reuses_prior_conversation_and_audience(self):
        project = self.client.post("/api/v1/projects/", json={
            "name": f"ORBIT context {uuid.uuid4()}",
            "description": "A scheduling tool for staff.",
        })
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        type(self).created_project_ids.add(project_id)
        prior = self.client.post(f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1,
            "original_input": "A scheduling tool for staff.",
            "analysis_result": {"objectives": ["Schedule staff shifts"], "recommendations": [{"title": "Calendar sync"}]},
        })
        self.assertEqual(prior.status_code, 201, prior.text)
        analysis = UnifiedAnalysis(
            project_id=project_id, objectives=["Schedule staff shifts"], total_requirements=0, requirements=[]
        )
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=analysis)) as mocked:
            response = self.client.post(f"/api/v1/projects/{project_id}/analyze", json={"audience": "professional"})
        self.assertEqual(response.status_code, 201, response.text)
        context = mocked.await_args.args[2]
        self.assertIn("Schedule staff shifts", context)
        self.assertIn("Calendar sync", context)
        self.assertEqual(mocked.await_args.args[3], "professional")

    def test_unknown_requirement_is_context_only_not_user_evidence(self):
        project = self.client.post("/api/v1/projects/", json={
            "name": f"ORBIT unknown provenance {uuid.uuid4()}",
            "description": "A simple account management tool.",
        })
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        type(self).created_project_ids.add(project_id)
        db = SessionLocal()
        try:
            db.add(Requirement(
                project_id=project_id,
                title="Delete after seven days",
                description="The system must delete accounts after seven days.",
                category="functional",
                source_text="The system must delete accounts after seven days.",
                origin="unknown",
                requirement_code="FR-test-unknown",
                requirement_kind="FR",
                acceptance_criteria=[],
            ))
            db.commit()
        finally:
            db.close()
        saved = self.client.get(f"/api/v1/projects/{project_id}/requirements")
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()[0]["origin"], "unknown")

        result = UnifiedAnalysis(
            project_id=project_id, total_requirements=0, requirements=[],
        )
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=result)) as mocked:
            response = self.client.post(f"/api/v1/projects/{project_id}/analyze")
        self.assertEqual(response.status_code, 201, response.text)
        self.assertIn("Delete after seven days", mocked.await_args.args[2])
        self.assertNotIn("delete accounts after seven days", mocked.await_args.kwargs["evidence_text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
