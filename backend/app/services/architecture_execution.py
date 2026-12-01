"""Bounded architecture execution and checkpoint management.

Provides deterministic execution control for architecture
intelligence operations.

Responsibilities:
- Stage dependency validation
- Context budget enforcement
- Execution deadlines
- Bounded retries
- Checkpoint recovery
- Structured output validation
- Execution diagnostics

Does not independently approve architecture decisions.
"""

import asyncio
import hashlib
import json
import time

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Awaitable, Callable

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.services.architecture_context_budget import (
    ArchitectureBudgetReport,
    require_accepted_budget,
    build_payload_fingerprint,
)


EXECUTION_ENGINE_VERSION = "1.0.0"


# ============================================================
# 1. EXECUTION CLASSIFICATIONS
# ============================================================


class ArchitectureStage(str, Enum):

    CONTEXT = "context"

    PRINCIPLES = "principles"

    DRIVERS = "drivers"

    QUALITY_ANALYSIS = "quality_analysis"

    QUALITY_REFINEMENT = "quality_refinement"

    STRATEGY_ANALYSIS = "strategy_analysis"

    STRATEGY_EVALUATION = "strategy_evaluation"

    CORE_ARCHITECTURE = "core_architecture"

    DETAILED_ARCHITECTURE = "detailed_architecture"

    ARCHITECTURE_ASSURANCE = "architecture_assurance"

    ARCHITECTURE_ARTIFACTS = "architecture_artifacts"

    FINAL_VALIDATION = "final_validation"


class ExecutionStatus(str, Enum):

    PENDING = "pending"

    RUNNING = "running"

    COMPLETED = "completed"

    FAILED = "failed"

    TIMED_OUT = "timed_out"

    CANCELLED = "cancelled"

    RESTORED = "restored"


class FailureCategory(str, Enum):

    TIMEOUT = "timeout"

    TRANSIENT_PROVIDER = "transient_provider"

    PROVIDER_QUOTA = "provider_quota"

    PROVIDER_AUTHORIZATION = "provider_authorization"

    INVALID_OUTPUT = "invalid_output"

    BUDGET_REJECTED = "budget_rejected"

    DEPENDENCY_FAILED = "dependency_failed"

    CHECKPOINT_INVALID = "checkpoint_invalid"

    UNKNOWN = "unknown"


# ============================================================
# 2. BASE MODEL
# ============================================================


class ExecutionModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


# ============================================================
# 3. EXECUTION CONFIGURATION
# ============================================================


class ExecutionConfiguration(ExecutionModel):

    maximum_attempts: int = Field(
        default=2,
        ge=1,
        le=5,
    )

    attempt_timeout_seconds: float = Field(
        default=120,
        gt=0,
    )

    stage_timeout_seconds: float = Field(
        default=300,
        gt=0,
    )

    retry_delay_seconds: float = Field(
        default=2,
        ge=0,
    )

    maximum_retry_delay_seconds: float = Field(
        default=15,
        ge=0,
    )

    checkpoint_enabled: bool = True

    @model_validator(mode="after")
    def validate_configuration(self):

        if (
            self.attempt_timeout_seconds
            > self.stage_timeout_seconds
        ):

            raise ValueError(
                "Attempt timeout cannot exceed "
                "the stage timeout."
            )

        if (
            self.retry_delay_seconds
            > self.maximum_retry_delay_seconds
        ):

            raise ValueError(
                "Initial retry delay exceeds "
                "the maximum retry delay."
            )

        return self


# ============================================================
# 4. EXECUTION IDENTITY
# ============================================================


class ExecutionIdentity(ExecutionModel):

    project_id: int = Field(gt=0)

    specification_id: int = Field(gt=0)

    specification_version: int = Field(ge=1)

    source_context_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    provider: str = Field(min_length=1)

    model: str = Field(min_length=1)

    provider_configuration_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )


# ============================================================
# 5. STAGE REQUEST
# ============================================================


class StageRequest(ExecutionModel):

    stage: ArchitectureStage

    operation: str = Field(min_length=1)

    implementation_version: str = Field(min_length=1)

    system_prompt: str

    user_prompt: str

    response_schema: dict[str, Any]

    requested_output_tokens: int = Field(gt=0)

    dependency_fingerprints: dict[str, str] = Field(
        default_factory=dict
    )


# ============================================================
# 6. EXECUTION FAILURE
# ============================================================


class ExecutionFailure(ExecutionModel):

    category: FailureCategory

    message: str

    retryable: bool = False

    retry_after_seconds: float | None = Field(
        default=None,
        ge=0,
    )


# ============================================================
# 7. ATTEMPT RECORD
# ============================================================


class ExecutionAttempt(ExecutionModel):

    attempt_number: int = Field(ge=1)

    status: ExecutionStatus

    started_at: datetime

    completed_at: datetime

    duration_ms: float = Field(ge=0)

    failure: ExecutionFailure | None = None


# ============================================================
# 8. CHECKPOINT CONTRACT
# ============================================================


class ArchitectureCheckpoint(ExecutionModel):

    version: str = EXECUTION_ENGINE_VERSION

    checkpoint_key: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    identity: ExecutionIdentity

    stage: ArchitectureStage

    operation: str

    implementation_version: str

    payload_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    output_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    dependency_fingerprints: dict[str, str]

    output: dict[str, Any]

    created_at: datetime


# ============================================================
# 9. EXECUTION RESULT
# ============================================================


class StageExecutionResult(ExecutionModel):

    stage: ArchitectureStage

    operation: str

    status: ExecutionStatus

    checkpoint_key: str

    output: dict[str, Any] | None = None

    output_fingerprint: str | None = None

    attempts: tuple[ExecutionAttempt, ...] = ()

    failure: ExecutionFailure | None = None

    checkpoint_restored: bool = False

    checkpoint_saved: bool = False

    checkpoint_warning: str | None = None

    processing_time_ms: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_result(self):

        successful_statuses = {

            ExecutionStatus.COMPLETED,

            ExecutionStatus.RESTORED,
        }

        if self.status in successful_statuses:

            if self.output is None:

                raise ValueError(
                    "Successful execution requires output."
                )

            if self.output_fingerprint is None:

                raise ValueError(
                    "Successful execution requires "
                    "an output fingerprint."
                )

            if self.failure is not None:

                raise ValueError(
                    "Successful execution cannot "
                    "contain a terminal failure."
                )

        if self.checkpoint_restored:

            if self.status != ExecutionStatus.RESTORED:

                raise ValueError(
                    "Restored checkpoints require "
                    "restored execution status."
                )

        return self


# ============================================================
# 10. EXECUTION ERROR
# ============================================================


class ArchitectureExecutionError(ValueError):

    pass


# ============================================================
# 11. STAGE DEPENDENCY REGISTRY
# ============================================================


STAGE_DEPENDENCIES = {

    ArchitectureStage.CONTEXT: (),

    ArchitectureStage.PRINCIPLES: (

        ArchitectureStage.CONTEXT,
    ),

    ArchitectureStage.DRIVERS: (

        ArchitectureStage.CONTEXT,
    ),

    ArchitectureStage.QUALITY_ANALYSIS: (

        ArchitectureStage.DRIVERS,
    ),

    ArchitectureStage.QUALITY_REFINEMENT: (

        ArchitectureStage.QUALITY_ANALYSIS,
    ),

    ArchitectureStage.STRATEGY_ANALYSIS: (

        ArchitectureStage.PRINCIPLES,

        ArchitectureStage.DRIVERS,

        ArchitectureStage.QUALITY_ANALYSIS,
    ),

    ArchitectureStage.STRATEGY_EVALUATION: (

        ArchitectureStage.STRATEGY_ANALYSIS,

        ArchitectureStage.QUALITY_REFINEMENT,
    ),

    ArchitectureStage.CORE_ARCHITECTURE: (

        ArchitectureStage.STRATEGY_EVALUATION,
    ),

    ArchitectureStage.DETAILED_ARCHITECTURE: (

        ArchitectureStage.CORE_ARCHITECTURE,
    ),

    ArchitectureStage.ARCHITECTURE_ASSURANCE: (

        ArchitectureStage.DETAILED_ARCHITECTURE,
    ),

    ArchitectureStage.ARCHITECTURE_ARTIFACTS: (

        ArchitectureStage.ARCHITECTURE_ASSURANCE,
    ),

    ArchitectureStage.FINAL_VALIDATION: (

        ArchitectureStage.ARCHITECTURE_ARTIFACTS,
    ),
}


# ============================================================
# 12. SERIALIZATION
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


def utc_now() -> datetime:

    return datetime.now(timezone.utc)


def elapsed_ms(started: float) -> float:

    return round(

        (time.perf_counter() - started) * 1000,

        2,
    )


# ============================================================
# 13. CHECKPOINT KEY GENERATION
# ============================================================


def build_checkpoint_key(
    identity: ExecutionIdentity,
    request: StageRequest,
) -> str:

    return fingerprint({

        "engine_version": EXECUTION_ENGINE_VERSION,

        "identity": identity.model_dump(mode="json"),

        "stage": request.stage.value,

        "operation": request.operation,

        "implementation_version": (
            request.implementation_version
        ),

        "payload_fingerprint": build_payload_fingerprint(

            request.system_prompt,

            request.user_prompt,

            request.response_schema,
        ),

        "requested_output_tokens": (
            request.requested_output_tokens
        ),

        "dependency_fingerprints": (
            request.dependency_fingerprints
        ),
    })


# ============================================================
# 14. STAGE DEPENDENCY VALIDATION
# ============================================================


def validate_stage_dependencies(
    request: StageRequest,
) -> None:

    required_stages = STAGE_DEPENDENCIES[
        request.stage
    ]

    required_names = {

        stage.value

        for stage in required_stages
    }

    supplied_names = set(
        request.dependency_fingerprints
    )

    missing = required_names - supplied_names

    if missing:

        raise ArchitectureExecutionError(

            "Missing architecture stage dependencies: "

            + ", ".join(sorted(missing))
        )

    for stage_name, value in (
        request.dependency_fingerprints.items()
    ):

        try:

            ArchitectureStage(stage_name)

        except ValueError as error:

            raise ArchitectureExecutionError(
                "Unknown architecture stage dependency."
            ) from error

        if (

            len(value) != 64

            or any(
                character not in "0123456789abcdef"
                for character in value
            )
        ):

            raise ArchitectureExecutionError(
                "Invalid dependency fingerprint."
            )


# ============================================================
# 15. BUDGET CONSISTENCY VALIDATION
# ============================================================


def validate_execution_budget(
    identity: ExecutionIdentity,
    request: StageRequest,
    budget: ArchitectureBudgetReport,
) -> None:

    require_accepted_budget(budget)

    expected_fingerprint = build_payload_fingerprint(

        request.system_prompt,

        request.user_prompt,

        request.response_schema,
    )

    if budget.project_id != identity.project_id:

        raise ArchitectureExecutionError(
            "Budget project identity mismatch."
        )

    if budget.operation != request.operation:

        raise ArchitectureExecutionError(
            "Budget operation mismatch."
        )

    if budget.model != identity.model:

        raise ArchitectureExecutionError(
            "Budget model mismatch."
        )

    provider_name = identity.provider.casefold()

    if provider_name == "local":

        provider_name = "ollama"

    if budget.provider.value != provider_name:

        raise ArchitectureExecutionError(
            "Budget provider mismatch."
        )

    if (

        budget.payload_fingerprint

        != expected_fingerprint
    ):

        raise ArchitectureExecutionError(
            "Budget was calculated for a different payload."
        )

    if (

        budget.requested_output_tokens

        != request.requested_output_tokens
    ):

        raise ArchitectureExecutionError(
            "Budget output token reservation mismatch."
        )


# ============================================================
# 16. CHECKPOINT STORAGE INTERFACE
# ============================================================


class CheckpointStore:
    """Storage contract for architecture checkpoints."""

    async def load(
        self,
        checkpoint_key: str,
    ) -> ArchitectureCheckpoint | None:

        raise NotImplementedError

    async def save(
        self,
        checkpoint: ArchitectureCheckpoint,
    ) -> None:

        raise NotImplementedError

    async def delete(
        self,
        checkpoint_key: str,
    ) -> None:

        raise NotImplementedError


# ============================================================
# 17. IN-MEMORY CHECKPOINT IMPLEMENTATION
# ============================================================


class MemoryCheckpointStore(CheckpointStore):
    """Temporary checkpoint store for development.

    Checkpoints are lost when the process restarts.
    """

    def __init__(self):

        self.checkpoints: dict[
            str,
            ArchitectureCheckpoint
        ] = {}

        self.lock = asyncio.Lock()

    async def load(
        self,
        checkpoint_key: str,
    ) -> ArchitectureCheckpoint | None:

        async with self.lock:

            checkpoint = self.checkpoints.get(
                checkpoint_key
            )

            if checkpoint is None:

                return None

            return checkpoint.model_copy(
                deep=True
            )

    async def save(
        self,
        checkpoint: ArchitectureCheckpoint,
    ) -> None:

        async with self.lock:

            self.checkpoints[
                checkpoint.checkpoint_key
            ] = checkpoint.model_copy(
                deep=True
            )

    async def delete(
        self,
        checkpoint_key: str,
    ) -> None:

        async with self.lock:

            self.checkpoints.pop(
                checkpoint_key,
                None,
            )


# ============================================================
# 18. CHECKPOINT VALIDATION
# ============================================================


def validate_checkpoint(
    checkpoint: ArchitectureCheckpoint,
    identity: ExecutionIdentity,
    request: StageRequest,
) -> None:

    expected_key = build_checkpoint_key(

        identity,

        request,
    )

    if checkpoint.version != EXECUTION_ENGINE_VERSION:

        raise ArchitectureExecutionError(
            "Checkpoint engine version mismatch."
        )

    if checkpoint.checkpoint_key != expected_key:

        raise ArchitectureExecutionError(
            "Checkpoint identity mismatch."
        )

    if checkpoint.identity != identity:

        raise ArchitectureExecutionError(
            "Checkpoint source identity mismatch."
        )

    if checkpoint.stage != request.stage:

        raise ArchitectureExecutionError(
            "Checkpoint stage mismatch."
        )

    if checkpoint.operation != request.operation:

        raise ArchitectureExecutionError(
            "Checkpoint operation mismatch."
        )

    if (

        checkpoint.implementation_version

        != request.implementation_version
    ):

        raise ArchitectureExecutionError(
            "Checkpoint implementation version mismatch."
        )

    if (

        checkpoint.dependency_fingerprints

        != request.dependency_fingerprints
    ):

        raise ArchitectureExecutionError(
            "Checkpoint dependency mismatch."
        )

    expected_payload = build_payload_fingerprint(

        request.system_prompt,

        request.user_prompt,

        request.response_schema,
    )

    if checkpoint.payload_fingerprint != expected_payload:

        raise ArchitectureExecutionError(
            "Checkpoint payload mismatch."
        )

    if (

        fingerprint(checkpoint.output)

        != checkpoint.output_fingerprint
    ):

        raise ArchitectureExecutionError(
            "Checkpoint output integrity mismatch."
        )


# ============================================================
# 19. FAILURE CLASSIFICATION
# ============================================================


def classify_execution_failure(
    error: Exception,
) -> ExecutionFailure:
    """Conservative default failure classification.

    Provider-specific exceptions should be classified
    by a dedicated provider adapter.
    """

    if isinstance(error, TimeoutError):

        return ExecutionFailure(

            category=FailureCategory.TIMEOUT,

            message="Architecture execution timed out.",

            retryable=True,
        )

    if isinstance(error, ConnectionError):

        return ExecutionFailure(

            category=FailureCategory.TRANSIENT_PROVIDER,

            message="Provider connection failed.",

            retryable=True,
        )

    return ExecutionFailure(

        category=FailureCategory.UNKNOWN,

        message=(
            "Architecture execution failed: "
            + type(error).__name__
        ),

        retryable=False,
    )


# ============================================================
# 20. RETRY DELAY CALCULATION
# ============================================================


def calculate_retry_delay(
    attempt_number: int,
    configuration: ExecutionConfiguration,
    failure: ExecutionFailure,
) -> float:

    exponential_delay = (

        configuration.retry_delay_seconds

        * (2 ** (attempt_number - 1))
    )

    bounded_delay = min(

        exponential_delay,

        configuration.maximum_retry_delay_seconds,
    )

    if failure.retry_after_seconds is not None:

        return max(

            bounded_delay,

            failure.retry_after_seconds,
        )

    return bounded_delay


# ============================================================
# 21. EXECUTION CALLBACK CONTRACTS
# ============================================================


ExecutionOperation = Callable[
    [StageRequest],
    Awaitable[Any],
]


OutputValidator = Callable[
    [Any],
    dict[str, Any],
]


FailureClassifier = Callable[
    [Exception],
    ExecutionFailure,
]


# ============================================================
# 22. STRUCTURED OUTPUT VALIDATION
# ============================================================


def validate_operation_output(
    raw_output: Any,
    validator: OutputValidator,
) -> dict[str, Any]:

    validated = validator(
        raw_output
    )

    if not isinstance(validated, dict):

        raise ArchitectureExecutionError(
            "Output validator must return "
            "a JSON-compatible dictionary."
        )

    # Verify that the output can be safely serialized.

    canonical_json(validated)

    return validated


# ============================================================
# 23. ARCHITECTURE EXECUTION ENGINE
# ============================================================


class ArchitectureExecutionEngine:

    def __init__(
        self,
        configuration: ExecutionConfiguration,
        checkpoint_store: CheckpointStore | None = None,
        failure_classifier: FailureClassifier | None = None,
    ):

        self.configuration = configuration

        self.checkpoint_store = checkpoint_store

        self.failure_classifier = (

            failure_classifier

            or classify_execution_failure
        )

    async def execute(
        self,
        *,
        identity: ExecutionIdentity,
        request: StageRequest,
        budget: ArchitectureBudgetReport,
        operation: ExecutionOperation,
        validator: OutputValidator,
    ) -> StageExecutionResult:

        started = time.perf_counter()

        deadline = (

            time.monotonic()

            + self.configuration.stage_timeout_seconds
        )

        # ----------------------------------------------------
        # Validate dependencies and provider budget.
        # ----------------------------------------------------

        validate_stage_dependencies(request)

        validate_execution_budget(

            identity,

            request,

            budget,
        )

        checkpoint_key = build_checkpoint_key(

            identity,

            request,
        )

        attempts = []

        checkpoint_warning = None

        # ----------------------------------------------------
        # Attempt checkpoint recovery.
        # ----------------------------------------------------

        if (

            self.configuration.checkpoint_enabled

            and self.checkpoint_store is not None
        ):

            try:

                remaining = deadline - time.monotonic()

                if remaining <= 0:

                    raise TimeoutError

                checkpoint = await asyncio.wait_for(

                    self.checkpoint_store.load(
                        checkpoint_key
                    ),

                    timeout=remaining,
                )

                if checkpoint is not None:

                    validate_checkpoint(

                        checkpoint,

                        identity,

                        request,
                    )

                    restored_output = validate_operation_output(

                        checkpoint.output,

                        validator,
                    )

                    return StageExecutionResult(

                        stage=request.stage,

                        operation=request.operation,

                        status=ExecutionStatus.RESTORED,

                        checkpoint_key=checkpoint_key,

                        output=restored_output,

                        output_fingerprint=fingerprint(
                            restored_output
                        ),

                        checkpoint_restored=True,

                        processing_time_ms=elapsed_ms(
                            started
                        ),
                    )

            except asyncio.CancelledError:

                raise

            except Exception as error:

                checkpoint_warning = (

                    "Checkpoint recovery failed: "

                    + type(error).__name__
                )

        # ----------------------------------------------------
        # Execute bounded attempts.
        # ----------------------------------------------------

        last_failure = None

        for attempt_number in range(

            1,

            self.configuration.maximum_attempts + 1,
        ):

            remaining = deadline - time.monotonic()

            if remaining <= 0:

                last_failure = ExecutionFailure(

                    category=FailureCategory.TIMEOUT,

                    message="Architecture stage deadline exceeded.",

                    retryable=False,
                )

                break

            attempt_started = time.perf_counter()

            attempt_started_at = utc_now()

            timeout = min(

                remaining,

                self.configuration.attempt_timeout_seconds,
            )

            # ------------------------------------------------
            # Execute provider operation.
            # ------------------------------------------------

            try:

                raw_output = await asyncio.wait_for(

                    operation(request),

                    timeout=timeout,
                )

            except asyncio.CancelledError:

                raise

            except Exception as error:

                last_failure = self.failure_classifier(
                    error
                )

            else:

                # --------------------------------------------
                # Validate provider output.
                # --------------------------------------------

                try:

                    output = validate_operation_output(

                        raw_output,

                        validator,
                    )

                except Exception as error:

                    last_failure = ExecutionFailure(

                        category=FailureCategory.INVALID_OUTPUT,

                        message=(

                            "Structured output validation failed: "

                            + type(error).__name__
                        ),

                        retryable=False,
                    )

                else:

                    if time.monotonic() >= deadline:

                        last_failure = ExecutionFailure(

                            category=FailureCategory.TIMEOUT,

                            message="Stage deadline exceeded.",

                            retryable=False,
                        )

                    else:

                        attempts.append(

                            ExecutionAttempt(

                                attempt_number=attempt_number,

                                status=ExecutionStatus.COMPLETED,

                                started_at=attempt_started_at,

                                completed_at=utc_now(),

                                duration_ms=elapsed_ms(
                                    attempt_started
                                ),
                            )
                        )

                        output_fingerprint = fingerprint(
                            output
                        )

                        checkpoint_saved = False

                        # ------------------------------------
                        # Persist validated checkpoint.
                        # ------------------------------------

                        if (

                            self.configuration.checkpoint_enabled

                            and self.checkpoint_store is not None
                        ):

                            checkpoint = ArchitectureCheckpoint(

                                checkpoint_key=checkpoint_key,

                                identity=identity,

                                stage=request.stage,

                                operation=request.operation,

                                implementation_version=(
                                    request.implementation_version
                                ),

                                payload_fingerprint=(
                                    budget.payload_fingerprint
                                ),

                                output_fingerprint=(
                                    output_fingerprint
                                ),

                                dependency_fingerprints=(
                                    request.dependency_fingerprints
                                ),

                                output=output,

                                created_at=utc_now(),
                            )

                            try:

                                remaining = (

                                    deadline - time.monotonic()
                                )

                                if remaining <= 0:

                                    raise TimeoutError

                                await asyncio.wait_for(

                                    self.checkpoint_store.save(
                                        checkpoint
                                    ),

                                    timeout=remaining,
                                )

                                checkpoint_saved = True

                            except asyncio.CancelledError:

                                raise

                            except Exception as error:

                                checkpoint_warning = (

                                    "Checkpoint persistence failed: "

                                    + type(error).__name__
                                )

                        return StageExecutionResult(

                            stage=request.stage,

                            operation=request.operation,

                            status=ExecutionStatus.COMPLETED,

                            checkpoint_key=checkpoint_key,

                            output=output,

                            output_fingerprint=output_fingerprint,

                            attempts=tuple(attempts),

                            checkpoint_saved=checkpoint_saved,

                            checkpoint_warning=checkpoint_warning,

                            processing_time_ms=elapsed_ms(
                                started
                            ),
                        )

            # ------------------------------------------------
            # Record failed attempt.
            # ------------------------------------------------

            attempt_status = (

                ExecutionStatus.TIMED_OUT

                if last_failure.category
                == FailureCategory.TIMEOUT

                else ExecutionStatus.FAILED
            )

            attempts.append(

                ExecutionAttempt(

                    attempt_number=attempt_number,

                    status=attempt_status,

                    started_at=attempt_started_at,

                    completed_at=utc_now(),

                    duration_ms=elapsed_ms(
                        attempt_started
                    ),

                    failure=last_failure,
                )
            )

            if not last_failure.retryable:

                break

            if (

                attempt_number

                >= self.configuration.maximum_attempts
            ):

                break

            retry_delay = calculate_retry_delay(

                attempt_number,

                self.configuration,

                last_failure,
            )

            remaining = deadline - time.monotonic()

            if retry_delay >= remaining:

                break

            await asyncio.sleep(
                retry_delay
            )

        # ----------------------------------------------------
        # Return terminal execution failure.
        # ----------------------------------------------------

        if last_failure is None:

            last_failure = ExecutionFailure(

                category=FailureCategory.UNKNOWN,

                message="Architecture execution did not complete.",

                retryable=False,
            )

        final_status = (

            ExecutionStatus.TIMED_OUT

            if last_failure.category == FailureCategory.TIMEOUT

            else ExecutionStatus.FAILED
        )

        return StageExecutionResult(

            stage=request.stage,

            operation=request.operation,

            status=final_status,

            checkpoint_key=checkpoint_key,

            attempts=tuple(attempts),

            failure=last_failure,

            checkpoint_warning=checkpoint_warning,

            processing_time_ms=elapsed_ms(
                started
            ),
        )


# ============================================================
# 24. SUCCESS REQUIREMENT
# ============================================================


def require_successful_execution(
    result: StageExecutionResult,
) -> dict[str, Any]:

    if result.status not in {

        ExecutionStatus.COMPLETED,

        ExecutionStatus.RESTORED,
    }:

        message = (

            result.failure.message

            if result.failure

            else "Unknown execution failure."
        )

        raise ArchitectureExecutionError(
            message
        )

    if result.output is None:

        raise ArchitectureExecutionError(
            "Successful execution has no output."
        )

    return result.output


# ============================================================
# 25. EXECUTION SUMMARY
# ============================================================


def summarize_stage_execution(
    result: StageExecutionResult,
) -> dict[str, Any]:

    return {

        "stage": result.stage.value,

        "operation": result.operation,

        "status": result.status.value,

        "attempt_count": len(
            result.attempts
        ),

        "checkpoint_restored": (
            result.checkpoint_restored
        ),

        "checkpoint_saved": (
            result.checkpoint_saved
        ),

        "checkpoint_warning": (
            result.checkpoint_warning
        ),

        "processing_time_ms": (
            result.processing_time_ms
        ),

        "output_fingerprint": (
            result.output_fingerprint
        ),

        "failure_category": (

            result.failure.category.value

            if result.failure

            else None
        ),
    }


# ============================================================
# 26. ENGINE DIAGNOSTICS
# ============================================================


def get_execution_engine_summary() -> dict[str, Any]:

    return {

        "version": EXECUTION_ENGINE_VERSION,

        "supported_stages": [

            stage.value

            for stage in ArchitectureStage
        ],

        "total_stages": len(
            ArchitectureStage
        ),

        "bounded_attempts": True,

        "attempt_timeout": True,

        "stage_deadline": True,

        "retry_classification": True,

        "exponential_backoff": True,

        "checkpoint_integrity_validation": True,

        "checkpoint_output_revalidation": True,

        "context_budget_enforcement": True,

        "dependency_fingerprint_validation": True,

        "cancellation_propagation": True,

        "memory_checkpoint_store": True,

        "persistent_checkpoint_store": False,

        "automatically_approves_architecture": False,
    }