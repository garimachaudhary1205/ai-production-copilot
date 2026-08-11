"""Optional OpenTelemetry tracing.

If OTEL_EXPORTER_OTLP_ENDPOINT is set, `setup_telemetry(app)` configures a real
tracer provider with an OTLP exporter and instruments FastAPI. Otherwise every
function here is a cheap no-op, so the service boots with no OTel deps required.

Usage:
    from .telemetry import span
    with span("tool.call", {"tool.name": name}) as sp:
        ...
        if sp is not None:
            sp.set_attribute("latency_ms", latency)
"""
from __future__ import annotations

import contextlib
import os

from . import config

_tracer = None
_enabled = False


def setup_telemetry(app=None) -> bool:
    """Configure OTLP tracing if OTEL_EXPORTER_OTLP_ENDPOINT is set. Returns True if active.

    Safe to call unconditionally at startup: no endpoint -> no-op, and any import or
    exporter error degrades gracefully to the no-op tracer.
    """
    global _tracer, _enabled
    if not config.OTEL_EXPORTER_OTLP_ENDPOINT:
        return False
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        # Prefer gRPC exporter; fall back to HTTP if only that variant is installed.
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        except Exception:  # pragma: no cover - depends on which extra is installed
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider = TracerProvider(
            resource=Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "ai-copilot")})
        )
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)
        _tracer = trace.get_tracer("ai-copilot")
        _enabled = True

        if app is not None:
            try:
                from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
                FastAPIInstrumentor.instrument_app(app)
            except Exception:
                pass  # FastAPI instrumentation is best-effort
        return True
    except Exception:
        _tracer = None
        _enabled = False
        return False


def is_enabled() -> bool:
    return _enabled


@contextlib.contextmanager
def span(name: str, attributes: dict | None = None):
    """Start a span if tracing is active, else yield None (no-op).

    Yields the span object (or None) so callers can set attributes computed inside
    the block (latency, tokens, ...).
    """
    if _tracer is None:
        yield None
        return
    with _tracer.start_as_current_span(name) as sp:
        for key, value in (attributes or {}).items():
            try:
                sp.set_attribute(key, value)
            except Exception:
                pass
        yield sp
