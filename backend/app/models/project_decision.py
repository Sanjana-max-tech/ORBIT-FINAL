from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.sql import func

from app.database.session import Base


class ProjectDecision(Base):
    __tablename__ = "project_decisions"
    __table_args__ = (
        Index("ix_project_decisions_project_created", "project_id", "created_at"),
    )

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_id = Column(Integer, ForeignKey("project_analysis.id", ondelete="SET NULL"), nullable=True, index=True)
    decision_type = Column(String(40), nullable=False, index=True)
    description = Column(Text, nullable=False)
    reason = Column(Text, nullable=True)
    decision_source = Column(String(30), nullable=False, index=True)
    approval_status = Column(String(30), nullable=False, server_default="pending", index=True)
    impact = Column(Text, nullable=True)
    related_requirement_codes = Column(JSON, nullable=False, default=list)
    change_payload = Column(JSON, nullable=True)
    reviewed_by = Column(String(80), nullable=True)
    review_note = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
