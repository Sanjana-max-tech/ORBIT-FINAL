"""Add workforce allocation without modifying existing ORBIT planning tables."""
from alembic import op
import sqlalchemy as sa

revision = "0012_workforce_allocation"
down_revision = "0011_merge_agent_and_job_heads"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("workforce_employees", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String(120), nullable=False), sa.Column("skills", sa.JSON, nullable=False), sa.Column("weekly_capacity", sa.Integer, nullable=False), sa.Column("active", sa.Boolean, nullable=False), sa.CheckConstraint("weekly_capacity >= 0 AND weekly_capacity <= 80", name="ck_workforce_capacity"))
    op.create_table("workforce_members", sa.Column("id", sa.Integer, primary_key=True), sa.Column("project_id", sa.Integer, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False), sa.Column("employee_id", sa.Integer, sa.ForeignKey("workforce_employees.id", ondelete="CASCADE"), nullable=False), sa.UniqueConstraint("project_id", "employee_id", name="uq_workforce_member"))
    op.create_table("workforce_leave", sa.Column("id", sa.Integer, primary_key=True), sa.Column("employee_id", sa.Integer, sa.ForeignKey("workforce_employees.id", ondelete="CASCADE"), nullable=False), sa.Column("start_date", sa.Date, nullable=False), sa.Column("end_date", sa.Date, nullable=False), sa.CheckConstraint("end_date >= start_date", name="ck_workforce_leave_dates"))
    op.create_table("workforce_assignments", sa.Column("id", sa.Integer, primary_key=True), sa.Column("task_id", sa.Integer, sa.ForeignKey("implementation_tasks.id", ondelete="CASCADE"), nullable=False, unique=True), sa.Column("employee_id", sa.Integer, sa.ForeignKey("workforce_employees.id"), nullable=False), sa.Column("start_date", sa.Date, nullable=False), sa.Column("end_date", sa.Date, nullable=False), sa.Column("estimated_hours", sa.Integer, nullable=False), sa.Column("status", sa.String(20), nullable=False), sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()), sa.CheckConstraint("end_date >= start_date", name="ck_workforce_assignment_dates"), sa.CheckConstraint("estimated_hours > 0", name="ck_workforce_assignment_hours"))

def downgrade():
    op.drop_table("workforce_assignments")
    op.drop_table("workforce_leave")
    op.drop_table("workforce_members")
    op.drop_table("workforce_employees")
