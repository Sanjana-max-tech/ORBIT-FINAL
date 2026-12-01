"""Add versioned architecture design records."""
from alembic import op
from sqlalchemy import inspect

from app.database.session import Base
from app import models  # noqa: F401

revision = "0009_architecture_designs"
down_revision = "0008_evaluation_history"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    if "architecture_designs" not in inspect(connection).get_table_names():
        Base.metadata.tables["architecture_designs"].create(bind=connection, checkfirst=True)


def downgrade():
    connection = op.get_bind()
    if "architecture_designs" in inspect(connection).get_table_names():
        if connection.exec_driver_sql("SELECT count(*) FROM architecture_designs").scalar_one():
            raise RuntimeError("Downgrade refused because architecture_designs contains records.")
        Base.metadata.tables["architecture_designs"].drop(bind=connection, checkfirst=True)
