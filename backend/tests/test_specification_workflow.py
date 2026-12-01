"""Isolated specification lifecycle tests using SQLite rather than the configured MySQL service."""
import asyncio
import unittest
import uuid
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base, get_db
from app.main import app
from app.schemas.llm import (
    AcceptanceCriterion,
    AnalyzedRequirement,
    LLMRequirement,
    ProjectOverview,
    ProjectSpecification,
    UnifiedAnalysis,
)


class SpecificationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False)

        def override_get_db():
            db = self.session_factory()
            try:
                yield db
            finally:
                db.close()

        self.override = override_get_db
        app.dependency_overrides[get_db] = self.override
        self.transport = httpx.ASGITransport(app=app)

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    async def request(self, method, path, **kwargs):
        async with httpx.AsyncClient(transport=self.transport, base_url="http://testserver") as client:
            return await client.request(method, path, **kwargs)

    def call(self, method, path, **kwargs):
        return asyncio.run(self.request(method, path, **kwargs))

    def _create_project(self, description="A marketplace for local makers to sell handmade products."):
        created = self.call("POST", "/api/v1/projects/", json={
            "name": f"Specification {uuid.uuid4()}", "description": description,
        })
        self.assertEqual(created.status_code, 201, created.text)
        return created.json()["id"]

    @staticmethod
    def _ready_analysis(project_id):
        requirement = AnalyzedRequirement(
            title="Browse handmade products",
            description="Buyers can browse handmade products.",
            category="functional", priority="low", requirement_kind="FR",
            origin="user_text", source_text="Buyers can browse handmade products.",
        )
        return UnifiedAnalysis(
            project_id=project_id,
            objectives=["Help makers sell handmade products"],
            objective_clarity="clear", total_requirements=1,
            requirements=[requirement],
            specification=ProjectSpecification(
                project_overview=ProjectOverview(
                    problem_statement="Makers need a place to sell handmade products.",
                    project_objective="Help makers sell handmade products",
                    business_objectives=["Help makers reach buyers"],
                    proposed_solution="An online marketplace.",
                    intended_users=["Makers", "Buyers"],
                    expected_outcomes=["Buyers can discover maker products"],
                ),
                requirements=[requirement],
            ),
        )

    def test_review_rejects_clarification_evidence_from_another_project(self):
        from app.models import Clarification
        project_id = self._create_project()
        other_project = self._create_project()
        with self.session_factory() as db:
            clarification = Clarification(project_id=other_project, question="Who can sign in?", answer="Students", status="answered")
            db.add(clarification)
            db.commit()
            foreign_id = clarification.id
        analysis = self._ready_analysis(project_id)
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=analysis)):
            generated = self.call("POST", f"/api/v1/projects/{project_id}/specifications/generate")
        self.assertEqual(generated.status_code, 201, generated.text)
        reviewed = generated.json()["analysis"]
        reviewed["specification"]["clarification_answers"] = [{
            "clarification_id": foreign_id, "question": "Who can sign in?", "answer": "Students",
        }]
        response = self.call("PUT", f"/api/v1/projects/{project_id}/specifications/{generated.json()['specification_id']}", json={"analysis": reviewed})
        self.assertEqual(response.status_code, 422, response.text)
        self.assertIn("belong to this project", response.text)

    def test_specification_generation_history_submit_approval_and_immutability(self):
        project_id = self._create_project()
        analysis = self._ready_analysis(project_id)
        with patch(
            "app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
            new=AsyncMock(return_value=analysis),
        ):
            generated = self.call("POST", f"/api/v1/projects/{project_id}/specifications/generate")
        self.assertEqual(generated.status_code, 201, generated.text)
        first = generated.json()
        self.assertEqual(first["status"], "draft")
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["specification"]["project_overview"]["business_objectives"], [
            "Help makers reach buyers",
        ])

        latest = self.call("GET", f"/api/v1/projects/{project_id}/specifications/latest")
        by_version = self.call("GET", f"/api/v1/projects/{project_id}/specifications/1")
        self.assertEqual(latest.status_code, 200)
        self.assertEqual(by_version.status_code, 200)
        self.assertEqual(by_version.json()["specification_id"], first["specification_id"])

        revised_analysis = dict(first["analysis"])
        revised_specification = dict(revised_analysis["specification"])
        revised_overview = dict(revised_specification["project_overview"])
        revised_overview["expected_outcomes"] = ["Buyers can discover and contact makers"]
        revised_specification["project_overview"] = revised_overview
        criterion = {"description": "One product appears in the buyer's saved list.", "basis": "reviewer_defined"}
        revised_requirements = [dict(item) for item in revised_analysis["requirements"]]
        revised_requirements[0]["acceptance_criteria"] = [criterion]
        revised_analysis["requirements"] = revised_requirements
        revised_specification["requirements"] = [dict(item) for item in revised_requirements]
        revised_analysis["specification"] = revised_specification
        revised = self.call(
            "PUT", f"/api/v1/projects/{project_id}/specifications/{first['specification_id']}",
            json={"analysis": revised_analysis, "review_notes": "Clarified buyer outcome."},
        )
        self.assertEqual(revised.status_code, 201, revised.text)
        self.assertEqual(revised.json()["status"], "updated_draft")
        self.assertEqual(revised.json()["version"], 2)
        self.assertEqual(revised.json()["analysis"]["requirements"][0]["acceptance_criteria"], [criterion])
        self.assertEqual(revised.json()["specification"]["requirements"][0]["acceptance_criteria"], [criterion])
        canonical = self.call("GET", f"/api/v1/projects/{project_id}/requirements")
        self.assertEqual(canonical.status_code, 200, canonical.text)
        self.assertEqual(canonical.json()[0]["acceptance_criteria"], [criterion])

        history = self.call("GET", f"/api/v1/projects/{project_id}/specifications/history")
        self.assertEqual([item["status"] for item in history.json()], ["updated_draft", "superseded"])
        submitted = self.call(
            "POST", f"/api/v1/projects/{project_id}/specifications/{revised.json()['specification_id']}/submit",
        )
        self.assertEqual(submitted.status_code, 200, submitted.text)
        self.assertEqual(submitted.json()["status"], "submitted_for_review")
        approved = self.call(
            "POST", f"/api/v1/projects/{project_id}/specifications/{revised.json()['specification_id']}/approve",
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["status"], "approved")
        approved_requirements = self.call("GET", f"/api/v1/projects/{project_id}/requirements")
        self.assertEqual(approved_requirements.status_code, 200, approved_requirements.text)
        self.assertTrue(approved_requirements.json())
        self.assertTrue(all(item["status"] == "validated" for item in approved_requirements.json()))
        approved_analysis = dict(approved.json()["analysis"])
        approved_spec = dict(approved_analysis["specification"])
        approved_overview = dict(approved_spec["project_overview"])
        approved_overview["expected_outcomes"] = ["Buyers can directly contact makers"]
        approved_spec["project_overview"] = approved_overview
        approved_analysis["specification"] = approved_spec
        new_draft = self.call(
            "PUT", f"/api/v1/projects/{project_id}/specifications/{revised.json()['specification_id']}",
            json={"analysis": approved_analysis, "review_notes": "New revision requested."},
        )
        self.assertEqual(new_draft.status_code, 201, new_draft.text)
        self.assertEqual(new_draft.json()["status"], "updated_draft")
        self.assertEqual(new_draft.json()["version"], 3)
        original_approved = self.call(
            "GET", f"/api/v1/projects/{project_id}/specifications/{revised.json()['version']}"
        )
        self.assertEqual(original_approved.json()["status"], "approved")
        self.assertEqual(
            original_approved.json()["specification"]["project_overview"]["expected_outcomes"],
            ["Buyers can discover and contact makers"],
        )
        self.assertEqual(
            original_approved.json()["analysis"]["requirements"][0]["acceptance_criteria"],
            [criterion],
        )

    def test_reanalysis_preserves_reviewer_accepted_criteria_in_analysis_and_canonical_rows(self):
        from app.models import Requirement

        project_id = self._create_project()
        baseline = self._ready_analysis(project_id)
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=baseline)):
            created = self.call("POST", f"/api/v1/projects/{project_id}/specifications/generate")
        self.assertEqual(created.status_code, 201, created.text)

        revised = dict(created.json()["analysis"])
        requirement = dict(revised["requirements"][0])
        criterion = {"description": "The selected product appears in the buyer's saved list.", "basis": "reviewer_defined"}
        requirement["acceptance_criteria"] = [criterion]
        revised["requirements"] = [requirement]
        revised_specification = dict(revised["specification"])
        revised_specification["requirements"] = [requirement]
        revised["specification"] = revised_specification
        saved = self.call("PUT", f"/api/v1/projects/{project_id}/specifications/{created.json()['specification_id']}", json={"analysis": revised})
        self.assertEqual(saved.status_code, 201, saved.text)

        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=baseline)):
            rerun = self.call("POST", f"/api/v1/projects/{project_id}/analyze")
        self.assertEqual(rerun.status_code, 201, rerun.text)
        self.assertEqual(rerun.json()["requirements"][0]["acceptance_criteria"], [criterion])
        self.assertEqual(rerun.json()["specification"]["requirements"][0]["acceptance_criteria"], [criterion])
        with self.session_factory() as db:
            canonical = db.query(Requirement).filter_by(project_id=project_id).one()
            self.assertEqual(canonical.acceptance_criteria, [criterion])

    def test_specification_generation_returns_blockers_without_exposing_final_spec(self):
        project_id = self._create_project()
        incomplete = self._ready_analysis(project_id).model_copy(update={
            "clarification_questions": ["Can guest buyers place orders?"],
            "specification": self._ready_analysis(project_id).specification.model_copy(update={
                "open_questions": ["Can guest buyers place orders?"],
                "sections_requiring_information": ["User roles and permissions"],
            }),
        })
        with patch(
            "app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
            new=AsyncMock(return_value=incomplete),
        ):
            response = self.call("POST", f"/api/v1/projects/{project_id}/specifications/generate")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"]["outstanding_questions"], [
            "Can guest buyers place orders?",
        ])
        self.assertNotIn("specification", response.json()["detail"])

    def test_specification_rejection_is_versioned_and_recorded_as_a_project_decision(self):
        from app.models import ProjectDecision

        project_id = self._create_project()
        with patch(
            "app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
            new=AsyncMock(return_value=self._ready_analysis(project_id)),
        ):
            generated = self.call("POST", f"/api/v1/projects/{project_id}/specifications/generate")
        spec_id = generated.json()["specification_id"]
        submitted = self.call("POST", f"/api/v1/projects/{project_id}/specifications/{spec_id}/submit")
        self.assertEqual(submitted.status_code, 200, submitted.text)
        rejected = self.call(
            "POST", f"/api/v1/projects/{project_id}/specifications/{spec_id}/reject",
            json={"review_note": "Clarify the seller verification policy."},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["status"], "rejected")
        db = self.session_factory()
        decision = db.query(ProjectDecision).filter_by(project_id=project_id).one()
        self.assertEqual(decision.approval_status, "rejected")
        self.assertEqual(decision.reason, "Clarify the seller verification policy.")
        db.close()

    def test_review_creates_traceable_version_then_approval_finalizes(self):
        project = self.call("POST", "/api/v1/projects/", json={
            "name": f"Review {uuid.uuid4()}",
            "description": "Farmers need to manage crop listings.",
        })
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        explicit = AnalyzedRequirement(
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
            objectives=["Help farmers manage crop listings"],
            total_requirements=1,
            requirements=[explicit],
            inferred_requirements=[LLMRequirement(
                title="Inventory management",
                description="Farmers can update available crop quantities.",
                category="business",
                requirement_kind="BR",
                evidence="inferred",
                suggestion_id="INF-inventory",
            )],
            recommendations=[LLMRequirement(
                title="Online payments",
                description="Offer online payment processing.",
                category="technical",
                requirement_kind="API",
                evidence="recommendation",
                suggestion_id="REC-payments",
            )],
            specification=ProjectSpecification(
                project_overview=ProjectOverview(
                    project_name=project.json()["name"],
                    problem_statement="Farmers need to manage crop listings.",
                    project_objective="Help farmers manage crop listings",
                    proposed_solution="A project to manage crop listings.",
                    intended_users=["Farmers"],
                    expected_outcomes=["Farmers manage listings"],
                ),
                requirements=[explicit],
            ),
        )
        created = self.call("POST", f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1,
            "analysis_status": "draft",
            "original_input": project.json()["description"],
            "analysis_result": analysis.model_dump(mode="json"),
        })
        self.assertEqual(created.status_code, 201, created.text)
        base_id = created.json()["id"]

        reviewed = self.call("POST", f"/api/v1/projects/{project_id}/analyses/{base_id}/review", json={
            "analysis": analysis.model_dump(mode="json"),
            "decisions": [
                {"suggestion_id": "INF-inventory", "decision": "accepted"},
                {"suggestion_id": "REC-payments", "decision": "rejected"},
            ],
            "review_notes": "The farmer confirmed inventory; payments are deferred.",
        })
        self.assertEqual(reviewed.status_code, 201, reviewed.text)
        version_two = reviewed.json()
        self.assertEqual(version_two["analysis_version"], 2)
        self.assertEqual(version_two["review_decisions"]["REC-payments"], "rejected")
        self.assertEqual(version_two["recommendations"], [])
        confirmed = next(item for item in version_two["requirements"] if item["title"] == "Inventory management")
        self.assertEqual(confirmed["origin"], "confirmed_after_clarification")
        stable_code = version_two["requirements"][0]["requirement_id"]

        revised = self.call("POST", f"/api/v1/projects/{project_id}/analyses/{version_two['analysis_id']}/review", json={
            "analysis": version_two,
            "decisions": [],
            "review_notes": "Final review.",
        })
        self.assertEqual(revised.status_code, 201, revised.text)
        version_three = revised.json()
        self.assertEqual(version_three["requirements"][0]["requirement_id"], stable_code)
        history = self.call("GET", f"/api/v1/projects/{project_id}/analyses").json()
        current = next(item for item in history if item["id"] == version_three["analysis_id"])
        self.assertEqual(current["supersedes_analysis_id"], version_two["analysis_id"])

        approved = self.call(
            "POST", f"/api/v1/projects/{project_id}/analyses/{version_three['analysis_id']}/approve"
        )
        self.assertEqual(approved.status_code, 200, approved.text)
        self.assertEqual(approved.json()["analysis_status"], "approved")
        self.assertIsNotNone(approved.json()["approved_at"])
        result = approved.json()["analysis_result"]
        self.assertEqual(result["specification"]["validation_status"], "approved")
        self.assertTrue(all(item["validation_status"] == "validated" for item in result["requirements"]))
        self.assertEqual(self.call("GET", "/pui/evaluation").status_code, 200)

    def test_approval_rejects_unresolved_questions_and_pending_suggestions(self):
        project = self.call("POST", "/api/v1/projects/", json={
            "name": f"Blocked {uuid.uuid4()}", "description": "Farmers can sell crops.",
        })
        project_id = project.json()["id"]
        analysis = UnifiedAnalysis(
            project_id=project_id,
            objectives=["Help farmers sell crops"],
            total_requirements=0,
            requirements=[],
            clarification_questions=["Will farmers sell directly to customers?"],
            inferred_requirements=[LLMRequirement(
                title="Customer orders", description="Customers can place orders.",
                evidence="inferred", suggestion_id="INF-orders",
            )],
            specification={"open_questions": ["Will farmers sell directly to customers?"]},
        )
        created = self.call("POST", f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1,
            "analysis_status": "draft",
            "original_input": project.json()["description"],
            "analysis_result": analysis.model_dump(mode="json"),
        })
        blocked = self.call(
            "POST", f"/api/v1/projects/{project_id}/analyses/{created.json()['id']}/approve"
        )
        self.assertEqual(blocked.status_code, 409)
        blockers = blocked.json()["detail"]["approval_blockers"]
        self.assertTrue(any("clarification" in value.lower() for value in blockers))
        self.assertTrue(any("inference" in value.lower() for value in blockers))

    def test_specification_can_be_rejected_with_a_review_note(self):
        project = self.call("POST", "/api/v1/projects/", json={
            "name": f"Reject {uuid.uuid4()}",
            "description": "A service to help farmers manage crop listings.",
        })
        self.assertEqual(project.status_code, 201, project.text)
        project_id = project.json()["id"]
        created = self.call("POST", f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1,
            "analysis_status": "draft",
            "original_input": project.json()["description"],
            "analysis_result": UnifiedAnalysis(
                project_id=project_id, total_requirements=0, requirements=[],
            ).model_dump(mode="json"),
        })
        self.assertEqual(created.status_code, 201, created.text)

        rejected = self.call(
            "POST", f"/api/v1/projects/{project_id}/analyses/{created.json()['id']}/reject",
            json={"review_notes": "Clarify who can publish a listing."},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["analysis_status"], "rejected")
        self.assertEqual(rejected.json()["analysis_result"]["review_notes"], "Clarify who can publish a listing.")

    def test_user_requirement_gets_project_scoped_code_and_kind(self):
        project = self.call("POST", "/api/v1/projects/", json={
            "name": f"Requirement code {uuid.uuid4()}",
            "description": "A security-focused application.",
        })
        project_id = project.json()["id"]
        created = self.call("POST", f"/api/v1/projects/{project_id}/requirements", json={
            "title": "Encrypt stored data",
            "description": "Stored data must be encrypted.",
            "category": "security",
        })
        self.assertEqual(created.status_code, 201, created.text)
        self.assertEqual(created.json()["requirement_kind"], "NFR")
        self.assertEqual(created.json()["requirement_code"], "NFR-001")
        self.assertEqual(created.json()["origin"], "user_text")

    def test_legacy_analysis_can_be_opened_and_saved_as_a_specification_review(self):
        project = self.call("POST", "/api/v1/projects/", json={
            "name": f"Legacy {uuid.uuid4()}",
            "description": "A tool for tracking appointments.",
        })
        project_id = project.json()["id"]
        legacy_result = {
            "project_id": project_id,
            "objectives": ["Track appointments"],
            "total_requirements": 1,
            "requirements": [{
                "title": "Create appointment",
                "description": "Users can create appointments.",
                "category": "functional",
                "priority": "medium",
                "source_text": "Users can create appointments.",
                "origin": "user_text",
            }],
            "clarification_questions": [],
            "missing_information": [],
        }
        created = self.call("POST", f"/api/v1/projects/{project_id}/analyses", json={
            "analysis_version": 1,
            "analysis_status": "completed",
            "original_input": project.json()["description"],
            "analysis_result": legacy_result,
        })
        self.assertEqual(created.status_code, 201, created.text)
        reviewed = self.call(
            "POST", f"/api/v1/projects/{project_id}/analyses/{created.json()['id']}/review",
            json={"analysis": legacy_result, "decisions": []},
        )
        self.assertEqual(reviewed.status_code, 201, reviewed.text)
        self.assertEqual(reviewed.json()["total_requirements"], 1)
        self.assertTrue(reviewed.json()["specification"]["requirements"][0]["requirement_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
