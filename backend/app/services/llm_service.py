import json
import re
import time
import asyncio
from datetime import datetime
from typing import Any

from pydantic import ValidationError

from app.core.config import settings
from app.llm.ollama_client import OllamaClient
from app.llm.ollama_client import (
    OllamaInvalidResponse,
    OllamaRequestTimeout,
    OllamaResourceError,
    OllamaUnavailable,
)
from app.llm.prompts import ORBIT_STRUCTURED_SYSTEM_PROMPT, project_analysis_prompt
from app.schemas.ollama import OllamaSemanticAnalysis
from app.schemas.llm import ProjectSemanticAnalysis


def validate_llm_response(response: str | dict[str, Any]) -> ProjectSemanticAnalysis:
    try:
        data = json.loads(response) if isinstance(response, str) else response
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")

        # Recommendations cannot silently become confirmed requirements.
        requirements = data.get("requirements", [])
        inferred_requirements = list(data.get("inferred_requirements", []))
        recommendations = list(data.get("recommendations", []))
        if not all(isinstance(items, list) for items in (requirements, inferred_requirements, recommendations)):
            raise ValueError("Requirement lists must be arrays")
        confirmed = []
        for item in requirements:
            if not isinstance(item, dict):
                raise ValueError("Requirements must be objects")
            evidence = item.get("evidence")
            if evidence == "inferred":
                inferred_requirements.append({**item, "evidence": "inferred"})
            elif evidence in ("recommendation", "inferred_recommendation"):
                recommendations.append({**item, "evidence": "recommendation"})
            else:
                confirmed.append(item)
        confirmed = [item for item in confirmed
                     if len(str(item.get("title") or "").strip()) >= 3
                     and str(item.get("description") or "").strip()]
        normalized_inferred = []
        for item in inferred_requirements:
            if not isinstance(item, dict):
                raise ValueError("Inferred requirements must be objects")
            if (len(str(item.get("title") or "").strip()) >= 3
                    and str(item.get("description") or "").strip()):
                normalized_inferred.append({**item, "evidence": "inferred"})
        normalized_recommendations = []
        for item in recommendations:
            if not isinstance(item, dict):
                raise ValueError("Recommendations must be objects")
            if (len(str(item.get("title") or "").strip()) >= 3
                    and str(item.get("description") or "").strip()):
                normalized_recommendations.append({**item, "evidence": "recommendation"})
        data = {
            **data,
            "requirements": confirmed,
            "inferred_requirements": normalized_inferred,
            "recommendations": normalized_recommendations,
        }
        return ProjectSemanticAnalysis.model_validate(data)
    except (ValueError, TypeError, KeyError, ValidationError) as exc:
        raise ValueError("LLM analysis did not match the required structured format") from exc


def _normalize_transport_response(
    response: str | dict[str, Any], evidence_text: str = "",
) -> ProjectSemanticAnalysis:
    """Validate a compact Ollama response, then adapt it to ORBIT's full schema."""
    try:
        payload = json.loads(response) if isinstance(response, str) else response
        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object")

        # Smaller local models occasionally emit a scalar or object where the
        # compact contract asks for an array. Normalize only these containers;
        # required item fields and the final ORBIT model remain validated below.
        array_fields = {
            "objectives", "intended_users", "expected_outcomes", "requirements",
            "inferred_requirements", "recommendations", "user_roles", "modules",
            "clarification_questions", "missing_information", "reasons",
            "technical_preferences",
        }
        for field in array_fields:
            value = payload.get(field)
            if value is None:
                payload[field] = []
            elif isinstance(value, dict):
                payload[field] = [value]
            elif isinstance(value, str):
                # Text is safe to preserve for string-list fields. Object-list
                # fields cannot be reconstructed reliably, so let validation
                # report them as absent rather than inventing facts.
                if field in {"objectives", "intended_users", "expected_outcomes", "modules",
                             "clarification_questions", "missing_information", "reasons"}:
                    payload[field] = [value] if value.strip() else []
                else:
                    payload[field] = []
            elif not isinstance(value, list):
                payload[field] = []

        string_list_fields = {
            "objectives", "intended_users", "expected_outcomes", "modules",
            "clarification_questions", "missing_information", "reasons",
        }
        for field in string_list_fields:
            payload[field] = [item.strip() for item in payload[field]
                              if isinstance(item, str) and item.strip()]
        for field in {"requirements", "inferred_requirements", "recommendations", "technical_preferences"}:
            payload[field] = [item for item in payload[field] if isinstance(item, dict)]
        payload["user_roles"] = [item for item in payload["user_roles"]
                                 if isinstance(item, (str, dict))]

        compact = OllamaSemanticAnalysis.model_validate(payload).model_dump(mode="json")
        # These richer fields are intentionally absent from the compact local
        # Ollama transport schema; populate them before adapting into ORBIT's
        # full semantic model.
        for field in ("workflows", "business_rules", "data_entities", "dependencies", "ambiguities", "contradictions"):
            compact.setdefault(field, [])

        categories = {
            "functional", "non_functional", "technical", "infrastructure",
            "security", "business", "unclassified",
        }
        kinds = {"FR", "NFR", "BR", "API", "DATA", "REQ"}
        priorities = {"high", "medium", "low"}
        evidence = {"explicit", "inferred", "recommendation", "inferred_recommendation"}
        explicit_evidence = {"supported", "contradicted", "uncertain"}

        def evidence_sentence(quote: str) -> str | None:
            normalized_quote = " ".join(quote.casefold().split())
            if not normalized_quote:
                return None
            for sentence in re.split(r"(?<=[.!?])\s+|\n+|;+", evidence_text.strip()):
                normalized_sentence = " ".join(sentence.casefold().split())
                if normalized_quote in normalized_sentence:
                    return sentence.strip()
            return None

        def normalize_requirement(item: dict[str, Any], bucket: str) -> dict[str, Any] | None:
            title = str(item.get("title") or "").strip()
            description = str(item.get("description") or "").strip()
            if not description and title:
                description = title
            if not title and description:
                title = description[:120].strip()
            if len(title) < 3 or not description:
                return None
            item["category"] = item.get("category") if item.get("category") in categories else "unclassified"
            source_text = evidence_sentence(str(item.get("source_text") or description))
            if bucket == "requirements":
                item["evidence"] = "explicit" if source_text else "inferred"
                item["evidence_assessment"] = "supported" if source_text else "uncertain"
            else:
                item["evidence"] = "inferred" if bucket == "inferred_requirements" else "recommendation"
            item["source_text"] = source_text
            if item["category"] == "unclassified":
                from app.intelligence.requirement_classifier import classify_requirement
                item["category"] = classify_requirement(description)["category"]
                if item["category"] == "unclassified" and re.search(
                    r"\b(can|must|should|will|shall|allow|enable|support)\b", description, re.IGNORECASE,
                ):
                    item["category"] = "functional"
            kind_for_category = {
                "functional": "FR", "non_functional": "NFR", "security": "NFR",
                "infrastructure": "NFR", "business": "BR",
            }
            item["requirement_kind"] = item.get("requirement_kind") if item.get("requirement_kind") in kinds else kind_for_category.get(item["category"], "REQ")
            item["priority"] = item.get("priority") if item.get("priority") in priorities else None
            confidence = item.get("confidence")
            item["confidence"] = confidence if isinstance(confidence, (int, float)) and 0 <= confidence <= 1 else None
            if bucket == "requirements":
                item["evidence_assessment"] = (
                    item.get("evidence_assessment")
                    if item.get("evidence_assessment") in explicit_evidence else "uncertain"
                )
                item["acceptance_criteria"] = [
                    criterion for criterion in item.get("acceptance_criteria", [])
                    if str(criterion.get("description") or "").strip()
                    and str(criterion.get("basis") or "").strip()
                ]
            return item

        explicit_items = []
        unsupported_explicit_items = []
        for item in compact.get("requirements", []):
            value = normalize_requirement(item, "requirements")
            if value is None:
                continue
            (explicit_items if value["evidence"] == "explicit" else unsupported_explicit_items).append(value)
        compact["requirements"] = explicit_items
        compact["inferred_requirements"] = [
            value for item in [*compact.get("inferred_requirements", []), *unsupported_explicit_items]
            if (value := normalize_requirement(item, "inferred_requirements")) is not None
        ]
        compact["recommendations"] = [
            value for item in compact.get("recommendations", [])
            if (value := normalize_requirement(item, "recommendations")) is not None
        ]
        # Reviewer decisions use suggestion_id to address each model-proposed
        # item through the public specification-review API. The compact local
        # transport intentionally omits IDs, so assign deterministic IDs after
        # filtering while preserving any valid provider-supplied value.
        for field, prefix in (("inferred_requirements", "INF"), ("recommendations", "REC")):
            for index, item in enumerate(compact[field], start=1):
                if not item.get("suggestion_id"):
                    item["suggestion_id"] = f"{prefix}-{index:03d}"

        origin_values = {"user_text", "llm_explicit", "inferred", "confirmed_after_clarification"}
        normalized_roles = []
        for raw_role in compact.get("user_roles", []):
            if isinstance(raw_role, str):
                role = {"name": raw_role.strip(), "description": ""}
            elif isinstance(raw_role, dict):
                role = raw_role
            else:
                continue
            role["source_text"] = evidence_sentence(str(role.get("source_text") or role.get("name") or ""))
            if role.get("origin") not in origin_values:
                role["origin"] = "llm_explicit" if role["source_text"] else "inferred"
            normalized_roles.append(role)
        compact["user_roles"] = normalized_roles
        for item in compact.get("workflows", []):
            item["source_text"] = item.get("source_text") or None
            if item.get("origin") not in origin_values:
                item["origin"] = "inferred"
        compact["user_roles"] = [item for item in compact["user_roles"] if item.get("name", "").strip()]
        compact["workflows"] = [item for item in compact["workflows"] if item.get("name", "").strip()]

        constraint_origins = {"user_text", "llm_explicit", "recommendation", "confirmed_after_clarification"}
        technical_fields = {
            "programming_language", "frontend", "backend", "database", "ai_ml", "apis",
            "integrations", "infrastructure", "deployment", "authentication", "authorization",
            "security_privacy", "performance", "scalability", "reliability", "availability",
            "accessibility", "constraints",
        }
        technical_specification = {field: [] for field in technical_fields}
        for item in compact.pop("technical_preferences", []):
            field = str(item.get("category") or "").strip().casefold()
            description = str(item.get("description") or "").strip()
            if field not in technical_fields or not description:
                continue
            item["description"] = description
            item["source_text"] = item.get("source_text") or None
            if item.get("origin") not in constraint_origins:
                item["origin"] = "recommendation"
            technical_specification[field].append(item)
        compact["technical_specification"] = technical_specification

        for item in compact.get("data_entities", []):
            item["source_text"] = item.get("source_text") or None
            item["data_owner"] = item.get("data_owner") or None
            if item.get("origin") not in origin_values:
                item["origin"] = "inferred"
        compact["data_entities"] = [item for item in compact["data_entities"] if item.get("name", "").strip()]
        dependency_origins = origin_values | {"unknown"}
        for item in compact.get("dependencies", []):
            item["source_text"] = item.get("source_text") or None
            if item.get("origin") not in dependency_origins:
                item["origin"] = "inferred"
        compact["dependencies"] = [
            item for item in compact["dependencies"]
            if item.get("requirement_title", "").strip() and item.get("depends_on_title", "").strip()
        ]
        for field in ("ambiguities", "contradictions"):
            compact[field] = [
                {**item,
                 "clarification_question": item.get("clarification_question") or None,
                 "severity": item.get("severity") if item.get("severity") in {"low", "medium", "high"} else "medium"}
                for item in compact.get(field, []) if item.get("description", "").strip()
            ]
        compact["project_type"] = compact.get("project_type") or None
        compact["problem_statement"] = compact.get("problem_statement") or None
        compact["proposed_solution"] = compact.get("proposed_solution") or None
        compact["objective_clarity"] = "clear" if compact.get("objective_clarity", "").casefold() == "clear" else "unclear"
        return validate_llm_response(compact)
    except (ValueError, TypeError, KeyError, ValidationError) as exc:
        raise ValueError("Ollama response did not match ORBIT's project analysis schema") from exc


async def analyze_project_description(
    project_description: str,
    context: str | None = None,
    audience: str = "beginner",
    *,
    client: OllamaClient | None = None,
    project_id: int | None = None,
) -> ProjectSemanticAnalysis:
    from app.llm.provider import get_provider
    return await get_provider(client=client).analyze(project_description, context, audience, project_id=project_id)


async def _analyze_local(
    project_description: str,
    context: str | None = None,
    audience: str = "beginner",
    *,
    client: OllamaClient | None = None,
    project_id: int | None = None,
    operation: str = "project_understanding",
) -> ProjectSemanticAnalysis:
    ollama = client or OllamaClient()
    from app.services.observability import new_execution_id, save_execution
    execution_id = new_execution_id()
    started = datetime.utcnow()
    tick = time.perf_counter()
    retries = 0
    metrics: dict[str, int] = {}
    generation_token_limit = settings.OLLAMA_ANALYSIS_NUM_PREDICT
    messages = [
        {"role": "system", "content": ORBIT_STRUCTURED_SYSTEM_PROMPT},
        {"role": "user", "content": project_analysis_prompt(project_description, context, audience)},
    ]
    schema = OllamaSemanticAnalysis.model_json_schema()
    schema["required"] = [
        "project_type", "objectives", "problem_statement", "proposed_solution",
        "intended_users", "requirements", "inferred_requirements", "recommendations",
        "user_roles", "modules", "clarification_questions",
    ]
    prompt_chars = sum(len(message["content"]) for message in messages)
    metrics_used_fallback = False
    try:
        for attempt in range(settings.OLLAMA_MAX_RETRIES + 1):
            try:
                # Keep retries at the same measured budget; a correction prompt
                # must not silently consume more local memory or generation time.
                generation_token_limit = settings.OLLAMA_ANALYSIS_NUM_PREDICT
                raw, metrics = await ollama.chat_with_metrics(
                    messages,
                    response_format="json" if metrics_used_fallback else schema,
                    options={
                        "temperature": 0,
                        "num_predict": generation_token_limit,
                        "num_ctx": settings.OLLAMA_ANALYSIS_NUM_CTX,
                    },
                )
                result = _normalize_transport_response(raw, project_description)
                break
            except (OllamaInvalidResponse, ValueError):
                if attempt >= settings.OLLAMA_MAX_RETRIES:
                    raise
                retries += 1
                metrics_used_fallback = True
                messages.append({
                    "role": "user",
                    "content": (
                        "The previous output failed ORBIT validation. Return one corrected compact JSON object. "
                        "Required top-level keys are: " + ", ".join(schema["required"]) + ". "
                        "Return concise values and empty lists or strings where information is absent."
                    ),
                })
                await asyncio.sleep(min(0.5 * (2 ** attempt), 2.0))
            except OllamaRequestTimeout:
                raise
            except OllamaResourceError:
                # A second request cannot fix a model-load/resource failure.
                raise
            except OllamaUnavailable:
                if attempt >= settings.OLLAMA_MAX_RETRIES:
                    raise
                retries += 1
                await asyncio.sleep(min(0.5 * (2 ** attempt), 2.0))
    except Exception as exc:
        ended = datetime.utcnow()
        save_execution(execution_id=execution_id, operation=operation, provider="ollama",
            model_name=ollama.model, started_at=started, ended_at=ended, status="error",
            error_category=type(exc).__name__, error_message="LLM analysis failed", project_id=project_id,
            prompt_template="project_analysis", prompt_version="1", retry_count=retries,
            metadata={"total_duration_ms": round((time.perf_counter() - tick) * 1000),
                      "structured_schema_chars": len(json.dumps(schema)),
                      "prompt_chars": prompt_chars,
                      "context_chars": len(context or ""),
                      "timeout_seconds": ollama.timeout,
                      "generation_token_limit": generation_token_limit,
                      "json_fallback_used": metrics_used_fallback})
        raise
    ended = datetime.utcnow()
    save_execution(execution_id=execution_id, operation=operation, provider="ollama",
        model_name=ollama.model, started_at=started, ended_at=ended, status="success",
        validation_status="valid", project_id=project_id, prompt_template="project_analysis",
        prompt_version="1", retry_count=retries, input_tokens=metrics.get("prompt_eval_count"),
        output_tokens=metrics.get("eval_count"), metadata={
            "total_duration_ms": round((time.perf_counter() - tick) * 1000),
            "load_duration_ms": round(metrics["load_duration"] / 1_000_000) if "load_duration" in metrics else None,
            "response_latency_ms": round(metrics["total_duration"] / 1_000_000) if "total_duration" in metrics else None,
            "prompt_eval_duration_ms": round(metrics["prompt_eval_duration"] / 1_000_000) if "prompt_eval_duration" in metrics else None,
            "eval_duration_ms": round(metrics["eval_duration"] / 1_000_000) if "eval_duration" in metrics else None,
        "structured_schema_chars": len(json.dumps(schema)),
        "prompt_chars": prompt_chars,
        "context_chars": len(context or ""),
        "generation_token_limit": generation_token_limit,
        "json_fallback_used": metrics_used_fallback,
        })
    return result


async def check_llm_connection(*, client: OllamaClient | None = None) -> dict[str, Any]:
    ollama = client or OllamaClient()
    models = await ollama.list_models()
    return {
        "connected": True,
        "configured_model": ollama.model,
        "model_available": ollama.model in models,
        "models": models,
    }


async def get_available_models(*, client: OllamaClient | None = None) -> list[str]:
    return await (client or OllamaClient()).list_models()
