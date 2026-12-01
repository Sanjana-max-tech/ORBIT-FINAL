"""Run the real React -> FastAPI -> disposable MySQL approval workflow.

The runner reads backend/.env for MySQL credentials, but never uses its DB_NAME.
It creates and migrates a random local schema, verifies persisted results and
retains the schema. The application API and database are real. Model responses
come from this runner's deterministic provider fixture.
"""
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import time

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
FRONTEND = ROOT / "frontend"
NODE = FRONTEND / "node_modules" / "vite" / "bin" / "vite.js"
NODE_TEST = FRONTEND / "e2e" / "real-mysql-lifecycle.mjs"
SERVER = BACKEND / "scripts" / "lifecycle_test_server.py"
SCHEMA_PATTERN = re.compile(r"^orbit_lifecycle_e2e_[a-f0-9]{24}$")


def free_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def stop_process(process):
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=12)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def wait_http(url, process, *, headers=None, timeout=40):
    import urllib.error
    import urllib.request

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"A test service exited early with status {process.returncode}.")
        try:
            request = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(request, timeout=2) as response:
                if response.status < 500:
                    return
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.25)
    raise RuntimeError(f"Test service did not become ready: {url}")


def safe_log_tail(path):
    if not path.exists():
        return ""
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-40:])


def verify_database_schema(credentials, schema, expected_project_name):
    url = URL.create(
        "mysql+pymysql", username=credentials["user"], password=credentials["password"],
        host=credentials["host"], port=credentials["port"], database=schema,
    )
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            actual = connection.execute(text("SELECT DATABASE()")).scalar_one()
            if actual != schema or actual == "orbit_db":
                raise RuntimeError("Persistence verification connected to an unexpected database.")
            project = connection.execute(text(
                "SELECT id, name, intake_submission_key FROM projects WHERE name=:name"
            ), {"name": expected_project_name}).mappings().one_or_none()
            if project is None or not project["intake_submission_key"]:
                raise RuntimeError("The browser-created intake project was not persisted.")
            project_id = project["id"]
            requirements = connection.execute(text(
                "SELECT requirement_code, acceptance_criteria FROM requirements "
                "WHERE project_id=:project_id AND status <> 'superseded'"
            ), {"project_id": project_id}).mappings().all()
            if not requirements or not any(row["acceptance_criteria"] for row in requirements):
                raise RuntimeError("Reviewed acceptance criteria were not persisted on a project requirement.")
            clarification = connection.execute(text(
                "SELECT COUNT(*) FROM clarifications WHERE project_id=:project_id "
                "AND status='answered' AND answer IS NOT NULL"
            ), {"project_id": project_id}).scalar_one()
            approved_specs = connection.execute(text(
                "SELECT COUNT(*) FROM project_analysis WHERE project_id=:project_id "
                "AND analysis_status='approved'"
            ), {"project_id": project_id}).scalar_one()
            report_approvals = connection.execute(text(
                "SELECT COUNT(*) FROM project_decisions WHERE project_id=:project_id "
                "AND decision_type='project_intelligence_report' AND approval_status='approved'"
            ), {"project_id": project_id}).scalar_one()
            alembic_version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            if clarification < 2 or approved_specs != 1 or report_approvals < 1:
                raise RuntimeError("The required clarification/report/specification lifecycle was not persisted.")
            return {
                "database": actual,
                "alembic_version": alembic_version,
                "project_id": project_id,
                "requirements": len(requirements),
                "criteria_saved": sum(bool(row["acceptance_criteria"]) for row in requirements),
                "answered_clarifications": clarification,
                "approved_reports": report_approvals,
                "approved_specifications": approved_specs,
            }
    finally:
        engine.dispose()


def main():
    if not NODE.exists() or not NODE_TEST.exists():
        raise SystemExit("Frontend dependencies and the lifecycle browser test must be present.")

    values = dotenv_values(BACKEND / ".env")
    credentials = {
        "host": os.environ.get("DB_HOST", values.get("DB_HOST") or "localhost"),
        "port": int(os.environ.get("DB_PORT", values.get("DB_PORT") or 3306)),
        "user": os.environ.get("DB_USER", values.get("DB_USER") or "root"),
        "password": os.environ.get("DB_PASSWORD", values.get("DB_PASSWORD") or ""),
    }
    schema = "orbit_lifecycle_e2e_" + secrets.token_hex(12)
    if credentials["host"] not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit("The lifecycle runner requires a local MySQL server.")
    if not SCHEMA_PATTERN.fullmatch(schema) or schema == "orbit_db":
        raise SystemExit("Refusing an invalid or shared database name.")

    admin_url = URL.create(
        "mysql+pymysql", username=credentials["user"], password=credentials["password"],
        host=credentials["host"], port=credentials["port"],
    )
    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    created = False
    api_process = vite_process = None
    temp = tempfile.TemporaryDirectory(prefix="orbit-lifecycle-e2e-")
    temp_root = Path(temp.name)
    log_files = {}
    process_files = []
    editor_key = "lifecycle-editor-" + secrets.token_hex(16)
    approver_key = "lifecycle-approver-" + secrets.token_hex(16)
    editor_actor = "lifecycle-editor"
    approver_actor = "lifecycle-approver"
    api_port, vite_port = free_port(), free_port()
    environment = os.environ.copy()
    for key in ("GEMINI_API_KEY", "ORBIT_MCP_API_KEY", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"):
        environment.pop(key, None)
    environment.update({
        "DB_HOST": str(credentials["host"]), "DB_PORT": str(credentials["port"]),
        "DB_USER": str(credentials["user"]), "DB_PASSWORD": str(credentials["password"]),
        "DB_NAME": schema,
        "ORBIT_TEST_DATABASE": schema,
        "ORBIT_LIFECYCLE_SCHEMA": schema,
        "ORBIT_ENVIRONMENT": "test", "APP_DEBUG": "false",
        "ORBIT_AUTH_REQUIRED": "true",
        "ORBIT_API_KEYS_JSON": json.dumps({
            editor_key: {"actor_id": editor_actor, "actor_type": "user", "projects": {"*": ["editor"]}},
            approver_key: {"actor_id": approver_actor, "actor_type": "user", "projects": {"*": ["approver"]}},
        }),
        "ORBIT_LLM_MODE": "local", "ORBIT_CLOUD_AI_ENABLED": "false",
        "ORBIT_AI_ALLOW_CLOUD_FALLBACK": "false", "ORBIT_AI_ALLOW_DEGRADED": "false",
        "OLLAMA_MODEL": "lifecycle-fixture", "ORBIT_WORKSPACE_ROOT": str(temp_root / "workspaces"),
        "ORBIT_DEV_API_KEY": editor_key,
        "ORBIT_API_TARGET": f"http://127.0.0.1:{api_port}",
        "PYTHONUNBUFFERED": "1",
    })

    try:
        with admin_engine.connect() as connection:
            exists = connection.execute(text(
                "SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME=:name"
            ), {"name": schema}).scalar_one_or_none()
            if exists:
                raise RuntimeError("Generated lifecycle schema unexpectedly already exists.")
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        created = True

        migration = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND,
            env=environment, text=True, capture_output=True, timeout=180,
        )
        if migration.returncode:
            raise RuntimeError("Isolated Alembic upgrade failed:\n" + migration.stderr[-6000:])

        with admin_engine.connect() as connection:
            version = connection.execute(text(
                "SELECT version_num FROM " + f"`{schema}`.alembic_version"
            )).scalar_one()
            if connection.execute(text("SELECT DATABASE()")).scalar_one_or_none() is not None:
                raise RuntimeError("The administrative connection unexpectedly selected a database.")
        if not version:
            raise RuntimeError("Isolated migration did not create alembic_version.")

        for name in ("api.log", "vite.log"):
            log_files[name] = (temp_root / name).open("w", encoding="utf-8")
        api_process = subprocess.Popen(
            [sys.executable, str(SERVER), "--port", str(api_port)], cwd=BACKEND,
            env=environment, stdout=log_files["api.log"], stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        vite_process = subprocess.Popen(
            ["node", str(NODE), "--configLoader", "runner", "--host", "127.0.0.1",
             "--port", str(vite_port), "--strictPort"],
            cwd=FRONTEND, env=environment, stdout=log_files["vite.log"], stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        wait_http(f"http://127.0.0.1:{api_port}/api/v1/health", api_process,
                  headers={"x-orbit-api-key": editor_key})
        wait_http(f"http://127.0.0.1:{vite_port}/", vite_process)

        command = [
            "node", str(NODE_TEST), "--frontend", f"http://127.0.0.1:{vite_port}",
            "--backend", f"http://127.0.0.1:{api_port}",
            "--editor-key", editor_key, "--approver-key", approver_key,
            "--expected-approver", approver_actor,
        ]
        browser = subprocess.run(command, cwd=FRONTEND, env=environment, text=True,
                                 capture_output=True, timeout=360)
        if browser.returncode:
            raise RuntimeError("Real browser lifecycle failed:\n" + browser.stdout[-6000:] + browser.stderr[-6000:])
        result_line = next((line for line in reversed(browser.stdout.splitlines()) if line.startswith("LIFECYCLE_RESULT=")), None)
        if not result_line:
            raise RuntimeError("Browser lifecycle did not emit its verification record.")
        result = json.loads(result_line.partition("=")[2])

        stop_process(vite_process)
        vite_process = None
        stop_process(api_process)
        api_process = None
        for file in log_files.values():
            file.flush()
        persistence = verify_database_schema(credentials, schema, result["project_name"])
        if persistence["project_id"] != result["project_id"]:
            raise RuntimeError("Browser and MySQL project identifiers do not match.")
        print(json.dumps({
            "status": "PASS", "database": schema, "migration": version,
            "browser": result, "persistence": persistence,
            "ai_fixture": "deterministic response at OllamaClient.chat_with_metrics boundary",
            "services": "stopped by runner", "schema_retained": True,
        }, ensure_ascii=False))
    except Exception as exc:
        stop_process(vite_process)
        stop_process(api_process)
        for name, path in (("API", temp_root / "api.log"), ("Vite", temp_root / "vite.log")):
            tail = safe_log_tail(path)
            if tail:
                print(f"--- {name} log tail ---\n{tail}", file=sys.stderr)
        raise SystemExit(f"Real browser lifecycle failed: {exc}") from exc
    finally:
        for process in (vite_process, api_process):
            stop_process(process)
        for file in log_files.values():
            file.close()
        if created:
            print(f"Retained disposable schema {schema}.", flush=True)
        admin_engine.dispose()
        temp.cleanup()


if __name__ == "__main__":
    main()
