from datetime import datetime
from typing import Annotated, Any, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Category = Literal["functional", "non_functional", "technical", "infrastructure", "security", "business", "unclassified"]
Priority = Literal["high", "medium", "low"]
RequirementOrigin = Literal[
    "user_text", "llm_explicit", "inferred", "recommendation",
    "confirmed_after_clarification", "unknown",
]
RequirementKind = Literal["FR", "NFR", "BR", "API", "DATA", "REQ"]


class RequirementCreate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=1)
    category: Category = "unclassified"
    priority: Priority = "medium"
    confidence: float | None = Field(default=None, ge=0, le=1)
    source_text: str | None = None
    requirement_kind: RequirementKind | None = None


class RequirementOut(RequirementCreate):
    id: int
    project_id: int
    status: str
    origin: RequirementOrigin = "unknown"
    requirement_kind: RequirementKind
    confirmation_note: str | None = None
    requirement_code: str
    acceptance_criteria: list[dict[str, str]] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    model_config = ConfigDict(from_attributes=True)


class ClarificationCreate(BaseModel):
    requirement_id: int | None = None
    question: str = Field(min_length=1)
    category: str | None = None


class ClarificationAnswer(BaseModel):
    answer: str = Field(min_length=1)


class ClarificationOut(BaseModel):
    id: int
    project_id: int
    requirement_id: int | None
    question: str
    answer: str | None
    category: str | None
    priority: Literal["critical", "important", "optional"] = "important"
    status: str
    created_at: datetime | None
    answered_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class AnalysisCreate(BaseModel):
    analysis_version: int = Field(ge=1)
    model_provider: str | None = None
    model_name: str | None = None
    analysis_status: str = "completed"
    original_input: str = Field(min_length=1)
    analysis_result: dict[str, Any]


class AnalysisOut(AnalysisCreate):
    id: int
    project_id: int
    supersedes_analysis_id: int | None = None
    approved_at: datetime | None = None
    created_at: datetime | None
    model_config = ConfigDict(from_attributes=True)


class RequirementUpdate(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(min_length=1)
    category: Category
    priority: Priority
    source_text: str | None = None
    requirement_kind: RequirementKind
    acceptance_criteria: list[dict[str, str]] = Field(default_factory=list)


ReviewText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class AcceptedCriterion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: ReviewText
    basis: ReviewText


class RequirementRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=255)] | None = None
    description: ReviewText | None = None
    category: Category | None = None
    priority: Priority | None = None
    requirement_kind: RequirementKind | None = None
    acceptance_criteria: list[AcceptedCriterion] | None = Field(default=None, max_length=25)
    links: list[str] | None = Field(default=None, max_length=40)
    retire: bool = False


class RequirementMerge(BaseModel):
    expected_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    duplicate_revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    duplicate_id: int = Field(gt=0)


class ClarificationResolution(BaseModel):
    action: Literal["defer", "reopen"]
    reason: ReviewText
