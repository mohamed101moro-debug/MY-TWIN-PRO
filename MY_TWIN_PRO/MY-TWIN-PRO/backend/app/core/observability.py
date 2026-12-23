"""OpenTelemetry bootstrap for Railway application traces.

Railway injects OTLP exporter configuration when service tracing is enabled.
The API remains available if telemetry is unavailable; instrumentation fails
closed and never logs credentials or exporter headers.
"""
from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger("mytwin.telemetry")
_configured = False


def _service_name() -> str:
    """Prefer an explicit OTel name, then Railway's canonical service name."""
    return (
        os.getenv("OTEL_SERVICE_NAME")
        or os.getenv("RAILWAY_SERVICE_NAME")
        or "mytwin-api"
    )


def configure_telemetry(app: Any) -> bool:
    """Install OTLP tracing, FastAPI server spans and HTTPX client spans once."""
    global _configured
    if _configured:
        return True

    endpoint = (
        os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT")
        or os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    )
    if not endpoint:
        logger.warning("OpenTelemetry exporter endpoint is not configured; app spans are disabled")
        return False

    try:
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        service_name = _service_name()
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter()
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        HTTPXClientInstrumentor().instrument(tracer_provider=provider)
        FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)
        _configured = True
        logger.info("OpenTelemetry tracing initialized for %s", service_name)
        return True
    except Exception as exc:
        logger.error("OpenTelemetry initialization failed (%s)", type(exc).__name__)
        return False
