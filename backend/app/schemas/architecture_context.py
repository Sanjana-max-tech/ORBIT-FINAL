"""Enterprise context contracts for architecture generation.

These contracts define the approved project evidence,
validation findings, context profiles and diagnostics used
by the Architecture Intelligence Engine.

Database access, authorization, AI generation and context
processing belong to their respective service layers.
"""

from enum import Enum
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)


CONTEXT_SCHEMA_VERSION = "1.0"


# ============================================================
# 1. BASE CONTRACT
# ============================================================


class ContextModel(BaseModel):
    """Base contract for architecture context records."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )


# ============================================================
# 2. ENUMERATIONS
# ============================================================


class ContextProfile(str, Enum):
    """Purpose of an architecture generation context."""

    FULL = "full"
    CORE = "core"
    STRATEGY = "strategy"
    DOMAIN = "domain"
    APPLICATION = "application"
    BEHAVIORAL = "behavioral"
    DATA = "data"
    INTEGRATION = "integration"
    SECURITY = "security"
    DEPLOYMENT = "deployment"
    OPERATIONS = "operations"
    REVIEW = "review"


class ContextSeverity(str, Enum):
    """Severity of a context finding."""

    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class ContextReadiness(str, Enum):
    """Readiness of evidence for architecture generation."""

    READY = "ready"
    READY_WITH_WARNINGS = "ready_with_warnings"
    REVIEW_REQUIRED = "review_required"
    BLOCKED = "blocked"


class EvidenceType(str, Enum):
    """Classification of architecture evidence."""

    APPROVED_REQUIREMENT = "approved_requirement"
    APPROVED_DECISION = "approved_decision"
    BUSINESS_RULE = "business_rule"
    CONSTRAINT = "constraint"
    USER_PREFERENCE = "user_preference"
    INTELLIGENCE_REPORT = "intelligence_report"
    AI_RECOMMENDATION = "ai_recommendation"
    ASSUMPTION = "assumption"
    UNKNOWN = "unknown"


class DataSensitivity(str, Enum):
    """Sensitivity classification of architecture evidence."""

    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


# ============================================================
# 3. PROJECT AND SOURCE CONTRACTS
# ============================================================


class ArchitectureProjectContext(ContextModel):
    """Identity of the project being designed."""

    name: str = Field(min_length=1, max_length=500)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Project name cannot be empty.")

        return value


class ArchitectureContextSource(ContextModel):
    """Identity of the source specification."""

    specification_id: int = Field(gt=0)

    specification_version: int = Field(ge=1)

    intake_version: int | None = Field(
        default=None,
        ge=1,
    )

    intelligence_report_version: int | None = Field(
        default=None,
        ge=1,
    )

    requirement_fingerprint: str | None = None

    schema_version: Literal["1.0"] = CONTEXT_SCHEMA_VERSION


# ============================================================
# 4. REQUIREMENT CONTRACT
# ============================================================


class ArchitectureRequirementContext(ContextModel):
    """Approved requirement supplied to architecture generation."""

    # Preserve future requirement metadata without losing it.
    model_config = ConfigDict(
        extra="allow",
        validate_assignment=True,
    )

    requirement_id: str = Field(min_length=1)

    title: str | None = None

    description: str = Field(min_length=1)

    kind: str | None = None

    category: str | None = None

    priority: str | None = None

    acceptance_criteria: list[str] = Field(
        default_factory=list,
    )

    dependencies: list[Any] = Field(
        default_factory=list,
    )

    workflow_ids: list[Any] = Field(
        default_factory=list,
    )

    @field_validator("requirement_id", "description")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(
                "Requirement identifier and description "
                "cannot be empty."
            )

        return value

    @field_validator("requirement_id")
    @classmethod
    def validate_identifier(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError(
                "Requirement identifier contains surrounding "
                "whitespace."
            )

        return value


# ============================================================
# 5. APPROVED DECISION CONTRACT
# ============================================================


class ArchitectureDecisionContext(ContextModel):
    """Previously approved project decision."""

    decision_id: int = Field(gt=0)

    type: Literal["architecture", "technology"]

    description: str = Field(min_length=1)

    reason: str | None = None

    impact: Any = None

    related_requirement_ids: list[Any] = Field(
        default_factory=list,
    )

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        if not value.strip():
            raise ValueError(
                "Decision description cannot be empty."
            )

        return value


# ============================================================
# 6. APPROVED SPECIFICATION CONTRACT
# ============================================================


class ApprovedSpecificationContext(ContextModel):
    """Architecture evidence extracted from an approved SRS."""

    # Preserve specification extensions for future versions.
    model_config = ConfigDict(
        extra="allow",
        validate_assignment=True,
    )

    id: int = Field(gt=0)

    version: int = Field(ge=1)

    intake_version: int | None = Field(
        default=None,
        ge=1,
    )

    intelligence_report_version: int | None = Field(
        default=None,
        ge=1,
    )

    requirement_fingerprint: str | None = None

    # Business context
    project_overview: Any = Field(default_factory=dict)

    business_domain: Any = None

    scope: Any = Field(default_factory=dict)

    user_roles: list[dict[str, Any]] = Field(
        default_factory=list,
    )

    # Requirements and functional context
    requirements: list[ArchitectureRequirementContext]

    requirement_ids: list[str]

    modules: Any = Field(default_factory=list)

    core_features: Any = Field(default_factory=list)

    workflows: Any = Field(default_factory=list)

    business_rules: Any = Field(default_factory=list)

    # Quality attributes
    non_functional_requirements: Any = Field(
        default_factory=list,
    )

    constraints: Any = Field(default_factory=list)

    dependencies: Any = Field(default_factory=list)

    # Data and integration context
    data_entities: Any = Field(default_factory=list)

    external_integrations: Any = Field(
        default_factory=list,
    )

    # Technology context
    technology_preferences: dict[str, Any] = Field(
        default_factory=dict,
    )

    technical_specification: dict[str, Any] = Field(
        default_factory=dict,
    )

    technology_justifications: Any = Field(
        default_factory=list,
    )

    # Risk and assumption context
    assumptions: Any = Field(default_factory=list)

    risks: Any = Field(default_factory=list)

    risk_mitigations: Any = Field(default_factory=list)

    open_decisions: Any = Field(default_factory=list)

    # Evidence and traceability
    approved_intelligence: Any = None

    traceability: Any = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_requirement_integrity(self):
        """Verify consistency of requirement identifiers."""

        actual_ids = [
            requirement.requirement_id
            for requirement in self.requirements
        ]

        if len(actual_ids) != len(set(actual_ids)):
            raise ValueError(
                "Duplicate requirement identifiers detected."
            )

        if len(self.requirement_ids) != len(
            set(self.requirement_ids)
        ):
            raise ValueError(
                "Duplicate source requirement references detected."
            )

        actual_set = set(actual_ids)
        declared_set = set(self.requirement_ids)

        if actual_set != declared_set:

            missing = sorted(declared_set - actual_set)

            unexpected = sorted(actual_set - declared_set)

            raise ValueError(
                "Requirement reference mismatch. "
                f"Missing records: {missing}. "
                f"Unexpected records: {unexpected}."
            )

        return self


# ============================================================
# 7. EXISTING GENERATION INPUT CONTRACT
# ============================================================


class ArchitecturePromptContext(ContextModel):
    """
    Contract matching the existing prompt_context dictionary
    constructed by architecture_generation.py.
    """

    project: ArchitectureProjectContext

    approved_specification: ApprovedSpecificationContext

    approved_project_decisions: list[
        ArchitectureDecisionContext
    ] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_decision_integrity(self):
        decision_ids = [
            decision.decision_id
            for decision in self.approved_project_decisions
        ]

        if len(decision_ids) != len(set(decision_ids)):
            raise ValueError(
                "Duplicate approved project decisions detected."
            )

        return self


# ============================================================
# 8. EVIDENCE PROVENANCE
# ============================================================


class ArchitectureEvidence(ContextModel):
    """Traceable source of architecture information."""

    evidence_id: str = Field(min_length=1)

    evidence_type: EvidenceType

    source_reference: str = Field(min_length=1)

    field_path: str | None = None

    related_requirement_ids: list[str] = Field(
        default_factory=list,
    )

    sensitivity: DataSensitivity = DataSensitivity.UNKNOWN

    description: str = ""


# ============================================================
# 9. STRUCTURED VALIDATION FINDINGS
# ============================================================


class ContextFinding(ContextModel):
    """Actionable finding discovered during context preparation."""

    code: str = Field(min_length=1, max_length=100)

    severity: ContextSeverity

    category: str = Field(min_length=1)

    message: str = Field(min_length=1)

    recommendation: str = ""

    field_path: str | None = None

    related_requirement_ids: list[str] = Field(
        default_factory=list,
    )

    evidence_references: list[str] = Field(
        default_factory=list,
    )

    blocking: bool = False

    review_required: bool = False

    @model_validator(mode="after")
    def validate_severity(self):

        if (
            self.severity == ContextSeverity.CRITICAL
            and not self.blocking
        ):
            raise ValueError(
                "Critical context findings must be blocking."
            )

        return self


# ============================================================
# 10. CONTEXT RESOURCE BUDGET
# ============================================================


class ContextBudget(ContextModel):
    """Resource limits for an AI generation request."""

    provider: str = Field(min_length=1)

    model: str = Field(min_length=1)

    context_window_tokens: int = Field(gt=0)

    reserved_output_tokens: int = Field(gt=0)

    reserved_system_tokens: int = Field(
        default=0,
        ge=0,
    )

    reserved_schema_tokens: int = Field(
        default=0,
        ge=0,
    )

    safety_margin_tokens: int = Field(
        default=0,
        ge=0,
    )

    @computed_field
    @property
    def available_input_tokens(self) -> int:

        return (
            self.context_window_tokens
            - self.reserved_output_tokens
            - self.reserved_system_tokens
            - self.reserved_schema_tokens
            - self.safety_margin_tokens
        )

    @model_validator(mode="after")
    def validate_budget(self):

        if self.available_input_tokens <= 0:
            raise ValueError(
                "No input token capacity remains after "
                "reserved token allocations."
            )

        return self


# ============================================================
# 11. CONTEXT STATISTICS
# ============================================================


class ContextStatistics(ContextModel):
    """Measured characteristics of architecture context."""

    total_requirements: int = Field(default=0, ge=0)

    functional_requirements: int = Field(default=0, ge=0)

    non_functional_requirements: int = Field(
        default=0,
        ge=0,
    )

    other_requirements: int = Field(default=0, ge=0)

    approved_decisions: int = Field(default=0, ge=0)

    evidence_count: int = Field(default=0, ge=0)

    missing_acceptance_criteria: int = Field(
        default=0,
        ge=0,
    )

    serialized_characters: int = Field(default=0, ge=0)

    serialized_bytes: int = Field(default=0, ge=0)

    estimated_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    measured_tokens: int | None = Field(
        default=None,
        ge=0,
    )

    preparation_time_ms: float | None = Field(
        default=None,
        ge=0,
    )

    @model_validator(mode="after")
    def validate_statistics(self):

        classified = (
            self.functional_requirements
            + self.non_functional_requirements
            + self.other_requirements
        )

        if classified != self.total_requirements:
            raise ValueError(
                "Requirement statistics are inconsistent."
            )

        if (
            self.missing_acceptance_criteria
            > self.total_requirements
        ):
            raise ValueError(
                "Missing acceptance criteria count exceeds "
                "the total requirement count."
            )

        return self


# ============================================================
# 12. CONTEXT DIAGNOSTICS
# ============================================================


class ContextDiagnostics(ContextModel):
    """Readiness and validation report."""

    statistics: ContextStatistics = Field(
        default_factory=ContextStatistics,
    )

    findings: list[ContextFinding] = Field(
        default_factory=list,
    )

    @computed_field
    @property
    def readiness(self) -> ContextReadiness:

        if any(
            finding.blocking
            for finding in self.findings
        ):
            return ContextReadiness.BLOCKED

        if any(
            finding.review_required
            or finding.severity == ContextSeverity.ERROR
            for finding in self.findings
        ):
            return ContextReadiness.REVIEW_REQUIRED

        if any(
            finding.severity == ContextSeverity.WARNING
            for finding in self.findings
        ):
            return ContextReadiness.READY_WITH_WARNINGS

        return ContextReadiness.READY

    @computed_field
    @property
    def blocking_count(self) -> int:

        return sum(
            1
            for finding in self.findings
            if finding.blocking
        )

    @computed_field
    @property
    def warning_count(self) -> int:

        return sum(
            1
            for finding in self.findings
            if finding.severity == ContextSeverity.WARNING
        )


# ============================================================
# 13. PREPARED ARCHITECTURE CONTEXT
# ============================================================


class ArchitectureContext(ContextModel):
    """Authoritative prepared context for architecture generation."""

    schema_version: Literal["1.0"] = CONTEXT_SCHEMA_VERSION

    project: ArchitectureProjectContext

    source: ArchitectureContextSource

    specification: ApprovedSpecificationContext

    approved_decisions: list[
        ArchitectureDecisionContext
    ] = Field(default_factory=list)

    evidence: list[ArchitectureEvidence] = Field(
        default_factory=list,
    )

    fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$",
    )

    diagnostics: ContextDiagnostics

    @model_validator(mode="after")
    def validate_source_consistency(self):

        if self.source.specification_id != self.specification.id:
            raise ValueError(
                "Context source specification ID mismatch."
            )

        if (
            self.source.specification_version
            != self.specification.version
        ):
            raise ValueError(
                "Context source specification version mismatch."
            )

        if (
            self.source.requirement_fingerprint
            != self.specification.requirement_fingerprint
        ):
            raise ValueError(
                "Source requirement fingerprint mismatch."
            )

        evidence_ids = [
            item.evidence_id
            for item in self.evidence
        ]

        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError(
                "Duplicate architecture evidence identifiers."
            )

        return self


# ============================================================
# 14. GENERATION PROFILE CONTRACT
# ============================================================


class ArchitectureProfileContext(ContextModel):
    """Context prepared for a specific generation stage."""

    profile: ContextProfile

    source: ArchitectureContextSource

    source_context_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$",
    )

    payload: dict[str, Any]

    included_requirement_ids: list[str] = Field(
        default_factory=list,
    )

    omitted_requirement_ids: list[str] = Field(
        default_factory=list,
    )

    omission_reasons: dict[str, str] = Field(
        default_factory=dict,
    )

    budget: ContextBudget | None = None

    diagnostics: ContextDiagnostics

    @model_validator(mode="after")
    def validate_requirement_selection(self):

        included = set(self.included_requirement_ids)

        omitted = set(self.omitted_requirement_ids)

        if len(included) != len(self.included_requirement_ids):
            raise ValueError(
                "Duplicate included requirement identifiers."
            )

        if len(omitted) != len(self.omitted_requirement_ids):
            raise ValueError(
                "Duplicate omitted requirement identifiers."
            )

        if included.intersection(omitted):
            raise ValueError(
                "A requirement cannot be both included and omitted."
            )

        if set(self.omission_reasons) != omitted:
            raise ValueError(
                "Every omitted requirement must have a reason."
            )

        if any(
            not reason.strip()
            for reason in self.omission_reasons.values()
        ):
            raise ValueError(
                "Requirement omission reasons cannot be empty."
            )

        if self.profile == ContextProfile.FULL and omitted:
            raise ValueError(
                "Full architecture context cannot omit requirements."
            )

        return self