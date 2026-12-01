"""Run the browser requirements lifecycle against a fresh local MySQL schema."""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import create_engine, text

E2E = Path(__file__).resolve().parent
FRONTEND = E2E.parent
BACKEND = FRONTEND.parent / "backend"
sys.path.insert(0, str(BACKEND))

from app.database.session import DATABASE_URL


def available_ports(count):
    with ExitStack() as stack:
        listeners = [stack.enter_context(socket.socket()) for _ in range(count)]
        for listener in listeners:
            listener.bind(("127.0.0.1", 0))
        return [listener.getsockname()[1] for listener in listeners]


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def start(stack, args, cwd, env, log):
    output = stack.enter_context(log.open("wb"))
    process = subprocess.Popen(
        args, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    stack.callback(stop, process)
    return process


def wait_until_ready(process, url, key=None):
    request = Request(url, headers={"x-orbit-api-key": key} if key else {})
    deadline = time.monotonic() + 45
    while process.poll() is None and time.monotonic() < deadline:
        try:
            with urlopen(request, timeout=2):
                return
        except (URLError, TimeoutError):
            time.sleep(0.25)
    raise RuntimeError(f"Service did not become ready at {url} (exit code {process.poll()})")


def verify_migration_config(expected):
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    with expected.connect() as conn:
        if conn.scalar(text("SELECT DATABASE()")) != expected.url.database:
            raise RuntimeError("The migration connection must select the disposable schema")
    return ScriptDirectory.from_config(config).get_current_head()


def run_browser(env, scratch):
    api_port, editor_port, reviewer_port = available_ports(3)
    editor_key, reviewer_key, outsider_key = (uuid4().hex for _ in range(3))
    api_url = f"http://127.0.0.1:{api_port}"
    env.update(
        ORBIT_E2E_API_PORT=str(api_port), ORBIT_AUTH_REQUIRED="true",
        ORBIT_E2E_API_URL=api_url, ORBIT_E2E_OUTSIDER_KEY=outsider_key,
        ORBIT_WORKSPACE_ROOT=str(scratch / "workspaces"),
        ORBIT_API_KEYS_JSON=json.dumps({
            editor_key: {"actor_id": "frontend-e2e-editor", "projects": {"*": ["editor"]}},
            reviewer_key: {"actor_id": "frontend-e2e-reviewer", "projects": {"*": ["approver"]}},
            outsider_key: {"actor_id": "frontend-e2e-outsider", "projects": {}},
        }),
    )
    with ExitStack() as processes:
        api = start(processes, [sys.executable, str(E2E / "requirements-live-backend.py")],
                    BACKEND, env, scratch / "api.log")
        wait_until_ready(api, f"{api_url}/api/v1/health", editor_key)
        for role, port, key in [("EDITOR", editor_port, editor_key), ("REVIEWER", reviewer_port, reviewer_key)]:
            url = f"http://127.0.0.1:{port}"
            vite = start(processes, ["node", "node_modules/vite/bin/vite.js", "--configLoader", "runner",
                                     "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
                         FRONTEND, {**os.environ, "ORBIT_API_TARGET": api_url, "ORBIT_DEV_API_KEY": key},
                         scratch / f"{role.lower()}.log")
            wait_until_ready(vite, f"{url}/api/v1/health")
            env[f"ORBIT_E2E_{role}_URL"] = url
        subprocess.run(["node", str(E2E / "requirements-live.mjs")], cwd=FRONTEND, env=env,
                       timeout=720 if env["ORBIT_E2E_LIVE_COPILOT"] == "1" else 240, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copilot", action="store_true", help="Also run browser chat against the configured local model")
    parser.add_argument("--keep-schema", action="store_true", help="Accepted for compatibility. Isolated schemas are always retained.")
    args = parser.parse_args()
    if DATABASE_URL.host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("The browser test requires a local MySQL server")
    schema = f"orbit_frontend_e2e_{uuid4().hex[:12]}"
    admin = create_engine(DATABASE_URL._replace(database=None), connect_args={"connect_timeout": 5})
    env = {**os.environ, "DB_NAME": schema, "ORBIT_TEST_DATABASE": schema, "ORBIT_ENVIRONMENT": "test",
           "ORBIT_LANGFUSE_ENABLED": "false",
           "ORBIT_LLM_MODE": "local", "ORBIT_CLOUD_AI_ENABLED": "false", "ORBIT_AI_ALLOW_CLOUD_FALLBACK": "false",
           "ORBIT_E2E_LIVE_COPILOT": "1" if args.copilot else "0"}
    with admin.connect() as conn:
        if conn.scalar(text("SELECT DATABASE()")) is not None:
            raise RuntimeError("Expected a server connection without a selected database")
        conn.exec_driver_sql(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4")
    engine = create_engine(DATABASE_URL.set(database=schema))
    try:
        head = verify_migration_config(engine)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True)
        with engine.connect() as conn:
            if conn.scalar(text("SELECT version_num FROM alembic_version")) != head:
                raise RuntimeError("The disposable schema did not reach the repository's Alembic head")
        print(f"Verified disposable MySQL schema {schema} at {head}.", flush=True)
        with tempfile.TemporaryDirectory(prefix="orbit-frontend-e2e-") as directory:
            scratch = Path(directory)
            try:
                run_browser(env, scratch)
            except Exception:
                for log in sorted(scratch.glob("*.log")):
                    print(f"\n{log.name}\n" + "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-35:]),
                          file=sys.stderr)
                raise
        with engine.connect() as conn:
            records = conn.execute(text("""
                SELECT p.name, r.status, c.status, s.analysis_status
                FROM projects p
                JOIN requirements r ON r.project_id = p.id AND r.status != 'superseded'
                JOIN clarifications c ON c.project_id = p.id
                JOIN project_analysis s ON s.project_id = p.id AND s.analysis_status = 'approved'
                WHERE p.name = :project
            """), {"project": "Browser leave portal"}).all()
            if records != [("Browser leave portal", "validated", "answered", "approved")]:
                raise AssertionError(f"Unexpected MySQL lifecycle records: {records}")
        print("Verified project, validated requirement, answered clarification, and approved specification in MySQL.")
    finally:
        engine.dispose()
        print(f"Retained isolated schema {schema}.", flush=True)
        admin.dispose()


if __name__ == "__main__":
    main()
