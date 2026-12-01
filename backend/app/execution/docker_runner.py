"""Execute Python project tests in a restricted Docker container."""

import os
import subprocess
import uuid
from pathlib import Path


DOCKER_IMAGE = "python:3.12-slim"

TEST_TIMEOUT = 120
MEMORY_LIMIT = "512m"
CPU_LIMIT = "1.0"
MAX_OUTPUT_BYTES = 24000


def docker_environment():
    """Only pass basic operating-system variables to Docker CLI."""

    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "PATH",
        "PATHEXT",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "TEMP",
        "TMP",
    }

    return {
        key: value
        for key, value in os.environ.items()
        if key.upper() in allowed
    }


def run_python_tests(project_folder: Path):
    """Run project unittest inside a restricted Docker container."""

    project_folder = Path(project_folder).resolve()

    if not project_folder.is_dir():
        raise ValueError("Project workspace does not exist")

    container_name = f"orbit-test-{uuid.uuid4().hex[:12]}"

    command = [
        "docker",
        "run",
        "--rm",
        "--name",
        container_name,

        # Security
        "--network", "none",
        "--read-only",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges",
        "--pids-limit", "64",

        # Resource limits
        "--memory", MEMORY_LIMIT,
        "--cpus", CPU_LIMIT,

        # Non-root user
        "--user", "65534:65534",

        # Writable temporary directory
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=64m,mode=1777",

        # Read-only workspace
        "--mount",
        (
            f"type=bind,source={project_folder},"
            "target=/workspace,readonly"
        ),

        "--workdir", "/workspace",

        # Runtime environment
        "--env", "PYTHONIOENCODING=utf-8",
        "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "PYTHONPATH=/workspace",
        "--env", "IMS_TESTING=1",
        "--env", "HOME=/tmp",

        DOCKER_IMAGE,

        "python",
        "-m",
        "unittest",
        "discover",
        "-s",
        "tests",
        "-v",
    ]

    environment = docker_environment()

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TEST_TIMEOUT,
            env=environment,
            creationflags=getattr(
                subprocess,
                "CREATE_NO_WINDOW",
                0,
            ),
        )

        output = result.stdout + result.stderr

        return {
            "returncode": result.returncode,
            "output": output[-MAX_OUTPUT_BYTES:],
            "timed_out": False,
            "container_name": container_name,
        }

    except subprocess.TimeoutExpired:

        return {
            "returncode": -1,
            "output": "Tests exceeded the execution timeout.",
            "timed_out": True,
            "container_name": container_name,
        }

    except (OSError, subprocess.SubprocessError) as error:

        return {
            "returncode": -1,
            "output": (
                "Docker execution failed: "
                f"{type(error).__name__}"
            ),
            "timed_out": False,
            "container_name": container_name,
        }

    finally:
        # Remove the container even after a timeout or failure.
        try:
            subprocess.run(
                [
                    "docker",
                    "rm",
                    "-f",
                    container_name,
                ],
                capture_output=True,
                timeout=15,
                env=environment,
                check=False,
            )

        except (OSError, subprocess.SubprocessError):
            pass