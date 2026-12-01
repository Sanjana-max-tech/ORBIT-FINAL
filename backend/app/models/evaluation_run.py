from sqlalchemy import Column, DateTime, Integer, JSON, String
from sqlalchemy.sql import func

from app.database.session import Base


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id = Column(Integer, primary_key=True)
    model_name = Column(String(160), nullable=False)
    mode = Column(String(40), nullable=False, default="deterministic")
    total_cases = Column(Integer, nullable=False)
    passed_cases = Column(Integer, nullable=False)
    summary = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
