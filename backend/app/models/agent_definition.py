from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database.session import Base


class AgentDefinition(Base):
    """A project-scoped declaration of a bounded ORBIT agent."""

    __tablename__ = "agent_definitions"
    __table_args__ = (UniqueConstraint("project_id", "slug", name="uq_agent_definition_project_slug"),)

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    slug = Column(String(80), nullable=False)
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=False)
    provider = Column(String(80), nullable=False, server_default="deterministic")
    model_name = Column(String(160), nullable=True)
    allowed_tools = Column(JSON, nullable=False, default=list)
    approval_policy = Column(JSON, nullable=False, default=dict)
    is_active = Column(Boolean, nullable=False, server_default="1")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
