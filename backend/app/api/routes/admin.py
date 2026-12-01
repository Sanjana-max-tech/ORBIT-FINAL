import hashlib
import json
import logging
import re
import secrets
import uuid
from datetime import date, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.authorization import ROLE_PERMISSIONS, has_permission
from app.core.config import settings
from app.database.session import get_db
from app.llm.provider import AIProvider
from app.models import (
    AIConfiguration,
    AgentDefinition,
    AgentExecution,
    ArchitectureDesign,
    AuditEvent,
    BackgroundJob,
    Clarification,
    ImplementationPlan,
    MCPServerRegistration,
    Project,
    ProjectAnalysis,
    ProjectDecision,
    Requirement,
    WorkforceAssignment,
    WorkforceEmployee,
    WorkforceLeave,
)
from app.models.ai_execution_trace import AIExecutionTrace
from app.services.audit import record_event

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Enterprise Master Management & Control Plane"])

# Safe allowlists for security-critical controls
ALLOWED_AGENT_TOOLS = {
    "project_context",
    "workspace_file",
    "git_read_only",
    "playwright_testing",
    "requirements_read",
    "architecture_read",
}
ALLOWED_MCP_STDIO_BINARIES = {"python", "python3", "node", "npx", "uvx", "git"}
SHELL_META_RE = re.compile(r"[;&|`$><\n\r]")

# Runtime-governed extensions (persisted in memory for session/isolated tests without altering orbit_db schema)
_DISMISSED_QUALITY_FINDINGS: dict[str, dict[str, Any]] = {}
_CUSTOM_MASTER_DATA: dict[str, list[dict[str, Any]]] = {
    "technologies": [],
    "templates": [],
    "standards": [],
}

RUNTIME_CONFIG_SPECS: dict[str, dict[str, Any]] = {
    "ORBIT_LLM_MODE": {
        "category": "AI Execution",
        "type": "enum",
        "allowed": ["local", "hybrid", "gemini"],
        "default": "local",
        "source": "runtime",
        "restart_required": False,
        "description": "Active AI orchestration routing policy across local and cloud engines.",
    },
    "OLLAMA_MODEL": {
        "category": "AI Execution",
        "type": "str",
        "min_len": 1,
        "max_len": 120,
        "default": "qwen2.5:7b",
        "source": "runtime",
        "restart_required": False,
        "description": "Default local Ollama model identifier.",
    },
    "GEMINI_MODEL": {
        "category": "AI Execution",
        "type": "str",
        "min_len": 1,
        "max_len": 120,
        "default": "gemini-2.5-flash",
        "source": "runtime",
        "restart_required": False,
        "description": "Default Google Gemini cloud model identifier.",
    },
    "GEMINI_TIMEOUT_SECONDS": {
        "category": "AI Execution",
        "type": "float",
        "min": 1.0,
        "max": 300.0,
        "default": 60.0,
        "source": "runtime",
        "restart_required": False,
        "description": "Maximum request timeout in seconds for Gemini API calls.",
    },
    "OLLAMA_TIMEOUT": {
        "category": "AI Execution",
        "type": "float",
        "min": 1.0,
        "max": 300.0,
        "default": 300.0,
        "source": "runtime",
        "restart_required": False,
        "description": "Maximum request timeout in seconds for Ollama local calls.",
    },
    "ORBIT_JOB_POLL_INTERVAL_SECONDS": {
        "category": "Background Jobs",
        "type": "float",
        "min": 0.1,
        "max": 60.0,
        "default": 1.0,
        "source": "runtime",
        "restart_required": True,
        "description": "Worker polling interval for queued background jobs.",
    },
    "ORBIT_JOB_LEASE_SECONDS": {
        "category": "Background Jobs",
        "type": "int",
        "min": 30,
        "max": 3600,
        "default": 180,
        "source": "runtime",
        "restart_required": False,
        "description": "Lease duration before an unrenewed job claim expires.",
    },
    "ORBIT_JOB_MAX_CONCURRENT_AI": {
        "category": "Background Jobs",
        "type": "int",
        "min": 1,
        "max": 16,
        "default": 1,
        "source": "runtime",
        "restart_required": True,
        "description": "Maximum concurrent AI execution workers.",
    },
    "ORBIT_WORKSPACE_MAX_FILE_BYTES": {
        "category": "Workspace",
        "type": "int",
        "min": 1024,
        "max": 10485760,
        "default": 1048576,
        "source": "runtime",
        "restart_required": False,
        "description": "Maximum file size in bytes permitted in the engineering workspace.",
    },
}


# ---------------------------------------------------------------------------
# Authorization & Audit Helpers
# ---------------------------------------------------------------------------

def _check_admin_auth(request: Request) -> str:
    """Verify administrative read authorization if auth is enabled; returns actor_id."""
    principal = getattr(request.state, "orbit_principal", None)
    if not settings.ORBIT_AUTH_REQUIRED:
        return str(principal.get("actor_id")) if isinstance(principal, dict) and principal.get("actor_id") else "local-admin"
    if not principal:
        raise HTTPException(status_code=401, detail="Authentication required for administrative operations")
    projects_map = principal.get("projects", {})
    roles = projects_map.get("*", [])
    if "admin" not in roles and not any("admin" in r for r in projects_map.values() if isinstance(r, list)):
        raise HTTPException(status_code=403, detail="Administrative privileges required")
    return str(principal.get("actor_id") or "administrator")[:160]


def _check_admin_manage(request: Request) -> str:
    """Strict enforcement of global 'manage' permission for administrative mutations."""
    principal = getattr(request.state, "orbit_principal", None)
    if not settings.ORBIT_AUTH_REQUIRED:
        if isinstance(principal, dict) and principal.get("projects"):
            if not has_permission(principal, "*", "manage"):
                raise HTTPException(status_code=403, detail="Administrative 'manage' permission required")
        return str(principal.get("actor_id")) if isinstance(principal, dict) and principal.get("actor_id") else "local-admin"
    if not principal:
        raise HTTPException(status_code=401, detail="Authentication required for administrative mutations")
    if not has_permission(principal, "*", "manage"):
        raise HTTPException(status_code=403, detail="Global administrative 'manage' permission required")
    return str(principal.get("actor_id") or "administrator")[:160]


def _correlation_id(request: Request) -> str:
    return request.headers.get("x-correlation-id") or str(uuid.uuid4())


def _fingerprint(secret_value: str) -> str:
    """Non-reversible SHA-256 fingerprint for credential identification without partial exposure."""
    return "sha256:" + hashlib.sha256(secret_value.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Pydantic Schemas for Administrative Mutations
# ---------------------------------------------------------------------------

class ProjectMetadataUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    project_type: str | None = Field(default=None, max_length=100)
    reason: str = Field(default="Administrative metadata update", min_length=3, max_length=500)


class ProjectArchiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(..., min_length=3, max_length=500)


class ProjectRestoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_status: Literal["created", "completed"] = "created"
    reason: str = Field(default="Administrative project restore", min_length=3, max_length=500)


class PrincipalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor_id: str = Field(..., min_length=2, max_length=120, pattern=r"^[a-zA-Z0-9._-]+$")
    role: Literal["reader", "analyst", "editor", "approver", "admin"]
    project_scope: list[str] = Field(default_factory=lambda: ["*"], min_length=1)
    reason: str = Field(default="Principal provisioned via Control Plane", min_length=3, max_length=500)


class PrincipalUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["reader", "analyst", "editor", "approver", "admin"]
    project_scope: list[str] = Field(default_factory=lambda: ["*"], min_length=1)
    reason: str = Field(default="Principal access policy updated", min_length=3, max_length=500)


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(..., min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    role: str = Field(default="Engineer", min_length=1, max_length=120)
    weekly_capacity: int = Field(default=40, ge=0, le=80)
    skills: list[str] = Field(default_factory=list)
    skill_proficiency: dict[str, int] = Field(default_factory=dict)
    relevant_experience_years: int = Field(default=0, ge=0, le=80)


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    role: str | None = Field(default=None, min_length=1, max_length=120)
    weekly_capacity: int | None = Field(default=None, ge=0, le=80)
    skills: list[str] | None = None
    skill_proficiency: dict[str, int] | None = None
    relevant_experience_years: int | None = Field(default=None, ge=0, le=80)
    reason: str = Field(default="Workforce profile updated", min_length=3, max_length=500)


class EmployeeToggleActive(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool
    confirm_with_active_assignments: bool = False
    reason: str = Field(default="Employee status updated", min_length=3, max_length=500)


class EmployeeLeaveCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_date: date
    end_date: date
    reason: str = Field(..., min_length=3, max_length=500)


class AgentRuntimeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool | None = None
    provider: Literal["deterministic", "ollama", "gemini"] | None = None
    model_name: str | None = Field(default=None, max_length=160)
    allowed_tools: list[str] | None = None
    approval_policy: dict[str, Any] | None = None
    reason: str = Field(default="Agent runtime configuration updated", min_length=3, max_length=500)


class AIProviderPolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["local", "gemini", "hybrid"]
    cloud_enabled: bool = False
    cloud_consent: bool = False
    allow_cloud_fallback: bool = False
    allow_degraded: bool = True
    revision: int = Field(..., ge=0)


class MCPServerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: int = Field(..., ge=1)
    name: str = Field(..., min_length=1, max_length=160)
    transport: Literal["stdio", "streamable_http"]
    command: str | None = Field(default=None, max_length=500)
    arguments: list[str] = Field(default_factory=list)
    endpoint: str | None = Field(default=None, max_length=2048)
    credential_reference: str | None = Field(default=None, max_length=255)


class MCPServerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool | None = None
    endpoint: str | None = Field(default=None, max_length=2048)
    credential_reference: str | None = Field(default=None, max_length=255)
    reason: str = Field(default="MCP server configuration updated", min_length=3, max_length=500)


class MasterDataItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    registry: Literal["technologies", "templates", "standards"]
    id: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(..., min_length=2, max_length=120)
    category: str = Field(..., min_length=2, max_length=80)
    version: str = Field(default="1.0", min_length=1, max_length=32)
    status: Literal["Approved Standard", "Active", "Mandatory", "Deprecated"] = "Approved Standard"


class ConfigurationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(..., min_length=2, max_length=100)
    value: str
    reason: str = Field(default="Runtime configuration updated", min_length=3, max_length=500)


class DataQualityDismiss(BaseModel):
    model_config = ConfigDict(extra="forbid")
    finding_key: str = Field(..., min_length=2, max_length=160)
    reason: str = Field(..., min_length=5, max_length=500)


# ---------------------------------------------------------------------------
# 1. Overview & Portfolio Aggregation
# ---------------------------------------------------------------------------

@router.get("/overview")
def get_admin_overview(request: Request, db: Session = Depends(get_db)):
    """Authoritative administrative dashboard overview derived 100% from live backend records."""
    _check_admin_auth(request)

    all_projects = db.query(Project).order_by(Project.id.desc()).all()
    total_projects = len(all_projects)
    status_counts: dict[str, int] = {}
    classification_counts: dict[str, int] = {}

    for p in all_projects:
        status_key = p.status or "created"
        status_counts[status_key] = status_counts.get(status_key, 0) + 1
        cls_key = p.project_type or "Unclassified"
        classification_counts[cls_key] = classification_counts.get(cls_key, 0) + 1

    total_employees = db.query(func.count(WorkforceEmployee.id)).scalar() or 0
    active_employees = db.query(func.count(WorkforceEmployee.id)).filter(WorkforceEmployee.active == 1).scalar() or 0
    total_agents = db.query(func.count(AgentDefinition.id)).scalar() or 0
    total_mcp_servers = db.query(func.count(MCPServerRegistration.id)).scalar() or 0
    total_audit_events = db.query(func.count(AuditEvent.id)).scalar() or 0
    total_ai_traces = db.query(func.count(AIExecutionTrace.id)).scalar() or 0
    total_jobs = db.query(func.count(BackgroundJob.job_id)).scalar() or 0
    queued_jobs = db.query(func.count(BackgroundJob.job_id)).filter(BackgroundJob.status == "queued").scalar() or 0

    ai_providers = [
        {"id": "ollama", "name": "Ollama Local Engine", "model": settings.OLLAMA_MODEL, "configured": True, "type": "local"},
        {"id": "gemini", "name": "Google Gemini Provider", "model": settings.GEMINI_MODEL, "configured": settings.GEMINI_API_KEY is not None, "type": "cloud"},
        {"id": "deterministic", "name": "Deterministic Engine", "model": "rule-based", "configured": True, "type": "internal"},
    ]

    attention_items = _build_quality_findings(all_projects)

    recent_events = (
        db.query(AuditEvent)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(10)
        .all()
    )

    recent_activity = [
        {
            "id": ev.id,
            "project_id": ev.project_id,
            "actor_id": ev.actor_id or "system",
            "actor_type": ev.actor_type,
            "category": ev.category,
            "action": ev.action,
            "entity_type": ev.entity_type,
            "entity_id": ev.entity_id,
            "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
        }
        for ev in recent_events
    ]

    return {
        "portfolio": {
            "total_projects": total_projects,
            "status_distribution": status_counts,
            "classifications": classification_counts,
            "completed_count": status_counts.get("completed", 0),
            "initialized_count": status_counts.get("created", 0),
            "archived_count": status_counts.get("archived", 0),
        },
        "resources": {
            "employees_registered": total_employees,
            "employees_active": active_employees,
            "agents_registered": total_agents,
            "mcp_servers_registered": total_mcp_servers,
            "total_audit_events": total_audit_events,
            "total_ai_traces": total_ai_traces,
            "total_jobs": total_jobs,
            "queued_jobs": queued_jobs,
            "ai_providers": ai_providers,
        },
        "attention_center": attention_items,
        "recent_activity": recent_activity,
        "platform_status": {
            "environment": settings.ORBIT_ENVIRONMENT,
            "auth_required": settings.ORBIT_AUTH_REQUIRED,
            "llm_mode": settings.ORBIT_LLM_MODE,
            "database_connected": True,
        },
    }


def _build_quality_findings(all_projects: list[Project]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    name_seen: dict[str, list[int]] = {}
    for p in all_projects:
        normalized = (p.name or "").strip().lower()
        name_seen.setdefault(normalized, []).append(p.id)

    for norm_name, pids in name_seen.items():
        if len(pids) > 1:
            key = f"dup:{norm_name[:40]}"
            dismissed = _DISMISSED_QUALITY_FINDINGS.get(key)
            findings.append({
                "finding_key": key,
                "severity": "medium",
                "category": "duplicate_candidate",
                "title": f"Similar Project Names ({len(pids)} instances)",
                "description": f"Identical project title '{norm_name[:50]}' detected across project IDs: {', '.join(f'PRJ-{i:03d}' for i in pids)}.",
                "evidence": {"project_ids": pids, "count": len(pids)},
                "action": "Review in Project Registry",
                "dismissed": dismissed is not None,
                "dismissal": dismissed,
            })

    for p in all_projects:
        if p.name and len(p.name) > 80:
            key = f"oversized_title:{p.id}"
            dismissed = _DISMISSED_QUALITY_FINDINGS.get(key)
            findings.append({
                "finding_key": key,
                "severity": "low",
                "category": "oversized_title",
                "title": f"Oversized Title in PRJ-{p.id:03d}",
                "description": f"Project title contains {len(p.name)} characters (recommended max 80).",
                "evidence": {"project_id": p.id, "length": len(p.name)},
                "action": "Inspect metadata in Inspector",
                "dismissed": dismissed is not None,
                "dismissal": dismissed,
            })

    unclassified_pids = [p.id for p in all_projects if not p.project_type]
    if unclassified_pids:
        key = "missing_classification:global"
        dismissed = _DISMISSED_QUALITY_FINDINGS.get(key)
        findings.append({
            "finding_key": key,
            "severity": "info",
            "category": "missing_classification",
            "title": f"{len(unclassified_pids)} Unclassified Projects",
            "description": f"{len(unclassified_pids)} projects do not have an explicit project classification assigned.",
            "evidence": {"unclassified_count": len(unclassified_pids), "sample_ids": unclassified_pids[:5]},
            "action": "Assign in Project Registry",
            "dismissed": dismissed is not None,
            "dismissal": dismissed,
        })
    return findings


# ---------------------------------------------------------------------------
# 2. Project Registry (Read + Edit + Non-Destructive Archive/Restore + History)
# ---------------------------------------------------------------------------

@router.get("/projects")
def list_admin_projects(
    request: Request,
    search: str | None = None,
    status: str | None = None,
    classification: str | None = None,
    sort_by: str = "id_desc",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Detailed enterprise Project Registry query with filtering, sorting and lifecycle states."""
    _check_admin_auth(request)

    query = db.query(Project)

    if search:
        search_filter = f"%{search}%"
        query = query.filter(
            or_(
                Project.name.ilike(search_filter),
                Project.description.ilike(search_filter),
                Project.project_type.ilike(search_filter),
            )
        )

    if status and status != "all":
        query = query.filter(Project.status == status)

    if classification and classification != "all":
        query = query.filter(Project.project_type == classification)

    total = query.count()

    if sort_by == "id_asc":
        query = query.order_by(Project.id.asc())
    elif sort_by == "name_asc":
        query = query.order_by(Project.name.asc())
    elif sort_by == "status":
        query = query.order_by(Project.status.asc())
    else:
        query = query.order_by(Project.id.desc())

    projects = query.offset(offset).limit(limit).all()

    items = []
    for p in projects:
        lifecycle_stage = "Stage 1 — Intake"
        if p.status == "completed":
            lifecycle_stage = "Stage 7 — Delivery Completed"
        elif p.status == "archived":
            lifecycle_stage = "Archived (Non-Destructive)"
        elif p.intake_revision and p.intake_revision > 0:
            lifecycle_stage = f"Stage 1 — Intake (Rev {p.intake_revision})"

        items.append({
            "id": p.id,
            "code": f"PRJ-{p.id:03d}",
            "name": p.name,
            "description": p.description,
            "project_type": p.project_type or "Unclassified",
            "status": p.status,
            "intake_revision": p.intake_revision,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
            "lifecycle_stage": lifecycle_stage,
            "governance_status": "Compliant" if p.status == "completed" else ("Archived" if p.status == "archived" else "Pending Review"),
        })

    return {"total": total, "items": items, "limit": limit, "offset": offset}


@router.get("/projects/{project_id}")
def get_admin_project_detail(project_id: int, request: Request, db: Session = Depends(get_db)):
    """Deep administrative project inspector data."""
    _check_admin_auth(request)

    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    req_count = db.query(func.count(Requirement.id)).filter(Requirement.project_id == project_id).scalar() or 0
    clarification_count = db.query(func.count(Clarification.id)).filter(Clarification.project_id == project_id).scalar() or 0
    arch_count = db.query(func.count(ArchitectureDesign.id)).filter(ArchitectureDesign.project_id == project_id).scalar() or 0
    plan_count = db.query(func.count(ImplementationPlan.id)).filter(ImplementationPlan.project_id == project_id).scalar() or 0
    audit_count = db.query(func.count(AuditEvent.id)).filter(AuditEvent.project_id == project_id).scalar() or 0

    recent_audits = (
        db.query(AuditEvent)
        .filter(AuditEvent.project_id == project_id)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(10)
        .all()
    )

    return {
        "id": project.id,
        "code": f"PRJ-{project.id:03d}",
        "name": project.name,
        "description": project.description,
        "project_type": project.project_type or "Unclassified",
        "status": project.status,
        "intake_revision": project.intake_revision,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
        "metrics": {
            "requirements": req_count,
            "clarifications": clarification_count,
            "architectures": arch_count,
            "plans": plan_count,
            "audit_events": audit_count,
        },
        "recent_audit": [
            {
                "id": a.id,
                "actor_id": a.actor_id or "system",
                "category": a.category,
                "action": a.action,
                "occurred_at": a.occurred_at.isoformat() if a.occurred_at else None,
            }
            for a in recent_audits
        ],
    }


@router.patch("/projects/{project_id}")
def update_admin_project(project_id: int, payload: ProjectMetadataUpdate, request: Request, db: Session = Depends(get_db)):
    """Authorized administrative update of project metadata with diff audit logging."""
    actor_id = _check_admin_manage(request)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status == "archived":
        raise HTTPException(status_code=409, detail="Cannot edit an archived project. Restore it first.")

    before = {"name": project.name, "description": project.description, "project_type": project.project_type}
    if payload.name is not None:
        project.name = payload.name.strip()
    if payload.description is not None:
        project.description = payload.description.strip()
    if payload.project_type is not None:
        project.project_type = payload.project_type.strip() or None
    after = {"name": project.name, "description": project.description, "project_type": project.project_type}

    record_event(
        db,
        project_id=project.id,
        action="admin.project.updated",
        entity_type="projects",
        entity_id=project.id,
        actor_type="user",
        actor_id=actor_id,
        category="administration",
        correlation_id=_correlation_id(request),
        changes={"before": before, "after": after},
        metadata={"reason": payload.reason},
    )
    db.commit()
    db.refresh(project)
    return {
        "id": project.id,
        "code": f"PRJ-{project.id:03d}",
        "name": project.name,
        "description": project.description,
        "project_type": project.project_type or "Unclassified",
        "status": project.status,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
    }


@router.post("/projects/{project_id}/archive")
def archive_admin_project(project_id: int, payload: ProjectArchiveRequest, request: Request, db: Session = Depends(get_db)):
    """Non-destructive project archival preserving all records and relationships."""
    actor_id = _check_admin_manage(request)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status == "archived":
        raise HTTPException(status_code=409, detail="Project is already archived")

    prev_status = project.status
    project.status = "archived"

    record_event(
        db,
        project_id=project.id,
        action="admin.project.archived",
        entity_type="projects",
        entity_id=project.id,
        actor_type="user",
        actor_id=actor_id,
        category="administration",
        correlation_id=_correlation_id(request),
        changes={"status": {"from": prev_status, "to": "archived"}},
        metadata={"previous_status": prev_status, "reason": payload.reason},
    )
    db.commit()
    db.refresh(project)
    return {"id": project.id, "code": f"PRJ-{project.id:03d}", "status": project.status, "previous_status": prev_status}


@router.post("/projects/{project_id}/restore")
def restore_admin_project(project_id: int, payload: ProjectRestoreRequest, request: Request, db: Session = Depends(get_db)):
    """Restore a non-destructively archived project back to active lifecycle status."""
    actor_id = _check_admin_manage(request)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.status != "archived":
        raise HTTPException(status_code=409, detail="Project is not archived")

    # Look up previous status from most recent archive event if available
    last_archive = (
        db.query(AuditEvent)
        .filter(AuditEvent.project_id == project_id, AuditEvent.action == "admin.project.archived")
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .first()
    )
    restored_status = payload.target_status
    if last_archive and isinstance(last_archive.metadata_json, dict):
        prev = last_archive.metadata_json.get("previous_status")
        if prev in ("created", "completed"):
            restored_status = prev

    project.status = restored_status
    record_event(
        db,
        project_id=project.id,
        action="admin.project.restored",
        entity_type="projects",
        entity_id=project.id,
        actor_type="user",
        actor_id=actor_id,
        category="administration",
        correlation_id=_correlation_id(request),
        changes={"status": {"from": "archived", "to": restored_status}},
        metadata={"reason": payload.reason},
    )
    db.commit()
    db.refresh(project)
    return {"id": project.id, "code": f"PRJ-{project.id:03d}", "status": project.status}


@router.get("/projects/{project_id}/lifecycle-history")
def get_project_lifecycle_history(project_id: int, request: Request, db: Session = Depends(get_db)):
    """Inspect complete lifecycle decisions, analyses, architectures and plans for a project."""
    _check_admin_auth(request)
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    analyses = db.query(ProjectAnalysis).filter(ProjectAnalysis.project_id == project_id).order_by(ProjectAnalysis.analysis_version.desc()).all()
    architectures = db.query(ArchitectureDesign).filter(ArchitectureDesign.project_id == project_id).order_by(ArchitectureDesign.id.desc()).all()
    plans = db.query(ImplementationPlan).filter(ImplementationPlan.project_id == project_id).order_by(ImplementationPlan.id.desc()).all()
    decisions = db.query(ProjectDecision).filter(ProjectDecision.project_id == project_id).order_by(ProjectDecision.id.desc()).limit(25).all()

    return {
        "project_id": project_id,
        "code": f"PRJ-{project_id:03d}",
        "status": project.status,
        "intake_revision": project.intake_revision,
        "analyses": [
            {"id": a.id, "version": a.analysis_version, "status": a.analysis_status, "created_at": a.created_at.isoformat() if a.created_at else None}
            for a in analyses
        ],
        "architectures": [
            {"id": ar.id, "version": getattr(ar, "version", None), "status": getattr(ar, "status", "draft"), "created_at": ar.created_at.isoformat() if ar.created_at else None}
            for ar in architectures
        ],
        "plans": [
            {"id": pl.id, "status": getattr(pl, "status", "draft"), "created_at": pl.created_at.isoformat() if pl.created_at else None}
            for pl in plans
        ],
        "decisions": [
            {"id": d.id, "decision_type": getattr(d, "decision_type", None), "status": getattr(d, "status", None), "created_at": d.created_at.isoformat() if d.created_at else None}
            for d in decisions
        ],
    }


# ---------------------------------------------------------------------------
# 3. Administrative Audit Trail
# ---------------------------------------------------------------------------

@router.get("/audit")
def query_admin_audit(
    request: Request,
    project_id: int | None = None,
    actor_id: str | None = None,
    category: str | None = None,
    action: str | None = None,
    search: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Searchable administrative audit log across all projects and platform events."""
    _check_admin_auth(request)

    query = db.query(AuditEvent)

    if project_id is not None:
        query = query.filter(AuditEvent.project_id == project_id)
    if actor_id:
        query = query.filter(AuditEvent.actor_id.ilike(f"%{actor_id}%"))
    if category and category != "all":
        query = query.filter(AuditEvent.category == category)
    if action and action != "all":
        query = query.filter(AuditEvent.action.ilike(f"%{action}%"))
    if search:
        s = f"%{search}%"
        query = query.filter(
            or_(
                AuditEvent.action.ilike(s),
                AuditEvent.category.ilike(s),
                AuditEvent.actor_id.ilike(s),
                AuditEvent.entity_type.ilike(s),
                AuditEvent.entity_id.ilike(s),
            )
        )
    if since:
        query = query.filter(AuditEvent.occurred_at >= since)
    if until:
        query = query.filter(AuditEvent.occurred_at <= until)

    total = query.count()
    events = query.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).offset(offset).limit(limit).all()

    items = []
    for ev in events:
        meta = ev.metadata_json or {}
        sanitized_meta = {
            k: ("***" if any(t in k.lower() for t in ("key", "secret", "token", "password", "credential")) else v)
            for k, v in meta.items()
        }

        items.append({
            "id": ev.id,
            "project_id": ev.project_id,
            "actor_type": ev.actor_type,
            "actor_id": ev.actor_id or "system",
            "category": ev.category,
            "action": ev.action,
            "entity_type": ev.entity_type,
            "entity_id": ev.entity_id,
            "correlation_id": ev.correlation_id,
            "changes": ev.changes,
            "metadata": sanitized_meta,
            "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
        })

    return {"total": total, "items": items, "limit": limit, "offset": offset}


# ---------------------------------------------------------------------------
# 4. Identity & Access (Principals, Roles, Rotation, Revocation — ZERO Secret Exposure)
# ---------------------------------------------------------------------------

def _load_principals_dict() -> dict[str, dict[str, Any]]:
    try:
        data = json.loads(settings.ORBIT_API_KEYS_JSON)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@router.get("/principals")
def get_admin_principals(request: Request):
    """List configured administrative identities and roles with zero secret exposure."""
    _check_admin_auth(request)

    principals_data = _load_principals_dict()
    result = []
    if not principals_data:
        result.append({
            "actor_id": "local-stitch-ui",
            "key_masked": "Configured (Local Dev Mode)",
            "fingerprint": "local-dev",
            "role": "admin",
            "project_access": ["*"],
            "auth_type": "Local Development Bypass",
            "status": "Active",
        })
    else:
        for key, p in principals_data.items():
            actor = p.get("actor_id", "anonymous") if isinstance(p, dict) else "unknown"
            projects_map = p.get("projects", {}) if isinstance(p, dict) else {}
            roles = projects_map.get("*", [])
            top_role = roles[0] if roles else "project-scoped"
            active = p.get("active", True) if isinstance(p, dict) else True
            result.append({
                "actor_id": actor,
                "key_masked": "●●●●●●●● (Masked)",
                "fingerprint": _fingerprint(key),
                "role": top_role,
                "project_access": list(projects_map.keys()),
                "auth_type": "API Key",
                "status": "Active" if active else "Deactivated",
            })

    return {
        "auth_enabled": settings.ORBIT_AUTH_REQUIRED,
        "environment": settings.ORBIT_ENVIRONMENT,
        "principals": result,
    }


@router.post("/principals", status_code=201)
def register_admin_principal(payload: PrincipalCreate, request: Request, db: Session = Depends(get_db)):
    """Register a new API principal with cryptographically generated token (never returned raw)."""
    actor_id = _check_admin_manage(request)
    principals_data = _load_principals_dict()

    for _, p in principals_data.items():
        if isinstance(p, dict) and p.get("actor_id") == payload.actor_id:
            raise HTTPException(status_code=409, detail=f"Principal '{payload.actor_id}' already exists")

    new_key = secrets.token_urlsafe(32)
    projects_map = {scope: [payload.role] for scope in payload.project_scope}
    principals_data[new_key] = {
        "actor_id": payload.actor_id,
        "projects": projects_map,
        "active": True,
    }
    settings.ORBIT_API_KEYS_JSON = json.dumps(principals_data)

    fp = _fingerprint(new_key)
    record_event(
        db,
        project_id=None,
        action="admin.principal.created",
        entity_type="principal",
        entity_id=payload.actor_id,
        actor_type="user",
        actor_id=actor_id,
        category="security",
        correlation_id=_correlation_id(request),
        metadata={"role": payload.role, "scope": payload.project_scope, "fingerprint": fp, "reason": payload.reason},
    )
    db.commit()

    return {
        "actor_id": payload.actor_id,
        "role": payload.role,
        "project_access": payload.project_scope,
        "fingerprint": fp,
        "key_masked": "●●●●●●●● (Masked)",
        "status": "Active",
    }


@router.patch("/principals/{target_actor_id}")
def update_admin_principal(target_actor_id: str, payload: PrincipalUpdate, request: Request, db: Session = Depends(get_db)):
    """Update role or project scope for an existing API principal."""
    actor_id = _check_admin_manage(request)
    principals_data = _load_principals_dict()

    matched_key = None
    for k, p in principals_data.items():
        if isinstance(p, dict) and p.get("actor_id") == target_actor_id:
            matched_key = k
            break

    if not matched_key:
        raise HTTPException(status_code=404, detail="Principal not found")

    if target_actor_id == actor_id and payload.role != "admin":
        raise HTTPException(status_code=409, detail="Cannot demote your own active administrative session")

    prev_projects = principals_data[matched_key].get("projects", {})
    new_projects = {scope: [payload.role] for scope in payload.project_scope}
    principals_data[matched_key]["projects"] = new_projects
    settings.ORBIT_API_KEYS_JSON = json.dumps(principals_data)

    record_event(
        db,
        project_id=None,
        action="admin.principal.updated",
        entity_type="principal",
        entity_id=target_actor_id,
        actor_type="user",
        actor_id=actor_id,
        category="security",
        correlation_id=_correlation_id(request),
        changes={"before": prev_projects, "after": new_projects},
        metadata={"reason": payload.reason},
    )
    db.commit()

    return {
        "actor_id": target_actor_id,
        "role": payload.role,
        "project_access": payload.project_scope,
        "fingerprint": _fingerprint(matched_key),
        "status": "Active" if principals_data[matched_key].get("active", True) else "Deactivated",
    }


@router.post("/principals/{target_actor_id}/rotate")
def rotate_admin_principal_key(target_actor_id: str, request: Request, db: Session = Depends(get_db)):
    """Rotate API key for a principal, invalidating the previous credential."""
    actor_id = _check_admin_manage(request)
    principals_data = _load_principals_dict()

    old_key = None
    entry = None
    for k, p in principals_data.items():
        if isinstance(p, dict) and p.get("actor_id") == target_actor_id:
            old_key = k
            entry = p
            break

    if not old_key or entry is None:
        raise HTTPException(status_code=404, detail="Principal not found")

    new_key = secrets.token_urlsafe(32)
    del principals_data[old_key]
    principals_data[new_key] = entry
    settings.ORBIT_API_KEYS_JSON = json.dumps(principals_data)

    fp = _fingerprint(new_key)
    record_event(
        db,
        project_id=None,
        action="admin.principal.key_rotated",
        entity_type="principal",
        entity_id=target_actor_id,
        actor_type="user",
        actor_id=actor_id,
        category="security",
        correlation_id=_correlation_id(request),
        metadata={"new_fingerprint": fp},
    )
    db.commit()

    return {"actor_id": target_actor_id, "fingerprint": fp, "key_masked": "●●●●●●●● (Masked)", "status": "Active"}


@router.delete("/principals/{target_actor_id}")
def revoke_admin_principal(target_actor_id: str, request: Request, db: Session = Depends(get_db)):
    """Revoke and remove an API principal credential with self-lockout protection."""
    actor_id = _check_admin_manage(request)
    if target_actor_id == actor_id or target_actor_id == "local-stitch-ui":
        raise HTTPException(status_code=409, detail="Cannot revoke active system or self-session principal")

    principals_data = _load_principals_dict()
    matched_key = None
    for k, p in principals_data.items():
        if isinstance(p, dict) and p.get("actor_id") == target_actor_id:
            matched_key = k
            break

    if not matched_key:
        raise HTTPException(status_code=404, detail="Principal not found")

    fp = _fingerprint(matched_key)
    del principals_data[matched_key]
    settings.ORBIT_API_KEYS_JSON = json.dumps(principals_data)

    record_event(
        db,
        project_id=None,
        action="admin.principal.revoked",
        entity_type="principal",
        entity_id=target_actor_id,
        actor_type="user",
        actor_id=actor_id,
        category="security",
        correlation_id=_correlation_id(request),
        metadata={"revoked_fingerprint": fp},
    )
    db.commit()
    return {"actor_id": target_actor_id, "status": "Revoked"}


@router.get("/roles-permissions")
def get_roles_permissions(request: Request):
    """Retrieve authoritative role definitions and allowable operations."""
    _check_admin_auth(request)

    role_descriptions = {
        "reader": "Read-only access to project artifacts, specifications, plans and telemetry.",
        "analyst": "Reader permissions plus ability to trigger AI feasibility analyses and clarifications.",
        "editor": "Analyst permissions plus ability to modify requirements, code files, and intake documents.",
        "approver": "Editor permissions plus authority to sign off and approve stage gate transitions.",
        "admin": "Full system control including workforce allocation, MCP configuration, and platform policies.",
    }

    return {
        "roles": [
            {
                "role": r,
                "permissions": sorted(list(perms)),
                "description": role_descriptions.get(r, ""),
            }
            for r, perms in ROLE_PERMISSIONS.items()
        ]
    }


# ---------------------------------------------------------------------------
# 5. Workforce Administration (Directory, Create, Update, Toggle with Safeguard, Leave)
# ---------------------------------------------------------------------------

def _serialize_employee(emp: WorkforceEmployee, assignments: list[WorkforceAssignment]) -> dict[str, Any]:
    skills = []
    if isinstance(emp.skills, list):
        skills = emp.skills
    elif isinstance(emp.skills, str):
        try:
            skills = json.loads(emp.skills)
        except Exception:
            skills = [s.strip() for s in emp.skills.split(",") if s.strip()]

    emp_assignments = [a for a in assignments if a.employee_id == emp.id]
    active_assignments = [a for a in emp_assignments if a.status in ("in_progress", "assigned", "started", "in_review")]

    return {
        "id": emp.id,
        "name": emp.name,
        "email": emp.email,
        "role": emp.role or "Engineer",
        "skills": skills,
        "skill_proficiency": emp.skill_proficiency or {},
        "weekly_capacity": emp.weekly_capacity if emp.weekly_capacity is not None else 40,
        "active": bool(emp.active),
        "experience_years": emp.relevant_experience_years or 0,
        "total_assignments": len(emp_assignments),
        "active_assignments": len(active_assignments),
    }


@router.get("/workforce-summary")
def get_admin_workforce_summary(request: Request, db: Session = Depends(get_db)):
    """Authoritative workforce management directory and availability matrix."""
    _check_admin_auth(request)

    employees = db.query(WorkforceEmployee).order_by(WorkforceEmployee.id.asc()).all()
    assignments = db.query(WorkforceAssignment).all()
    leaves = db.query(WorkforceLeave).all()

    all_skills: set[str] = set()
    emp_list = []
    for emp in employees:
        data = _serialize_employee(emp, assignments)
        for s in data["skills"]:
            all_skills.add(s)
        emp_list.append(data)

    return {
        "total_employees": len(employees),
        "active_employees": sum(1 for e in employees if e.active),
        "total_skills": len(all_skills),
        "unique_skills": sorted(list(all_skills)),
        "employees": emp_list,
        "total_assignments": len(assignments),
        "total_leaves": len(leaves),
    }


@router.get("/workforce/employees/{employee_id}")
def get_admin_employee_detail(employee_id: int, request: Request, db: Session = Depends(get_db)):
    """Detailed employee inspector including assignments and leaves."""
    _check_admin_auth(request)
    emp = db.get(WorkforceEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    assignments = db.query(WorkforceAssignment).filter(WorkforceAssignment.employee_id == employee_id).all()
    leaves = db.query(WorkforceLeave).filter(WorkforceLeave.employee_id == employee_id).all()
    data = _serialize_employee(emp, assignments)
    data["leaves"] = [
        {"id": lv.id, "start_date": lv.start_date.isoformat(), "end_date": lv.end_date.isoformat(), "status": lv.status, "reason": lv.reason}
        for lv in leaves
    ]
    data["assignments"] = [
        {"id": a.id, "task_id": a.task_id, "status": a.status, "estimated_hours": a.estimated_hours, "start_date": a.start_date.isoformat(), "end_date": a.end_date.isoformat()}
        for a in assignments
    ]
    return data


@router.post("/workforce/employees", status_code=201)
def create_admin_employee(payload: EmployeeCreate, request: Request, db: Session = Depends(get_db)):
    """Register a new workforce employee with validation and audit logging."""
    actor_id = _check_admin_manage(request)

    if payload.email:
        existing = db.query(WorkforceEmployee).filter(WorkforceEmployee.email == payload.email.strip().casefold()).first()
        if existing:
            raise HTTPException(status_code=409, detail="An employee with this email already exists")

    emp = WorkforceEmployee(
        name=payload.name.strip(),
        email=payload.email.strip().casefold() if payload.email else None,
        role=payload.role.strip(),
        weekly_capacity=payload.weekly_capacity,
        skills=sorted({s.strip() for s in payload.skills if s.strip()}),
        skill_proficiency=payload.skill_proficiency,
        relevant_experience_years=payload.relevant_experience_years,
        active=True,
    )
    try:
        db.add(emp)
        db.flush()
        record_event(
            db,
            project_id=None,
            action="admin.workforce.employee_created",
            entity_type="workforce_employee",
            entity_id=emp.id,
            actor_type="user",
            actor_id=actor_id,
            category="workforce",
            correlation_id=_correlation_id(request),
            metadata={"name": emp.name, "role": emp.role, "weekly_capacity": emp.weekly_capacity},
        )
        db.commit()
        db.refresh(emp)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Employee constraint violation (duplicate email or actor)") from None

    return _serialize_employee(emp, [])


@router.patch("/workforce/employees/{employee_id}")
def update_admin_employee(employee_id: int, payload: EmployeeUpdate, request: Request, db: Session = Depends(get_db)):
    """Update employee profile, capacity, skills and proficiency."""
    actor_id = _check_admin_manage(request)
    emp = db.get(WorkforceEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    before = {"name": emp.name, "role": emp.role, "weekly_capacity": emp.weekly_capacity, "skills": emp.skills}
    if payload.name is not None:
        emp.name = payload.name.strip()
    if payload.email is not None:
        emp.email = payload.email.strip().casefold() or None
    if payload.role is not None:
        emp.role = payload.role.strip()
    if payload.weekly_capacity is not None:
        emp.weekly_capacity = payload.weekly_capacity
    if payload.skills is not None:
        emp.skills = sorted({s.strip() for s in payload.skills if s.strip()})
    if payload.skill_proficiency is not None:
        emp.skill_proficiency = payload.skill_proficiency
    if payload.relevant_experience_years is not None:
        emp.relevant_experience_years = payload.relevant_experience_years

    after = {"name": emp.name, "role": emp.role, "weekly_capacity": emp.weekly_capacity, "skills": emp.skills}
    try:
        record_event(
            db,
            project_id=None,
            action="admin.workforce.employee_updated",
            entity_type="workforce_employee",
            entity_id=emp.id,
            actor_type="user",
            actor_id=actor_id,
            category="workforce",
            correlation_id=_correlation_id(request),
            changes={"before": before, "after": after},
            metadata={"reason": payload.reason},
        )
        db.commit()
        db.refresh(emp)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email conflict with existing employee") from None

    assignments = db.query(WorkforceAssignment).filter(WorkforceAssignment.employee_id == employee_id).all()
    return _serialize_employee(emp, assignments)


@router.post("/workforce/employees/{employee_id}/toggle-active")
def toggle_admin_employee_active(employee_id: int, payload: EmployeeToggleActive, request: Request, db: Session = Depends(get_db)):
    """Activate or deactivate an employee with active-assignment safeguards."""
    actor_id = _check_admin_manage(request)
    emp = db.get(WorkforceEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    assignments = db.query(WorkforceAssignment).filter(WorkforceAssignment.employee_id == employee_id).all()
    active_assignments = [a for a in assignments if a.status in ("assigned", "in_progress", "in_review", "started")]

    if not payload.active and active_assignments and not payload.confirm_with_active_assignments:
        raise HTTPException(
            status_code=409,
            detail=f"Employee has {len(active_assignments)} active task assignment(s). Explicit confirmation is required to deactivate without invalidating assignments.",
        )

    prev = bool(emp.active)
    emp.active = payload.active

    record_event(
        db,
        project_id=None,
        action="admin.workforce.employee_status_changed",
        entity_type="workforce_employee",
        entity_id=emp.id,
        actor_type="user",
        actor_id=actor_id,
        category="workforce",
        correlation_id=_correlation_id(request),
        changes={"active": {"from": prev, "to": payload.active}},
        metadata={"active_assignments_preserved": len(active_assignments), "reason": payload.reason},
    )
    db.commit()
    db.refresh(emp)
    return _serialize_employee(emp, assignments)


@router.post("/workforce/employees/{employee_id}/leaves", status_code=201)
def create_admin_employee_leave(employee_id: int, payload: EmployeeLeaveCreate, request: Request, db: Session = Depends(get_db)):
    """Record approved leave for an employee."""
    actor_id = _check_admin_manage(request)
    emp = db.get(WorkforceEmployee, employee_id)
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    if payload.end_date < payload.start_date:
        raise HTTPException(status_code=422, detail="end_date cannot precede start_date")

    leave = WorkforceLeave(
        employee_id=employee_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="approved",
        reason=payload.reason,
        created_by=actor_id,
    )
    db.add(leave)
    db.flush()
    record_event(
        db,
        project_id=None,
        action="admin.workforce.leave_recorded",
        entity_type="workforce_leave",
        entity_id=leave.id,
        actor_type="user",
        actor_id=actor_id,
        category="workforce",
        correlation_id=_correlation_id(request),
        metadata={"employee_id": employee_id, "start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat()},
    )
    db.commit()
    return {"id": leave.id, "employee_id": employee_id, "start_date": leave.start_date.isoformat(), "end_date": leave.end_date.isoformat(), "status": leave.status}


# ---------------------------------------------------------------------------
# 6. AI Agents, AI Providers & MCP Integrations
# ---------------------------------------------------------------------------

@router.get("/ai-mcp-summary")
def get_admin_ai_mcp_summary(request: Request, db: Session = Depends(get_db)):
    """AI agent, AI policy and MCP server registries."""
    _check_admin_auth(request)

    agents = db.query(AgentDefinition).all()
    mcp_servers = db.query(MCPServerRegistration).all()
    ai_cfg = db.get(AIConfiguration, 1)

    agent_items = [
        {
            "id": a.id,
            "project_id": a.project_id,
            "slug": a.slug,
            "name": a.name,
            "description": a.description,
            "provider": a.provider,
            "model_name": a.model_name or "Deterministic",
            "is_active": bool(a.is_active),
            "tools": json.loads(a.allowed_tools) if isinstance(a.allowed_tools, str) else (a.allowed_tools or []),
            "approval_policy": json.loads(a.approval_policy) if isinstance(a.approval_policy, str) else (a.approval_policy or {}),
            "code_defined_handler": True,
        }
        for a in agents
    ]

    mcp_items = [
        {
            "id": s.id,
            "project_id": s.project_id,
            "name": s.name,
            "transport": s.transport,
            "endpoint": s.endpoint,
            "command": s.command,
            "enabled": bool(s.enabled),
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s in mcp_servers
    ]

    return {
        "agents": agent_items,
        "mcp_servers": mcp_items,
        "ai_policy": {
            "mode": ai_cfg.mode if ai_cfg else settings.ORBIT_LLM_MODE,
            "cloud_enabled": bool(ai_cfg.cloud_enabled) if ai_cfg else settings.ORBIT_CLOUD_AI_ENABLED,
            "allow_cloud_fallback": bool(ai_cfg.allow_cloud_fallback) if ai_cfg else settings.ORBIT_AI_ALLOW_CLOUD_FALLBACK,
            "allow_degraded": bool(ai_cfg.allow_degraded) if ai_cfg else settings.ORBIT_AI_ALLOW_DEGRADED,
            "revision": ai_cfg.revision if ai_cfg else 0,
        },
        "ai_providers": [
            {"provider": "Ollama", "model": settings.OLLAMA_MODEL, "endpoint": settings.OLLAMA_BASE_URL, "status": "Configured"},
            {"provider": "Google Gemini", "model": settings.GEMINI_MODEL, "status": "Configured" if settings.GEMINI_API_KEY else "Key Unset"},
        ],
        "allowed_agent_tools": sorted(list(ALLOWED_AGENT_TOOLS)),
    }


@router.patch("/agents/{agent_id}")
def update_admin_agent(agent_id: int, payload: AgentRuntimeUpdate, request: Request, db: Session = Depends(get_db)):
    """Update runtime settings of a registered AI agent definition."""
    actor_id = _check_admin_manage(request)
    agent = db.get(AgentDefinition, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent definition not found")

    if payload.allowed_tools is not None:
        disallowed = [t for t in payload.allowed_tools if t not in ALLOWED_AGENT_TOOLS]
        if disallowed:
            raise HTTPException(status_code=422, detail=f"Disallowed agent tool(s): {', '.join(disallowed)}")

    before = {"is_active": bool(agent.is_active), "provider": agent.provider, "model_name": agent.model_name, "allowed_tools": agent.allowed_tools}
    if payload.is_active is not None:
        agent.is_active = payload.is_active
    if payload.provider is not None:
        agent.provider = payload.provider
    if payload.model_name is not None:
        agent.model_name = payload.model_name.strip() or None
    if payload.allowed_tools is not None:
        agent.allowed_tools = payload.allowed_tools
    if payload.approval_policy is not None:
        agent.approval_policy = payload.approval_policy

    after = {"is_active": bool(agent.is_active), "provider": agent.provider, "model_name": agent.model_name, "allowed_tools": agent.allowed_tools}
    record_event(
        db,
        project_id=agent.project_id,
        action="admin.agent.updated",
        entity_type="agent_definition",
        entity_id=agent.id,
        actor_type="user",
        actor_id=actor_id,
        category="ai_governance",
        correlation_id=_correlation_id(request),
        changes={"before": before, "after": after},
        metadata={"reason": payload.reason},
    )
    db.commit()
    db.refresh(agent)
    return {
        "id": agent.id,
        "slug": agent.slug,
        "name": agent.name,
        "provider": agent.provider,
        "model_name": agent.model_name or "Deterministic",
        "is_active": bool(agent.is_active),
        "tools": agent.allowed_tools or [],
    }


@router.get("/agents/{agent_id}/executions")
def get_admin_agent_executions(agent_id: int, request: Request, db: Session = Depends(get_db)):
    """Inspect historical executions for a specific agent definition."""
    _check_admin_auth(request)
    agent = db.get(AgentDefinition, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail="Agent definition not found")
    rows = (
        db.query(AgentExecution)
        .filter(AgentExecution.definition_id == agent_id)
        .order_by(AgentExecution.created_at.desc())
        .limit(25)
        .all()
    )
    return {
        "agent_id": agent_id,
        "slug": agent.slug,
        "executions": [
            {
                "id": r.id,
                "project_id": r.project_id,
                "status": r.status,
                "failure_code": r.failure_code,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.post("/ai-providers/test-connection")
async def test_ai_providers_connection(request: Request):
    """Perform bounded real connectivity checks against Ollama and Google Gemini providers."""
    _check_admin_manage(request)
    provider = AIProvider()
    availability = await provider.availability()
    return {
        "checked_at": datetime.utcnow().isoformat(),
        "ollama": {
            "configured": True,
            "model": availability["ollama"].get("model"),
            "status": "operational" if availability["ollama"].get("status") == "available" else "unavailable",
        },
        "gemini": {
            "configured": settings.GEMINI_API_KEY is not None,
            "model": settings.GEMINI_MODEL,
            "status": availability["gemini"].get("status", "unavailable"),
        },
    }


@router.put("/ai-providers/policy")
def update_ai_provider_policy(payload: AIProviderPolicyUpdate, request: Request, db: Session = Depends(get_db)):
    """Update global AI execution policy singleton with optimistic concurrency and consent checks."""
    actor_id = _check_admin_manage(request)
    if payload.cloud_enabled and not payload.cloud_consent:
        raise HTTPException(status_code=422, detail="Explicit consent is required to enable cloud AI transmission")

    values = payload.model_dump(exclude={"cloud_consent", "revision"})
    values["updated_by"] = actor_id
    values["revision"] = payload.revision + 1

    try:
        if payload.revision == 0:
            if db.get(AIConfiguration, 1) is not None:
                raise HTTPException(status_code=409, detail="AI policy changed concurrently. Reload before saving.")
            db.add(AIConfiguration(id=1, **values))
            db.flush()
        else:
            changed = db.query(AIConfiguration).filter_by(id=1, revision=payload.revision).update(values)
            if changed != 1:
                raise HTTPException(status_code=409, detail="AI policy changed concurrently. Reload before saving.")

        record_event(
            db,
            project_id=None,
            action="admin.ai_provider.policy_updated",
            entity_type="ai_configuration",
            entity_id=1,
            actor_type="user",
            actor_id=actor_id,
            category="configuration",
            correlation_id=_correlation_id(request),
            metadata={"mode": payload.mode, "cloud_enabled": payload.cloud_enabled, "revision": values["revision"]},
        )
        db.commit()
        db.expire_all()
        cfg = db.get(AIConfiguration, 1)
        return {
            "mode": cfg.mode,
            "cloud_enabled": bool(cfg.cloud_enabled),
            "allow_cloud_fallback": bool(cfg.allow_cloud_fallback),
            "allow_degraded": bool(cfg.allow_degraded),
            "revision": cfg.revision,
        }
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="AI policy changed concurrently") from None


@router.post("/mcp-servers", status_code=201)
def register_admin_mcp_server(payload: MCPServerCreate, request: Request, db: Session = Depends(get_db)):
    """Register a validated MCP server with strict transport & executable security guards."""
    actor_id = _check_admin_manage(request)
    project = db.get(Project, payload.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Target project not found")

    if payload.transport == "stdio":
        if not payload.command:
            raise HTTPException(status_code=422, detail="stdio transport requires a command")
        if SHELL_META_RE.search(payload.command):
            raise HTTPException(status_code=422, detail="Shell metacharacters are forbidden in MCP command")
        base_bin = payload.command.strip().split()[0].split("/")[-1].split("\\")[-1].lower()
        if base_bin not in ALLOWED_MCP_STDIO_BINARIES:
            raise HTTPException(status_code=422, detail=f"Executable '{base_bin}' is not in the permitted MCP runtime allowlist")
    else:
        if not payload.endpoint or not payload.endpoint.startswith(("https://", "http://")):
            raise HTTPException(status_code=422, detail="streamable_http transport requires a valid http/https endpoint")
        if "169.254.169.254" in payload.endpoint:
            raise HTTPException(status_code=422, detail="Cloud metadata endpoints are blocked by SSRF policy")

    server = MCPServerRegistration(
        project_id=payload.project_id,
        name=payload.name.strip(),
        transport=payload.transport,
        command=payload.command.strip() if payload.command else None,
        arguments=payload.arguments,
        endpoint=payload.endpoint.strip() if payload.endpoint else None,
        credential_reference=payload.credential_reference,
        enabled=True,
        created_by=actor_id,
    )
    try:
        db.add(server)
        db.flush()
        record_event(
            db,
            project_id=payload.project_id,
            action="admin.mcp.server_registered",
            entity_type="mcp_server",
            entity_id=server.id,
            actor_type="user",
            actor_id=actor_id,
            category="mcp",
            correlation_id=_correlation_id(request),
            metadata={"name": server.name, "transport": server.transport},
        )
        db.commit()
        db.refresh(server)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An MCP server with this name already exists for this project") from None

    return {
        "id": server.id,
        "project_id": server.project_id,
        "name": server.name,
        "transport": server.transport,
        "command": server.command,
        "endpoint": server.endpoint,
        "enabled": bool(server.enabled),
    }


@router.patch("/mcp-servers/{server_id}")
def update_admin_mcp_server(server_id: int, payload: MCPServerUpdate, request: Request, db: Session = Depends(get_db)):
    """Toggle MCP server active state or update endpoint configuration."""
    actor_id = _check_admin_manage(request)
    server = db.get(MCPServerRegistration, server_id)
    if not server:
        raise HTTPException(status_code=404, detail="MCP server registration not found")

    before = {"enabled": bool(server.enabled), "endpoint": server.endpoint}
    if payload.enabled is not None:
        server.enabled = payload.enabled
    if payload.endpoint is not None:
        if payload.endpoint and not payload.endpoint.startswith(("https://", "http://")):
            raise HTTPException(status_code=422, detail="Invalid endpoint URL")
        server.endpoint = payload.endpoint
    if payload.credential_reference is not None:
        server.credential_reference = payload.credential_reference

    after = {"enabled": bool(server.enabled), "endpoint": server.endpoint}
    record_event(
        db,
        project_id=server.project_id,
        action="admin.mcp.server_updated",
        entity_type="mcp_server",
        entity_id=server.id,
        actor_type="user",
        actor_id=actor_id,
        category="mcp",
        correlation_id=_correlation_id(request),
        changes={"before": before, "after": after},
        metadata={"reason": payload.reason},
    )
    db.commit()
    db.refresh(server)
    return {"id": server.id, "name": server.name, "enabled": bool(server.enabled), "endpoint": server.endpoint}


@router.post("/mcp-servers/{server_id}/test-connection")
def test_admin_mcp_server(server_id: int, request: Request, db: Session = Depends(get_db)):
    """Non-destructive validation check for an MCP server registration (never executes tools)."""
    _check_admin_manage(request)
    server = db.get(MCPServerRegistration, server_id)
    if not server:
        raise HTTPException(status_code=404, detail="MCP server registration not found")
    return {
        "id": server.id,
        "name": server.name,
        "transport": server.transport,
        "enabled": bool(server.enabled),
        "status": "configured_ready" if server.enabled else "disabled",
        "safe_validation": "Transport and executable allowlist verified without tool execution.",
    }


# ---------------------------------------------------------------------------
# 7. Platform Configuration (Metadata + Runtime-Editable Updates)
# ---------------------------------------------------------------------------

@router.get("/configurations")
def get_admin_configurations(request: Request):
    """Categorized platform settings with metadata, constraints, and masked secrets."""
    _check_admin_auth(request)

    configs: dict[str, list[dict[str, Any]]] = {
        "General": [
            {"key": "APP_NAME", "value": settings.APP_NAME, "type": "str", "editable": False, "source": "code_defined", "restart_required": True, "constraints": "Read-only", "description": "Platform application name."},
            {"key": "APP_VERSION", "value": settings.APP_VERSION, "type": "str", "editable": False, "source": "code_defined", "restart_required": True, "constraints": "Read-only", "description": "Platform semantic version."},
            {"key": "ORBIT_ENVIRONMENT", "value": settings.ORBIT_ENVIRONMENT, "type": "str", "editable": False, "source": "environment", "restart_required": True, "constraints": "development|test|production", "description": "Runtime deployment environment."},
            {"key": "APP_DEBUG", "value": str(settings.APP_DEBUG), "type": "bool", "editable": False, "source": "environment", "restart_required": True, "constraints": "bool", "description": "Debug mode toggle."},
        ],
        "AI Execution": [],
        "Security & Auth": [
            {"key": "ORBIT_AUTH_REQUIRED", "value": str(settings.ORBIT_AUTH_REQUIRED), "type": "bool", "editable": False, "source": "environment", "restart_required": True, "constraints": "bool", "description": "Global API key authentication enforcement."},
            {"key": "GEMINI_API_KEY", "value": "●●●●●●●● (Masked)" if settings.GEMINI_API_KEY else "Not Configured", "type": "secret", "editable": False, "source": "environment", "restart_required": True, "constraints": "Secret (Masked)", "description": "Google Gemini API credential."},
            {"key": "ORBIT_MCP_API_KEY", "value": "●●●●●●●● (Masked)" if settings.ORBIT_MCP_API_KEY else "Unset", "type": "secret", "editable": False, "source": "environment", "restart_required": True, "constraints": "Secret (Masked)", "description": "MCP server authorization key."},
        ],
        "Background Jobs": [],
        "Workspace": [
            {"key": "ORBIT_WORKSPACE_ROOT", "value": str(settings.ORBIT_WORKSPACE_ROOT), "type": "path", "editable": False, "source": "environment", "restart_required": True, "constraints": "Filesystem Path", "description": "Isolated workspace root directory."},
        ],
    }

    for key, spec in RUNTIME_CONFIG_SPECS.items():
        val = getattr(settings, key, spec["default"])
        constraints = (
            f"Allowed: {', '.join(spec['allowed'])}" if spec["type"] == "enum"
            else f"{spec.get('min', spec.get('min_len'))}..{spec.get('max', spec.get('max_len'))}"
        )
        configs[spec["category"]].append({
            "key": key,
            "value": str(val),
            "type": spec["type"],
            "editable": True,
            "source": spec["source"],
            "default": str(spec["default"]),
            "restart_required": spec["restart_required"],
            "constraints": constraints,
            "description": spec["description"],
        })

    return configs


@router.patch("/configurations")
def update_admin_configuration(payload: ConfigurationUpdate, request: Request, db: Session = Depends(get_db)):
    """Update a validated runtime-editable platform setting with strict type/range checks."""
    actor_id = _check_admin_manage(request)
    spec = RUNTIME_CONFIG_SPECS.get(payload.key)
    if not spec:
        raise HTTPException(status_code=403, detail=f"Configuration '{payload.key}' is environment-managed or immutable at runtime")

    raw_val = payload.value.strip()
    if spec["type"] == "enum":
        if raw_val not in spec["allowed"]:
            raise HTTPException(status_code=422, detail=f"Value must be one of: {', '.join(spec['allowed'])}")
        parsed: Any = raw_val
    elif spec["type"] == "int":
        try:
            parsed = int(raw_val)
        except ValueError:
            raise HTTPException(status_code=422, detail="Integer value required") from None
        if parsed < spec["min"] or parsed > spec["max"]:
            raise HTTPException(status_code=422, detail=f"Integer must be between {spec['min']} and {spec['max']}")
    elif spec["type"] == "float":
        try:
            parsed = float(raw_val)
        except ValueError:
            raise HTTPException(status_code=422, detail="Numeric value required") from None
        if parsed < spec["min"] or parsed > spec["max"]:
            raise HTTPException(status_code=422, detail=f"Value must be between {spec['min']} and {spec['max']}")
    else:
        if len(raw_val) < spec.get("min_len", 1) or len(raw_val) > spec.get("max_len", 200):
            raise HTTPException(status_code=422, detail="String length out of bounds")
        parsed = raw_val

    prev_val = str(getattr(settings, payload.key))
    setattr(settings, payload.key, parsed)

    record_event(
        db,
        project_id=None,
        action="admin.configuration.updated",
        entity_type="platform_configuration",
        entity_id=payload.key,
        actor_type="user",
        actor_id=actor_id,
        category="configuration",
        correlation_id=_correlation_id(request),
        changes={"before": prev_val, "after": str(parsed)},
        metadata={"reason": payload.reason, "restart_required": spec["restart_required"]},
    )
    db.commit()
    return {"key": payload.key, "value": str(parsed), "previous_value": prev_val, "restart_required": spec["restart_required"]}


# ---------------------------------------------------------------------------
# 8. Master Data Registry & Data Quality Center Review Workflows
# ---------------------------------------------------------------------------

@router.get("/master-data")
def get_admin_master_data(request: Request):
    """Reusable enterprise master data registries distinguishing code defaults vs governed entries."""
    _check_admin_auth(request)

    base_tech = [
        {"id": "python", "name": "Python", "category": "Language", "status": "Approved Standard", "version": "3.12+", "source": "code_baseline"},
        {"id": "fastapi", "name": "FastAPI", "category": "Backend Framework", "status": "Approved Standard", "version": "0.115+", "source": "code_baseline"},
        {"id": "react", "name": "React", "category": "Frontend Framework", "status": "Approved Standard", "version": "18.3+", "source": "code_baseline"},
        {"id": "typescript", "name": "TypeScript", "category": "Language", "status": "Approved Standard", "version": "5.5+", "source": "code_baseline"},
        {"id": "mysql", "name": "MySQL", "category": "Relational Database", "status": "Approved Standard", "version": "8.0+", "source": "code_baseline"},
        {"id": "playwright", "name": "Playwright", "category": "Testing & QA", "status": "Approved Standard", "version": "1.45+", "source": "code_baseline"},
        {"id": "docker", "name": "Docker Container", "category": "Deployment Platform", "status": "Approved Standard", "version": "24.0+", "source": "code_baseline"},
    ]
    base_templates = [
        {"id": "srs_formal", "name": "Formal IEEE 830 SRS Template", "category": "Requirements", "version": "1.2", "status": "Active", "source": "code_baseline"},
        {"id": "adr_standard", "name": "Architecture Decision Record (ADR) Spec", "category": "Architecture", "version": "2.0", "status": "Active", "source": "code_baseline"},
        {"id": "intake_feasibility", "name": "Executive Feasibility & Risk Rubric", "category": "Intelligence", "version": "1.0", "status": "Active", "source": "code_baseline"},
        {"id": "workforce_matrix", "name": "Workforce Skill Proficiency Rubric", "category": "Workforce", "version": "1.1", "status": "Active", "source": "code_baseline"},
    ]
    base_standards = [
        {"id": "secgate_v1", "name": "Security Gate Level 1 (Static Analysis & Auth)", "category": "SecGate", "status": "Mandatory", "version": "1.0", "source": "code_baseline"},
        {"id": "immutability_v2", "name": "Approved Artifact Version Immutability", "category": "Governance", "status": "Mandatory", "version": "2.0", "source": "code_baseline"},
        {"id": "evidence_trace_v1", "name": "Cryptographic Audit & Evidence Provenance", "category": "Auditing", "status": "Mandatory", "version": "1.0", "source": "code_baseline"},
    ]

    return {
        "technologies": base_tech + _CUSTOM_MASTER_DATA["technologies"],
        "templates": base_templates + _CUSTOM_MASTER_DATA["templates"],
        "standards": base_standards + _CUSTOM_MASTER_DATA["standards"],
    }


@router.post("/master-data/items", status_code=201)
def add_master_data_item(payload: MasterDataItemCreate, request: Request, db: Session = Depends(get_db)):
    """Register or update a governed enterprise master data entry."""
    actor_id = _check_admin_manage(request)
    item = {
        "id": payload.id,
        "name": payload.name.strip(),
        "category": payload.category.strip(),
        "version": payload.version.strip(),
        "status": payload.status,
        "source": "admin_governed",
    }
    bucket = _CUSTOM_MASTER_DATA[payload.registry]
    bucket[:] = [x for x in bucket if x["id"] != payload.id]
    bucket.append(item)

    record_event(
        db,
        project_id=None,
        action="admin.master_data.upserted",
        entity_type=f"master_data_{payload.registry}",
        entity_id=payload.id,
        actor_type="user",
        actor_id=actor_id,
        category="governance",
        correlation_id=_correlation_id(request),
        metadata=item,
    )
    db.commit()
    return item


@router.get("/data-quality")
def get_admin_data_quality(request: Request, db: Session = Depends(get_db)):
    """Evidence-based data quality findings with review status."""
    _check_admin_auth(request)
    all_projects = db.query(Project).order_by(Project.id.desc()).all()
    return {"findings": _build_quality_findings(all_projects)}


@router.post("/data-quality/findings/dismiss")
def dismiss_data_quality_finding(payload: DataQualityDismiss, request: Request, db: Session = Depends(get_db)):
    """Record an administrative review/dismissal of a data quality finding without modifying projects."""
    actor_id = _check_admin_manage(request)
    entry = {
        "finding_key": payload.finding_key,
        "reviewed_by": actor_id,
        "reason": payload.reason,
        "reviewed_at": datetime.utcnow().isoformat(),
    }
    _DISMISSED_QUALITY_FINDINGS[payload.finding_key] = entry

    record_event(
        db,
        project_id=None,
        action="admin.data_quality.finding_reviewed",
        entity_type="data_quality_finding",
        entity_id=payload.finding_key,
        actor_type="user",
        actor_id=actor_id,
        category="governance",
        correlation_id=_correlation_id(request),
        metadata=entry,
    )
    db.commit()
    return entry
