"""Recover legacy requirement origins or mark them unknown."""
import json
from collections import defaultdict

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

from app.intelligence.requirement_provenance import recover_legacy_origin

revision = "0003_recover_requirement_origins"
down_revision = "0002_requirement_origin"
branch_labels = None
depends_on = None


def _decode_analysis_result(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            decoded = json.loads(value)
            return decoded if isinstance(decoded, dict) else {}
        except (TypeError, ValueError):
            return {}
    return {}


def upgrade():
    connection = op.get_bind()
    inspector = inspect(connection)
    table_names = set(inspector.get_table_names())
    if "requirements" not in table_names or "origin" not in {
        column["name"] for column in inspector.get_columns("requirements")
    }:
        return

    histories_by_project = defaultdict(list)
    if "project_analysis" in table_names:
        for row in connection.execute(sa.text(
            "SELECT project_id, analysis_result FROM project_analysis"
        )):
            histories_by_project[row.project_id].append(
                _decode_analysis_result(row.analysis_result)
            )

    requirements = connection.execute(sa.text(
        "SELECT id, project_id, title, description FROM requirements"
    )).mappings().all()
    update_origin = sa.text("UPDATE requirements SET origin = :origin WHERE id = :id")
    for row in requirements:
        origin = recover_legacy_origin(
            row["title"], row["description"], histories_by_project[row["project_id"]]
        )
        connection.execute(update_origin, {"id": row["id"], "origin": origin})

    op.alter_column(
        "requirements", "origin", existing_type=sa.String(length=30),
        existing_nullable=False, existing_server_default="user_text",
        server_default="unknown",
    )


def downgrade():
    # Retain recovered provenance. Dropping or resetting it would lose information.
    pass
