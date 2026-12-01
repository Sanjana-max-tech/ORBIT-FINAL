"""Add durable job execution records and claim serialization row."""
from alembic import op
from sqlalchemy import inspect, insert

from app.database.session import Base
from app import models  # noqa: F401 - register all ORM tables

revision = "0010_durable_background_jobs"
down_revision = "0009_architecture_designs"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    tables = inspect(connection).get_table_names()
    for name in ("background_jobs", "job_claim_guard"):
        if name not in tables:
            Base.metadata.tables[name].create(bind=connection, checkfirst=True)
    guard = Base.metadata.tables["job_claim_guard"]
    if not connection.execute(guard.select().where(guard.c.id == 1)).first():
        connection.execute(insert(guard).values(id=1, revision=0))


def downgrade():
    connection = op.get_bind()
    tables = set(inspect(connection).get_table_names())
    if "background_jobs" in tables:
        if connection.exec_driver_sql("SELECT count(*) FROM background_jobs").scalar_one():
            raise RuntimeError("Downgrade refused because background_jobs contains records.")
        Base.metadata.tables["background_jobs"].drop(bind=connection, checkfirst=True)
    if "job_claim_guard" in tables:
        Base.metadata.tables["job_claim_guard"].drop(bind=connection, checkfirst=True)
