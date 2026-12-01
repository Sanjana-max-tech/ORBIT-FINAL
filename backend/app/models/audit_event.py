from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, JSON, String
from sqlalchemy.sql import func

from app.database.session import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_project_time", "project_id", "occurred_at"),
        Index("ix_audit_project_category", "project_id", "category"),
    )

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True)
    actor_type = Column(String(24), nullable=False, default="system")
    actor_id = Column(String(160), nullable=True)
    category = Column(String(80), nullable=False)
    action = Column(String(120), nullable=False)
    entity_type = Column(String(80), nullable=False)
    entity_id = Column(String(160), nullable=True)
    changes = Column(JSON, nullable=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    occurred_at = Column(DateTime, nullable=False, server_default=func.now(), index=True)
