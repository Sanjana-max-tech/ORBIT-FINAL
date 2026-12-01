from sqlalchemy import (
    JSON,
    Column,
    Integer,
    String,
    Text,
    Float,
    DateTime,
    ForeignKey,
)

from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from app.database.session import Base


class Requirement(Base):

    __tablename__ = "requirements"

    id = Column(Integer, primary_key=True, index=True)

    project_id = Column(
        Integer,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    title = Column(String(255), nullable=False)

    description = Column(Text, nullable=False)

    category = Column(String(100), nullable=False)

    priority = Column(
        String(30),
        default="medium",
        nullable=False
    )

    confidence = Column(Float, nullable=True)

    source_text = Column(Text, nullable=True)

    origin = Column(String(30), nullable=False, default="unknown", server_default="unknown")

    confirmation_note = Column(Text, nullable=True)

    requirement_code = Column(String(32), nullable=False)

    requirement_kind = Column(String(10), nullable=False, default="FR", server_default="FR")

    acceptance_criteria = Column(JSON, nullable=False, default=list)

    status = Column(
        String(50),
        default="identified",
        nullable=False
    )

    created_at = Column(
        DateTime,
        server_default=func.now()
    )

    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)

    implementation_tasks = relationship("ImplementationTask", back_populates="requirement")
