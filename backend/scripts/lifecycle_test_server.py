"""Authenticated test API with a deterministic response at the Ollama boundary."""
import json
import os
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy import text

from app.core.config import settings
from app.database.session import engine
from app.llm.ollama_client import OllamaClient
from app.main import app


EXPECTED_SCHEMA = os.environ.get("ORBIT_LIFECYCLE_SCHEMA", "")
if not re.fullmatch(r"orbit_lifecycle_e2e_[a-f0-9]{24}", EXPECTED_SCHEMA):
    raise RuntimeError("Lifecycle API requires a runner-created disposable schema.")
if settings.DB_NAME != EXPECTED_SCHEMA or settings.DB_NAME == "orbit_db":
    raise RuntimeError("Lifecycle API refused a non-disposable database configuration.")
if not settings.ORBIT_AUTH_REQUIRED:
    raise RuntimeError("Lifecycle API requires authentication to be enabled.")
with engine.connect() as connection:
    if connection.execute(text("SELECT DATABASE()")).scalar_one() != EXPECTED_SCHEMA:
        raise RuntimeError("Lifecycle API database connection did not resolve to its disposable schema.")


async def deterministic_chat(self, messages, response_format=None, options=None):
    prompt = messages[-1].get("content", "") if messages else ""
    if "Draft acceptance criteria for this one functional requirement" not in prompt:
        raise RuntimeError("Unexpected model request reached the lifecycle AI fixture.")
    if "task" not in prompt.casefold() or "deadline" not in prompt.casefold():
        raise RuntimeError("Lifecycle AI fixture received evidence outside its task workflow.")
    result = json.dumps({
        "criteria": [
            "A newly created task appears in the task list with the priority and due date selected by the student."
        ],
        "clarification_questions": [],
    })
    # Durations use Ollama's nanosecond metric units, matching the real adapter.
    return result, {
        "total_duration": 1_000_000,
        "load_duration": 0,
        "prompt_eval_count": 32,
        "prompt_eval_duration": 500_000,
        "eval_count": 24,
        "eval_duration": 500_000,
    }


OllamaClient.chat_with_metrics = deterministic_chat


if __name__ == "__main__":
    import argparse
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
