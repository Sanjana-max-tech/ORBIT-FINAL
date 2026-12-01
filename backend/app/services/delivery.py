"""Fixed test and local-preview commands for registered projects."""

import hashlib
import json
import os
import re
import subprocess
import sys
import time

from datetime import datetime, timezone
from pathlib import Path

import httpx

from fastapi import HTTPException

from app.core.config import settings
from app.execution.docker_runner import run_python_tests
from app.llm.gemini_client import redact_cloud_text
from app.services.workspace import workspace_path


STATE_ROOT = (settings.ORBIT_WORKSPACE_ROOT / ".delivery-state" if settings.ORBIT_ENVIRONMENT == "test"
              else Path(__file__).resolve().parents[3] / ".orbit-delivery")

# Legacy host previews are disabled until Docker preview
# isolation has been implemented and verified.
ENABLE_LEGACY_PREVIEW = False


# ---------------------------------------------------------
# PROJECT REGISTRATION
# ---------------------------------------------------------

def registration(project_id):

    registrations = json.loads(
        settings.ORBIT_RUNNABLE_PROJECTS_JSON
    )

    config = registrations.get(str(project_id))

    if (
        not config
        or not isinstance(config.get("port"), int)
        or not 1024 <= config["port"] <= 65535
    ):
        raise HTTPException(
            409,
            "An administrator must register this project's "
            "local test and preview configuration.",
        )

    return config


# ---------------------------------------------------------
# SOURCE REVISION
# ---------------------------------------------------------

def source_digest(folder):

    digest = hashlib.sha256()

    ignored = {
        "__pycache__",
        "node_modules",
        "venv",
        "test-results",
    }

    for path in sorted(folder.rglob("*")):

        relative = path.relative_to(folder)

        if path.is_symlink() or not path.is_file():
            continue

        if any(
            part.startswith(".") or part in ignored
            for part in relative.parts
        ):
            continue

        if path.suffix in {".py", ".js", ".css", ".html"}:

            digest.update(
                relative.as_posix().encode()
            )

            digest.update(
                path.read_bytes()
            )

    return digest.hexdigest()


# ---------------------------------------------------------
# STATE MANAGEMENT
# ---------------------------------------------------------

def state_file(project_id):

    STATE_ROOT.mkdir(
        parents=True,
        exist_ok=True,
    )

    return STATE_ROOT / f"project_{project_id}.json"


def read_state(project_id):

    path = state_file(project_id)

    if not path.exists():
        return {}

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def write_state(project_id, data):

    path = state_file(project_id)

    temporary = path.with_suffix(".tmp")

    temporary.write_text(
        json.dumps(data, indent=2),
        encoding="utf-8",
    )

    temporary.replace(path)


# ---------------------------------------------------------
# PREVIEW HEALTH
# ---------------------------------------------------------

def preview_health(project_id, port):

    try:

        result = httpx.get(
            f"http://127.0.0.1:{port}/api/health",
            timeout=2,
            trust_env=False,
        )

        health = result.json()

        if (
            result.status_code == 200
            and health.get("project_id") == project_id
        ):
            return health

    except (httpx.HTTPError, ValueError):
        pass

    return None


# ---------------------------------------------------------
# DELIVERY STATUS
# ---------------------------------------------------------

def delivery_status(project_id):

    try:
        config = registration(project_id)

    except HTTPException:

        return {
            "configured": False,
            "checks_current": False,
            "checks": None,
            "preview": None,
        }

    folder = workspace_path(project_id)

    current = source_digest(folder)

    saved = read_state(project_id)

    checks = saved.get("checks")

    health = (
        preview_health(project_id, config["port"])
        if ENABLE_LEGACY_PREVIEW
        else None
    )

    checks_current = bool(
        checks
        and checks.get("passed")
        and checks.get("digest") == current
    )

    return {
        "configured": True,

        "checks": checks,

        "checks_current": checks_current,

        "preview": {
            "url": (
                f"http://127.0.0.1:{config['port']}"
                if ENABLE_LEGACY_PREVIEW
                else None
            ),
            "running": bool(health),
            "current": bool(
                health
                and health.get("revision") == current
            ),
        },

        "source_revision": current[:12],
    }


# ---------------------------------------------------------
# DOCKER TEST EXECUTION
# ---------------------------------------------------------

def run_checks(project_id):

    registration(project_id)

    folder = workspace_path(project_id)

    if not (folder / "tests").is_dir():

        raise HTTPException(
            409,
            "Add project unit tests before running checks",
        )

    before = source_digest(folder)

    started = time.monotonic()

    # Execute tests in Docker instead of the backend host.
    result = run_python_tests(folder)

    output = result["output"]

    count_match = re.search(
        r"Ran (\d+) tests?",
        output,
    )

    count = (
        int(count_match.group(1))
        if count_match
        else 0
    )

    after = source_digest(folder)

    passed = (
        result["returncode"] == 0
        and not result["timed_out"]
        and count > 0
        and before == after
    )

    saved = read_state(project_id)

    saved["checks"] = {
        "passed": passed,

        "count": count,

        "output": redact_cloud_text(
            output[-24000:]
        ),

        "digest": before,

        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "duration_seconds": round(
            time.monotonic() - started,
            2,
        ),

        "execution_environment": "docker",

        "timed_out": result["timed_out"],
    }

    write_state(project_id, saved)

    return delivery_status(project_id)


# ---------------------------------------------------------
# PREVIEW START
# ---------------------------------------------------------

def start_preview(project_id):

    config = registration(project_id)

    if not ENABLE_LEGACY_PREVIEW:
        raise HTTPException(
            503,
            "Local preview is temporarily disabled until "
            "Docker-isolated preview execution is available.",
        )

    status = delivery_status(project_id)

    if not status["checks_current"]:

        raise HTTPException(
            409,
            "Pass the project checks for the current "
            "source before starting the local preview",
        )

    if status["preview"]["running"]:

        if status["preview"]["current"]:
            return status

        raise HTTPException(
            409,
            "Stop the previous preview, then start "
            "it again to load the updated source",
        )

    folder = workspace_path(project_id)

    entry = folder / "run.py"

    if not entry.is_file() or entry.is_symlink():

        raise HTTPException(
            409,
            "This project needs a run.py entry point",
        )

    saved = read_state(project_id)

    # No database environment variables are passed.
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "PATH",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
    }

    environment = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in allowed
    }

    environment["PYTHONIOENCODING"] = "utf-8"

    environment["IMS_PORT"] = str(config["port"])

    log_path = STATE_ROOT / f"project_{project_id}.log"

    with log_path.open("a", encoding="utf-8") as log:

        process = subprocess.Popen(
            [sys.executable, str(entry)],
            cwd=folder,
            env=environment,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=getattr(
                subprocess,
                "CREATE_NO_WINDOW",
                0,
            ),
        )

    saved["preview_pid"] = process.pid

    write_state(project_id, saved)

    for _ in range(30):

        if preview_health(project_id, config["port"]):
            return delivery_status(project_id)

        if process.poll() is not None:
            break

        time.sleep(0.3)

    raise HTTPException(
        503,
        "The local app did not start. "
        "Inspect the project preview log and retry.",
    )


# ---------------------------------------------------------
# PREVIEW STOP
# ---------------------------------------------------------

def stop_preview(project_id):

    registration(project_id)

    saved = read_state(project_id)

    pid = saved.get("preview_pid")

    if not isinstance(pid, int) or pid <= 0:

        raise HTTPException(
            409,
            "This preview was started outside ORBIT. "
            "Stop it in its original terminal.",
        )

    if os.name == "nt":

        command = (
            f"(Get-CimInstance Win32_Process "
            f"-Filter 'ProcessId = {pid}').CommandLine"
        )

        details = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                command,
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )

        entry = str(
            workspace_path(project_id) / "run.py"
        ).casefold()

        if entry not in details.stdout.casefold():

            raise HTTPException(
                409,
                "The saved preview process no longer "
                "belongs to this project",
            )

        subprocess.run(
            [
                "taskkill",
                "/F",
                "/T",
                "/PID",
                str(pid),
            ],
            capture_output=True,
            timeout=10,
        )

    else:

        import signal

        os.kill(
            pid,
            signal.SIGTERM,
        )

    saved.pop(
        "preview_pid",
        None,
    )

    write_state(
        project_id,
        saved,
    )

    return delivery_status(project_id)
