from sqlalchemy.orm import Session

from app.intelligence.project_classifier import project_classifier
from app.models import EvaluationResult, EvaluationRun
from evaluation.runner import evaluate_cases, load_cases


def run_deterministic_evaluation(db: Session) -> EvaluationRun:
    def invoke(case):
        classified = project_classifier.classify(case["description"])
        domain = classified["primary_business_domain"].casefold()
        if classified["primary_project_type"] == "AI application":
            domain = "ai"
        if domain == "other":
            domain = "unknown"
        aliases = {"human resources": "recruitment", "e-commerce": "e-commerce"}
        return {"domain": aliases.get(domain, domain), "description": case["description"]}

    report = evaluate_cases(load_cases(), invoke, model_name="deterministic-project-classifier")
    run = EvaluationRun(model_name=report["model"], mode="deterministic", total_cases=report["total"],
                        passed_cases=report["passed"], summary={k: v for k, v in report.items() if k != "results"})
    db.add(run)
    db.flush()
    for item in report["results"]:
        db.add(EvaluationResult(evaluation_run_id=run.id, case_id=item["case_id"], status=item["status"],
                                checks=item["checks"], failure_category=item["failure_category"]))
    db.commit()
    db.refresh(run)
    return run
