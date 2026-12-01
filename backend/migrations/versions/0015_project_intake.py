"""Add a unique intake submission receipt and optimistic version to projects."""
from alembic import op
import sqlalchemy as sa

revision = "0015_project_intake"
down_revision = "0014_ai_configuration"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    columns = {item["name"] for item in inspector.get_columns("projects")}
    # The baseline uses current metadata when bootstrapping a fresh database.
    if "intake_submission_key" not in columns:
        op.add_column("projects", sa.Column("intake_submission_key", sa.String(64), nullable=True))
    if "intake_revision" not in columns:
        op.add_column("projects", sa.Column("intake_revision", sa.Integer(), nullable=True))
    indexes = {item["name"] for item in inspector.get_indexes("projects")}
    if "uq_projects_intake_submission" not in indexes:
        op.create_index("uq_projects_intake_submission", "projects", ["intake_submission_key"], unique=True)


def downgrade():
    projects = sa.table("projects", sa.column("intake_submission_key"))
    if op.get_bind().execute(sa.select(projects.c.intake_submission_key).where(
        projects.c.intake_submission_key.is_not(None)
    ).limit(1)).first():
        raise RuntimeError("Intake projects exist. Keep the schema when rolling back application code.")
    op.drop_index("uq_projects_intake_submission", table_name="projects")
    op.drop_column("projects", "intake_revision")
    op.drop_column("projects", "intake_submission_key")
