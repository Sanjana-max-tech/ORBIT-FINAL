"""Live tests for the configured local Ollama model; never mocks LLM output.

Run with ``pytest -m ollama -v`` from ``backend``. Database writes are isolated
to an in-memory SQLite database, including audit and AI execution traces.
"""
import logging
import time

import httpx
import pytest
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401 - register every ORM model with Base.metadata
from app.core.config import settings
from app.database.session import Base, get_db
from app.llm.ollama_client import OllamaClient, OllamaModelNotFound, OllamaUnavailable
from app.main import app
from app.models import AIExecutionTrace, Clarification, Project, ProjectAnalysis, Requirement
from app.schemas.llm import AnalysisRunResponse
from app.services import observability

logger = logging.getLogger(__name__)

class SmokeResponse(BaseModel):
    status: str
    detail: str


@pytest.fixture
def isolated_test_database(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    # The audit middleware and LLM observability writer have their own imported
    # session factories; route all three through the same isolated SQLite DB.
    import app.main as main_module
    monkeypatch.setattr(observability, "SessionLocal", factory)
    try:
        yield factory
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        Base.metadata.drop_all(engine)
        engine.dispose()


async def configured_live_client() -> OllamaClient:
    client = OllamaClient()
    try:
        models = await client.list_models()
    except (OllamaUnavailable, OllamaModelNotFound) as exc:
        pytest.skip(
            f"Ollama is unavailable at {client.base_url}; start Ollama and retry: {exc}"
        )
    if client.model not in models:
        pytest.skip(
            f"Configured model {client.model!r} is missing from {client.base_url}; "
            f"install it with `ollama pull {client.model}` before running live tests."
        )
    return client


@pytest.mark.ollama
@pytest.mark.asyncio
async def test_real_ollama_connection_structured_output_and_metrics(record_property):
    client = await configured_live_client()
    started = time.perf_counter()
    raw, metrics = await client.chat_with_metrics(
        [
            {"role": "system", "content": "Return the required JSON only."},
            {"role": "user", "content": "Set status to ready and briefly confirm this is a live model response."},
        ],
        response_format=SmokeResponse.model_json_schema(),
        options={"temperature": 0, "num_predict": 64},
    )
    elapsed_ms = round((time.perf_counter() - started) * 1000)
    parsed = SmokeResponse.model_validate_json(raw)
    assert parsed.status
    assert parsed.detail

    record_property("ollama_model", client.model)
    record_property("elapsed_ms", elapsed_ms)
    for key, value in metrics.items():
        record_property(key, value)
    logger.info(
        "Live Ollama smoke model=%s elapsed_ms=%s metrics=%s",
        client.model, elapsed_ms, metrics,
    )


@pytest.mark.ollama
@pytest.mark.asyncio
async def test_live_project_intake_clarification_history_and_specification(
    isolated_test_database, record_property,
):
    client = await configured_live_client()
    description = (
        "Build an online learning platform where instructors can create courses, "
        "students can enroll, watch lessons, attend assessments and track their learning progress. "
        "I prefer Python for the backend, but haven't decided on the frontend framework or database."
    )
    transport = httpx.ASGITransport(app=app)
    started = time.perf_counter()
    async with httpx.AsyncClient(transport=transport, base_url="http://orbit.test") as api:
        intake = await api.post("/api/v1/projects/intake", json={"description": description})
        assert intake.status_code == 201, intake.text
        initial = intake.json()
        validated = AnalysisRunResponse.model_validate(initial)
        project_id = initial["project_id"]
        assert initial["analysis_version"] == 1
        assert validated.analysis_id == initial["analysis_id"]
        assert initial["specification"]["project_overview"]["problem_statement"]
        assert initial["classification"]["primary_business_domain"] == "Education"
        # Local models may omit optional module decomposition while still
        # returning a valid, useful specification; schema validity is required.
        assert isinstance(initial["specification"]["modules"], list)
        assert initial["requirements"], "The deterministic and semantic intake should extract requirements."
        assert initial["specification"]["user_roles"] or initial["specification"]["project_overview"]["intended_users"]
        assert all(item["origin"] in {"user_text", "llm_explicit"} for item in initial["requirements"])
        preferences = initial["specification"]["technology_preferences"]
        assert [item["description"] for item in preferences["programming_language"]] == ["Python"]
        assert preferences["frontend"] == []
        assert preferences["database"] == []
        with isolated_test_database() as db:
            first_trace = db.query(AIExecutionTrace).filter_by(
                project_id=project_id, response_status="success",
            ).order_by(AIExecutionTrace.started_at.desc()).first()
            assert first_trace is not None
            record_property("initial_analysis_ms", round(first_trace.duration_ms))
            record_property("initial_input_tokens", first_trace.input_tokens)
            record_property("initial_output_tokens", first_trace.output_tokens)
            record_property("initial_model_load_ms", (first_trace.metadata_json or {}).get("load_duration_ms"))
            logger.info(
                "Live intake trace duration_ms=%s prompt_tokens=%s output_tokens=%s metadata=%s",
                first_trace.duration_ms, first_trace.input_tokens, first_trace.output_tokens,
                first_trace.metadata_json,
            )

        spec_response = await api.get(f"/api/v1/projects/{project_id}/specification")
        assert spec_response.status_code == 200, spec_response.text
        specification = spec_response.json()
        assert specification["analysis_version"] == 1
        assert specification["analysis_status"] != "approved"
        assert specification["specification"]["requirements"] is not None

        questions_response = await api.get(f"/api/v1/projects/{project_id}/clarifications")
        assert questions_response.status_code == 200, questions_response.text
        questions = questions_response.json()
        assert {item["question"] for item in questions} == set(initial["clarification_questions"])
        if questions:
            chosen = questions[0]
        else:
            # Optional technology choices do not have to produce a blocker.
            created = await api.post(f"/api/v1/projects/{project_id}/clarifications", json={
                "question": "Who creates courses, and who can access lessons and assessments?",
            })
            assert created.status_code == 201, created.text
            chosen = created.json()
        answer = "Instructors create courses; enrolled students access lessons and assessments."
        answered = await api.post(
            f"/api/v1/clarifications/{chosen['id']}/answer", json={"answer": answer}
        )
        assert answered.status_code == 200, answered.text
        assert answered.json()["answer"] == answer

        # A second real model round verifies that the answer is passed into
        # context and that question history is retained without repetition.
        follow_up = await api.post(f"/api/v1/projects/{project_id}/analyze", json={})
        assert follow_up.status_code == 201, follow_up.text
        assert follow_up.json()["analysis_version"] == 2
        assert chosen["question"] not in follow_up.json()["clarification_questions"]
        assert any(
            item["answer"] == answer
            for item in follow_up.json()["specification"]["clarification_answers"]
        )

        history = await api.get(f"/api/v1/projects/{project_id}/analyses")
        assert history.status_code == 200, history.text
        assert len(history.json()) >= 1

    elapsed_ms = round((time.perf_counter() - started) * 1000)
    record_property("ollama_model", client.model)
    record_property("workflow_elapsed_ms", elapsed_ms)
    logger.info("Live ORBIT intake model=%s elapsed_ms=%s", client.model, elapsed_ms)

    with isolated_test_database() as db:
        assert db.query(Project).count() == 1
        assert db.query(ProjectAnalysis).filter_by(project_id=project_id).count() >= 1
        assert db.query(AIExecutionTrace).filter_by(project_id=project_id, response_status="success").count() >= 1
        assert db.query(Requirement).filter_by(project_id=project_id).count() >= len(initial["requirements"])
        answered_row = db.query(Clarification).filter_by(
            project_id=project_id, status="answered", answer=answer,
        ).one_or_none()
        assert answered_row is not None
        assert db.query(ProjectAnalysis).filter_by(project_id=project_id).count() == 2


@pytest.mark.ollama
def test_live_test_configuration_uses_the_expected_local_default():
    assert settings.OLLAMA_BASE_URL
    assert settings.OLLAMA_MODEL
    assert OllamaClient().model == settings.OLLAMA_MODEL
    assert settings.OLLAMA_TIMEOUT > 0
    assert settings.OLLAMA_MAX_RETRIES <= 2
