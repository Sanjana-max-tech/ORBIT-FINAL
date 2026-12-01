from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.session import Base


class AllocationHistory(Base):
    __tablename__ = "allocation_history"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, ForeignKey("implementation_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    decision_id = Column(Integer, ForeignKey("allocation_decisions.id", ondelete="SET NULL"), nullable=True, index=True)
    previous_resource_type = Column(String(20), nullable=True)
    previous_resource = Column(String(160), nullable=True)
    new_resource_type = Column(String(20), nullable=False)
    new_resource = Column(String(160), nullable=False)
    decision_action = Column(String(30), nullable=False)
    reason = Column(Text, nullable=True)
    approval_status = Column(String(30), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    decision = relationship("AllocationDecision", back_populates="history")
