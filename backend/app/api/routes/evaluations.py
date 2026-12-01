from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import EvaluationResult, EvaluationRun
from app.services.evaluation import run_deterministic_evaluation

router = APIRouter(prefix="/evaluations", tags=["LLM Evaluation"])


@router.post("/runs", status_code=201)
def run_evaluation(db: Session = Depends(get_db)):
    run = run_deterministic_evaluation(db)
    return {"id": run.id, "model_name": run.model_name, "mode": run.mode, "total_cases": run.total_cases,
            "passed_cases": run.passed_cases, "summary": run.summary, "created_at": run.created_at}


@router.get("/runs")
def list_evaluations(db: Session = Depends(get_db)):
    return [{"id": row.id, "model_name": row.model_name, "mode": row.mode, "total_cases": row.total_cases,
             "passed_cases": row.passed_cases, "summary": row.summary, "created_at": row.created_at}
            for row in db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).all()]


@router.get("/runs/{run_id}")
def get_evaluation(run_id: int, db: Session = Depends(get_db)):
    run = db.get(EvaluationRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    results = db.query(EvaluationResult).filter_by(evaluation_run_id=run.id).order_by(EvaluationResult.id).all()
    return {"id": run.id, "model_name": run.model_name, "mode": run.mode, "total_cases": run.total_cases,
            "passed_cases": run.passed_cases, "summary": run.summary,
            "results": [{"case_id": item.case_id, "status": item.status, "checks": item.checks,
                         "failure_category": item.failure_category} for item in results]}
