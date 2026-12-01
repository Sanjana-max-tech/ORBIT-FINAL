from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.sql import func
from app.database.session import Base


class Clarification(Base):
    __tablename__ = "clarifications"
    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    requirement_id = Column(Integer, ForeignKey("requirements.id", ondelete="SET NULL"), nullable=True, index=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    category = Column(String(100), nullable=True)
    status = Column(String(30), nullable=False, server_default="unanswered", index=True)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    answered_at = Column(DateTime, nullable=True)

    @property
    def priority(self) -> str:
        if self.category in {"engineering_conflict", "engineering_measurement", "engineering_dependency"}:
            return "critical"
        return "optional" if self.category in {"optional", "engineering_optional"} else "important"
