from sqlalchemy import Column, ForeignKey, Integer, JSON, String

from app.database.session import Base


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"

    id = Column(Integer, primary_key=True)
    evaluation_run_id = Column(Integer, ForeignKey("evaluation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(String(100), nullable=False)
    status = Column(String(24), nullable=False)
    checks = Column(JSON, nullable=False, default=dict)
    failure_category = Column(String(80), nullable=True)
