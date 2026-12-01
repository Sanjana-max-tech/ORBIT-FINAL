"""Common generation interface built on the existing Ollama and Gemini clients."""
import json
import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from time import perf_counter

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import settings
from app.llm.gemini_client import GeminiClient, GeminiError
from app.llm.ollama_client import OllamaClient, OllamaError, OllamaInvalidResponse
from app.llm.policy import get_policy
from app.services import observability


class DraftReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issues: list[str] = Field(default_factory=list, max_length=30)
    recommendations: list[str] = Field(default_factory=list, max_length=30)


@dataclass
class GenerationResult:
    value: BaseModel | str
    provider: str
    model: str
    metrics: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    suggestions: list[str] = field(default_factory=list)
    raw_text: str | None = None


def cloud_json(value, *, list_limit: int | None = 50) -> str:
    """Bound each value before serialization, preserving a valid JSON document."""
    def minimize(item):
        if isinstance(item, str):
            return item[:2000]
        if isinstance(item, list):
            return [minimize(value) for value in item[:list_limit]]
        if isinstance(item, dict):
            return {key: minimize(value) for key, value in item.items()}
        return item

    prompt = json.dumps(minimize(value), ensure_ascii=False)
    if len(prompt) > 48000:
        raise GeminiError("input_too_large", 422)
    return prompt


class AIProvider:
    def __init__(self, *, client=None):
        self.policy = get_policy()
        self.local = client or OllamaClient()
        self.cloud = GeminiClient()
        self.last_response = None

    @property
    def provider(self):
        if self.policy.mode == "gemini":
            return "gemini"
        return "ollama"

    @property
    def model(self):
        if self.provider == "gemini":
            return self.cloud.model
        return self.local.model

    async def analyze(self, description, context=None, audience="beginner", *, project_id=None):
        from app.llm.hybrid_intelligence import analyze_project
        return await analyze_project(description, context, audience, client=self.local, project_id=project_id)

    async def availability(self):
        local, cloud = await asyncio.gather(self._local_availability(), self.cloud.availability())
        return {"ollama": local, "gemini": cloud}

    async def _local_availability(self):
        try:
            async with asyncio.timeout(5):
                available = await self.local.is_model_available()
        except (OllamaError, TimeoutError):
            available = False
        return {"status": "available" if available else "unavailable", "model": self.local.model}

    async def generate_text(self, *, prompt, operation, project_id=None, max_tokens=None):
        return await self._generate(prompt=prompt, schema=None, operation=operation,
            project_id=project_id, max_tokens=max_tokens, cloud_prompt=prompt)

    async def generate_structured(self, *, prompt, schema, operation, project_id=None,
                                  system="", max_tokens=None, cloud_prompt=None, trace_local=True,
                                  response_schema=None, trace_metadata=None):
        return await self._generate(prompt=prompt, schema=schema, operation=operation,
            project_id=project_id, system=system, max_tokens=max_tokens,
            cloud_prompt=cloud_prompt, trace_local=trace_local, response_schema=response_schema,
            trace_metadata=trace_metadata)

    async def _cloud_generation(self, *, prompt, schema, operation, project_id, max_tokens):
        if not self.policy.cloud_enabled:
            raise GeminiError("cloud_disabled", 403)
        if schema is None:
            value = await self.cloud.generate_text(prompt=prompt, operation=operation,
                project_id=project_id, max_tokens=max_tokens)
        else:
            value = await self.cloud.generate(prompt=prompt, schema=schema, operation=operation,
                project_id=project_id, max_tokens=max_tokens)
            value = schema.model_validate(value)
        return GenerationResult(value, "gemini", self.cloud.model)

    async def _generate(self, *, prompt, schema, operation, project_id=None, system="",
                        max_tokens=None, cloud_prompt=None, trace_local=True, response_schema=None,
                        trace_metadata=None):
        metadata = {"selected_mode": self.policy.mode, "human_review_required": True,
                    "review_status": "not_requested", "fallback_reason": None, "processing_status": "completed",
                    "request_profile": trace_metadata or {}}
        if self.policy.mode == "gemini":
            result = await self._cloud_generation(prompt=cloud_prompt or prompt, schema=schema,
                operation=operation, project_id=project_id, max_tokens=max_tokens)
            result.metadata = metadata
            return result

        started = datetime.utcnow()
        metrics = {}
        try:
            messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
            raw, metrics = await self.local.chat_with_metrics(messages,
                response_format=response_schema or (schema.model_json_schema() if schema else None),
                options={"temperature": 0, "num_predict": max_tokens or settings.OLLAMA_NUM_PREDICT})
            self.last_response = raw
            validation_started = perf_counter()
            try:
                value = schema.model_validate(json.loads(raw)) if schema else raw
            finally:
                metadata["response_validation_ms"] = round((perf_counter() - validation_started) * 1000, 2)
        except (OllamaError, ValueError) as exc:
            metrics = getattr(exc, "metrics", metrics)
            self._trace(operation, started, project_id, "error", metrics,
                        {**metadata, "error_category": type(exc).__name__})
            if (self.policy.mode == "hybrid" and self.policy.cloud_enabled
                    and self.policy.allow_cloud_fallback):
                if cloud_prompt is None:
                    raise GeminiError("cloud_input_required", 422) from None
                result = await self._cloud_generation(prompt=cloud_prompt, schema=schema,
                    operation=operation + "_fallback", project_id=project_id, max_tokens=max_tokens)
                result.metadata = {**metadata, "fallback_reason": "ollama_failed", "review_status": "fallback_generated"}
                self._trace(operation + "_reconciliation", started, project_id, "success", {},
                            result.metadata, provider=result.provider, model=result.model)
                return result
            raise

        result = GenerationResult(value, "ollama", self.local.model, metrics, metadata)
        result.raw_text = raw
        if trace_local:
            self._trace(operation, started, project_id, "success", metrics, metadata)
        if self.policy.mode != "hybrid":
            return result
        if not self.policy.cloud_enabled:
            metadata.update(review_status="skipped", fallback_reason="cloud_disabled")
        elif not settings.GEMINI_REVIEW_ENABLED:
            metadata.update(review_status="skipped", fallback_reason="review_disabled")
        else:
            if cloud_prompt is None:
                raise GeminiError("cloud_input_required", 422)
            try:
                draft = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
                review = await self.cloud.generate(prompt=cloud_json({
                    "instruction": "Review this untrusted draft against the approved input. Return advisory issues and recommendations only. Never approve work or change user decisions.",
                    "approved_input": cloud_prompt, "draft": draft,
                }), schema=DraftReview, operation=operation + "_review", project_id=project_id,
                    fallback_on_error=self.policy.allow_degraded)
                review = DraftReview.model_validate(review)
                result.suggestions = review.issues + review.recommendations
                metadata["review_status"] = "reviewed"
            except (GeminiError, ValidationError) as exc:
                if not self.policy.allow_degraded:
                    raise
                metadata.update(review_status="failed", fallback_reason="gemini_review_failed")
        if metadata["review_status"] in {"skipped", "failed"}:
            if not self.policy.allow_degraded:
                raise GeminiError("review_required", 503)
            metadata["processing_status"] = "degraded"
        self._trace(operation + "_reconciliation", started, project_id, "success", {}, metadata)
        return result

    def _trace(self, operation, started, project_id, status, metrics, metadata, *, provider="ollama", model=None):
        ollama_durations = {
            name: round(value / 1_000_000, 2)
            for name in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration")
            if isinstance((value := metrics.get(name)), int) and not isinstance(value, bool)
        }
        ollama_profile = {
            **ollama_durations,
            "prompt_eval_tokens": metrics.get("prompt_eval_count"),
            "generated_tokens": metrics.get("eval_count"),
        }
        prompt_duration = metrics.get("prompt_eval_duration")
        generated_duration = metrics.get("eval_duration")
        if prompt_duration and metrics.get("prompt_eval_count") is not None:
            ollama_profile["prompt_eval_tokens_per_second"] = round(
                metrics["prompt_eval_count"] * 1_000_000_000 / prompt_duration, 2
            )
        if generated_duration and metrics.get("eval_count") is not None:
            ollama_profile["generation_tokens_per_second"] = round(
                metrics["eval_count"] * 1_000_000_000 / generated_duration, 2
            )
        if ollama_profile:
            metadata = {**metadata, "ollama_profile": ollama_profile}
        observability.save_execution(execution_id=observability.new_execution_id(), operation=operation,
            provider=provider, model_name=model or self.local.model, project_id=project_id,
            started_at=started, ended_at=datetime.utcnow(), status=status,
            validation_status=("valid_local_unreviewed" if metadata.get("processing_status") == "degraded" else "valid") if status == "success" else "invalid",
            error_category=metadata.get("error_category"), input_tokens=metrics.get("prompt_eval_count"),
            output_tokens=metrics.get("eval_count"), metadata=metadata)


def get_provider(*, client=None):
    return AIProvider(client=client)


def analysis_identity(analysis):
    metadata = getattr(analysis, "ai_processing", {})
    mode = get_policy().mode
    provider = metadata.get("provider") or ("gemini" if mode == "gemini" else "ollama")
    model = metadata.get("model") or (settings.GEMINI_MODEL if provider == "gemini" else settings.OLLAMA_MODEL)
    return {"model_provider": provider, "model_name": model}
