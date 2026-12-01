"""Add external MCP integration and project-aware agent persistence."""
from alembic import op
from sqlalchemy import inspect
from app.database.session import Base
from app import models  # noqa: F401

revision = "0010_mcp_agents"
down_revision = "0009_architecture_designs"
branch_labels = None
depends_on = None

TABLES = ("mcp_server_registrations", "mcp_tool_executions", "agent_definitions", "agent_executions", "agent_tasks")

def upgrade():
    connection = op.get_bind()
    existing = set(inspect(connection).get_table_names())
    for name in TABLES:
        if name not in existing:
            Base.metadata.tables[name].create(bind=connection, checkfirst=True)

def downgrade():
    connection = op.get_bind()
    existing = set(inspect(connection).get_table_names())
    for name in reversed(TABLES):
        if name in existing:
            if connection.exec_driver_sql(f"SELECT count(*) FROM {name}").scalar_one():
                raise RuntimeError(f"Downgrade refused because {name} contains records.")
            Base.metadata.tables[name].drop(bind=connection, checkfirst=True)
