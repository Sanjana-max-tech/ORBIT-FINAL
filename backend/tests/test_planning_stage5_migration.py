"""Planning review persistence is additive and preserves existing plans."""
import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, insert, select


PATH = Path(__file__).parents[1] / "migrations" / "versions" / "0017_plan_review.py"
SPEC = importlib.util.spec_from_file_location("planning_review_migration", PATH)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def run(connection, operation):
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        operation()


def test_review_migration_is_additive_and_protects_review_history():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    Table("implementation_plans", metadata, Column("id", Integer, primary_key=True))
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(insert(metadata.tables["implementation_plans"]).values(id=7))
        run(connection, MIGRATION.upgrade)
        run(connection, MIGRATION.upgrade)
        reviews = Table("implementation_plan_reviews", MetaData(), autoload_with=connection)
        connection.execute(insert(reviews).values(plan_id=7, edit_revision=1, document={"tasks": {}}))
        assert connection.execute(select(reviews.c.document)).scalar_one() == {"tasks": {}}
        with pytest.raises(RuntimeError, match="Planning reviews exist"):
            run(connection, MIGRATION.downgrade)
        assert connection.execute(select(metadata.tables["implementation_plans"].c.id)).scalar_one() == 7
    engine.dispose()


def test_migration_revision_is_chained_to_architecture_stage():
    assert MIGRATION.down_revision == "0016_plan_architecture"
