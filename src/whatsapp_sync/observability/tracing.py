"""
Distributed tracing with OpenTelemetry
"""

import functools
from contextvars import ContextVar
from typing import Callable, Optional, Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.propagate import set_global_textmap
from opentelemetry.propagators.b3 import B3MultiFormat
from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from whatsapp_sync.config import get_settings


# Context variable for current span
current_span: ContextVar[Optional[trace.Span]] = ContextVar("current_span", default=None)


def setup_tracing(app=None) -> trace.TracerProvider:
    """Initialize OpenTelemetry tracing"""
    settings = get_settings()
    
    if not settings.tracing_enabled:
        # Return no-op tracer provider
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
        return provider
    
    # Create resource
    resource = Resource.create({
        SERVICE_NAME: settings.otel_service_name,
        SERVICE_VERSION: "0.1.0",
        "deployment.environment": settings.app_env,
    })
    
    # Create tracer provider
    provider = TracerProvider(resource=resource)
    
    # Add span processors
    if settings.otel_exporter_otlp_endpoint:
        otlp_exporter = OTLPSpanExporter(
            endpoint=settings.otel_exporter_otlp_endpoint,
            insecure=settings.otel_exporter_otlp_insecure,
        )
        provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
    
    # Always add console exporter for development
    if settings.app_debug:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    
    # Set global tracer provider
    trace.set_tracer_provider(provider)
    
    # Set propagator (B3 for compatibility with Zipkin/Jaeger)
    set_global_textmap(B3MultiFormat())
    
    # Auto-instrument libraries
    SQLAlchemyInstrumentor().instrument(engine=None)  # Will be set later
    RedisInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()
    
    if app:
        FastAPIInstrumentor.instrument_app(app)
    
    return provider


def get_tracer(name: str = "whatsapp-automation") -> trace.Tracer:
    """Get tracer instance"""
    return trace.get_tracer(name)


def trace_function(
    name: Optional[str] = None,
    attributes: dict = None,
    kind: trace.SpanKind = trace.SpanKind.INTERNAL,
):
    """Decorator to trace a function"""
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            tracer = get_tracer()
            span_name = name or f"{func.__module__}.{func.__qualname__}"
            with tracer.start_as_current_span(span_name, kind=kind) as span:
                if attributes:
                    for k, v in attributes.items():
                        span.set_attribute(k, v)
                token = current_span.set(span)
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    span.record_exception(e)
                    span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
                    raise
                finally:
                    current_span.reset(token)
        
        @functools.wraps(func)
        async def async_wrapper(*args, **kwargs):
            tracer = get_tracer()
            span_name = name or f"{func.__module__}.{func.__qualname__}"
            with tracer.start_as_current_span(span_name, kind=kind) as span:
                if attributes:
                    for k, v in attributes.items():
                        span.set_attribute(k, v)
                token = current_span.set(span)
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    span.record_exception(e)
                    span.set_status(trace.Status(trace.StatusCode.ERROR, str(e)))
                    raise
                finally:
                    current_span.reset(token)
        
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


def get_current_span() -> Optional[trace.Span]:
    """Get current span from context"""
    return current_span.get()


def add_span_attributes(attributes: dict) -> None:
    """Add attributes to current span"""
    span = get_current_span()
    if span:
        for k, v in attributes.items():
            span.set_attribute(k, v)


def add_span_event(name: str, attributes: dict = None) -> None:
    """Add event to current span"""
    span = get_current_span()
    if span:
        span.add_event(name, attributes or {})


def set_span_status(status: trace.StatusCode, message: str = "") -> None:
    """Set current span status"""
    span = get_current_span()
    if span:
        span.set_status(trace.Status(status, message))
