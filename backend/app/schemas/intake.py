"""Public contract for the versioned project brief."""
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Mode = Literal["quick", "professional"]
FieldName = Literal[
    "name", "project_type", "secondary_types", "domain", "business_problem",
    "objectives", "users", "stakeholders", "features", "scope",
    "technology_preferences", "technology_restrictions", "technology_recommendations",
    "integrations", "deployment", "security", "compliance", "budget", "timeline",
    "operations", "data_entities", "assumptions", "challenges", "outcomes", "processes", "success_metrics",
]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
FieldValues = Annotated[list[Text], Field(max_length=20)]
Origin = Literal["user_explicit", "ai_inferred", "system_default", "user_confirmed"]
Version = Annotated[int, Field(ge=1)]


class IntakeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    submission_id: UUID
    mode: Mode = "quick"
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)] | None = None
    description: str = Field(min_length=10, max_length=12000)
    details: dict[FieldName, FieldValues] = Field(default_factory=dict)


class IntakeVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Version


class IntakeEdit(IntakeVersion):
    fields: dict[FieldName, FieldValues]


class IntakeAnswer(IntakeVersion):
    answer: Text | None = None
    action: Literal["answer", "defer", "reopen"] = "answer"


class IntakeSuggestion(IntakeVersion):
    field: FieldName
    text: Text
    action: Literal["accept", "reject"]


class IntakeValue(BaseModel):
    text: Text
    origin: Origin
    evidence: Text | None = None


class IntakeQuestion(BaseModel):
    id: str
    field: FieldName
    question: str
    priority: Literal["critical", "important", "optional"]
    status: Literal["open", "answered", "deferred", "resolved"] = "open"
    answer: Text | None = None


class IntakeSnapshot(BaseModel):
    project_id: int
    version: Version
    mode: Mode
    state: Literal["DRAFT", "REVIEW", "CONFIRMED"] = "DRAFT"
    original_description: str
    fields: dict[FieldName, list[IntakeValue]] = Field(default_factory=dict)
    questions: list[IntakeQuestion] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    deferred_assumptions: list[str] = Field(default_factory=list)
    readiness: Literal["READY", "READY_WITH_ASSUMPTIONS", "BLOCKED"] = "BLOCKED"
    reasons: list[str] = Field(default_factory=list)
    complexity: str = "simple"
    complexity_factors: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    advisory_issues: list[Text] = Field(default_factory=list)
    analysis_status: Literal["pending", "completed", "unavailable", "timeout", "invalid"] = "pending"
    confirmed_version: int | None = None
