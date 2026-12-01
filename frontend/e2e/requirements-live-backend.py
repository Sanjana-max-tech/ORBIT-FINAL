"""Run the real API with deterministic requirements and criteria inference for browser E2E."""

import os
import re
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from sqlalchemy import text
import uvicorn

from app.api.routes import analyses, requirements
from app.database.session import engine
from app.main import app
from app.schemas.llm import AnalyzedRequirement, ProjectOverview, ProjectSpecification, UnifiedAnalysis
from app.schemas.requirement import AcceptanceCriteriaDraft


QUESTION = "Who can view a submitted leave request?"
DESCRIPTION = "Students can submit leave requests."


async def analyze_fixture(project_id, *_args, **_kwargs):
    requirement = AnalyzedRequirement(
        title="Submit leave requests",
        description=DESCRIPTION,
        category="functional",
        priority="medium",
        requirement_kind="FR",
        origin="user_text",
        source_text=DESCRIPTION,
    )
    return UnifiedAnalysis(
        project_id=project_id,
        objectives=["Track student leave requests."],
        objective_clarity="clear",
        total_requirements=1,
        requirements=[requirement],
        clarification_questions=[QUESTION],
        specification=ProjectSpecification(
            project_overview=ProjectOverview(
                problem_statement="The school needs to track student leave.",
                project_objective="Track student leave requests.",
                proposed_solution="A student leave portal.",
                intended_users=["Students"],
                expected_outcomes=["Students can submit leave requests."],
            ),
            requirements=[requirement],
            open_questions=[QUESTION],
        ),
    )


async def criteria_fixture(**_kwargs):
    return SimpleNamespace(value=AcceptanceCriteriaDraft(
        criteria=["The system creates a leave record and displays its submission status."],
        clarification_questions=["Who can view a submitted leave request"],
    ))


if __name__ == "__main__":
    schema = os.environ["DB_NAME"]
    if not re.fullmatch(r"orbit_frontend_e2e_[a-f0-9]{12}", schema) or engine.url.database != schema:
        raise RuntimeError("The live browser test requires a disposable frontend test schema")
    with engine.connect() as conn:
        if conn.scalar(text("SELECT DATABASE()")) != schema:
            raise RuntimeError("The live browser API is connected to the wrong schema")
    analyses.requirement_analyzer.analyze_with_llm = analyze_fixture
    requirements.get_provider = lambda: SimpleNamespace(generate_structured=criteria_fixture)
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["ORBIT_E2E_API_PORT"]))
