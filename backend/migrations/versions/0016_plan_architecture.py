"""Store the exact approved architecture selected by implementation planning."""
from alembic import op
import sqlalchemy as sa

revision = "0016_plan_architecture"
down_revision = "0015_project_intake"
branch_labels = None
depends_on = None

TABLE = "implementation_plan_architecture"


def upgrade():
    # Fresh databases can already contain the table through current baseline metadata.
    if not sa.inspect(op.get_bind()).has_table(TABLE):
        op.create_table(
            TABLE,
            sa.Column("plan_id", sa.Integer(), sa.ForeignKey("implementation_plans.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("architecture_id", sa.Integer(), sa.ForeignKey("architecture_designs.id", ondelete="CASCADE"), nullable=False),
        )
        op.create_index("ix_implementation_plan_architecture_architecture_id", TABLE, ["architecture_id"])


def downgrade():
    links = sa.table(TABLE, sa.column("plan_id"))
    if op.get_bind().execute(sa.select(links.c.plan_id).limit(1)).first():
        raise RuntimeError("Approved architecture links exist. Retain the schema when rolling back application code.")
    op.drop_table(TABLE)
