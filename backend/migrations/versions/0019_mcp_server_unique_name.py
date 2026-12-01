"""Prevent duplicate MCP server names within a project."""
from alembic import op
import sqlalchemy as sa


revision = "0019_mcp_server_unique_name"
down_revision = "0018_workforce_proposals"
branch_labels = None
depends_on = None


CONSTRAINT = "uq_mcp_server_project_name"


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if not inspector.has_table("mcp_server_registrations"):
        return

    duplicates = connection.execute(sa.text(
        "SELECT project_id, name, COUNT(*) AS record_count "
        "FROM mcp_server_registrations GROUP BY project_id, name "
        "HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        raise RuntimeError(
            "Duplicate MCP server names exist within a project. Resolve those rows before applying this migration."
        )

    existing = {item.get("name") for item in inspector.get_unique_constraints("mcp_server_registrations")}
    if CONSTRAINT not in existing:
        with op.batch_alter_table("mcp_server_registrations") as batch:
            batch.create_unique_constraint(CONSTRAINT, ["project_id", "name"])


def downgrade():
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table("mcp_server_registrations"):
        return
    existing = {item.get("name") for item in inspector.get_unique_constraints("mcp_server_registrations")}
    if CONSTRAINT in existing:
        with op.batch_alter_table("mcp_server_registrations") as batch:
            batch.drop_constraint(CONSTRAINT, type_="unique")
