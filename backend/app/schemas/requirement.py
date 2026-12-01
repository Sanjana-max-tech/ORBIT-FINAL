from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.persistence import Category


# Input received when analysing a project
class RequirementAnalysisRequest(BaseModel):

    project_id: int

    additional_context: str | None = None


# Individual requirement structure
class RequirementItem(BaseModel):

    title: str = Field(min_length=3, max_length=255)

    description: str
    category: Category

    priority: Literal["high", "medium", "low"] = "medium"

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1
    )

    source_text: str | None = None


# Response returned after requirement analysis
class RequirementAnalysisResponse(BaseModel):

    project_id: int

    total_requirements: int

    requirements: list[RequirementItem]

    missing_information: list[str] = []

    clarification_questions: list[str] = []


# Response when retrieving a saved requirement
class RequirementResponse(BaseModel):

    id: int
    project_id: int
    title: str
    description: str
    category: str
    priority: str
    confidence: float | None
    status: str
    created_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class AcceptanceCriteriaDraft(BaseModel):
    """Unapproved provider output. It is returned to the reviewer, not saved."""

    criteria: list[str] = Field(default_factory=list, max_length=12)
    clarification_questions: list[str] = Field(default_factory=list, max_length=8)


class AcceptanceCriteriaGenerationResponse(BaseModel):
    requirement_id: int
    requirement_code: str
    criteria: list[dict[str, str]]
    clarification_questions: list[str]
