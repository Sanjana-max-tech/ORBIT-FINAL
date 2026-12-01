"""Create the core projects table for a fresh ORBIT database.

Existing installations already at later revisions are unaffected. The table
creation is guarded so this migration also remains safe if an installation has
provisioned the legacy projects table before adopting Alembic.
"""
from alembic import op
from sqlalchemy import inspect

from app.database.session import Base
from app import models  # noqa: F401 - register the Project model

revision = "0000_projects_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    if "projects" not in inspect(connection).get_table_names():
        Base.metadata.tables["projects"].create(bind=connection, checkfirst=True)


def downgrade():
    # Project records are core application data; automatic removal is unsafe.
    pass
