from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database.session import Base


class ArchitectureDesign(Base):
    __tablename__ = "architecture_designs"
    __table_args__ = (
        UniqueConstraint("project_id", "architecture_version", name="uq_architecture_project_version"),
        Index("ix_architecture_project_status", "project_id", "status"),
    )

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    source_specification_id = Column(Integer, ForeignKey("project_analysis.id", ondelete="CASCADE"), nullable=False, index=True)
    architecture_version = Column(Integer, nullable=False)
    status = Column(String(32), nullable=False, server_default="draft", index=True)
    architecture_content = Column(JSON, nullable=False)
    diagrams = Column(JSON, nullable=False, default=list)
    validation_results = Column(JSON, nullable=False, default=dict)
    decisions = Column(JSON, nullable=False, default=list)
    revision_summary = Column(Text, nullable=True)
    reviewer_id = Column(String(160), nullable=True)
    review_note = Column(Text, nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
