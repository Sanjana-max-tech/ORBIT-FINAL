"""Add human-reviewed workforce proposals and auditable capacity exceptions."""
from alembic import op
import sqlalchemy as sa


revision = "0018_workforce_proposals"
down_revision = "0017_plan_review"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("workforce_assignments"):
        return
    columns = {column["name"] for column in inspector.get_columns("workforce_assignments")}
    with op.batch_alter_table("workforce_assignments") as batch:
        if "reviewed_by" not in columns:
            batch.add_column(sa.Column("reviewed_by", sa.String(160), nullable=True))
        if "reviewed_at" not in columns:
            batch.add_column(sa.Column("reviewed_at", sa.DateTime(), nullable=True))
        if "review_note" not in columns:
            batch.add_column(sa.Column("review_note", sa.Text(), nullable=True))
        if "capacity_override_reason" not in columns:
            batch.add_column(sa.Column("capacity_override_reason", sa.Text(), nullable=True))
        if "completion_evidence" not in columns:
            batch.add_column(sa.Column("completion_evidence", sa.Text(), nullable=True))
        if "actual_hours" not in columns:
            batch.add_column(sa.Column("actual_hours", sa.Integer(), nullable=False, server_default="0"))
        batch.drop_constraint("ck_workforce_assignment_status", type_="check")
        batch.create_check_constraint(
            "ck_workforce_assignment_status",
            "status IN ('proposed','rejected','assigned','in_progress','blocked','in_review','changes_requested','completed','cancelled')",
        )


def downgrade():
    connection = op.get_bind()
    if not sa.inspect(connection).has_table("workforce_assignments"):
        return
    new_data = connection.execute(sa.text(
        "SELECT 1 FROM workforce_assignments WHERE status IN ('proposed','rejected') "
        "OR actual_hours > 0 OR reviewed_by IS NOT NULL OR reviewed_at IS NOT NULL "
        "OR review_note IS NOT NULL OR capacity_override_reason IS NOT NULL "
        "OR completion_evidence IS NOT NULL LIMIT 1"
    )).first()
    if new_data:
        raise RuntimeError("Workforce proposal, review, or effort records exist. Retain Stage 6 schema and history.")
    with op.batch_alter_table("workforce_assignments") as batch:
        batch.drop_constraint("ck_workforce_assignment_status", type_="check")
        batch.create_check_constraint(
            "ck_workforce_assignment_status",
            "status IN ('assigned','in_progress','blocked','in_review','changes_requested','completed','cancelled')",
        )
        for column in ("completion_evidence", "actual_hours", "capacity_override_reason", "review_note", "reviewed_at", "reviewed_by"):
            batch.drop_column(column)
