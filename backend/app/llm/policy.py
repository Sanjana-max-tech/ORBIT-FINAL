"""Request-scoped policy snapshots keep concurrent requests independent."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from fastapi import Depends, Request

from app.core.config import settings
from app.database.session import get_db
from app.models.ai_configuration import AIConfiguration


@dataclass(frozen=True)
class AIPolicy:
    mode: str
    cloud_enabled: bool
    allow_cloud_fallback: bool
    allow_degraded: bool
    revision: int = 0


current_policy = ContextVar("orbit_ai_policy", default=None)
current_execution_ids = ContextVar("orbit_ai_execution_ids", default=None)


def get_policy() -> AIPolicy:
    policy = current_policy.get()
    if policy is not None:
        return policy
    return AIPolicy(
        settings.ORBIT_LLM_MODE, settings.ORBIT_CLOUD_AI_ENABLED,
        settings.ORBIT_AI_ALLOW_CLOUD_FALLBACK, settings.ORBIT_AI_ALLOW_DEGRADED,
    )


def read_policy(db) -> AIPolicy:
    row = db.get(AIConfiguration, 1)
    if row is None:
        return AIPolicy(
            settings.ORBIT_LLM_MODE, settings.ORBIT_CLOUD_AI_ENABLED,
            settings.ORBIT_AI_ALLOW_CLOUD_FALLBACK, settings.ORBIT_AI_ALLOW_DEGRADED,
        )
    return AIPolicy(row.mode, row.cloud_enabled, row.allow_cloud_fallback, row.allow_degraded, row.revision)


@contextmanager
def policy_scope(db):
    token = current_policy.set(read_policy(db))
    trace_token = current_execution_ids.set([])
    try:
        yield
    finally:
        current_policy.reset(token)
        current_execution_ids.reset(trace_token)


async def ai_policy_dependency(request: Request, db=Depends(get_db)):
    path = request.url.path.rstrip("/")
    needs_policy = path.startswith("/api/v1/ai/") or path.endswith((
        "/projects/intake", "/analyze", "/intelligence/refresh", "/specifications/generate",
        "/architectures/generate", "/project-planner/executions", "/chat", "/intelligence/reports/generate",
        "/acceptance-criteria/generate",
    ))
    if not needs_policy:
        yield
        return
    with policy_scope(db):
        yield
