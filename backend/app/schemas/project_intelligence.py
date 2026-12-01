from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.persistence import Category, Priority, RequirementKind


class RequirementProposal(BaseModel):
    requirement_id: str | None = None
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=1)
    category: Category = "unclassified"
    priority: Priority = "medium"
    requirement_kind: RequirementKind | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_text: str | None = None
    acceptance_criteria: list[dict[str, str]] = Field(default_factory=list)


class ProjectRefreshRequest(BaseModel):
    new_information: str | None = Field(default=None, max_length=20000)
    context: str | None = Field(default=None, max_length=20000)
    audience: Literal["beginner", "professional"] = "beginner"
    proposed_requirements: list[RequirementProposal] | None = None
    authoritative_requirement_set: bool = False
    authoritative_dependency_set: bool = False

    @model_validator(mode="after")
    def validate_authoritative_set(self):
        if self.authoritative_requirement_set and self.proposed_requirements is None:
            raise ValueError("proposed_requirements are required for an authoritative requirement set")
        return self


class RequirementChange(BaseModel):
    change_type: Literal[
        "introduced", "modified", "removed", "duplicate", "conflict",
        "dependency_added", "dependency_removed", "dependency_affected",
    ]
    description: str
    significance: Literal["low", "medium", "high"] = "low"
    requires_approval: bool = False
    requirement_code: str | None = None
    related_requirement_codes: list[str] = Field(default_factory=list)
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None


class RequirementChangeReport(BaseModel):
    introduced: list[RequirementChange] = Field(default_factory=list)
    modified: list[RequirementChange] = Field(default_factory=list)
    removed: list[RequirementChange] = Field(default_factory=list)
    duplicates: list[RequirementChange] = Field(default_factory=list)
    conflicts: list[RequirementChange] = Field(default_factory=list)
    affected_dependencies: list[RequirementChange] = Field(default_factory=list)

    @property
    def approval_changes(self) -> list[RequirementChange]:
        groups = (self.introduced, self.modified, self.removed, self.duplicates, self.conflicts, self.affected_dependencies)
        return [item for group in groups for item in group if item.requires_approval]


class ProjectDecisionCreate(BaseModel):
    decision_type: Literal["technology", "scope", "architecture", "requirement_change", "other"] = "other"
    description: str = Field(min_length=1, max_length=10000)
    reason: str | None = Field(default=None, max_length=10000)
    impact: str | None = Field(default=None, max_length=10000)
    related_requirement_codes: list[str] = Field(default_factory=list)
    approval_status: Literal["pending", "approved"] = "approved"


class ProjectDecisionReview(BaseModel):
    approval_status: Literal["approved", "rejected"]
    review_note: str | None = Field(default=None, max_length=10000)


class ProjectDecisionOut(BaseModel):
    id: int
    project_id: int
    analysis_id: int | None
    decision_type: str
    description: str
    reason: str | None
    decision_source: str
    approval_status: str
    impact: str | None
    related_requirement_codes: list[str]
    change_payload: dict[str, Any] | None = None
    reviewed_by: str | None
    review_note: str | None
    reviewed_at: datetime | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ProjectContextResponse(BaseModel):
    project: dict[str, Any]
    objectives: list[str]
    functional_requirements: list[dict[str, Any]]
    non_functional_requirements: list[dict[str, Any]]
    technical_requirements: list[dict[str, Any]]
    dependencies: list[dict[str, Any]]
    clarifications: list[dict[str, Any]]
    analysis_history: list[dict[str, Any]]
    decisions: list[dict[str, Any]]
    technology_decisions: list[dict[str, Any]]
    filters_applied: dict[str, Any]
    confirmed_intake: dict[str, Any] | None = None
    approved_intelligence: dict[str, Any] | None = None


class ProjectRefreshResponse(BaseModel):
    analysis_id: int
    analysis_version: int
    analysis_status: str
    changes: RequirementChangeReport
    pending_decisions: list[ProjectDecisionOut]
