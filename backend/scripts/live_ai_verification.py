"""Explicitly invoked live verification against a dedicated disposable schema.

Run from backend with its app/venv interpreter. Credentials stay in the backend
environment. This script never downloads models or invokes external MCP tools.
"""
import argparse
import asyncio
import json
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from pydantic import BaseModel
from sqlalchemy import select, text

from app.core.config import settings
from app.database.session import Base, SessionLocal, engine
from app.llm.gemini_client import GeminiClient, GeminiError, redact_cloud_text
from app.llm.ollama_client import OllamaClient
from app.llm.policy import policy_scope
from app.llm.provider import get_provider
from app.main import app
from app.models import AIExecutionTrace, Project, ProjectAnalysis, Requirement
from app.schemas.llm import AnalysisRunResponse

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "backend/.ai-live-state.json"
EVIDENCE = ROOT / "documentation/AI_LIVE_INTEGRATION_EVIDENCE.json"
DESCRIPTION = (
    "Build a student task management application where students can create tasks, "
    "assign priorities, set deadlines, and track completion. The application should "
    "provide secure login and basic task reports."
)


class ConnectionResponse(BaseModel):
    status: Literal["success"]
    provider: Literal["gemini", "ollama"]
    message: str


def verify_database():
    expected = json.loads(STATE.read_text())["schema"]
    assert re.fullmatch(r"orbit_ai_live_20261117_[a-f0-9]{8}", expected), "Unsafe test schema"
    with engine.connect() as connection:
        assert connection.execute(text("SELECT DATABASE()")).scalar_one() == expected, "Database isolation failed"
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0014_ai_configuration"
    assert settings.DB_NAME == expected
    return expected


def load_evidence():
    if EVIDENCE.exists():
        return json.loads(EVIDENCE.read_text(encoding="utf-8"))
    return {"database": verify_database(), "phases": {}, "project_id": None}


def save_evidence(evidence):
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(evidence, indent=2)
    key = settings.GEMINI_API_KEY
    if key and key.get_secret_value() in serialized:
        raise ValueError("A credential was detected in live evidence")
    # Provider error messages are already redacted by the adapter. Preserve
    # numeric measurements and verified database identifiers during serialization.
    EVIDENCE.write_text(serialized, encoding="utf-8")


def safe_failure(exc):
    result = {"status": "failed", "error_category": getattr(exc, "category", type(exc).__name__)}
    for name in ("provider_status", "provider_exception", "provider_message", "quota_limit", "quota_metric", "retry_after_seconds"):
        value = getattr(exc, name, None)
        if value is not None:
            result[name] = value
    return result


def traces():
    with SessionLocal() as db:
        rows = db.query(AIExecutionTrace).order_by(AIExecutionTrace.id).all()
        return [{"execution_id": row.execution_id, "project_id": row.project_id,
                 "operation": row.operation, "provider": row.provider, "model": row.model_name,
                 "status": row.response_status, "validation": row.validation_status,
                 "duration_ms": round(row.duration_ms or 0, 2), "input_tokens": row.input_tokens,
                 "output_tokens": row.output_tokens, "retry_count": row.retry_count,
                 "error_category": row.error_category,
                 "review_status": (row.metadata_json or {}).get("review_status"),
                 "fallback_reason": (row.metadata_json or {}).get("fallback_reason")}
                for row in rows]


async def choose(api, mode, cloud=False, degraded=False):
    current = await api.get("/api/v1/ai/settings")
    assert current.status_code == 200
    saved = await api.put("/api/v1/ai/settings", json={
        "mode": mode, "cloud_enabled": cloud, "cloud_consent": cloud,
        "allow_cloud_fallback": False, "allow_degraded": degraded,
        "revision": current.json()["revision"],
    })
    assert saved.status_code == 200, "Authorized test policy update failed"


async def connectivity(api, evidence):
    await choose(api, "gemini", cloud=True)
    with SessionLocal() as db, policy_scope(db):
        status = await GeminiClient().availability()
        evidence["phases"]["gemini_availability"] = status
        started = time.perf_counter()
        try:
            result = await get_provider().generate_structured(
                prompt="Return a JSON object containing status, provider, and message. Set status to success, provider to gemini, and message to Gemini connection verified.",
                schema=ConnectionResponse, operation="live_gemini_connectivity", max_tokens=256)
            assert result.value.provider == "gemini"
            assert result.value.message == "Gemini connection verified"
            evidence["phases"]["gemini_connectivity"] = {"status": "passed", "model": result.model,
                "validation": "valid", "duration_ms": round((time.perf_counter()-started)*1000, 2)}
        except Exception as exc:
            evidence["phases"]["gemini_connectivity"] = {**safe_failure(exc), "duration_ms": round((time.perf_counter()-started)*1000, 2)}
    save_evidence(evidence)
    await choose(api, "local")
    local = OllamaClient(timeout=60)
    started = time.perf_counter()
    try:
        names = await local.list_models()
        assert local.model in names, "Configured Ollama model is not installed"
        evidence["phases"]["ollama_availability"] = {"status": "available", "model": local.model}
        with SessionLocal() as db, policy_scope(db):
            result = await get_provider(client=local).generate_structured(
                prompt="Set status to success, provider to ollama, and message to Ollama connection verified. Return only JSON.",
                schema=ConnectionResponse, operation="live_ollama_connectivity", max_tokens=128)
        assert result.value.provider == "ollama"
        assert result.value.message == "Ollama connection verified"
        evidence["phases"]["ollama_connectivity"] = {"status": "passed", "model": result.model,
            "validation": "valid", "duration_ms": round((time.perf_counter()-started)*1000, 2)}
    except Exception as exc:
        evidence["phases"]["ollama_connectivity"] = {**safe_failure(exc), "duration_ms": round((time.perf_counter()-started)*1000, 2)}
    evidence["traces"] = traces()
    save_evidence(evidence)


async def api_step(api, evidence, name, method, path, payload=None):
    started = time.perf_counter()
    response = await api.request(method, path, json=payload)
    result = {"status": "passed" if response.status_code < 400 else "failed",
              "http_status": response.status_code,
              "duration_ms": round((time.perf_counter()-started)*1000, 2)}
    body = response.json()
    if response.status_code >= 400:
        result["detail"] = body.get("detail")
    evidence["phases"][name] = result
    evidence["traces"] = traces()
    save_evidence(evidence)
    print(json.dumps({name: result}), flush=True)
    return response


def workforce_snapshot():
    with SessionLocal() as db:
        return {table.name: [dict(row) for row in db.execute(select(table)).mappings()]
                for table in Base.metadata.sorted_tables if table.name.startswith("workforce_")}


def analysis_summary(body):
    validated = AnalysisRunResponse.model_validate(body)
    return {"schema_valid": True, "analysis_id": validated.analysis_id,
            "requirement_count": len(validated.requirements),
            "recommendation_count": len(validated.recommendations),
            "inference_count": len(validated.inferred_requirements),
            "clarification_count": len(validated.clarification_questions),
            "ai_processing": validated.ai_processing,
            "requirement_ids": [item.requirement_id for item in validated.requirements]}


async def workflow(api, evidence, only_hybrid=False):
    before = workforce_snapshot()
    await choose(api, "local")
    if evidence.get("project_id") is None:
        created = await api_step(api, evidence, "local_intake", "POST", "/api/v1/projects/intake",
            {"name": "ORBIT Hybrid AI Verification", "description": DESCRIPTION})
        if created.status_code == 201:
            evidence["project_id"] = created.json()["project_id"]
            evidence["phases"]["local_intake"].update(analysis_summary(created.json()))
        else:
            created = await api_step(api, evidence, "project_creation", "POST", "/api/v1/projects/",
                {"name": "ORBIT Hybrid AI Verification", "description": DESCRIPTION})
            assert created.status_code == 201
            evidence["project_id"] = created.json()["id"]
        save_evidence(evidence)
    project_id = evidence["project_id"]
    with SessionLocal() as db:
        prior_codes = {item.title: item.requirement_code for item in db.query(Requirement).filter_by(project_id=project_id)}

    if not only_hybrid:
        await choose(api, "gemini", cloud=True)
        cloud_result = await api_step(api, evidence, "gemini_analysis", "POST",
            f"/api/v1/projects/{project_id}/analyze", {})
        if cloud_result.status_code == 201:
            evidence["phases"]["gemini_analysis"].update(analysis_summary(cloud_result.json()))

    await choose(api, "hybrid", cloud=True, degraded=False)
    hybrid_result = await api_step(api, evidence, "hybrid_analysis", "POST",
        f"/api/v1/projects/{project_id}/analyze", {})
    if hybrid_result.status_code == 201:
        evidence["phases"]["hybrid_analysis"].update(analysis_summary(hybrid_result.json()))
        assert hybrid_result.json()["ai_processing"]["review_status"] == "reviewed"
        with SessionLocal() as db:
            current = {item.title: item.requirement_code for item in db.query(Requirement).filter_by(project_id=project_id)}
            assert all(current.get(title) == code for title, code in prior_codes.items())
            rows = db.query(Requirement).filter_by(project_id=project_id).all()
            assert len({row.requirement_code for row in rows}) == len(rows)
            assert db.query(ProjectAnalysis).filter_by(project_id=project_id, analysis_status="approved").count() == 0
        evidence["phases"]["hybrid_analysis"].update(stable_existing_ids=True, automatic_approval=False)
    evidence["workforce_unchanged"] = workforce_snapshot() == before
    evidence["traces"] = traces()
    save_evidence(evidence)


async def diagnose_analysis(api, evidence):
    await choose(api, "gemini", cloud=True)
    try:
        with SessionLocal() as db, policy_scope(db):
            result = await get_provider().analyze(DESCRIPTION, project_id=evidence.get("project_id"))
        evidence["phases"]["gemini_analysis_diagnostic"] = {"status": "passed", "requirement_count": len(result.requirements)}
    except Exception as exc:
        evidence["phases"]["gemini_analysis_diagnostic"] = safe_failure(exc)
    evidence["traces"] = traces()
    save_evidence(evidence)


async def finish_workflow(api, evidence):
    project_id = evidence["project_id"]
    before = workforce_snapshot()
    blocked = await api_step(api, evidence, "unapproved_architecture_gate", "POST",
        f"/api/v1/projects/{project_id}/architectures/generate")
    assert blocked.status_code == 409
    evidence["phases"]["unapproved_architecture_gate"]["status"] = "passed"
    questions = await api.get(f"/api/v1/projects/{project_id}/clarifications")
    answer = (
        "Isolated test reviewer decision: this is a web application for students managing their own tasks. "
        "Use email/password login with session authentication and student-owned task access. "
        "Tasks have a title, priority, deadline and completion status. Reports show counts by status. "
        "Verify with up to 100 test students. Notifications, sharing and external integrations are outside this test scope."
    )
    answered = 0
    for question in questions.json():
        if question["status"] != "answered":
            response = await api.post(f"/api/v1/clarifications/{question['id']}/answer", json={"answer": answer})
            assert response.status_code == 200
            answered += 1
    version = (await api.get(f"/api/v1/projects/{project_id}/specifications/latest")).json()
    reviewed = version["analysis"]
    reviewed["objectives"] = ["Manage student tasks with priorities, deadlines and completion reports."]
    reviewed["objective_clarity"] = "clear"
    criteria = [
        {"description": "Creating a task returns its saved title and student owner.", "basis": DESCRIPTION},
        {"description": "A task retains its selected priority and deadline after retrieval.", "basis": DESCRIPTION},
        {"description": "Completing one of three tasks changes the report to total 3 and completed 1.", "basis": DESCRIPTION},
        {"description": "Valid student credentials permit access and invalid credentials are rejected.", "basis": DESCRIPTION},
    ]
    for requirement in reviewed["requirements"]:
        requirement["acceptance_criteria"] = criteria
    reviewed["specification"]["requirements"] = reviewed["requirements"]
    for field in ("clarification_questions", "critical_missing_information", "ambiguities", "contradictions"):
        reviewed[field] = []
    for field in ("open_questions", "critical_missing_information", "ambiguities", "contradictions", "open_decisions"):
        reviewed["specification"][field] = []
    for field in ("user_roles", "workflows", "business_rules", "data_entities", "dependencies"):
        reviewed["specification"][field] = [item for item in reviewed["specification"][field] if item.get("origin") in {"user_text", "llm_explicit", "confirmed_after_clarification"}]
    reviewed["dependencies"] = reviewed["specification"]["dependencies"]
    for field, values in reviewed["specification"]["technical_specification"].items():
        reviewed["specification"]["technical_specification"][field] = [item for item in values if item.get("origin") in {"user_text", "llm_explicit", "confirmed_after_clarification"}]
    overview = reviewed["specification"]["project_overview"]
    overview.update(problem_statement="Students need to organize their own tasks and track completion.",
        project_objective="Manage student tasks with priorities, deadlines and completion reports.",
        proposed_solution="A student task management web application with secure login.",
        intended_users=["Students"], expected_outcomes=["Students can create, prioritize, schedule and complete tasks and view basic reports."])
    decisions = [{"suggestion_id": item["suggestion_id"], "decision": "rejected"}
                 for item in reviewed["inferred_requirements"] + reviewed["recommendations"]]
    response = await api_step(api, evidence, "human_specification_review", "PUT",
        f"/api/v1/projects/{project_id}/specifications/{version['specification_id']}",
        {"analysis": reviewed, "decisions": decisions, "review_notes": answer})
    if response.status_code != 201:
        return
    specification_id = response.json()["specification_id"]
    submitted = await api_step(api, evidence, "specification_submit", "POST",
        f"/api/v1/projects/{project_id}/specifications/{specification_id}/submit")
    if submitted.status_code != 200:
        return
    approved = await api_step(api, evidence, "specification_approval", "POST",
        f"/api/v1/projects/{project_id}/specifications/{specification_id}/approve")
    if approved.status_code != 200:
        return
    evidence["answered_clarifications"] = answered
    await design_workflow(api, evidence)


async def design_workflow(api, evidence):
    project_id = evidence["project_id"]
    before = workforce_snapshot()
    await choose(api, "gemini", cloud=True)
    generated = await api_step(api, evidence, "gemini_architecture", "POST",
        f"/api/v1/projects/{project_id}/architectures/generate")
    if generated.status_code != 201:
        return
    architecture = generated.json()
    evidence["phases"]["gemini_architecture"].update(
        architecture_id=architecture["id"], validation=architecture["validation"], status_after_generation=architecture["status"])
    save_evidence(evidence)
    if not architecture["validation"]["ready_for_review"]:
        return
    architecture_id = architecture["id"]
    submitted = await api_step(api, evidence, "architecture_submit", "POST", f"/api/v1/architectures/{architecture_id}/submit")
    if submitted.status_code != 200:
        return
    approved = await api_step(api, evidence, "architecture_approval", "POST", f"/api/v1/architectures/{architecture_id}/approve",
        {"review_note": "Explicit isolated live-verification reviewer approval for this disposable project only."})
    if approved.status_code != 200:
        return
    plan = await api_step(api, evidence, "deterministic_planning", "POST", f"/api/v1/projects/{project_id}/allocation-plan")
    if plan.status_code == 200:
        evidence["plan_id"] = plan.json()["plan_id"]
        evidence["task_ids"] = [item["task_id"] for item in plan.json()["tasks"]]
    execution = await api_step(api, evidence, "gemini_planning", "POST",
        f"/api/v1/projects/{project_id}/agents/project-planner/executions", {"mode": "llm"})
    if execution.status_code == 201:
        evidence["phases"]["gemini_planning"].update(execution_status=execution.json()["status"])
        assert execution.json()["status"] == "waiting_for_approval"
    evidence["workforce_unchanged"] = workforce_snapshot() == before
    evidence["traces"] = traces()
    save_evidence(evidence)


async def live_browser(evidence):
    backend_env = dict(os.environ)
    backend_env.update(ORBIT_AUTH_REQUIRED="true", ORBIT_API_KEYS_JSON=settings.ORBIT_API_KEYS_JSON,
                       ORBIT_LLM_MODE="local", ORBIT_CLOUD_AI_ENABLED="false")
    key = next(iter(json.loads(settings.ORBIT_API_KEYS_JSON)))
    frontend_env = {name: value for name, value in os.environ.items()
                    if name not in {"GEMINI_API_KEY", "DB_PASSWORD", "ORBIT_API_KEYS_JSON"}}
    frontend_env.update(ORBIT_API_TARGET="http://127.0.0.1:8879", ORBIT_DEV_API_KEY=key)
    frontend = ROOT / "frontend"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8879"],
        cwd=ROOT / "backend", env=backend_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    vite = subprocess.Popen(["node", "node_modules/vite/bin/vite.js", "--configLoader", "runner", "--host", "127.0.0.1", "--port", "5179", "--strictPort"],
        cwd=frontend, env=frontend_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            for attempt in range(30):
                try:
                    response = await client.get("http://127.0.0.1:5179/api/v1/ai/settings")
                    if response.status_code == 200:
                        break
                except httpx.RequestError:
                    pass
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Isolated browser servers did not start")
        browser_env = {name: value for name, value in frontend_env.items() if name != "ORBIT_DEV_API_KEY"}
        browser_env["ORBIT_AI_LIVE_PROJECT_ID"] = str(evidence["project_id"])
        completed = await asyncio.to_thread(subprocess.run,
            ["node", "e2e/ai-live-verification.mjs"], cwd=frontend, env=browser_env,
            capture_output=True, text=True, timeout=120, creationflags=flags)
        if completed.returncode != 0:
            # Avoid copying browser request diagnostics or environment into reports.
            raise RuntimeError("Authenticated browser check failed")
        evidence["phases"]["authenticated_live_browser"] = json.loads(completed.stdout.strip().splitlines()[-1])
    finally:
        for child in (vite, backend):
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        save_evidence(evidence)


async def verify_security(api, evidence):
    project_id = evidence["project_id"]
    await choose(api, "gemini", cloud=False)
    before = len([row for row in traces() if row["provider"] == "gemini"])
    denied = await api.post(f"/api/v1/projects/{project_id}/analyze", json={})
    assert denied.status_code == 403
    assert len([row for row in traces() if row["provider"] == "gemini"]) == before
    revision = (await api.get("/api/v1/ai/settings")).json()["revision"]
    denied = await api.put("/api/v1/ai/settings", json={"mode": "local", "revision": revision},
                           headers={"x-orbit-api-key": "invalid-isolated-identity"})
    assert denied.status_code == 401
    await choose(api, "local", cloud=False)
    evidence["phases"]["live_security"] = {"status": "passed", "cloud_disabled_blocks_generation": True,
        "unauthorized_settings_blocked": True, "final_mode": "local", "final_cloud_enabled": False}
    save_evidence(evidence)


async def planning_check(api, evidence):
    from app.models import AgentTask, ImplementationPlan, ImplementationTask
    project_id = evidence["project_id"]
    with SessionLocal() as db:
        before = [(row.id, row.task_code, row.execution_order) for row in db.query(ImplementationTask).join(ImplementationPlan).filter(
            ImplementationPlan.project_id == project_id).order_by(ImplementationTask.id)]
    await choose(api, "gemini", cloud=True)
    response = await api_step(api, evidence, "gemini_planning", "POST",
        f"/api/v1/projects/{project_id}/agents/project-planner/executions", {"mode": "llm"})
    assert response.status_code == 201 and response.json()["status"] == "waiting_for_approval"
    with SessionLocal() as db:
        task = db.query(AgentTask).filter_by(execution_id=response.json()["id"], sequence=2).one()
        brief = task.tool_output
        after = [(row.id, row.task_code, row.execution_order) for row in db.query(ImplementationTask).join(ImplementationPlan).filter(
            ImplementationPlan.project_id == project_id).order_by(ImplementationTask.id)]
        assert before == after
        rationales = " ".join(item["rationale"] for item in brief["work_items"]).casefold()
        assert any(word in rationales for word in ("complex", "simple", "moderate", "effort"))
        evidence["phases"]["gemini_planning"].update(execution_status=response.json()["status"],
            task_ids_stable=True, work_items=len(brief["work_items"]), risks=len(brief["risks"]),
            dependencies_present=any(item["depends_on"] for item in brief["work_items"]), complexity_recommendations=True)
    evidence["traces"] = traces()
    save_evidence(evidence)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["connectivity", "workflow", "hybrid", "diagnose", "finish", "design", "planning", "browser", "security"])
    args = parser.parse_args()
    database = verify_database()
    # Process-local isolated reviewer identity. No application credentials are printed.
    key = secrets.token_urlsafe(32)
    settings.ORBIT_AUTH_REQUIRED = True
    settings.ORBIT_API_KEYS_JSON = json.dumps({key: {"actor_id": "isolated-live-reviewer", "projects": {"*": ["admin"]}}})
    settings.GEMINI_MAX_RETRIES = 0
    settings.OLLAMA_MAX_RETRIES = 0
    evidence = load_evidence()
    # Observe sanitized errors while leaving every SDK request and response real.
    import app.llm.gemini_client as gemini_transport
    original_error_classifier = gemini_transport._safe_error

    def record_provider_error(exc):
        error = original_error_classifier(exc)
        safe = safe_failure(error)
        failures = evidence.setdefault("provider_errors", [])
        if safe not in failures:
            failures.append(safe)
        return error

    gemini_transport._safe_error = record_provider_error
    evidence["database"] = database
    evidence["configuration"] = {"gemini_model": settings.GEMINI_MODEL, "ollama_model": settings.OLLAMA_MODEL,
        "gemini_key_configured": bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.get_secret_value().strip())}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://isolated-test",
                                headers={"x-orbit-api-key": key}, timeout=180) as api:
        if args.phase == "connectivity":
            await connectivity(api, evidence)
        elif args.phase == "workflow":
            await workflow(api, evidence)
        elif args.phase == "hybrid":
            await workflow(api, evidence, only_hybrid=True)
        elif args.phase == "diagnose":
            await diagnose_analysis(api, evidence)
        elif args.phase == "finish":
            await finish_workflow(api, evidence)
        elif args.phase == "browser":
            await live_browser(evidence)
        elif args.phase == "design":
            await design_workflow(api, evidence)
        elif args.phase == "planning":
            await planning_check(api, evidence)
        else:
            await verify_security(api, evidence)
    save_evidence(evidence)
    print(json.dumps(evidence["phases"], indent=2))


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    try:
        asyncio.run(main())
    except Exception as exc:
        print(json.dumps(safe_failure(exc)))
        sys.exit(1)
