"""Add trace propagation fields and project incident records."""
from alembic import op
import sqlalchemy as sa


revision = "0020_log_trace_and_incidents"
down_revision = "0019_mcp_server_unique_name"
branch_labels = None
depends_on = None


TRACE_TABLES = ("audit_events", "ai_execution_traces", "background_jobs", "agent_executions", "agent_tasks")


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    for table in TRACE_TABLES:
        columns = {column["name"] for column in inspector.get_columns(table)}
        indexes = {index["name"] for index in inspector.get_indexes(table)}
        if "trace_id" not in columns:
            op.add_column(table, sa.Column("trace_id", sa.String(length=64), nullable=True))
        if table != "audit_events" and "correlation_id" not in columns:
            op.add_column(table, sa.Column("correlation_id", sa.String(length=64), nullable=True))
        if f"ix_{table}_trace_id" not in indexes:
            op.create_index(f"ix_{table}_trace_id", table, ["trace_id"])
        if table != "audit_events" and f"ix_{table}_correlation_id" not in indexes:
            op.create_index(f"ix_{table}_correlation_id", table, ["correlation_id"])
    project_columns = {column["name"] for column in inspector.get_columns("projects")}
    if "incident_scan_at" not in project_columns:
        op.add_column("projects", sa.Column("incident_scan_at", sa.DateTime(), nullable=True))
    tables = set(inspector.get_table_names())
    if "incidents" not in tables:
        op.create_table(
            "incidents",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("project_id", sa.Integer(), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
            sa.Column("fingerprint", sa.String(length=64), nullable=False),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("summary", sa.Text(), nullable=False),
            sa.Column("severity", sa.String(length=16), nullable=False, server_default="error"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
            sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("event_references", sa.JSON(), nullable=False),
            sa.Column("first_seen_at", sa.DateTime(), nullable=False),
            sa.Column("last_seen_at", sa.DateTime(), nullable=False),
            sa.Column("acknowledged_at", sa.DateTime(), nullable=True),
            sa.Column("acknowledged_by", sa.String(length=160), nullable=True),
            sa.Column("resolved_at", sa.DateTime(), nullable=True),
            sa.Column("resolved_by", sa.String(length=160), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("project_id", "fingerprint", name="uq_incident_project_fingerprint"),
            sa.CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_incident_status"),
        )
    incident_indexes = {index["name"] for index in sa.inspect(connection).get_indexes("incidents")}
    if "ix_incidents_project_id" not in incident_indexes:
        op.create_index("ix_incidents_project_id", "incidents", ["project_id"])
    if "ix_incidents_status" not in incident_indexes:
        op.create_index("ix_incidents_status", "incidents", ["status"])
    if "ix_incident_project_status_last_seen" not in incident_indexes:
        op.create_index("ix_incident_project_status_last_seen", "incidents", ["project_id", "status", "last_seen_at"])


def downgrade():
    # Per backend/MIGRATIONS.md rollback guidance, application rollback keeps
    # additive schema and its telemetry. Removing IDs or incident references can
    # destroy newly collected provenance; a later upgrade is safe and idempotent.
    pass
