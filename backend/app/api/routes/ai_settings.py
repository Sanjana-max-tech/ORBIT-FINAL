"""Global AI controls reuse the existing API-key administrator permissions."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.core.authorization import has_permission, require_permission
from app.core.config import settings
from app.database.session import get_db
from app.llm.policy import read_policy
from app.llm.provider import get_provider
from app.models import AIConfiguration, AIExecutionTrace
from app.services.audit import record_event

router = APIRouter(prefix="/ai", tags=["AI Settings"])


class AISettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["local", "gemini", "hybrid"]
    cloud_enabled: bool = False
    cloud_consent: bool = False
    allow_cloud_fallback: bool = False
    allow_degraded: bool = True
    revision: int = Field(ge=0)


def settings_response(db, request):
    policy = read_policy(db)
    principal = getattr(request.state, "orbit_principal", None)
    return {
        "supported_modes": ["local", "gemini", "hybrid"],
        "mode": policy.mode,
        "cloud_enabled": policy.cloud_enabled,
        "allow_cloud_fallback": policy.allow_cloud_fallback,
        "allow_degraded": policy.allow_degraded,
        "revision": policy.revision,
        "can_manage": has_permission(principal, "*", "manage"),
        "models": {"ollama": settings.OLLAMA_MODEL, "gemini": settings.GEMINI_MODEL},
        "timeouts": {"ollama": settings.OLLAMA_TIMEOUT, "gemini": settings.GEMINI_TIMEOUT_SECONDS},
        "human_review_required": True,
    }


@router.get("/settings")
def get_settings(request: Request, db=Depends(get_db)):
    return settings_response(db, request)


@router.put("/settings")
def update_settings(payload: AISettingsUpdate, request: Request, db=Depends(get_db)):
    principal = getattr(request.state, "orbit_principal", None)
    # Even development mode requires an authenticated global administrator to enable cloud data transfer.
    require_permission(principal, "*", "manage")
    if payload.cloud_enabled and not payload.cloud_consent:
        raise HTTPException(422, "Explicit consent is required to transmit minimized project data to Google Gemini")
    values = payload.model_dump(exclude={"cloud_consent", "revision"})
    values["updated_by"] = str(principal.get("actor_id") or "administrator")[:160]
    values["revision"] = payload.revision + 1
    try:
        if payload.revision == 0:
            if db.get(AIConfiguration, 1) is not None:
                raise HTTPException(409, "AI settings changed. Reload before saving")
            db.add(AIConfiguration(id=1, **values))
            db.flush()
        else:
            changed = db.query(AIConfiguration).filter_by(id=1, revision=payload.revision).update(values)
            if changed != 1:
                raise HTTPException(409, "AI settings changed. Reload before saving")
        record_event(db, project_id=None, action="ai.settings.updated", entity_type="ai_configuration",
                     entity_id=1, category="configuration", actor_type="user", actor_id=values["updated_by"],
                     metadata={"mode": payload.mode, "cloud_enabled": payload.cloud_enabled})
        db.commit()
        db.expire_all()
        return settings_response(db, request)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "AI settings changed. Reload before saving") from None
    except Exception:
        db.rollback()
        raise


@router.get("/providers")
async def provider_status():
    # Model metadata checks do not run inference or download models.
    return await get_provider().availability()


@router.get("/executions/summary")
def execution_summary(request: Request, db=Depends(get_db)):
    require_permission(getattr(request.state, "orbit_principal", None), "*", "manage")
    rows = db.query(AIExecutionTrace.provider, AIExecutionTrace.response_status,
                    func.count(AIExecutionTrace.id)).group_by(
                        AIExecutionTrace.provider, AIExecutionTrace.response_status).all()
    return [{"provider": provider, "status": status, "count": count} for provider, status, count in rows]
