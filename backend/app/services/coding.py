"""OpenHands coding proposals and explicit application to project workspaces."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
import httpx

from fastapi import HTTPException

from app.core.config import settings
from app.database.session import SessionLocal
from app.llm.gemini_client import redact_cloud_text
from app.llm.policy import read_policy
from app.models import AgentDefinition, AgentExecution, AgentTask, ArchitectureDesign, ImplementationPlan, Project, ProjectAnalysis
from app.services.audit import record_event
from app.services.workspace import check_valid_text_file, safe_path


WORKER_FOLDER = Path(__file__).resolve().parents[3] / "openhands-worker"
WORKER_PYTHON = WORKER_FOLDER / ".venv" / "Scripts" / "python.exe"


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def start_coding(db, project_id, task, files, actor, model=None):
    project = db.query(Project).filter_by(id=project_id).with_for_update().first()
    if project is None:
        raise HTTPException(404, "Project not found")
    specification = db.query(ProjectAnalysis).filter_by(project_id=project_id, analysis_status="approved").order_by(ProjectAnalysis.id.desc()).first()
    architecture = db.query(ArchitectureDesign).filter_by(project_id=project_id, status="approved").order_by(ArchitectureDesign.id.desc()).first()
    plan = db.query(ImplementationPlan).filter_by(project_id=project_id).order_by(ImplementationPlan.id.desc()).first()
    if not specification or not architecture or not plan:
        raise HTTPException(409, "Approve a specification and architecture, then create an implementation plan before coding.")
    if plan.status != "approved":
        raise HTTPException(409, "Approve the implementation plan's resource allocations before coding.")
    if architecture.source_specification_id != specification.id or plan.analysis_id != specification.id:
        raise HTTPException(409, "The approved design and plan must refer to the current approved specification.")
    if not WORKER_PYTHON.exists():
        raise HTTPException(503, "OpenHands SDK environment is not installed in openhands-worker/.venv.")
    policy = read_policy(db)
    # An explicit installed local model keeps this run local even when the
    # shared default provider is Gemini. It never enables cloud processing.
    cloud = policy.mode == "gemini" and not model
    if cloud and (not policy.cloud_enabled or not settings.GEMINI_API_KEY):
        raise HTTPException(403, "Gemini coding requires the enabled cloud policy and a configured key.")
    if db.query(AgentExecution).join(AgentDefinition).filter(
        AgentExecution.project_id == project_id, AgentDefinition.slug == "openhands-coder",
        AgentExecution.status.in_(["queued", "running", "waiting_for_approval"]),
    ).first():
        raise HTTPException(409, "Review or cancel the current coding run before starting another.")
    hashes = {}
    for name in files:
        path = safe_path(project_id, name)
        check_valid_text_file(path)
        if any(part.startswith(".") for part in Path(name).parts):
            raise HTTPException(422, "Coding runs can edit visible source files only.")
        if path.suffix not in {".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".json", ".md", ".txt", ".sql"}:
            raise HTTPException(422, "Choose editable source or documentation files.")
        if path.exists() and (not path.is_file() or path.stat().st_size > 120_000):
            raise HTTPException(422, "Choose source files smaller than 120 KB.")
        hashes[name] = file_hash(path)
    if not cloud and model:
        try:
            response = httpx.get(settings.OLLAMA_BASE_URL.rstrip("/") + "/api/tags", timeout=5, trust_env=False)
            response.raise_for_status()
            installed = {item["name"] for item in response.json().get("models", [])}
        except (httpx.HTTPError, ValueError, KeyError):
            raise HTTPException(503, "Unable to read installed Ollama models") from None
        if model not in installed:
            raise HTTPException(422, "Choose an already installed Ollama model")
    model = settings.GEMINI_MODEL if cloud else model or settings.OLLAMA_MODEL
    definition = db.query(AgentDefinition).filter_by(project_id=project_id, slug="openhands-coder").first()
    if not definition:
        definition = AgentDefinition(project_id=project_id, slug="openhands-coder", name="OpenHands Coding Agent", description="Edits selected source files in staging for review.", allowed_tools=["workspace_file"], approval_policy={"required": True})
        db.add(definition)
        db.flush()
    definition.provider = "gemini" if cloud else "ollama"
    definition.model_name = model
    execution = AgentExecution(
        project_id=project_id, definition_id=definition.id, status="queued", requested_by=actor,
        input_json={"task": redact_cloud_text(task), "files": files, "base_hashes": hashes, "cloud": cloud, "model": model},
        context_snapshot={"specification_id": specification.id, "architecture_id": architecture.id, "plan_id": plan.id},
    )
    db.add(execution)
    db.flush()
    record_event(db, project_id=project_id, category="agent", action="coding.queued", entity_type="agent_execution", entity_id=execution.id, actor_type="user", actor_id=actor)
    db.commit()
    return execution


def run_coding(execution_id):
    """A bounded child process owns SDK work; it receives no database credentials."""
    db = SessionLocal()
    diagnostic = None
    failure_code = None
    try:
        execution = db.get(AgentExecution, execution_id)
        if execution is None or execution.status != "queued":
            return
        execution.status = "running"
        execution.started_at = datetime.utcnow()
        db.commit()
        config = execution.input_json
        with tempfile.TemporaryDirectory(prefix="orbit-coding-") as temporary:
            folder = Path(temporary)
            staging = folder / "workspace"
            staging.mkdir()
            for name in config["files"]:
                original = safe_path(execution.project_id, name)
                if file_hash(original) != config["base_hashes"][name]:
                    raise ValueError("Source files changed before the run started")
                if original.exists():
                    target = staging / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(redact_cloud_text(original.read_text(encoding="utf-8")), encoding="utf-8")
            result_path = folder / "result.json"
            payload = {"workspace": str(staging), "result_path": str(result_path), "files": config["files"], "task": config["task"], "model": ("gemini/" if config["cloud"] else "ollama/") + config["model"]}
            # Use a minimal environment: the SDK never inherits ORBIT's database or API secrets.
            environment = {key: value for key, value in os.environ.items() if key.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"}}
            environment["PYTHONIOENCODING"] = "utf-8"
            if config["cloud"]:
                environment["ORBIT_WORKER_LLM_KEY"] = settings.GEMINI_API_KEY.get_secret_value()
            else:
                payload["base_url"] = settings.OLLAMA_BASE_URL
            process = subprocess.Popen([str(WORKER_PYTHON), str(WORKER_FOLDER / "coding_worker.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=environment, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            try:
                output, _ = process.communicate(json.dumps(payload), timeout=600)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True, timeout=10)
                else:
                    process.kill()
                process.communicate(timeout=10)
                raise
            if process.returncode or not result_path.exists():
                match = re.search(r'"error_type":\s*"([A-Za-z_][A-Za-z0-9_]*)"', output)
                failure_code = match.group(1) if match else "WorkerProcessError"
                raise RuntimeError("OpenHands worker failed; no source files were applied")
            report = json.loads(result_path.read_text(encoding="utf-8"))
            events = []
            for item in report.get("events", []):
                events.append({key: redact_cloud_text(str(value)) for key, value in item.items()})
            diagnostic = {"sdk": "openhands-sdk", "model": config["model"], "events": events}
            if not report.get("edits"):
                failure_code = report.get("error_type") or "NoSourceEdits"
                raise RuntimeError("OpenHands did not produce source edits")
            changes = []
            for name in config["files"]:
                proposed = staging / name
                if not proposed.is_file() or proposed.is_symlink() or proposed.stat().st_size > 120_000:
                    continue
                content = proposed.read_text(encoding="utf-8")
                if proposed.suffix == ".py":
                    compile(content, name, "exec")
                if file_hash(proposed) != config["base_hashes"][name]:
                    changes.append({"path": name, "content": content})
            if not changes:
                raise RuntimeError("OpenHands produced no changed files")
            db.refresh(execution)
            if execution.status == "cancelled":
                return
            execution.status = "waiting_for_approval"
            execution.result_json = {"sdk": "openhands-sdk", "model": config["model"], "changes": changes, "tool_edits": report["edits"]}
            db.add(AgentTask(execution_id=execution.id, sequence=2, task_type="review_code_changes", status="waiting_for_approval", requires_approval=True, tool_output={"files": [item["path"] for item in changes]}))
            record_event(db, project_id=execution.project_id, category="agent", action="coding.ready_for_review", entity_type="agent_execution", entity_id=execution.id)
            db.commit()
    except Exception as error:
        db.rollback()
        execution = db.get(AgentExecution, execution_id)
        if execution and execution.status != "cancelled":
            execution.status = "failed"
            execution.failure_code = failure_code or type(error).__name__
            if diagnostic:
                execution.result_json = diagnostic
            execution.failure_message = "Coding could not finish. No changes were applied. Check SDK/model availability and try again."
            execution.finished_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()


def apply_coding(db, project_id, execution_id, actor):
    execution = db.query(AgentExecution).join(AgentDefinition).filter(AgentExecution.id == execution_id, AgentExecution.project_id == project_id, AgentDefinition.slug == "openhands-coder").with_for_update().first()
    if not execution:
        raise HTTPException(404, "Coding run not found")
    if execution.status != "waiting_for_approval":
        raise HTTPException(409, "This run is not waiting for review")
    changes = execution.result_json["changes"]
    for item in changes:
        target = safe_path(project_id, item["path"])
        if file_hash(target) != execution.input_json["base_hashes"][item["path"]]:
            raise HTTPException(409, "A source file changed after this run started. Cancel and regenerate to avoid overwriting it.")
    originals = []
    try:
        for item in changes:
            target = safe_path(project_id, item["path"], create_parent=True)
            originals.append((target, target.read_bytes() if target.exists() else None))
            target.write_text(item["content"], encoding="utf-8")
        execution.status = "completed"
        execution.finished_at = datetime.utcnow()
        review = db.query(AgentTask).filter_by(execution_id=execution.id, sequence=2).first()
        review.status = "completed"
        review.approved_by = actor
        review.approved_at = datetime.utcnow()
        record_event(db, project_id=project_id, category="agent", action="coding.applied", entity_type="agent_execution", entity_id=execution_id, actor_type="user", actor_id=actor, metadata={"files": [item["path"] for item in changes]})
        db.commit()
    except Exception:
        db.rollback()
        for target, content in originals:
            if content is None:
                target.unlink(missing_ok=True)
            else:
                target.write_bytes(content)
        raise
    return execution
