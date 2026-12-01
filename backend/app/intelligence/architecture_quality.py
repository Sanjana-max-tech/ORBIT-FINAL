"""Architecture quality attribute analysis.

Transforms architectural driver evidence into structured
quality attribute scenario candidates.

The engine preserves approved evidence and identifies
missing information without inventing quality commitments.

It does not approve quality targets, establish compliance,
execute verification, or select architecture technologies.
"""

import hashlib
import json

from enum import Enum
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.intelligence.architecture_drivers import (
    ArchitecturalDriver,
    DriverAnalysisReport,
    DriverCategory,
    DriverPriority,
    ClassificationConfidence,
)


QUALITY_ENGINE_VERSION = "1.0.0"


# ============================================================
# 1. QUALITY ATTRIBUTE CLASSIFICATION
# ============================================================


class QualityAttribute(str, Enum):

    PERFORMANCE = "performance"
    SCALABILITY = "scalability"
    AVAILABILITY = "availability"
    RELIABILITY = "reliability"
    RECOVERABILITY = "recoverability"
    SECURITY = "security"
    PRIVACY = "privacy"
    DATA_INTEGRITY = "data_integrity"
    INTEROPERABILITY = "interoperability"
    MAINTAINABILITY = "maintainability"
    OBSERVABILITY = "observability"
    ACCESSIBILITY = "accessibility"
    DEPLOYABILITY = "deployability"
    COMPLIANCE = "compliance"
    COST_EFFICIENCY = "cost_efficiency"
    UNCLASSIFIED = "unclassified"


class ScenarioStatus(str, Enum):

    INCOMPLETE = "incomplete"
    REVIEW_REQUIRED = "review_required"
    READY_FOR_REVIEW = "ready_for_review"


class TargetStatus(str, Enum):

    UNSPECIFIED = "unspecified"
    CANDIDATE = "candidate"


class VerificationMethod(str, Enum):

    FUNCTIONAL_TEST = "functional_test"
    LOAD_TEST = "load_test"
    STRESS_TEST = "stress_test"
    SECURITY_TEST = "security_test"
    ACCESS_CONTROL_TEST = "access_control_test"
    FAILURE_SIMULATION = "failure_simulation"
    RECOVERY_TEST = "recovery_test"
    INTEGRATION_TEST = "integration_test"
    DATA_INTEGRITY_TEST = "data_integrity_test"
    ACCESSIBILITY_TEST = "accessibility_test"
    MANUAL_BROWSER_TEST = "manual_browser_test"
    ARCHITECTURE_REVIEW = "architecture_review"
    OPERATIONAL_REVIEW = "operational_review"
    COST_REVIEW = "cost_review"
    COMPLIANCE_REVIEW = "compliance_review"
    DEPLOYMENT_TEST = "deployment_test"


class TradeoffStatus(str, Enum):

    POTENTIAL = "potential"


# ============================================================
# 2. BASE DATA CONTRACT
# ============================================================


class QualityModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


# ============================================================
# 3. QUALITY TARGET CONTRACT
# ============================================================


class QualityTarget(QualityModel):
    """A source-backed target candidate, not an approved SLA."""

    target_id: str = Field(min_length=1)

    expression: str | None = None

    status: TargetStatus

    source_reference: str = Field(min_length=1)

    source_candidate_id: str | None = None

    verification_required: bool = True

    @model_validator(mode="after")
    def validate_target(self):

        if self.status == TargetStatus.CANDIDATE:

            if not self.expression or not self.expression.strip():

                raise ValueError(
                    "Candidate targets require an expression."
                )

            if not self.source_candidate_id:

                raise ValueError(
                    "Candidate targets require source provenance."
                )

        if self.status == TargetStatus.UNSPECIFIED:

            if self.expression is not None:

                raise ValueError(
                    "Unspecified targets cannot contain expressions."
                )

        return self


# ============================================================
# 4. SIX-PART QUALITY SCENARIO
# ============================================================


class QualityScenario(QualityModel):
    """Structured architecture quality scenario candidate."""

    scenario_id: str = Field(min_length=1)

    attribute: QualityAttribute

    title: str = Field(min_length=1)

    source: str | None = None

    stimulus: str | None = None

    environment: str | None = None

    artifact: str | None = None

    response: str | None = None

    response_measure: str | None = None

    original_requirement: str = Field(min_length=1)

    related_driver_ids: tuple[str, ...] = Field(
        min_length=1
    )

    related_requirement_ids: tuple[str, ...] = ()

    evidence_references: tuple[str, ...] = Field(
        min_length=1
    )

    acceptance_criteria: tuple[str, ...] = ()

    business_priority: DriverPriority

    classification_confidence: ClassificationConfidence

    targets: tuple[QualityTarget, ...] = ()

    verification_methods: tuple[
        VerificationMethod, ...
    ] = ()

    missing_elements: tuple[str, ...] = ()

    review_questions: tuple[str, ...] = ()

    status: ScenarioStatus

    @model_validator(mode="after")
    def validate_scenario(self):

        fields = (
            "source",
            "stimulus",
            "environment",
            "artifact",
            "response",
            "response_measure",
        )

        actual_missing = {
            field
            for field in fields
            if not getattr(self, field)
            or not getattr(self, field).strip()
        }

        if actual_missing != set(self.missing_elements):

            raise ValueError(
                "Scenario completeness metadata is inconsistent."
            )

        if (
            self.status == ScenarioStatus.READY_FOR_REVIEW
            and actual_missing
        ):

            raise ValueError(
                "Incomplete scenarios cannot be ready for review."
            )

        return self


# ============================================================
# 5. QUALITY INFORMATION GAP
# ============================================================


class QualityInformationGap(QualityModel):

    gap_id: str

    scenario_id: str

    attribute: QualityAttribute

    missing_element: str

    description: str

    review_question: str

    related_requirement_ids: tuple[str, ...] = ()


# ============================================================
# 6. QUALITY TRADE-OFF CONTRACT
# ============================================================


class QualityTradeoff(QualityModel):

    tradeoff_id: str

    first_attribute: QualityAttribute

    second_attribute: QualityAttribute

    description: str

    decision_question: str

    related_scenario_ids: tuple[str, ...]

    status: TradeoffStatus = TradeoffStatus.POTENTIAL


# ============================================================
# 7. QUALITY ANALYSIS REPORT
# ============================================================


class QualityAnalysisReport(QualityModel):

    version: str = QUALITY_ENGINE_VERSION

    project: str

    source_specification_id: int = Field(gt=0)

    source_specification_version: int = Field(ge=1)

    source_context_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    source_driver_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    scenarios: tuple[QualityScenario, ...]

    information_gaps: tuple[QualityInformationGap, ...]

    potential_tradeoffs: tuple[QualityTradeoff, ...]

    attribute_counts: dict[str, int]

    scenario_status_counts: dict[str, int]

    analysis_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    review_required: bool


# ============================================================
# 8. DRIVER-TO-QUALITY MAPPING
# ============================================================


DRIVER_QUALITY_MAPPING = {

    DriverCategory.PERFORMANCE:
        QualityAttribute.PERFORMANCE,

    DriverCategory.SCALABILITY:
        QualityAttribute.SCALABILITY,

    DriverCategory.AVAILABILITY:
        QualityAttribute.AVAILABILITY,

    DriverCategory.RELIABILITY:
        QualityAttribute.RELIABILITY,

    DriverCategory.RECOVERABILITY:
        QualityAttribute.RECOVERABILITY,

    DriverCategory.SECURITY:
        QualityAttribute.SECURITY,

    DriverCategory.PRIVACY:
        QualityAttribute.PRIVACY,

    DriverCategory.CONSISTENCY:
        QualityAttribute.DATA_INTEGRITY,

    DriverCategory.INTEGRATION:
        QualityAttribute.INTEROPERABILITY,

    DriverCategory.MAINTAINABILITY:
        QualityAttribute.MAINTAINABILITY,

    DriverCategory.OBSERVABILITY:
        QualityAttribute.OBSERVABILITY,

    DriverCategory.ACCESSIBILITY:
        QualityAttribute.ACCESSIBILITY,

    DriverCategory.DEPLOYMENT:
        QualityAttribute.DEPLOYABILITY,

    DriverCategory.COMPLIANCE:
        QualityAttribute.COMPLIANCE,

    DriverCategory.ECONOMICS:
        QualityAttribute.COST_EFFICIENCY,

    DriverCategory.QUALITY_UNCLASSIFIED:
        QualityAttribute.UNCLASSIFIED,
}


# ============================================================
# 9. QUALITY VERIFICATION GUIDANCE
# ============================================================


QUALITY_VERIFICATION_METHODS = {

    QualityAttribute.PERFORMANCE: (
        VerificationMethod.LOAD_TEST,
    ),

    QualityAttribute.SCALABILITY: (
        VerificationMethod.LOAD_TEST,
        VerificationMethod.STRESS_TEST,
    ),

    QualityAttribute.AVAILABILITY: (
        VerificationMethod.FAILURE_SIMULATION,
        VerificationMethod.OPERATIONAL_REVIEW,
    ),

    QualityAttribute.RELIABILITY: (
        VerificationMethod.FAILURE_SIMULATION,
        VerificationMethod.FUNCTIONAL_TEST,
    ),

    QualityAttribute.RECOVERABILITY: (
        VerificationMethod.RECOVERY_TEST,
    ),

    QualityAttribute.SECURITY: (
        VerificationMethod.SECURITY_TEST,
        VerificationMethod.ACCESS_CONTROL_TEST,
        VerificationMethod.MANUAL_BROWSER_TEST,
    ),

    QualityAttribute.PRIVACY: (
        VerificationMethod.SECURITY_TEST,
        VerificationMethod.ARCHITECTURE_REVIEW,
    ),

    QualityAttribute.DATA_INTEGRITY: (
        VerificationMethod.DATA_INTEGRITY_TEST,
        VerificationMethod.FUNCTIONAL_TEST,
    ),

    QualityAttribute.INTEROPERABILITY: (
        VerificationMethod.INTEGRATION_TEST,
    ),

    QualityAttribute.MAINTAINABILITY: (
        VerificationMethod.ARCHITECTURE_REVIEW,
    ),

    QualityAttribute.OBSERVABILITY: (
        VerificationMethod.OPERATIONAL_REVIEW,
        VerificationMethod.FAILURE_SIMULATION,
    ),

    QualityAttribute.ACCESSIBILITY: (
        VerificationMethod.ACCESSIBILITY_TEST,
        VerificationMethod.MANUAL_BROWSER_TEST,
    ),

    QualityAttribute.DEPLOYABILITY: (
        VerificationMethod.DEPLOYMENT_TEST,
    ),

    QualityAttribute.COMPLIANCE: (
        VerificationMethod.COMPLIANCE_REVIEW,
    ),

    QualityAttribute.COST_EFFICIENCY: (
        VerificationMethod.COST_REVIEW,
    ),

    QualityAttribute.UNCLASSIFIED: (
        VerificationMethod.ARCHITECTURE_REVIEW,
    ),
}


# ============================================================
# 10. SCENARIO REVIEW QUESTIONS
# ============================================================


SCENARIO_QUESTIONS = {

    "source": (
        "Which actor, external system or internal event "
        "initiates the stimulus?"
    ),

    "stimulus": (
        "What specific event, request or failure "
        "must the system respond to?"
    ),

    "environment": (
        "Under which workload, runtime or failure "
        "conditions does this requirement apply?"
    ),

    "artifact": (
        "Which system, component, interface or data "
        "resource is affected?"
    ),

    "response": (
        "What observable behavior is expected "
        "from the affected system?"
    ),

    "response_measure": (
        "What measurable or objectively verifiable "
        "criterion determines success?"
    ),
}


ATTRIBUTE_REVIEW_QUESTIONS = {

    QualityAttribute.PERFORMANCE: (
        "What latency, throughput and workload targets apply?",
        "Which operation and measurement percentile apply?",
    ),

    QualityAttribute.SCALABILITY: (
        "What peak workload and growth rate are expected?",
        "What performance must be maintained during growth?",
    ),

    QualityAttribute.AVAILABILITY: (
        "What availability target applies?",
        "What measurement period and exclusions apply?",
    ),

    QualityAttribute.RELIABILITY: (
        "Which failure conditions must be tolerated?",
        "What behavior is acceptable during partial failure?",
    ),

    QualityAttribute.RECOVERABILITY: (
        "What recovery time objective is required?",
        "What recovery point objective is required?",
    ),

    QualityAttribute.SECURITY: (
        "Which assets and identities require protection?",
        "Which threats and unauthorized actions must be prevented?",
    ),

    QualityAttribute.PRIVACY: (
        "What sensitive information is processed?",
        "What collection, access and retention restrictions apply?",
    ),

    QualityAttribute.DATA_INTEGRITY: (
        "Which business invariants must always hold?",
        "Which operations require atomic or consistent updates?",
    ),

    QualityAttribute.INTEROPERABILITY: (
        "Which systems and interface contracts are involved?",
        "What compatibility and failure behavior is required?",
    ),

    QualityAttribute.MAINTAINABILITY: (
        "Which changes must be supported?",
        "What acceptable change effort or impact applies?",
    ),

    QualityAttribute.OBSERVABILITY: (
        "Which operational signals must be available?",
        "How quickly must relevant failures be detected?",
    ),

    QualityAttribute.ACCESSIBILITY: (
        "Which accessibility requirements apply?",
        "Which user interactions must be independently verified?",
    ),

    QualityAttribute.DEPLOYABILITY: (
        "Which environments must support deployment?",
        "What rollback and interruption constraints apply?",
    ),

    QualityAttribute.COMPLIANCE: (
        "Which verified obligations apply?",
        "What evidence is required to demonstrate compliance?",
    ),

    QualityAttribute.COST_EFFICIENCY: (
        "What approved budget constraints apply?",
        "What implementation and operational costs must be considered?",
    ),

    QualityAttribute.UNCLASSIFIED: (
        "Which quality characteristic is intended?",
        "What observable outcome defines acceptable behavior?",
    ),
}


# ============================================================
# 11. POTENTIAL ARCHITECTURAL TRADE-OFFS
# ============================================================


TRADEOFF_RULES = (

    (
        QualityAttribute.PERFORMANCE,
        QualityAttribute.SECURITY,

        "Some security controls may introduce processing overhead.",

        "How can required security controls be preserved "
        "while satisfying verified performance targets?",
    ),

    (
        QualityAttribute.AVAILABILITY,
        QualityAttribute.DATA_INTEGRITY,

        "During some distributed-system failures, consistency "
        "requirements may constrain available operations.",

        "Which operations must preserve consistency, "
        "and what behavior is acceptable during partitions?",
    ),

    (
        QualityAttribute.SCALABILITY,
        QualityAttribute.COST_EFFICIENCY,

        "Additional capacity may increase infrastructure "
        "and operational costs.",

        "Which scaling approach satisfies expected demand "
        "within approved resource constraints?",
    ),

    (
        QualityAttribute.PERFORMANCE,
        QualityAttribute.DATA_INTEGRITY,

        "Some consistency mechanisms may increase "
        "processing or coordination overhead.",

        "How can required business invariants be maintained "
        "while meeting performance expectations?",
    ),

    (
        QualityAttribute.OBSERVABILITY,
        QualityAttribute.PRIVACY,

        "Operational telemetry may expose sensitive information "
        "if collection and access are not controlled.",

        "Which telemetry is necessary, and how should "
        "sensitive information be protected?",
    ),

    (
        QualityAttribute.AVAILABILITY,
        QualityAttribute.COST_EFFICIENCY,

        "Redundancy and failover mechanisms may increase cost.",

        "Which availability mechanisms are justified "
        "by business criticality and budget?",
    ),

    (
        QualityAttribute.SCALABILITY,
        QualityAttribute.MAINTAINABILITY,

        "Some distributed scaling approaches introduce "
        "additional development and operational complexity.",

        "Can a simpler architecture satisfy expected growth "
        "before introducing distributed components?",
    ),

    (
        QualityAttribute.RECOVERABILITY,
        QualityAttribute.COST_EFFICIENCY,

        "Additional recovery infrastructure and backup retention "
        "may increase operational cost.",

        "Which recovery mechanisms satisfy verified "
        "recovery objectives within budget?",
    ),

    (
        QualityAttribute.SECURITY,
        QualityAttribute.INTEROPERABILITY,

        "External integration compatibility may constrain "
        "available security mechanisms.",

        "How can integration requirements be satisfied "
        "without weakening mandatory security controls?",
    ),

    (
        QualityAttribute.DEPLOYABILITY,
        QualityAttribute.DATA_INTEGRITY,

        "Schema changes and deployment transitions may "
        "introduce data compatibility risks.",

        "How should deployment and migration be coordinated "
        "to preserve data integrity?",
    ),
)


# ============================================================
# 12. SERIALIZATION AND IDENTIFIERS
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


def unique_values(values):

    return tuple(dict.fromkeys(values))


# ============================================================
# 13. DRIVER REPORT VALIDATION
# ============================================================


def validate_driver_report(
    report: DriverAnalysisReport,
) -> None:
    """Check references before producing quality scenarios."""

    driver_ids = [
        driver.driver_id
        for driver in report.drivers
    ]

    if len(driver_ids) != len(set(driver_ids)):

        raise ValueError(
            "Duplicate driver identifiers detected."
        )

    driver_index = {
        driver.driver_id: driver
        for driver in report.drivers
    }

    candidate_ids = set()

    for candidate in report.quality_target_candidates:

        if candidate.candidate_id in candidate_ids:

            raise ValueError(
                "Duplicate quality target candidate."
            )

        candidate_ids.add(
            candidate.candidate_id
        )

        driver = driver_index.get(
            candidate.driver_id
        )

        if driver is None:

            raise ValueError(
                "Quality target references an unknown driver."
            )

        if candidate.category not in driver.categories:

            raise ValueError(
                "Quality target category does not match its driver."
            )


# ============================================================
# 14. QUALITY TARGET EXTRACTION
# ============================================================


def extract_quality_targets(
    report: DriverAnalysisReport,
    driver: ArchitecturalDriver,
    category: DriverCategory,
) -> tuple[QualityTarget, ...]:

    targets = []

    for candidate in report.quality_target_candidates:

        if candidate.driver_id != driver.driver_id:

            continue

        if candidate.category != category:

            continue

        targets.append(
            QualityTarget(

                target_id=stable_identifier(
                    "QT",
                    candidate.candidate_id,
                ),

                expression=candidate.expression,

                status=TargetStatus.CANDIDATE,

                source_reference=(
                    candidate.source_reference
                ),

                source_candidate_id=(
                    candidate.candidate_id
                ),

                verification_required=True,
            )
        )

    if not targets:

        targets.append(
            QualityTarget(

                target_id=stable_identifier(
                    "QT",
                    (
                        f"{driver.driver_id}:"
                        f"{category.value}:unspecified"
                    ),
                ),

                status=TargetStatus.UNSPECIFIED,

                source_reference=(
                    driver.source_reference
                ),

                verification_required=True,
            )
        )

    return tuple(targets)


# ============================================================
# 15. QUALITY SCENARIO CONSTRUCTION
# ============================================================


def create_quality_scenario(
    report: DriverAnalysisReport,
    driver: ArchitecturalDriver,
    category: DriverCategory,
    confidence: ClassificationConfidence,
) -> QualityScenario:
    """Create a scenario without inventing missing information."""

    attribute = DRIVER_QUALITY_MAPPING[category]

    scenario_id = stable_identifier(
        "QS",
        (
            f"{driver.driver_id}:"
            f"{attribute.value}"
        ),
    )

    targets = extract_quality_targets(
        report,
        driver,
        category,
    )

    # Do not assign source, stimulus, environment,
    # artifact or response from generic keyword matches.
    #
    # Preserve the original requirement for subsequent
    # evidence-based scenario refinement.

    scenario_elements = {

        "source": None,

        "stimulus": None,

        "environment": None,

        "artifact": None,

        "response": None,

        "response_measure": None,
    }

    missing_elements = tuple(
        field
        for field, value in scenario_elements.items()
        if value is None
    )

    review_questions = unique_values(

        (
            *(
                SCENARIO_QUESTIONS[field]

                for field in missing_elements
            ),

            *ATTRIBUTE_REVIEW_QUESTIONS[attribute],
        )
    )

    return QualityScenario(

        scenario_id=scenario_id,

        attribute=attribute,

        title=(
            f"{attribute.value.replace('_', ' ').title()}: "
            f"{driver.name}"
        ),

        **scenario_elements,

        original_requirement=driver.description,

        related_driver_ids=(
            driver.driver_id,
        ),

        related_requirement_ids=(
            driver.related_requirement_ids
        ),

        evidence_references=unique_values(

            evidence.source_reference

            for evidence in driver.evidence
        ),

        acceptance_criteria=(
            driver.acceptance_criteria
        ),

        business_priority=driver.priority,

        classification_confidence=confidence,

        targets=targets,

        verification_methods=(
            QUALITY_VERIFICATION_METHODS[attribute]
        ),

        missing_elements=missing_elements,

        review_questions=review_questions,

        status=ScenarioStatus.INCOMPLETE,
    )


# ============================================================
# 16. QUALITY SCENARIO EXTRACTION
# ============================================================


def extract_quality_scenarios(
    report: DriverAnalysisReport,
) -> list[QualityScenario]:

    scenarios = []

    for driver in report.drivers:

        for classification in driver.classifications:

            category = classification.category

            if category not in DRIVER_QUALITY_MAPPING:

                continue

            scenarios.append(

                create_quality_scenario(

                    report=report,

                    driver=driver,

                    category=category,

                    confidence=(
                        classification.confidence
                    ),
                )
            )

    return scenarios


# ============================================================
# 17. SCENARIO INFORMATION GAP ANALYSIS
# ============================================================


def analyze_quality_gaps(
    scenarios: list[QualityScenario],
) -> list[QualityInformationGap]:

    gaps = []

    for scenario in scenarios:

        for element in scenario.missing_elements:

            gaps.append(

                QualityInformationGap(

                    gap_id=stable_identifier(

                        "QG",

                        (
                            f"{scenario.scenario_id}:"
                            f"{element}"
                        ),
                    ),

                    scenario_id=scenario.scenario_id,

                    attribute=scenario.attribute,

                    missing_element=element,

                    description=(
                        "Quality scenario requires "
                        f"clarification of {element}."
                    ),

                    review_question=(
                        SCENARIO_QUESTIONS[element]
                    ),

                    related_requirement_ids=(
                        scenario.related_requirement_ids
                    ),
                )
            )

    return gaps


# ============================================================
# 18. POTENTIAL TRADE-OFF ANALYSIS
# ============================================================


def identify_quality_tradeoffs(
    scenarios: list[QualityScenario],
) -> list[QualityTradeoff]:
    """Identify review candidates, not proven conflicts."""

    attribute_index = {}

    for scenario in scenarios:

        attribute_index.setdefault(
            scenario.attribute,
            [],
        ).append(
            scenario.scenario_id
        )

    tradeoffs = []

    for (
        first,
        second,
        description,
        question,
    ) in TRADEOFF_RULES:

        if first not in attribute_index:

            continue

        if second not in attribute_index:

            continue

        related_ids = unique_values(

            (
                *attribute_index[first],

                *attribute_index[second],
            )
        )

        tradeoffs.append(

            QualityTradeoff(

                tradeoff_id=stable_identifier(

                    "QTR",

                    (
                        f"{first.value}:"
                        f"{second.value}"
                    ),
                ),

                first_attribute=first,

                second_attribute=second,

                description=description,

                decision_question=question,

                related_scenario_ids=related_ids,

                status=TradeoffStatus.POTENTIAL,
            )
        )

    return tradeoffs


# ============================================================
# 19. QUALITY SCENARIO PRIORITIZATION
# ============================================================


PRIORITY_ORDER = {

    DriverPriority.CRITICAL: 0,

    DriverPriority.HIGH: 1,

    DriverPriority.MEDIUM: 2,

    DriverPriority.LOW: 3,

    DriverPriority.UNSPECIFIED: 4,
}


def sort_quality_scenarios(
    scenarios: list[QualityScenario],
) -> list[QualityScenario]:

    return sorted(

        scenarios,

        key=lambda scenario: (

            PRIORITY_ORDER[
                scenario.business_priority
            ],

            scenario.attribute.value,

            scenario.scenario_id,
        ),
    )


# ============================================================
# 20. MAIN QUALITY ATTRIBUTE ENGINE
# ============================================================


def analyze_quality_attributes(
    driver_report: DriverAnalysisReport,
) -> QualityAnalysisReport:
    """Produce a traceable quality attribute analysis report."""

    validate_driver_report(
        driver_report
    )

    scenarios = sort_quality_scenarios(

        extract_quality_scenarios(
            driver_report
        )
    )

    scenario_ids = [
        scenario.scenario_id
        for scenario in scenarios
    ]

    if len(scenario_ids) != len(set(scenario_ids)):

        raise ValueError(
            "Duplicate quality scenario identifiers."
        )

    gaps = analyze_quality_gaps(
        scenarios
    )

    tradeoffs = identify_quality_tradeoffs(
        scenarios
    )

    attribute_counts = {

        attribute.value: 0

        for attribute in QualityAttribute
    }

    scenario_status_counts = {

        status.value: 0

        for status in ScenarioStatus
    }

    for scenario in scenarios:

        attribute_counts[
            scenario.attribute.value
        ] += 1

        scenario_status_counts[
            scenario.status.value
        ] += 1

    fingerprint_payload = {

        "version": QUALITY_ENGINE_VERSION,

        "source_driver_fingerprint": (
            driver_report.analysis_fingerprint
        ),

        "source_context_fingerprint": (
            driver_report.source_context_fingerprint
        ),

        "scenarios": [

            scenario.model_dump(mode="json")

            for scenario in scenarios
        ],

        "information_gaps": [

            gap.model_dump(mode="json")

            for gap in gaps
        ],

        "potential_tradeoffs": [

            tradeoff.model_dump(mode="json")

            for tradeoff in tradeoffs
        ],
    }

    review_required = (

        driver_report.review_required

        or not scenarios

        or bool(gaps)

        or bool(tradeoffs)

        or any(

            scenario.status
            != ScenarioStatus.READY_FOR_REVIEW

            for scenario in scenarios
        )
    )

    return QualityAnalysisReport(

        project=driver_report.project,

        source_specification_id=(
            driver_report.source_specification_id
        ),

        source_specification_version=(
            driver_report.source_specification_version
        ),

        source_context_fingerprint=(
            driver_report.source_context_fingerprint
        ),

        source_driver_fingerprint=(
            driver_report.analysis_fingerprint
        ),

        scenarios=tuple(scenarios),

        information_gaps=tuple(gaps),

        potential_tradeoffs=tuple(tradeoffs),

        attribute_counts=attribute_counts,

        scenario_status_counts=(
            scenario_status_counts
        ),

        analysis_fingerprint=fingerprint(
            fingerprint_payload
        ),

        review_required=review_required,
    )


# ============================================================
# 21. ARCHITECTURE STRATEGY CONTEXT
# ============================================================


def build_quality_context(
    report: QualityAnalysisReport,
) -> dict[str, Any]:

    return {

        "quality_engine_version": report.version,

        "source_context_fingerprint": (
            report.source_context_fingerprint
        ),

        "source_driver_fingerprint": (
            report.source_driver_fingerprint
        ),

        "analysis_fingerprint": (
            report.analysis_fingerprint
        ),

        "scenarios": [

            scenario.model_dump(mode="json")

            for scenario in report.scenarios
        ],

        "information_gaps": [

            gap.model_dump(mode="json")

            for gap in report.information_gaps
        ],

        "potential_tradeoffs": [

            tradeoff.model_dump(mode="json")

            for tradeoff in report.potential_tradeoffs
        ],

        "review_required": report.review_required,

        "interpretation_rules": [

            "Preserve approved requirement evidence.",

            "Do not invent quality targets.",

            "Numeric target candidates require verification.",

            "Incomplete scenarios must remain incomplete.",

            "Potential trade-offs are not proven conflicts.",

            "Verification methods are recommendations, "
            "not executed test results.",

            "Do not claim regulatory compliance.",

            "Do not automatically approve quality scenarios.",
        ],
    }


# ============================================================
# 22. ENGINE DIAGNOSTICS
# ============================================================


def get_quality_engine_summary() -> dict[str, Any]:

    return {

        "version": QUALITY_ENGINE_VERSION,

        "total_quality_attributes": len(
            QualityAttribute
        ),

        "quality_attributes": [

            attribute.value

            for attribute in QualityAttribute
        ],

        "verification_methods": len(
            VerificationMethod
        ),

        "tradeoff_rules": len(
            TRADEOFF_RULES
        ),

        "scenario_elements": list(
            SCENARIO_QUESTIONS
        ),

        "processing_mode": "deterministic",

        "requires_ai_provider": False,

        "requires_database": False,

        "automatically_approves_targets": False,
    }