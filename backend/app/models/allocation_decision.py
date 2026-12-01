from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.session import Base


class AllocationDecision(Base):
    __tablename__ = "allocation_decisions"
    __table_args__ = (
        UniqueConstraint("task_id", name="uq_allocation_decision_task"),
        CheckConstraint("suitability_score IS NULL OR (suitability_score >= 0 AND suitability_score <= 100)", name="ck_allocation_score_range"),
    )

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("implementation_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_type = Column(String(20), nullable=False)
    selected_resource = Column(String(160), nullable=False)
    allocation_reason = Column(Text, nullable=False)
    capability_evidence = Column(JSON, nullable=False, default=dict)
    suitability_score = Column(Integer, nullable=True)
    alternatives = Column(JSON, nullable=False, default=list)
    limitations = Column(Text, nullable=True)
    human_approval_required = Column(Boolean, nullable=False, server_default="1")
    approval_status = Column(String(30), nullable=False, server_default="pending", index=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    task = relationship("ImplementationTask", back_populates="allocation_decision")
    history = relationship("AllocationHistory", back_populates="decision", cascade="all, delete-orphan", order_by="AllocationHistory.created_at")
