"""Prepare approved architecture evidence; no database or provider calls.

The caller must enforce authorization, approval, provider disclosure policy,
and readiness before sending any payload to a model.
"""

import hashlib
import json
import time

from copy import deepcopy
from typing import Any

from app.schemas.architecture_context import (
    ArchitectureContext,
    ArchitectureContextSource,
    ArchitectureEvidence,
    ArchitectureProfileContext,
    ArchitecturePromptContext,
    ContextBudget,
    ContextDiagnostics,
    ContextFinding,
    ContextProfile,
    ContextReadiness,
    ContextSeverity,
    ContextStatistics,
    DataSensitivity,
    EvidenceType,
)


# ============================================================
# 1. APPROVED CONTEXT FIELDS
# ============================================================

# Retain all known design evidence in every profile until
# dependency-aware selection is implemented.
#
# Profile names identify intent, not truncation.
# Unknown extensions remain in the authoritative context,
# not in AI generation payloads.

PROMPT_FIELDS = frozenset({
    "id",
    "version",
    "intake_version",
    "intelligence_report_version",
    "requirement_fingerprint",
    "project_overview",
    "business_domain",
    "scope",
    "user_roles",
    "requirements",
    "requirement_ids",
    "modules",
    "core_features",
    "workflows",
    "business_rules",
    "non_functional_requirements",
    "constraints",
    "dependencies",
    "data_entities",
    "external_integrations",
    "technology_preferences",
    "technical_specification",
    "technology_justifications",
    "assumptions",
    "risks",
    "risk_mitigations",
    "open_decisions",
    "approved_intelligence",
    "traceability",
})


# ============================================================
# 2. CANONICAL SERIALIZATION
# ============================================================


def serialize_context(value: Any) -> str:
    """Serialize JSON evidence without accepting non-finite numbers."""

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def architecture_context_fingerprint(
    value: dict[str, Any],
) -> str:
    """Generate a deterministic SHA-256 context fingerprint."""

    return hashlib.sha256(
        serialize_context(value).encode("utf-8")
    ).hexdigest()


# ============================================================
# 3. REQUIREMENT CLASSIFICATION
# ============================================================


def classify_requirement(kind: str | None) -> str:
    """Normalize supported requirement classifications."""

    normalized = (
        (kind or "")
        .strip()
        .lower()
        .replace("-", "_")
        .replace(" ", "_")
    )

    if normalized in {
        "fr",
        "functional",
        "functional_requirement",
    }:
        return "functional"

    if normalized in {
        "nfr",
        "nonfunctional",
        "non_functional",
        "non_functional_requirement",
    }:
        return "non_functional"

    return "other"


# ============================================================
# 4. STRUCTURED FINDINGS
# ============================================================


def finding(
    code,
    severity,
    category,
    message,
    recommendation,
    *,
    ids=None,
    path=None,
    blocking=False,
    review=False,
):
    """Create a structured architecture context finding."""

    return ContextFinding(
        code=code,
        severity=severity,
        category=category,
        message=message,
        recommendation=recommendation,
        related_requirement_ids=ids or [],
        field_path=path,
        blocking=blocking,
        review_required=review,
    )


# ============================================================
# 5. ARCHITECTURE CONTEXT ANALYSIS
# ============================================================


def analyze_context(
    data: ArchitecturePromptContext,
) -> list[ContextFinding]:
    """Inspect approved architectural evidence."""

    spec = data.approved_specification

    ids = set(spec.requirement_ids)

    findings = []

    # --------------------------------------------------------
    # Requirement availability
    # --------------------------------------------------------

    if not ids:

        findings.append(
            finding(
                "CTX-REQ-001",
                ContextSeverity.CRITICAL,
                "requirements",
                "No approved requirements are available.",
                "Complete the specification.",
                blocking=True,
            )
        )

    # --------------------------------------------------------
    # Requirement completeness and classification
    # --------------------------------------------------------

    for req in spec.requirements:

        rid = req.requirement_id

        kind = classify_requirement(req.kind)

        if (
            kind == "functional"
            and not any(
                c.strip()
                for c in req.acceptance_criteria
            )
        ):

            findings.append(
                finding(
                    "CTX-REQ-002",
                    ContextSeverity.WARNING,
                    "acceptance_criteria",
                    "Functional requirement lacks usable criteria.",
                    "Review acceptance criteria.",
                    ids=[rid],
                )
            )

        if kind == "other":

            findings.append(
                finding(
                    "CTX-REQ-003",
                    ContextSeverity.WARNING,
                    "classification",
                    "Requirement classification is not recognized.",
                    "Confirm the requirement kind.",
                    ids=[rid],
                )
            )

        # ----------------------------------------------------
        # Requirement dependencies
        # ----------------------------------------------------

        for dep in req.dependencies:

            if not isinstance(dep, str):

                findings.append(
                    finding(
                        "CTX-DEP-003",
                        ContextSeverity.WARNING,
                        "dependency",
                        "Structured dependency has not been resolved.",
                        "Inspect its source format.",
                        ids=[rid],
                    )
                )

                continue

            target = dep.strip()

            if (
                target == rid
                or (
                    target.startswith(("FR-", "NFR-"))
                    and target not in ids
                )
            ):

                findings.append(
                    finding(
                        "CTX-DEP-001",
                        ContextSeverity.ERROR,
                        "dependency",
                        "Self-reference or unresolved "
                        "requirement dependency.",
                        "Review the approved dependency.",
                        ids=[rid],
                        review=True,
                    )
                )

    # --------------------------------------------------------
    # Approved decision traceability
    # --------------------------------------------------------

    for decision in data.approved_project_decisions:

        if any(
            str(ref) not in ids
            for ref in decision.related_requirement_ids
        ):

            findings.append(
                finding(
                    "CTX-DEC-001",
                    ContextSeverity.ERROR,
                    "decision_traceability",
                    f"Decision {decision.decision_id} "
                    "has unresolved references.",
                    "Confirm applicability to the "
                    "current specification.",
                    review=True,
                )
            )

    # --------------------------------------------------------
    # Business context completeness
    # --------------------------------------------------------

    for field in (
        "project_overview",
        "scope",
        "user_roles",
        "constraints",
    ):

        if not getattr(spec, field):

            findings.append(
                finding(
                    "CTX-BUS-001",
                    ContextSeverity.WARNING,
                    "business_context",
                    f"No {field} supplied.",
                    "Confirm whether this information "
                    "is applicable.",
                    path=field,
                )
            )

    # --------------------------------------------------------
    # Quality attribute availability
    # --------------------------------------------------------

    if (
        not spec.non_functional_requirements
        and not any(
            classify_requirement(r.kind) == "non_functional"
            for r in spec.requirements
        )
    ):

        findings.append(
            finding(
                "CTX-QUA-001",
                ContextSeverity.WARNING,
                "quality_attributes",
                "No explicit quality requirements identified.",
                "Review applicable quality attributes.",
            )
        )

    return findings


# ============================================================
# 6. ARCHITECTURE EVIDENCE PROVENANCE
# ============================================================


def extract_architecture_evidence(
    data: ArchitecturePromptContext,
) -> list[ArchitectureEvidence]:
    """Create traceable references to architectural evidence."""

    spec = data.approved_specification

    source = (
        f"specification:{spec.id}"
        f":version:{spec.version}"
    )

    # --------------------------------------------------------
    # Approved requirement evidence
    # --------------------------------------------------------

    evidence = [
        ArchitectureEvidence(
            evidence_id=f"REQ:{r.requirement_id}",
            evidence_type=EvidenceType.APPROVED_REQUIREMENT,
            source_reference=source,
            field_path=f"/requirements/{i}",
            related_requirement_ids=[r.requirement_id],
            sensitivity=DataSensitivity.UNKNOWN,
        )
        for i, r in enumerate(spec.requirements)
    ]

    # --------------------------------------------------------
    # Approved decision evidence
    # --------------------------------------------------------

    evidence.extend(
        ArchitectureEvidence(
            evidence_id=f"DEC:{d.decision_id}",
            evidence_type=EvidenceType.APPROVED_DECISION,
            source_reference=(
                f"project_decision:{d.decision_id}"
            ),
            related_requirement_ids=[
                str(ref)
                for ref in d.related_requirement_ids
            ],
            sensitivity=DataSensitivity.UNKNOWN,
        )
        for d in data.approved_project_decisions
    )

    # --------------------------------------------------------
    # Additional specification evidence
    # --------------------------------------------------------

    for field, kind in (
        (
            "business_rules",
            EvidenceType.BUSINESS_RULE,
        ),
        (
            "constraints",
            EvidenceType.CONSTRAINT,
        ),
        (
            "technology_preferences",
            EvidenceType.USER_PREFERENCE,
        ),
        (
            "assumptions",
            EvidenceType.ASSUMPTION,
        ),
        (
            "approved_intelligence",
            EvidenceType.INTELLIGENCE_REPORT,
        ),
    ):

        if getattr(spec, field):

            evidence.append(
                ArchitectureEvidence(
                    evidence_id=f"SPEC:{field}",
                    evidence_type=kind,
                    source_reference=source,
                    field_path=f"/{field}",
                    sensitivity=DataSensitivity.UNKNOWN,
                )
            )

    return evidence


# ============================================================
# 7. AUTHORITATIVE ARCHITECTURE CONTEXT BUILDER
# ============================================================


def build_architecture_context(
    prompt_context: dict[str, Any],
) -> ArchitectureContext:
    """Build validated architecture context from approved evidence."""

    started = time.perf_counter()

    # Validate raw JSON before Pydantic can coerce
    # unsupported values.

    serialize_context(prompt_context)

    data = ArchitecturePromptContext.model_validate(
        deepcopy(prompt_context)
    )

    spec = data.approved_specification

    # --------------------------------------------------------
    # Source identification
    # --------------------------------------------------------

    source = ArchitectureContextSource(
        specification_id=spec.id,
        specification_version=spec.version,
        intake_version=spec.intake_version,
        intelligence_report_version=(
            spec.intelligence_report_version
        ),
        requirement_fingerprint=(
            spec.requirement_fingerprint
        ),
    )

    # --------------------------------------------------------
    # Evidence extraction and analysis
    # --------------------------------------------------------

    evidence = extract_architecture_evidence(data)

    findings = analyze_context(data)

    # --------------------------------------------------------
    # Canonical fingerprint input
    # --------------------------------------------------------

    raw = {
        "schema_version": source.schema_version,
        "input": data.model_dump(mode="json"),
    }

    serialized = serialize_context(raw)

    # --------------------------------------------------------
    # Requirement classification
    # --------------------------------------------------------

    kinds = [
        classify_requirement(r.kind)
        for r in spec.requirements
    ]

    # --------------------------------------------------------
    # Context statistics
    # --------------------------------------------------------

    stats = ContextStatistics(
        total_requirements=len(kinds),

        functional_requirements=kinds.count(
            "functional"
        ),

        non_functional_requirements=kinds.count(
            "non_functional"
        ),

        other_requirements=kinds.count(
            "other"
        ),

        approved_decisions=len(
            data.approved_project_decisions
        ),

        evidence_count=len(evidence),

        missing_acceptance_criteria=sum(
            not any(
                c.strip()
                for c in r.acceptance_criteria
            )
            for r in spec.requirements
        ),

        serialized_characters=len(serialized),

        serialized_bytes=len(
            serialized.encode("utf-8")
        ),

        preparation_time_ms=(
            time.perf_counter() - started
        ) * 1000,
    )

    # --------------------------------------------------------
    # Return authoritative architecture context
    # --------------------------------------------------------

    return ArchitectureContext(
        project=data.project,

        source=source,

        specification=spec,

        approved_decisions=(
            data.approved_project_decisions
        ),

        evidence=evidence,

        fingerprint=architecture_context_fingerprint(
            raw
        ),

        diagnostics=ContextDiagnostics(
            statistics=stats,
            findings=findings,
        ),
    )


# ============================================================
# 8. ARCHITECTURE GENERATION PROFILE
# ============================================================


def build_profile_context(
    context: ArchitectureContext,
    profile: ContextProfile,
    *,
    budget: ContextBudget | None = None,
    measured_tokens: int | None = None,
) -> ArchitectureProfileContext:
    """
    Prepare a candidate architecture generation payload.

    This function does not authorize disclosure or generation.

    measured_tokens must describe this exact payload plus
    any unreserved request overhead.

    Reserved system, schema and output tokens must not
    be counted twice.
    """

    profile = ContextProfile(profile)

    # --------------------------------------------------------
    # Validate token measurements
    # --------------------------------------------------------

    if (
        measured_tokens is not None
        and (
            type(measured_tokens) is not int
            or measured_tokens < 0
        )
    ):

        raise ValueError(
            "Token measurement must be a nonnegative integer."
        )

    # --------------------------------------------------------
    # Select approved context fields
    # --------------------------------------------------------

    spec = context.specification.model_dump(
        mode="json"
    )

    selected = {
        k: deepcopy(v)
        for k, v in spec.items()
        if k in PROMPT_FIELDS
    }

    # --------------------------------------------------------
    # Approved requirement fields
    # --------------------------------------------------------

    known = {
        "requirement_id",
        "title",
        "description",
        "kind",
        "category",
        "priority",
        "acceptance_criteria",
        "dependencies",
        "workflow_ids",
    }

    # Unknown requirement extensions are not automatically
    # forwarded to AI providers.

    selected["requirements"] = [
        {
            k: v
            for k, v in r.items()
            if k in known
        }
        for r in selected["requirements"]
    ]

    # --------------------------------------------------------
    # Construct protected generation payload
    # --------------------------------------------------------

    payload = {
        **selected,

        "project": context.project.name,

        "source": context.source.model_dump(
            mode="json"
        ),

        "roles": deepcopy(
            spec.get("user_roles") or []
        ),

        "decisions": [
            d.model_dump(mode="json")
            for d in context.approved_decisions
        ],
    }

    # --------------------------------------------------------
    # Independent diagnostic copy
    # --------------------------------------------------------

    diagnostics = context.diagnostics.model_copy(
        deep=True
    )

    # --------------------------------------------------------
    # Unknown evidence extension detection
    # --------------------------------------------------------

    if (
        set(spec) - PROMPT_FIELDS
        or any(
            set(r) - known
            for r in spec["requirements"]
        )
    ):

        diagnostics.findings.append(
            finding(
                "CTX-EXT-001",
                ContextSeverity.ERROR,
                "context_extensions",
                "Unmapped evidence fields were excluded "
                "from the candidate payload.",
                "Review and explicitly map the "
                "extensions before generation.",
                blocking=True,
            )
        )

    # --------------------------------------------------------
    # Measure serialized context
    # --------------------------------------------------------

    serialized = serialize_context(payload)

    diagnostics.statistics.serialized_characters = len(
        serialized
    )

    diagnostics.statistics.serialized_bytes = len(
        serialized.encode("utf-8")
    )

    diagnostics.statistics.measured_tokens = (
        measured_tokens
    )

    # --------------------------------------------------------
    # Provider resource budget enforcement
    # --------------------------------------------------------

    if (
        budget is not None
        and (
            measured_tokens is None
            or measured_tokens > budget.available_input_tokens
        )
    ):

        diagnostics.findings.append(
            finding(
                (
                    "CTX-BUD-001"
                    if measured_tokens is None
                    else "CTX-BUD-002"
                ),
                ContextSeverity.ERROR,
                "context_budget",
                "Token measurement missing or "
                "input budget exceeded.",
                "Measure the exact request or partition "
                "the workload without losing mandatory evidence.",
                blocking=True,
            )
        )

    # --------------------------------------------------------
    # Return prepared generation profile
    # --------------------------------------------------------

    return ArchitectureProfileContext(
        profile=profile,

        source=context.source.model_copy(
            deep=True
        ),

        source_context_fingerprint=(
            context.fingerprint
        ),

        payload=payload,

        included_requirement_ids=list(
            context.specification.requirement_ids
        ),

        budget=budget,

        diagnostics=diagnostics,
    )


# ============================================================
# 9. CORE ARCHITECTURE GENERATION CONTEXT
# ============================================================


def build_core_context(
    context: ArchitectureContext,
) -> dict[str, Any]:
    """Prepare core architecture context with readiness enforcement."""

    prepared = build_profile_context(
        context,
        ContextProfile.CORE,
    )

    if prepared.diagnostics.readiness in {
        ContextReadiness.BLOCKED,
        ContextReadiness.REVIEW_REQUIRED,
    }:

        raise ValueError(
            "Architecture context requires review; "
            "inspect diagnostics."
        )

    return prepared.payload


# ============================================================
# 10. CONTEXT INSPECTION
# ============================================================


def inspect_architecture_context(
    context: ArchitectureContext,
) -> dict[str, Any]:
    """Return JSON-compatible architecture context diagnostics."""

    return {
        "project": context.project.name,

        "source": context.source.model_dump(
            mode="json"
        ),

        "fingerprint": context.fingerprint,

        "diagnostics": context.diagnostics.model_dump(
            mode="json"
        ),
    }