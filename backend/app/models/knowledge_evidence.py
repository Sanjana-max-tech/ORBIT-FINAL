from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.sql import func

from app.database.session import Base


class KnowledgeEvidence(Base):
    __tablename__ = "knowledge_evidence"
    __table_args__ = (Index("ix_knowledge_project_finding", "project_id", "finding_id"),)

    id = Column(Integer, primary_key=True)
    finding_id = Column(String(64), nullable=False, unique=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_id = Column(Integer, ForeignKey("project_analysis.id", ondelete="SET NULL"), nullable=True, index=True)
    requirement_id = Column(Integer, ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True, index=True)
    decision_id = Column(Integer, ForeignKey("project_decisions.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(80), nullable=False)
    description = Column(Text, nullable=False)
    source_type = Column(String(80), nullable=False)
    source_reference = Column(String(200), nullable=True)
    evidence = Column(JSON, nullable=False, default=list)
    provenance = Column(String(32), nullable=False)
    confidence = Column(String(32), nullable=True)
    model_name = Column(String(160), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
