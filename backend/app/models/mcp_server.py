"""Persistent, project-scoped definitions of approved external MCP servers."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database.session import Base


class MCPServerRegistration(Base):
    __tablename__ = "mcp_server_registrations"
    __table_args__ = (
        Index("ix_mcp_server_project_enabled", "project_id", "enabled"),
        UniqueConstraint("project_id", "name", name="uq_mcp_server_project_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    transport: Mapped[str] = mapped_column(String(24), nullable=False)  # stdio or streamable_http
    command: Mapped[str | None] = mapped_column(String(500), nullable=True)
    arguments: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    endpoint: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    credential_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1", index=True)
    created_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )

