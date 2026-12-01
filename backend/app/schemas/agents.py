from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

class AgentExecutionStart(BaseModel):
    mode: Literal["deterministic", "llm"] = "deterministic"
    input: dict[str, Any] = Field(default_factory=dict)

class AgentExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    definition_id: int | None = None
    status: Literal["queued", "running", "waiting_for_approval", "completed", "failed", "cancelled"]
    result: dict[str, Any] | None = None
    failure_code: str | None = None
    failure_message: str | None = None
    cancellation_reason: str | None = None
    created_at: object | None = None

class AgentCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)
