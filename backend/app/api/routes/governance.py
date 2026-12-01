from fastapi import APIRouter, Request

from app.core.config import settings

router = APIRouter(prefix="/governance", tags=["Governance"])


@router.get("/permissions")
def get_permissions(request: Request):
    principal = getattr(request.state, "orbit_principal", None)
    if principal is None:
        return {"authenticated": False, "authorization_enabled": settings.ORBIT_AUTH_REQUIRED}
    return {"authenticated": True, "authorization_enabled": settings.ORBIT_AUTH_REQUIRED, "actor_id": principal.get("actor_id"),
            "projects": principal.get("projects", {})}
