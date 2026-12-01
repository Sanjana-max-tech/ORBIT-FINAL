"""Project context, change review, and decision history API tests (isolated SQLite)."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base, get_db
from app.main import app
from app.models import Clarification, Project, ProjectAnalysis, ProjectDecision, Requirement
from app.models.requirement_dependency import RequirementDependency
from app.schemas.llm import (
    AnalyzedRequirement, PrioritizedClarificationQuestion, ProjectSpecification,
    ProjectSemanticAnalysis, SpecificationIssue, TechnicalConstraint, UnifiedAnalysis,
)
from app.intelligence.requirement_change_intelligence import requirement_change_intelligence


TASKFLOW = (
    "TaskFlow is a simple personal task management application developed using Python, FastAPI, "
    "SQLAlchemy, and MySQL. Users can create, view, update, and delete tasks. Each task contains "
    "a title, description, priority, and status. Priorities are Low, Medium, and High. Statuses "
    "are Pending, In Progress, and Completed. The application is designed for a single user and "
    "does not require authentication, notifications, AI integration, or frontend development."
)


class ProjectIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(self.engine, "connect")
        def _foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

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
        self.project_id = self._create_project()

    def tearDown(self):
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    async def _request(self, method, path, **kwargs):
        async with httpx.AsyncClient(transport=self.transport, base_url="http://testserver") as client:
            return await client.request(method, path, **kwargs)

    def call(self, method, path, **kwargs):
        return asyncio.run(self._request(method, path, **kwargs))

    def _create_project(self):
        response = self.call("POST", "/api/v1/projects/", json={
            "name": f"Intelligence {uuid4()}",
            "description": "The platform must manage user accounts and securely store project files.",
            "project_type": "web application",
        })
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def _seed_requirement(self, code, title, description, category="functional", priority="medium"):
        db = self.Session()
        row = Requirement(
            project_id=self.project_id, requirement_code=code, requirement_kind="FR" if code.startswith("FR") else "NFR",
            title=title, description=description, category=category, priority=priority,
            origin="user_text", source_text=description, acceptance_criteria=[], status="identified",
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        value = row.id
        db.close()
        return value

    def test_context_generation_retrieval_and_user_decisions(self):
        first_id = self._seed_requirement("FR-001", "Manage accounts", "Users can manage accounts.")
        second_id = self._seed_requirement("NFR-001", "Secure storage", "Files must be encrypted at rest.", "security", "high")
        db = self.Session()
        db.add(RequirementDependency(requirement_id=first_id, depends_on_requirement_id=second_id))
        db.add(Clarification(project_id=self.project_id, question="Which identity provider?", answer="OIDC", status="answered"))
        db.add(ProjectAnalysis(
            project_id=self.project_id, analysis_version=1, model_provider="ollama", model_name="qwen2.5:7b",
            analysis_status="approved", original_input="Original brief",
            analysis_result={"objectives": ["Manage accounts securely"], "specification": {
                "technical_specification": {"database": [{"description": "MySQL", "origin": "user_text"}]}
            }},
        ))
        db.commit()
        db.close()
        decision = self.call("POST", f"/api/v1/projects/{self.project_id}/intelligence/decisions", json={
            "decision_type": "technology", "description": "Use MySQL", "reason": "Existing platform standard",
            "impact": "All project services use MySQL", "related_requirement_codes": ["FR-001"],
        })
        self.assertEqual(decision.status_code, 201, decision.text)
        self.assertEqual(decision.json()["decision_source"], "user")
        self.assertEqual(decision.json()["approval_status"], "approved")

        context = self.call("GET", f"/api/v1/projects/{self.project_id}/intelligence/context?requirement_id={first_id}")
        self.assertEqual(context.status_code, 200, context.text)
        body = context.json()
        self.assertEqual(body["objectives"], ["Manage accounts securely"])
        self.assertEqual(len(body["functional_requirements"]), 1)
        self.assertEqual(len(body["dependencies"]), 1)
        self.assertEqual(body["clarifications"][0]["answer"], "OIDC")
        self.assertEqual(body["technology_decisions"][0]["description"], "Use MySQL")

        agent_context = self.call("GET", f"/api/v1/projects/{self.project_id}/intelligence/agent-context?module=account")
        self.assertEqual(agent_context.status_code, 200)
        parsed = json.loads(agent_context.json()["context"])
        self.assertEqual(parsed["project"]["id"], self.project_id)
        self.assertIn("Manage accounts", json.dumps(parsed))
        db = self.Session()
        dependency_id = db.query(RequirementDependency).one().id
        analysis_id = db.query(ProjectAnalysis).filter_by(project_id=self.project_id).one().id
        db.close()
        dependency_context = self.call("GET", f"/api/v1/projects/{self.project_id}/intelligence/context?dependency_id={dependency_id}")
        self.assertEqual(len(dependency_context.json()["dependencies"]), 1)
        self.assertEqual(len(dependency_context.json()["functional_requirements"]), 1)
        self.assertEqual(len(dependency_context.json()["technical_requirements"]), 1)
        analysis_context = self.call("GET", f"/api/v1/projects/{self.project_id}/intelligence/context?analysis_id={analysis_id}")
        self.assertEqual([item["id"] for item in analysis_context.json()["analysis_history"]], [analysis_id])
        wrong_project_requirement = self.call("GET", f"/api/v1/projects/{self.project_id}/intelligence/context?requirement_id=9999")
        self.assertEqual(wrong_project_requirement.status_code, 404)

    def test_analysis_rounds_save_questions_preserve_answers_and_avoid_repeats(self):
        first_question = "Which users need to manage the clinic appointments?"
        next_question = "Should patients receive booking reminders?"
        first = UnifiedAnalysis(
            project_id=self.project_id, objectives=["Help clinics manage appointments"],
            total_requirements=0, requirements=[],
            clarification_questions=[first_question],
            prioritized_questions=[PrioritizedClarificationQuestion(
                question=first_question, priority="important", category="users",
            )],
            specification=ProjectSpecification(open_questions=[first_question]),
        )
        second = first.model_copy(update={
            "clarification_questions": [first_question, next_question],
            "prioritized_questions": [
                PrioritizedClarificationQuestion(question=first_question, category="users"),
                PrioritizedClarificationQuestion(question=next_question, category="notifications"),
            ],
            "specification": first.specification.model_copy(update={
                "open_questions": [first_question, next_question],
            }),
        })
        with patch(
            "app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
            new=AsyncMock(side_effect=[first, second]),
        ) as analyze:
            initial = self.call("POST", f"/api/v1/projects/{self.project_id}/analyze")
            self.assertEqual(initial.status_code, 201, initial.text)
            clarification = self.call("GET", f"/api/v1/projects/{self.project_id}/clarifications")
            self.assertEqual([item["question"] for item in clarification.json()], [first_question])
            answered = self.call(
                "POST", f"/api/v1/clarifications/{clarification.json()[0]['id']}/answer",
                json={"answer": "Clinic staff and patients."},
            )
            self.assertEqual(answered.status_code, 200, answered.text)

            updated = self.call("POST", f"/api/v1/projects/{self.project_id}/analyze")
            self.assertEqual(updated.status_code, 201, updated.text)
        self.assertIn("Clinic staff and patients", analyze.call_args_list[1].args[2])
        self.assertEqual(updated.json()["clarification_questions"], [next_question])
        self.assertEqual(
            updated.json()["specification"]["clarification_answers"][0]["answer"],
            "Clinic staff and patients.",
        )
        self.assertGreater(
            updated.json()["specification"]["clarification_answers"][0]["clarification_id"], 0,
        )
        clarification = self.call("GET", f"/api/v1/projects/{self.project_id}/clarifications")
        self.assertEqual([item["status"] for item in clarification.json()], ["answered", "unanswered"])

    def test_taskflow_converges_with_stable_requirements_and_preserved_answers(self):
        question = "Should users recover a deleted task?"
        paraphrase = "Can a user recover deleted tasks?"
        optional = "Should TaskFlow send notifications?"
        known = "Which task statuses are supported?"
        recommendation = {
            "title": "Add CSV export", "description": "Export tasks as CSV.",
            "category": "functional", "evidence": "recommendation", "suggestion_id": "REC-csv",
        }
        initial = ProjectSemanticAnalysis.model_validate({
            "objectives": ["Manage personal tasks"], "objective_clarity": "clear",
            "problem_statement": "A single user needs a place to organize tasks.",
            "proposed_solution": "A FastAPI application for managing tasks.",
            "intended_users": ["One user"], "expected_outcomes": ["Manage task records"],
            "requirements": [],
            "critical_missing_information": [question, optional, known],
            "missing_information": [question, optional, known],
            "clarification_questions": [question, optional, known],
            "assumptions": ["List tasks in creation order unless a sort order is requested."],
            "recommendations": [recommendation],
            "ambiguities": [{
                "description": "Deletion permanence is unspecified.", "severity": "high",
                "clarification_question": question, "related_requirement_titles": ["Users can delete tasks."],
            }],
        })
        second = initial.model_copy(update={
            "clarification_questions": [paraphrase, optional],
            "critical_missing_information": [paraphrase, optional],
            "missing_information": [paraphrase, optional],
            "ambiguities": [],
        })
        conflict_question = "Which instruction takes precedence: permanent deletion or 30-day retention?"
        conflict = second.model_copy(update={
            "contradictions": [SpecificationIssue(
                description="Permanent deletion conflicts with the explicit instruction to retain records for 30 days.",
                severity="high", clarification_question=conflict_question,
                related_requirement_titles=["Users can delete tasks."],
            )],
        })
        analyzer = AsyncMock(side_effect=[initial, second, second, conflict])
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=analyzer):
            intake = self.call("POST", "/api/v1/projects/intake", json={"name": "TaskFlow", "description": TASKFLOW})
            self.assertEqual(intake.status_code, 201, intake.text)
            data = intake.json()
            base = f"/api/v1/projects/{data['project_id']}"
            self.assertEqual(data["total_requirements"], 4)
            self.assertEqual(data["clarification_questions"], [question])
            requirements = self.call("GET", f"{base}/requirements").json()
            requirement_ids = {item["id"] for item in requirements}
            create_requirement = next(item for item in requirements if "create" in item["title"].lower())
            duplicate_requirement = self.call("POST", f"{base}/requirements", json={
                "title": "Add a task", "description": "A user can add a task.", "category": "functional",
            })
            self.assertEqual(duplicate_requirement.status_code, 201, duplicate_requirement.text)
            self.assertEqual(duplicate_requirement.json()["id"], create_requirement["id"])
            clarification = self.call("GET", f"{base}/clarifications").json()[0]
            delete_requirement = next(item for item in requirements if "delete" in item["title"].lower())
            self.assertEqual(clarification["requirement_id"], delete_requirement["id"])
            self.assertEqual(data["readiness"]["status"], "needs_clarification")
            self.assertEqual(data["specification"]["assumptions"], initial.assumptions)
            duplicate = self.call("POST", f"{base}/clarifications", json={
                "question": paraphrase, "requirement_id": delete_requirement["id"],
            })
            self.assertEqual(duplicate.status_code, 201, duplicate.text)
            self.assertEqual(duplicate.json()["id"], clarification["id"])

            answered = self.call("POST", f"/api/v1/clarifications/{clarification['id']}/answer",
                                 json={"answer": "Deleted tasks are permanently erased."})
            self.assertEqual(answered.status_code, 200, answered.text)
            current = self.call("GET", f"{base}/specifications/latest").json()
            self.assertEqual(current["analysis"]["readiness"]["status"], "ready_for_review")
            enriched = self.call("GET", f"/api/v1/requirements/{delete_requirement['id']}").json()
            self.assertIn("permanently erased", enriched["confirmation_note"])

            refreshed = self.call("POST", f"{base}/analyze")
            self.assertEqual(refreshed.status_code, 201, refreshed.text)
            latest = refreshed.json()
            self.assertEqual(latest["clarification_questions"], [])
            self.assertEqual(latest["missing_information"], [])
            self.assertEqual(latest["critical_missing_information"], [])
            self.assertEqual(latest["total_requirements"], 4)
            for _ in range(2):
                rerun = self.call("POST", f"{base}/analyze")
                self.assertEqual(rerun.status_code, 201, rerun.text)
                latest = rerun.json()
                self.assertEqual(latest["clarification_questions"], [])
                self.assertEqual(latest["total_requirements"], 4)
            self.assertEqual(analyzer.await_count, 2)

            reviewed = self.call("POST", f"{base}/analyses/{latest['analysis_id']}/review", json={
                "analysis": {key: value for key, value in latest.items()
                             if key not in {"analysis_id", "analysis_version"}},
                "decisions": [{"suggestion_id": "REC-csv", "decision": "rejected"}],
            })
            self.assertEqual(reviewed.status_code, 201, reviewed.text)
            generated = self.call("POST", f"{base}/specifications/generate")
            self.assertEqual(generated.status_code, 201, generated.text)
            self.assertEqual(generated.json()["specification"]["recommendations"], [])
            self.assertEqual({item["id"] for item in self.call("GET", f"{base}/requirements").json()}, requirement_ids)
            self.assertEqual([item["status"] for item in self.call("GET", f"{base}/clarifications").json()], ["answered"])

            contradictory = self.call("POST", f"{base}/specifications/generate", json={
                "context": "Retain deleted task records for 30 days.",
            })
            self.assertEqual(contradictory.status_code, 409, contradictory.text)
            self.assertIn(conflict_question, contradictory.json()["detail"]["outstanding_questions"])
            saved = self.call("GET", f"{base}/clarifications").json()
            self.assertEqual([item["status"] for item in saved], ["answered", "unanswered"])
            self.assertEqual(saved[0]["id"], clarification["id"])

    def test_specification_exposes_requested_technology_preference_buckets(self):
        technology = TechnicalConstraint(
            description="Python", origin="llm_explicit", source_text="Use Python",
        )
        analysis = UnifiedAnalysis(
            project_id=self.project_id, total_requirements=0, requirements=[],
            specification=ProjectSpecification(technology_preferences={
                "programming_language": [technology],
                "backend": [TechnicalConstraint(description="FastAPI", origin="recommendation")],
                "database": [TechnicalConstraint(description="MySQL", origin="llm_explicit")],
                "ai_ml": [TechnicalConstraint(description="Ollama", origin="recommendation")],
                "integrations": [TechnicalConstraint(description="Clinic calendar", origin="user_text")],
                "deployment": [TechnicalConstraint(description="On-premises", origin="llm_explicit")],
            }),
        )
        payload = analysis.model_dump(mode="json")["specification"]["technology_preferences"]
        self.assertEqual(payload["programming_language"][0]["description"], "Python")
        self.assertEqual(payload["backend"][0]["origin"], "recommendation")
        self.assertEqual(payload["ai_ml"][0]["description"], "Ollama")
        self.assertEqual(payload["deployment"][0]["description"], "On-premises")

    def test_change_intelligence_detects_changes_duplicates_conflicts_and_dependencies(self):
        first_id = self._seed_requirement("FR-001", "Manage accounts", "Users can manage accounts.")
        second_id = self._seed_requirement("NFR-001", "Secure storage", "Files must be encrypted at rest.", "security", "high")
        db = self.Session()
        db.add(RequirementDependency(requirement_id=first_id, depends_on_requirement_id=second_id))
        db.commit()
        existing = db.query(Requirement).filter_by(project_id=self.project_id).all()
        dependency = db.query(RequirementDependency).one()
        proposed = [
            AnalyzedRequirement(
                requirement_id="FR-001", title="Manage accounts", description="Users can manage accounts and sessions.",
                category="functional", priority="medium", origin="user_text",
            ),
            AnalyzedRequirement(
                title="Export reports", description="Users can export reports.", category="functional",
                priority="low", origin="user_text",
            ),
            AnalyzedRequirement(
                title="Export reports", description="Users can export reports.", category="functional",
                priority="low", origin="user_text",
            ),
        ]
        contradiction = SpecificationIssue(
            description="The schedule statements conflict.", related_requirement_titles=["Manage accounts"],
            clarification_question="Should the requirement allow account deletion?", severity="high",
        )
        report = requirement_change_intelligence.compare(
            existing, proposed, authoritative=True, existing_dependencies=[dependency],
            contradictions=[contradiction],
        )
        self.assertEqual(len(report.introduced), 1)
        self.assertEqual(len(report.modified), 1)
        self.assertEqual(len(report.removed), 1)
        self.assertEqual(len(report.duplicates), 1)
        self.assertEqual(len(report.conflicts), 1)
        self.assertTrue(any(item.change_type == "dependency_affected" for item in report.affected_dependencies))
        self.assertGreaterEqual(len(report.approval_changes), 4)
        db.close()

    def test_refresh_defers_significant_changes_until_approval_and_preserves_history(self):
        self._seed_requirement("FR-001", "Upload files", "Users can upload project files.")
        removed_id = self._seed_requirement("FR-002", "List files", "Users can list project files.")
        first = AnalyzedRequirement(
            requirement_id="FR-001", title="Upload files", description="Users can upload and virus-scan project files.",
            category="functional", priority="high", requirement_kind="FR", source_text="upload files",
            origin="user_text",
        )
        added = AnalyzedRequirement(
            title="Encrypt files", description="Project files must be encrypted at rest.", category="security",
            priority="high", requirement_kind="NFR", source_text="files must be encrypted",
            origin="llm_explicit",
        )
        proposed = [first, added]
        analysis = UnifiedAnalysis(
            project_id=self.project_id, project_type="web application", objectives=["Protect project files"],
            total_requirements=2, requirements=proposed,
            specification=ProjectSpecification(requirements=proposed),
        )
        with patch("app.api.routes.project_intelligence.requirement_analyzer.analyze_with_llm", new=AsyncMock(return_value=analysis)) as mock_analyze:
            response = self.call("POST", f"/api/v1/projects/{self.project_id}/intelligence/refresh", json={
                "new_information": "Please update file protection.",
                "proposed_requirements": [
                    {"requirement_id": "FR-001", "title": first.title, "description": first.description,
                     "category": first.category, "priority": first.priority, "requirement_kind": "FR",
                     "source_text": first.source_text},
                    {"title": added.title, "description": added.description, "category": added.category,
                     "priority": added.priority, "requirement_kind": "NFR", "source_text": added.source_text},
                ],
                "authoritative_requirement_set": True,
            })
        self.assertEqual(response.status_code, 201, response.text)
        mock_analyze.assert_awaited_once()
        result = response.json()
        self.assertEqual(len(result["changes"]["modified"]), 1)
        self.assertEqual(len(result["changes"]["introduced"]), 1)
        self.assertEqual(len(result["changes"]["removed"]), 1)
        self.assertGreaterEqual(len(result["pending_decisions"]), 3)

        db = self.Session()
        old = db.query(Requirement).filter_by(project_id=self.project_id, requirement_code="FR-001").one()
        old_removed = db.get(Requirement, removed_id)
        self.assertEqual(old.description, "Users can upload project files.")
        self.assertEqual(old_removed.status, "identified")
        history = db.get(ProjectAnalysis, result["analysis_id"])
        self.assertIn("requirement_changes", history.analysis_result)
        modified_decision = next(item for item in result["pending_decisions"] if item["change_payload"]["change_type"] == "modified")
        new_decision = next(item for item in result["pending_decisions"] if item["change_payload"]["change_type"] == "introduced")
        removed_decision = next(item for item in result["pending_decisions"] if item["change_payload"]["change_type"] == "removed")
        dependency_decisions = [item for item in result["pending_decisions"] if item["change_payload"]["change_type"] == "dependency_affected"]
        db.close()

        for decision in (modified_decision, new_decision, removed_decision):
            review = self.call("PATCH", f"/api/v1/projects/{self.project_id}/intelligence/decisions/{decision['id']}", json={
                "approval_status": "approved", "review_note": "Reviewed with the project owner",
            })
            self.assertEqual(review.status_code, 200, review.text)
            self.assertEqual(review.json()["decision_source"], "ai_recommendation")
            self.assertEqual(review.json()["reviewed_by"], "user")
        if dependency_decisions:
            rejected = self.call("PATCH", f"/api/v1/projects/{self.project_id}/intelligence/decisions/{dependency_decisions[0]['id']}", json={
                "approval_status": "rejected", "review_note": "Keep the current dependency",
            })
            self.assertEqual(rejected.status_code, 200)

        db = self.Session()
        old = db.query(Requirement).filter_by(project_id=self.project_id, requirement_code="FR-001").one()
        self.assertEqual(old.description, first.description)
        self.assertEqual(old.origin, "confirmed_after_clarification")
        self.assertEqual(db.get(Requirement, removed_id).status, "superseded")
        self.assertEqual(db.query(Requirement).filter_by(project_id=self.project_id).count(), 3)
        stored_history = db.get(ProjectAnalysis, result["analysis_id"]).analysis_result["requirement_changes"]
        self.assertIn("Users can upload project files.", json.dumps(stored_history))
        self.assertEqual(db.get(ProjectAnalysis, result["analysis_id"]).analysis_status, "reviewed")
        self.assertIsNotNone(db.get(ProjectAnalysis, result["analysis_id"]).approved_at)
        db.close()

        latest_changes = self.call("GET", f"/api/v1/projects/{self.project_id}/intelligence/changes")
        self.assertEqual(latest_changes.status_code, 200)
        self.assertEqual(latest_changes.json()["analysis_id"], result["analysis_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
