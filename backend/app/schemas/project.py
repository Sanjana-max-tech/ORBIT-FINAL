from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime


class ProjectCreate(BaseModel):

    name: str = Field(min_length=3, max_length=150)

    description: str = Field(min_length=10)

    project_type: str | None = None


class ProjectResponse(BaseModel):

    id: int
    name: str
    description: str
    project_type: str | None
    status: str
    created_at: datetime | None
    updated_at: datetime | None = None
    intake_revision: int | None = None

    model_config = ConfigDict(from_attributes=True)
