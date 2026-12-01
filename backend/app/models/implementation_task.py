from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.session import Base


class ImplementationTask(Base):
    __tablename__ = "implementation_tasks"
    __table_args__ = (
        UniqueConstraint("plan_id", "task_code", name="uq_task_plan_code"),
        UniqueConstraint("plan_id", "execution_order", name="uq_task_plan_order"),
        # Required as the referenced key for the same-plan dependency constraints.
        UniqueConstraint("id", "plan_id", name="uq_task_id_plan"),
        CheckConstraint("execution_order > 0", name="ck_task_execution_order_positive"),
    )

    id = Column(Integer, primary_key=True)
    plan_id = Column(Integer, ForeignKey("implementation_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    task_code = Column(String(64), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    requirement_id = Column(Integer, ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(50), nullable=False, server_default="unclassified")
    priority = Column(String(20), nullable=False, server_default="medium")
    complexity = Column(String(30), nullable=False, server_default="undetermined")
    required_skills = Column(JSON, nullable=False, default=list)
    acceptance_criteria = Column(JSON, nullable=False, default=list)
    required_input = Column(Text, nullable=True)
    expected_output = Column(Text, nullable=True)
    suggested_human_role = Column(String(120), nullable=True)
    execution_order = Column(Integer, nullable=False)
    task_status = Column(String(30), nullable=False, server_default="planned", index=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    plan = relationship("ImplementationPlan", back_populates="tasks")
    requirement = relationship("Requirement", back_populates="implementation_tasks")
    allocation_decision = relationship("AllocationDecision", back_populates="task", cascade="all, delete-orphan", uselist=False)
