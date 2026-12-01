from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.sql import func
from datetime import datetime

from app.database.session import Base


class BackgroundJob(Base):
    """Durable record for work executed outside the API process."""

    __tablename__ = "background_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="ck_background_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_background_jobs_attempt_count"),
        CheckConstraint("max_attempts >= 1", name="ck_background_jobs_max_attempts"),
    )

    # UUIDs are public identifiers so clients do not learn database sequence values.
    job_id = Column(String(36), primary_key=True)
    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_type = Column(String(64), nullable=False, index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    status = Column(String(16), nullable=False, default="queued", server_default="queued", index=True)
    initiated_by = Column(String(255), nullable=False)

    # Current jobs store a small, allow-listed payload inline. References allow
    # large inputs/results to move to external storage in a future increment.
    input_payload = Column(JSON, nullable=False)
    input_reference = Column(String(1024), nullable=True)
    output_payload = Column(JSON, nullable=True)
    output_reference = Column(String(1024), nullable=True)
    error_message = Column(Text, nullable=True)

    attempt_count = Column(Integer, nullable=False, default=0, server_default="0")
    max_attempts = Column(Integer, nullable=False, default=2, server_default="2")
    # Python timestamps use UTC, matching the worker's lease/deadline clock.
    # Keep a server default for direct SQL inserts and migration compatibility.
    next_attempt_at = Column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    worker_id = Column(String(128), nullable=True, index=True)
    lease_expires_at = Column(DateTime, nullable=True, index=True)
    cancellation_requested = Column(Boolean, nullable=False, default=False, server_default="0")


class JobClaimGuard(Base):
    """A singleton row that serializes claims and enforces the global AI slot cap."""

    __tablename__ = "job_claim_guard"

    id = Column(Integer, primary_key=True)
    revision = Column(Integer, nullable=False, default=0, server_default="0")
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
