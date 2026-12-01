"""Add audit, AI observability and knowledge evidence records."""
from alembic import op
from sqlalchemy import inspect

from app.database.session import Base
from app import models  # noqa: F401

revision = "0007_reliability_governance"
down_revision = "0006_project_decisions"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    existing = set(inspect(connection).get_table_names())
    for name in ("audit_events", "ai_execution_traces", "knowledge_evidence"):
        if name not in existing:
            Base.metadata.tables[name].create(bind=connection, checkfirst=True)


def downgrade():
    connection = op.get_bind()
    inspector = inspect(connection)
    for name in ("knowledge_evidence", "ai_execution_traces", "audit_events"):
        if name in inspector.get_table_names():
            count = connection.exec_driver_sql(f"SELECT count(*) FROM {name}").scalar_one()
            if count:
                raise RuntimeError(f"Downgrade refused because {name} contains records.")
            Base.metadata.tables[name].drop(bind=connection, checkfirst=True)
