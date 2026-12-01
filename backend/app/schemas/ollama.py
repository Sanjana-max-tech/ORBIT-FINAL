"""Minimal transport schema for local Ollama generation.

The generated object contains only intake facts. ORBIT derives categories,
provenance and the complete project specification from this validated payload
and the user's original text.
"""
from pydantic import BaseModel, Field


class OllamaRequirement(BaseModel):
    title: str = ""
    description: str = ""
    source_text: str = ""


class OllamaSemanticAnalysis(BaseModel):
    """Small response shape mapped into ORBIT's authoritative Pydantic model."""
    project_type: str = ""
    objectives: list[str] = Field(default_factory=list)
    problem_statement: str = ""
    proposed_solution: str = ""
    intended_users: list[str] = Field(default_factory=list)
    expected_outcomes: list[str] = Field(default_factory=list)
    requirements: list[OllamaRequirement] = Field(default_factory=list)
    inferred_requirements: list[OllamaRequirement] = Field(default_factory=list)
    recommendations: list[OllamaRequirement] = Field(default_factory=list)
    user_roles: list[str] = Field(default_factory=list)
    modules: list[str] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    objective_clarity: str = "unclear"
