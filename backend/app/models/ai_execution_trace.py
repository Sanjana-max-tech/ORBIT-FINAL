from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text, Float
from sqlalchemy.sql import func

from app.database.session import Base


class AIExecutionTrace(Base):
    __tablename__ = "ai_execution_traces"
    __table_args__ = (Index("ix_ai_trace_project_time", "project_id", "started_at"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    analysis_id = Column(Integer, ForeignKey("project_analysis.id", ondelete="SET NULL"), nullable=True, index=True)
    execution_id = Column(String(64), nullable=False, unique=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    operation = Column(String(80), nullable=False)
    provider = Column(String(80), nullable=False)
    model_name = Column(String(160), nullable=False)
    prompt_template = Column(String(160), nullable=True)
    prompt_version = Column(String(40), nullable=True)
    started_at = Column(DateTime, nullable=False)
    ended_at = Column(DateTime, nullable=True)
    duration_ms = Column(Float, nullable=True)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    response_status = Column(String(32), nullable=False)
    validation_status = Column(String(32), nullable=True)
    retry_count = Column(Integer, nullable=False, default=0)
    error_category = Column(String(80), nullable=True)
    error_message = Column(Text, nullable=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
