import unittest
from datetime import datetime

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base
from app.core.governance import required_permission
from app.models import AuditEvent, EvaluationResult, EvaluationRun, Project, ProjectAnalysis, ProjectDecision, Requirement
from app.services.audit import list_events, record_event
from app.services.evaluation import run_deterministic_evaluation
from app.services.knowledge import list_evidence, record_analysis_evidence
from evaluation.runner import evaluate_cases, load_cases


class ReliabilityLayerTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        @event.listens_for(self.engine, "connect")
        def foreign_keys(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db = self.Session()
        self.project = Project(name="Trace test", description="Users can export finance reports.")
        self.db.add(self.project)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_audit_event_filtering_and_project_isolation(self):
        record_event(self.db, project_id=self.project.id, category="requirement", action="requirement.created",
                     entity_type="requirement", entity_id=7, actor_type="user", actor_id="tester",
                     correlation_id="trace-1", changes={"fields": ["title"]})
        self.db.commit()
        rows = list_events(self.db, self.project.id, category="requirement", entity_id="7")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].actor_id, "tester")
        self.assertNotIn("secret", str(rows[0].metadata_json).casefold())

    def test_analysis_evidence_is_persisted_and_retrievable(self):
        req = Requirement(project_id=self.project.id, requirement_code="FR-001", requirement_kind="FR",
                          title="Export reports", description="Users can export reports.", category="functional",
                          priority="medium", origin="user_text", source_text="Users can export finance reports.",
                          acceptance_criteria=[], status="identified")
        self.db.add(req)
        self.db.flush()
        analysis = ProjectAnalysis(project_id=self.project.id, analysis_version=1, model_provider="ollama",
            model_name="qwen2.5:7b", original_input=self.project.description,
            analysis_result={"requirements": [{"requirement_id": "FR-001", "title": "Export reports"}]})
        self.db.add(analysis)
        self.db.flush()
        record_analysis_evidence(self.db, analysis)
        self.db.commit()
        rows = list_evidence(self.db, self.project.id, requirement_id=req.id)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].provenance, "user_text")
        self.assertEqual(rows[0].evidence[0]["text"], req.source_text)

    def test_evaluation_metrics_and_model_comparison(self):
        cases = [{"id": "case", "expected": {"domain": "finance", "terms": ["report"]}}]
        report = evaluate_cases(cases, lambda _: {"domain": "finance", "feature": "report export"}, "mock")
        self.assertEqual((report["passed"], report["failed"], report["accuracy"]), (1, 0, 1.0))
        bad = evaluate_cases(cases, lambda _: {"domain": "healthcare"})
        self.assertEqual(bad["results"][0]["failure_category"], "quality_assertion")
        self.assertTrue(bad["semantic_metrics_are_estimates"])

    def test_dataset_covers_requested_domains(self):
        cases = load_cases()
        domains = {item["domain"] for item in cases}
        self.assertTrue({"finance", "healthcare", "education", "e-commerce", "recruitment",
                         "enterprise", "ai", "social", "unknown"}.issubset(domains))

    def test_deterministic_evaluation_persists_case_history(self):
        run = run_deterministic_evaluation(self.db)
        self.assertEqual(run.total_cases, 9)
        self.assertEqual(run.passed_cases, 9)
        self.assertEqual(self.db.query(EvaluationResult).filter_by(evaluation_run_id=run.id).count(), 9)

    def test_specification_decisions_use_existing_approver_permission(self):
        for action in ("submit", "approve", "reject"):
            path = f"/api/v1/projects/{self.project.id}/specifications/9/{action}"
            expected = "write" if action == "submit" else "approve"
            self.assertEqual(required_permission("POST", path), expected)


if __name__ == "__main__":
    unittest.main()
