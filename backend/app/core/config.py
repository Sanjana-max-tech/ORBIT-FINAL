from pathlib import Path
import json
from typing import Literal
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    APP_NAME: str = "ORBIT"
    APP_VERSION: str = "1.0.0"
    APP_DEBUG: bool = False
    ORBIT_ENVIRONMENT: Literal["development", "test", "production"] = "development"

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_USER: str = "root"
    DB_PASSWORD: str = ""
    DB_NAME: str = "orbit"
    ORBIT_TEST_DATABASE: str | None = None

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "qwen2.5:7b"
    ORBIT_LLM_MODE: Literal["local", "hybrid", "gemini"] = "local"
    ORBIT_CLOUD_AI_ENABLED: bool = False
    ORBIT_AI_ALLOW_CLOUD_FALLBACK: bool = False
    ORBIT_AI_ALLOW_DEGRADED: bool = True
    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash", min_length=1, max_length=120)
    GEMINI_TIMEOUT_SECONDS: float = Field(default=60, gt=0, le=300)
    GEMINI_MAX_RETRIES: int = Field(default=2, ge=0, le=3)
    GEMINI_MAX_OUTPUT_TOKENS: int = Field(default=4096, ge=64, le=8192)
    GEMINI_REVIEW_ENABLED: bool = True
    # Synchronous requests have a hard ceiling while callers migrate to jobs.
    OLLAMA_TIMEOUT: float = Field(default=300.0, gt=0, le=300.0)
    OLLAMA_MAX_RETRIES: int = Field(default=1, ge=0, le=2)
    # Intake analysis uses an intentionally small generation budget. Keep these
    # separate from OLLAMA_NUM_PREDICT, which is also used by other workflows.
    OLLAMA_ANALYSIS_NUM_PREDICT: int = Field(default=384, ge=64, le=1024)
    # 2048 is Ollama's observed local default in the target runtime; exposing it
    # avoids an unmeasured context increase when model versions change.
    OLLAMA_ANALYSIS_NUM_CTX: int = Field(default=2048, ge=512, le=8192)
    OLLAMA_KEEP_ALIVE: str = Field(default="5m", min_length=1, max_length=32)
    OLLAMA_NUM_PREDICT: int = Field(default=4096, gt=0, le=8192)

    # Database-backed worker settings. The default permits one resource-heavy
    # analysis at a time; multiple workers share the database claim guard.
    ORBIT_JOB_POLL_INTERVAL_SECONDS: float = Field(default=1.0, ge=0.1, le=60.0)
    ORBIT_JOB_LEASE_SECONDS: int = Field(default=180, ge=30, le=3600)
    ORBIT_JOB_HEARTBEAT_SECONDS: float = Field(default=10.0, ge=1.0, le=120.0)
    ORBIT_JOB_TIMEOUT_SECONDS: int = Field(default=660, ge=30, le=3600)
    ORBIT_JOB_MAX_ATTEMPTS: int = Field(default=2, ge=1, le=5)
    ORBIT_JOB_MAX_CONCURRENT_AI: int = Field(default=1, ge=1, le=16)
    ORBIT_JOB_RETRY_BACKOFF_SECONDS: int = Field(default=5, ge=0, le=3600)

    # Optional API-key authorization. Existing local workflows remain open until enabled.
    ORBIT_AUTH_REQUIRED: bool = False
    ORBIT_API_KEYS_JSON: str = "{}"
    ORBIT_MCP_API_KEY: str | None = None
    ORBIT_LANGFUSE_ENABLED: bool = False
    LANGFUSE_PUBLIC_KEY: str | None = None
    LANGFUSE_SECRET_KEY: str | None = None
    LANGFUSE_HOST: str = "http://localhost:3000"

    ORBIT_WORKSPACE_ROOT: Path = BASE_DIR.parent / "ORBIT_WORKSPACES"
    ORBIT_WORKSPACE_MAX_FILE_BYTES: int = Field(default=1_048_576, ge=1_024, le=10_485_760)
    ORBIT_LOG_EXPORT_MAX_RECORDS: int = Field(default=10_000, ge=1, le=100_000)
    # Project ID -> exact trusted test origins. Kept separate from .env by default.
    ORBIT_PLAYWRIGHT_TEST_ORIGINS_JSON: str = "{}"
    # Explicit administrator registration for local test/preview commands.
    ORBIT_RUNNABLE_PROJECTS_JSON: str = "{}"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        extra="ignore",
        case_sensitive=False
    )

    @model_validator(mode="after")
    def validate_security(self):
        if self.ORBIT_ENVIRONMENT != "production":
            return self
        if not self.ORBIT_AUTH_REQUIRED:
            raise ValueError("Production requires ORBIT_AUTH_REQUIRED=true")
        if self.APP_DEBUG:
            raise ValueError("Production requires APP_DEBUG=false")
        try:
            principals = json.loads(self.ORBIT_API_KEYS_JSON)
        except (ValueError, TypeError):
            raise ValueError("Production requires valid ORBIT_API_KEYS_JSON") from None
        if not isinstance(principals, dict) or not principals:
            raise ValueError("Production requires configured API keys")
        roles = {"reader", "analyst", "editor", "approver", "admin"}
        for key, principal in principals.items():
            if not key.strip() or not isinstance(principal, dict):
                raise ValueError("Invalid production API-key principal")
            grants = principal.get("projects")
            if not isinstance(grants, dict) or not grants:
                raise ValueError("Production API keys require project grants")
            for project, assigned in grants.items():
                valid_project = project == "*" or (project.isascii() and project.isdecimal()
                    and len(project) <= 10 and str(int(project)) == project and 0 < int(project) <= 2147483647)
                if not valid_project or not isinstance(assigned, list) or any(
                    not isinstance(role, str) or role not in roles for role in assigned
                ):
                    raise ValueError("Invalid production project grants")
        return self


settings = Settings()
