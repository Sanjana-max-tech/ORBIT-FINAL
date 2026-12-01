"""HTTP authentication plus explicit policies enforced after route resolution."""
from time import perf_counter

from fastapi import Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.authorization import (ROLE_PERMISSIONS, authenticate_api_key, configured_principals,
                                    has_permission, require_permission)
from app.core.api_policy import POLICIES, normalize_path, policy_for
from app.database.session import get_db

NOT_FOUND = "Resource not found"


def required_permission(method: str, path: str) -> str:
    policy = policy_for(method, path)
    return policy.permission if policy else "manage"


def _integer(value):
    try:
        number = int(value)
        if isinstance(value, bool) or str(number) != str(value) or not 0 < number <= 2147483647:
            raise ValueError()
        return number
    except (ValueError, TypeError):
        raise HTTPException(422, "Resource IDs must be positive integers")


async def authorize_api_request(request: Request, db: Session = Depends(get_db)):
    started = perf_counter()
    try:
        await _authorize_api_request(request, db)
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and isinstance(db, Session):
            request.state.orbit_audit_bind = db.get_bind()
    finally:
        request.state.orbit_authorization_ms = (perf_counter() - started) * 1000


async def _authorize_api_request(request: Request, db: Session):
    # Global dependencies execute before FastAPI stores the matched APIRoute in
    # request.scope. Match the concrete request path against the explicit
    # template registry instead.
    policy = policy_for(request.method, request.url.path)
    if not settings.ORBIT_AUTH_REQUIRED:
        return
    if policy is None:
        raise HTTPException(403, "No authorization policy is configured for this operation")
    principal = getattr(request.state, "orbit_principal", None)
    if principal is None:
        raise HTTPException(401, "A valid ORBIT API key is required")
    if policy.scope in {"authenticated", "collection"}:
        return
    if policy.scope == "global":
        require_permission(principal, "*", policy.permission)
        return

    from app.models import (Project, Requirement, Clarification, ProjectAnalysis,
                            ArchitectureDesign, ProjectDecision, RequirementDependency,
                            ImplementationPlan, ImplementationTask, MCPServerRegistration, AgentExecution)
    models = {"requirement_id": Requirement, "depends_on_requirement_id": Requirement,
              "clarification_id": Clarification, "analysis_id": ProjectAnalysis,
              "source_specification_id": ProjectAnalysis, "architecture_id": ArchitectureDesign,
              "decision_id": ProjectDecision, "server_id": MCPServerRegistration,
              "execution_id": AgentExecution}
    path = request.path_params
    project_id = _integer(path["project_id"]) if "project_id" in path else None

    def check_project(owner):
        if not has_permission(principal, owner, "read"):
            raise HTTPException(404, NOT_FOUND)
        require_permission(principal, owner, policy.permission)

    if project_id is not None:
        check_project(project_id)
        if db.get(Project, project_id) is None:
            raise HTTPException(404, NOT_FOUND)

    body = {}
    if request.method in {"POST", "PUT", "PATCH"}:
        try:
            value = await request.json()
            body = value if isinstance(value, dict) else {}
        except ValueError:
            pass  # Endpoint validation returns 422 for malformed bodies.
    # Check all references, without permitting body/query to override path IDs.
    sources = [path, request.query_params, body]
    for source in sources:
        for name, model in models.items():
            value = source.get(name)
            if value is None:
                continue
            row = db.get(model, _integer(value))
            if row is None or (project_id is not None and row.project_id != project_id):
                raise HTTPException(404, NOT_FOUND)
            check_project(row.project_id)
            project_id = row.project_id
        if source.get("dependency_id") is not None:
            edge = db.get(RequirementDependency, _integer(source["dependency_id"]))
            if edge is None:
                raise HTTPException(404, NOT_FOUND)
            for identifier in (edge.requirement_id, edge.depends_on_requirement_id):
                req = db.get(Requirement, identifier)
                if req is None or req.project_id != project_id:
                    raise HTTPException(404, NOT_FOUND)

    plans = []
    for source in sources:
        if source.get("plan_id") is not None:
            plan = db.query(ImplementationPlan).filter_by(public_id=source["plan_id"], project_id=project_id).first()
            if plan is None:
                raise HTTPException(404, NOT_FOUND)
            analysis = db.get(ProjectAnalysis, plan.analysis_id)
            if analysis is None or analysis.project_id != project_id:
                raise HTTPException(404, NOT_FOUND)
            plans.append(plan)
    task_id = path.get("task_id")
    if task_id is not None:
        from app.models import ImplementationPlan, ImplementationTask
        task = db.get(ImplementationTask, _integer(task_id))
        plan = db.get(ImplementationPlan, task.plan_id) if task else None
        if task is None or plan is None or plan.project_id != project_id:
            raise HTTPException(404, NOT_FOUND)
    task_code = path.get("task_code")
    if task_code is not None:
        if plans:
            plan = plans[0]
            if any(item.id != plan.id for item in plans):
                raise HTTPException(404, NOT_FOUND)
        else:
            query = db.query(ImplementationPlan).join(ProjectAnalysis).filter(
                ImplementationPlan.project_id == project_id, ProjectAnalysis.project_id == project_id)
            if body.get("analysis_id") is not None:
                query = query.filter(ImplementationPlan.analysis_id == _integer(body["analysis_id"]))
            plan = query.order_by(ProjectAnalysis.analysis_version.desc(), ImplementationPlan.revision.desc()).first()
        task = db.query(ImplementationTask).filter_by(plan_id=plan.id, task_code=task_code).first() if plan else None
        if task is None:
            raise HTTPException(404, NOT_FOUND)
        if task.requirement_id is not None:
            req = db.get(Requirement, task.requirement_id)
            if req is None or req.project_id != project_id:
                raise HTTPException(404, NOT_FOUND)
    if project_id is None:
        raise HTTPException(403, "Project ownership could not be resolved")


async def governance_middleware(request: Request, call_next):
    try:
        principal = authenticate_api_key(request.headers.get("x-orbit-api-key"))
        request.state.orbit_principal = principal
        if settings.ORBIT_AUTH_REQUIRED and principal is None:
            raise HTTPException(401, "A valid ORBIT API key is required")
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    except (ValueError, TypeError):
        return JSONResponse(status_code=503, content={"detail": "Authorization configuration is invalid"})
    return await call_next(request)
