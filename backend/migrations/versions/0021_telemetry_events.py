"""Add telemetry_events table for ORBIT Observability SDK.

This migration is purely additive.  No existing tables are modified.
"""
from alembic import op
import sqlalchemy as sa


revision = "0021_telemetry_events"
down_revision = "0020_log_trace_and_incidents"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    tables = set(inspector.get_table_names())

    if "telemetry_events" not in tables:
        op.create_table(
            "telemetry_events",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("source", sa.String(32), nullable=False),
            sa.Column("module_name", sa.String(80), nullable=False),
            sa.Column("event_type", sa.String(120), nullable=False),
            sa.Column("severity", sa.String(16), nullable=False, server_default="info"),
            sa.Column("status", sa.String(32), nullable=False, server_default="recorded"),
            sa.Column("title", sa.String(200), nullable=False),
            sa.Column("message", sa.Text(), nullable=True),
            sa.Column("project_id", sa.Integer(), nullable=True),
            sa.Column("correlation_id", sa.String(64), nullable=True),
            sa.Column("trace_id", sa.String(64), nullable=True),
            sa.Column("span_id", sa.String(32), nullable=True),
            sa.Column("duration_ms", sa.Float(), nullable=True),
            sa.Column("occurred_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("metadata_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        )

    existing_indexes = {
        idx["name"]
        for idx in sa.inspect(connection).get_indexes("telemetry_events")
    }

    index_defs = [
        ("ix_telemetry_project_time", ["project_id", "occurred_at"]),
        ("ix_telemetry_module_time", ["module_name", "occurred_at"]),
        ("ix_telemetry_source_type", ["source", "event_type"]),
        ("ix_telemetry_trace_id", ["trace_id"]),
        ("ix_telemetry_correlation_id", ["correlation_id"]),
        ("ix_telemetry_severity", ["severity"]),
        ("ix_telemetry_source", ["source"]),
        ("ix_telemetry_module_name", ["module_name"]),
        ("ix_telemetry_event_type", ["event_type"]),
        ("ix_telemetry_occurred_at", ["occurred_at"]),
    ]
    for name, cols in index_defs:
        if name not in existing_indexes:
            op.create_index(name, "telemetry_events", cols)


def downgrade():
    # Additive migration: downgrade is intentionally a no-op per MIGRATIONS.md.
    pass
