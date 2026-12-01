from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.sql import func

from app.database.session import Base


class Incident(Base):
    """Grouped, project-scoped operational failures; source events remain canonical."""

    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("project_id", "fingerprint", name="uq_incident_project_fingerprint"),
        CheckConstraint("status IN ('open', 'acknowledged', 'resolved')", name="ck_incident_status"),
        Index("ix_incident_project_status_last_seen", "project_id", "status", "last_seen_at"),
    )

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    fingerprint = Column(String(64), nullable=False)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=False)
    severity = Column(String(16), nullable=False, server_default="error")
    status = Column(String(16), nullable=False, server_default="open", index=True)
    occurrence_count = Column(Integer, nullable=False, server_default="0")
    event_references = Column(JSON, nullable=False, default=list)
    first_seen_at = Column(DateTime, nullable=False)
    last_seen_at = Column(DateTime, nullable=False)
    acknowledged_at = Column(DateTime, nullable=True)
    acknowledged_by = Column(String(160), nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(160), nullable=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
