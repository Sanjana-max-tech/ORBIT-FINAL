from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, ForeignKeyConstraint, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.database.session import Base


class TaskDependency(Base):
    __tablename__ = "task_dependencies"
    __table_args__ = (
        ForeignKeyConstraint(["task_id", "plan_id"], ["implementation_tasks.id", "implementation_tasks.plan_id"], ondelete="CASCADE", name="fk_task_dependency_task_plan"),
        ForeignKeyConstraint(["depends_on_task_id", "plan_id"], ["implementation_tasks.id", "implementation_tasks.plan_id"], ondelete="CASCADE", name="fk_task_dependency_target_plan"),
        ForeignKeyConstraint(["plan_id"], ["implementation_plans.id"], ondelete="CASCADE", name="fk_task_dependency_plan"),
        UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency_pair"),
        CheckConstraint("task_id <> depends_on_task_id", name="ck_task_dependency_no_self"),
    )

    id = Column(Integer, primary_key=True)
    plan_id = Column(Integer, nullable=False, index=True)
    task_id = Column(Integer, nullable=False, index=True)
    depends_on_task_id = Column(Integer, nullable=False, index=True)
    dependency_type = Column(String(50), nullable=False, server_default="depends_on")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
