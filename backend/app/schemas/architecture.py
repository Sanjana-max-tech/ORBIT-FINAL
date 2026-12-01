"""Validated architecture documents and review API payloads."""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DesignItem(StrictModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    related_requirement_ids: list[str] = Field(default_factory=list)


class ArchitectureDriver(DesignItem):
    priority: str = ""
    constraints: list[str] = Field(default_factory=list)
    implications: str = ""


class ApplicationModule(DesignItem):
    dependencies: list[str] = Field(default_factory=list)
    interfaces: list[str] = Field(default_factory=list)
    data_ownership: list[str] = Field(default_factory=list)
    security_considerations: list[str] = Field(default_factory=list)


class ComponentInterface(DesignItem):
    owner_component_id: str
    contract: str = ""


class AccessPermission(DesignItem):
    role: str | None = None
    action: str


class OwnershipRule(StrictModel):
    entity_id: str
    owner_attribute: str
    subject: Literal["authenticated_principal"]
    rule: str


class SecurityControl(DesignItem):
    policy: str = ""
    risk_references: list[str] = Field(default_factory=list)
    permission_ids: list[str] = Field(default_factory=list)
    entity_ids: list[str] = Field(default_factory=list)
    enforcement_component_ids: list[str] = Field(default_factory=list)
    ownership_rules: list[OwnershipRule] = Field(default_factory=list)


class ExternalIntegration(DesignItem):
    external_system: str
    status: Literal["confirmed", "proposed"] = "proposed"
    evidence_reference: str | None = None
    data_exchanged: list[str] = Field(default_factory=list)
    authentication: str = ""
    failure_behavior: str = ""
    retry: str = ""
    timeout: str = ""
    security_constraints: list[str] = Field(default_factory=list)


class RuntimeService(DesignItem):
    component_ids: list[str] = Field(default_factory=list)
    kind: Literal["application", "database", "worker", "infrastructure"]
    dependencies: list[str] = Field(default_factory=list)
    environments: list[str] = Field(default_factory=list)
    network_boundary: str = ""
    environment_variables: list[str] = Field(default_factory=list)
    secret_references: list[str] = Field(default_factory=list)
    storage: str = ""
    health_check: str = ""
    failure_behavior: str = ""
    critical: bool = True


class VerificationStrategy(StrictModel):
    tool: str
    unit_boundaries: list[str] = Field(default_factory=list)
    integration_boundaries: list[str] = Field(default_factory=list)
    integration_approach: str = ""


class OperationalControl(DesignItem):
    kind: Literal["logging", "metrics", "tracing", "error_monitoring", "health",
                  "backup", "recovery", "maintenance", "incident_response", "testing"]
    service_ids: list[str] = Field(default_factory=list)
    responsibility: str = ""
    verification: VerificationStrategy | None = None


class ArchitectureComponent(StrictModel):
    component_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    responsibilities: list[str] = Field(default_factory=list)
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    related_requirement_ids: list[str] = Field(default_factory=list)
    requirement_coverage: dict[str, str] = Field(default_factory=dict)
    technology_choices: list[str] = Field(default_factory=list)
    component_type: str = ""
    module_id: str | None = None
    provided_interfaces: list[str] = Field(default_factory=list)
    required_interfaces: list[str] = Field(default_factory=list)
    runtime_boundary: str = ""


class SystemArchitecture(StrictModel):
    overview: str = ""
    application_type: str = ""
    architectural_style: str = ""
    components: list[ArchitectureComponent] = Field(default_factory=list)
    communication_patterns: list[str] = Field(default_factory=list)
    external_integrations: list[str] = Field(default_factory=list)
    interaction_flow: list[str] = Field(default_factory=list)


class DatabaseAttribute(StrictModel):
    name: str = Field(min_length=1)
    data_type: str = ""
    nullable: bool = True


class DatabaseEntityArchitecture(StrictModel):
    entity_id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    attributes: list[DatabaseAttribute] = Field(default_factory=list)
    primary_keys: list[str] = Field(default_factory=list)
    foreign_keys: list[dict[str, str]] = Field(default_factory=list)
    index_recommendations: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    data_owner: str | None = None
    sensitivity: Literal["public", "internal", "confidential", "restricted", "unknown"] = "unknown"
    related_requirement_ids: list[str] = Field(default_factory=list)


class DatabaseRelationship(StrictModel):
    from_entity: str = Field(min_length=1)
    to_entity: str = Field(min_length=1)
    relationship: str = Field(min_length=1)


class DatabaseArchitecture(StrictModel):
    selection: str = ""
    justification: str = ""
    entities: list[DatabaseEntityArchitecture] = Field(default_factory=list)
    relationships: list[DatabaseRelationship] = Field(default_factory=list)
    index_recommendations: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    data_ownership: list[str] = Field(default_factory=list)
    diagram_source: str = ""


class APIArchitecture(StrictModel):
    api_id: str = ""
    owner_component_id: str = ""
    method: str = ""
    endpoint: str = ""
    purpose: str = ""
    request_schema: dict[str, Any] = Field(default_factory=dict)
    response_schema: dict[str, Any] = Field(default_factory=dict)
    authentication_required: bool = True
    authentication_scheme: Literal["bearer", "basic", "session_cookie"] | None = None
    authorization_requirements: str = ""
    authorization_control_id: str | None = None
    entity_ids: list[str] = Field(default_factory=list)
    owned_entity_ids: list[str] = Field(default_factory=list)
    path_parameters: dict[str, dict[str, Any]] = Field(default_factory=dict)
    error_responses: dict[str, str] = Field(default_factory=dict)
    validation_rules: list[str] = Field(default_factory=list)
    related_components: list[str] = Field(default_factory=list)
    related_requirement_ids: list[str] = Field(default_factory=list)


class APIConvention(DesignItem):
    api_ids: list[str] = Field(default_factory=list)
    resources: str = ""
    methods: str = ""
    responses_and_errors: str = ""


class TechnologyChoice(StrictModel):
    category: str
    technology: str
    rationale: str = ""
    source: str = ""
    related_requirement_ids: list[str] = Field(default_factory=list)


class TechnologyArchitecture(StrictModel):
    user_selected: list[TechnologyChoice] = Field(default_factory=list)
    inherited: list[TechnologyChoice] = Field(default_factory=list)
    recommended: list[TechnologyChoice] = Field(default_factory=list)
    alternatives_considered: list[TechnologyChoice] = Field(default_factory=list)
    compatibility_concerns: list[str] = Field(default_factory=list)


class SecurityArchitecture(StrictModel):
    api_auth_scheme: Literal["bearer", "basic", "session_cookie"] | None = None
    session_cookie_name: str | None = None
    authentication: list[str] = Field(default_factory=list)
    authorization: list[str] = Field(default_factory=list)
    role_permissions: list[str] = Field(default_factory=list)
    permissions: list[AccessPermission] = Field(default_factory=list)
    data_protection: list[str] = Field(default_factory=list)
    input_validation: list[str] = Field(default_factory=list)
    api_security: list[str] = Field(default_factory=list)
    secret_management: list[str] = Field(default_factory=list)
    trust_boundaries: list[str] = Field(default_factory=list)
    threat_considerations: list[str] = Field(default_factory=list)


class DeploymentArchitecture(StrictModel):
    topology: str = ""
    runtime_requirements: list[str] = Field(default_factory=list)
    database_deployment: str = ""
    infrastructure_dependencies: list[str] = Field(default_factory=list)
    environment_configuration: list[str] = Field(default_factory=list)
    scaling_considerations: list[str] = Field(default_factory=list)
    monitoring_recommendations: list[str] = Field(default_factory=list)


class ArchitectureDecision(StrictModel):
    decision_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=255)
    context: str = ""
    decision: str = ""
    rationale: str = ""
    alternatives_considered: list[str] = Field(default_factory=list)
    advantages: list[str] = Field(default_factory=list)
    disadvantages: list[str] = Field(default_factory=list)
    consequences: list[str] = Field(default_factory=list)
    related_requirement_ids: list[str] = Field(default_factory=list)
    status: Literal["proposed", "accepted", "rejected"] = "proposed"
    decision_source: Literal["ai_proposal", "user_decision"] = "ai_proposal"


class MermaidDiagram(StrictModel):
    diagram_type: Literal["system", "component", "database", "deployment", "sequence"]
    source: str = Field(min_length=1)
    title: str | None = Field(default=None, max_length=200)


class EvidenceReference(StrictModel):
    source_type: str
    source_reference: str | None = None
    description: str
    related_requirement_ids: list[str] = Field(default_factory=list)


class ArchitectureDocument(StrictModel):
    contract_version: Literal[1] | None = None
    drivers: list[ArchitectureDriver] = Field(default_factory=list)
    design_assumptions: list[str] = Field(default_factory=list)
    modules: list[ApplicationModule] = Field(default_factory=list)
    interfaces: list[ComponentInterface] = Field(default_factory=list)
    integrations: list[ExternalIntegration] = Field(default_factory=list)
    security_controls: list[SecurityControl] = Field(default_factory=list)
    runtime_services: list[RuntimeService] = Field(default_factory=list)
    operational_controls: list[OperationalControl] = Field(default_factory=list)
    system: SystemArchitecture = Field(default_factory=SystemArchitecture)
    database: DatabaseArchitecture = Field(default_factory=DatabaseArchitecture)
    apis: list[APIArchitecture] = Field(default_factory=list)
    api_conventions: list[APIConvention] = Field(default_factory=list)
    technology: TechnologyArchitecture = Field(default_factory=TechnologyArchitecture)
    security: SecurityArchitecture = Field(default_factory=SecurityArchitecture)
    deployment: DeploymentArchitecture = Field(default_factory=DeploymentArchitecture)
    decisions: list[ArchitectureDecision] = Field(default_factory=list)
    diagrams: list[MermaidDiagram] = Field(default_factory=list)
    evidence_references: list[EvidenceReference] = Field(default_factory=list)


class ArchitectureIssue(StrictModel):
    code: str
    message: str
    path: str | None = None
    requirement_ids: list[str] = Field(default_factory=list)
    severity: Literal["BLOCKER", "WARNING", "INFORMATION"] = "BLOCKER"


class ArchitectureValidation(StrictModel):
    ready_for_review: bool = False
    errors: list[ArchitectureIssue] = Field(default_factory=list)
    warnings: list[ArchitectureIssue] = Field(default_factory=list)
    recommendations: list[ArchitectureIssue] = Field(default_factory=list)
    uncovered_requirement_ids: list[str] = Field(default_factory=list)
    traceability: dict[str, dict[str, list[str]]] = Field(default_factory=dict)
    api_contract: dict[str, Any] | None = None
    source: dict[str, Any] = Field(default_factory=dict)


class ArchitectureGenerationRequest(StrictModel):
    source_specification_id: int | None = Field(default=None, ge=1)


class ArchitectureRevisionRequest(StrictModel):
    architecture: ArchitectureDocument | None = None
    change_summary: str = Field(min_length=1, max_length=10000)


class ArchitectureReviewRequest(StrictModel):
    review_note: str | None = Field(default=None, max_length=10000)


class ArchitectureVersionOut(StrictModel):
    id: int
    project_id: int
    version: int
    source_specification_id: int
    source_current: bool = False
    change_impact: dict[str, Any] = Field(default_factory=dict)
    status: Literal["draft", "in_review", "approved", "rejected"]
    architecture: ArchitectureDocument
    diagrams: list[MermaidDiagram]
    validation: ArchitectureValidation
    decisions: list[ArchitectureDecision]
    revision_summary: str | None = None
    reviewer_id: str | None = None
    review_note: str | None = None
    reviewed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    model_config = ConfigDict(from_attributes=True)
