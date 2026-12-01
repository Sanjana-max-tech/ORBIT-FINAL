"""Enterprise architecture strategy preparation and evaluation.

Builds evidence-backed architecture strategy candidates
from approved project context, architecture principles,
architectural drivers and quality attribute analysis.

This module does not automatically approve architectures,
invent quality targets or claim that a strategy is feasible
without supporting evidence.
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

from app.schemas.architecture_context import (
    ArchitectureContext,
    ContextReadiness,
)

from app.intelligence.architecture_principles import (
    PRINCIPLES_VERSION,
    build_principles_prompt,
)

from app.intelligence.architecture_drivers import (
    DriverAnalysisReport,
    DriverCategory,
)

from app.intelligence.architecture_quality import (
    QualityAnalysisReport,
    QualityAttribute,
)


STRATEGY_ENGINE_VERSION = "1.0.0"


# ============================================================
# 1. ARCHITECTURE STRATEGY CLASSIFICATIONS
# ============================================================


class ArchitectureStyle(str, Enum):

    LAYERED_MONOLITH = "layered_monolith"

    MODULAR_MONOLITH = "modular_monolith"

    MICROSERVICES = "microservices"

    SERVICE_ORIENTED = "service_oriented"

    EVENT_DRIVEN = "event_driven"

    SERVERLESS = "serverless"

    MICROKERNEL = "microkernel"

    HYBRID = "hybrid"


class ArchitecturePattern(str, Enum):

    LAYERED = "layered"

    HEXAGONAL = "hexagonal"

    CLEAN_ARCHITECTURE = "clean_architecture"

    DOMAIN_DRIVEN = "domain_driven"

    EVENT_DRIVEN = "event_driven"

    REQUEST_RESPONSE = "request_response"

    PUBLISH_SUBSCRIBE = "publish_subscribe"

    CQRS = "cqrs"

    OUTBOX = "transactional_outbox"

    SAGA = "saga"

    CACHE_ASIDE = "cache_aside"

    CIRCUIT_BREAKER = "circuit_breaker"

    BULKHEAD = "bulkhead"

    PLUGIN = "plugin"


class StrategyStatus(str, Enum):

    CANDIDATE = "candidate"

    REVIEW_REQUIRED = "review_required"

    NOT_EVALUATED = "not_evaluated"


class ComplexityLevel(str, Enum):

    LOW = "low"

    MODERATE = "moderate"

    HIGH = "high"

    VERY_HIGH = "very_high"

    VARIABLE = "variable"


class AssessmentDimension(str, Enum):

    BUSINESS_ALIGNMENT = "business_alignment"

    FUNCTIONAL_FIT = "functional_fit"

    SECURITY = "security"

    DATA_CONSISTENCY = "data_consistency"

    PERFORMANCE = "performance"

    SCALABILITY = "scalability"

    RELIABILITY = "reliability"

    DEPLOYMENT = "deployment"

    MAINTAINABILITY = "maintainability"

    OPERATIONS = "operations"

    ECONOMICS = "economics"

    GOVERNANCE = "governance"


class AssessmentStatus(str, Enum):

    NOT_EVALUATED = "not_evaluated"

    POTENTIAL_BENEFIT = "potential_benefit"

    POTENTIAL_RISK = "potential_risk"

    REVIEW_REQUIRED = "review_required"


# ============================================================
# 2. BASE DATA CONTRACT
# ============================================================


class StrategyModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )


# ============================================================
# 3. ARCHITECTURE STYLE DEFINITION
# ============================================================


class ArchitectureStyleDefinition(StrategyModel):

    style: ArchitectureStyle

    name: str

    description: str

    typical_complexity: ComplexityLevel

    strengths: tuple[str, ...]

    limitations: tuple[str, ...]

    prerequisites: tuple[str, ...]

    suitable_conditions: tuple[str, ...]

    evaluation_questions: tuple[str, ...]


# ============================================================
# 4. ARCHITECTURE ASSESSMENT CONTRACT
# ============================================================


class StrategyAssessment(StrategyModel):

    dimension: AssessmentDimension

    status: AssessmentStatus

    rationale: str

    related_driver_ids: tuple[str, ...] = ()

    related_scenario_ids: tuple[str, ...] = ()

    evidence_references: tuple[str, ...] = ()

    review_questions: tuple[str, ...] = ()


# ============================================================
# 5. SUPPORTING PATTERN CANDIDATE
# ============================================================


class PatternCandidate(StrategyModel):

    pattern: ArchitecturePattern

    rationale: str

    related_driver_ids: tuple[str, ...] = ()

    prerequisites: tuple[str, ...] = ()

    risks: tuple[str, ...] = ()

    review_required: bool = True


# ============================================================
# 6. ARCHITECTURE STRATEGY CANDIDATE
# ============================================================


class ArchitectureStrategyCandidate(StrategyModel):

    candidate_id: str

    style: ArchitectureStyle

    name: str

    description: str

    typical_complexity: ComplexityLevel

    status: StrategyStatus

    strengths: tuple[str, ...]

    limitations: tuple[str, ...]

    prerequisites: tuple[str, ...]

    assessments: tuple[StrategyAssessment, ...]

    supporting_patterns: tuple[PatternCandidate, ...] = ()

    evaluation_questions: tuple[str, ...]

    review_required: bool = True

    @model_validator(mode="after")
    def validate_assessments(self):

        dimensions = [
            item.dimension
            for item in self.assessments
        ]

        if len(dimensions) != len(set(dimensions)):

            raise ValueError(
                "Duplicate strategy assessment dimensions."
            )

        if set(dimensions) != set(AssessmentDimension):

            raise ValueError(
                "Strategy candidate must cover all "
                "assessment dimensions."
            )

        return self


# ============================================================
# 7. STRATEGY DECISION QUESTION
# ============================================================


class StrategyDecisionQuestion(StrategyModel):

    question_id: str

    category: str

    question: str

    rationale: str

    related_driver_ids: tuple[str, ...] = ()

    related_scenario_ids: tuple[str, ...] = ()

    evidence_references: tuple[str, ...] = ()


# ============================================================
# 8. STRATEGY ANALYSIS REPORT
# ============================================================


class ArchitectureStrategyReport(StrategyModel):

    version: str = STRATEGY_ENGINE_VERSION

    principles_version: str

    project: str

    source_specification_id: int = Field(gt=0)

    source_specification_version: int = Field(ge=1)

    source_context_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    source_driver_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    source_quality_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    candidates: tuple[
        ArchitectureStrategyCandidate, ...
    ]

    decision_questions: tuple[
        StrategyDecisionQuestion, ...
    ]

    recommended_candidate_id: str | None = None

    recommendation_rationale: str | None = None

    analysis_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    review_required: bool = True

    @model_validator(mode="after")
    def validate_report(self):

        candidate_ids = [
            candidate.candidate_id
            for candidate in self.candidates
        ]

        if len(candidate_ids) != len(set(candidate_ids)):

            raise ValueError(
                "Duplicate architecture strategy candidates."
            )

        if self.recommended_candidate_id is not None:

            if self.recommended_candidate_id not in candidate_ids:

                raise ValueError(
                    "Recommended candidate does not exist."
                )

            if not self.recommendation_rationale:

                raise ValueError(
                    "Recommendations require documented rationale."
                )

        return self


# ============================================================
# 9. ARCHITECTURE STYLE KNOWLEDGE REGISTRY
# ============================================================


ARCHITECTURE_STYLE_REGISTRY = {

    ArchitectureStyle.LAYERED_MONOLITH:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.LAYERED_MONOLITH,

            name="Layered Monolith",

            description=(
                "A centrally deployed application organized "
                "into presentation, application, domain "
                "and infrastructure responsibilities."
            ),

            typical_complexity=ComplexityLevel.LOW,

            strengths=(
                "Simplified deployment.",
                "Straightforward local transactions.",
                "Reduced distributed communication overhead.",
                "Lower initial operational complexity.",
            ),

            limitations=(
                "Application-wide deployment coordination.",
                "Limited independent component scaling.",
                "Risk of uncontrolled internal coupling.",
            ),

            prerequisites=(
                "Clearly defined application responsibilities.",
                "Controlled dependencies between layers.",
            ),

            suitable_conditions=(
                "Centralized application deployment is acceptable.",
                "Independent service deployment is not essential.",
                "Application responsibilities can be managed together.",
            ),

            evaluation_questions=(
                "Can one deployment unit satisfy project requirements?",
                "Can internal responsibilities remain well separated?",
            ),
        ),

    ArchitectureStyle.MODULAR_MONOLITH:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.MODULAR_MONOLITH,

            name="Modular Monolith",

            description=(
                "A single primary deployment unit containing "
                "explicit business modules with controlled interfaces."
            ),

            typical_complexity=ComplexityLevel.MODERATE,

            strengths=(
                "Clear business capability boundaries.",
                "Simplified deployment compared with distributed services.",
                "Potential for controlled future decomposition.",
                "Reduced network-related failure modes.",
            ),

            limitations=(
                "Modules normally share a deployment lifecycle.",
                "Independent module scaling may be constrained.",
                "Module boundaries require enforcement.",
            ),

            prerequisites=(
                "Identifiable business capabilities.",
                "Explicit module interfaces.",
                "Controlled data access between modules.",
            ),

            suitable_conditions=(
                "Multiple related business capabilities exist.",
                "A shared deployment lifecycle is acceptable.",
                "Strong modularity is required without unnecessary distribution.",
            ),

            evaluation_questions=(
                "Which business capabilities define module boundaries?",
                "Is independent deployment actually required?",
                "How will module dependencies be controlled?",
            ),
        ),

    ArchitectureStyle.MICROSERVICES:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.MICROSERVICES,

            name="Microservices",

            description=(
                "A distributed architecture composed of "
                "independently deployable services with "
                "explicit ownership and communication contracts."
            ),

            typical_complexity=ComplexityLevel.VERY_HIGH,

            strengths=(
                "Potential independent service deployment.",
                "Potential independent service scaling.",
                "Explicit service ownership boundaries.",
                "Potential failure isolation.",
            ),

            limitations=(
                "Distributed communication and failure complexity.",
                "Cross-service data consistency challenges.",
                "Greater operational and observability requirements.",
                "Increased deployment coordination requirements.",
            ),

            prerequisites=(
                "Meaningful service boundaries.",
                "Justified independent deployment or scaling needs.",
                "Suitable engineering and operational capabilities.",
                "Explicit distributed data consistency strategy.",
            ),

            suitable_conditions=(
                "Independent deployment provides measurable value.",
                "Business capabilities have suitable ownership boundaries.",
                "Distributed operational complexity is justified.",
            ),

            evaluation_questions=(
                "Why is independent deployment necessary?",
                "How will distributed transactions be managed?",
                "Can the engineering team operate multiple services?",
            ),
        ),

    ArchitectureStyle.SERVICE_ORIENTED:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.SERVICE_ORIENTED,

            name="Service-Oriented Architecture",

            description=(
                "An architecture emphasizing reusable service "
                "capabilities and explicit enterprise integration contracts."
            ),

            typical_complexity=ComplexityLevel.HIGH,

            strengths=(
                "Enterprise service reuse.",
                "Explicit integration contracts.",
                "Potential interoperability across heterogeneous systems.",
            ),

            limitations=(
                "Integration governance complexity.",
                "Potential dependency concentration.",
                "Service compatibility management.",
            ),

            prerequisites=(
                "Identifiable service consumers and providers.",
                "Defined integration contracts.",
                "Service ownership and governance.",
            ),

            suitable_conditions=(
                "Multiple enterprise systems require integration.",
                "Shared service capabilities provide business value.",
            ),

            evaluation_questions=(
                "Which services require reuse across systems?",
                "How will service contracts evolve?",
            ),
        ),

    ArchitectureStyle.EVENT_DRIVEN:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.EVENT_DRIVEN,

            name="Event-Driven Architecture",

            description=(
                "An architecture emphasizing asynchronous "
                "communication through events and event consumers."
            ),

            typical_complexity=ComplexityLevel.HIGH,

            strengths=(
                "Potential asynchronous workload processing.",
                "Reduced direct coupling between some producers and consumers.",
                "Support for event-based workflows.",
            ),

            limitations=(
                "Event ordering and delivery complexity.",
                "Potential eventual consistency.",
                "More complex failure investigation.",
                "Duplicate event handling requirements.",
            ),

            prerequisites=(
                "Identifiable business or system events.",
                "Defined event contracts.",
                "Explicit delivery and failure semantics.",
            ),

            suitable_conditions=(
                "Asynchronous processing provides business value.",
                "Event-based workflows are required.",
                "Relevant consistency expectations permit asynchronous behavior.",
            ),

            evaluation_questions=(
                "Which operations can be asynchronous?",
                "How will duplicate and failed events be handled?",
                "What event ordering guarantees are required?",
            ),
        ),

    ArchitectureStyle.SERVERLESS:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.SERVERLESS,

            name="Serverless Architecture",

            description=(
                "An execution and deployment approach using "
                "managed runtime services with reduced direct "
                "infrastructure management."
            ),

            typical_complexity=ComplexityLevel.VARIABLE,

            strengths=(
                "Reduced direct server management.",
                "Potential workload-driven execution scaling.",
                "Potential usage-based infrastructure economics.",
            ),

            limitations=(
                "Provider-specific runtime constraints.",
                "Potential startup latency.",
                "Provider dependency and portability concerns.",
                "Distributed operational complexity.",
            ),

            prerequisites=(
                "Compatible workload execution characteristics.",
                "Approved managed infrastructure usage.",
                "Acceptable provider and runtime constraints.",
            ),

            suitable_conditions=(
                "Managed execution is permitted.",
                "Workload characteristics fit the runtime model.",
            ),

            evaluation_questions=(
                "Are managed runtime services permitted?",
                "What execution duration and latency constraints apply?",
                "What are the cost and portability implications?",
            ),
        ),

    ArchitectureStyle.MICROKERNEL:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.MICROKERNEL,

            name="Microkernel Architecture",

            description=(
                "A stable application core extended through "
                "controlled plugin or extension interfaces."
            ),

            typical_complexity=ComplexityLevel.MODERATE,

            strengths=(
                "Explicit extension boundaries.",
                "Potential independent capability extensions.",
                "Support for plugin-oriented customization.",
            ),

            limitations=(
                "Plugin compatibility management.",
                "Extension lifecycle complexity.",
                "Potential security risks from untrusted plugins.",
            ),

            prerequisites=(
                "A stable core capability.",
                "Defined extension contracts.",
                "Plugin lifecycle and trust controls.",
            ),

            suitable_conditions=(
                "Extensibility is a significant project requirement.",
                "Capabilities need controlled plugin integration.",
            ),

            evaluation_questions=(
                "Which capabilities require plugin-based extension?",
                "How will plugin compatibility and security be enforced?",
            ),
        ),

    ArchitectureStyle.HYBRID:
        ArchitectureStyleDefinition(

            style=ArchitectureStyle.HYBRID,

            name="Hybrid Architecture",

            description=(
                "A justified combination of architecture "
                "structures, deployment models or communication styles."
            ),

            typical_complexity=ComplexityLevel.VARIABLE,

            strengths=(
                "Potential flexibility across different workloads.",
                "Ability to combine complementary design approaches.",
            ),

            limitations=(
                "Risk of inconsistent architecture decisions.",
                "Potential integration and operational complexity.",
                "More demanding governance requirements.",
            ),

            prerequisites=(
                "Explicit justification for combining styles.",
                "Clear responsibility and integration boundaries.",
                "Consistent architecture governance.",
            ),

            suitable_conditions=(
                "A single architecture style cannot adequately "
                "address verified project constraints.",
            ),

            evaluation_questions=(
                "Which architecture styles must be combined and why?",
                "Can a simpler approach satisfy the same requirements?",
            ),
        ),
}


# ============================================================
# 10. ASSESSMENT DIMENSION MAPPING
# ============================================================


DIMENSION_DRIVER_MAPPING = {

    AssessmentDimension.BUSINESS_ALIGNMENT: (
        DriverCategory.BUSINESS,
    ),

    AssessmentDimension.FUNCTIONAL_FIT: (
        DriverCategory.FUNCTIONAL,
        DriverCategory.INTEGRATION,
    ),

    AssessmentDimension.SECURITY: (
        DriverCategory.SECURITY,
        DriverCategory.PRIVACY,
        DriverCategory.COMPLIANCE,
    ),

    AssessmentDimension.DATA_CONSISTENCY: (
        DriverCategory.DATA,
        DriverCategory.CONSISTENCY,
    ),

    AssessmentDimension.PERFORMANCE: (
        DriverCategory.PERFORMANCE,
    ),

    AssessmentDimension.SCALABILITY: (
        DriverCategory.SCALABILITY,
    ),

    AssessmentDimension.RELIABILITY: (
        DriverCategory.RELIABILITY,
        DriverCategory.AVAILABILITY,
        DriverCategory.RECOVERABILITY,
    ),

    AssessmentDimension.DEPLOYMENT: (
        DriverCategory.DEPLOYMENT,
    ),

    AssessmentDimension.MAINTAINABILITY: (
        DriverCategory.MAINTAINABILITY,
    ),

    AssessmentDimension.OPERATIONS: (
        DriverCategory.OBSERVABILITY,
    ),

    AssessmentDimension.ECONOMICS: (
        DriverCategory.ECONOMICS,
    ),

    AssessmentDimension.GOVERNANCE: (
        DriverCategory.COMPLIANCE,
        DriverCategory.BUSINESS,
    ),
}


DIMENSION_QUALITY_MAPPING = {

    AssessmentDimension.SECURITY: (
        QualityAttribute.SECURITY,
        QualityAttribute.PRIVACY,
    ),

    AssessmentDimension.DATA_CONSISTENCY: (
        QualityAttribute.DATA_INTEGRITY,
    ),

    AssessmentDimension.PERFORMANCE: (
        QualityAttribute.PERFORMANCE,
    ),

    AssessmentDimension.SCALABILITY: (
        QualityAttribute.SCALABILITY,
    ),

    AssessmentDimension.RELIABILITY: (
        QualityAttribute.RELIABILITY,
        QualityAttribute.AVAILABILITY,
        QualityAttribute.RECOVERABILITY,
    ),

    AssessmentDimension.DEPLOYMENT: (
        QualityAttribute.DEPLOYABILITY,
    ),

    AssessmentDimension.MAINTAINABILITY: (
        QualityAttribute.MAINTAINABILITY,
    ),

    AssessmentDimension.OPERATIONS: (
        QualityAttribute.OBSERVABILITY,
    ),

    AssessmentDimension.ECONOMICS: (
        QualityAttribute.COST_EFFICIENCY,
    ),

    AssessmentDimension.GOVERNANCE: (
        QualityAttribute.COMPLIANCE,
    ),

    AssessmentDimension.FUNCTIONAL_FIT: (
        QualityAttribute.INTEROPERABILITY,
        QualityAttribute.ACCESSIBILITY,
    ),
}


# ============================================================
# 11. SUPPORTING ARCHITECTURAL PATTERN RULES
# ============================================================


PATTERN_RULES = (

    (
        ArchitecturePattern.CIRCUIT_BREAKER,

        (DriverCategory.INTEGRATION,
         DriverCategory.RELIABILITY),

        "Evaluate protection against repeated dependency failures.",

        (
            "Identifiable remote dependency.",
            "Defined timeout and failure behavior.",
        ),

        (
            "Incorrect thresholds may interrupt valid requests.",
            "Additional operational configuration.",
        ),
    ),

    (
        ArchitecturePattern.CACHE_ASIDE,

        (DriverCategory.PERFORMANCE,),

        "Evaluate whether caching could reduce repeated read costs.",

        (
            "Evidence of repeated expensive reads.",
            "Acceptable data freshness requirements.",
        ),

        (
            "Stale data.",
            "Cache invalidation complexity.",
        ),
    ),

    (
        ArchitecturePattern.OUTBOX,

        (DriverCategory.CONSISTENCY,
         DriverCategory.INTEGRATION),

        "Evaluate reliable publication of events associated "
        "with committed business transactions.",

        (
            "Business transactions must publish events.",
            "A compatible persistence mechanism.",
        ),

        (
            "Duplicate delivery handling.",
            "Additional message processing lifecycle.",
        ),
    ),

    (
        ArchitecturePattern.BULKHEAD,

        (DriverCategory.RELIABILITY,
         DriverCategory.AVAILABILITY),

        "Evaluate resource isolation for critical workloads.",

        (
            "Identifiable shared resource contention.",
            "Defined isolation boundaries.",
        ),

        (
            "Additional resource allocation complexity.",
        ),
    ),

    (
        ArchitecturePattern.SAGA,

        (DriverCategory.CONSISTENCY,
         DriverCategory.INTEGRATION),

        "Evaluate compensation-based coordination only "
        "when business operations span independent services.",

        (
            "Distributed business transaction.",
            "Valid compensation operations.",
        ),

        (
            "Complex compensation and failure handling.",
            "Potential intermediate inconsistent states.",
        ),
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
# 13. SOURCE CONSISTENCY VALIDATION
# ============================================================


def validate_strategy_sources(
    context: ArchitectureContext,
    driver_report: DriverAnalysisReport,
    quality_report: QualityAnalysisReport,
) -> None:

    if context.diagnostics.readiness == ContextReadiness.BLOCKED:

        raise ValueError(
            "Blocked architecture context cannot be evaluated."
        )

    if driver_report.source_context_fingerprint != context.fingerprint:

        raise ValueError(
            "Architectural driver report is stale or unrelated."
        )

    if quality_report.source_context_fingerprint != context.fingerprint:

        raise ValueError(
            "Quality report is stale or unrelated."
        )

    if (
        quality_report.source_driver_fingerprint
        != driver_report.analysis_fingerprint
    ):

        raise ValueError(
            "Quality report references a different driver analysis."
        )

    for report in (driver_report, quality_report):

        if report.project != context.project.name:

            raise ValueError(
                "Architecture reports belong to different projects."
            )

        if (
            report.source_specification_id
            != context.source.specification_id
        ):

            raise ValueError(
                "Specification identifier mismatch."
            )

        if (
            report.source_specification_version
            != context.source.specification_version
        ):

            raise ValueError(
                "Specification version mismatch."
            )

    driver_ids = {
        driver.driver_id
        for driver in driver_report.drivers
    }

    for scenario in quality_report.scenarios:

        if not set(scenario.related_driver_ids).issubset(driver_ids):

            raise ValueError(
                "Quality scenario references an unknown driver."
            )


# ============================================================
# 14. DIMENSION ASSESSMENT
# ============================================================


def build_dimension_assessments(
    driver_report: DriverAnalysisReport,
    quality_report: QualityAnalysisReport,
) -> tuple[StrategyAssessment, ...]:

    assessments = []

    for dimension in AssessmentDimension:

        categories = DIMENSION_DRIVER_MAPPING.get(
            dimension,
            (),
        )

        attributes = DIMENSION_QUALITY_MAPPING.get(
            dimension,
            (),
        )

        drivers = [

            driver

            for driver in driver_report.drivers

            if set(driver.categories).intersection(categories)
        ]

        scenarios = [

            scenario

            for scenario in quality_report.scenarios

            if scenario.attribute in attributes
        ]

        evidence_references = unique_values(

            evidence.source_reference

            for driver in drivers

            for evidence in driver.evidence
        )

        questions = unique_values(

            question

            for driver in drivers

            for question in driver.decision_questions
        )

        has_evidence = bool(drivers or scenarios)

        assessments.append(

            StrategyAssessment(

                dimension=dimension,

                status=(

                    AssessmentStatus.REVIEW_REQUIRED

                    if has_evidence

                    else AssessmentStatus.NOT_EVALUATED
                ),

                rationale=(

                    "Relevant project evidence exists. "
                    "Candidate-specific suitability requires evaluation."

                    if has_evidence

                    else

                    "No directly classified evidence was identified. "
                    "Applicability must be assessed."
                ),

                related_driver_ids=tuple(

                    driver.driver_id

                    for driver in drivers
                ),

                related_scenario_ids=tuple(

                    scenario.scenario_id

                    for scenario in scenarios
                ),

                evidence_references=evidence_references,

                review_questions=questions,
            )
        )

    return tuple(assessments)


# ============================================================
# 15. SUPPORTING PATTERN IDENTIFICATION
# ============================================================


def identify_pattern_candidates(
    driver_report: DriverAnalysisReport,
    style: ArchitectureStyle,
) -> tuple[PatternCandidate, ...]:

    patterns = []

    for (
        pattern,
        categories,
        rationale,
        prerequisites,
        risks,
    ) in PATTERN_RULES:

        if (

            pattern == ArchitecturePattern.SAGA

            and style not in {

                ArchitectureStyle.MICROSERVICES,

                ArchitectureStyle.SERVICE_ORIENTED,

                ArchitectureStyle.HYBRID,
            }
        ):

            continue

        drivers = [

            driver

            for driver in driver_report.drivers

            if set(driver.categories).intersection(categories)
        ]

        detected_categories = {

            category

            for driver in drivers

            for category in driver.categories
        }

        if not set(categories).issubset(detected_categories):

            continue

        patterns.append(

            PatternCandidate(

                pattern=pattern,

                rationale=rationale,

                related_driver_ids=unique_values(

                    driver.driver_id

                    for driver in drivers
                ),

                prerequisites=prerequisites,

                risks=risks,

                review_required=True,
            )
        )

    return tuple(patterns)


# ============================================================
# 16. STRATEGY CANDIDATE CONSTRUCTION
# ============================================================


def create_strategy_candidate(
    context: ArchitectureContext,
    driver_report: DriverAnalysisReport,
    quality_report: QualityAnalysisReport,
    definition: ArchitectureStyleDefinition,
) -> ArchitectureStrategyCandidate:

    candidate_id = stable_identifier(

        "ASC",

        (
            f"{context.source.specification_id}:"

            f"{definition.style.value}"
        ),
    )

    return ArchitectureStrategyCandidate(

        candidate_id=candidate_id,

        style=definition.style,

        name=definition.name,

        description=definition.description,

        typical_complexity=definition.typical_complexity,

        status=StrategyStatus.CANDIDATE,

        strengths=definition.strengths,

        limitations=definition.limitations,

        prerequisites=definition.prerequisites,

        assessments=build_dimension_assessments(

            driver_report,

            quality_report,
        ),

        supporting_patterns=identify_pattern_candidates(

            driver_report,

            definition.style,
        ),

        evaluation_questions=definition.evaluation_questions,

        review_required=True,
    )


# ============================================================
# 17. ARCHITECTURE DECISION QUESTIONS
# ============================================================


def build_strategy_questions(
    context: ArchitectureContext,
    driver_report: DriverAnalysisReport,
    quality_report: QualityAnalysisReport,
) -> tuple[StrategyDecisionQuestion, ...]:

    questions = {}

    def add_question(
        category,
        question,
        rationale,
        driver_ids=(),
        scenario_ids=(),
        references=(),
    ):

        question_id = stable_identifier(

            "SDQ",

            f"{category}:{question}",
        )

        existing = questions.get(question_id)

        if existing is not None:

            driver_ids = unique_values(

                (*existing.related_driver_ids, *driver_ids)
            )

            scenario_ids = unique_values(

                (*existing.related_scenario_ids, *scenario_ids)
            )

            references = unique_values(

                (*existing.evidence_references, *references)
            )

        questions[question_id] = StrategyDecisionQuestion(

            question_id=question_id,

            category=category,

            question=question,

            rationale=rationale,

            related_driver_ids=tuple(driver_ids),

            related_scenario_ids=tuple(scenario_ids),

            evidence_references=tuple(references),
        )

    for driver in driver_report.drivers:

        for question in driver.decision_questions:

            add_question(

                "architectural_driver",

                question,

                "Architectural driver requires design evaluation.",

                driver_ids=(driver.driver_id,),

                references=tuple(

                    evidence.source_reference

                    for evidence in driver.evidence
                ),
            )

    for tradeoff in quality_report.potential_tradeoffs:

        add_question(

            "quality_tradeoff",

            tradeoff.decision_question,

            tradeoff.description,

            scenario_ids=tradeoff.related_scenario_ids,
        )

    for decision in context.approved_decisions:

        add_question(

            "approved_decision",

            (
                "How does the proposed strategy preserve "
                f"approved decision {decision.decision_id}?"
            ),

            decision.description,

            references=(

                f"project_decision:{decision.decision_id}",
            ),
        )

    add_question(

        "architecture_complexity",

        "What is the simplest architecture that satisfies "
        "the approved requirements and constraints?",

        "Unnecessary architectural complexity increases "
        "delivery and operational risk.",
    )

    add_question(

        "implementation_feasibility",

        "Can the available engineering and operational team "
        "implement and maintain the proposed architecture?",

        "Architecture selection must consider actual "
        "implementation capabilities.",
    )

    return tuple(

        sorted(

            questions.values(),

            key=lambda question: (

                question.category,

                question.question_id,
            ),
        )
    )


# ============================================================
# 18. MAIN ARCHITECTURE STRATEGY ENGINE
# ============================================================


def analyze_architecture_strategy(
    context: ArchitectureContext,
    driver_report: DriverAnalysisReport,
    quality_report: QualityAnalysisReport,
) -> ArchitectureStrategyReport:

    validate_strategy_sources(

        context,

        driver_report,

        quality_report,
    )

    candidates = tuple(

        create_strategy_candidate(

            context,

            driver_report,

            quality_report,

            definition,
        )

        for definition

        in ARCHITECTURE_STYLE_REGISTRY.values()
    )

    questions = build_strategy_questions(

        context,

        driver_report,

        quality_report,
    )

    fingerprint_payload = {

        "version": STRATEGY_ENGINE_VERSION,

        "principles_version": PRINCIPLES_VERSION,

        "source_context_fingerprint": context.fingerprint,

        "source_driver_fingerprint": (
            driver_report.analysis_fingerprint
        ),

        "source_quality_fingerprint": (
            quality_report.analysis_fingerprint
        ),

        "candidates": [

            candidate.model_dump(mode="json")

            for candidate in candidates
        ],

        "decision_questions": [

            question.model_dump(mode="json")

            for question in questions
        ],
    }

    return ArchitectureStrategyReport(

        principles_version=PRINCIPLES_VERSION,

        project=context.project.name,

        source_specification_id=(
            context.source.specification_id
        ),

        source_specification_version=(
            context.source.specification_version
        ),

        source_context_fingerprint=context.fingerprint,

        source_driver_fingerprint=(
            driver_report.analysis_fingerprint
        ),

        source_quality_fingerprint=(
            quality_report.analysis_fingerprint
        ),

        candidates=candidates,

        decision_questions=questions,

        recommended_candidate_id=None,

        recommendation_rationale=None,

        analysis_fingerprint=fingerprint(
            fingerprint_payload
        ),

        review_required=True,
    )


# ============================================================
# 19. STRATEGY GENERATION CONTEXT
# ============================================================


def build_strategy_context(
    report: ArchitectureStrategyReport,
) -> dict[str, Any]:

    return {

        "strategy_engine_version": report.version,

        "principles_version": report.principles_version,

        "source_context_fingerprint": (
            report.source_context_fingerprint
        ),

        "source_driver_fingerprint": (
            report.source_driver_fingerprint
        ),

        "source_quality_fingerprint": (
            report.source_quality_fingerprint
        ),

        "analysis_fingerprint": (
            report.analysis_fingerprint
        ),

        "candidates": [

            candidate.model_dump(mode="json")

            for candidate in report.candidates
        ],

        "decision_questions": [

            question.model_dump(mode="json")

            for question in report.decision_questions
        ],

        "architecture_principles": (
            build_principles_prompt("strategy")
        ),

        "interpretation_rules": [

            "Evaluate candidate-specific suitability using "
            "approved project evidence.",

            "Do not select architecture styles solely "
            "from project size.",

            "Prefer the least complex feasible architecture.",

            "Respect approved requirements and constraints.",

            "Preserve approved architectural decisions.",

            "Distinguish architecture structure from "
            "supporting patterns and deployment models.",

            "Do not treat generic style benefits as "
            "verified project outcomes.",

            "Do not invent numerical quality targets.",

            "Identify significant risks and trade-offs.",

            "Document why alternatives were rejected.",

            "Any recommendation remains a proposal "
            "until authorized approval.",
        ],

        "review_required": report.review_required,
    }


# ============================================================
# 20. ARCHITECTURE STRATEGY REGISTRY ACCESS
# ============================================================


def get_architecture_style(
    style: ArchitectureStyle,
) -> ArchitectureStyleDefinition:

    style = ArchitectureStyle(style)

    return ARCHITECTURE_STYLE_REGISTRY[style]


def list_architecture_styles() -> list[dict[str, Any]]:

    return [

        definition.model_dump(mode="json")

        for definition

        in ARCHITECTURE_STYLE_REGISTRY.values()
    ]


# ============================================================
# 21. ENGINE DIAGNOSTICS
# ============================================================


def get_strategy_engine_summary() -> dict[str, Any]:

    return {

        "version": STRATEGY_ENGINE_VERSION,

        "architecture_styles": len(
            ARCHITECTURE_STYLE_REGISTRY
        ),

        "supported_patterns": len(
            ArchitecturePattern
        ),

        "pattern_candidate_rules": len(
            PATTERN_RULES
        ),

        "assessment_dimensions": len(
            AssessmentDimension
        ),

        "styles": [

            style.value

            for style in ArchitectureStyle
        ],

        "processing_mode": "deterministic",

        "requires_ai_provider": False,

        "requires_database": False,

        "automatically_selects_architecture": False,

        "automatically_approves_architecture": False,
    }