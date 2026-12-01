"""Contracts for versioned project intelligence reports."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.intake import Text

BusinessField = Literal[
    "business_problem", "challenges", "objectives", "outcomes", "stakeholders",
    "users", "processes", "scope", "success_metrics",
]
Dimension = Literal["technical", "operational", "financial", "schedule"]
Assessment = Literal["FEASIBLE", "FEASIBLE_WITH_CONDITIONS", "AT_RISK", "INSUFFICIENT_INFORMATION"]
Category = Literal["technical", "security", "integration", "data", "operational", "schedule", "financial", "compliance"]
Level = Literal["low", "medium", "high"]
RiskStatus = Literal["open", "monitoring", "mitigated", "accepted"]
ReportStatus = Literal["DRAFT", "IN_REVIEW", "APPROVED", "REJECTED"]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Finding(BaseModel):
    text: str
    origin: Literal["confirmed_intake", "user_evidence", "ai_inference", "system_recommendation", "unknown"]
    reference: str


class Feasibility(BaseModel):
    status: Assessment
    explanation: str
    evidence: list[Finding]
    risks: list[str]
    assumptions: list[Finding]
    recommendations: list[Finding]
    missing_information: list[Finding]


class Risk(BaseModel):
    id: str
    description: str
    category: Category
    likelihood: Level
    impact: Level
    severity: Level
    rationale: str
    evidence: list[Finding]
    mitigation: Finding
    related: list[str]
    owner: str | None = None
    status: RiskStatus = "open"


class Dependency(BaseModel):
    id: str
    name: str
    kind: Literal["external_api", "third_party_service", "infrastructure", "database",
                  "authentication", "organization", "approval", "external_data", "internal_requirement"]
    evidence: Finding
    impact: str
    confirmed: bool


class ChangeImpact(BaseModel):
    field: str
    added: list[str]
    removed: list[str]
    affects: list[str]


class ReportSummary(BaseModel):
    version: int
    intake_version: int
    status: ReportStatus
    created_at: datetime
    updated_at: datetime


class IntelligenceReport(ReportSummary):
    project_id: int
    project_name: str
    executive_summary: Finding
    business: dict[BusinessField, list[Finding]]
    feasibility: dict[Dimension, Feasibility]
    risks: list[Risk]
    dependencies: list[Dependency]
    constraints: list[Finding]
    assumptions: list[Finding]
    missing_information: list[Finding]
    recommendations: list[Finding]
    context_evidence: list[Finding]
    overall: Assessment
    overall_reason: str
    ai_status: Literal["not_requested", "completed", "timeout", "invalid", "unavailable"] = "not_requested"
    reviewer: str | None = None
    review_note: str | None = None
    outdated: bool = False
    change_impact: list[ChangeImpact] = Field(default_factory=list)


class ReportHistory(BaseModel):
    confirmed_intake_version: int | None
    approved_report_version: int | None
    reports: list[ReportSummary]


class ReportMutation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: int = Field(ge=0)


class ReportGenerate(ReportMutation):
    ai_assistance: bool = False


class RiskEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    owner: Text | None
    status: RiskStatus


class FeasibilityEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence: Annotated[list[Text], Field(max_length=12)]
    explanation: Note
    status: Assessment


class ReportEdit(ReportMutation):
    executive_summary: Note | None = None
    evidence: dict[BusinessField, Annotated[list[Text], Field(max_length=12)]] = Field(default_factory=dict)
    feasibility: dict[Dimension, FeasibilityEdit] = Field(default_factory=dict)
    risks: dict[str, RiskEdit] = Field(default_factory=dict, max_length=50)


class ReportReview(ReportMutation):
    note: Note | None = None


class AdvisoryItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_field: Annotated[str, StringConstraints(min_length=1, max_length=50)]
    recommendation: Text
    risk: Text | None = None
    category: Category = "technical"


class ReportAdvice(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[AdvisoryItem] = Field(max_length=8)
