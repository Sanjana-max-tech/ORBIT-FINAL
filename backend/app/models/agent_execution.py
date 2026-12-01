from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.sql import func

from app.database.session import Base


class AgentExecution(Base):
    """Durable run state. Agent work never implies host command execution."""

    __tablename__ = "agent_executions"
    __table_args__ = (Index("ix_agent_execution_project_created", "project_id", "created_at"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    definition_id = Column(Integer, ForeignKey("agent_definitions.id", ondelete="RESTRICT"), nullable=False, index=True)
    status = Column(String(32), nullable=False, server_default="queued", index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    requested_by = Column(String(160), nullable=True)
    input_json = Column(JSON, nullable=False, default=dict)
    context_snapshot = Column(JSON, nullable=False, default=dict)
    result_json = Column(JSON, nullable=True)
    failure_code = Column(String(80), nullable=True)
    failure_message = Column(Text, nullable=True)
    cancellation_reason = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
