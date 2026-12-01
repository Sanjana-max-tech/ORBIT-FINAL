import importlib.util
from pathlib import Path
import unittest

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, MetaData, String, Text, UniqueConstraint, create_engine, inspect, insert, select, text


MIGRATION_PATH = Path(__file__).parents[1] / "migrations" / "versions" / "0009_architecture_designs.py"
SPEC = importlib.util.spec_from_file_location("architecture_design_migration", MIGRATION_PATH)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


class ArchitectureMigrationTests(unittest.TestCase):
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

    def test_upgrade_preserves_existing_records_and_downgrade_refuses_architecture_data(self):
        self.connection.execute(insert(self.projects).values(id=17))
        self.connection.execute(insert(self.analyses).values(id=29, project_id=17))
        self.run_migration(MIGRATION.upgrade)
        self.run_migration(MIGRATION.upgrade)
        self.assertIn("architecture_designs", inspect(self.connection).get_table_names())
        self.assertEqual(self.connection.execute(select(self.projects.c.id)).scalar_one(), 17)
        self.assertEqual(self.connection.execute(select(self.analyses.c.id)).scalar_one(), 29)

        architecture = MIGRATION.Base.metadata.tables["architecture_designs"]
        self.connection.execute(architecture.insert().values(
            project_id=17, source_specification_id=29, architecture_version=1,
            status="draft", architecture_content={}, diagrams=[], validation_results={}, decisions=[],
        ))
        with self.assertRaisesRegex(RuntimeError, "Downgrade refused"):
            self.run_migration(MIGRATION.downgrade)
        self.assertIn("architecture_designs", inspect(self.connection).get_table_names())
        self.connection.execute(text("DELETE FROM architecture_designs"))
        self.run_migration(MIGRATION.downgrade)
        self.assertNotIn("architecture_designs", inspect(self.connection).get_table_names())
        self.assertEqual(self.connection.execute(select(self.projects.c.id)).scalar_one(), 17)


if __name__ == "__main__":
    unittest.main()
