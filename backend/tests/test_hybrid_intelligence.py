"""Hybrid integration coverage with isolated persistence and no external inference."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, settings
from app.database.session import Base, get_db
from app.llm.gemini_client import GeminiClient, GeminiError, redact_cloud_text, gemini_response_schema
from app.llm.hybrid_intelligence import RequirementsReview, _validate_evidence
from app.llm.ollama_client import OllamaClient, OllamaUnavailable
from app.main import app
from app.models import ProjectAnalysis, Requirement
from app.schemas.llm import ProjectSemanticAnalysis
from app.schemas.ollama import OllamaSemanticAnalysis
from app.services import observability
from app.services.llm_service import analyze_project_description

BRIEF = "Patients must book appointments. Doctors must manage schedules."


def semantic():
    return ProjectSemanticAnalysis.model_validate({
        "objectives": ["Manage appointments"], "objective_clarity": "clear",
        "requirements": [{"title": "Book appointments", "description": "Patients must book appointments",
            "evidence": "explicit", "evidence_assessment": "supported", "requirement_kind": "FR",
            "source_text": "Patients must book appointments", "acceptance_criteria": [], "category": "functional"}],
        "recommendations": [{"title": "Billing integration", "description": "Consider billing",
            "evidence": "recommendation"}],
    })


def local_client():
    async def handler(request):
        return httpx.Response(200, json={"message": {"content": json.dumps({
            "objectives": ["Manage appointments"], "objective_clarity": "clear",
            "requirements": [{"title": "Book appointments", "description": "Patients must book appointments",
                              "source_text": "Patients must book appointments"}],
            "recommendations": [{"title": "Billing integration", "description": "Consider billing"}],
        })}})
    return OllamaClient(transport=httpx.MockTransport(handler))


def compact_semantic():
    return OllamaSemanticAnalysis.model_validate(semantic().model_dump(exclude_none=True))


@pytest.fixture(autouse=True)
def isolated_config(monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "local")
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "ORBIT_AI_ALLOW_CLOUD_FALLBACK", False)
    monkeypatch.setattr(settings, "ORBIT_AI_ALLOW_DEGRADED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("test-key-do-not-expose"))
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 0)
    monkeypatch.setattr(settings, "GEMINI_REVIEW_ENABLED", True)
    trace = Mock()
    monkeypatch.setattr(observability, "save_execution", trace)
    return trace


@pytest.mark.asyncio
async def test_local_never_calls_gemini_and_preserves_injection(monkeypatch):
    cloud = AsyncMock(side_effect=AssertionError("Cloud called in local mode"))
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    result = await analyze_project_description(BRIEF, client=local_client())
    assert result.requirements[0].evidence == "explicit"
    cloud.assert_not_called()


@pytest.mark.asyncio
async def test_hybrid_sequence_review_is_advisory_and_context_not_cloud(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    calls = []

    async def cloud(**kwargs):
        calls.append(kwargs["operation"])
        assert "private-database-record" not in kwargs["prompt"]
        if kwargs["operation"] == "gemini_project_understanding":
            return semantic()
        return RequirementsReview(review_status="needs_clarification", quality_score=1,
            recommendations=["Add billing"], missing_information=["Should billing be supported?"])

    monkeypatch.setattr(GeminiClient, "generate", staticmethod(cloud))
    result = await analyze_project_description(BRIEF, "private-database-record", client=local_client())
    assert calls == ["gemini_requirements_review"]
    assert result.ai_processing["review_status"] == "reviewed"
    assert result.recommendations[-1].description == "Add billing"
    assert "Should billing be supported?" in result.missing_information
    assert len(result.requirements) == 1
    assert "billing" not in result.requirements[0].title.lower()
    assert result.clarification_questions == []
    assert result.recommendations[0].evidence == "recommendation"
    assert any(call.kwargs["operation"] == "ollama_requirements_generation" for call in isolated_config.call_args_list)


@pytest.mark.asyncio
async def test_gemini_mode_uses_existing_schema_without_ollama(monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "gemini")
    cloud = AsyncMock(return_value=compact_semantic())
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    local = Mock(chat_with_metrics=AsyncMock(side_effect=AssertionError("Ollama called")))
    result = await analyze_project_description(BRIEF, client=local)
    assert isinstance(result, ProjectSemanticAnalysis)
    assert result.requirements[0].evidence == "explicit"
    local.chat_with_metrics.assert_not_called()
    assert cloud.await_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("category", ["missing_key", "timeout", "rate_limit", "invalid_response", "unavailable", "model_unavailable"])
async def test_hybrid_preserves_valid_local_output_on_review_failure(monkeypatch, category):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    monkeypatch.setattr(GeminiClient, "generate", AsyncMock(side_effect=GeminiError(category)))
    result = await analyze_project_description(BRIEF, client=local_client())
    assert len(result.requirements) == 1


@pytest.mark.asyncio
async def test_ollama_failure_never_switches_to_cloud_generation(monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    monkeypatch.setattr(settings, "OLLAMA_MAX_RETRIES", 0)
    cloud = AsyncMock(return_value=semantic())
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    local = Mock(model="local", timeout=1,
        chat_with_metrics=AsyncMock(side_effect=OllamaUnavailable("local down")))
    with pytest.raises(OllamaUnavailable):
        await analyze_project_description(BRIEF, client=local)
    cloud.assert_not_called()


@pytest.mark.asyncio
async def test_review_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    monkeypatch.setattr(settings, "GEMINI_REVIEW_ENABLED", False)
    cloud = AsyncMock(return_value=semantic())
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    await analyze_project_description(BRIEF, client=local_client())
    cloud.assert_not_called()


def test_evidence_cannot_be_invented_or_suggestions_promoted():
    data = semantic().model_dump(mode="json")
    data["requirements"].append({**data["requirements"][0], "title": "Take payment",
        "description": "Users must pay", "source_text": "Users must pay"})
    result = _validate_evidence(ProjectSemanticAnalysis.model_validate(data), BRIEF)
    assert [x.title for x in result.requirements] == ["Book appointments"]
    assert result.inferred_requirements[0].evidence == "inferred"
    assert result.recommendations[0].evidence == "recommendation"
    assert result.inferred_requirements[0].suggestion_id


@pytest.mark.parametrize("brief", ["Patients might book appointments.", "Patients must not book appointments."])
def test_tentative_and_opposite_polarity_not_confirmed(brief):
    data = semantic().model_dump(mode="json")
    data["requirements"][0]["source_text"] = brief
    result = _validate_evidence(ProjectSemanticAnalysis.model_validate(data), brief)
    assert not result.requirements
    assert result.inferred_requirements


def test_invalid_mode_rejected_and_secret_settings_hidden():
    with pytest.raises(ValidationError):
        Settings(ORBIT_LLM_MODE="unknown")
    assert "test-key-do-not-expose" not in repr(settings)


def test_redaction():
    text = redact_cloud_text("api_key=hello password=world Bearer abc123 "
        "https://user:pass@db.test " + settings.GEMINI_API_KEY.get_secret_value())
    for secret in ("hello", "world", "abc123", "user:pass", "test-key-do-not-expose"):
        assert secret not in text


def sdk_fake(monkeypatch, responses):
    from google import genai
    requests = []
    owners = []
    outcomes = iter(responses)

    class AsyncClient:
        def __init__(self):
            self.models = SimpleNamespace(generate_content=self.generate)
            self.closed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            self.closed = True

        async def generate(self, **kwargs):
            requests.append(kwargs)
            value = next(outcomes)
            if isinstance(value, BaseException):
                raise value
            return SimpleNamespace(text=value, usage_metadata=SimpleNamespace(prompt_token_count=12, candidates_token_count=8))

    def factory(**kwargs):
        owner = SimpleNamespace(aio=AsyncClient(), close=Mock(), options=kwargs)
        owners.append(owner)
        return owner

    monkeypatch.setattr(genai, "Client", factory)
    return requests, owners


@pytest.mark.asyncio
async def test_sdk_structured_async_cleanup_and_single_trace(monkeypatch, isolated_config):
    requests, owners = sdk_fake(monkeypatch, [semantic().model_dump_json()])
    result = await GeminiClient().generate(prompt="api_key=hidden", schema=ProjectSemanticAnalysis,
        operation="gemini_project_understanding", project_id=123)
    assert isinstance(result, ProjectSemanticAnalysis)
    assert requests[0]["config"].response_json_schema == gemini_response_schema(ProjectSemanticAnalysis)
    assert owners[0].options["http_options"].api_version == "v1beta"
    assert "hidden" not in requests[0]["contents"]
    assert owners[0].aio.closed
    owners[0].close.assert_called_once()
    assert owners[0].options["http_options"].timeout == 60000
    assert owners[0].options["http_options"].retry_options.attempts == 1
    isolated_config.assert_called_once()
    trace = isolated_config.call_args.kwargs
    assert trace["provider"] == "gemini"
    assert trace["input_tokens"] == 12 and trace["output_tokens"] == 8


class ProviderFailure(Exception):
    def __init__(self, code, *, details=None, message="sensitive-provider-details test-key-do-not-expose"):
        self.code = code
        self.details = details
        self.message = message
        super().__init__(message)


@pytest.mark.asyncio
@pytest.mark.parametrize("outcome,category", [
    (TimeoutError("secret"), "timeout"), (ProviderFailure(401), "authentication"),
    (ProviderFailure(403), "authentication"), (ProviderFailure(404), "model_unavailable"),
    (ProviderFailure(429), "rate_limit"), (ProviderFailure(500), "unavailable"),
    ("", "empty_response"), ("invalid json", "invalid_response"),
])
async def test_sdk_errors_safe_and_traced(monkeypatch, isolated_config, caplog, outcome, category):
    _, owners = sdk_fake(monkeypatch, [outcome])
    with pytest.raises(GeminiError) as caught:
        await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis,
            operation="gemini_project_understanding", fallback_on_error=True)
    assert caught.value.category == category
    assert "test-key-do-not-expose" not in str(caught.value) + caplog.text + repr(isolated_config.call_args)
    assert owners[0].aio.closed
    trace = isolated_config.call_args.kwargs
    assert trace["metadata"]["fallback"]
    assert trace["error_category"] == category


@pytest.mark.asyncio
async def test_invalid_json_retries_bounded(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 1)
    sleep = AsyncMock()
    monkeypatch.setattr("app.llm.gemini_client.asyncio.sleep", sleep)
    requests, owners = sdk_fake(monkeypatch, ["bad json", semantic().model_dump_json()])
    await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis, operation="gemini_project_understanding")
    assert len(requests) == 2 and all(x.aio.closed for x in owners)
    sleep.assert_awaited_once_with(0.5)
    assert isolated_config.call_args.kwargs["retry_count"] == 1


@pytest.mark.asyncio
async def test_rate_limit_retries_exponentially_then_fails(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 2)
    sleep = AsyncMock()
    monkeypatch.setattr("app.llm.gemini_client.asyncio.sleep", sleep)
    requests, _ = sdk_fake(monkeypatch, [ProviderFailure(429)] * 3)
    with pytest.raises(GeminiError, match="rate_limit"):
        await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis, operation="gemini_project_understanding")
    assert len(requests) == 3
    assert [call.args[0] for call in sleep.await_args_list] == [0.5, 1.0]
    assert isolated_config.call_args.kwargs["retry_count"] == 2


@pytest.mark.asyncio
async def test_daily_quota_failure_is_not_retried(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 2)
    sleep = AsyncMock()
    monkeypatch.setattr("app.llm.gemini_client.asyncio.sleep", sleep)
    details = {"error": {"details": [{
        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
        "violations": [{
            "quotaMetric": "generativelanguage.googleapis.com/generate_content_free_tier_requests",
            "quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
            "quotaValue": "0",
        }],
    }]}}
    requests, _ = sdk_fake(monkeypatch, [ProviderFailure(429, details=details)])
    with pytest.raises(GeminiError, match="rate_limit") as caught:
        await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis,
            operation="gemini_project_understanding")
    assert len(requests) == 1
    sleep.assert_not_awaited()
    assert caught.value.status_code == 429
    assert caught.value.retryable is False
    assert caught.value.quota_scope == "daily"
    assert caught.value.quota_id == "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
    assert isolated_config.call_args.kwargs["retry_count"] == 0
    metadata = isolated_config.call_args.kwargs["metadata"]
    assert metadata["quota_scope"] == "daily"
    assert metadata["provider_http_status"] == 429


@pytest.mark.asyncio
async def test_rate_limit_uses_provider_retry_delay(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 1)
    sleep = AsyncMock()
    monkeypatch.setattr("app.llm.gemini_client.asyncio.sleep", sleep)
    details = {"error": {"details": [{
        "@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "3.25s",
    }]}}
    requests, _ = sdk_fake(monkeypatch, [ProviderFailure(429, details=details), semantic().model_dump_json()])
    await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis,
        operation="gemini_project_understanding")
    assert len(requests) == 2
    sleep.assert_awaited_once_with(3.25)


@pytest.mark.asyncio
async def test_authentication_failure_is_not_retried(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 2)
    requests, _ = sdk_fake(monkeypatch, [ProviderFailure(403)])
    with pytest.raises(GeminiError, match="authentication"):
        await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis, operation="gemini_project_understanding")
    assert len(requests) == 1


@pytest.mark.asyncio
async def test_hard_async_deadline_closes_client(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "GEMINI_TIMEOUT_SECONDS", 0.01)
    from google import genai

    class SlowClient:
        def __init__(self):
            self.models = self
            self.closed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            self.closed = True

        async def generate_content(self, **_kwargs):
            await asyncio.sleep(10)

    slow = SlowClient()
    monkeypatch.setattr(genai, "Client", Mock(return_value=SimpleNamespace(aio=slow, close=Mock())))
    with pytest.raises(GeminiError, match="timeout"):
        await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis, operation="gemini_project_understanding")
    assert slow.closed
    assert isolated_config.call_args.kwargs["error_category"] == "timeout"


@pytest.mark.asyncio
async def test_missing_key_no_sdk_creation_and_mode_specific_behavior(monkeypatch, isolated_config):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    result = await analyze_project_description(BRIEF, client=local_client())
    assert result.requirements
    traces = [c.kwargs for c in isolated_config.call_args_list if c.kwargs["provider"] == "gemini"]
    assert traces[0]["error_category"] == "missing_key" and traces[0]["metadata"]["fallback"]
    assert len(traces) == 1
    assert traces[0]["metadata"]["review_skipped"]
    assert result.ai_processing["processing_status"] == "degraded"
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "gemini")
    with pytest.raises(GeminiError, match="missing_key"):
        await analyze_project_description(BRIEF, client=local_client())


@pytest.mark.asyncio
async def test_review_findings_single_trace_and_never_authoritative(monkeypatch, isolated_config):
    review = RequirementsReview(review_status="ready_for_review", quality_score=100,
        recommendations=["Enable billing password=secret"])
    sdk_fake(monkeypatch, [review.model_dump_json()])
    await GeminiClient().generate(prompt=BRIEF, schema=RequirementsReview, operation="gemini_requirements_review")
    isolated_config.assert_called_once()
    meta = isolated_config.call_args.kwargs["metadata"]
    assert meta["quality_score_calibrated"] is False
    assert "secret" not in repr(meta)
    assert "advisory_review" not in meta


@pytest.mark.asyncio
async def test_cancel_not_swallowed_and_cleanup(monkeypatch, isolated_config):
    _, owners = sdk_fake(monkeypatch, [asyncio.CancelledError()])
    with pytest.raises(asyncio.CancelledError):
        await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis, operation="gemini_project_understanding")
    assert owners[0].aio.closed
    assert isolated_config.call_args.kwargs["error_category"] == "cancelled"


@pytest.mark.asyncio
async def test_intake_contract_persistence_and_approval_unchanged(monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "gemini")
    monkeypatch.setattr(GeminiClient, "generate", AsyncMock(return_value=compact_semantic()))
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", False)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("app.database.session.SessionLocal", factory)

    def database():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = database
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
            response = await api.post("/api/v1/projects/intake", json={"description": BRIEF})
        assert response.status_code == 201, response.text
        body = response.json()
        assert {"analysis_id", "analysis_version", "project_id"} <= body.keys()
        with factory() as db:
            saved = db.query(ProjectAnalysis).one()
            assert saved.analysis_status != "approved"
            assert saved.model_name == settings.GEMINI_MODEL
            assert saved.model_provider == "gemini"
            assert not db.query(Requirement).filter(Requirement.title == "Billing integration").all()
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.mark.asyncio
async def test_real_sdk_serializes_schema_and_parses_http_response(monkeypatch, isolated_config):
    """Exercise installed SDK serialization with an in-process HTTP transport."""
    import httpx2
    from google import genai
    original = genai.Client
    requests = []

    async def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert "responseJsonSchema" in body["generationConfig"]
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        return httpx2.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": semantic().model_dump_json()}], "role": "model"}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 10},
        })

    def factory(**kwargs):
        kwargs["http_options"].httpx_async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
        return original(**kwargs)

    monkeypatch.setattr(genai, "Client", factory)
    result = await GeminiClient().generate(prompt=BRIEF, schema=ProjectSemanticAnalysis, operation="gemini_project_understanding")
    assert result.requirements[0].title == "Book appointments"
    assert len(requests) == 1
    assert isolated_config.call_args.kwargs["input_tokens"] == 20

