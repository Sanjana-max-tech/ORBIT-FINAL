import importlib.util
from pathlib import Path
import unittest

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, ForeignKey, Integer, MetaData, String, create_engine, inspect, insert, select


MIGRATION_PATH = Path(__file__).parents[1] / "migrations" / "versions" / "0006_project_decision_history.py"
SPEC = importlib.util.spec_from_file_location("project_decision_migration", MIGRATION_PATH)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


class ProjectDecisionMigrationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.connection = self.engine.connect()
        self.metadata = MetaData()
        self.projects = __import__("sqlalchemy").Table(
            "projects", self.metadata, Column("id", Integer, primary_key=True),
        )
        self.analyses = __import__("sqlalchemy").Table(
            "project_analysis", self.metadata,
            Column("id", Integer, primary_key=True),
            Column("project_id", Integer, ForeignKey("projects.id")),
        )
        self.metadata.create_all(self.connection)

    def tearDown(self):
        self.connection.close()
        self.engine.dispose()

    def run_migration(self, function):
        with Operations.context(MigrationContext.configure(self.connection)):
            function()

    def test_upgrade_is_idempotent_preserves_projects_and_protects_history(self):
        self.connection.execute(insert(self.projects).values(id=17))
        self.run_migration(MIGRATION.upgrade)
        self.run_migration(MIGRATION.upgrade)
        self.assertIn("project_decisions", inspect(self.connection).get_table_names())
        table = MIGRATION.Base.metadata.tables["project_decisions"]
        self.connection.execute(insert(table).values(
            project_id=17, decision_type="technology", description="Use MySQL",
            decision_source="user", approval_status="approved", related_requirement_codes=[],
        ))
        self.assertEqual(self.connection.execute(select(self.projects.c.id)).scalar_one(), 17)
        with self.assertRaisesRegex(RuntimeError, "Downgrade refused"):
            self.run_migration(MIGRATION.downgrade)
        self.assertIn("project_decisions", inspect(self.connection).get_table_names())

    def test_empty_downgrade_keeps_existing_project_tables(self):
        self.run_migration(MIGRATION.upgrade)
        self.run_migration(MIGRATION.downgrade)
        names = set(inspect(self.connection).get_table_names())
        self.assertIn("projects", names)
        self.assertIn("project_analysis", names)
        self.assertNotIn("project_decisions", names)


if __name__ == "__main__":
    unittest.main(verbosity=2)
