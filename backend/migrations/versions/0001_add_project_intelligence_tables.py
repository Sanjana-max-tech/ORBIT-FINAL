"""Add ORBIT requirement, clarification and analysis persistence."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from app.database.session import Base
from app import models  # noqa: F401

revision = "0001_project_intelligence"
down_revision = "0000_projects_baseline"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = inspect(bind)
    # Existing application tables are preserved. Create only missing tables.
    for table_name in ("requirements", "clarifications", "project_analysis", "requirement_dependencies"):
        if table_name not in inspector.get_table_names():
            Base.metadata.tables[table_name].create(bind=bind, checkfirst=True)
    inspector = inspect(bind)
    if "requirements" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("requirements")}
        if "updated_at" not in columns:
            op.add_column("requirements", sa.Column("updated_at", sa.DateTime(), nullable=True, server_default=sa.func.now()))


def downgrade():
    # This compatibility migration can encounter tables that predate Alembic.
    # Keep all data and tables during downgrade; take a backup before manual removal.
    pass
