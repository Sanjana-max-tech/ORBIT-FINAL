"""Canonical architecture model contracts for ORBIT.

Defines a shared architecture model from which consistent
architecture views and diagrams can be derived.

This module contains data contracts and structural validation.
It does not generate diagrams, execute AI requests, persist
architecture models or approve architecture designs.
"""

from enum import Enum

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)


CANONICAL_SCHEMA_VERSION = "1.0.0"


# ============================================================
# 1. ARCHITECTURE ELEMENT CLASSIFICATIONS
# ============================================================


class ElementType(str, Enum):

    PERSON = "person"
    ORGANIZATION = "organization"

    BUSINESS_CAPABILITY = "business_capability"
    BUSINESS_PROCESS = "business_process"

    SOFTWARE_SYSTEM = "software_system"
    EXTERNAL_SYSTEM = "external_system"

    APPLICATION = "application"
    CONTAINER = "container"
    COMPONENT = "component"
    MODULE = "module"
    SERVICE = "service"

    API = "api"
    INTERFACE = "interface"

    DATABASE = "database"
    DATA_STORE = "data_store"
    DATA_ENTITY = "data_entity"

    MESSAGE_BROKER = "message_broker"
    MESSAGE_QUEUE = "message_queue"
    CACHE = "cache"

    SECURITY_CONTROL = "security_control"
    IDENTITY_PROVIDER = "identity_provider"

    DEPLOYMENT_NODE = "deployment_node"
    NETWORK_RESOURCE = "network_resource"
    INFRASTRUCTURE = "infrastructure"

    MONITORING_SERVICE = "monitoring_service"
    LOGGING_SERVICE = "logging_service"

    EXTERNAL_RESOURCE = "external_resource"


class ArchitectureLayer(str, Enum):

    BUSINESS = "business"
    FUNCTIONAL = "functional"
    DOMAIN = "domain"
    APPLICATION = "application"
    DATA = "data"
    INTEGRATION = "integration"
    TECHNOLOGY = "technology"
    DEPLOYMENT = "deployment"
    OPERATIONS = "operations"
    SECURITY = "security"


class ElementOrigin(str, Enum):

    APPROVED_SPECIFICATION = "approved_specification"

    APPROVED_DECISION = "approved_decision"

    GENERATED_ARCHITECTURE = "generated_architecture"

    USER_DEFINED = "user_defined"

    AI_PROPOSED = "ai_proposed"

    DERIVED = "derived"


class ElementLifecycle(str, Enum):

    PROPOSED = "proposed"
    PLANNED = "planned"
    IMPLEMENTED = "implemented"
    DEPRECATED = "deprecated"
    RETIRED = "retired"
    UNKNOWN = "unknown"


class Criticality(str, Enum):

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNSPECIFIED = "unspecified"


class InformationSensitivity(str, Enum):

    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"


# ============================================================
# 2. RELATIONSHIP CLASSIFICATIONS
# ============================================================


class RelationshipType(str, Enum):

    USES = "uses"
    DEPENDS_ON = "depends_on"

    CONTAINS = "contains"

    IMPLEMENTS = "implements"
    REALIZES = "realizes"

    CALLS = "calls"
    EXPOSES = "exposes"

    SENDS_DATA = "sends_data"
    RECEIVES_DATA = "receives_data"

    READS = "reads"
    WRITES = "writes"

    PUBLISHES = "publishes"
    SUBSCRIBES = "subscribes"

    AUTHENTICATES = "authenticates"
    AUTHORIZES = "authorizes"
    PROTECTS = "protects"

    DEPLOYED_ON = "deployed_on"
    HOSTS = "hosts"

    MONITORS = "monitors"
    LOGS_TO = "logs_to"

    REPLICATES_TO = "replicates_to"
    BACKS_UP_TO = "backs_up_to"

    CONNECTS_TO = "connects_to"
    RELATED_TO = "related_to"


class CommunicationMode(str, Enum):

    SYNCHRONOUS = "synchronous"
    ASYNCHRONOUS = "asynchronous"
    BATCH = "batch"
    STREAMING = "streaming"
    NOT_APPLICABLE = "not_applicable"
    UNSPECIFIED = "unspecified"


class RelationshipDirection(str, Enum):

    DIRECTED = "directed"
    BIDIRECTIONAL = "bidirectional"


# ============================================================
# 3. BOUNDARY CLASSIFICATIONS
# ============================================================


class BoundaryType(str, Enum):

    SYSTEM = "system"
    APPLICATION = "application"
    DOMAIN = "domain"
    ORGANIZATION = "organization"
    TRUST = "trust"
    NETWORK = "network"
    DEPLOYMENT = "deployment"
    DATA = "data"
    EXTERNAL = "external"


# ============================================================
# 4. ARCHITECTURE VIEW CLASSIFICATIONS
# ============================================================


class ViewType(str, Enum):

    BUSINESS = "business"

    SYSTEM_CONTEXT = "system_context"
    CONTAINER = "container"
    COMPONENT = "component"

    DOMAIN = "domain"
    APPLICATION = "application"

    DATA = "data"
    INTEGRATION = "integration"

    SECURITY = "security"
    DEPLOYMENT = "deployment"
    OPERATIONS = "operations"

    REQUIREMENT_TRACEABILITY = "requirement_traceability"

    CUSTOM = "custom"


class ViewAudience(str, Enum):

    EXECUTIVE = "executive"
    BUSINESS_ANALYST = "business_analyst"
    ARCHITECT = "architect"
    DEVELOPER = "developer"
    SECURITY_ENGINEER = "security_engineer"
    OPERATIONS_ENGINEER = "operations_engineer"
    TEST_ENGINEER = "test_engineer"
    PROJECT_MANAGER = "project_manager"


# ============================================================
# 5. GOVERNANCE CLASSIFICATIONS
# ============================================================


class ModelStatus(str, Enum):

    DRAFT = "draft"
    REVIEW_REQUIRED = "review_required"
    VALIDATED = "validated"


class DecisionStatus(str, Enum):

    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class TraceType(str, Enum):

    IMPLEMENTATION = "implementation"
    DESIGN_SUPPORT = "design_support"
    CONSTRAINT = "constraint"
    SECURITY_CONTROL = "security_control"
    VERIFICATION = "verification"
    DEPENDENCY = "dependency"


# ============================================================
# 6. BASE MODEL
# ============================================================


class CanonicalModel(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        allow_inf_nan=False,
    )


# ============================================================
# 7. SHARED VALIDATION UTILITIES
# ============================================================


def validate_unique_values(
    values,
    field_name: str,
) -> None:

    if len(values) != len(set(values)):

        raise ValueError(
            f"Duplicate values in {field_name}."
        )


def validate_references(
    references,
    valid_identifiers: set[str],
    field_name: str,
) -> None:

    validate_unique_values(
        references,
        field_name,
    )

    unknown = set(references) - valid_identifiers

    if unknown:

        raise ValueError(

            f"Unknown references in {field_name}: "

            + ", ".join(sorted(unknown))
        )


# ============================================================
# 8. SOURCE PROVENANCE
# ============================================================


class ArchitectureSource(CanonicalModel):

    project_id: int = Field(gt=0)

    specification_id: int = Field(gt=0)

    specification_version: int = Field(ge=1)

    architecture_id: int | None = Field(
        default=None,
        gt=0,
    )

    architecture_version: int | None = Field(
        default=None,
        ge=1,
    )

    source_architecture_fingerprint: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )

    source_intelligence_fingerprint: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )

    source_assurance_fingerprint: str | None = Field(
        default=None,
        pattern=r"^[a-f0-9]{64}$",
    )


class SourceReference(CanonicalModel):

    source_type: ElementOrigin

    source_reference: str = Field(min_length=1)

    source_path: str | None = None

    source_element_id: str | None = None

    description: str = ""


# ============================================================
# 9. ARCHITECTURE ELEMENT
# ============================================================


class ArchitectureElement(CanonicalModel):

    element_id: str = Field(
        min_length=1,
        max_length=200,
    )

    name: str = Field(
        min_length=1,
        max_length=300,
    )

    element_type: ElementType

    layer: ArchitectureLayer

    description: str = ""

    responsibilities: tuple[str, ...] = ()

    technologies: tuple[str, ...] = ()

    capabilities: tuple[str, ...] = ()

    parent_element_id: str | None = None

    related_requirement_ids: tuple[str, ...] = ()

    source_references: tuple[SourceReference, ...] = ()

    lifecycle: ElementLifecycle = (
        ElementLifecycle.UNKNOWN
    )

    criticality: Criticality = (
        Criticality.UNSPECIFIED
    )

    sensitivity: InformationSensitivity = (
        InformationSensitivity.UNKNOWN
    )

    origin: ElementOrigin

    external: bool = False

    tags: tuple[str, ...] = ()

    @field_validator("element_id")
    @classmethod
    def validate_identifier(cls, value: str) -> str:

        if any(character.isspace() for character in value):

            raise ValueError(
                "Element identifiers cannot contain whitespace."
            )

        return value

    @model_validator(mode="after")
    def validate_element(self):

        if self.parent_element_id == self.element_id:

            raise ValueError(
                "An element cannot be its own parent."
            )

        validate_unique_values(

            self.related_requirement_ids,

            "related_requirement_ids",
        )

        validate_unique_values(

            self.technologies,

            "technologies",
        )

        validate_unique_values(

            self.tags,

            "tags",
        )

        if self.origin != ElementOrigin.AI_PROPOSED:

            if not self.source_references:

                raise ValueError(
                    "Non-proposed elements require "
                    "source provenance."
                )

        return self


# ============================================================
# 10. ARCHITECTURE RELATIONSHIP
# ============================================================


class ArchitectureRelationship(CanonicalModel):

    relationship_id: str = Field(
        min_length=1,
        max_length=200,
    )

    source_element_id: str = Field(min_length=1)

    target_element_id: str = Field(min_length=1)

    relationship_type: RelationshipType

    description: str = Field(min_length=1)

    direction: RelationshipDirection = (
        RelationshipDirection.DIRECTED
    )

    communication_mode: CommunicationMode = (
        CommunicationMode.UNSPECIFIED
    )

    protocol: str | None = None

    data_exchanged: tuple[str, ...] = ()

    related_requirement_ids: tuple[str, ...] = ()

    source_references: tuple[SourceReference, ...] = ()

    origin: ElementOrigin

    @model_validator(mode="after")
    def validate_relationship(self):

        if self.source_element_id == self.target_element_id:

            raise ValueError(
                "Self-referencing relationships are "
                "not supported by this schema version."
            )

        validate_unique_values(

            self.related_requirement_ids,

            "related_requirement_ids",
        )

        if self.relationship_type in {

            RelationshipType.CONTAINS,

            RelationshipType.DEPLOYED_ON,

            RelationshipType.HOSTS,
        }:

            if self.direction != RelationshipDirection.DIRECTED:

                raise ValueError(
                    "Containment and deployment relationships "
                    "must be directed."
                )

        if self.origin != ElementOrigin.AI_PROPOSED:

            if not self.source_references:

                raise ValueError(
                    "Non-proposed relationships require "
                    "source provenance."
                )

        return self


# ============================================================
# 11. ARCHITECTURE BOUNDARY
# ============================================================


class ArchitectureBoundary(CanonicalModel):

    boundary_id: str = Field(min_length=1)

    name: str = Field(min_length=1)

    boundary_type: BoundaryType

    description: str = ""

    parent_boundary_id: str | None = None

    element_ids: tuple[str, ...] = ()

    source_references: tuple[SourceReference, ...] = ()

    origin: ElementOrigin

    @model_validator(mode="after")
    def validate_boundary(self):

        if self.parent_boundary_id == self.boundary_id:

            raise ValueError(
                "A boundary cannot contain itself."
            )

        validate_unique_values(

            self.element_ids,

            "boundary element_ids",
        )

        if self.origin != ElementOrigin.AI_PROPOSED:

            if not self.source_references:

                raise ValueError(
                    "Non-proposed boundaries require "
                    "source provenance."
                )

        return self


# ============================================================
# 12. ARCHITECTURE STAKEHOLDER
# ============================================================


class ArchitectureStakeholder(CanonicalModel):

    stakeholder_id: str = Field(min_length=1)

    name: str = Field(min_length=1)

    role: str = Field(min_length=1)

    description: str = ""

    concern_ids: tuple[str, ...] = ()

    source_references: tuple[SourceReference, ...] = ()

    origin: ElementOrigin

    @model_validator(mode="after")
    def validate_stakeholder(self):

        validate_unique_values(

            self.concern_ids,

            "stakeholder concern_ids",
        )

        if self.origin != ElementOrigin.AI_PROPOSED:

            if not self.source_references:

                raise ValueError(
                    "Stakeholder requires source provenance."
                )

        return self


# ============================================================
# 13. ARCHITECTURE CONCERN
# ============================================================


class ArchitectureConcern(CanonicalModel):

    concern_id: str = Field(min_length=1)

    name: str = Field(min_length=1)

    description: str = Field(min_length=1)

    stakeholder_ids: tuple[str, ...] = ()

    related_requirement_ids: tuple[str, ...] = ()

    related_element_ids: tuple[str, ...] = ()

    source_references: tuple[SourceReference, ...] = ()

    origin: ElementOrigin

    @model_validator(mode="after")
    def validate_concern(self):

        validate_unique_values(

            self.stakeholder_ids,

            "stakeholder_ids",
        )

        validate_unique_values(

            self.related_requirement_ids,

            "related_requirement_ids",
        )

        validate_unique_values(

            self.related_element_ids,

            "related_element_ids",
        )

        if self.origin != ElementOrigin.AI_PROPOSED:

            if not self.source_references:

                raise ValueError(
                    "Architecture concern requires provenance."
                )

        return self


# ============================================================
# 14. ARCHITECTURE VIEW
# ============================================================


class ArchitectureView(CanonicalModel):

    view_id: str = Field(min_length=1)

    name: str = Field(min_length=1)

    view_type: ViewType

    description: str = ""

    purpose: str = Field(min_length=1)

    audience: tuple[ViewAudience, ...] = Field(
        min_length=1
    )

    scope_element_id: str | None = None

    element_ids: tuple[str, ...] = ()

    relationship_ids: tuple[str, ...] = ()

    boundary_ids: tuple[str, ...] = ()

    concern_ids: tuple[str, ...] = ()

    stakeholder_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_view(self):

        for field_name in (

            "audience",

            "element_ids",

            "relationship_ids",

            "boundary_ids",

            "concern_ids",

            "stakeholder_ids",
        ):

            validate_unique_values(

                getattr(self, field_name),

                field_name,
            )

        if not self.element_ids:

            raise ValueError(
                "Architecture view must contain elements."
            )

        return self


# ============================================================
# 15. ARCHITECTURE DECISION
# ============================================================


class CanonicalArchitectureDecision(CanonicalModel):

    decision_id: str = Field(min_length=1)

    title: str = Field(min_length=1)

    context: str = Field(min_length=1)

    decision: str = Field(min_length=1)

    rationale: str = Field(min_length=1)

    status: DecisionStatus = DecisionStatus.PROPOSED

    alternatives: tuple[str, ...] = ()

    consequences: tuple[str, ...] = ()

    affected_element_ids: tuple[str, ...] = ()

    related_requirement_ids: tuple[str, ...] = ()

    source_references: tuple[SourceReference, ...] = ()

    approved_project_decision_id: int | None = Field(
        default=None,
        gt=0,
    )

    @model_validator(mode="after")
    def validate_decision(self):

        if self.status == DecisionStatus.ACCEPTED:

            if self.approved_project_decision_id is None:

                raise ValueError(
                    "Accepted decisions require an approved "
                    "project decision reference."
                )

            if not any(

                reference.source_type
                == ElementOrigin.APPROVED_DECISION

                for reference in self.source_references
            ):

                raise ValueError(
                    "Accepted decisions require approved "
                    "decision provenance."
                )

        return self


# ============================================================
# 16. REQUIREMENT TRACEABILITY
# ============================================================


class RequirementTrace(CanonicalModel):

    trace_id: str = Field(min_length=1)

    requirement_id: str = Field(min_length=1)

    trace_type: TraceType

    element_ids: tuple[str, ...] = ()

    relationship_ids: tuple[str, ...] = ()

    decision_ids: tuple[str, ...] = ()

    description: str = ""

    source_references: tuple[SourceReference, ...] = ()

    @model_validator(mode="after")
    def validate_trace(self):

        if not (

            self.element_ids

            or self.relationship_ids

            or self.decision_ids
        ):

            raise ValueError(
                "Requirement trace requires an "
                "architecture reference."
            )

        if self.trace_type == TraceType.IMPLEMENTATION:

            if not self.element_ids:

                raise ValueError(
                    "Implementation trace requires "
                    "architecture elements."
                )

        for field_name in (

            "element_ids",

            "relationship_ids",

            "decision_ids",
        ):

            validate_unique_values(

                getattr(self, field_name),

                field_name,
            )

        return self


# ============================================================
# 17. HIERARCHY VALIDATION
# ============================================================


def validate_hierarchy(
    parent_index: dict[str, str | None],
    hierarchy_name: str,
) -> None:

    completed = set()

    for identifier in parent_index:

        current = identifier

        visited = set()

        while current is not None:

            if current in completed:

                break

            if current in visited:

                raise ValueError(
                    f"Circular hierarchy detected in "
                    f"{hierarchy_name}: {current}"
                )

            if current not in parent_index:

                raise ValueError(
                    f"Unknown parent in "
                    f"{hierarchy_name}: {current}"
                )

            visited.add(current)

            current = parent_index[current]

        completed.update(visited)


# ============================================================
# 18. CANONICAL ARCHITECTURE MODEL
# ============================================================


class CanonicalArchitectureModel(CanonicalModel):

    schema_version: str = CANONICAL_SCHEMA_VERSION

    model_id: str = Field(min_length=1)

    model_version: int = Field(
        default=1,
        ge=1,
    )

    project_name: str = Field(min_length=1)

    description: str = ""

    source: ArchitectureSource

    status: ModelStatus = ModelStatus.DRAFT

    approved_requirement_ids: tuple[str, ...] = ()

    elements: tuple[ArchitectureElement, ...] = ()

    relationships: tuple[
        ArchitectureRelationship, ...
    ] = ()

    boundaries: tuple[
        ArchitectureBoundary, ...
    ] = ()

    stakeholders: tuple[
        ArchitectureStakeholder, ...
    ] = ()

    concerns: tuple[
        ArchitectureConcern, ...
    ] = ()

    views: tuple[
        ArchitectureView, ...
    ] = ()

    decisions: tuple[
        CanonicalArchitectureDecision, ...
    ] = ()

    requirement_traces: tuple[
        RequirementTrace, ...
    ] = ()

    assumptions: tuple[str, ...] = ()

    unresolved_questions: tuple[str, ...] = ()

    # --------------------------------------------------------
    # Model statistics
    # --------------------------------------------------------

    @computed_field
    @property
    def element_count(self) -> int:

        return len(self.elements)

    @computed_field
    @property
    def relationship_count(self) -> int:

        return len(self.relationships)

    @computed_field
    @property
    def view_count(self) -> int:

        return len(self.views)

    @computed_field
    @property
    def boundary_count(self) -> int:

        return len(self.boundaries)

    @computed_field
    @property
    def referenced_requirement_count(self) -> int:

        return len({

            trace.requirement_id

            for trace in self.requirement_traces
        })

    @computed_field
    @property
    def implementation_trace_count(self) -> int:

        return len({

            trace.requirement_id

            for trace in self.requirement_traces

            if trace.trace_type == TraceType.IMPLEMENTATION
        })

    @computed_field
    @property
    def requirement_reference_percentage(self) -> float:

        if not self.approved_requirement_ids:

            return 0.0

        return round(

            self.referenced_requirement_count

            / len(self.approved_requirement_ids)

            * 100,

            2,
        )

    @computed_field
    @property
    def human_review_required(self) -> bool:

        return True

    # --------------------------------------------------------
    # Complete model validation
    # --------------------------------------------------------

    @model_validator(mode="after")
    def validate_model(self):

        if self.schema_version != CANONICAL_SCHEMA_VERSION:

            raise ValueError(
                "Unsupported canonical schema version."
            )

        validate_unique_values(

            self.approved_requirement_ids,

            "approved_requirement_ids",
        )

        collections = (

            (self.elements, "element_id"),

            (self.relationships, "relationship_id"),

            (self.boundaries, "boundary_id"),

            (self.stakeholders, "stakeholder_id"),

            (self.concerns, "concern_id"),

            (self.views, "view_id"),

            (self.decisions, "decision_id"),

            (self.requirement_traces, "trace_id"),
        )

        for collection, identifier_field in collections:

            identifiers = [

                getattr(item, identifier_field)

                for item in collection
            ]

            validate_unique_values(

                identifiers,

                identifier_field,
            )

        requirement_ids = set(
            self.approved_requirement_ids
        )

        element_ids = {

            item.element_id

            for item in self.elements
        }

        relationship_ids = {

            item.relationship_id

            for item in self.relationships
        }

        boundary_ids = {

            item.boundary_id

            for item in self.boundaries
        }

        stakeholder_ids = {

            item.stakeholder_id

            for item in self.stakeholders
        }

        concern_ids = {

            item.concern_id

            for item in self.concerns
        }

        decision_ids = {

            item.decision_id

            for item in self.decisions
        }

        relationship_index = {

            item.relationship_id: item

            for item in self.relationships
        }

        # ----------------------------------------------------
        # Validate element hierarchy and requirements.
        # ----------------------------------------------------

        validate_hierarchy(

            {

                item.element_id: item.parent_element_id

                for item in self.elements
            },

            "architecture elements",
        )

        for element in self.elements:

            validate_references(

                element.related_requirement_ids,

                requirement_ids,

                f"{element.element_id}.requirements",
            )

        # ----------------------------------------------------
        # Validate relationship endpoints.
        # ----------------------------------------------------

        parent_index = {

            item.element_id: item.parent_element_id

            for item in self.elements
        }

        for relationship in self.relationships:

            if relationship.source_element_id not in element_ids:

                raise ValueError(

                    "Unknown relationship source: "

                    + relationship.source_element_id
                )

            if relationship.target_element_id not in element_ids:

                raise ValueError(

                    "Unknown relationship target: "

                    + relationship.target_element_id
                )

            validate_references(

                relationship.related_requirement_ids,

                requirement_ids,

                f"{relationship.relationship_id}.requirements",
            )

            if (

                relationship.relationship_type

                == RelationshipType.CONTAINS
            ):

                if (

                    parent_index[
                        relationship.target_element_id
                    ]

                    != relationship.source_element_id
                ):

                    raise ValueError(
                        "Containment relationship conflicts "
                        "with the element hierarchy."
                    )

        # ----------------------------------------------------
        # Validate boundaries.
        # ----------------------------------------------------

        validate_hierarchy(

            {

                item.boundary_id: item.parent_boundary_id

                for item in self.boundaries
            },

            "architecture boundaries",
        )

        for boundary in self.boundaries:

            validate_references(

                boundary.element_ids,

                element_ids,

                f"{boundary.boundary_id}.elements",
            )

        # ----------------------------------------------------
        # Validate stakeholders and concerns.
        # ----------------------------------------------------

        for stakeholder in self.stakeholders:

            validate_references(

                stakeholder.concern_ids,

                concern_ids,

                f"{stakeholder.stakeholder_id}.concerns",
            )

        for concern in self.concerns:

            validate_references(

                concern.stakeholder_ids,

                stakeholder_ids,

                f"{concern.concern_id}.stakeholders",
            )

            validate_references(

                concern.related_requirement_ids,

                requirement_ids,

                f"{concern.concern_id}.requirements",
            )

            validate_references(

                concern.related_element_ids,

                element_ids,

                f"{concern.concern_id}.elements",
            )

        # ----------------------------------------------------
        # Validate architecture views.
        # ----------------------------------------------------

        for view in self.views:

            validate_references(

                view.element_ids,

                element_ids,

                f"{view.view_id}.elements",
            )

            validate_references(

                view.relationship_ids,

                relationship_ids,

                f"{view.view_id}.relationships",
            )

            validate_references(

                view.boundary_ids,

                boundary_ids,

                f"{view.view_id}.boundaries",
            )

            validate_references(

                view.concern_ids,

                concern_ids,

                f"{view.view_id}.concerns",
            )

            validate_references(

                view.stakeholder_ids,

                stakeholder_ids,

                f"{view.view_id}.stakeholders",
            )

            if view.scope_element_id is not None:

                if view.scope_element_id not in element_ids:

                    raise ValueError(
                        "Architecture view has an unknown scope."
                    )

            visible_elements = set(view.element_ids)

            for relationship_id in view.relationship_ids:

                relationship = relationship_index[
                    relationship_id
                ]

                if (

                    relationship.source_element_id
                    not in visible_elements

                    or relationship.target_element_id
                    not in visible_elements
                ):

                    raise ValueError(
                        f"View {view.view_id} contains "
                        "a relationship with hidden endpoints."
                    )

        # ----------------------------------------------------
        # Validate architecture decisions.
        # ----------------------------------------------------

        for decision in self.decisions:

            validate_references(

                decision.affected_element_ids,

                element_ids,

                f"{decision.decision_id}.elements",
            )

            validate_references(

                decision.related_requirement_ids,

                requirement_ids,

                f"{decision.decision_id}.requirements",
            )

        # ----------------------------------------------------
        # Validate requirement traces.
        # ----------------------------------------------------

        for trace in self.requirement_traces:

            if trace.requirement_id not in requirement_ids:

                raise ValueError(
                    "Trace references an unapproved requirement."
                )

            validate_references(

                trace.element_ids,

                element_ids,

                f"{trace.trace_id}.elements",
            )

            validate_references(

                trace.relationship_ids,

                relationship_ids,

                f"{trace.trace_id}.relationships",
            )

            validate_references(

                trace.decision_ids,

                decision_ids,

                f"{trace.trace_id}.decisions",
            )

        # ----------------------------------------------------
        # Basic readiness conditions.
        # ----------------------------------------------------

        if self.status == ModelStatus.VALIDATED:

            if not self.elements:

                raise ValueError(
                    "An empty architecture cannot be validated."
                )

            if not self.approved_requirement_ids:

                raise ValueError(
                    "Validated architecture requires "
                    "approved requirements."
                )

            if not self.views:

                raise ValueError(
                    "Validated architecture requires views."
                )

            if self.unresolved_questions:

                raise ValueError(
                    "Validated architecture contains "
                    "unresolved questions."
                )

        return self


# ============================================================
# 19. SCHEMA DIAGNOSTICS
# ============================================================


def get_canonical_schema_summary() -> dict:

    return {

        "version": CANONICAL_SCHEMA_VERSION,

        "element_types": len(ElementType),

        "architecture_layers": len(ArchitectureLayer),

        "relationship_types": len(RelationshipType),

        "boundary_types": len(BoundaryType),

        "view_types": len(ViewType),

        "stakeholder_audiences": len(ViewAudience),

        "trace_types": len(TraceType),

        "source_provenance": True,

        "element_hierarchy_validation": True,

        "boundary_hierarchy_validation": True,

        "relationship_endpoint_validation": True,

        "view_consistency_validation": True,

        "requirement_reference_validation": True,

        "duplicate_identifier_validation": True,

        "direct_diagram_generation": False,

        "automatic_persistence": False,

        "automatic_approval": False,
    }