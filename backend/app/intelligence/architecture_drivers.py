"""Enterprise architectural driver identification.

Identifies architecture-driving evidence from approved
requirements, constraints, business rules and decisions.

Classification is deterministic and advisory.

The engine does not:
- Invent approved requirements.
- Select architecture patterns automatically.
- Establish regulatory compliance.
- Call AI providers.
- Access or modify the database.
- Approve architecture decisions.
"""

import hashlib
import json
import re

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.architecture_context import (
    ArchitectureContext,
    ContextReadiness,
)


DRIVERS_VERSION = "2.0.0"


# ============================================================
# 1. DRIVER CLASSIFICATIONS
# ============================================================


class DriverCategory(str, Enum):

    BUSINESS = "business"
    FUNCTIONAL = "functional"
    SECURITY = "security"
    PRIVACY = "privacy"
    COMPLIANCE = "compliance"
    PERFORMANCE = "performance"
    SCALABILITY = "scalability"
    AVAILABILITY = "availability"
    RELIABILITY = "reliability"
    RECOVERABILITY = "recoverability"
    DATA = "data"
    CONSISTENCY = "consistency"
    INTEGRATION = "integration"
    DEPLOYMENT = "deployment"
    MAINTAINABILITY = "maintainability"
    OBSERVABILITY = "observability"
    ACCESSIBILITY = "accessibility"
    ECONOMICS = "economics"
    QUALITY_UNCLASSIFIED = "quality_unclassified"


class DriverPriority(str, Enum):

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNSPECIFIED = "unspecified"


class DriverSource(str, Enum):

    REQUIREMENT = "requirement"
    CONSTRAINT = "constraint"
    BUSINESS_RULE = "business_rule"
    APPROVED_DECISION = "approved_decision"
    QUALITY_REQUIREMENT = "quality_requirement"


class DriverSignificance(str, Enum):

    HIGH = "high"
    MEDIUM = "medium"
    REVIEW_REQUIRED = "review_required"


class ClassificationConfidence(str, Enum):

    EXPLICIT = "explicit"
    INDICATIVE = "indicative"
    UNCLASSIFIED = "unclassified"


class EvidenceAuthority(str, Enum):

    APPROVED_REQUIREMENT = "approved_requirement"
    APPROVED_SPECIFICATION = "approved_specification"
    APPROVED_DECISION = "approved_decision"


class GapSeverity(str, Enum):

    INFORMATION = "information"
    WARNING = "warning"
    REVIEW_REQUIRED = "review_required"


# ============================================================
# 2. DATA CONTRACTS
# ============================================================


class DriverModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


class DriverClassification(DriverModel):

    category: DriverCategory

    confidence: ClassificationConfidence

    basis: tuple[str, ...] = Field(min_length=1)

    matched_indicators: tuple[str, ...] = ()


class DriverEvidence(DriverModel):

    source_type: DriverSource

    authority: EvidenceAuthority

    source_reference: str = Field(min_length=1)

    description: str = Field(min_length=1)

    related_requirement_ids: tuple[str, ...] = ()

    source_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )


class ArchitecturalDriver(DriverModel):

    driver_id: str = Field(min_length=1)

    name: str = Field(min_length=1)

    description: str = Field(min_length=1)

    categories: tuple[DriverCategory, ...] = Field(
        min_length=1
    )

    classifications: tuple[DriverClassification, ...] = Field(
        min_length=1
    )

    priority: DriverPriority

    significance: DriverSignificance

    significance_basis: tuple[str, ...] = Field(
        min_length=1
    )

    source_type: DriverSource

    source_reference: str

    evidence: tuple[DriverEvidence, ...] = Field(
        min_length=1
    )

    related_requirement_ids: tuple[str, ...] = ()

    acceptance_criteria: tuple[str, ...] = ()

    architectural_implications: tuple[str, ...] = ()

    decision_questions: tuple[str, ...] = ()

    decision_reason: str | None = None

    decision_impact: str | None = None

    review_required: bool = False


class DriverInformationGap(DriverModel):

    gap_id: str

    category: DriverCategory

    severity: GapSeverity

    description: str

    recommendation: str

    related_requirement_ids: tuple[str, ...] = ()

    source_reference: str | None = None


class QualityTargetCandidate(DriverModel):
    """A detected numeric expression, not a verified target."""

    candidate_id: str

    driver_id: str

    category: DriverCategory

    expression: str

    source_reference: str

    verification_required: bool = True


class DriverAnalysisReport(DriverModel):

    version: str = DRIVERS_VERSION

    project: str

    source_specification_id: int = Field(gt=0)

    source_specification_version: int = Field(ge=1)

    source_context_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    drivers: tuple[ArchitecturalDriver, ...]

    information_gaps: tuple[DriverInformationGap, ...]

    quality_target_candidates: tuple[
        QualityTargetCandidate, ...
    ] = ()

    category_counts: dict[str, int]

    priority_counts: dict[str, int]

    significance_counts: dict[str, int]

    analysis_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    review_required: bool


# ============================================================
# 3. ARCHITECTURAL CLASSIFICATION RULES
# ============================================================


CATEGORY_INDICATORS = {

    DriverCategory.BUSINESS: (
        "business critical",
        "business continuity",
        "business objective",
        "mission critical",
        "business rule",
        "approval workflow",
    ),

    DriverCategory.SECURITY: (
        "authentication",
        "authorization",
        "authorized",
        "access control",
        "role based",
        "rbac",
        "encryption",
        "permission",
        "permissions",
        "least privilege",
        "multi factor",
        "security",
        "trust boundary",
        "tenant isolation",
        "privileged access",
    ),

    DriverCategory.PRIVACY: (
        "personal data",
        "personal information",
        "sensitive data",
        "privacy",
        "data consent",
        "data deletion",
        "data minimization",
        "data subject",
    ),

    DriverCategory.COMPLIANCE: (
        "gdpr",
        "hipaa",
        "pci dss",
        "regulatory",
        "compliance",
        "data residency",
        "legal obligation",
    ),

    DriverCategory.PERFORMANCE: (
        "performance",
        "latency",
        "response time",
        "throughput",
        "requests per second",
        "processing time",
        "real time",
        "low latency",
    ),

    DriverCategory.SCALABILITY: (
        "scalability",
        "horizontal scaling",
        "vertical scaling",
        "concurrent users",
        "concurrent requests",
        "workload growth",
        "autoscaling",
        "peak load",
        "high volume",
    ),

    DriverCategory.AVAILABILITY: (
        "availability",
        "uptime",
        "high availability",
        "service continuity",
        "zero downtime",
    ),

    DriverCategory.RELIABILITY: (
        "reliability",
        "fault tolerance",
        "failure handling",
        "resilience",
        "retry",
        "retries",
        "idempotency",
        "graceful degradation",
    ),

    DriverCategory.RECOVERABILITY: (
        "backup",
        "restore",
        "disaster recovery",
        "recovery time",
        "recovery point",
        "rto",
        "rpo",
    ),

    DriverCategory.DATA: (
        "database",
        "persistent data",
        "data storage",
        "data ownership",
        "data retention",
        "data migration",
        "data lifecycle",
    ),

    DriverCategory.CONSISTENCY: (
        "transaction",
        "transactions",
        "atomicity",
        "data integrity",
        "consistency",
        "concurrent update",
        "duplicate prevention",
        "business invariant",
        "rollback",
    ),

    DriverCategory.INTEGRATION: (
        "api",
        "apis",
        "webhook",
        "external system",
        "third party",
        "integration",
        "message queue",
        "event driven",
        "external service",
    ),

    DriverCategory.DEPLOYMENT: (
        "deployment",
        "hosting",
        "on premises",
        "cloud",
        "container",
        "infrastructure",
        "runtime environment",
    ),

    DriverCategory.MAINTAINABILITY: (
        "maintainability",
        "modularity",
        "extensibility",
        "testability",
        "backward compatibility",
        "upgrade",
    ),

    DriverCategory.OBSERVABILITY: (
        "monitoring",
        "observability",
        "logging",
        "distributed tracing",
        "alerting",
        "audit trail",
        "telemetry",
    ),

    DriverCategory.ACCESSIBILITY: (
        "accessibility",
        "wcag",
        "screen reader",
        "keyboard navigation",
        "assistive technology",
    ),

    DriverCategory.ECONOMICS: (
        "budget",
        "licensing cost",
        "operational cost",
        "infrastructure cost",
        "cost constraint",
        "resource limit",
    ),
}


# ============================================================
# 4. EXPLICIT SOURCE CLASSIFICATION
# ============================================================


KIND_ALIASES = {

    "FUNCTIONAL": "FR",
    "FUNCTIONAL_REQUIREMENT": "FR",

    "NON_FUNCTIONAL": "NFR",
    "NONFUNCTIONAL": "NFR",
    "NON_FUNCTIONAL_REQUIREMENT": "NFR",

    "BUSINESS_RULE": "BR",

    "DATA_REQUIREMENT": "DATA",

    "API_REQUIREMENT": "API",

    "TECHNICAL_CONSTRAINT": "CONSTRAINT",
}


KIND_CATEGORIES = {

    "FR": DriverCategory.FUNCTIONAL,

    "API": DriverCategory.INTEGRATION,

    "DATA": DriverCategory.DATA,

    "BR": DriverCategory.BUSINESS,
}


EXPLICIT_CATEGORIES = {

    category.value: category

    for category in DriverCategory
}


EXPLICIT_CATEGORIES.update({

    "infrastructure": DriverCategory.DEPLOYMENT,

    "security_privacy": DriverCategory.SECURITY,

    "cost": DriverCategory.ECONOMICS,

    "data_integrity": DriverCategory.CONSISTENCY,

    "disaster_recovery": DriverCategory.RECOVERABILITY,
})


# ============================================================
# 5. ARCHITECTURAL REVIEW GUIDANCE
# ============================================================


CATEGORY_GUIDANCE = {

    DriverCategory.BUSINESS: (
        "Preserve approved business objectives and rules.",
        "Which business outcome must the architecture protect?",
    ),

    DriverCategory.FUNCTIONAL: (
        "Identify ownership of required application behavior.",
        "Which component owns this required behavior?",
    ),

    DriverCategory.SECURITY: (
        "Identify trust boundaries, threats and security controls.",
        "Which assets, identities and operations require protection?",
    ),

    DriverCategory.PRIVACY: (
        "Identify sensitive data and permitted processing.",
        "What collection, disclosure and retention rules apply?",
    ),

    DriverCategory.COMPLIANCE: (
        "Confirm applicable obligations before selecting controls.",
        "Which verified regulatory obligations apply?",
    ),

    DriverCategory.PERFORMANCE: (
        "Evaluate workload, latency and throughput requirements.",
        "What measurable performance targets apply under which workload?",
    ),

    DriverCategory.SCALABILITY: (
        "Evaluate capacity and growth before selecting scaling mechanisms.",
        "What peak workload and growth must be supported?",
    ),

    DriverCategory.AVAILABILITY: (
        "Evaluate service continuity and dependency availability.",
        "What availability target and measurement period apply?",
    ),

    DriverCategory.RELIABILITY: (
        "Identify failure modes and expected failure behavior.",
        "How must the system behave when a dependency fails?",
    ),

    DriverCategory.RECOVERABILITY: (
        "Evaluate backup, restoration and recovery requirements.",
        "What recovery time and acceptable data loss apply?",
    ),

    DriverCategory.DATA: (
        "Define data ownership, persistence and lifecycle.",
        "Which component owns the data and its lifecycle?",
    ),

    DriverCategory.CONSISTENCY: (
        "Identify transaction boundaries and business invariants.",
        "Which operations require atomicity or consistency guarantees?",
    ),

    DriverCategory.INTEGRATION: (
        "Define integration contracts and failure responsibilities.",
        "Which external interfaces and failure behaviors apply?",
    ),

    DriverCategory.DEPLOYMENT: (
        "Evaluate runtime, hosting and infrastructure constraints.",
        "Which deployment environments and restrictions apply?",
    ),

    DriverCategory.MAINTAINABILITY: (
        "Evaluate module boundaries and change impact.",
        "Which changes must be possible without excessive disruption?",
    ),

    DriverCategory.OBSERVABILITY: (
        "Define operational signals and investigation responsibilities.",
        "Which signals are required to detect and investigate failures?",
    ),

    DriverCategory.ACCESSIBILITY: (
        "Identify applicable accessibility requirements.",
        "Which accessibility standards and verification methods apply?",
    ),

    DriverCategory.ECONOMICS: (
        "Evaluate implementation and operational costs.",
        "Which budget, licensing and resource constraints apply?",
    ),

    DriverCategory.QUALITY_UNCLASSIFIED: (
        "Clarify the quality requirement before making design commitments.",
        "Which quality characteristic and measurable outcome are intended?",
    ),
}


# ============================================================
# 6. NORMALIZATION AND FINGERPRINTING
# ============================================================


def canonical_json(value: Any) -> str:

    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def fingerprint(value: Any) -> str:

    return hashlib.sha256(
        canonical_json(value).encode("utf-8")
    ).hexdigest()


def stable_identifier(
    prefix: str,
    value: str,
) -> str:

    digest = hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()

    return f"{prefix}-{digest[:24]}"


def normalize_text(value: str) -> str:

    return " ".join(
        re.sub(
            r"[-_]+",
            " ",
            value.casefold(),
        ).split()
    )


def normalize_kind(kind: str | None) -> str:

    normalized = (
        (kind or "")
        .strip()
        .upper()
        .replace("-", "_")
        .replace(" ", "_")
    )

    return KIND_ALIASES.get(
        normalized,
        normalized,
    )


def normalize_priority(
    priority: str | None,
) -> DriverPriority:

    normalized = (
        (priority or "")
        .strip()
        .casefold()
    )

    try:

        return DriverPriority(normalized)

    except ValueError:

        return DriverPriority.UNSPECIFIED


def unique_values(values):

    return tuple(dict.fromkeys(values))


# ============================================================
# 7. MEANINGFUL EVIDENCE EXTRACTION
# ============================================================


SEMANTIC_FIELDS = (

    "title",
    "name",
    "description",
    "statement",
    "requirement",
    "constraint",
    "rule",
    "reason",
    "value",
    "target",
    "metric",
    "unit",
    "text",
)


def extract_semantic_text(value: Any) -> str:
    """Extract meaningful content without classifying metadata keys."""

    if isinstance(value, str):

        return value.strip()

    if isinstance(value, bool):

        return ""

    if isinstance(value, (int, float)):

        return str(value)

    if isinstance(value, list):

        return " ".join(
            text
            for item in value
            if (text := extract_semantic_text(item))
        )

    if isinstance(value, dict):

        return " ".join(
            text
            for field in SEMANTIC_FIELDS
            if field in value
            if (
                text := extract_semantic_text(
                    value[field]
                )
            )
        )

    return ""


def evidence_description(value: Any) -> str:
    """Preserve evidence when its structure is not recognized."""

    semantic_text = extract_semantic_text(value)

    if semantic_text:

        return semantic_text

    return canonical_json(value)


def extract_requirement_references(
    record: Any,
    valid_ids: set[str],
) -> tuple[str, ...]:

    if not isinstance(record, dict):

        return ()

    references = []

    for field in (
        "requirement_id",
        "requirement_ids",
        "related_requirement_ids",
        "related_requirement_codes",
    ):

        value = record.get(field)

        if isinstance(value, str):

            references.append(value)

        elif isinstance(value, list):

            references.extend(
                item
                for item in value
                if isinstance(item, str)
            )

    return unique_values(
        reference
        for reference in references
        if reference in valid_ids
    )


# ============================================================
# 8. CLASSIFICATION ENGINE
# ============================================================


def classify_driver(
    text: str,
    *,
    kind: str | None = None,
    explicit_category: str | None = None,
    fallback: DriverCategory | None = None,
) -> tuple[DriverClassification, ...]:
    """Classify evidence without treating keyword matches as facts."""

    classifications = {}

    def add_classification(
        category,
        confidence,
        basis,
        indicators=(),
    ):

        existing = classifications.get(category)

        if existing is not None:

            if (
                existing.confidence
                == ClassificationConfidence.EXPLICIT
            ):

                confidence = (
                    ClassificationConfidence.EXPLICIT
                )

            basis = unique_values(
                (*existing.basis, *basis)
            )

            indicators = unique_values(
                (
                    *existing.matched_indicators,
                    *indicators,
                )
            )

        classifications[category] = DriverClassification(
            category=category,
            confidence=confidence,
            basis=tuple(basis),
            matched_indicators=tuple(indicators),
        )

    normalized_kind = normalize_kind(kind)

    mapped_kind = KIND_CATEGORIES.get(
        normalized_kind
    )

    if mapped_kind is not None:

        add_classification(
            mapped_kind,
            ClassificationConfidence.EXPLICIT,
            (f"requirement_kind:{normalized_kind}",),
        )

    normalized_category = (
        normalize_text(explicit_category or "")
        .replace(" ", "_")
    )

    mapped_category = EXPLICIT_CATEGORIES.get(
        normalized_category
    )

    if mapped_category is not None:

        add_classification(
            mapped_category,
            ClassificationConfidence.EXPLICIT,
            (
                f"explicit_category:"
                f"{normalized_category}",
            ),
        )

    normalized_text = normalize_text(text)

    for category, phrases in CATEGORY_INDICATORS.items():

        matched = []

        for phrase in phrases:

            pattern = (
                r"(?<!\w)"
                + re.escape(normalize_text(phrase))
                + r"(?!\w)"
            )

            if re.search(pattern, normalized_text):

                matched.append(phrase)

        if matched:

            add_classification(
                category,
                ClassificationConfidence.INDICATIVE,
                ("text_indicator",),
                tuple(matched),
            )

    if not classifications:

        category = (
            DriverCategory.QUALITY_UNCLASSIFIED
            if normalized_kind == "NFR"
            else fallback or DriverCategory.FUNCTIONAL
        )

        add_classification(
            category,
            ClassificationConfidence.UNCLASSIFIED,
            ("classification_requires_review",),
        )

    return tuple(
        classifications.values()
    )


# ============================================================
# 9. ARCHITECTURAL SIGNIFICANCE
# ============================================================


def determine_significance(
    source_type: DriverSource,
    classifications: tuple[DriverClassification, ...],
    kind: str | None = None,
) -> tuple[
    DriverSignificance,
    tuple[str, ...],
]:
    """Evaluate architectural significance independently of priority."""

    if source_type == DriverSource.CONSTRAINT:

        return (
            DriverSignificance.HIGH,
            ("Explicit project constraint.",),
        )

    if source_type == DriverSource.APPROVED_DECISION:

        return (
            DriverSignificance.HIGH,
            ("Previously approved architecture or technology decision.",),
        )

    if any(
        item.category
        == DriverCategory.QUALITY_UNCLASSIFIED

        for item in classifications
    ):

        return (
            DriverSignificance.REVIEW_REQUIRED,
            ("Quality characteristic requires clarification.",),
        )

    explicit_architectural_categories = [

        item.category.value

        for item in classifications

        if (
            item.confidence
            == ClassificationConfidence.EXPLICIT

            and item.category
            not in {
                DriverCategory.FUNCTIONAL,
                DriverCategory.BUSINESS,
            }
        )
    ]

    if explicit_architectural_categories:

        return (
            DriverSignificance.MEDIUM,
            (
                "Explicit architectural classification: "
                + ", ".join(
                    explicit_architectural_categories
                ),
            ),
        )

    if normalize_kind(kind) in {
        "NFR",
        "API",
        "DATA",
        "BR",
    }:

        return (
            DriverSignificance.MEDIUM,
            ("Architecturally relevant requirement type.",),
        )

    if any(
        item.confidence
        == ClassificationConfidence.INDICATIVE

        for item in classifications
    ):

        return (
            DriverSignificance.REVIEW_REQUIRED,
            ("Architectural relevance inferred from textual indicators.",),
        )

    return (
        DriverSignificance.REVIEW_REQUIRED,
        ("Architectural impact requires engineering assessment.",),
    )


# ============================================================
# 10. EVIDENCE CONSTRUCTION
# ============================================================


def create_evidence(
    *,
    source_type: DriverSource,
    authority: EvidenceAuthority,
    source_reference: str,
    description: str,
    raw_value: Any,
    requirement_ids: tuple[str, ...] = (),
) -> DriverEvidence:

    return DriverEvidence(

        source_type=source_type,

        authority=authority,

        source_reference=source_reference,

        description=description,

        related_requirement_ids=requirement_ids,

        source_fingerprint=fingerprint(raw_value),
    )


# ============================================================
# 11. DRIVER CONSTRUCTION
# ============================================================


def create_driver(
    *,
    name: str,
    description: str,
    priority: DriverPriority,
    classifications: tuple[DriverClassification, ...],
    evidence: DriverEvidence,
    kind: str | None = None,
    acceptance_criteria: tuple[str, ...] = (),
    decision_reason: str | None = None,
    decision_impact: str | None = None,
) -> ArchitecturalDriver:

    significance, significance_basis = (
        determine_significance(
            evidence.source_type,
            classifications,
            kind,
        )
    )

    categories = unique_values(
        item.category
        for item in classifications
    )

    review_required = (

        significance
        == DriverSignificance.REVIEW_REQUIRED

        or any(
            item.confidence
            != ClassificationConfidence.EXPLICIT

            for item in classifications
        )
    )

    return ArchitecturalDriver(

        driver_id=stable_identifier(
            "DRV",
            evidence.source_reference,
        ),

        name=name,

        description=description,

        categories=categories,

        classifications=classifications,

        priority=priority,

        significance=significance,

        significance_basis=significance_basis,

        source_type=evidence.source_type,

        source_reference=evidence.source_reference,

        evidence=(evidence,),

        related_requirement_ids=(
            evidence.related_requirement_ids
        ),

        acceptance_criteria=acceptance_criteria,

        architectural_implications=unique_values(
            CATEGORY_GUIDANCE[category][0]
            for category in categories
        ),

        decision_questions=unique_values(
            CATEGORY_GUIDANCE[category][1]
            for category in categories
        ),

        decision_reason=decision_reason,

        decision_impact=decision_impact,

        review_required=review_required,
    )


# ============================================================
# 12. REQUIREMENT DRIVER EXTRACTION
# ============================================================


def extract_requirement_drivers(
    context: ArchitectureContext,
) -> list[ArchitecturalDriver]:

    drivers = []

    for requirement in context.specification.requirements:

        requirement_id = requirement.requirement_id

        kind = normalize_kind(requirement.kind)

        priority = normalize_priority(
            requirement.priority
        )

        text = " ".join([
            requirement.title or "",
            requirement.description,
            *requirement.acceptance_criteria,
        ])

        classifications = classify_driver(
            text,
            kind=kind,
            explicit_category=requirement.category,
        )

        architecture_relevant = any(

            item.category
            != DriverCategory.FUNCTIONAL

            for item in classifications
        )

        relevant_kind = kind in {
            "NFR",
            "API",
            "DATA",
            "BR",
            "CONSTRAINT",
        }

        high_priority = priority in {
            DriverPriority.HIGH,
            DriverPriority.CRITICAL,
        }

        if not (
            architecture_relevant
            or relevant_kind
            or high_priority
        ):

            continue

        source_type = {

            "NFR": DriverSource.QUALITY_REQUIREMENT,

            "BR": DriverSource.BUSINESS_RULE,

            "CONSTRAINT": DriverSource.CONSTRAINT,

        }.get(
            kind,
            DriverSource.REQUIREMENT,
        )

        evidence = create_evidence(

            source_type=source_type,

            authority=(
                EvidenceAuthority.APPROVED_REQUIREMENT
            ),

            source_reference=(
                f"specification:"
                f"{context.source.specification_id}"
                f":requirement:{requirement_id}"
            ),

            description=requirement.description,

            raw_value=requirement.model_dump(
                mode="json"
            ),

            requirement_ids=(requirement_id,),
        )

        drivers.append(
            create_driver(

                name=(
                    requirement.title
                    or requirement_id
                ),

                description=requirement.description,

                priority=priority,

                classifications=classifications,

                evidence=evidence,

                kind=kind,

                acceptance_criteria=tuple(
                    requirement.acceptance_criteria
                ),
            )
        )

    return drivers


# ============================================================
# 13. STRUCTURED SPECIFICATION EVIDENCE
# ============================================================


def extract_evidence_records(value: Any) -> list:

    if value is None:

        return []

    if isinstance(value, list):

        return [
            item
            for item in value
            if item not in (None, "", {}, [])
        ]

    if value in ("", {}, []):

        return []

    return [value]


def extract_specification_drivers(
    context: ArchitectureContext,
) -> list[ArchitecturalDriver]:

    drivers = []

    seen_references = set()

    specification = context.specification

    valid_ids = set(
        specification.requirement_ids
    )

    fields = (

        (
            "constraints",
            DriverSource.CONSTRAINT,
            DriverCategory.BUSINESS,
        ),

        (
            "business_rules",
            DriverSource.BUSINESS_RULE,
            DriverCategory.BUSINESS,
        ),

        (
            "non_functional_requirements",
            DriverSource.QUALITY_REQUIREMENT,
            DriverCategory.QUALITY_UNCLASSIFIED,
        ),
    )

    for field, source_type, fallback in fields:

        records = extract_evidence_records(
            getattr(specification, field)
        )

        for record in records:

            description = evidence_description(record)

            semantic_text = extract_semantic_text(
                record
            )

            explicit_category = None

            priority = DriverPriority.UNSPECIFIED

            if isinstance(record, dict):

                category = record.get("category")

                if isinstance(category, str):

                    explicit_category = category

                raw_priority = record.get("priority")

                if isinstance(raw_priority, str):

                    priority = normalize_priority(
                        raw_priority
                    )

            classifications = classify_driver(

                semantic_text,

                explicit_category=explicit_category,

                kind=(
                    "NFR"
                    if source_type
                    == DriverSource.QUALITY_REQUIREMENT
                    else None
                ),

                fallback=fallback,
            )

            record_hash = fingerprint(record)

            source_reference = (
                f"specification:"
                f"{context.source.specification_id}"
                f":{field}:{record_hash}"
            )

            if source_reference in seen_references:

                continue

            seen_references.add(source_reference)

            evidence = create_evidence(

                source_type=source_type,

                authority=(
                    EvidenceAuthority.APPROVED_SPECIFICATION
                ),

                source_reference=source_reference,

                description=description,

                raw_value=record,

                requirement_ids=(
                    extract_requirement_references(
                        record,
                        valid_ids,
                    )
                ),
            )

            drivers.append(
                create_driver(

                    name=field.replace(
                        "_",
                        " ",
                    ).title(),

                    description=description,

                    priority=priority,

                    classifications=classifications,

                    evidence=evidence,
                )
            )

    return drivers


# ============================================================
# 14. APPROVED DECISION DRIVERS
# ============================================================


def extract_decision_drivers(
    context: ArchitectureContext,
) -> list[ArchitecturalDriver]:

    drivers = []

    for decision in context.approved_decisions:

        impact = (

            evidence_description(decision.impact)

            if decision.impact is not None

            else None
        )

        text = " ".join([
            decision.description,
            decision.reason or "",
            impact or "",
        ])

        classifications = classify_driver(

            text,

            fallback=DriverCategory.BUSINESS,
        )

        evidence = create_evidence(

            source_type=DriverSource.APPROVED_DECISION,

            authority=EvidenceAuthority.APPROVED_DECISION,

            source_reference=(
                f"project_decision:{decision.decision_id}"
            ),

            description=decision.description,

            raw_value=decision.model_dump(
                mode="json"
            ),

            requirement_ids=unique_values(
                str(reference)

                for reference

                in decision.related_requirement_ids
            ),
        )

        drivers.append(
            create_driver(

                name=f"Approved {decision.type} decision",

                description=decision.description,

                priority=DriverPriority.UNSPECIFIED,

                classifications=classifications,

                evidence=evidence,

                decision_reason=decision.reason,

                decision_impact=impact,
            )
        )

    return drivers


# ============================================================
# 15. EVIDENCE CONSOLIDATION
# ============================================================


def consolidate_drivers(
    drivers: list[ArchitecturalDriver],
) -> list[ArchitecturalDriver]:
    """Consolidate only clearly linked, equivalent evidence.

    Similar text alone is not sufficient to merge unrelated
    requirements or approved decisions.
    """

    consolidated = []

    for driver in drivers:

        matched_index = None

        for index, existing in enumerate(consolidated):

            if (
                driver.source_type
                == DriverSource.APPROVED_DECISION

                or existing.source_type
                == DriverSource.APPROVED_DECISION
            ):

                continue

            if not driver.related_requirement_ids:

                continue

            same_requirements = (

                set(driver.related_requirement_ids)

                == set(existing.related_requirement_ids)
            )

            same_description = (

                normalize_text(driver.description)

                == normalize_text(existing.description)
            )

            same_categories = (

                set(driver.categories)

                == set(existing.categories)
            )

            same_source_type = (

                driver.source_type

                == existing.source_type
            )

            if (
                same_requirements
                and same_description
                and same_categories
                and same_source_type
                and driver.priority == existing.priority
                and driver.classifications
                == existing.classifications
            ):

                matched_index = index

                break

        if matched_index is None:

            consolidated.append(driver)

            continue

        existing = consolidated[matched_index]

        data = existing.model_dump()

        data["evidence"] = (

            *existing.evidence,

            *driver.evidence,
        )

        data["acceptance_criteria"] = unique_values(

            (
                *existing.acceptance_criteria,

                *driver.acceptance_criteria,
            )
        )

        data["review_required"] = (

            existing.review_required

            or driver.review_required
        )

        consolidated[matched_index] = (
            ArchitecturalDriver.model_validate(data)
        )

    return consolidated


# ============================================================
# 16. QUALITY TARGET CANDIDATES
# ============================================================


QUALITY_TARGET_PATTERNS = {

    DriverCategory.PERFORMANCE: (

        r"\d+(?:\.\d+)?\s*"

        r"(?:ms|milliseconds?|seconds?|minutes?|"

        r"requests?\s*/\s*s|"

        r"requests?\s+per\s+second|"

        r"transactions?\s+per\s+second)\b"
    ),

    DriverCategory.SCALABILITY: (

        r"\d[\d,]*(?:\.\d+)?\s*"

        r"(?:concurrent\s+users|"

        r"concurrent\s+requests|users)\b"
    ),

    DriverCategory.AVAILABILITY: (

        r"\d+(?:\.\d+)?\s*%"
    ),

    DriverCategory.RECOVERABILITY: (

        r"\d+(?:\.\d+)?\s*"

        r"(?:seconds?|minutes?|hours?|days?)\b"
    ),
}


def extract_quality_targets(
    drivers: list[ArchitecturalDriver],
) -> list[QualityTargetCandidate]:
    """Detect candidate numeric expressions without validating SLAs."""

    candidates = []

    for driver in drivers:

        text = " ".join([
            driver.description,
            *driver.acceptance_criteria,
        ])

        for category in driver.categories:

            pattern = QUALITY_TARGET_PATTERNS.get(
                category
            )

            if pattern is None:

                continue

            expressions = unique_values(

                match.group(0)

                for match in re.finditer(

                    pattern,

                    text,

                    re.IGNORECASE,
                )
            )

            for expression in expressions:

                candidates.append(

                    QualityTargetCandidate(

                        candidate_id=stable_identifier(

                            "QTC",

                            (
                                f"{driver.driver_id}:"

                                f"{category.value}:"

                                f"{expression}"
                            ),
                        ),

                        driver_id=driver.driver_id,

                        category=category,

                        expression=expression,

                        source_reference=(
                            driver.source_reference
                        ),

                        verification_required=True,
                    )
                )

    return candidates


# ============================================================
# 17. ARCHITECTURAL INFORMATION GAPS
# ============================================================


def analyze_information_gaps(
    drivers: list[ArchitecturalDriver],
    candidates: list[QualityTargetCandidate],
) -> list[DriverInformationGap]:

    gaps = []

    candidate_index = {

        (candidate.driver_id, candidate.category)

        for candidate in candidates
    }

    for driver in drivers:

        for classification in driver.classifications:

            category = classification.category

            if (
                category
                == DriverCategory.QUALITY_UNCLASSIFIED
            ):

                description = (
                    "The quality characteristic has not "
                    "been classified."
                )

                severity = GapSeverity.REVIEW_REQUIRED

            elif category in QUALITY_TARGET_PATTERNS:

                has_candidate = (

                    (driver.driver_id, category)

                    in candidate_index
                )

                description = (

                    "A numeric expression was detected, "
                    "but the quality target requires validation."

                    if has_candidate

                    else

                    "No recognizable measurable quality "
                    "target was identified in this evidence."
                )

                severity = GapSeverity.REVIEW_REQUIRED

            elif (
                classification.confidence
                != ClassificationConfidence.EXPLICIT
            ):

                description = (
                    "The architectural classification "
                    "requires confirmation."
                )

                severity = GapSeverity.WARNING

            else:

                continue

            gaps.append(

                DriverInformationGap(

                    gap_id=stable_identifier(

                        "GAP",

                        (
                            f"{driver.driver_id}:"

                            f"{category.value}"
                        ),
                    ),

                    category=category,

                    severity=severity,

                    description=description,

                    recommendation=(
                        CATEGORY_GUIDANCE[category][1]
                    ),

                    related_requirement_ids=(
                        driver.related_requirement_ids
                    ),

                    source_reference=(
                        driver.source_reference
                    ),
                )
            )

    return gaps


# ============================================================
# 18. DRIVER PRIORITIZATION
# ============================================================


SIGNIFICANCE_ORDER = {

    DriverSignificance.HIGH: 0,

    DriverSignificance.REVIEW_REQUIRED: 1,

    DriverSignificance.MEDIUM: 2,
}


PRIORITY_ORDER = {

    DriverPriority.CRITICAL: 0,

    DriverPriority.HIGH: 1,

    DriverPriority.MEDIUM: 2,

    DriverPriority.LOW: 3,

    DriverPriority.UNSPECIFIED: 4,
}


def sort_drivers(
    drivers: list[ArchitecturalDriver],
) -> list[ArchitecturalDriver]:

    return sorted(

        drivers,

        key=lambda driver: (

            SIGNIFICANCE_ORDER[
                driver.significance
            ],

            PRIORITY_ORDER[
                driver.priority
            ],

            driver.source_reference,

            driver.driver_id,
        ),
    )


# ============================================================
# 19. MAIN ARCHITECTURAL DRIVERS ENGINE
# ============================================================


def analyze_architectural_drivers(
    context: ArchitectureContext,
) -> DriverAnalysisReport:

    if (
        context.diagnostics.readiness
        == ContextReadiness.BLOCKED
    ):

        raise ValueError(
            "Blocked architecture context cannot be analyzed."
        )

    drivers = [

        *extract_requirement_drivers(context),

        *extract_specification_drivers(context),

        *extract_decision_drivers(context),
    ]

    drivers = consolidate_drivers(drivers)

    drivers = sort_drivers(drivers)

    driver_ids = [

        driver.driver_id

        for driver in drivers
    ]

    if len(driver_ids) != len(set(driver_ids)):

        raise ValueError(
            "Duplicate architectural driver identifiers."
        )

    candidates = extract_quality_targets(drivers)

    gaps = analyze_information_gaps(
        drivers,
        candidates,
    )

    category_counts = {

        category.value: 0

        for category in DriverCategory
    }

    priority_counts = {

        priority.value: 0

        for priority in DriverPriority
    }

    significance_counts = {

        significance.value: 0

        for significance in DriverSignificance
    }

    for driver in drivers:

        priority_counts[
            driver.priority.value
        ] += 1

        significance_counts[
            driver.significance.value
        ] += 1

        for category in driver.categories:

            category_counts[
                category.value
            ] += 1

    fingerprint_payload = {

        "version": DRIVERS_VERSION,

        "source_context_fingerprint": (
            context.fingerprint
        ),

        "drivers": [

            driver.model_dump(mode="json")

            for driver in drivers
        ],

        "information_gaps": [

            gap.model_dump(mode="json")

            for gap in gaps
        ],

        "quality_target_candidates": [

            candidate.model_dump(mode="json")

            for candidate in candidates
        ],
    }

    review_required = (

        not drivers

        or any(
            driver.review_required
            for driver in drivers
        )

        or any(

            gap.severity
            == GapSeverity.REVIEW_REQUIRED

            for gap in gaps
        )

        or context.diagnostics.readiness
        == ContextReadiness.REVIEW_REQUIRED
    )

    return DriverAnalysisReport(

        project=context.project.name,

        source_specification_id=(
            context.source.specification_id
        ),

        source_specification_version=(
            context.source.specification_version
        ),

        source_context_fingerprint=(
            context.fingerprint
        ),

        drivers=tuple(drivers),

        information_gaps=tuple(gaps),

        quality_target_candidates=tuple(
            candidates
        ),

        category_counts=category_counts,

        priority_counts=priority_counts,

        significance_counts=significance_counts,

        analysis_fingerprint=fingerprint(
            fingerprint_payload
        ),

        review_required=review_required,
    )


# ============================================================
# 20. GENERATION CONTEXT
# ============================================================


def build_drivers_context(
    report: DriverAnalysisReport,
) -> dict[str, Any]:

    return {

        "drivers_version": report.version,

        "source_context_fingerprint": (
            report.source_context_fingerprint
        ),

        "analysis_fingerprint": (
            report.analysis_fingerprint
        ),

        "drivers": [

            driver.model_dump(mode="json")

            for driver in report.drivers
        ],

        "information_gaps": [

            gap.model_dump(mode="json")

            for gap in report.information_gaps
        ],

        "quality_target_candidates": [

            candidate.model_dump(mode="json")

            for candidate
            in report.quality_target_candidates
        ],

        "review_required": report.review_required,

        "interpretation_rules": [

            "Preserve approved business priorities.",

            "Evaluate architectural significance separately.",

            "Treat inferred classifications as candidates.",

            "Do not invent missing numerical targets.",

            "Numeric expressions are not verified SLAs.",

            "Do not assume regulatory compliance.",

            "Preserve approved decision rationale.",

            "Resolve significant uncertainties through review.",

            "Do not automatically approve architecture decisions.",
        ],
    }


# ============================================================
# 21. BACKWARD-COMPATIBLE CLASSIFICATION HELPER
# ============================================================


def detect_categories(
    text: str,
    *,
    kind: str | None = None,
    explicit_category: str | None = None,
):

    classifications = classify_driver(

        text,

        kind=kind,

        explicit_category=explicit_category,
    )

    categories = unique_values(

        item.category

        for item in classifications
    )

    indicators = unique_values(

        indicator

        for item in classifications

        for indicator in item.matched_indicators
    )

    basis = unique_values(

        reason

        for item in classifications

        for reason in item.basis
    )

    return categories, indicators, basis


# ============================================================
# 22. ENGINE DIAGNOSTICS
# ============================================================


def get_drivers_engine_summary() -> dict[str, Any]:

    return {

        "version": DRIVERS_VERSION,

        "total_categories": len(DriverCategory),

        "categories": [

            category.value

            for category in DriverCategory
        ],

        "indicator_rules": sum(

            len(indicators)

            for indicators

            in CATEGORY_INDICATORS.values()
        ),

        "quality_target_dimensions": [

            category.value

            for category

            in QUALITY_TARGET_PATTERNS
        ],

        "classification_confidence_levels": [

            confidence.value

            for confidence

            in ClassificationConfidence
        ],

        "processing_mode": "deterministic",

        "requires_ai_provider": False,

        "requires_database": False,
    }