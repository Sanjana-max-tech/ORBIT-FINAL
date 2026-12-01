from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.session import Base


class ImplementationPlan(Base):
    __tablename__ = "implementation_plans"
    __table_args__ = (
        UniqueConstraint("analysis_id", "revision", name="uq_plan_analysis_revision"),
    )

    id = Column(Integer, primary_key=True)
    public_id = Column(String(36), nullable=False, unique=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_id = Column(Integer, ForeignKey("project_analysis.id", ondelete="CASCADE"), nullable=False, index=True)
    revision = Column(Integer, nullable=False)
    project_mode = Column(String(30), nullable=False, server_default="programmer")
    complexity = Column(JSON, nullable=False)
    status = Column(String(40), nullable=False, server_default="awaiting_approval", index=True)
    model_registry_status = Column(String(30), nullable=False, server_default="unavailable")
    model_snapshot = Column(JSON, nullable=False, default=list)
    notice = Column(Text, nullable=True)
    is_legacy_backfill = Column(Boolean, nullable=False, server_default="0")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    project = relationship("Project", back_populates="implementation_plans")
    analysis = relationship("ProjectAnalysis", back_populates="implementation_plans")
    architecture_link = relationship("ImplementationPlanArchitecture", uselist=False,
                                     cascade="all, delete-orphan", passive_deletes=True)
    review = relationship("ImplementationPlanReview", uselist=False,
                          cascade="all, delete-orphan", passive_deletes=True)
    tasks = relationship("ImplementationTask", back_populates="plan", cascade="all, delete-orphan", order_by="ImplementationTask.execution_order")


class ImplementationPlanArchitecture(Base):
    """Relational link to the immutable architecture selected for a plan."""

    __tablename__ = "implementation_plan_architecture"

    plan_id = Column(Integer, ForeignKey("implementation_plans.id", ondelete="CASCADE"), primary_key=True)
    architecture_id = Column(Integer, ForeignKey("architecture_designs.id", ondelete="CASCADE"),
                             nullable=False, index=True)

    architecture = relationship("ArchitectureDesign")


class ImplementationPlanReview(Base):
    __tablename__ = "implementation_plan_reviews"

    plan_id = Column(Integer, ForeignKey("implementation_plans.id", ondelete="CASCADE"), primary_key=True)
    edit_revision = Column(Integer, nullable=False, default=1)
    reviewer_id = Column(String(160), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)
    document = Column(JSON, nullable=False)
