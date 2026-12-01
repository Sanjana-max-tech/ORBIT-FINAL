"""Strict result contract for the optional bounded LLM planning mode."""
from pydantic import BaseModel, ConfigDict, Field


class PlannedWorkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=255)
    rationale: str = Field(min_length=3, max_length=2000)
    related_requirement_codes: list[str] = Field(default_factory=list, max_length=50)
    depends_on: list[str] = Field(default_factory=list, max_length=50)


class LLMPlanningBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=3, max_length=4000)
    work_items: list[PlannedWorkItem] = Field(min_length=1, max_length=30)
    risks: list[str] = Field(default_factory=list, max_length=20)
    human_review_required: bool = True
