"""Provider routing, cloud controls and persistence with no external inference."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.database.session import Base, get_db
from app.llm.gemini_client import GeminiClient, GeminiError
from app.llm.hybrid_intelligence import RequirementsReview
from app.llm.ollama_client import OllamaClient, OllamaUnavailable, OllamaRequestTimeout
from app.llm.policy import AIPolicy, current_policy, get_policy, policy_scope
from app.llm.provider import DraftReview, cloud_json, get_provider
from app.main import app
from app.models import AIConfiguration, AIExecutionTrace
from app.services import observability


class Answer(BaseModel):
    answer: int


@pytest.fixture
def isolated(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def foreign_keys(connection, record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "local")
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", False)
    monkeypatch.setattr(settings, "ORBIT_AI_ALLOW_CLOUD_FALLBACK", False)
    monkeypatch.setattr(settings, "ORBIT_AI_ALLOW_DEGRADED", True)
    monkeypatch.setattr(settings, "GEMINI_REVIEW_ENABLED", True)
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        "admin": {"actor_id": "test-admin", "projects": {"*": ["admin"]}},
        "reader": {"actor_id": "reader", "projects": {"*": ["reader"]}},
        "project-admin": {"actor_id": "scoped", "projects": {"1": ["admin"]}},
    }))
    monkeypatch.setattr(observability, "SessionLocal", factory)
    monkeypatch.setattr("app.database.session.SessionLocal", factory)

    def database():
        with factory() as db:
            yield db

    overrides = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = database
    try:
        yield factory
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(overrides)
        engine.dispose()


def local_answer(answer=42):
    return SimpleNamespace(model="test-local", chat_with_metrics=AsyncMock(
        return_value=(json.dumps({"answer": answer}), {"prompt_eval_count": 3, "eval_count": 2})))


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["local", "gemini", "hybrid"])
async def test_common_interface_selects_provider_and_validates(mode, isolated, monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", mode)
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    calls = []
    local = local_answer()

    async def cloud(**kwargs):
        calls.append(kwargs["operation"])
        if kwargs["schema"] is DraftReview:
            assert local.chat_with_metrics.await_count == 1
            return DraftReview(recommendations=["Review the design"])
        return Answer(answer=7)

    monkeypatch.setattr(GeminiClient, "generate", staticmethod(cloud))
    result = await get_provider(client=local).generate_structured(prompt="private saved context",
        cloud_prompt="approved minimized input", schema=Answer, operation="test_generation")
    assert isinstance(result.value, Answer)
    assert result.metadata["human_review_required"]
    assert result.provider == ("gemini" if mode == "gemini" else "ollama")
    assert local.chat_with_metrics.await_count == (0 if mode == "gemini" else 1)
    if mode == "hybrid":
        assert result.suggestions == ["Review the design"]
        assert result.metadata["review_status"] == "reviewed"
    if mode == "local":
        assert calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", ["invalid json", '{"answer":"bad"}', "[]"])
async def test_common_local_rejects_malformed_results(raw, isolated):
    client = local_answer()
    client.chat_with_metrics.return_value = (raw, {})
    with pytest.raises(ValueError):
        await get_provider(client=client).generate_structured(prompt="test", schema=Answer, operation="invalid")
    with isolated() as db:
        assert db.query(AIExecutionTrace).one().response_status == "error"


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [OllamaUnavailable("down"), OllamaRequestTimeout("slow")])
async def test_common_local_transport_failures(error, isolated):
    client = local_answer()
    client.chat_with_metrics.side_effect = error
    with pytest.raises(type(error)):
        await get_provider(client=client).generate_structured(prompt="test", schema=Answer, operation="failure")


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled,fallback", [(False, False), (False, True), (True, False), (True, True)])
async def test_fallback_requires_both_permission_and_policy(enabled, fallback, isolated, monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", enabled)
    monkeypatch.setattr(settings, "ORBIT_AI_ALLOW_CLOUD_FALLBACK", fallback)
    local = local_answer()
    local.chat_with_metrics.side_effect = OllamaUnavailable("down")
    cloud = AsyncMock(return_value=Answer(answer=7))
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    if enabled and fallback:
        result = await get_provider(client=local).generate_structured(prompt="saved context",
            cloud_prompt="approved facts", schema=Answer, operation="fallback")
        assert result.provider == "gemini" and result.metadata["fallback_reason"] == "ollama_failed"
        assert cloud.call_args.kwargs["prompt"] == "approved facts"
        assert cloud.await_count == 1
    else:
        with pytest.raises(OllamaUnavailable):
            await get_provider(client=local).generate_structured(prompt="private", cloud_prompt="facts",
                schema=Answer, operation="fallback")
        cloud.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("allow_degraded", [False, True])
async def test_failed_review_has_explicit_degraded_state(allow_degraded, isolated, monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "hybrid")
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "ORBIT_AI_ALLOW_DEGRADED", allow_degraded)
    monkeypatch.setattr(GeminiClient, "generate", AsyncMock(side_effect=GeminiError("rate_limit")))
    work = get_provider(client=local_answer()).generate_structured(prompt="local", cloud_prompt="facts",
        schema=Answer, operation="review")
    if allow_degraded:
        result = await work
        assert result.value.answer == 42
        assert result.metadata["review_status"] == "failed"
        assert result.metadata["processing_status"] == "degraded"
    else:
        with pytest.raises(GeminiError):
            await work


@pytest.mark.asyncio
async def test_disabled_cloud_cannot_be_bypassed_by_mode_or_mock(isolated, monkeypatch):
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "gemini")
    cloud = AsyncMock(return_value=Answer(answer=7))
    monkeypatch.setattr(GeminiClient, "generate", cloud)
    with pytest.raises(GeminiError, match="cloud_disabled"):
        await get_provider().generate_structured(prompt="private", schema=Answer, operation="blocked")
    cloud.assert_not_called()


@pytest.mark.asyncio
async def test_text_interface_local_and_cloud(isolated, monkeypatch):
    local = local_answer()
    local.chat_with_metrics.return_value = ("plain text", {})
    assert (await get_provider(client=local).generate_text(prompt="hello", operation="text")).value == "plain text"
    monkeypatch.setattr(settings, "ORBIT_LLM_MODE", "gemini")
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(GeminiClient, "generate_text", AsyncMock(return_value="cloud text"))
    assert (await get_provider().generate_text(prompt="hello", operation="text")).value == "cloud text"


@pytest.mark.asyncio
async def test_settings_admin_consent_revision_and_secret_boundary(isolated, monkeypatch):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as api:
        payload = {"mode": "hybrid", "revision": 0, "cloud_enabled": True}
        assert (await api.put("/api/v1/ai/settings", json=payload)).status_code == 401
        for key in ("reader", "project-admin"):
            denied = await api.put("/api/v1/ai/settings", json=payload, headers={"x-orbit-api-key": key})
            assert denied.status_code == 403
        headers = {"x-orbit-api-key": "admin"}
        assert (await api.put("/api/v1/ai/settings", json=payload, headers=headers)).status_code == 422
        payload["cloud_consent"] = True
        saved = await api.put("/api/v1/ai/settings", json=payload, headers=headers)
        assert saved.status_code == 200, saved.text
        assert saved.json()["revision"] == 1 and saved.json()["cloud_enabled"]
        assert "api_key" not in saved.text.lower() and "DB_PASSWORD" not in saved.text
        assert (await api.put("/api/v1/ai/settings", json=payload, headers=headers)).status_code == 409
        read = await api.get("/api/v1/ai/settings", headers={"x-orbit-api-key": "reader"})
        assert read.json()["mode"] == "hybrid" and read.json()["can_manage"] is False
        monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", False)
        assert (await api.put("/api/v1/ai/settings", json=payload)).status_code == 401
    with isolated() as db:
        assert db.query(AIConfiguration).count() == 1


@pytest.mark.asyncio
async def test_worker_reads_persisted_policy_and_resets_context(isolated, monkeypatch):
    from app.worker import _run_existing_analysis
    with isolated() as db:
        db.add(AIConfiguration(id=1, mode="hybrid", cloud_enabled=True, allow_cloud_fallback=True,
            allow_degraded=False, revision=1, updated_by="fixture"))
        db.commit()

        async def analysis(*args):
            assert get_policy().mode == "hybrid" and get_policy().cloud_enabled
            return {"done": True}

        monkeypatch.setattr("app.api.routes.analyses.analyze_project_endpoint", analysis)
        assert await _run_existing_analysis(1, {}, db) == {"done": True}
        assert get_policy().mode == "local" and get_policy().cloud_enabled is False


@pytest.mark.asyncio
async def test_provider_availability_never_generates_or_downloads(isolated, monkeypatch):
    monkeypatch.setattr(OllamaClient, "is_model_available", AsyncMock(return_value=True))
    monkeypatch.setattr(GeminiClient, "generate", AsyncMock(side_effect=AssertionError("Inference attempted")))
    statuses = await get_provider().availability()
    assert statuses["ollama"]["status"] == "available"
    assert statuses["gemini"]["status"] == "disabled_by_policy"
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    assert (await get_provider().availability())["gemini"]["status"] == "not_configured"


@pytest.mark.asyncio
async def test_gemini_availability_runs_while_ollama_is_unreachable(monkeypatch):
    cloud_started = asyncio.Event()

    async def unavailable_local(self):
        await cloud_started.wait()
        raise OllamaUnavailable("Ollama is unavailable")

    async def available_cloud(self):
        cloud_started.set()
        return {"status": "available", "model": self.model}

    monkeypatch.setattr(OllamaClient, "is_model_available", unavailable_local)
    monkeypatch.setattr(GeminiClient, "availability", available_cloud)
    statuses = await asyncio.wait_for(get_provider().availability(), timeout=2)
    assert statuses["ollama"]["status"] == "unavailable"
    assert statuses["gemini"]["status"] == "available"


def test_cloud_payload_is_bounded_valid_json():
    payload = json.loads(cloud_json({"requirements": [{"description": "x" * 3000}]}))
    assert len(payload["requirements"][0]["description"]) == 2000
    with pytest.raises(GeminiError, match="input_too_large"):
        cloud_json({"items": ["x" * 2000] * 50})


def test_new_migration_constraints_and_preservation():
    import importlib.util
    from pathlib import Path
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy.exc import IntegrityError

    path = Path(__file__).parents[1] / "migrations/versions/0014_ai_configuration.py"
    spec = importlib.util.spec_from_file_location("ai_settings_migration", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE existing_records (id INTEGER PRIMARY KEY)"))
        connection.execute(text("INSERT INTO existing_records VALUES (7)"))
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
        constraints = inspect(connection).get_check_constraints("ai_configuration")
        assert {item["name"] for item in constraints} == {"ck_ai_configuration_singleton", "ck_ai_configuration_mode"}
        with pytest.raises(IntegrityError):
            connection.execute(text("INSERT INTO ai_configuration (id, mode, cloud_enabled, allow_cloud_fallback, allow_degraded, revision, updated_by) VALUES (2, 'local', 0, 0, 1, 1, 'fixture')"))
        assert connection.execute(text("SELECT id FROM existing_records")).scalar_one() == 7
    engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["architecture", "planning", "text"])
async def test_installed_sdk_serializes_every_connected_schema(kind, isolated, monkeypatch):
    import httpx2
    from google import genai
    from pydantic import SecretStr
    from app.schemas.architecture import ArchitectureDocument
    from app.schemas.agent_planning import LLMPlanningBrief
    from test_architecture_engine import valid_architecture

    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("sdk-test-key"))
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 0)
    if kind == "architecture":
        schema = ArchitectureDocument
        response_text = valid_architecture().model_dump_json()
    elif kind == "planning":
        schema = LLMPlanningBrief
        response_text = LLMPlanningBrief(summary="Plan the approved feature", work_items=[{
            "title": "Build feature", "rationale": "Implement the confirmed requirement",
        }]).model_dump_json()
    else:
        schema = None
        response_text = "A plain text answer"
    requests = []

    async def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert payload["generationConfig"]["maxOutputTokens"] == 256
        assert payload["generationConfig"]["responseMimeType"] == ("application/json" if schema else "text/plain")
        return httpx2.Response(200, json={"candidates": [{"content": {
            "role": "model", "parts": [{"text": response_text}]}, "finishReason": "STOP"}]})

    original = genai.Client

    def client(**kwargs):
        kwargs["http_options"].httpx_async_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
        return original(**kwargs)

    monkeypatch.setattr(genai, "Client", client)
    result = await GeminiClient().generate(prompt="Approved facts", schema=schema,
        operation="sdk_schema_test", max_tokens=256)
    assert len(requests) == 1
    if schema:
        assert isinstance(result, schema)
    else:
        assert result == response_text


@pytest.mark.asyncio
async def test_invalid_api_key_http_400_is_sanitized_and_never_retried(isolated, monkeypatch):
    from google.genai.errors import ClientError
    from pydantic import SecretStr
    from test_hybrid_intelligence import sdk_fake

    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("private-key"))
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 3)
    failure = ClientError(400, {"error": {"message": "private-key invalid",
        "details": [{"reason": "API_KEY_INVALID"}]}})
    requests, owners = sdk_fake(monkeypatch, [failure])
    with pytest.raises(GeminiError) as caught:
        await GeminiClient().generate(prompt="private brief", schema=Answer, operation="key_test")
    assert caught.value.category == "authentication" and not caught.value.retryable
    assert len(requests) == 1 and owners[0].aio.closed
    with isolated() as db:
        trace = db.query(AIExecutionTrace).one()
        assert trace.error_category == "authentication"
        assert "private-key" not in str(trace.metadata_json) + str(trace.error_message)
        assert "private brief" not in str(trace.metadata_json)


@pytest.mark.asyncio
async def test_gemini_availability_only_reads_model_metadata(isolated, monkeypatch):
    from google import genai
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("availability-test"))
    get = AsyncMock(return_value=SimpleNamespace(name=settings.GEMINI_MODEL))
    client = AsyncMock()
    client.__aenter__.return_value = SimpleNamespace(models=SimpleNamespace(get=get))
    owner = SimpleNamespace(aio=client, close=Mock())
    monkeypatch.setattr(genai, "Client", Mock(return_value=owner))
    assert (await GeminiClient().availability())["status"] == "available"
    get.assert_awaited_once_with(model=settings.GEMINI_MODEL)
    owner.close.assert_called_once()


@pytest.mark.asyncio
async def test_concurrent_operations_keep_policy_snapshots_independent(isolated, monkeypatch):
    cloud = AsyncMock(return_value=Answer(answer=7))
    monkeypatch.setattr(GeminiClient, "generate", cloud)

    async def work(mode):
        token = current_policy.set(AIPolicy(mode, mode == "gemini", False, True))
        try:
            await asyncio.sleep(0)
            result = await get_provider(client=local_answer()).generate_structured(
                prompt="test", schema=Answer, operation="concurrent")
            assert result.metadata["selected_mode"] == mode
            return result.provider
        finally:
            current_policy.reset(token)

    assert await asyncio.gather(work("local"), work("gemini")) == ["ollama", "gemini"]
    assert current_policy.get() is None


@pytest.mark.asyncio
async def test_reduced_gemini_schema_preserves_named_fields_and_full_validation(isolated, monkeypatch):
    from pydantic import Field, SecretStr
    from app.llm.gemini_client import gemini_response_schema
    from test_hybrid_intelligence import sdk_fake

    class BoundedAnswer(BaseModel):
        title: str = Field(max_length=8)
        score: int = Field(ge=0, le=100)

    original = BoundedAnswer.model_json_schema()
    wire = gemini_response_schema(BoundedAnswer)
    assert "title" in wire["properties"] and "title" in wire["required"]
    assert "maxLength" not in wire["properties"]["title"]
    assert "maximum" not in wire["properties"]["score"]
    assert original["properties"]["title"]["maxLength"] == 8
    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("schema-test"))
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 0)
    sdk_fake(monkeypatch, ['{"title":"a title that is too long","score":101}'])
    with pytest.raises(GeminiError, match="invalid_response"):
        await GeminiClient().generate(prompt="Test bounds", schema=BoundedAnswer, operation="schema_bounds")


@pytest.mark.asyncio
async def test_truncated_output_keeps_usage_and_does_not_repeat_same_budget(isolated, monkeypatch):
    from google import genai
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "ORBIT_CLOUD_AI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("truncation-test"))
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 2)
    response = SimpleNamespace(text='{"answer":',
        usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=20),
        candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")])
    generate = AsyncMock(return_value=response)
    client = AsyncMock()
    client.__aenter__.return_value = SimpleNamespace(models=SimpleNamespace(generate_content=generate))
    monkeypatch.setattr(genai, "Client", Mock(return_value=SimpleNamespace(aio=client, close=Mock())))
    with pytest.raises(GeminiError, match="output_truncated"):
        await GeminiClient().generate(prompt="Test", schema=Answer, operation="truncated_test")
    generate.assert_awaited_once()
    with isolated() as db:
        trace = db.query(AIExecutionTrace).one()
        assert trace.input_tokens == 10 and trace.output_tokens == 20
        assert trace.metadata_json["finish_reason"] == "MAX_TOKENS"
