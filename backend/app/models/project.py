from sqlalchemy import Column, Integer, String, Text, DateTime, Index
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.session import Base


class Project(Base):

    __tablename__ = "projects"
    __table_args__ = (Index("uq_projects_intake_submission", "intake_submission_key", unique=True),)

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(150), nullable=False)

    description = Column(Text, nullable=False)

    project_type = Column(String(100), nullable=True)
    intake_submission_key = Column(String(64), nullable=True)
    intake_revision = Column(Integer, nullable=True)

    status = Column(
        String(50),
        default="created",
        nullable=False
    )

    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
    incident_scan_at = Column(DateTime, nullable=True)

    implementation_plans = relationship("ImplementationPlan", back_populates="project", cascade="all, delete-orphan")
