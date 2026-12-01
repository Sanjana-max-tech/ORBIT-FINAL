"""OTel SDK initialisation.

Configures a TracerProvider with an in-process span exporter that writes
completed spans to TelemetryEvent via the ingestion pipeline.  The Python
logging bridge is NOT used for application logs – the existing Python logging
system remains the reliable foundation.  OTel spans provide distributed trace
context that is correlated with existing ORBIT trace IDs.

All configuration is driven by environment variables with safe defaults.
Initialisation is idempotent and failure-safe: if OTel packages are absent or
misconfigured, ORBIT continues to operate normally.
"""
from __future__ import annotations

import logging
import os
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

_initialized = False


def init_otel(service_name: str = "orbit") -> None:
    """Initialise OTel SDK once per process.  Safe to call multiple times."""
    global _initialized
    if _initialized:
        return
    _initialized = True

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
        from opentelemetry.sdk.resources import Resource, SERVICE_NAME

        from app.observability.exporter import OrbitSpanExporter

        resource = Resource.create({SERVICE_NAME: service_name})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(
            OrbitSpanExporter(),
            max_export_batch_size=int(os.getenv("ORBIT_OTEL_BATCH_SIZE", "64")),
            export_timeout_millis=int(os.getenv("ORBIT_OTEL_EXPORT_TIMEOUT_MS", "5000")),
        ))
        trace.set_tracer_provider(provider)
        logger.info("OTel TracerProvider initialised for service '%s'", service_name)
    except ImportError:
        logger.warning("opentelemetry-sdk not installed; distributed tracing disabled")
    except Exception:
        logger.warning("OTel initialisation failed; tracing disabled", exc_info=True)


def instrument_fastapi(app) -> None:
    """Attach OTel FastAPI instrumentation to an existing app instance."""
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        FastAPIInstrumentor.instrument_app(
            app,
            excluded_urls=os.getenv("ORBIT_OTEL_EXCLUDED_URLS", "/api/v1/health,/docs,/redoc,/openapi.json"),
            http_capture_headers_server_request=None,   # never capture request headers (may contain secrets)
            http_capture_headers_server_response=None,
        )
        logger.info("FastAPI OTel instrumentation attached")
    except ImportError:
        logger.warning("opentelemetry-instrumentation-fastapi not installed; skipping")
    except Exception:
        logger.warning("FastAPI OTel instrumentation failed", exc_info=True)


def instrument_sqlalchemy(engine) -> None:
    """Attach OTel SQLAlchemy instrumentation to an existing engine."""
    try:
        from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
        SQLAlchemyInstrumentor().instrument(engine=engine)
        logger.info("SQLAlchemy OTel instrumentation attached")
    except ImportError:
        pass
    except Exception:
        logger.warning("SQLAlchemy OTel instrumentation failed", exc_info=True)
