"""Editable fields on managed plan drafts."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PlanningPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class EffortOverride(PlanningPayload):
    minimum_hours: int = Field(ge=1, le=10000)
    maximum_hours: int = Field(ge=1, le=10000)
    confidence: Literal["low", "medium", "high"]
    assumptions: list[str] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def valid_range(self):
        if self.maximum_hours < self.minimum_hours or not all(self.assumptions):
            raise ValueError("Enter an ordered effort range and at least one assumption.")
        return self


class PlanAction(PlanningPayload):
    expected_revision: int = Field(ge=1)
    note: str | None = Field(default=None, max_length=4000)


class TaskEdit(PlanningPayload):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, min_length=1, max_length=12000)
    priority: Literal["low", "medium", "high", "critical"] | None = None
    acceptance_criteria: list[str] | None = Field(default=None, max_length=40)
    definition_of_done: list[str] | None = Field(default=None, max_length=40)
    dependencies: list[str] | None = Field(default=None, max_length=300)
    effort: EffortOverride | None = None


class MilestoneEdit(PlanningPayload):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    deliverables: list[str] | None = Field(default=None, max_length=30)
    completion_criteria: list[str] | None = Field(default=None, max_length=30)
    dependencies: list[str] | None = Field(default=None, max_length=15)


class PlanEdit(PlanAction):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    scheduling_assumptions: list[str] | None = Field(default=None, max_length=20)
    tasks: dict[str, TaskEdit] = Field(default_factory=dict, max_length=300)
    milestones: dict[str, MilestoneEdit] = Field(default_factory=dict, max_length=15)
