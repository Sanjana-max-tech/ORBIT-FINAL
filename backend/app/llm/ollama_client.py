import logging
import re
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
CONNECT_TIMEOUT_SECONDS = 5.0
MODEL_METADATA_TIMEOUT_SECONDS = 5.0


class OllamaError(Exception):
    """Safe base exception for Ollama integration failures."""


class OllamaUnavailable(OllamaError):
    pass


class OllamaResourceError(OllamaUnavailable):
    """Ollama could not load or allocate resources for the configured model."""


class OllamaModelNotFound(OllamaError):
    pass


class OllamaRequestTimeout(OllamaError):
    pass


class OllamaInvalidResponse(OllamaError):
    pass


class OllamaOutputTruncated(OllamaInvalidResponse):
    def __init__(self, message: str, metrics: dict[str, int] | None = None):
        super().__init__(message)
        self.metrics = metrics or {}


class OllamaClient:
    def __init__(self, base_url: str | None = None, model: str | None = None,
                 timeout: float | None = None, transport: httpx.AsyncBaseTransport | None = None,
                 keep_alive: str | int | None = None):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout if timeout is not None else settings.OLLAMA_TIMEOUT
        self.transport = transport
        self.keep_alive = keep_alive if keep_alive is not None else settings.OLLAMA_KEEP_ALIVE

    async def _request(self, method: str, path: str, *, timeout: float | None = None,
                       **kwargs: Any) -> dict[str, Any]:
        request_timeout = self.timeout if timeout is None else timeout
        limits = httpx.Timeout(request_timeout, connect=min(request_timeout, CONNECT_TIMEOUT_SECONDS))
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=limits, transport=self.transport) as client:
                response = await client.request(method, path, **kwargs)
        except httpx.ConnectTimeout as exc:
            logger.warning("Ollama connection timed out")
            raise OllamaRequestTimeout("Timed out connecting to Ollama") from exc
        except httpx.TimeoutException as exc:
            logger.warning("Ollama request timed out")
            raise OllamaRequestTimeout("Ollama request timed out") from exc
        except httpx.ConnectError as exc:
            logger.warning("Ollama connection failed (%s)", type(exc).__name__)
            raise OllamaUnavailable("Could not connect to Ollama. Check that the service is running and reachable.") from exc
        except httpx.RequestError as exc:
            logger.warning("Ollama request failed (%s)", type(exc).__name__)
            raise OllamaUnavailable("Ollama is unavailable") from exc

        if response.status_code == 404:
            raise OllamaModelNotFound("The configured Ollama model is not available")
        if response.is_error:
            if response.status_code >= 500 and self._is_model_resource_error(response):
                logger.warning("Ollama could not load model=%s because host resources are insufficient", self.model)
                raise OllamaResourceError(
                    "Ollama could not load the configured model with currently available resources. "
                    "Free system or GPU memory, or configure a smaller model."
                )
            logger.warning("Ollama returned HTTP %s", response.status_code)
            raise OllamaUnavailable("Ollama could not complete the request")
        try:
            payload = response.json()
        except (ValueError, UnicodeDecodeError) as exc:
            raise OllamaInvalidResponse("Ollama returned invalid JSON") from exc
        if not isinstance(payload, dict):
            raise OllamaInvalidResponse("Ollama returned an unexpected response")
        return payload

    @staticmethod
    def _is_model_resource_error(response: httpx.Response) -> bool:
        """Recognize documented/local runtime resource failures without exposing body text."""
        try:
            payload = response.json()
        except (ValueError, UnicodeDecodeError):
            return False
        message = payload.get("error", "") if isinstance(payload, dict) else ""
        if not isinstance(message, str):
            return False
        return bool(re.search(
            r"(?:model request too large|model requires more system memory|"
            r"insufficient (?:system |gpu )?memory|out of memory|failed to load model)",
            message,
            re.IGNORECASE,
        ))

    async def list_models(self) -> list[str]:
        payload = await self._request("GET", "/api/tags", timeout=min(self.timeout, MODEL_METADATA_TIMEOUT_SECONDS))
        models = payload.get("models")
        if not isinstance(models, list):
            raise OllamaInvalidResponse("Ollama returned an unexpected model list")
        if any(not isinstance(item, dict) for item in models):
            raise OllamaInvalidResponse("Ollama returned an invalid model entry")
        names = [item.get("name") for item in models]
        if any(not isinstance(name, str) or not name for name in names):
            raise OllamaInvalidResponse("Ollama returned an invalid model entry")
        return names

    async def model_details(self, model: str) -> dict[str, Any]:
        """Return Ollama's reported metadata; do not infer capabilities from names."""
        payload = await self._request("POST", "/api/show", json={"name": model},
                                      timeout=min(self.timeout, MODEL_METADATA_TIMEOUT_SECONDS))
        if not isinstance(payload.get("details", {}), dict):
            raise OllamaInvalidResponse("Ollama returned invalid model details")
        capabilities = payload.get("capabilities", [])
        if not isinstance(capabilities, list):
            capabilities = []
        return {
            "name": model,
            "provider": "ollama",
            "available": True,
            "capabilities": [item for item in capabilities if isinstance(item, str)],
            "details": payload.get("details", {}),
            "context_window": None,
            "limitations": "Ollama reports runtime metadata; coding and reasoning quality are not inferred.",
        }

    async def is_model_available(self, model: str | None = None) -> bool:
        return (model or self.model) in await self.list_models()

    async def generate(self, prompt: str, system: str | None = None, response_format: Any = None) -> str:
        body: dict[str, Any] = {
            "model": self.model, "prompt": prompt, "stream": False,
            "keep_alive": self.keep_alive,
        }
        if system:
            body["system"] = system
        if response_format is not None:
            body["format"] = response_format
        payload = await self._request("POST", "/api/generate", json=body)
        result = payload.get("response")
        if not isinstance(result, str):
            raise OllamaInvalidResponse("Ollama returned an invalid generation response")
        return result

    async def chat_with_metrics(
        self, messages: list[dict[str, str]], response_format: Any = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, int]]:
        body: dict[str, Any] = {
            "model": self.model, "messages": messages, "stream": False,
            "keep_alive": self.keep_alive,
        }
        if response_format is not None:
            body["format"] = response_format
        if options:
            body["options"] = options
        payload = await self._request("POST", "/api/chat", json=body)
        metric_names = (
            "total_duration", "load_duration", "prompt_eval_count", "prompt_eval_duration",
            "eval_count", "eval_duration",
        )
        metrics = {
            name: value for name in metric_names
            if isinstance((value := payload.get(name)), int) and not isinstance(value, bool)
        }
        if response_format is not None and payload.get("done_reason") == "length":
            raise OllamaOutputTruncated("Ollama reached the structured response token limit", metrics)
        message = payload.get("message")
        result = message.get("content") if isinstance(message, dict) else None
        if not isinstance(result, str):
            raise OllamaInvalidResponse("Ollama returned an invalid chat response")
        return result, metrics

    async def chat(
        self, messages: list[dict[str, str]], response_format: Any = None,
        options: dict[str, Any] | None = None,
    ) -> str:
        result, _ = await self.chat_with_metrics(
            messages, response_format=response_format, options=options,
        )
        return result
