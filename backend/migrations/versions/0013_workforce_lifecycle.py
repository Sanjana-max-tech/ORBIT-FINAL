"""Add central workforce profiles and assignment lifecycle tracking.

Existing employees are kept as unresolved legacy profiles. Existing non-cancelled
assignments are copied into the active-assignment table so capacity remains reserved.
"""
from alembic import op
import sqlalchemy as sa


revision = "0013_workforce_lifecycle"
down_revision = "0012_workforce_allocation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("workforce_employees", sa.Column("email", sa.String(254), nullable=True))
    op.add_column("workforce_employees", sa.Column("actor_id", sa.String(160), nullable=True))
    op.add_column("workforce_employees", sa.Column("role", sa.String(120), nullable=True))
    op.add_column("workforce_employees", sa.Column("skill_proficiency", sa.JSON(), nullable=True))
    op.add_column("workforce_employees", sa.Column("relevant_experience_years", sa.Integer(), nullable=True))
    op.create_index("uq_workforce_employee_email", "workforce_employees", ["email"], unique=True)
    op.create_index("uq_workforce_employee_actor", "workforce_employees", ["actor_id"], unique=True)
    op.create_check_constraint(
        "ck_workforce_experience_years",
        "workforce_employees",
        "relevant_experience_years IS NULL OR relevant_experience_years >= 0",
    )
    op.add_column(
        "workforce_leave",
        sa.Column("status", sa.String(16), nullable=False, server_default="approved"),
    )
    op.add_column("workforce_leave", sa.Column("reason", sa.Text(), nullable=True))
    op.add_column("workforce_leave", sa.Column("created_by", sa.String(160), nullable=True))

    # Keep the task foreign-key support index in place while replacing the old
    # single-assignment uniqueness index.
    op.create_index("ix_workforce_assignment_task", "workforce_assignments", ["task_id"])
    op.drop_index("task_id", table_name="workforce_assignments")
    op.add_column(
        "workforce_assignments",
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("workforce_assignments", sa.Column("progress_note", sa.Text(), nullable=True))
    op.add_column("workforce_assignments", sa.Column("blocker_description", sa.Text(), nullable=True))
    op.add_column("workforce_assignments", sa.Column("assigned_by", sa.String(160), nullable=True))
    op.add_column("workforce_assignments", sa.Column("started_at", sa.DateTime(), nullable=True))
    op.add_column("workforce_assignments", sa.Column("submitted_at", sa.DateTime(), nullable=True))
    op.add_column("workforce_assignments", sa.Column("completed_at", sa.DateTime(), nullable=True))
    op.add_column(
        "workforce_assignments",
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.add_column(
        "workforce_assignments",
        sa.Column("allocation_decision_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_workforce_assignment_allocation_decision",
        "workforce_assignments",
        "allocation_decisions",
        ["allocation_decision_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_workforce_assignment_allocation_decision", "workforce_assignments", ["allocation_decision_id"])
    op.create_index("ix_workforce_assignment_status", "workforce_assignments", ["status"])
    op.create_index(
        "uq_workforce_assignment_id_task",
        "workforce_assignments",
        ["id", "task_id"],
        unique=True,
    )
    op.create_check_constraint(
        "ck_workforce_assignment_progress",
        "workforce_assignments",
        "progress_percent >= 0 AND progress_percent <= 100",
    )
    op.create_check_constraint(
        "ck_workforce_assignment_status",
        "workforce_assignments",
        "status IN ('assigned','in_progress','blocked','in_review','changes_requested','completed','cancelled')",
    )

    op.create_table(
        "workforce_active_assignments",
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("assignment_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("task_id", name="pk_workforce_active_assignment"),
        sa.UniqueConstraint("assignment_id", name="uq_workforce_active_assignment_id"),
        sa.ForeignKeyConstraint(
            ["task_id"], ["implementation_tasks.id"], ondelete="CASCADE",
            name="fk_workforce_active_task",
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id", "task_id"],
            ["workforce_assignments.id", "workforce_assignments.task_id"],
            ondelete="CASCADE",
            name="fk_workforce_active_assignment_task",
        ),
    )
    op.execute(sa.text(
        "INSERT INTO workforce_active_assignments (task_id, assignment_id) "
        "SELECT task_id, id FROM workforce_assignments WHERE status <> 'cancelled'"
    ))

    op.create_table(
        "workforce_assignment_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("assignment_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.String(160), nullable=True),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("from_status", sa.String(24), nullable=True),
        sa.Column("to_status", sa.String(24), nullable=True),
        sa.Column("progress_percent", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(
            ["assignment_id", "task_id"],
            ["workforce_assignments.id", "workforce_assignments.task_id"],
            ondelete="CASCADE",
            name="fk_workforce_event_assignment_task",
        ),
        sa.CheckConstraint(
            "progress_percent IS NULL OR (progress_percent >= 0 AND progress_percent <= 100)",
            name="ck_workforce_event_progress",
        ),
    )
    op.create_index("ix_workforce_event_task_time", "workforce_assignment_events", ["task_id", "created_at"])
    op.create_index("ix_workforce_event_assignment", "workforce_assignment_events", ["assignment_id"])

    op.create_table(
        "workforce_project_settings",
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("scoring_weights", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("project_id", name="pk_workforce_project_settings"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE", name="fk_workforce_settings_project"),
    )


def downgrade():
    raise RuntimeError(
        "0013_workforce_lifecycle is forward-only: downgrade would discard assignment history "
        "and cannot restore the prior one-assignment-per-task constraint safely."
    )
