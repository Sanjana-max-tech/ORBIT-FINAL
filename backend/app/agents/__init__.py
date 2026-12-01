"""Bounded, project-aware agent runtime. No agent executes host shell commands."""

from app.agents.runtime import ProjectAwareAgent, agent_runtime

__all__ = ["ProjectAwareAgent", "agent_runtime"]
