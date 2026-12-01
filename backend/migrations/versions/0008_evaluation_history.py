"""Add evaluation run and result history."""
from alembic import op
from sqlalchemy import inspect

from app.database.session import Base
from app import models  # noqa: F401

revision = "0008_evaluation_history"
down_revision = "0007_reliability_governance"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    existing = set(inspect(connection).get_table_names())
    for name in ("evaluation_runs", "evaluation_results"):
        if name not in existing:
            Base.metadata.tables[name].create(bind=connection, checkfirst=True)


def downgrade():
    connection = op.get_bind()
    for name in ("evaluation_results", "evaluation_runs"):
        if name in inspect(connection).get_table_names():
            if connection.exec_driver_sql(f"SELECT count(*) FROM {name}").scalar_one():
                raise RuntimeError(f"Downgrade refused because {name} contains records.")
            Base.metadata.tables[name].drop(bind=connection, checkfirst=True)
