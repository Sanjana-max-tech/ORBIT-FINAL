"""Deterministic coverage for the new project intake classification layer."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base, get_db
from app.llm.ollama_client import OllamaRequestTimeout, OllamaResourceError
from app.main import app
from app.models import Project, Requirement
from app.intelligence.project_classifier import ProjectClassifier
from app.intelligence.requirement_analyzer import RequirementAnalyzer
from app.schemas.llm import AnalyzedRequirement, ProjectSemanticAnalysis, UnifiedAnalysis
from app.schemas.requirement import AcceptanceCriteriaDraft
from app.services.clarification_resolution import reconcile_clarifications
from app.services.persistence import persist_project_analysis


class ProjectClassificationTests(unittest.TestCase):
    def test_classifies_multiple_types_domain_and_only_stated_technologies(self):
        classifier = ProjectClassifier()
        result = classifier.classify(
            "An online learning platform for students. Build a web app with Python and PostgreSQL."
        )
        self.assertEqual(result["primary_business_domain"], "Education")
        self.assertIn("web application", result["project_types"])
        self.assertIn("Python", result["technology_preferences"])
        self.assertIn("PostgreSQL", result["technology_preferences"])
        self.assertNotIn("React", result["technology_preferences"])

    def test_acceptance_criterion_validation_uses_observable_outcomes_without_numbers(self):
        self.assertIsNone(RequirementAnalyzer.criterion_feedback(
            "The system displays the selected course in the student's schedule."
        ))
        self.assertIsNotNone(RequirementAnalyzer.criterion_feedback("The system works quickly."))
        self.assertIsNotNone(RequirementAnalyzer.criterion_feedback("Course registration is supported."))

    def test_answered_information_gap_is_removed_from_analysis_completeness(self):
        question = "What needs to be decided about payment provider?"
        analysis = UnifiedAnalysis(
            project_id=21,
            total_requirements=0,
            requirements=[],
            missing_information=["payment provider"],
            clarification_questions=[question],
        )
        row = SimpleNamespace(id=9, question=question, answer=None, status="unanswered")
        open_analysis = reconcile_clarifications(analysis, [row])
        self.assertEqual(open_analysis.missing_information, ["payment provider"])
        self.assertEqual(open_analysis.specification.open_questions, [question])

        row.status = "answered"
        row.answer = "No external payment provider is needed."
        resolved = reconcile_clarifications(analysis, [row])
        self.assertEqual(resolved.missing_information, [])
        self.assertEqual(resolved.clarification_questions, [])
        self.assertEqual(resolved.specification.clarification_answers[0].answer, row.answer)

    def test_complexity_is_explainable_and_rule_based(self):
        result = ProjectClassifier.assess_complexity(
            modules=["Courses", "Exams", "Certificates"], roles=["Student", "Teacher", "Admin"],
            integrations=["Payment provider"], entities=["Course", "Exam", "Certificate", "User"],
            text="The system must support high availability and concurrent users.",
        )
        self.assertEqual(result["level"], "complex")
        self.assertEqual(result["method"], "deterministic_rule_score")
        self.assertTrue(any("modules" in reason for reason in result["reasons"]))


class IntakeAnalysisTests(unittest.IsolatedAsyncioTestCase):
    async def test_intake_keeps_explicit_requirements_separate_and_deduplicates(self):
        brief = (
            "An online learning platform for students and teachers built with Python, FastAPI, "
            "PostgreSQL and AWS. Users must sign in. Teachers must upload courses."
        )
        payload = {
            "project_type": None,
            "objectives": ["Deliver online courses"],
            "problem_statement": "Teachers need to deliver courses online.",
            "proposed_solution": "An online learning platform.",
            "intended_users": ["Students", "Teachers"],
            "expected_outcomes": ["Students can access courses"],
            "requirements": [{
                "title": "User login", "description": "Users must sign in", "category": "functional",
                "evidence": "explicit", "evidence_assessment": "supported", "requirement_kind": "FR",
                "acceptance_criteria": [], "source_text": "Users must sign in",
            }],
            "inferred_requirements": [{
                "title": "Track progress", "description": "Students can track course progress",
                "category": "functional", "evidence": "inferred",
            }],
            "recommendations": [],
            "user_roles": [{"name": "Teacher", "description": "Uploads courses", "source_text": "Teachers must upload courses", "origin": "llm_explicit"}],
            "workflows": [{"name": "Course upload", "steps": ["Teacher uploads a course"], "source_text": "Teachers must upload courses", "origin": "llm_explicit"}],
            "business_rules": [], "technical_specification": {}, "data_entities": [], "dependencies": [],
            "external_integrations": [], "security_requirements": [], "infrastructure_requirements": [],
            "missing_information": ["payment policy"],
            "clarification_questions": ["Which payment methods should the learning platform support?"],
            "potential_risks": [], "ambiguities": [], "contradictions": [],
            "critical_missing_information": [], "objective_clarity": "clear",
        }
        payload["requirements"] = [payload["requirements"][0], payload["requirements"][0]]
        semantic = ProjectSemanticAnalysis.model_validate(payload)
        analyzer = RequirementAnalyzer()
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await analyzer.analyze_with_llm(1, brief, evidence_text=brief, project_name="Learning")

        self.assertEqual(result.classification.primary_business_domain, "Education")
        self.assertEqual(result.classification.primary_project_type, "web application")
        self.assertEqual(sum(item.origin == "llm_explicit" for item in result.requirements), 1)
        self.assertEqual(sum(
            item.origin == "user_text" and item.description.casefold().rstrip(".") == "users must sign in"
            for item in result.requirements
        ), 1)
        self.assertEqual(result.inferred_requirements[0].evidence, "inferred")
        self.assertEqual(result.specification.modules, ["Course upload"])
        self.assertEqual(result.prioritized_questions, [])
        self.assertEqual(result.specification.assumptions, [])
        self.assertEqual(result.specification.inferred_requirements[0].title, "Track progress")
        self.assertEqual(result.specification.recommendations, [])
        preferences = result.specification.technology_preferences
        self.assertEqual(preferences.programming_language[0].description, "Python")
        self.assertEqual(preferences.backend[0].description, "FastAPI")
        self.assertEqual(preferences.database[0].description, "PostgreSQL")
        self.assertEqual(preferences.deployment[0].description, "AWS")
        self.assertTrue(all(item.origin == "user_text" for item in preferences.programming_language))


class IntakeApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.session_factory = sessionmaker(bind=self.engine, autoflush=False, expire_on_commit=False)

        def override_get_db():
            db = self.session_factory()
            try:
                yield db
            finally:
                db.close()

        self.override = override_get_db
        app.dependency_overrides[get_db] = override_get_db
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

    def test_natural_language_submission_persists_versioned_intake_and_read_routes(self):
        async def analyze(project_id, description, *args, **kwargs):
            return UnifiedAnalysis(
                project_id=project_id,
                project_type="web application",
                classification={
                    "project_types": ["web application"], "primary_project_type": "web application",
                    "business_domains": ["Education"], "primary_business_domain": "Education",
                    "technology_preferences": [], "classification_basis": "explicit_text",
                },
                objectives=["Support online learning"],
                total_requirements=0,
                requirements=[],
                clarification_questions=["Which payment methods should the course platform support?"],
                prioritized_questions=[{
                    "question": "Which payment methods should the course platform support?",
                    "priority": "critical", "category": "integrations",
                }],
            )

        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(side_effect=analyze)):
            response = self.call("POST", "/api/v1/projects/intake", json={
                "description": "I want to build an online learning platform for students and teachers.",
            })
        self.assertEqual(response.status_code, 201, response.text)
        result = response.json()
        project_id = result["project_id"]
        self.assertEqual(result["analysis_version"], 1)

        classification = self.call("GET", f"/api/v1/projects/{project_id}/classification")
        self.assertEqual(classification.status_code, 200, classification.text)
        self.assertEqual(classification.json()["classification"]["primary_business_domain"], "Education")

        specification = self.call("GET", f"/api/v1/projects/{project_id}/specification")
        self.assertEqual(specification.status_code, 200, specification.text)
        self.assertEqual(specification.json()["analysis_version"], 1)
        self.assertEqual(specification.json()["readiness"]["status"], "needs_clarification")

        prioritized = self.call("GET", f"/api/v1/projects/{project_id}/questions")
        self.assertEqual(prioritized.status_code, 200, prioritized.text)
        self.assertEqual(prioritized.json()["questions"][0]["priority"], "critical")

        questions = self.call("GET", f"/api/v1/projects/{project_id}/clarifications")
        self.assertEqual(questions.status_code, 200, questions.text)
        self.assertEqual(questions.json()[0]["category"], "integrations")
        answered = self.call("POST", f"/api/v1/clarifications/{questions.json()[0]['id']}/answer", json={"answer": "Card payments"})
        self.assertEqual(answered.status_code, 200, answered.text)
        self.assertEqual(answered.json()["status"], "answered")

    def test_reanalysis_preserves_user_requirement_and_only_passes_open_questions(self):
        project = self.call("POST", "/api/v1/projects/", json={
            "name": "Authoritative requirements", "description": "A portal for staff.",
        }).json()
        project_id = project["id"]
        requirement = self.call("POST", f"/api/v1/projects/{project_id}/requirements", json={
            "title": "Staff review requests", "description": "Staff can review submitted requests.",
            "category": "functional", "priority": "high",
        }).json()
        answered = self.call("POST", f"/api/v1/projects/{project_id}/clarifications", json={
            "question": "Which staff role reviews requests?", "category": "workflow",
        }).json()
        self.call("POST", f"/api/v1/clarifications/{answered['id']}/answer", json={"answer": "Department managers."})
        deferred = self.call("POST", f"/api/v1/projects/{project_id}/clarifications", json={
            "question": "Should staff export monthly reports?", "category": "workflow",
        }).json()
        self.call("PATCH", f"/api/v1/clarifications/{deferred['id']}", json={
            "action": "defer", "reason": "Decide after initial release.",
        })

        changed = AnalyzedRequirement(
            requirement_id=requirement["requirement_code"], title="Model replacement",
            description="Staff can review and approve submitted requests.", category="functional",
            priority="low", origin="llm_explicit", source_text="Staff can review requests.",
        )
        with self.session_factory() as db:
            persist_project_analysis(db, db.get(Project, project_id), UnifiedAnalysis(
                project_id=project_id, total_requirements=1, requirements=[changed],
            ), model_name="test", commit=True, discovery=True)
            saved = db.get(Requirement, requirement["id"])
            self.assertEqual(saved.title, requirement["title"])
            self.assertEqual(saved.description, requirement["description"])
            self.assertEqual(saved.priority, requirement["priority"])

        captured = {}
        async def analyze(_project_id, _brief, context, *_args, **_kwargs):
            captured["context"] = context
            return UnifiedAnalysis(project_id=project_id, total_requirements=0, requirements=[])

        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm", new=AsyncMock(side_effect=analyze)):
            response = self.call("POST", f"/api/v1/projects/{project_id}/analyze", json={"context": "Follow-up analysis"})
        self.assertEqual(response.status_code, 201, response.text)
        outstanding = captured["context"].split("Still-unanswered questions:\n", 1)[-1]
        self.assertNotIn(deferred["question"], outstanding)
        self.assertIn("Department managers.", captured["context"])

    def test_analysis_failure_after_answer_does_not_undo_saved_clarification(self):
        question = "Which payment methods should the course platform support?"
        async def initial_analysis(project_id, *_args, **_kwargs):
            return UnifiedAnalysis(
                project_id=project_id, total_requirements=0, requirements=[],
                clarification_questions=[question],
                prioritized_questions=[{"question": question, "priority": "critical", "category": "integrations"}],
            )
        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
                   new=AsyncMock(side_effect=initial_analysis)):
            created = self.call("POST", "/api/v1/projects/intake", json={
                "description": "Build an online course platform for learners.",
            })
        self.assertEqual(created.status_code, 201, created.text)
        project_id = created.json()["project_id"]
        clarification = self.call("GET", f"/api/v1/projects/{project_id}/clarifications").json()[0]
        saved = self.call("POST", f"/api/v1/clarifications/{clarification['id']}/answer", json={
            "answer": "Card payments.",
        })
        self.assertEqual(saved.status_code, 200, saved.text)

        with patch("app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
                   new=AsyncMock(side_effect=OllamaRequestTimeout("simulated timeout"))):
            failed = self.call("POST", f"/api/v1/projects/{project_id}/analyze", json={"context": "Retry analysis"})
        self.assertEqual(failed.status_code, 504, failed.text)
        persisted = self.call("GET", f"/api/v1/projects/{project_id}/clarifications").json()[0]
        self.assertEqual(persisted["status"], "answered")
        self.assertEqual(persisted["answer"], "Card payments.")

    def test_acceptance_criteria_generation_returns_drafts_and_saves_only_clarifications(self):
        project_response = self.call("POST", "/api/v1/projects/", json={
            "name": "Criteria workflow", "description": "Patients can book appointments.",
        })
        self.assertEqual(project_response.status_code, 201, project_response.text)
        project_id = project_response.json()["id"]
        requirement_response = self.call("POST", f"/api/v1/projects/{project_id}/requirements", json={
            "title": "Book appointment", "description": "Patients can book an available appointment.",
            "category": "functional", "priority": "high",
        })
        self.assertEqual(requirement_response.status_code, 201, requirement_response.text)
        requirement = requirement_response.json()
        provider = SimpleNamespace(generate_structured=AsyncMock(return_value=SimpleNamespace(value=AcceptanceCriteriaDraft(
            criteria=[
                "The system displays the selected appointment in the patient's schedule.",
                "The system confirms a booking within 5 seconds.",
            ],
            clarification_questions=[],
        ))))

        with patch("app.api.routes.requirements.get_provider", return_value=provider):
            response = self.call(
                "POST",
                f"/api/v1/projects/{project_id}/requirements/{requirement['requirement_code']}/acceptance-criteria/generate",
                json={},
            )

        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(len(result["criteria"]), 1)
        self.assertEqual(result["criteria"][0]["validation_feedback"], "")
        self.assertEqual(len(result["clarification_questions"]), 1)
        self.assertIn("within 5 seconds", result["clarification_questions"][0])
        with self.session_factory() as db:
            saved_requirement = db.get(Requirement, requirement["id"])
            self.assertEqual(saved_requirement.acceptance_criteria, [])

    def test_model_resource_failure_returns_actionable_error_and_rolls_back_project(self):
        with patch(
            "app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
            new=AsyncMock(side_effect=OllamaResourceError(
                "Ollama could not load the configured model with currently available resources. "
                "Free system or GPU memory, or configure a smaller model."
            )),
        ):
            response = self.call("POST", "/api/v1/projects/intake", json={
                "description": "Build a project intake test application.",
            })

        self.assertEqual(response.status_code, 503, response.text)
        self.assertIn("Free system or GPU memory", response.json()["detail"])
        with self.session_factory() as db:
            self.assertEqual(db.query(Project).count(), 0)

    def test_model_timeout_returns_gateway_timeout_and_rolls_back_project(self):
        with patch(
            "app.api.routes.analyses.requirement_analyzer.analyze_with_llm",
            new=AsyncMock(side_effect=OllamaRequestTimeout("Ollama request timed out")),
        ):
            response = self.call("POST", "/api/v1/projects/intake", json={
                "description": "Build a project intake test application.",
            })

        self.assertEqual(response.status_code, 504, response.text)
        self.assertEqual(response.json()["detail"], "Ollama analysis timed out")
        with self.session_factory() as db:
            self.assertEqual(db.query(Project).count(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
