"""Persist global AI mode and explicit administrator cloud consent."""
from alembic import op
import sqlalchemy as sa

revision = "0014_ai_configuration"
down_revision = "0013_workforce_lifecycle"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_configuration",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("mode", sa.String(16), nullable=False),
        sa.Column("cloud_enabled", sa.Boolean(), nullable=False),
        sa.Column("allow_cloud_fallback", sa.Boolean(), nullable=False),
        sa.Column("allow_degraded", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_by", sa.String(160), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("id = 1", name="ck_ai_configuration_singleton"),
        sa.CheckConstraint("mode IN ('local', 'gemini', 'hybrid')", name="ck_ai_configuration_mode"),
    )


def downgrade():
    op.drop_table("ai_configuration")
