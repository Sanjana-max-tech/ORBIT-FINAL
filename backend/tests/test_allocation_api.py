import unittest
from datetime import datetime
from unittest.mock import patch

import httpx
from sqlalchemy import create_engine
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.session import Base, get_db
from app.main import app
from app.models import (
    AllocationDecision, AllocationHistory, ImplementationPlan, ImplementationTask,
    Project, ProjectAnalysis, Requirement, TaskDependency,
)


class FakeOllama:
    async def list_models(self):
        return ["python-local"]

    async def model_details(self, model):
        return {"name": model, "provider": "ollama", "available": True,
                "capabilities": ["python"], "details": {"family": "test"},
                "context_window": None, "limitations": "Test metadata only"}


class AllocationApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        @event.listens_for(self.engine, "connect")
        def _enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        db = self.Session()
        self.project = Project(name="Allocation API test", description="Test project")
        db.add(self.project)
        db.flush()
        self.requirement = Requirement(
            project_id=self.project.id, title="Build Python API",
            description="Build a Python API for user records.", category="technical",
            priority="high", origin="user_text", requirement_code="FR-001",
            requirement_kind="FR", acceptance_criteria=[{
                "description": "The API creates and retrieves records.", "basis": "Confirmed requirement",
            }], status="identified",
        )
        db.add(self.requirement)
        db.flush()
        self.requirement_two = Requirement(
            project_id=self.project.id, title="Write user guide",
            description="Write documentation for the Python API.", category="functional",
            priority="medium", origin="user_text", requirement_code="FR-002",
            requirement_kind="FR", acceptance_criteria=[], status="identified",
        )
        db.add(self.requirement_two)
        db.flush()
        self.project_id, self.requirement_id = self.project.id, self.requirement.id
        self.requirement_two_id = self.requirement_two.id
        self.analysis = self._analysis(db, 1, "approved")
        self.analysis_id = self.analysis.id
        db.commit()
        db.close()

        def override_get_db():
            session = self.Session()
            try:
                yield session
            finally:
                session.close()

        self.original_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_db] = override_get_db
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver")
        self.ollama_patch = patch("app.api.routes.allocation.OllamaClient", FakeOllama)
        self.ollama_patch.start()

    def _result(self, readiness="ready_for_review", validation="approved"):
        return {
            "readiness": {"status": readiness}, "specification": {"validation_status": validation},
            "dependencies": [{
                "requirement_title": "Write user guide", "depends_on_title": "Build Python API",
                "origin": "user_text",
            }],
            "requirements": [{
                "requirement_id": "FR-001", "title": "Build Python API",
                "description": "Build a Python API for user records.", "category": "technical",
                "priority": "high", "acceptance_criteria": [{
                    "description": "The API creates and retrieves records.", "basis": "Confirmed requirement",
                }],
            }, {
                "requirement_id": "FR-002", "title": "Write user guide",
                "description": "Write documentation for the Python API.", "category": "functional",
                "priority": "medium", "acceptance_criteria": [],
            }],
            "external_integrations": [],
        }

    def _analysis(self, db, version, status, result=None):
        row = ProjectAnalysis(
            project_id=self.project.id, analysis_version=version, analysis_status=status,
            approved_at=datetime.utcnow() if status == "approved" else None,
            original_input="Test project", analysis_result=result or self._result(),
        )
        db.add(row)
        db.flush()
        return row

    async def asyncTearDown(self):
        self.ollama_patch.stop()
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.original_overrides)
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    async def test_registry_and_full_plan_decision_history(self):
        registry = await self.client.get("/api/v1/models")
        self.assertEqual(registry.status_code, 200, registry.text)
        self.assertEqual(registry.json()["models"][0]["name"], "python-local")

        created = await self.client.post(
            f"/api/v1/projects/{self.project_id}/allocation-plan", json={"mode": "programmer"}
        )
        self.assertEqual(created.status_code, 200, created.text)
        original = created.json()
        self.assertEqual(original["analysis_id"], self.analysis_id)
        self.assertEqual(original["tasks"][0]["requirement_ids"], [self.requirement_id])
        self.assertEqual(original["tasks"][0]["recommendation"]["resource"], "python-local")
        self.assertEqual(original["execution_order"], ["TASK-001", "TASK-002"])
        self.assertEqual(original["tasks"][1]["dependencies"], ["TASK-001"])

        decision = await self.client.patch(
            f"/api/v1/projects/{self.project_id}/allocation-plan/tasks/TASK-001/decision",
            json={"status": "approved", "resource_type": "ai_model", "resource": "python-local",
                  "analysis_id": self.analysis_id, "plan_id": original["plan_id"]},
        )
        self.assertEqual(decision.status_code, 200, decision.text)
        history = await self.client.get(
            f"/api/v1/projects/{self.project_id}/allocation-plans/{original['plan_id']}/tasks/TASK-001/history"
        )
        self.assertEqual([item["decision_action"] for item in history.json()], ["recommended", "approved"])
        individual_task = await self.client.get(
            f"/api/v1/projects/{self.project_id}/allocation-plans/{original['plan_id']}/tasks/TASK-002"
        )
        self.assertEqual(individual_task.status_code, 200, individual_task.text)
        self.assertEqual(individual_task.json()["dependencies"], ["TASK-001"])

        regenerated = await self.client.post(
            f"/api/v1/projects/{self.project_id}/allocation-plan",
            json={"analysis_id": self.analysis_id, "mode": "non_programmer"},
        )
        self.assertEqual(regenerated.status_code, 200, regenerated.text)
        current = regenerated.json()
        self.assertNotEqual(current["plan_id"], original["plan_id"])
        self.assertEqual(current["revision"], 2)

        rejected = await self.client.patch(
            f"/api/v1/projects/{self.project_id}/allocation-plan/tasks/TASK-001/decision",
            json={"status": "rejected", "resource_type": "human", "resource": "Senior Python developer",
                  "analysis_id": self.analysis_id, "plan_id": current["plan_id"]},
        )
        self.assertEqual(rejected.status_code, 200, rejected.text)
        self.assertEqual(rejected.json()["recommendation"]["resource"], "Senior Python developer")

        old = await self.client.get(
            f"/api/v1/projects/{self.project_id}/allocation-plan",
            params={"analysis_id": self.analysis_id, "plan_id": original["plan_id"]},
        )
        self.assertEqual(old.status_code, 200, old.text)
        self.assertEqual(old.json()["tasks"][0]["approval_status"], "approved")
        rejected_history = await self.client.get(
            f"/api/v1/projects/{self.project_id}/allocation-plan",
            params={"analysis_id": self.analysis_id, "plan_id": current["plan_id"]},
        )
        self.assertEqual(rejected_history.json()["status"], "rejected")

        db = self.Session()
        version_two = self._analysis(db, 2, "approved")
        version_two_id = version_two.id
        db.commit()
        db.close()
        other = await self.client.post(
            f"/api/v1/projects/{self.project_id}/allocation-plan", json={"analysis_id": version_two_id}
        )
        self.assertEqual(other.status_code, 200, other.text)
        self.assertEqual(other.json()["analysis_id"], version_two_id)
        latest = await self.client.get(f"/api/v1/projects/{self.project_id}/allocation-plan")
        self.assertEqual(latest.json()["analysis_id"], version_two_id)
        previous = await self.client.get(
            f"/api/v1/projects/{self.project_id}/allocation-plan", params={"analysis_id": self.analysis_id}
        )
        self.assertEqual(previous.json()["plan_id"], current["plan_id"])
        all_plans = await self.client.get(f"/api/v1/projects/{self.project_id}/allocation-plans")
        self.assertEqual(all_plans.status_code, 200, all_plans.text)
        self.assertEqual(len(all_plans.json()), 3)

        db = self.Session()
        stored_plan = db.query(ImplementationPlan).filter_by(public_id=original["plan_id"]).one()
        self.assertEqual(len(stored_plan.tasks), 2)
        task_row = db.query(ImplementationTask).filter_by(plan_id=stored_plan.id, task_code="TASK-002").one()
        self.assertEqual(task_row.requirement.title, "Write user guide")
        self.assertEqual(task_row.allocation_decision.selected_resource, "Software developer")
        self.assertEqual(db.query(TaskDependency).filter_by(plan_id=stored_plan.id).count(), 1)
        self.assertEqual(db.query(AllocationHistory).filter_by(task_id=task_row.id).count(), 1)
        stored_plan_id = stored_plan.id
        db.close()

        db = self.Session()
        other_plan = db.query(ImplementationPlan).filter_by(public_id=current["plan_id"]).one()
        task_a = db.query(ImplementationTask).filter_by(plan_id=stored_plan_id, task_code="TASK-001").one()
        task_b = db.query(ImplementationTask).filter_by(plan_id=other_plan.id, task_code="TASK-001").one()
        db.add(TaskDependency(plan_id=stored_plan_id, task_id=task_a.id, depends_on_task_id=task_b.id))
        with self.assertRaises(IntegrityError):
            db.commit()
        db.rollback()
        db.close()

    async def test_approval_readiness_and_missing_record_checks(self):
        db = self.Session()
        unapproved = self._analysis(db, 2, "draft")
        missing_requirement = self._analysis(db, 3, "approved", {
            **self._result(), "requirements": [{"title": "Unpersisted", "description": "No DB match"}],
        })
        not_ready = self._analysis(db, 4, "approved", self._result("needs_clarification"))
        no_validation = self._analysis(db, 5, "approved", self._result(validation="ready_for_review"))
        cycle_data = self._result()
        cycle_data["dependencies"] = [
            {"requirement_title": "Build Python API", "depends_on_title": "Write user guide", "origin": "user_text"},
            {"requirement_title": "Write user guide", "depends_on_title": "Build Python API", "origin": "user_text"},
        ]
        cyclic = self._analysis(db, 6, "approved", cycle_data)
        unapproved_ids = [unapproved.id, missing_requirement.id, not_ready.id, no_validation.id]
        cyclic_id = cyclic.id
        db.commit()
        db.close()

        missing_project = await self.client.post("/api/v1/projects/2147483000/allocation-plan")
        self.assertEqual(missing_project.status_code, 404)
        db = self.Session()
        no_analysis_project = Project(name="No analysis", description="No analysis")
        db.add(no_analysis_project)
        db.commit()
        no_analysis_id = no_analysis_project.id
        db.close()
        no_analysis = await self.client.post(f"/api/v1/projects/{no_analysis_id}/allocation-plan")
        self.assertEqual(no_analysis.status_code, 409)

        for analysis_id in unapproved_ids:
            response = await self.client.post(
                f"/api/v1/projects/{self.project_id}/allocation-plan", json={"analysis_id": analysis_id}
            )
            self.assertEqual(response.status_code, 409, response.text)

        cyclic_response = await self.client.post(
            f"/api/v1/projects/{self.project_id}/allocation-plan", json={"analysis_id": cyclic_id}
        )
        self.assertEqual(cyclic_response.status_code, 409, cyclic_response.text)
        db = self.Session()
        self.assertEqual(db.query(ImplementationPlan).filter_by(analysis_id=cyclic_id).count(), 0)
        db.close()

    async def test_transaction_rolls_back_plan_tasks_dependencies_and_decisions(self):
        from app.api.routes import allocation as allocation_route

        with patch.object(allocation_route, "_serialize_plan", side_effect=ValueError("serialization failed")):
            response = await self.client.post(f"/api/v1/projects/{self.project_id}/allocation-plan")
        self.assertEqual(response.status_code, 409, response.text)
        db = self.Session()
        self.assertEqual(db.query(ImplementationPlan).filter_by(analysis_id=self.analysis_id).count(), 0)
        self.assertEqual(db.query(ImplementationTask).count(), 0)
        self.assertEqual(db.query(AllocationDecision).count(), 0)
        self.assertEqual(db.query(TaskDependency).count(), 0)
        self.assertEqual(db.query(AllocationHistory).count(), 0)
        db.close()

    async def test_decision_validation_and_invalid_task(self):
        plan = await self.client.post(f"/api/v1/projects/{self.project_id}/allocation-plan")
        self.assertEqual(plan.status_code, 200, plan.text)
        bad_task = await self.client.patch(
            f"/api/v1/projects/{self.project_id}/allocation-plan/tasks/TASK-999/decision",
            json={"status": "approved"},
        )
        self.assertEqual(bad_task.status_code, 404)
        bad_decision = await self.client.patch(
            f"/api/v1/projects/{self.project_id}/allocation-plan/tasks/TASK-001/decision",
            json={"status": "maybe"},
        )
        self.assertEqual(bad_decision.status_code, 422)
        unavailable_model = await self.client.patch(
            f"/api/v1/projects/{self.project_id}/allocation-plan/tasks/TASK-001/decision",
            json={"status": "approved", "resource_type": "ai_model", "resource": "missing"},
        )
        self.assertEqual(unavailable_model.status_code, 422)

        db = self.Session()
        plan_row = db.query(ImplementationPlan).filter_by(public_id=plan.json()["plan_id"]).one()
        db.add(ImplementationTask(
            plan_id=plan_row.id, task_code="BAD-FK", title="bad", description="bad",
            requirement_id=2147483000, execution_order=99,
        ))
        with self.assertRaises(IntegrityError):
            db.commit()
        db.rollback()
        db.close()


if __name__ == "__main__":
    unittest.main()
