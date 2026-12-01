"""One shared AI policy used by API processes and background workers."""
from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.database.session import Base


class AIConfiguration(Base):
    __tablename__ = "ai_configuration"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_ai_configuration_singleton"),
        CheckConstraint("mode IN ('local', 'gemini', 'hybrid')", name="ck_ai_configuration_mode"),
    )

    id = Column(Integer, primary_key=True, autoincrement=False)
    mode = Column(String(16), nullable=False)
    cloud_enabled = Column(Boolean, nullable=False, default=False)
    allow_cloud_fallback = Column(Boolean, nullable=False, default=False)
    allow_degraded = Column(Boolean, nullable=False, default=True)
    revision = Column(Integer, nullable=False, default=1)
    updated_by = Column(String(160), nullable=False)
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
