"""Add project decision history for intelligence refreshes."""
from alembic import op
from sqlalchemy import inspect

from app.database.session import Base
from app import models  # noqa: F401 - register metadata

revision = "0006_project_decisions"
down_revision = "0005_relational_allocation_storage"
branch_labels = None
depends_on = None


def upgrade():
    if "project_decisions" not in inspect(op.get_bind()).get_table_names():
        Base.metadata.tables["project_decisions"].create(bind=op.get_bind(), checkfirst=True)


def downgrade():
    connection = op.get_bind()
    if "project_decisions" not in inspect(connection).get_table_names():
        return
    count = connection.exec_driver_sql("SELECT count(*) FROM project_decisions").scalar_one()
    if count:
        raise RuntimeError("Downgrade refused because project decision history contains records.")
    Base.metadata.tables["project_decisions"].drop(bind=connection, checkfirst=True)
