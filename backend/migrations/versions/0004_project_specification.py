"""Add stable requirement codes and specification review metadata."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "0004_project_specification"
down_revision = "0003_recover_requirement_origins"
branch_labels = None
depends_on = None


def _kind_for_category(category: str) -> str:
    return {
        "functional": "FR",
        "non_functional": "NFR",
        "business": "BR",
        "technical": "REQ",
        "security": "NFR",
        "infrastructure": "NFR",
    }.get(category, "REQ")


def upgrade():
    connection = op.get_bind()
    inspector = inspect(connection)
    if "requirements" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("requirements")}
        if "requirement_kind" not in columns:
            op.add_column("requirements", sa.Column(
                "requirement_kind", sa.String(length=10), nullable=True
            ))
        if "requirement_code" not in columns:
            op.add_column("requirements", sa.Column(
                "requirement_code", sa.String(length=32), nullable=True
            ))
        if "acceptance_criteria" not in columns:
            op.add_column("requirements", sa.Column(
                "acceptance_criteria", sa.JSON(), nullable=True
            ))
        if "confirmation_note" not in columns:
            op.add_column("requirements", sa.Column("confirmation_note", sa.Text(), nullable=True))

        rows = connection.execute(sa.text(
            "SELECT id, category, requirement_kind, requirement_code, acceptance_criteria FROM requirements"
        )).mappings().all()
        for row in rows:
            kind = row["requirement_kind"] or _kind_for_category(row["category"] or "")
            code = row["requirement_code"] or f"{kind}-{row['id']:03d}"
            criteria = row["acceptance_criteria"] or "[]"
            if isinstance(criteria, (list, dict)):
                import json
                criteria = json.dumps(criteria)
            connection.execute(sa.text(
                "UPDATE requirements SET requirement_kind = :kind, requirement_code = :code, "
                "acceptance_criteria = :criteria WHERE id = :id"
            ), {"kind": kind, "code": code, "criteria": criteria, "id": row["id"]})

        op.alter_column("requirements", "requirement_kind",
                        existing_type=sa.String(length=10), nullable=False,
                        existing_nullable=True, server_default="FR")
        op.alter_column("requirements", "requirement_code",
                        existing_type=sa.String(length=32), nullable=False,
                        existing_nullable=True)
        op.alter_column("requirements", "acceptance_criteria",
                        existing_type=sa.JSON(), nullable=False, existing_nullable=True)
        constraints = {item["name"] for item in inspect(connection).get_unique_constraints("requirements")}
        if "uq_requirement_project_code" not in constraints:
            op.create_unique_constraint(
                "uq_requirement_project_code", "requirements",
                ["project_id", "requirement_code"],
            )

    if "project_analysis" in inspect(connection).get_table_names():
        columns = {column["name"] for column in inspect(connection).get_columns("project_analysis")}
        if "supersedes_analysis_id" not in columns:
            op.add_column("project_analysis", sa.Column(
                "supersedes_analysis_id", sa.Integer(), nullable=True
            ))
            op.create_foreign_key(
                "fk_project_analysis_supersedes", "project_analysis", "project_analysis",
                ["supersedes_analysis_id"], ["id"], ondelete="SET NULL",
            )
        if "approved_at" not in columns:
            op.add_column("project_analysis", sa.Column("approved_at", sa.DateTime(), nullable=True))


def downgrade():
    # Keep stable IDs, criteria, and review history during rollback.
    pass
