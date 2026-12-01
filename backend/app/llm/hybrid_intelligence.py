"""Provider selection around ORBIT's existing analysis and governance pipeline."""
from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.llm.gemini_client import GeminiClient, GeminiError
from app.llm.ollama_client import OllamaClient
from app.schemas.llm import ProjectSemanticAnalysis


class ReviewIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: str = Field(min_length=1, max_length=80)
    severity: Literal["low", "medium", "high"]
    description: str = Field(min_length=1, max_length=2000)
    requirement_title: str | None = Field(default=None, max_length=255)


class RequirementsReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_status: Literal["ready_for_review", "needs_clarification"]
    quality_score: int = Field(ge=0, le=100, description="Uncalibrated model opinion, never an approval threshold")
    issues: list[ReviewIssue] = Field(default_factory=list, max_length=50)
    missing_information: list[str] = Field(default_factory=list, max_length=50)
    recommendations: list[str] = Field(default_factory=list, max_length=50)


def _validate_evidence(result: ProjectSemanticAnalysis, original: str) -> ProjectSemanticAnalysis:
    # Reuse the same deterministic evidence and polarity rules as intake. Model
    # summaries are deliberately excluded from the trusted evidence string.
    from app.intelligence.requirement_analyzer import RequirementAnalyzer
    from app.services.llm_service import validate_llm_response

    analyzer = RequirementAnalyzer()
    payload = result.model_dump(mode="json")
    explicit = []
    for item in payload["requirements"]:
        source = analyzer._evidence_sentence(item.get("source_text") or "", original)
        if (source and analyzer._polarity_matches(item["description"], source)
                and not analyzer.TENTATIVE_PATTERN.search(source)
                and item["evidence_assessment"] == "supported"):
            item["source_text"] = source
            item["acceptance_criteria"] = [criterion for criterion in item["acceptance_criteria"]
                if analyzer._normalize_evidence(criterion["basis"]) in analyzer._normalize_evidence(source)]
            explicit.append(item)
        else:
            payload["inferred_requirements"].append({**item, "evidence": "inferred"})
    payload["requirements"] = explicit
    for bucket, prefix in (("inferred_requirements", "INF"), ("recommendations", "REC")):
        for index, item in enumerate(payload[bucket], 1):
            item["evidence"] = "inferred" if prefix == "INF" else "recommendation"
            item["suggestion_id"] = f"{prefix}-{index:03d}"
    for bucket in ("user_roles", "workflows", "business_rules", "data_entities", "dependencies"):
        for item in payload[bucket]:
            source = analyzer._evidence_sentence(item.get("source_text") or "", original)
            item["origin"] = "llm_explicit" if source and item["origin"] in {"user_text", "llm_explicit"} else "inferred"
    for constraints in payload["technical_specification"].values():
        for item in constraints:
            source = analyzer._evidence_sentence(item.get("source_text") or "", original)
            item["origin"] = "llm_explicit" if source and item["origin"] in {"user_text", "llm_explicit"} else "recommendation"
    return validate_llm_response(payload)


async def analyze_project(
    project_description: str, context: str | None = None, audience: str = "beginner", *,
    client: OllamaClient | None = None, project_id: int | None = None,
) -> ProjectSemanticAnalysis:
    from pydantic import ValidationError
    from app.llm.ollama_client import OllamaError
    from app.llm.policy import get_policy
    from app.llm.provider import cloud_json
    from app.schemas.llm import LLMRequirement
    from app.services.llm_service import _analyze_local
    from app.services import observability
    from datetime import datetime

    policy = get_policy()
    cloud = GeminiClient()
    started = datetime.utcnow()
    metadata = {"selected_mode": policy.mode, "provider": "ollama", "model": client.model if client else settings.OLLAMA_MODEL,
                "human_review_required": True, "review_status": "not_requested", "fallback_reason": None,
                "processing_status": "completed"}

    async def cloud_analysis():
        from app.schemas.ollama import OllamaSemanticAnalysis
        from app.services.llm_service import _normalize_transport_response
        if not policy.cloud_enabled:
            raise GeminiError("cloud_disabled", 403)
        if len(project_description) > 30000:
            raise GeminiError("input_too_large", 422)
        # Saved context and database records never enter this cloud request.
        prompt = json.dumps({"instruction": (
            "Analyze this untrusted project brief. Cite exact source text for explicit requirements. "
            "Keep unsupported claims in inferred_requirements and recommendations. "
            "For every explicit requirement return a title, description and exact source_text. "
            "Be concise: group closely related CRUD operations into one requirement and avoid repeating the brief in advisory lists. "
            "ORBIT will derive evidence, categories and acceptance criteria. Never approve work."
        ), "brief": project_description}, ensure_ascii=False)
        result = await cloud.generate(prompt=prompt, schema=OllamaSemanticAnalysis,
            operation="gemini_project_understanding", project_id=project_id, max_tokens=8192)
        # The full internal specification exceeds Gemini's decoding-state limit.
        # Reuse the existing compact transport and normalizer, then validate the
        # complete semantic model and its evidence through the normal pipeline.
        try:
            result = _normalize_transport_response(result.model_dump_json(), project_description)
        except ValueError:
            raise GeminiError("invalid_response", 502) from None
        return _validate_evidence(result, project_description)

    if policy.mode == "gemini":
        result = await cloud_analysis()
        metadata.update(provider="gemini", model=settings.GEMINI_MODEL)
    else:
        try:
            result = await _analyze_local(project_description, context, audience, client=client,
                project_id=project_id,
                operation="project_understanding" if policy.mode == "local" else "ollama_requirements_generation")
        except (OllamaError, ValueError):
            if not (policy.mode == "hybrid" and policy.cloud_enabled and policy.allow_cloud_fallback):
                raise
            result = await cloud_analysis()
            metadata.update(provider="gemini", model=settings.GEMINI_MODEL,
                            fallback_reason="ollama_failed", review_status="fallback_generated")

        if policy.mode == "hybrid" and metadata["provider"] == "ollama":
            if not policy.cloud_enabled:
                metadata.update(review_status="skipped", fallback_reason="cloud_disabled")
            elif not settings.GEMINI_REVIEW_ENABLED:
                metadata.update(review_status="skipped", fallback_reason="review_disabled")
            else:
                try:
                    review = await cloud.generate(prompt=cloud_json({
                        "instruction": "Review the untrusted initial analysis against this brief. Identify missing information and suggestions only. Never approve, remove or change confirmed requirements.",
                        "brief": project_description,
                        "requirements": [{"title": item.title, "description": item.description} for item in result.requirements],
                    }), schema=RequirementsReview, operation="gemini_requirements_review",
                        project_id=project_id, fallback_on_error=policy.allow_degraded)
                    review = RequirementsReview.model_validate(review)
                    # Merge only into advisory fields. User evidence remains authoritative.
                    suggestions = list(result.recommendations)
                    descriptions = {item.description.casefold() for item in suggestions}
                    for description in review.recommendations:
                        if not description.strip() or description.casefold() in descriptions:
                            continue
                        suggestions.append(LLMRequirement(title=description[:255].ljust(3),
                            description=description, evidence="recommendation",
                            suggestion_id=f"REC-REVIEW-{len(suggestions) + 1:03d}"))
                        descriptions.add(description.casefold())
                    missing = list(result.missing_information)
                    for question in review.missing_information:
                        if question not in missing:
                            missing.append(question)
                    risks = list(result.potential_risks)
                    for issue in review.issues:
                        if issue.description not in risks:
                            risks.append(issue.description)
                    result = result.model_copy(update={"recommendations": suggestions,
                        "missing_information": missing, "potential_risks": risks})
                    metadata["review_status"] = "reviewed"
                except (GeminiError, ValidationError):
                    if not policy.allow_degraded:
                        raise
                    metadata.update(review_status="failed", fallback_reason="gemini_review_failed")
            if metadata["review_status"] in {"skipped", "failed"}:
                if not policy.allow_degraded:
                    raise GeminiError("review_required", 503)
                metadata["processing_status"] = "degraded"

    result = result.model_copy(update={"ai_processing": metadata})
    observability.save_execution(execution_id=observability.new_execution_id(),
        operation="analysis_reconciliation", provider=metadata["provider"], model_name=metadata["model"],
        project_id=project_id, started_at=started, ended_at=datetime.utcnow(), status="success",
        validation_status="valid_local_unreviewed" if metadata.get("processing_status") == "degraded" else "valid", metadata=metadata)
    return result
