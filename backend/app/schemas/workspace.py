from pydantic import BaseModel, Field


class WorkspaceFileCreate(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    content: str = Field(default="", max_length=1_048_576)


class WorkspaceFileUpdate(BaseModel):
    content: str = Field(max_length=1_048_576)


class WorkspaceFolderCreate(BaseModel):
    path: str = Field(min_length=1, max_length=512)
