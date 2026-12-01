"""Stage 6 workforce schema additions preserve existing assignment history."""
import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import CheckConstraint, Column, Integer, MetaData, String, Table, create_engine, delete, insert, select


PATH = Path(__file__).parents[1] / "migrations" / "versions" / "0018_workforce_proposals.py"
SPEC = importlib.util.spec_from_file_location("workforce_proposals_migration", PATH)
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def run(connection, operation):
    with Operations.context(MigrationContext.configure(connection)):
        operation()


def test_proposal_migration_preserves_assignments_and_adds_governance_fields():
    engine = create_engine("sqlite://")
    metadata = MetaData()
    assignments = Table(
        "workforce_assignments", metadata,
        Column("id", Integer, primary_key=True), Column("status", String(24), nullable=False),
        CheckConstraint(
            "status IN ('assigned','in_progress','blocked','in_review','changes_requested','completed','cancelled')",
            name="ck_workforce_assignment_status",
        ),
    )
    metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(insert(assignments).values(id=11, status="completed"))
        run(connection, MIGRATION.upgrade)
        run(connection, MIGRATION.upgrade)
        updated = Table("workforce_assignments", MetaData(), autoload_with=connection)
        assert connection.execute(select(updated.c.status).where(updated.c.id == 11)).scalar_one() == "completed"
        assert {"reviewed_by", "reviewed_at", "review_note", "capacity_override_reason",
                "actual_hours", "completion_evidence"} <= set(updated.c.keys())
        connection.execute(insert(updated).values(id=12, status="proposed"))
        with pytest.raises(Exception):
            connection.execute(insert(updated).values(id=13, status="not_a_state"))
        with pytest.raises(RuntimeError, match="Workforce proposal, review, or effort records exist"):
            run(connection, MIGRATION.downgrade)
        connection.execute(delete(updated).where(updated.c.id == 12))
        run(connection, MIGRATION.downgrade)
        downgraded = Table("workforce_assignments", MetaData(), autoload_with=connection)
        assert not ({"reviewed_by", "reviewed_at", "review_note", "capacity_override_reason", "actual_hours", "completion_evidence"} & set(downgraded.c.keys()))
    engine.dispose()


def test_proposal_migration_follows_stage5_review():
    assert MIGRATION.down_revision == "0017_plan_review"
