"""Architecture context budgeting and provider governance.

Controls architecture generation payloads before AI execution.

Model capacity must be supplied by trusted application
configuration or verified provider metadata.

This module does not silently truncate approved requirements,
authorize cloud disclosure or execute AI requests.
"""

import hashlib
import json

from enum import Enum
from typing import Any, Callable, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    model_validator,
)


BUDGET_ENGINE_VERSION = "1.0.0"


# ============================================================
# 1. CLASSIFICATIONS
# ============================================================


class ProviderType(str, Enum):

    OLLAMA = "ollama"
    GEMINI = "gemini"


class ExecutionMode(str, Enum):

    LOCAL = "local"
    GEMINI = "gemini"
    HYBRID = "hybrid"


class TokenMeasurementMethod(str, Enum):

    PROVIDER = "provider"
    TOKENIZER = "tokenizer"
    ESTIMATED = "estimated"


class BudgetStatus(str, Enum):

    ACCEPTED = "accepted"
    REJECTED = "rejected"


class DisclosureStatus(str, Enum):

    LOCAL_ONLY = "local_only"
    CLOUD_AUTHORIZED = "cloud_authorized"
    CLOUD_DENIED = "cloud_denied"


class BudgetFailureCode(str, Enum):

    CONTEXT_OVERFLOW = "context_overflow"

    OUTPUT_LIMIT_EXCEEDED = "output_limit_exceeded"

    UNKNOWN_MODEL_CAPACITY = "unknown_model_capacity"

    TOKEN_MEASUREMENT_REQUIRED = "token_measurement_required"

    INVALID_TOKEN_MEASUREMENT = "invalid_token_measurement"

    CLOUD_DISCLOSURE_DENIED = "cloud_disclosure_denied"

    PROVIDER_POLICY_MISMATCH = "provider_policy_mismatch"

    PAYLOAD_TOO_LARGE = "payload_too_large"

    REQUIRED_EVIDENCE_MISSING = "required_evidence_missing"


# ============================================================
# 2. BASE MODEL
# ============================================================


class BudgetModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


# ============================================================
# 3. MODEL CAPACITY CONTRACT
# ============================================================


class ModelCapacity(BudgetModel):

    provider: ProviderType

    model: str = Field(min_length=1)

    context_window_tokens: int = Field(gt=0)

    maximum_output_tokens: int = Field(gt=0)

    capacity_source: str = Field(min_length=1)

    capacity_verified: bool = False

    shared_context_window: bool = True

    @model_validator(mode="after")
    def validate_capacity(self):

        if (

            self.shared_context_window

            and self.maximum_output_tokens
            >= self.context_window_tokens
        ):

            raise ValueError(
                "Output capacity must be smaller than "
                "the shared context window."
            )

        return self


# ============================================================
# 4. BUDGET CONFIGURATION
# ============================================================


class BudgetConfiguration(BudgetModel):

    requested_output_tokens: int = Field(gt=0)

    safety_margin_tokens: int = Field(
        default=512,
        ge=0,
    )

    protocol_overhead_tokens: int = Field(
        default=256,
        ge=0,
    )

    maximum_payload_bytes: int = Field(
        default=100_000,
        gt=0,
    )

    require_verified_capacity: bool = True

    allow_estimated_tokens: bool = False


# ============================================================
# 5. DISCLOSURE AUTHORIZATION
# ============================================================


class DisclosureAuthorization(BudgetModel):

    project_id: int = Field(gt=0)

    operation: str = Field(min_length=1)

    provider: ProviderType

    model: str = Field(min_length=1)

    payload_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    authorization_reference: str = Field(
        min_length=1
    )

    authorized: bool = False


# ============================================================
# 6. PROVIDER EXECUTION POLICY
# ============================================================


class ArchitectureProviderPolicy(BudgetModel):

    mode: ExecutionMode

    provider: ProviderType

    cloud_enabled: bool

    allow_cloud_fallback: bool

    @computed_field
    @property
    def cloud_execution_possible(self) -> bool:

        return (

            self.provider == ProviderType.GEMINI

            or self.mode in {

                ExecutionMode.GEMINI,

                ExecutionMode.HYBRID,
            }

            or self.cloud_enabled

            or self.allow_cloud_fallback
        )


# ============================================================
# 7. TOKEN MEASUREMENT
# ============================================================


class TokenMeasurement(BudgetModel):

    system_tokens: int = Field(ge=0)

    prompt_tokens: int = Field(ge=0)

    schema_tokens: int = Field(ge=0)

    method: TokenMeasurementMethod

    measurement_source: str = Field(min_length=1)

    @computed_field
    @property
    def total_input_tokens(self) -> int:

        return (

            self.system_tokens

            + self.prompt_tokens

            + self.schema_tokens
        )


# ============================================================
# 8. BUDGET FINDING
# ============================================================


class BudgetFinding(BudgetModel):

    code: BudgetFailureCode

    message: str = Field(min_length=1)

    recommendation: str = Field(min_length=1)


# ============================================================
# 9. BUDGET REPORT
# ============================================================


class ArchitectureBudgetReport(BudgetModel):

    version: str = BUDGET_ENGINE_VERSION

    project_id: int = Field(gt=0)

    operation: str

    provider: ProviderType

    model: str

    status: BudgetStatus

    disclosure_status: DisclosureStatus

    context_window_tokens: int = Field(gt=0)

    shared_context_window: bool

    requested_output_tokens: int = Field(gt=0)

    maximum_output_tokens: int = Field(gt=0)

    safety_margin_tokens: int = Field(ge=0)

    protocol_overhead_tokens: int = Field(ge=0)

    measurement: TokenMeasurement | None = None

    payload_bytes: int = Field(ge=0)

    payload_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    findings: tuple[BudgetFinding, ...] = ()

    @computed_field
    @property
    def reserved_tokens(self) -> int:

        output_reservation = (

            self.requested_output_tokens

            if self.shared_context_window

            else 0
        )

        return (

            output_reservation

            + self.safety_margin_tokens

            + self.protocol_overhead_tokens
        )

    @computed_field
    @property
    def available_input_tokens(self) -> int:

        return max(

            0,

            self.context_window_tokens
            - self.reserved_tokens,
        )

    @computed_field
    @property
    def remaining_input_tokens(self) -> int | None:

        if self.measurement is None:

            return None

        return (

            self.available_input_tokens

            - self.measurement.total_input_tokens
        )

    @computed_field
    @property
    def input_utilization_percentage(self) -> float | None:

        if self.measurement is None:

            return None

        if self.available_input_tokens <= 0:

            return None

        return round(

            self.measurement.total_input_tokens

            / self.available_input_tokens

            * 100,

            2,
        )

    @model_validator(mode="after")
    def validate_report(self):

        if self.status == BudgetStatus.ACCEPTED:

            if self.findings:

                raise ValueError(
                    "Accepted budget cannot contain "
                    "blocking findings."
                )

            if self.measurement is None:

                raise ValueError(
                    "Accepted budget requires "
                    "token measurement."
                )

            if self.disclosure_status == DisclosureStatus.CLOUD_DENIED:

                raise ValueError(
                    "Unauthorized disclosure "
                    "cannot be accepted."
                )

            if self.requested_output_tokens > self.maximum_output_tokens:

                raise ValueError(
                    "Accepted budget exceeds output capacity."
                )

            if self.remaining_input_tokens < 0:

                raise ValueError(
                    "Accepted budget exceeds context capacity."
                )

        if self.status == BudgetStatus.REJECTED:

            if not self.findings:

                raise ValueError(
                    "Rejected budget requires findings."
                )

        return self


# ============================================================
# 10. ERROR CONTRACT
# ============================================================


class ArchitectureBudgetError(ValueError):

    def __init__(
        self,
        report: ArchitectureBudgetReport,
    ):

        self.report = report

        messages = [

            finding.message

            for finding in report.findings
        ]

        super().__init__(

            "Architecture context rejected: "

            + "; ".join(messages)
        )


# ============================================================
# 11. SERIALIZATION AND FINGERPRINTING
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


def build_payload_fingerprint(
    system_prompt: str,
    user_prompt: str,
    response_schema: dict,
) -> str:

    return fingerprint({

        "system_prompt": system_prompt,

        "user_prompt": user_prompt,

        "response_schema": response_schema,
    })


# ============================================================
# 12. PAYLOAD SIZE MEASUREMENT
# ============================================================


def measure_payload_bytes(
    system_prompt: str,
    user_prompt: str,
    response_schema: dict,
) -> int:

    schema_text = canonical_json(
        response_schema
    )

    return (

        len(system_prompt.encode("utf-8"))

        + len(user_prompt.encode("utf-8"))

        + len(schema_text.encode("utf-8"))
    )


# ============================================================
# 13. PROVIDER POLICY ADAPTER
# ============================================================


def normalize_provider_policy(
    provider,
) -> ArchitectureProviderPolicy:
    """Adapt ORBIT's existing provider policy."""

    provider_name = str(
        provider.provider
    ).strip().casefold()

    if provider_name in {"ollama", "local"}:

        provider_type = ProviderType.OLLAMA

    elif provider_name == "gemini":

        provider_type = ProviderType.GEMINI

    else:

        raise ValueError(
            f"Unsupported architecture provider: {provider_name}"
        )

    mode = provider.policy.mode

    if isinstance(mode, Enum):

        mode = mode.value

    mode = str(mode).strip().casefold()

    return ArchitectureProviderPolicy(

        mode=ExecutionMode(mode),

        provider=provider_type,

        cloud_enabled=provider.policy.cloud_enabled,

        allow_cloud_fallback=(
            provider.policy.allow_cloud_fallback
        ),
    )


# ============================================================
# 14. DISCLOSURE VALIDATION
# ============================================================


def evaluate_disclosure(
    policy: ArchitectureProviderPolicy,
    capacity: ModelCapacity,
    project_id: int,
    operation: str,
    payload_fingerprint: str,
    authorization: DisclosureAuthorization | None,
) -> DisclosureStatus:

    # Local execution is accepted only when
    # cloud execution and fallback are disabled.

    if not policy.cloud_execution_possible:

        if (

            policy.mode == ExecutionMode.LOCAL

            and policy.provider == ProviderType.OLLAMA
        ):

            return DisclosureStatus.LOCAL_ONLY

        return DisclosureStatus.CLOUD_DENIED

    # Hybrid and cloud fallback are intentionally denied
    # until every possible destination has its own budget
    # and disclosure authorization.

    if (

        policy.mode == ExecutionMode.HYBRID

        or policy.allow_cloud_fallback
    ):

        return DisclosureStatus.CLOUD_DENIED

    if (

        policy.mode != ExecutionMode.GEMINI

        or policy.provider != ProviderType.GEMINI

        or not policy.cloud_enabled
    ):

        return DisclosureStatus.CLOUD_DENIED

    if authorization is None:

        return DisclosureStatus.CLOUD_DENIED

    if not authorization.authorized:

        return DisclosureStatus.CLOUD_DENIED

    if authorization.project_id != project_id:

        return DisclosureStatus.CLOUD_DENIED

    if authorization.operation != operation:

        return DisclosureStatus.CLOUD_DENIED

    if authorization.provider != capacity.provider:

        return DisclosureStatus.CLOUD_DENIED

    if authorization.model != capacity.model:

        return DisclosureStatus.CLOUD_DENIED

    if (

        authorization.payload_fingerprint

        != payload_fingerprint
    ):

        return DisclosureStatus.CLOUD_DENIED

    return DisclosureStatus.CLOUD_AUTHORIZED


# ============================================================
# 15. TOKEN MEASUREMENT ADAPTER
# ============================================================


TokenCounter = Callable[[str], int]


def measure_tokens(
    system_prompt: str,
    user_prompt: str,
    response_schema: dict,
    *,
    counter: TokenCounter,
    method: Literal[
        TokenMeasurementMethod.PROVIDER,
        TokenMeasurementMethod.TOKENIZER,
    ],
    measurement_source: str,
) -> TokenMeasurement:
    """Measure using a trusted model-compatible counter.

    The caller is responsible for ensuring that the
    counter matches the selected provider and model.
    """

    schema_text = canonical_json(
        response_schema
    )

    counts = [

        counter(system_prompt),

        counter(user_prompt),

        counter(schema_text),
    ]

    for count in counts:

        if (

            isinstance(count, bool)

            or not isinstance(count, int)

            or count < 0
        ):

            raise ValueError(
                "Token counter returned an invalid value."
            )

    return TokenMeasurement(

        system_tokens=counts[0],

        prompt_tokens=counts[1],

        schema_tokens=counts[2],

        method=method,

        measurement_source=measurement_source,
    )


# ============================================================
# 16. CONSERVATIVE ESTIMATION
# ============================================================


def estimate_tokens(
    system_prompt: str,
    user_prompt: str,
    response_schema: dict,
) -> TokenMeasurement:
    """Estimate using UTF-8 byte counts.

    This is intentionally pessimistic for many common
    tokenizers, but it is not a universal token bound.

    Estimated measurements are rejected by default.
    """

    schema_text = canonical_json(
        response_schema
    )

    return TokenMeasurement(

        system_tokens=len(
            system_prompt.encode("utf-8")
        ),

        prompt_tokens=len(
            user_prompt.encode("utf-8")
        ),

        schema_tokens=len(
            schema_text.encode("utf-8")
        ),

        method=TokenMeasurementMethod.ESTIMATED,

        measurement_source="utf8_byte_estimate",
    )


# ============================================================
# 17. MAIN CONTEXT BUDGET EVALUATION
# ============================================================


def evaluate_context_budget(
    *,
    project_id: int,
    operation: str,
    capacity: ModelCapacity,
    configuration: BudgetConfiguration,
    policy: ArchitectureProviderPolicy,
    system_prompt: str,
    user_prompt: str,
    response_schema: dict,
    measurement: TokenMeasurement | None = None,
    authorization: DisclosureAuthorization | None = None,
) -> ArchitectureBudgetReport:

    if project_id <= 0:

        raise ValueError(
            "Invalid project identifier."
        )

    if not operation.strip():

        raise ValueError(
            "Architecture operation is required."
        )

    findings = []

    payload_fingerprint = build_payload_fingerprint(

        system_prompt,

        user_prompt,

        response_schema,
    )

    payload_bytes = measure_payload_bytes(

        system_prompt,

        user_prompt,

        response_schema,
    )

    disclosure_status = evaluate_disclosure(

        policy,

        capacity,

        project_id,

        operation,

        payload_fingerprint,

        authorization,
    )

    # Check 1: Provider consistency.

    if policy.provider != capacity.provider:

        findings.append(

            BudgetFinding(

                code=(
                    BudgetFailureCode.PROVIDER_POLICY_MISMATCH
                ),

                message=(
                    "Provider policy does not match "
                    "the model capacity configuration."
                ),

                recommendation=(
                    "Load capacity for the selected provider."
                ),
            )
        )

    # Check 2: Model capacity verification.

    if (

        configuration.require_verified_capacity

        and not capacity.capacity_verified
    ):

        findings.append(

            BudgetFinding(

                code=(
                    BudgetFailureCode.UNKNOWN_MODEL_CAPACITY
                ),

                message=(
                    "Model context capacity is not verified."
                ),

                recommendation=(
                    "Verify the effective runtime model "
                    "context window before generation."
                ),
            )
        )

    # Check 3: Disclosure authorization.

    if disclosure_status == DisclosureStatus.CLOUD_DENIED:

        findings.append(

            BudgetFinding(

                code=(
                    BudgetFailureCode.CLOUD_DISCLOSURE_DENIED
                ),

                message=(
                    "Cloud disclosure is not authorized "
                    "for this architecture payload."
                ),

                recommendation=(
                    "Use strict local execution or obtain "
                    "payload-specific cloud authorization."
                ),
            )
        )

    # Check 4: Payload size.

    if payload_bytes > configuration.maximum_payload_bytes:

        findings.append(

            BudgetFinding(

                code=BudgetFailureCode.PAYLOAD_TOO_LARGE,

                message=(
                    "Architecture payload exceeds "
                    "the configured byte limit."
                ),

                recommendation=(
                    "Partition the operation without "
                    "removing mandatory evidence."
                ),
            )
        )

    # Check 5: Output capacity.

    if (

        configuration.requested_output_tokens

        > capacity.maximum_output_tokens
    ):

        findings.append(

            BudgetFinding(

                code=(
                    BudgetFailureCode.OUTPUT_LIMIT_EXCEEDED
                ),

                message=(
                    "Requested output tokens exceed "
                    "the configured model output capacity."
                ),

                recommendation=(
                    "Use a smaller structured output "
                    "or a suitable model."
                ),
            )
        )

    # Check 6: Token measurement availability.

    if measurement is None:

        if configuration.allow_estimated_tokens:

            measurement = estimate_tokens(

                system_prompt,

                user_prompt,

                response_schema,
            )

        else:

            findings.append(

                BudgetFinding(

                    code=(
                        BudgetFailureCode.TOKEN_MEASUREMENT_REQUIRED
                    ),

                    message=(
                        "Model-compatible token "
                        "measurement is required."
                    ),

                    recommendation=(
                        "Configure a trusted token counter."
                    ),
                )
            )

    # Check 7: Estimated token policy.

    if (

        measurement is not None

        and measurement.method
        == TokenMeasurementMethod.ESTIMATED

        and not configuration.allow_estimated_tokens
    ):

        findings.append(

            BudgetFinding(

                code=(
                    BudgetFailureCode.TOKEN_MEASUREMENT_REQUIRED
                ),

                message=(
                    "Estimated token measurements "
                    "are disabled."
                ),

                recommendation=(
                    "Use a model-compatible tokenizer "
                    "or provider token measurement."
                ),
            )
        )

    # Check 8: Context window capacity.

    output_reservation = (

        configuration.requested_output_tokens

        if capacity.shared_context_window

        else 0
    )

    reserved_tokens = (

        output_reservation

        + configuration.safety_margin_tokens

        + configuration.protocol_overhead_tokens
    )

    available_input_tokens = (

        capacity.context_window_tokens

        - reserved_tokens
    )

    if (

        available_input_tokens <= 0

        or (

            measurement is not None

            and measurement.total_input_tokens
            > available_input_tokens
        )
    ):

        findings.append(

            BudgetFinding(

                code=BudgetFailureCode.CONTEXT_OVERFLOW,

                message=(
                    "Architecture input and reserved tokens "
                    "exceed the configured context budget."
                ),

                recommendation=(
                    "Split the architecture operation "
                    "into smaller bounded stages."
                ),
            )
        )

    status = (

        BudgetStatus.REJECTED

        if findings

        else BudgetStatus.ACCEPTED
    )

    return ArchitectureBudgetReport(

        project_id=project_id,

        operation=operation,

        provider=capacity.provider,

        model=capacity.model,

        status=status,

        disclosure_status=disclosure_status,

        context_window_tokens=(
            capacity.context_window_tokens
        ),

        shared_context_window=(
            capacity.shared_context_window
        ),

        requested_output_tokens=(
            configuration.requested_output_tokens
        ),

        maximum_output_tokens=(
            capacity.maximum_output_tokens
        ),

        safety_margin_tokens=(
            configuration.safety_margin_tokens
        ),

        protocol_overhead_tokens=(
            configuration.protocol_overhead_tokens
        ),

        measurement=measurement,

        payload_bytes=payload_bytes,

        payload_fingerprint=payload_fingerprint,

        findings=tuple(findings),
    )


# ============================================================
# 18. ENFORCE BUDGET DECISION
# ============================================================


def require_accepted_budget(
    report: ArchitectureBudgetReport,
) -> ArchitectureBudgetReport:

    if report.status != BudgetStatus.ACCEPTED:

        raise ArchitectureBudgetError(
            report
        )

    return report


# ============================================================
# 19. REQUIRED EVIDENCE PRESERVATION
# ============================================================


def validate_requirement_preservation(
    required_requirement_ids: set[str],
    supplied_requirement_ids: list[str],
) -> None:
    """Validate requirement coverage before generation.

    The caller must derive supplied IDs from the actual
    payload, not from a separate unverified declaration.
    """

    supplied_ids = set(
        supplied_requirement_ids
    )

    if len(supplied_ids) != len(supplied_requirement_ids):

        raise ValueError(
            "Generation payload contains duplicate "
            "requirement identifiers."
        )

    missing_ids = (

        required_requirement_ids

        - supplied_ids
    )

    if missing_ids:

        raise ValueError(

            "Mandatory architecture requirements missing: "

            + ", ".join(sorted(missing_ids))
        )


# ============================================================
# 20. OPTIONAL CONTEXT REDUCTION
# ============================================================


def remove_optional_context_fields(
    payload: dict[str, Any],
    *,
    optional_fields: tuple[str, ...],
    protected_fields: tuple[str, ...],
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Remove explicitly designated optional top-level fields.

    This function never summarizes or truncates evidence.
    The caller must validate the reduced payload and
    recompute its budget and disclosure authorization.
    """

    protected = set(
        protected_fields
    )

    optional = set(
        optional_fields
    )

    if protected.intersection(optional):

        raise ValueError(
            "Protected fields cannot be designated optional."
        )

    missing_protected = protected - set(payload)

    if missing_protected:

        raise ValueError(
            "Protected context fields are missing."
        )

    reduced_payload = {

        key: value

        for key, value in payload.items()

        if key not in optional
    }

    removed_fields = tuple(

        sorted(

            key

            for key in payload

            if key in optional
        )
    )

    return reduced_payload, removed_fields


# ============================================================
# 21. OPERATIONAL DIAGNOSTICS
# ============================================================


def summarize_context_budget(
    report: ArchitectureBudgetReport,
) -> dict[str, Any]:

    return {

        "version": report.version,

        "operation": report.operation,

        "provider": report.provider.value,

        "model": report.model,

        "status": report.status.value,

        "disclosure_status": (
            report.disclosure_status.value
        ),

        "context_window_tokens": (
            report.context_window_tokens
        ),

        "available_input_tokens": (
            report.available_input_tokens
        ),

        "requested_output_tokens": (
            report.requested_output_tokens
        ),

        "measured_input_tokens": (

            report.measurement.total_input_tokens

            if report.measurement

            else None
        ),

        "measurement_method": (

            report.measurement.method.value

            if report.measurement

            else None
        ),

        "remaining_input_tokens": (
            report.remaining_input_tokens
        ),

        "input_utilization_percentage": (
            report.input_utilization_percentage
        ),

        "payload_bytes": report.payload_bytes,

        "payload_fingerprint": (
            report.payload_fingerprint
        ),

        "failure_codes": [

            finding.code.value

            for finding in report.findings
        ],
    }


# ============================================================
# 22. ENGINE DIAGNOSTICS
# ============================================================


def get_context_budget_engine_summary() -> dict[str, Any]:

    return {

        "version": BUDGET_ENGINE_VERSION,

        "supported_providers": [

            provider.value

            for provider in ProviderType
        ],

        "supported_execution_modes": [

            mode.value

            for mode in ExecutionMode
        ],

        "model_capacity_validation": True,

        "input_token_budgeting": True,

        "output_token_reservation": True,

        "schema_overhead_accounting": True,

        "payload_fingerprinting": True,

        "payload_specific_disclosure": True,

        "requirement_preservation_validation": True,

        "estimated_tokens_enabled_by_default": False,

        "hybrid_execution_enabled": False,

        "automatic_requirement_truncation": False,

        "requires_database": False,

        "executes_ai_requests": False,
    }