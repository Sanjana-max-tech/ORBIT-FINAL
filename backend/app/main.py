from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse
from app.api.routes import health
from app.api.routes.projects import router as projects_router
from app.api.routes.requirements import router as requirements_router
from app.api.routes.project_chat import router as project_chat_router
from app.api.routes.clarifications import router as clarifications_router
from app.api.routes.analyses import router as analyses_router
from app.api.routes.intake import router as intake_router
from app.api.routes.business_reports import router as business_reports_router
from app.api.routes.dependencies import router as dependencies_router
from app.api.routes.allocation import router as allocation_router
from app.api.routes.project_intelligence import router as project_intelligence_router
from app.api.routes.reliability import router as reliability_router
from app.api.routes.governance import router as governance_router
from app.api.routes.evaluations import router as evaluations_router
from app.api.routes.workspace import router as workspace_router
from app.api.routes.architectures import router as architectures_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.agents import router as agents_router
from app.api.routes.development import router as development_router
from app.api.routes.mcp_integrations import router as mcp_integrations_router
from app.api.routes.workforce import directory_router as workforce_directory_router
from app.api.routes.workforce import router as workforce_router
from app.api.routes.admin import router as admin_router
from app.api.routes.telemetry import router as telemetry_router
from app.core.governance import authorize_api_request, governance_middleware
from app.core.config import settings
from app.llm.policy import ai_policy_dependency
from app.llm.gemini_client import GeminiError
from app.api.routes.ai_settings import router as ai_settings_router
from fastapi.responses import JSONResponse
from app.database.session import verify_test_database
from app.models import AuditEvent
from app.services.trace_context import reset_trace_context, set_trace_context
from sqlalchemy.orm import Session
from starlette.datastructures import MutableHeaders
import logging
import re
import uuid
from app import models  # register ORM tables for migration metadata
from app.observability.setup import init_otel, instrument_fastapi

@asynccontextmanager
async def lifespan(application):
    settings.validate_security()
    verify_test_database()
    if not settings.ORBIT_AUTH_REQUIRED:
        logging.getLogger(__name__).warning("ORBIT authentication is disabled in %s mode", settings.ORBIT_ENVIRONMENT)
    init_otel(service_name="orbit")
    yield


app = FastAPI(
    title="ORBIT",
    description="Autonomous Project Intelligence and Resource Orchestration Platform",
    version="1.0.0",
    lifespan=lifespan,
    dependencies=[Depends(authorize_api_request), Depends(ai_policy_dependency)],
)

logger = logging.getLogger(__name__)
instrument_fastapi(app)
app.include_router(ai_settings_router, prefix="/api/v1")
app.include_router(development_router, prefix="/api/v1")


@app.exception_handler(GeminiError)
async def gemini_error_handler(request, exc):
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


app.middleware("http")(governance_middleware)


class AuditMutations:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        safe_id = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")
        supplied_correlation = request.headers.get("x-correlation-id", "")
        supplied_trace = request.headers.get("x-trace-id", "")
        correlation_id = supplied_correlation if safe_id.fullmatch(supplied_correlation) else str(uuid.uuid4())
        trace_id = supplied_trace if safe_id.fullmatch(supplied_trace) else str(uuid.uuid4())
        context_tokens = set_trace_context(correlation_id, trace_id)
        response_status = None

        async def capture_response(message):
            nonlocal response_status
            if message["type"] == "http.response.start":
                response_status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["x-correlation-id"] = correlation_id
                headers["x-trace-id"] = trace_id
            await send(message)

        try:
            await self.app(scope, receive, capture_response)
        finally:
            reset_trace_context(context_tokens)
        # FastAPI has closed its route transaction by the time the ASGI call
        # returns. Record the audit on the same bind without competing for its lock.
        if response_status is not None:
            record_mutation(request, response_status, correlation_id, trace_id)


def record_mutation(request, response_status, correlation_id, trace_id=None):
    managed_intake = re.fullmatch(r"/api/v1/projects/(?:intakes|\d+/intake(?:/.*)?)", request.url.path.rstrip("/"))
    managed_report = re.fullmatch(r"/api/v1/projects/\d+/intelligence/reports(?:/.*)?", request.url.path.rstrip("/"))
    audit_bind = getattr(request.state, "orbit_audit_bind", None)
    if audit_bind is not None and response_status < 400 and not (managed_intake or managed_report):
        path = request.url.path
        project_match = re.search(r"/projects/(\d+)", path)
        entity_match = re.search(r"/(projects|requirements|clarifications|analyses|decisions|tasks)/(\d+)", path)
        principal = getattr(request.state, "orbit_principal", None)
        lower_path = path.casefold()
        entity_type = entity_match.group(1) if entity_match else "api_operation"
        entity_id = entity_match.group(2) if entity_match else None
        if "/jobs" in lower_path:
            category = "background_job"
            action = "job.cancellation_requested" if lower_path.endswith("/cancel") else "job.submitted"
            entity_type = "background_job"
            job_match = re.search(r"/jobs/([0-9a-f-]{36})(?:/|$)", lower_path)
            entity_id = job_match.group(1) if job_match else None
        elif "/clarifications" in lower_path:
            category, action = "clarification", "clarification.answered" if "/answer" in lower_path else "clarification.changed"
        elif "/allocation" in lower_path:
            category, action = "allocation", "allocation.decision_recorded" if "/decision" in lower_path else "allocation.plan_changed"
        elif "/analy" in lower_path or "/refresh" in lower_path:
            category, action = "analysis", "analysis.executed"
        elif "/requirement" in lower_path:
            category, action = "requirement", "requirement.changed"
        elif "/decision" in lower_path or "/review" in lower_path or "/approve" in lower_path:
            category, action = "approval", "decision.reviewed"
        elif "/project" in lower_path:
            category, action = "project", "project.changed"
        else:
            category, action = "activity", "api.mutation"
        event = AuditEvent(
            project_id=int(project_match.group(1)) if project_match else None,
            actor_type="user" if principal else "system",
            actor_id=str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else None,
            category=category, action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            correlation_id=correlation_id, trace_id=trace_id, metadata_json={"status_code": response_status},
        )
        db = Session(bind=audit_bind)
        try:
            db.add(event)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Audit event persistence failed")
        finally:
            db.close()


app.add_middleware(AuditMutations)

from app.observability.middleware import HttpMetricsMiddleware
app.add_middleware(HttpMetricsMiddleware)

PUI_EVALUATION_PAGE = Path(__file__).resolve().parent / "static" / "pui_evaluation.html"

app.include_router(health.router, prefix="/api/v1")


@app.get("/")
def home():
    return {
        "application": "ORBIT",
        "status": "running",
        "message": "Welcome to ORBIT"
    }


@app.get("/pui/evaluation", include_in_schema=False)
def pui_evaluation_page():
    return FileResponse(PUI_EVALUATION_PAGE, media_type="text/html")
app.include_router(
    projects_router,
    prefix="/api/v1"
)
app.include_router(requirements_router, prefix="/api/v1")
app.include_router(project_chat_router, prefix="/api/v1")
app.include_router(clarifications_router, prefix="/api/v1")
app.include_router(analyses_router, prefix="/api/v1")
app.include_router(intake_router, prefix="/api/v1")
app.include_router(business_reports_router, prefix="/api/v1")
app.include_router(dependencies_router, prefix="/api/v1")
app.include_router(allocation_router, prefix="/api/v1")
app.include_router(project_intelligence_router, prefix="/api/v1")
app.include_router(reliability_router, prefix="/api/v1")
app.include_router(governance_router, prefix="/api/v1")
app.include_router(evaluations_router, prefix="/api/v1")
app.include_router(workspace_router, prefix="/api/v1")
app.include_router(architectures_router, prefix="/api/v1")
app.include_router(jobs_router, prefix="/api/v1")
app.include_router(agents_router, prefix="/api/v1")
app.include_router(mcp_integrations_router, prefix="/api/v1")
app.include_router(workforce_router, prefix="/api/v1")
app.include_router(workforce_directory_router, prefix="/api/v1")
app.include_router(admin_router, prefix="/api/v1")
app.include_router(telemetry_router, prefix="/api/v1")
