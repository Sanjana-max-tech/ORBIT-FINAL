"""Persist provenance for confirmed requirements."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0002_requirement_origin"
down_revision = "0001_project_intelligence"
branch_labels = None
depends_on = None


def upgrade():
    inspector = inspect(op.get_bind())
    if "requirements" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("requirements")}
    if "origin" not in columns:
        op.add_column(
            "requirements",
            sa.Column("origin", sa.String(length=30), nullable=False, server_default="user_text"),
        )


def downgrade():
    # Keep provenance data during downgrade; this mirrors the non-destructive
    # compatibility policy used by the initial migration.
    pass
