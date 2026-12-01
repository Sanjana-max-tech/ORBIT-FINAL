"""Architecture principles and governance policies.

Defines the engineering principles used to guide architecture
generation, strategy selection and architecture evaluation.

This module does not call AI providers, access the database,
or independently approve generated architectures.
"""

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.architecture_context import (
    ArchitectureContext,
    ContextProfile,
)


PRINCIPLES_VERSION = "1.0.0"


# ============================================================
# 1. PRINCIPLE CLASSIFICATIONS
# ============================================================


class PrincipleCategory(str, Enum):

    BUSINESS = "business"
    STRUCTURAL = "structural"
    DOMAIN = "domain"
    DATA = "data"
    INTEGRATION = "integration"
    SECURITY = "security"
    RELIABILITY = "reliability"
    PERFORMANCE = "performance"
    SCALABILITY = "scalability"
    MAINTAINABILITY = "maintainability"
    DEPLOYMENT = "deployment"
    OPERATIONS = "operations"
    GOVERNANCE = "governance"
    ECONOMICS = "economics"


class PrincipleLevel(str, Enum):
    """Strength of an architecture policy."""

    MANDATORY = "mandatory"
    RECOMMENDED = "recommended"
    CONDITIONAL = "conditional"


# ============================================================
# 2. PRINCIPLE CONTRACT
# ============================================================


class ArchitecturePrinciple(BaseModel):
    """An engineering policy and its evaluation expectations."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    principle_id: str = Field(
        pattern=r"^AP-[A-Z]+-\d{3}$"
    )

    name: str = Field(min_length=1)

    category: PrincipleCategory

    level: PrincipleLevel

    statement: str = Field(min_length=1)

    rationale: str = Field(min_length=1)

    implications: tuple[str, ...] = Field(
        min_length=1
    )

    evaluation_criteria: tuple[str, ...] = Field(
        min_length=1
    )

    applicability: str = "All software architectures."

    exception_policy: str = (
        "Any deviation requires documented rationale, "
        "impact analysis and authorized review."
    )


# ============================================================
# 3. PRINCIPLE CREATION
# ============================================================


def create_principle(
    principle_id: str,
    name: str,
    category: PrincipleCategory,
    level: PrincipleLevel,
    statement: str,
    rationale: str,
    implications: tuple[str, ...],
    evaluation_criteria: tuple[str, ...],
    applicability: str = "All software architectures.",
) -> ArchitecturePrinciple:
    """Create a validated architecture principle."""

    return ArchitecturePrinciple(
        principle_id=principle_id,
        name=name,
        category=category,
        level=level,
        statement=statement,
        rationale=rationale,
        implications=implications,
        evaluation_criteria=evaluation_criteria,
        applicability=applicability,
    )


# ============================================================
# 4. BUSINESS ARCHITECTURE PRINCIPLES
# ============================================================


BUSINESS_PRINCIPLES = (

    create_principle(
        "AP-BUS-001",
        "Business Alignment",
        PrincipleCategory.BUSINESS,
        PrincipleLevel.MANDATORY,

        "Architecture must support approved business "
        "objectives and requirements.",

        "Technology decisions must deliver identifiable "
        "business value.",

        (
            "Map architecture elements to approved requirements.",
            "Respect approved project scope.",
            "Separate approved needs from AI recommendations.",
        ),

        (
            "Every major functional requirement has design coverage.",
            "Major design decisions have business justification.",
            "Unapproved functionality is not presented as mandatory.",
        ),
    ),

    create_principle(
        "AP-BUS-002",
        "Stakeholder Concerns",
        PrincipleCategory.BUSINESS,
        PrincipleLevel.MANDATORY,

        "Architecture must address relevant stakeholder concerns.",

        "Different stakeholders require different architectural "
        "information and quality outcomes.",

        (
            "Identify stakeholders from available evidence.",
            "Associate concerns with architectural viewpoints.",
            "Record unknown stakeholder needs as open questions.",
        ),

        (
            "Relevant stakeholder concerns are documented.",
            "Architecture views address identified concerns.",
        ),
    ),

    create_principle(
        "AP-BUS-003",
        "Scope Integrity",
        PrincipleCategory.BUSINESS,
        PrincipleLevel.MANDATORY,

        "Architecture must respect approved scope boundaries.",

        "Uncontrolled scope expansion increases cost and complexity.",

        (
            "Identify in-scope and out-of-scope capabilities.",
            "Treat additional capabilities as proposals.",
        ),

        (
            "Architecture does not silently expand approved scope.",
            "Optional enhancements are explicitly identified.",
        ),
    ),
)


# ============================================================
# 5. STRUCTURAL ARCHITECTURE PRINCIPLES
# ============================================================


STRUCTURAL_PRINCIPLES = (

    create_principle(
        "AP-STR-001",
        "Architectural Simplicity",
        PrincipleCategory.STRUCTURAL,
        PrincipleLevel.MANDATORY,

        "Select the least complex architecture that satisfies "
        "approved requirements and constraints.",

        "Unnecessary complexity increases delivery cost, "
        "operational risk and maintenance effort.",

        (
            "Compare feasible architecture alternatives.",
            "Avoid introducing infrastructure without justification.",
            "Do not select microservices solely because of project size.",
        ),

        (
            "Architectural complexity has documented justification.",
            "Simpler feasible alternatives have been considered.",
        ),
    ),

    create_principle(
        "AP-STR-002",
        "Separation of Concerns",
        PrincipleCategory.STRUCTURAL,
        PrincipleLevel.MANDATORY,

        "Separate responsibilities with distinct reasons to change.",

        "Clear responsibility boundaries improve maintainability "
        "and reduce unintended side effects.",

        (
            "Define presentation and application responsibilities.",
            "Separate business rules from infrastructure concerns.",
            "Prevent UI components from bypassing business controls.",
        ),

        (
            "Components have clearly defined responsibilities.",
            "Business rules are not unnecessarily duplicated.",
        ),
    ),

    create_principle(
        "AP-STR-003",
        "High Cohesion",
        PrincipleCategory.STRUCTURAL,
        PrincipleLevel.RECOMMENDED,

        "Group closely related responsibilities together.",

        "Cohesive components are easier to understand, "
        "change and verify.",

        (
            "Group functionality by related business capabilities.",
            "Avoid unrelated responsibilities in shared modules.",
        ),

        (
            "Module responsibilities are logically related.",
            "Module boundaries have clear rationale.",
        ),
    ),

    create_principle(
        "AP-STR-004",
        "Controlled Coupling",
        PrincipleCategory.STRUCTURAL,
        PrincipleLevel.MANDATORY,

        "Dependencies must be explicit and appropriately controlled.",

        "Excessive coupling makes changes expensive and unpredictable.",

        (
            "Define component interfaces.",
            "Avoid unnecessary circular dependencies.",
            "Prevent uncontrolled access to component internals.",
        ),

        (
            "Important dependencies are documented.",
            "Dependency cycles are identified and justified or resolved.",
        ),
    ),

    create_principle(
        "AP-STR-005",
        "Explicit Architecture Boundaries",
        PrincipleCategory.STRUCTURAL,
        PrincipleLevel.MANDATORY,

        "Define system boundaries and component responsibilities.",

        "Explicit boundaries prevent ambiguous ownership "
        "and inconsistent implementation.",

        (
            "Identify internal and external systems.",
            "Document communication across boundaries.",
            "Assign responsibility for important capabilities.",
        ),

        (
            "System context is clearly defined.",
            "Components have identifiable responsibilities.",
            "External dependencies are represented.",
        ),
    ),
)


# ============================================================
# 6. DOMAIN ARCHITECTURE PRINCIPLES
# ============================================================


DOMAIN_PRINCIPLES = (

    create_principle(
        "AP-DOM-001",
        "Business Capability Decomposition",
        PrincipleCategory.DOMAIN,
        PrincipleLevel.RECOMMENDED,

        "Organize architecture around meaningful business capabilities.",

        "Business-oriented decomposition improves alignment "
        "between requirements and implementation.",

        (
            "Identify core business capabilities.",
            "Separate supporting and generic capabilities where useful.",
            "Avoid forcing unnecessary domain abstractions.",
        ),

        (
            "Major business capabilities have implementation ownership.",
            "Domain boundaries reflect actual project requirements.",
        ),
    ),

    create_principle(
        "AP-DOM-002",
        "Business Rule Ownership",
        PrincipleCategory.DOMAIN,
        PrincipleLevel.MANDATORY,

        "Important business rules must have explicit ownership.",

        "Duplicated or inconsistent rules can cause "
        "incorrect business outcomes.",

        (
            "Identify authoritative business rule enforcement.",
            "Enforce critical rules at trusted application boundaries.",
        ),

        (
            "Major business rules have identifiable enforcement points.",
            "Critical rules cannot be bypassed through alternate clients.",
        ),
    ),
)


# ============================================================
# 7. DATA ARCHITECTURE PRINCIPLES
# ============================================================


DATA_PRINCIPLES = (

    create_principle(
        "AP-DAT-001",
        "Data Ownership",
        PrincipleCategory.DATA,
        PrincipleLevel.MANDATORY,

        "Persistent business data must have identifiable ownership.",

        "Clear ownership prevents conflicting updates "
        "and ambiguous responsibilities.",

        (
            "Identify authoritative data stores.",
            "Define permitted data access paths.",
            "Assign ownership of important entities.",
        ),

        (
            "Major entities have identifiable owners.",
            "Data access responsibilities are documented.",
        ),

        "Systems that create, process or persist business data.",
    ),

    create_principle(
        "AP-DAT-002",
        "Data Integrity and Consistency",
        PrincipleCategory.DATA,
        PrincipleLevel.MANDATORY,

        "Preserve required business invariants and data consistency.",

        "Invalid or inconsistent data can undermine "
        "the entire application.",

        (
            "Define transaction boundaries.",
            "Identify required consistency guarantees.",
            "Use appropriate database and application constraints.",
        ),

        (
            "Critical business invariants are identified.",
            "Consistency mechanisms match business requirements.",
        ),

        "Systems that maintain business state.",
    ),

    create_principle(
        "AP-DAT-003",
        "Data Lifecycle Management",
        PrincipleCategory.DATA,
        PrincipleLevel.RECOMMENDED,

        "Define how important data is created, retained and removed.",

        "Uncontrolled data retention increases operational "
        "and security risks.",

        (
            "Identify retention and deletion requirements.",
            "Consider archival and recovery requirements.",
            "Do not invent regulatory retention periods.",
        ),

        (
            "Applicable data lifecycle requirements are addressed.",
            "Unspecified retention policies are identified.",
        ),
    ),
)


# ============================================================
# 8. INTEGRATION ARCHITECTURE PRINCIPLES
# ============================================================


INTEGRATION_PRINCIPLES = (

    create_principle(
        "AP-INT-001",
        "Contract-First Integration",
        PrincipleCategory.INTEGRATION,
        PrincipleLevel.MANDATORY,

        "Important integration boundaries must have explicit contracts.",

        "Clear contracts reduce integration failures "
        "and compatibility problems.",

        (
            "Define request and response responsibilities.",
            "Document authentication and error behavior.",
            "Define compatibility expectations.",
        ),

        (
            "Major interfaces have documented contracts.",
            "Integration consumers and providers are identifiable.",
        ),

        "Systems exposing or consuming integration interfaces.",
    ),

    create_principle(
        "AP-INT-002",
        "Integration Failure Handling",
        PrincipleCategory.INTEGRATION,
        PrincipleLevel.MANDATORY,

        "External dependency failures must be handled explicitly.",

        "External services may be unavailable, slow or inconsistent.",

        (
            "Define appropriate timeout behavior.",
            "Use bounded retries only where safe.",
            "Consider idempotency for retried operations.",
            "Define fallback or failure responses.",
        ),

        (
            "Critical integration failures have handling strategies.",
            "Retries do not create uncontrolled duplicate operations.",
        ),

        "Systems communicating with external dependencies.",
    ),
)


# ============================================================
# 9. SECURITY ARCHITECTURE PRINCIPLES
# ============================================================


SECURITY_PRINCIPLES = (

    create_principle(
        "AP-SEC-001",
        "Secure by Design",
        PrincipleCategory.SECURITY,
        PrincipleLevel.MANDATORY,

        "Security must be incorporated into architecture decisions.",

        "Security controls are more effective when designed "
        "into system boundaries.",

        (
            "Identify assets and trust boundaries.",
            "Identify relevant threats.",
            "Define security controls at appropriate layers.",
        ),

        (
            "Relevant trust boundaries are documented.",
            "Important security risks have proposed controls.",
        ),
    ),

    create_principle(
        "AP-SEC-002",
        "Least Privilege",
        PrincipleCategory.SECURITY,
        PrincipleLevel.MANDATORY,

        "Grant only the permissions required for an operation.",

        "Excessive privileges increase the impact of compromise.",

        (
            "Define authorization boundaries.",
            "Restrict administrative operations.",
            "Enforce permissions at trusted boundaries.",
        ),

        (
            "Privileged operations have access controls.",
            "Authorization does not depend solely on the frontend.",
        ),
    ),

    create_principle(
        "AP-SEC-003",
        "Sensitive Data Protection",
        PrincipleCategory.SECURITY,
        PrincipleLevel.MANDATORY,

        "Protect sensitive information according to its classification.",

        "Unauthorized disclosure can harm users and organizations.",

        (
            "Identify sensitive data.",
            "Keep credentials outside source code.",
            "Define appropriate protection in transit and at rest.",
            "Prevent sensitive data from entering unnecessary logs.",
        ),

        (
            "Sensitive data handling is documented.",
            "Secrets management responsibilities are defined.",
        ),
    ),

    create_principle(
        "AP-SEC-004",
        "Explicit Trust Boundaries",
        PrincipleCategory.SECURITY,
        PrincipleLevel.MANDATORY,

        "Do not assume that network location establishes trust.",

        "Internal and external communication can both be compromised.",

        (
            "Identify authenticated identities.",
            "Validate untrusted input.",
            "Apply appropriate authorization across boundaries.",
        ),

        (
            "Important trust transitions are represented.",
            "Untrusted inputs have validation responsibilities.",
        ),
    ),
)


# ============================================================
# 10. RELIABILITY PRINCIPLES
# ============================================================


RELIABILITY_PRINCIPLES = (

    create_principle(
        "AP-REL-001",
        "Failure-Aware Design",
        PrincipleCategory.RELIABILITY,
        PrincipleLevel.MANDATORY,

        "Architecture must consider relevant failure scenarios.",

        "Software dependencies and infrastructure can fail.",

        (
            "Identify important failure modes.",
            "Consider partial failures.",
            "Define expected failure behavior.",
        ),

        (
            "Critical failure scenarios are documented.",
            "Failure behavior is consistent with business requirements.",
        ),
    ),

    create_principle(
        "AP-REL-002",
        "Recovery Readiness",
        PrincipleCategory.RELIABILITY,
        PrincipleLevel.RECOMMENDED,

        "Define recovery mechanisms appropriate to business criticality.",

        "Recovery capability reduces the impact of disruption.",

        (
            "Consider backup and restoration.",
            "Identify recovery dependencies.",
            "Use approved recovery objectives when available.",
            "Do not invent RTO or RPO commitments.",
        ),

        (
            "Recovery responsibilities are identified.",
            "Unspecified recovery targets remain open decisions.",
        ),
    ),

    create_principle(
        "AP-REL-003",
        "Controlled Failure Propagation",
        PrincipleCategory.RELIABILITY,
        PrincipleLevel.RECOMMENDED,

        "Limit the impact of failures across architecture boundaries.",

        "Uncontrolled failures can affect otherwise healthy components.",

        (
            "Identify critical shared dependencies.",
            "Consider resource isolation where appropriate.",
            "Avoid unnecessary cascading failure paths.",
        ),

        (
            "Important failure propagation risks are identified.",
            "Isolation mechanisms are justified by requirements.",
        ),
    ),
)


# ============================================================
# 11. PERFORMANCE AND SCALABILITY
# ============================================================


PERFORMANCE_PRINCIPLES = (

    create_principle(
        "AP-PER-001",
        "Measurable Performance",
        PrincipleCategory.PERFORMANCE,
        PrincipleLevel.MANDATORY,

        "Performance claims must be supported by measurable targets "
        "or explicitly identified assumptions.",

        "Unverified performance claims cannot guide reliable design.",

        (
            "Use approved latency and throughput requirements.",
            "Identify relevant workloads.",
            "Define performance verification approaches.",
            "Do not invent numerical service commitments.",
        ),

        (
            "Performance targets are traceable or explicitly proposed.",
            "Important performance risks are documented.",
        ),
    ),

    create_principle(
        "AP-PER-002",
        "Resource Efficiency",
        PrincipleCategory.PERFORMANCE,
        PrincipleLevel.RECOMMENDED,

        "Use computing resources efficiently without compromising "
        "required system behavior.",

        "Unnecessary resource consumption increases operational cost.",

        (
            "Identify expensive operations.",
            "Consider efficient data access.",
            "Introduce caching only when justified.",
        ),

        (
            "Performance optimizations have documented rationale.",
            "Caching consistency risks are considered where applicable.",
        ),
    ),
)


SCALABILITY_PRINCIPLES = (

    create_principle(
        "AP-SCL-001",
        "Evidence-Based Scalability",
        PrincipleCategory.SCALABILITY,
        PrincipleLevel.MANDATORY,

        "Scaling strategies must reflect expected workload "
        "and approved growth requirements.",

        "Premature scaling introduces unnecessary complexity.",

        (
            "Identify known workload characteristics.",
            "Compare vertical and horizontal scaling where applicable.",
            "Introduce distributed infrastructure only when justified.",
        ),

        (
            "Scaling decisions have supporting evidence or assumptions.",
            "Unspecified capacity requirements are documented.",
        ),
    ),
)


# ============================================================
# 12. MAINTAINABILITY PRINCIPLES
# ============================================================


MAINTAINABILITY_PRINCIPLES = (

    create_principle(
        "AP-MNT-001",
        "Maintainable Architecture",
        PrincipleCategory.MAINTAINABILITY,
        PrincipleLevel.MANDATORY,

        "Architecture must support understandable and controlled change.",

        "Software evolves throughout its operational lifetime.",

        (
            "Use clear component responsibilities.",
            "Avoid unnecessary abstraction.",
            "Document important dependency relationships.",
        ),

        (
            "Architecture is understandable by implementation teams.",
            "Major change boundaries are identifiable.",
        ),
    ),

    create_principle(
        "AP-MNT-002",
        "Testability",
        PrincipleCategory.MAINTAINABILITY,
        PrincipleLevel.MANDATORY,

        "Architecture must support verification of required behavior.",

        "A design that cannot be verified cannot be trusted.",

        (
            "Identify important verification boundaries.",
            "Support functional and integration verification.",
            "Define user-facing acceptance verification.",
        ),

        (
            "Major requirements have verification approaches.",
            "Critical business behavior can be independently assessed.",
        ),
    ),

    create_principle(
        "AP-MNT-003",
        "Evolutionary Architecture",
        PrincipleCategory.MAINTAINABILITY,
        PrincipleLevel.RECOMMENDED,

        "Allow architecture to evolve without unnecessary disruption.",

        "Requirements, technology and operational needs change.",

        (
            "Consider compatibility requirements.",
            "Identify expensive or irreversible decisions.",
            "Document migration considerations.",
        ),

        (
            "Major evolution risks are identified.",
            "Important architectural decisions remain traceable.",
        ),
    ),
)


# ============================================================
# 13. DEPLOYMENT AND OPERATIONS
# ============================================================


DEPLOYMENT_PRINCIPLES = (

    create_principle(
        "AP-DEP-001",
        "Reproducible Deployment",
        PrincipleCategory.DEPLOYMENT,
        PrincipleLevel.RECOMMENDED,

        "Deployment should be repeatable and controlled.",

        "Manual and inconsistent deployment increases failure risk.",

        (
            "Define runtime dependencies.",
            "Identify deployment configuration.",
            "Consider rollback and migration procedures.",
        ),

        (
            "Deployment responsibilities are documented.",
            "Runtime dependencies are identifiable.",
        ),
    ),

    create_principle(
        "AP-DEP-002",
        "Configuration Separation",
        PrincipleCategory.DEPLOYMENT,
        PrincipleLevel.MANDATORY,

        "Environment-specific configuration must be separated "
        "from application implementation.",

        "Hardcoded environment values reduce portability "
        "and can expose secrets.",

        (
            "Separate credentials from source code.",
            "Identify environment-specific configuration.",
            "Define secure configuration management.",
        ),

        (
            "Configuration responsibilities are documented.",
            "Secrets are not treated as ordinary application settings.",
        ),
    ),
)


OPERATIONS_PRINCIPLES = (

    create_principle(
        "AP-OPS-001",
        "Operational Observability",
        PrincipleCategory.OPERATIONS,
        PrincipleLevel.MANDATORY,

        "Architecture must support understanding system behavior "
        "during normal operation and failure.",

        "Operational problems cannot be resolved reliably "
        "without sufficient visibility.",

        (
            "Identify important operational signals.",
            "Define logging and monitoring responsibilities.",
            "Consider correlation across distributed boundaries.",
        ),

        (
            "Critical components have observability expectations.",
            "Operational failures can be investigated.",
        ),
    ),

    create_principle(
        "AP-OPS-002",
        "Operational Ownership",
        PrincipleCategory.OPERATIONS,
        PrincipleLevel.RECOMMENDED,

        "Important operational responsibilities must be identifiable.",

        "Ambiguous ownership delays incident resolution.",

        (
            "Identify responsibility for runtime components.",
            "Define operational support expectations.",
            "Record unresolved ownership decisions.",
        ),

        (
            "Critical operational responsibilities are documented.",
            "Unknown ownership is explicitly identified.",
        ),
    ),
)


# ============================================================
# 14. ARCHITECTURE GOVERNANCE
# ============================================================


GOVERNANCE_PRINCIPLES = (

    create_principle(
        "AP-GOV-001",
        "Evidence Traceability",
        PrincipleCategory.GOVERNANCE,
        PrincipleLevel.MANDATORY,

        "Major architectural decisions must be traceable "
        "to requirements, constraints or explicit assumptions.",

        "Traceability enables architecture review "
        "and controlled change.",

        (
            "Preserve requirement references.",
            "Record supporting architectural evidence.",
            "Distinguish approved facts from proposed designs.",
        ),

        (
            "Major decisions have identifiable supporting evidence.",
            "Unsupported assumptions are explicitly marked.",
        ),
    ),

    create_principle(
        "AP-GOV-002",
        "Documented Architectural Decisions",
        PrincipleCategory.GOVERNANCE,
        PrincipleLevel.MANDATORY,

        "Significant architecture decisions must record "
        "their rationale and consequences.",

        "Undocumented decisions become difficult to evaluate "
        "or reconsider.",

        (
            "Record the decision context.",
            "Consider feasible alternatives.",
            "Document benefits, risks and trade-offs.",
        ),

        (
            "Major decisions have documented rationale.",
            "Important trade-offs are visible to reviewers.",
        ),
    ),

    create_principle(
        "AP-GOV-003",
        "Architecture View Consistency",
        PrincipleCategory.GOVERNANCE,
        PrincipleLevel.MANDATORY,

        "Architecture views must represent a consistent design.",

        "Contradictory diagrams and documentation "
        "cause implementation errors.",

        (
            "Reuse stable architecture element identifiers.",
            "Maintain consistent component relationships.",
            "Derive diagrams from authoritative design information "
            "where practical.",
        ),

        (
            "Architecture views do not contradict one another.",
            "Major components are consistently identified.",
        ),
    ),

    create_principle(
        "AP-GOV-004",
        "Human Architecture Approval",
        PrincipleCategory.GOVERNANCE,
        PrincipleLevel.MANDATORY,

        "AI-generated architecture must remain a proposal "
        "until authorized approval.",

        "Architecture decisions require accountable engineering judgment.",

        (
            "Preserve existing approval workflows.",
            "Expose unresolved architecture findings.",
            "Prevent automatic approval by generation agents.",
        ),

        (
            "Generated architecture remains subject to human review.",
            "Approval is not inferred from AI confidence.",
        ),
    ),
)


# ============================================================
# 15. ARCHITECTURE ECONOMICS
# ============================================================


ECONOMICS_PRINCIPLES = (

    create_principle(
        "AP-ECO-001",
        "Cost-Aware Architecture",
        PrincipleCategory.ECONOMICS,
        PrincipleLevel.RECOMMENDED,

        "Consider implementation and operational cost "
        "when selecting architecture alternatives.",

        "Technically feasible designs may still be "
        "economically unsuitable.",

        (
            "Consider infrastructure and licensing costs.",
            "Consider development and maintenance effort.",
            "Respect approved budget constraints.",
            "Do not invent financial commitments.",
        ),

        (
            "Major cost implications are documented.",
            "Budget assumptions are explicitly identified.",
        ),
    ),

    create_principle(
        "AP-ECO-002",
        "Implementation Feasibility",
        PrincipleCategory.ECONOMICS,
        PrincipleLevel.MANDATORY,

        "Architecture must be achievable within known "
        "organizational and technical constraints.",

        "A theoretically sound architecture may be impractical "
        "for the available delivery environment.",

        (
            "Consider available engineering capabilities.",
            "Consider technology and deployment constraints.",
            "Identify unresolved implementation dependencies.",
        ),

        (
            "Major implementation risks are documented.",
            "Required capabilities and dependencies are identifiable.",
        ),
    ),
)


# ============================================================
# 16. COMPLETE PRINCIPLE REGISTRY
# ============================================================


ARCHITECTURE_PRINCIPLES = (
    BUSINESS_PRINCIPLES
    + STRUCTURAL_PRINCIPLES
    + DOMAIN_PRINCIPLES
    + DATA_PRINCIPLES
    + INTEGRATION_PRINCIPLES
    + SECURITY_PRINCIPLES
    + RELIABILITY_PRINCIPLES
    + PERFORMANCE_PRINCIPLES
    + SCALABILITY_PRINCIPLES
    + MAINTAINABILITY_PRINCIPLES
    + DEPLOYMENT_PRINCIPLES
    + OPERATIONS_PRINCIPLES
    + GOVERNANCE_PRINCIPLES
    + ECONOMICS_PRINCIPLES
)


PRINCIPLE_INDEX = {
    principle.principle_id: principle
    for principle in ARCHITECTURE_PRINCIPLES
}


if len(PRINCIPLE_INDEX) != len(ARCHITECTURE_PRINCIPLES):
    raise RuntimeError(
        "Duplicate architecture principle identifiers detected."
    )


# ============================================================
# 17. PROFILE-SPECIFIC PRINCIPLE SELECTION
# ============================================================


COMMON_CATEGORIES = frozenset({
    PrincipleCategory.BUSINESS,
    PrincipleCategory.SECURITY,
    PrincipleCategory.GOVERNANCE,
})


PROFILE_CATEGORIES = {

    ContextProfile.CORE: frozenset(PrincipleCategory),

    ContextProfile.STRATEGY: frozenset(PrincipleCategory),

    ContextProfile.DOMAIN: frozenset({
        PrincipleCategory.DOMAIN,
        PrincipleCategory.STRUCTURAL,
        PrincipleCategory.DATA,
    }),

    ContextProfile.APPLICATION: frozenset({
        PrincipleCategory.STRUCTURAL,
        PrincipleCategory.DOMAIN,
        PrincipleCategory.MAINTAINABILITY,
        PrincipleCategory.INTEGRATION,
    }),

    ContextProfile.BEHAVIORAL: frozenset({
        PrincipleCategory.DOMAIN,
        PrincipleCategory.STRUCTURAL,
        PrincipleCategory.DATA,
        PrincipleCategory.RELIABILITY,
    }),

    ContextProfile.DATA: frozenset({
        PrincipleCategory.DATA,
        PrincipleCategory.RELIABILITY,
        PrincipleCategory.PERFORMANCE,
    }),

    ContextProfile.INTEGRATION: frozenset({
        PrincipleCategory.INTEGRATION,
        PrincipleCategory.RELIABILITY,
        PrincipleCategory.DATA,
    }),

    ContextProfile.SECURITY: frozenset({
        PrincipleCategory.SECURITY,
        PrincipleCategory.DATA,
        PrincipleCategory.INTEGRATION,
        PrincipleCategory.OPERATIONS,
    }),

    ContextProfile.DEPLOYMENT: frozenset({
        PrincipleCategory.DEPLOYMENT,
        PrincipleCategory.RELIABILITY,
        PrincipleCategory.SCALABILITY,
        PrincipleCategory.OPERATIONS,
        PrincipleCategory.ECONOMICS,
    }),

    ContextProfile.OPERATIONS: frozenset({
        PrincipleCategory.OPERATIONS,
        PrincipleCategory.RELIABILITY,
        PrincipleCategory.PERFORMANCE,
        PrincipleCategory.DEPLOYMENT,
    }),

    ContextProfile.REVIEW: frozenset(PrincipleCategory),

    ContextProfile.FULL: frozenset(PrincipleCategory),
}


# ============================================================
# 18. PUBLIC PRINCIPLE RETRIEVAL
# ============================================================


def get_architecture_principles(
    profile: ContextProfile = ContextProfile.FULL,
) -> list[ArchitecturePrinciple]:
    """Return relevant principles for a generation profile."""

    profile = ContextProfile(profile)

    categories = (
        PROFILE_CATEGORIES[profile]
        | COMMON_CATEGORIES
    )

    return [
        principle
        for principle in ARCHITECTURE_PRINCIPLES
        if (
            principle.category in categories
            or principle.level == PrincipleLevel.MANDATORY
        )
    ]


def get_principle(
    principle_id: str,
) -> ArchitecturePrinciple:
    """Retrieve a principle by its stable identifier."""

    if principle_id not in PRINCIPLE_INDEX:
        raise ValueError(
            f"Unknown architecture principle: {principle_id}"
        )

    return PRINCIPLE_INDEX[principle_id]


# ============================================================
# 19. PROJECT GOVERNANCE CONTEXT
# ============================================================


def build_principles_context(
    context: ArchitectureContext,
    profile: ContextProfile = ContextProfile.CORE,
) -> dict[str, Any]:
    """
    Prepare architecture governance information.

    Applicability and compliance must be evaluated against
    project evidence by the architecture assurance layer.
    """

    profile = ContextProfile(profile)

    principles = get_architecture_principles(profile)

    return {
        "principles_version": PRINCIPLES_VERSION,

        "project": context.project.name,

        "source_context_fingerprint": context.fingerprint,

        "profile": profile.value,

        "principles": [
            principle.model_dump(mode="json")
            for principle in principles
        ],

        "approved_constraints": (
            context.specification.model_dump(mode="json")
            .get("constraints", [])
        ),

        "approved_decisions": [
            decision.model_dump(mode="json")
            for decision in context.approved_decisions
        ],

        "governance_rules": [
            "Approved requirements and constraints "
            "must be respected.",

            "Do not invent approved business requirements, "
            "technologies or quality targets.",

            "Evaluate applicability using project evidence.",

            "Record non-applicable principles with rationale.",

            "Identify conflicts between approved decisions "
            "and architecture principles.",

            "Do not silently override approved decisions.",

            "Unresolved mandatory principle violations "
            "require engineering review.",

            "AI recommendations remain proposals until approved.",
        ],
    }


# ============================================================
# 20. COMPACT GENERATION POLICY
# ============================================================


def build_principles_prompt(
    profile: ContextProfile = ContextProfile.CORE,
) -> str:
    """
    Build compact architecture guidance for an AI request.

    Full evaluation criteria remain available separately
    for architecture assurance.
    """

    principles = get_architecture_principles(profile)

    lines = [
        "ARCHITECTURE GOVERNANCE POLICY",
        f"Policy version: {PRINCIPLES_VERSION}",
        "",
        "Apply relevant principles to the supplied project evidence.",
        "Do not invent requirements or approved decisions.",
        "Explain non-applicability and significant trade-offs.",
        "",
    ]

    for principle in principles:

        lines.append(
            f"[{principle.principle_id}] "
            f"({principle.level.value.upper()}) "
            f"{principle.name}: "
            f"{principle.statement}"
        )

    return "\n".join(lines)


# ============================================================
# 21. PRINCIPLE REGISTRY DIAGNOSTICS
# ============================================================


def get_principles_summary() -> dict[str, Any]:
    """Return registry statistics for engineering diagnostics."""

    category_counts = {
        category.value: 0
        for category in PrincipleCategory
    }

    level_counts = {
        level.value: 0
        for level in PrincipleLevel
    }

    for principle in ARCHITECTURE_PRINCIPLES:

        category_counts[
            principle.category.value
        ] += 1

        level_counts[
            principle.level.value
        ] += 1

    return {
        "version": PRINCIPLES_VERSION,

        "total_principles": len(
            ARCHITECTURE_PRINCIPLES
        ),

        "categories": category_counts,

        "levels": level_counts,
    }