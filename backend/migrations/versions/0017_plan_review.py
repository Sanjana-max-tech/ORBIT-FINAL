"""Persist managed planning review metadata without rewriting existing plans."""
import sqlalchemy as sa
from alembic import op

revision = "0017_plan_review"
down_revision = "0016_plan_architecture"
branch_labels = None
depends_on = None

TABLE = "implementation_plan_reviews"


def upgrade():
    if not sa.inspect(op.get_bind()).has_table(TABLE):
        op.create_table(
            TABLE,
            sa.Column("plan_id", sa.Integer(), sa.ForeignKey("implementation_plans.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("edit_revision", sa.Integer(), nullable=False),
            sa.Column("reviewer_id", sa.String(160), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(), nullable=True),
            sa.Column("review_note", sa.Text(), nullable=True),
            sa.Column("document", sa.JSON(), nullable=False),
        )


def downgrade():
    reviews = sa.table(TABLE, sa.column("plan_id"))
    if op.get_bind().execute(sa.select(reviews.c.plan_id).limit(1)).first():
        raise RuntimeError("Planning reviews exist. Retain the schema when rolling back application code.")
    op.drop_table(TABLE)
