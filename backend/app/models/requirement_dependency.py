from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func
from app.database.session import Base


class RequirementDependency(Base):
    __tablename__ = "requirement_dependencies"
    __table_args__ = (
        UniqueConstraint("requirement_id", "depends_on_requirement_id", name="uq_requirement_dependency"),
        CheckConstraint("requirement_id <> depends_on_requirement_id", name="ck_no_self_dependency"),
    )
    id = Column(Integer, primary_key=True)
    requirement_id = Column(Integer, ForeignKey("requirements.id", ondelete="CASCADE"), nullable=False, index=True)
    depends_on_requirement_id = Column(Integer, ForeignKey("requirements.id", ondelete="CASCADE"), nullable=False, index=True)
    dependency_type = Column(String(50), nullable=False, server_default="depends_on")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
