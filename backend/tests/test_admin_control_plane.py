import json
import pytest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app
from app.models import (
    AgentDefinition,
    AuditEvent,
    BackgroundJob,
    MCPServerRegistration,
    Project,
    WorkforceAssignment,
    WorkforceEmployee,
)


@pytest.fixture
def admin_client(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    admin_key = "admin-secret-key-12345678"
    monkeypatch.setattr(settings, "ORBIT_AUTH_REQUIRED", True)
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps({
        admin_key: {"actor_id": "admin-user", "projects": {"*": ["admin"]}},
    }))

    def get_test_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = get_test_db

    # Seed baseline records
    with factory() as session:
        # Seed 18 projects
        projects = [
            Project(id=451, name="E2E Test Platform 2026", description="Platform test", status="created", project_type="Web Application"),
            Project(id=450, name="E2E Test Platform 2026", description="Duplicate name", status="created", project_type="Web Application"),
            Project(id=400, name="A" * 120, description="Oversized title", status="created", project_type=None),
            Project(id=383, name="IMS — Institute Management", description="Completed platform", status="completed", project_type=None),
        ]
        for i in range(1, 15):
            projects.append(Project(id=i, name=f"Project {i}", description=f"Description {i}", status="created", project_type="Mobile Application" if i % 2 == 0 else None))

        session.add_all(projects)

        # Seed workforce
        for e_id in range(1, 5):
            session.add(WorkforceEmployee(
                id=e_id, name=f"Employee {e_id}", email=f"emp{e_id}@test.com",
                role="Engineer", skills=json.dumps(["Python", "FastAPI", "React"]),
                weekly_capacity=32, active=1, relevant_experience_years=3
            ))

        # Seed agent
        session.add(AgentDefinition(
            id=1, project_id=451, slug="project-planner", name="Project Planner",
            description="Autonomous planner", provider="deterministic",
            allowed_tools=json.dumps(["project_context"]), approval_policy=json.dumps({"required": True}),
            is_active=1
        ))

        # Seed MCP server
        session.add(MCPServerRegistration(
            id=1, project_id=451, name="git_read_only", transport="stdio",
            command="git-mcp", enabled=1
        ))

        # Seed Audit
        for a_id in range(1, 15):
            session.add(AuditEvent(
                id=a_id, project_id=451, actor_id="admin-user", category="approval",
                action="decision.reviewed", entity_type="projects", entity_id="451",
                occurred_at=datetime.utcnow()
            ))

        session.commit()

    with TestClient(app) as client:
        yield client, admin_key

    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_admin_overview_returns_authoritative_data(admin_client):
    client, key = admin_client
    res = client.get("/api/v1/admin/overview", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    data = res.json()
    assert data["portfolio"]["total_projects"] == 18
    assert data["portfolio"]["completed_count"] == 1
    assert data["resources"]["employees_registered"] == 4
    assert len(data["attention_center"]) >= 2
    assert len(data["recent_activity"]) >= 10


def test_admin_projects_registry_filtering_and_sorting(admin_client):
    client, key = admin_client
    # 1. Total count
    res = client.get("/api/v1/admin/projects", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    assert res.json()["total"] == 18

    # 2. Status filter
    res_comp = client.get("/api/v1/admin/projects?status=completed", headers={"x-orbit-api-key": key})
    assert res_comp.status_code == 200
    assert res_comp.json()["total"] == 1
    assert res_comp.json()["items"][0]["code"] == "PRJ-383"

    # 3. Search filter
    res_search = client.get("/api/v1/admin/projects?search=E2E", headers={"x-orbit-api-key": key})
    assert res_search.status_code == 200
    assert res_search.json()["total"] == 2


def test_admin_project_detail_and_inspector(admin_client):
    client, key = admin_client
    res = client.get("/api/v1/admin/projects/451", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    p = res.json()
    assert p["id"] == 451
    assert p["code"] == "PRJ-451"
    assert "metrics" in p
    assert "recent_audit" in p


def test_admin_audit_log_query(admin_client):
    client, key = admin_client
    res = client.get("/api/v1/admin/audit?limit=10", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 14
    assert len(data["items"]) == 10
    assert data["items"][0]["actor_id"] == "admin-user"


def test_admin_principals_and_role_matrix(admin_client):
    client, key = admin_client
    res_p = client.get("/api/v1/admin/principals", headers={"x-orbit-api-key": key})
    assert res_p.status_code == 200
    assert len(res_p.json()["principals"]) == 1
    assert res_p.json()["principals"][0]["actor_id"] == "admin-user"

    res_r = client.get("/api/v1/admin/roles-permissions", headers={"x-orbit-api-key": key})
    assert res_r.status_code == 200
    roles = {r["role"]: r["permissions"] for r in res_r.json()["roles"]}
    assert "admin" in roles
    assert "manage" in roles["admin"]
    assert "reader" in roles
    assert roles["reader"] == ["read"]


def test_admin_workforce_summary(admin_client):
    client, key = admin_client
    res = client.get("/api/v1/admin/workforce-summary", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    data = res.json()
    assert data["total_employees"] == 4
    assert "Python" in data["unique_skills"]


def test_admin_ai_mcp_summary(admin_client):
    client, key = admin_client
    res = client.get("/api/v1/admin/ai-mcp-summary", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    data = res.json()
    assert len(data["agents"]) == 1
    assert len(data["mcp_servers"]) == 1
    assert data["agents"][0]["slug"] == "project-planner"


def test_admin_configurations_masks_secrets(admin_client):
    client, key = admin_client
    res = client.get("/api/v1/admin/configurations", headers={"x-orbit-api-key": key})
    assert res.status_code == 200
    configs = res.json()
    assert "AI Execution" in configs
    assert "Security & Auth" in configs
    for group, items in configs.items():
        for it in items:
            if it["type"] == "secret":
                assert it["value"] in ("***", "Not Configured", "Unset")


def test_admin_security_rejects_missing_key_when_auth_enabled(admin_client):
    client, _ = admin_client
    res = client.get("/api/v1/admin/overview")
    assert res.status_code == 401


# ---------------------------------------------------------------------------
# Phase II Administrative Operations, Security & Governance Tests
# ---------------------------------------------------------------------------

def test_phase2_project_edit_archive_and_restore_with_audit(admin_client):
    client, key = admin_client
    headers = {"x-orbit-api-key": key}

    # 1. Update project metadata
    patch_res = client.patch(
        "/api/v1/admin/projects/451",
        json={"name": "E2E Test Platform 2026 Updated", "project_type": "AI Enterprise Platform", "reason": "Classify project"},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "E2E Test Platform 2026 Updated"
    assert patch_res.json()["project_type"] == "AI Enterprise Platform"

    # 2. Non-destructive archive
    arch_res = client.post(
        "/api/v1/admin/projects/451/archive",
        json={"reason": "Quarterly archive test"},
        headers=headers,
    )
    assert arch_res.status_code == 200
    assert arch_res.json()["status"] == "archived"

    # 3. Editing an archived project must be blocked (409)
    blocked_edit = client.patch(
        "/api/v1/admin/projects/451",
        json={"name": "Should fail", "reason": "Test"},
        headers=headers,
    )
    assert blocked_edit.status_code == 409

    # 4. Restore project back to previous status
    rest_res = client.post(
        "/api/v1/admin/projects/451/restore",
        json={"reason": "Restore after archive verification"},
        headers=headers,
    )
    assert rest_res.status_code == 200
    assert rest_res.json()["status"] == "created"

    # 5. Lifecycle history endpoint works
    hist_res = client.get("/api/v1/admin/projects/451/lifecycle-history", headers=headers)
    assert hist_res.status_code == 200
    assert hist_res.json()["code"] == "PRJ-451"

    # 6. Verify audit events persisted for update, archive, restore
    audit_res = client.get("/api/v1/admin/audit?project_id=451&category=administration", headers=headers)
    assert audit_res.status_code == 200
    actions = [ev["action"] for ev in audit_res.json()["items"]]
    assert "admin.project.updated" in actions
    assert "admin.project.archived" in actions
    assert "admin.project.restored" in actions


def test_phase2_principal_zero_exposure_and_rotation(admin_client):
    client, key = admin_client
    headers = {"x-orbit-api-key": key}

    # 1. Register new principal
    reg_res = client.post(
        "/api/v1/admin/principals",
        json={"actor_id": "ci-runner", "role": "editor", "project_scope": ["451"], "reason": "CI integration"},
        headers=headers,
    )
    assert reg_res.status_code == 201
    body = reg_res.json()
    assert body["actor_id"] == "ci-runner"
    assert body["fingerprint"].startswith("sha256:")
    # Verify NO raw or partial secret is exposed
    assert "key" not in body or body.get("key_masked") == "●●●●●●●● (Masked)"

    # 2. Rotate key
    rot_res = client.post("/api/v1/admin/principals/ci-runner/rotate", headers=headers)
    assert rot_res.status_code == 200
    assert rot_res.json()["fingerprint"] != body["fingerprint"]

    # 3. Revoke principal
    del_res = client.delete("/api/v1/admin/principals/ci-runner", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "Revoked"


def test_phase2_privilege_escalation_blocked(admin_client, monkeypatch):
    client, admin_key = admin_client
    from app.core.config import settings
    import json

    # Add a reader-only principal
    principals = json.loads(settings.ORBIT_API_KEYS_JSON)
    reader_key = "test-reader-only-key-999"
    principals[reader_key] = {"actor_id": "reader-user", "projects": {"*": ["reader"]}}
    monkeypatch.setattr(settings, "ORBIT_API_KEYS_JSON", json.dumps(principals))

    # Reader attempting admin mutation must receive 403 Forbidden
    res = client.patch(
        "/api/v1/admin/projects/451",
        json={"name": "Unauthorized Escalation", "reason": "Bypass"},
        headers={"x-orbit-api-key": reader_key},
    )
    assert res.status_code == 403

    res_cfg = client.patch(
        "/api/v1/admin/configurations",
        json={"key": "OLLAMA_TIMEOUT", "value": "120", "reason": "Escalation"},
        headers={"x-orbit-api-key": reader_key},
    )
    assert res_cfg.status_code == 403


def test_phase2_workforce_crud_and_leave(admin_client):
    client, key = admin_client
    headers = {"x-orbit-api-key": key}

    # 1. Register new employee
    create_res = client.post(
        "/api/v1/admin/workforce/employees",
        json={
            "name": "Alice Test",
            "email": "alice.test@orbit.local",
            "role": "Security Architect",
            "weekly_capacity": 40,
            "skills": ["Python", "AppSec"],
            "relevant_experience_years": 7,
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    emp_id = create_res.json()["id"]

    # 2. Update profile
    upd_res = client.patch(
        f"/api/v1/admin/workforce/employees/{emp_id}",
        json={"weekly_capacity": 32, "reason": "Part-time adjustment"},
        headers=headers,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["weekly_capacity"] == 32

    # 3. Record leave
    leave_res = client.post(
        f"/api/v1/admin/workforce/employees/{emp_id}/leaves",
        json={"start_date": "2026-12-01", "end_date": "2026-12-05", "reason": "Annual leave"},
        headers=headers,
    )
    assert leave_res.status_code == 201

    # 4. Toggle inactive
    tog_res = client.post(
        f"/api/v1/admin/workforce/employees/{emp_id}/toggle-active",
        json={"active": False, "reason": "Sabbatical"},
        headers=headers,
    )
    assert tog_res.status_code == 200
    assert tog_res.json()["active"] is False


def test_phase2_mcp_security_and_configuration_validation(admin_client):
    client, key = admin_client
    headers = {"x-orbit-api-key": key}

    # 1. Reject shell metacharacters in MCP stdio command
    bad_mcp = client.post(
        "/api/v1/admin/mcp-servers",
        json={"project_id": 451, "name": "evil_mcp", "transport": "stdio", "command": "python; rm -rf /"},
        headers=headers,
    )
    assert bad_mcp.status_code == 422

    # 2. Reject SSRF metadata endpoint
    ssrf_mcp = client.post(
        "/api/v1/admin/mcp-servers",
        json={"project_id": 451, "name": "ssrf_mcp", "transport": "streamable_http", "endpoint": "http://169.254.169.254/latest"},
        headers=headers,
    )
    assert ssrf_mcp.status_code == 422

    # 3. Valid MCP registration
    ok_mcp = client.post(
        "/api/v1/admin/mcp-servers",
        json={"project_id": 451, "name": "safe_docs_mcp", "transport": "streamable_http", "endpoint": "https://mcp.internal.local/v1"},
        headers=headers,
    )
    assert ok_mcp.status_code == 201
    srv_id = ok_mcp.json()["id"]

    # 4. Safe test connection
    test_mcp = client.post(f"/api/v1/admin/mcp-servers/{srv_id}/test-connection", headers=headers)
    assert test_mcp.status_code == 200
    assert test_mcp.json()["status"] == "configured_ready"

    # 5. Reject immutable environment config edit (403)
    bad_cfg = client.patch(
        "/api/v1/admin/configurations",
        json={"key": "ORBIT_ENVIRONMENT", "value": "production", "reason": "Test"},
        headers=headers,
    )
    assert bad_cfg.status_code == 403

    # 6. Reject out-of-range runtime config (422)
    oor_cfg = client.patch(
        "/api/v1/admin/configurations",
        json={"key": "OLLAMA_TIMEOUT", "value": "9999", "reason": "Out of range"},
        headers=headers,
    )
    assert oor_cfg.status_code == 422

    # 7. Valid runtime config update
    ok_cfg = client.patch(
        "/api/v1/admin/configurations",
        json={"key": "OLLAMA_TIMEOUT", "value": "180", "reason": "Tuned timeout"},
        headers=headers,
    )
    assert ok_cfg.status_code == 200
    assert ok_cfg.json()["value"] == "180.0"


def test_phase2_data_quality_dismiss_and_master_data(admin_client):
    client, key = admin_client
    headers = {"x-orbit-api-key": key}

    # Dismiss finding
    dq_res = client.post(
        "/api/v1/admin/data-quality/findings/dismiss",
        json={"finding_key": "missing_classification:global", "reason": "Reviewed during Phase II audit"},
        headers=headers,
    )
    assert dq_res.status_code == 200

    # Verify finding shows dismissed=True
    dq_list = client.get("/api/v1/admin/data-quality", headers=headers)
    assert dq_list.status_code == 200
    assert any(f["finding_key"] == "missing_classification:global" and f["dismissed"] for f in dq_list.json()["findings"])

    # Add governed master data item
    md_res = client.post(
        "/api/v1/admin/master-data/items",
        json={"registry": "technologies", "id": "postgresql_16", "name": "PostgreSQL", "category": "Database", "version": "16.4"},
        headers=headers,
    )
    assert md_res.status_code == 201
    assert md_res.json()["source"] == "admin_governed"
