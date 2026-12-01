from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database.session import Base


class AgentTask(Base):
    """A run step, including an explicit human approval boundary."""

    __tablename__ = "agent_tasks"
    __table_args__ = (
        UniqueConstraint("execution_id", "sequence", name="uq_agent_task_execution_sequence"),
        Index("ix_agent_task_execution_status", "execution_id", "status"),
    )

    id = Column(Integer, primary_key=True)
    execution_id = Column(Integer, ForeignKey("agent_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    task_type = Column(String(80), nullable=False)
    status = Column(String(32), nullable=False, server_default="queued", index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    tool_name = Column(String(120), nullable=True)
    tool_input = Column(JSON, nullable=False, default=dict)
    tool_output = Column(JSON, nullable=True)
    requires_approval = Column(Boolean, nullable=False, server_default="0")
    approved_by = Column(String(160), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    error_code = Column(String(80), nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
