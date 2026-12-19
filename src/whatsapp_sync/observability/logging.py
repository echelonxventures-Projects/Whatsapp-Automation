"""
Structured logging with structlog
"""

import sys
import logging
from typing import Any, Optional

import structlog
from structlog.types import Processor

from whatsapp_sync.config import get_settings


def structlog_processor(logger: Any, method_name: str, event_dict: dict) -> dict:
    """Custom processor to add standard fields"""
    # Add timestamp
    event_dict["timestamp"] = structlog.processors.TimeStamper(fmt="iso")(logger, method_name, event_dict)["timestamp"]
    
    # Add service info
    settings = get_settings()
    event_dict["service"] = settings.otel_service_name
    event_dict["environment"] = settings.app_env
    
    return event_dict


def setup_logging() -> None:
    """Configure structlog for structured JSON logging"""
    settings = get_settings()
    
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level.upper()),
    )
    
    # Configure structlog
    processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog_processor,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
    ]
    
    if settings.log_format == "json":
        processors.append(structlog.processors.JSONRenderer())
    else:
        processors.append(structlog.dev.ConsoleRenderer())
    
    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, settings.log_level.upper())
        ),
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = None) -> structlog.BoundLogger:
    """Get structured logger instance"""
    return structlog.get_logger(name)


# Convenience functions for common log patterns
def log_request(logger: structlog.BoundLogger, method: str, path: str, **kwargs):
    logger.info("http_request", method=method, path=path, **kwargs)


def log_response(logger: structlog.BoundLogger, method: str, path: str, status: int, duration: float, **kwargs):
    logger.info("http_response", method=method, path=path, status=status, duration=duration, **kwargs)


def log_error(logger: structlog.BoundLogger, error: Exception, context: dict = None, **kwargs):
    logger.error(
        "error",
        error_type=type(error).__name__,
        error_message=str(error),
        context=context or {},
        **kwargs,
    )


def log_db_query(logger: structlog.BoundLogger, query: str, duration: float, **kwargs):
    logger.debug("db_query", query=query[:200], duration=duration, **kwargs)


def log_ingestion(logger: structlog.BoundLogger, job_id: str, status: str, **kwargs):
    logger.info("ingestion_job", job_id=job_id, status=status, **kwargs)


def log_audit(logger: structlog.BoundLogger, action: str, resource: str, **kwargs):
    logger.info("audit", action=action, resource=resource, **kwargs)
