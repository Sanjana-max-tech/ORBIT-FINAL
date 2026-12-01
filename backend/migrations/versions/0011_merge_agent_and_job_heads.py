"""Merge independent MCP/agent and durable-job schema increments."""

revision = "0011_merge_agent_and_job_heads"
down_revision = ("0010_mcp_agents", "0010_durable_background_jobs")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
