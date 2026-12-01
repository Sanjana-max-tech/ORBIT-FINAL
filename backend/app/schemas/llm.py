from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.json_schema import SkipJsonSchema

from app.schemas.persistence import Category, Priority


RequirementKind = Literal["FR", "NFR", "BR", "API", "DATA", "REQ"]
RequirementOrigin = Literal[
    "user_text", "llm_explicit", "inferred", "recommendation",
    "confirmed_after_clarification", "unknown",
]


class AcceptanceCriterion(BaseModel):
    description: str = Field(min_length=1)
    basis: str = Field(min_length=1)


class LLMRequirement(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=1)
    category: Category = "unclassified"
    evidence: Literal["explicit", "inferred", "recommendation", "inferred_recommendation"]
    requirement_kind: RequirementKind = "REQ"
    suggestion_id: str | None = None
    source_text: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    priority: Priority | None = None
    rationale: str | None = None


class ExplicitRequirement(LLMRequirement):
    evidence: Literal["explicit"]
    evidence_assessment: Literal["supported", "contradicted", "uncertain"]
    requirement_kind: RequirementKind
    acceptance_criteria: list[AcceptanceCriterion]


class UserRole(BaseModel):
    role_id: str | None = None
    name: str = Field(min_length=1)
    description: str = ""
    permissions: list[str] = Field(default_factory=list)
    source_text: str | None = None
    origin: Literal["user_text", "llm_explicit", "inferred", "confirmed_after_clarification"] = "inferred"


class UserWorkflow(BaseModel):
    workflow_id: str | None = None
    name: str = Field(min_length=1)
    actor: str | None = None
    steps: list[str] = Field(default_factory=list)
    related_requirement_titles: list[str] = Field(default_factory=list)
    source_text: str | None = None
    origin: Literal["user_text", "llm_explicit", "inferred", "confirmed_after_clarification"] = "inferred"


class BusinessRule(BaseModel):
    rule_id: str | None = None
    description: str = Field(min_length=1)
    source_text: str | None = None
    origin: Literal[
        "user_text", "llm_explicit", "inferred", "confirmed_after_clarification"
    ] = "inferred"


class TechnicalConstraint(BaseModel):
    description: str = Field(min_length=1)
    rationale: str | None = None
    source_text: str | None = None
    origin: Literal[
        "user_text", "llm_explicit", "recommendation", "confirmed_after_clarification"
    ] = "recommendation"


class TechnicalSpecification(BaseModel):
    programming_language: list[TechnicalConstraint] = Field(default_factory=list)
    frontend: list[TechnicalConstraint] = Field(default_factory=list)
    backend: list[TechnicalConstraint] = Field(default_factory=list)
    database: list[TechnicalConstraint] = Field(default_factory=list)
    ai_ml: list[TechnicalConstraint] = Field(default_factory=list)
    apis: list[TechnicalConstraint] = Field(default_factory=list)
    integrations: list[TechnicalConstraint] = Field(default_factory=list)
    infrastructure: list[TechnicalConstraint] = Field(default_factory=list)
    deployment: list[TechnicalConstraint] = Field(default_factory=list)
    authentication: list[TechnicalConstraint] = Field(default_factory=list)
    authorization: list[TechnicalConstraint] = Field(default_factory=list)
    security_privacy: list[TechnicalConstraint] = Field(default_factory=list)
    performance: list[TechnicalConstraint] = Field(default_factory=list)
    scalability: list[TechnicalConstraint] = Field(default_factory=list)
    reliability: list[TechnicalConstraint] = Field(default_factory=list)
    availability: list[TechnicalConstraint] = Field(default_factory=list)
    accessibility: list[TechnicalConstraint] = Field(default_factory=list)
    constraints: list[TechnicalConstraint] = Field(default_factory=list)


class TechnologyPreferences(BaseModel):
    programming_language: list[TechnicalConstraint] = Field(default_factory=list)
    frontend: list[TechnicalConstraint] = Field(default_factory=list)
    backend: list[TechnicalConstraint] = Field(default_factory=list)
    database: list[TechnicalConstraint] = Field(default_factory=list)
    ai_ml: list[TechnicalConstraint] = Field(default_factory=list)
    integrations: list[TechnicalConstraint] = Field(default_factory=list)
    deployment: list[TechnicalConstraint] = Field(default_factory=list)


class DataEntity(BaseModel):
    entity_id: str | None = None
    name: str = Field(min_length=1)
    attributes: list[str] = Field(default_factory=list)
    relationships: list[str] = Field(default_factory=list)
    data_owner: str | None = None
    validation_rules: list[str] = Field(default_factory=list)
    source_text: str | None = None
    origin: Literal["user_text", "llm_explicit", "inferred", "confirmed_after_clarification"] = "inferred"


class RequirementDependencyItem(BaseModel):
    dependency_id: str | None = None
    requirement_title: str = Field(min_length=1)
    depends_on_title: str = Field(min_length=1)
    origin: Literal[
        "user_text", "llm_explicit", "inferred", "confirmed_after_clarification", "unknown"
    ] = "inferred"
    source_text: str | None = None


class SpecificationIssue(BaseModel):
    description: str = Field(min_length=1)
    related_requirement_titles: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    severity: Literal["low", "medium", "high"]


class ScopeItem(BaseModel):
    description: str = Field(min_length=1)
    origin: Literal["user_text", "llm_explicit", "inferred", "confirmed_after_clarification"] = "inferred"
    source_text: str | None = None


class ProjectScope(BaseModel):
    in_scope: list[ScopeItem] = Field(default_factory=list)
    out_of_scope: list[ScopeItem] = Field(default_factory=list)


class RiskMitigation(BaseModel):
    risk: str = Field(min_length=1)
    mitigation: str | None = None
    origin: Literal["user_text", "llm_explicit", "inferred", "confirmed_after_clarification"] = "inferred"
    source_text: str | None = None


class TechnologyJustification(BaseModel):
    category: str = Field(min_length=1)
    technology: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    origin: Literal["user_text", "llm_explicit", "inferred", "recommendation", "confirmed_after_clarification"] = "recommendation"
    source_text: str | None = None


class ProjectReadiness(BaseModel):
    score: int = Field(ge=0, le=100)
    status: Literal["needs_clarification", "ready_for_review"]
    rationale: list[str] = Field(default_factory=list)


class ProjectClassification(BaseModel):
    project_types: list[str] = Field(default_factory=list)
    primary_project_type: str = "Other software system"
    business_domains: list[str] = Field(default_factory=list)
    primary_business_domain: str = "Other"
    technology_preferences: list[str] = Field(default_factory=list)
    classification_basis: Literal["explicit_text", "semantic_fallback", "fallback"] = "fallback"


class ComplexityAssessment(BaseModel):
    level: Literal["simple", "moderate", "complex", "enterprise-level"] = "simple"
    score: int = Field(default=0, ge=0)
    reasons: list[str] = Field(default_factory=list)
    method: str = "deterministic_rule_score"


class PrioritizedClarificationQuestion(BaseModel):
    question: str = Field(min_length=1)
    priority: Literal["critical", "important", "optional"] = "important"
    category: str = "scope"


class ProjectSemanticAnalysis(BaseModel):
    ai_processing: SkipJsonSchema[dict[str, Any]] = Field(default_factory=dict)
    model_config = ConfigDict(extra="forbid")

    project_type: str | None = None
    objectives: list[str] = Field(default_factory=list)
    problem_statement: str | None = None
    proposed_solution: str | None = None
    intended_users: list[str] = Field(default_factory=list)
    expected_outcomes: list[str] = Field(default_factory=list)
    requirements: list[ExplicitRequirement] = Field(default_factory=list)
    inferred_requirements: list[LLMRequirement] = Field(default_factory=list)
    recommendations: list[LLMRequirement] = Field(default_factory=list)
    user_roles: list[UserRole] = Field(default_factory=list)
    workflows: list[UserWorkflow] = Field(default_factory=list)
    modules: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    scope: ProjectScope = Field(default_factory=ProjectScope)
    technology_justifications: list[TechnologyJustification] = Field(default_factory=list)
    risk_mitigations: list[RiskMitigation] = Field(default_factory=list)
    open_decisions: list[str] = Field(default_factory=list)
    sections_requiring_information: list[str] = Field(default_factory=list)
    business_rules: list[BusinessRule] = Field(default_factory=list)
    technical_specification: TechnicalSpecification = Field(default_factory=TechnicalSpecification)
    data_entities: list[DataEntity] = Field(default_factory=list)
    dependencies: list[RequirementDependencyItem] = Field(default_factory=list)
    external_integrations: list[str] = Field(default_factory=list)
    security_requirements: list[str] = Field(default_factory=list)
    infrastructure_requirements: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    potential_risks: list[str] = Field(default_factory=list)
    ambiguities: list[SpecificationIssue] = Field(default_factory=list)
    contradictions: list[SpecificationIssue] = Field(default_factory=list)
    critical_missing_information: list[str] = Field(default_factory=list)
    objective_clarity: Literal["clear", "unclear"] = "unclear"


class AnalyzedRequirement(BaseModel):
    requirement_id: str | None = None
    title: str
    description: str
    category: Category
    priority: Priority
    requirement_kind: RequirementKind = "FR"
    confidence: float | None = None
    source_text: str | None = None
    origin: Literal["user_text", "llm_explicit", "confirmed_after_clarification", "unknown"]
    acceptance_criteria: list[AcceptanceCriterion] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    workflow_ids: list[str] = Field(default_factory=list)
    validation_status: Literal["draft", "validated", "needs_clarification"] = "draft"
    confirmation_note: str | None = None


class ProjectOverview(BaseModel):
    project_name: str | None = None
    problem_statement: str | None = None
    project_objective: str | None = None
    business_objectives: list[str] = Field(default_factory=list)
    proposed_solution: str | None = None
    intended_users: list[str] = Field(default_factory=list)
    expected_outcomes: list[str] = Field(default_factory=list)


class ClarificationEvidence(BaseModel):
    clarification_id: int
    question: str
    answer: str


class ProjectSpecification(BaseModel):
    project_overview: ProjectOverview = Field(default_factory=ProjectOverview)
    classification: ProjectClassification = Field(default_factory=ProjectClassification)
    business_domain: str = "Other"
    project_category: str = "Other software system"
    complexity: ComplexityAssessment = Field(default_factory=ComplexityAssessment)
    scope: ProjectScope = Field(default_factory=ProjectScope)
    requirements: list[AnalyzedRequirement] = Field(default_factory=list)
    inferred_requirements: list[LLMRequirement] = Field(default_factory=list)
    recommendations: list[LLMRequirement] = Field(default_factory=list)
    user_roles: list[UserRole] = Field(default_factory=list)
    workflows: list[UserWorkflow] = Field(default_factory=list)
    modules: list[str] = Field(default_factory=list)
    core_features: list[str] = Field(default_factory=list)
    business_rules: list[BusinessRule] = Field(default_factory=list)
    non_functional_requirements: list[AnalyzedRequirement] = Field(default_factory=list)
    technical_specification: TechnicalSpecification = Field(default_factory=TechnicalSpecification)
    technology_preferences: TechnologyPreferences = Field(default_factory=TechnologyPreferences)
    technology_justifications: list[TechnologyJustification] = Field(default_factory=list)
    data_entities: list[DataEntity] = Field(default_factory=list)
    dependencies: list[RequirementDependencyItem] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    risk_mitigations: list[RiskMitigation] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    open_decisions: list[str] = Field(default_factory=list)
    sections_requiring_information: list[str] = Field(default_factory=list)
    clarification_answers: list[ClarificationEvidence] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    critical_missing_information: list[str] = Field(default_factory=list)
    ambiguities: list[SpecificationIssue] = Field(default_factory=list)
    contradictions: list[SpecificationIssue] = Field(default_factory=list)
    validation_status: Literal["draft", "ready_for_review", "approved"] = "draft"


class UnifiedAnalysis(BaseModel):
    ai_processing: SkipJsonSchema[dict[str, Any]] = Field(default_factory=dict)
    project_id: int
    project_type: str | None = None
    classification: ProjectClassification = Field(default_factory=ProjectClassification)
    complexity: ComplexityAssessment = Field(default_factory=ComplexityAssessment)
    objectives: list[str] = Field(default_factory=list)
    objective_clarity: Literal["clear", "unclear"] = "clear"
    total_requirements: int
    requirements: list[AnalyzedRequirement]
    recommendations: list[LLMRequirement] = Field(default_factory=list)
    inferred_requirements: list[LLMRequirement] = Field(default_factory=list)
    dependencies: list[RequirementDependencyItem] = Field(default_factory=list)
    external_integrations: list[str] = Field(default_factory=list)
    security_requirements: list[str] = Field(default_factory=list)
    infrastructure_requirements: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    prioritized_questions: list[PrioritizedClarificationQuestion] = Field(default_factory=list)
    potential_risks: list[str] = Field(default_factory=list)
    ambiguities: list[SpecificationIssue] = Field(default_factory=list)
    contradictions: list[SpecificationIssue] = Field(default_factory=list)
    readiness: ProjectReadiness = Field(default_factory=lambda: ProjectReadiness(
        score=0, status="needs_clarification", rationale=["Readiness has not been assessed."]
    ))
    critical_missing_information: list[str] = Field(default_factory=list)
    specification: ProjectSpecification = Field(default_factory=ProjectSpecification)
    review_decisions: dict[str, Literal["accepted", "rejected"]] = Field(default_factory=dict)
    review_notes: str | None = None
    review_corrections: list[str] = Field(default_factory=list)


class AnalysisRunResponse(UnifiedAnalysis):
    analysis_id: int
    analysis_version: int
    intake_version: int | None = None
    intelligence_report_version: int | None = None


class SpecificationVersionOut(BaseModel):
    project_id: int
    specification_id: int
    version: int
    intake_version: int | None = None
    intelligence_report_version: int | None = None
    engineering: dict[str, Any] | None = None
    status: Literal[
        "draft", "updated_draft", "submitted_for_review", "approved", "rejected",
        "superseded", "completed", "pending_review",
    ]
    created_at: datetime | None = None
    approved_at: datetime | None = None
    workflow: dict[str, Any] = Field(default_factory=dict)
    readiness: ProjectReadiness
    specification: ProjectSpecification
    analysis: UnifiedAnalysis


class SuggestionDecision(BaseModel):
    suggestion_id: str = Field(min_length=1)
    decision: Literal["accepted", "rejected"]


class SpecificationReviewRequest(BaseModel):
    analysis: UnifiedAnalysis
    decisions: list[SuggestionDecision] = Field(default_factory=list)
    review_notes: str | None = None


class SpecificationRejectRequest(BaseModel):
    review_note: str = Field(min_length=1, max_length=10000)


class SpecificationReviewAction(BaseModel):
    review_note: str | None = Field(default=None, max_length=2000)


class SpecificationRejectionRequest(BaseModel):
    review_notes: str | None = Field(default=None, max_length=10000)


class AnalyzeProjectRequest(BaseModel):
    context: str | None = None
    audience: Literal["beginner", "professional"] = "beginner"


class ProjectIntakeRequest(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=150)
    description: str = Field(min_length=10, max_length=30000)
    audience: Literal["beginner", "professional"] = "beginner"
