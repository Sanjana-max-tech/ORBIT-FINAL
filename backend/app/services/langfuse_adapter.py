"""Optional Langfuse boundary; native ORBIT traces remain the system of record."""
import logging

from app.core.config import settings

logger = logging.getLogger(__name__)


class LangfuseAdapter:
    def enabled(self) -> bool:
        return bool(settings.ORBIT_LANGFUSE_ENABLED and settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY)

    def emit_execution(self, payload: dict) -> bool:
        """Reserved boundary for a self-hosted SDK integration; never affects native tracing."""
        if not self.enabled():
            return False
        logger.warning("Langfuse export is configured but no optional SDK adapter is installed")
        return False


langfuse_adapter = LangfuseAdapter()
