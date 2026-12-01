import importlib.util
from pathlib import Path
import unittest

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import JSON, Column, ForeignKey, Integer, MetaData, String, Table, create_engine, event, insert, select


MIGRATION_PATH = Path(__file__).parents[1] / "migrations" / "versions" / "0005_relational_allocation_storage.py"
SPEC = importlib.util.spec_from_file_location("allocation_storage_migration", MIGRATION_PATH)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


class AllocationMigrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")

        @event.listens_for(self.engine, "connect")
        def _enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        self.connection = self.engine.connect()
        self.metadata = MetaData()
        self.projects = Table("projects", self.metadata,
            Column("id", Integer, primary_key=True), Column("name", String(150)))
        self.requirements = Table("requirements", self.metadata,
            Column("id", Integer, primary_key=True), Column("project_id", Integer, ForeignKey("projects.id")),
            Column("requirement_code", String(32)))
        self.analyses = Table("project_analysis", self.metadata,
            Column("id", Integer, primary_key=True), Column("project_id", Integer, ForeignKey("projects.id")),
            Column("analysis_version", Integer), Column("analysis_result", JSON))
        self.metadata.create_all(self.connection)

    def tearDown(self):
        self.connection.close()
        self.engine.dispose()

    def _run_upgrade(self):
        context = MigrationContext.configure(self.connection)
        with Operations.context(context):
            MIGRATION.upgrade()

    def _run_downgrade(self):
        context = MigrationContext.configure(self.connection)
        with Operations.context(context):
            MIGRATION.downgrade()

    def test_backfill_is_idempotent_and_downgrade_protects_data(self):
        plan_v1 = {
            "plan_id": "plan-v1", "revision": 1, "status": "approved", "complexity": {"level": "low"},
            "tasks": [{
                "task_id": "TASK-001", "name": "Create API", "description": "Implement the API",
                "requirement_ids": ["FR-001"], "required_skills": ["python"],
                "acceptance_criteria": [], "dependencies": [], "execution_order": 1,
                "human_role": "Backend developer", "approval_status": "approved",
                "recommendation": {"resource_type": "ai_model", "resource": "local-coder", "reason": "Backfill",
                                   "suitability_score": 90,
                                   "capability_evidence": {"matched_capabilities": ["python"]}},
            }],
        }
        plan_v2 = {
            "plan_id": "plan-v2", "revision": 2, "status": "awaiting_approval", "complexity": "medium",
            "tasks": [{
                "task_id": "TASK-001", "name": "Create API", "description": "Implement the API",
                "requirement_ids": ["FR-001"], "required_skills": ["python"],
                "acceptance_criteria": [], "dependencies": [], "execution_order": 1,
                "human_role": "Backend developer", "approval_status": "pending",
                "recommendation": {"resource_type": "human", "resource": "Backend developer", "reason": "Backfill"},
            }, {
                "task_id": "TASK-002", "name": "Write docs", "description": "Document the API",
                "requirement_ids": ["FR-001"], "required_skills": ["technical writing"],
                "acceptance_criteria": [], "dependencies": ["TASK-001"], "execution_order": 2,
                "human_role": "Technical writer", "approval_status": "pending",
                "recommendation": {"resource_type": "human", "resource": "Technical writer", "reason": "Backfill"},
            }],
        }
        self.connection.execute(insert(self.projects).values(id=1, name="legacy project"))
        self.connection.execute(insert(self.requirements).values(id=7, project_id=1, requirement_code="FR-001"))
        self.connection.execute(insert(self.analyses).values(
            id=9, project_id=1, analysis_version=1,
            analysis_result={"allocation_plans": [plan_v1, plan_v2], "allocation_plan": plan_v2},
        ))

        self._run_upgrade()
        self._run_upgrade()
        plans = self.connection.execute(select(MIGRATION.Base.metadata.tables["implementation_plans"])).mappings().all()
        tasks = self.connection.execute(select(MIGRATION.Base.metadata.tables["implementation_tasks"])).mappings().all()
        dependencies = self.connection.execute(select(MIGRATION.Base.metadata.tables["task_dependencies"])).mappings().all()
        self.assertEqual(len(plans), 2)
        self.assertEqual(len(tasks), 3)
        self.assertEqual(len(dependencies), 1)
        self.assertEqual(dependencies[0]["plan_id"], next(row["id"] for row in plans if row["public_id"] == "plan-v2"))
        self.assertTrue(all(row["requirement_id"] == 7 for row in tasks))
        first_decision = self.connection.execute(select(MIGRATION.Base.metadata.tables["allocation_decisions"]).where(
            MIGRATION.Base.metadata.tables["allocation_decisions"].c.task_id == tasks[0]["id"]
        )).mappings().one()
        self.assertEqual(first_decision["suitability_score"], 90)
        self.assertEqual(first_decision["capability_evidence"]["matched_capabilities"], ["python"])

        with self.assertRaisesRegex(RuntimeError, "Downgrade refused"):
            self._run_downgrade()
        self.assertIn("implementation_plans", __import__("sqlalchemy").inspect(self.connection).get_table_names())

    def test_empty_downgrade_drops_only_new_empty_tables(self):
        self.connection.execute(insert(self.projects).values(id=1, name="preserve me"))
        self._run_upgrade()
        self._run_downgrade()
        table_names = set(__import__("sqlalchemy").inspect(self.connection).get_table_names())
        self.assertIn("projects", table_names)
        self.assertNotIn("implementation_plans", table_names)


if __name__ == "__main__":
    unittest.main()
