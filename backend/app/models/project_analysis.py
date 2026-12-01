from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from app.database.session import Base


class ProjectAnalysis(Base):
    __tablename__ = "project_analysis"
    __table_args__ = (UniqueConstraint("project_id", "analysis_version", name="uq_analysis_project_version"),)
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    analysis_version = Column(Integer, nullable=False)
    model_provider = Column(String(80), nullable=True)
    model_name = Column(String(120), nullable=True)
    analysis_status = Column(String(40), nullable=False, server_default="completed")
    original_input = Column(Text, nullable=False)
    analysis_result = Column(JSON, nullable=False)
    supersedes_analysis_id = Column(Integer, ForeignKey("project_analysis.id", ondelete="SET NULL"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())

    implementation_plans = relationship("ImplementationPlan", back_populates="analysis", cascade="all, delete-orphan")
