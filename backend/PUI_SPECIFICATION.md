# Project Understanding specification workflow

ORBIT's existing PUI analysis now produces a structured project specification and keeps each review as a version in `project_analysis`.

## Use the evaluation page

Start the FastAPI backend, then open `http://localhost:8000/pui/evaluation`. Enter a project ID to compare the original project brief with ORBIT's interpretation, requirements, outstanding suggestions, reviewer corrections, and specification versions.

The page supports:

- Running analysis in beginner-friendly or professional language.
- Answering saved clarification questions.
- Reviewing or editing the structured specification JSON.
- Accepting or rejecting inferred requirements and recommendations.
- Saving each review as a new linked draft version.
- Approving the latest version after validation passes.

The main API routes are:

- `POST /api/v1/projects/{project_id}/analyze`
- `GET /api/v1/projects/{project_id}/analyses`
- `POST /api/v1/projects/{project_id}/analyses/{analysis_id}/review`
- `POST /api/v1/projects/{project_id}/analyses/{analysis_id}/approve`
- `GET /api/v1/projects/{project_id}/requirements`

Each requirement has a project-scoped code such as `FR-001`, `NFR-001`, `BR-001`, `API-001`, `DATA-001`, or `REQ-001`. Codes are reused when the same requirement is carried into a later version. The specification also stores source text, origin, priority, acceptance criteria and their evidence basis, dependencies, related workflows, and validation status.

The requirement origins are `user_text`, `llm_explicit`, `confirmed_after_clarification`, and `unknown`. Inferences and recommendations remain separate suggestions until a reviewer decides them. Technical specification entries record whether a choice came from user evidence or remains a recommendation.

## Approval checks

Approval is allowed only for the latest analysis version. It is blocked when the version still has open clarification questions, unanswered saved clarifications, critical missing information, contradictions, recorded ambiguities, undecided suggestions, inferred structured items, unknown requirement provenance, or missing measurable acceptance criteria for a major functional requirement. Core project overview fields must also be present: problem, proposed solution, intended users, and expected outcomes.

The readiness score is an explainable completeness heuristic. It is not an accuracy score or proof that the model understood intent. Evidence matching catches unsupported quotes, negation mismatches, and tentative statements; it does not prove semantic entailment. Review and approval endpoints use the application's existing access model; this PUI change does not add authentication.

## Migration and tests

Apply database revision `0004_project_specification` from `backend`:

```powershell
alembic upgrade head
```

Run the full test suite from `backend`:

```powershell
$env:DEBUG = "false"
$env:PYTHONPATH = (Get-Location).Path
.\app\venv\Scripts\python.exe -m unittest discover -s tests -v
```

The workflow tests use SQLite for isolated lifecycle coverage. The MySQL integration tests use the database configured in `backend/.env`. To exercise actual Qwen inference, set `ORBIT_LIVE_OLLAMA_SMOKE=1` before running `test_ollama_integration.py`; the ordinary suite mocks Ollama and does not establish model output quality.
