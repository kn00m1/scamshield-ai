"""
Structured JSON logging for ScamShield AI.

Produces JSON log lines with trace_id, session_id, component, and duration_ms
for easy parsing in Cloud Logging / BigQuery.
"""

import logging
import time
import uuid
from contextvars import ContextVar
from functools import wraps
from pythonjsonlogger import jsonlogger

# Context vars for request-scoped tracing
_trace_id: ContextVar[str] = ContextVar("trace_id", default="")
_session_id: ContextVar[str] = ContextVar("session_id", default="")


def get_trace_id() -> str:
    return _trace_id.get()


def set_trace_id(trace_id: str):
    _trace_id.set(trace_id)


def get_session_id() -> str:
    return _session_id.get()


def set_session_id(session_id: str):
    _session_id.set(session_id)


class ScamShieldJsonFormatter(jsonlogger.JsonFormatter):
    """Custom JSON formatter that injects trace_id, session_id, and component."""

    def add_fields(self, log_record, record, message_dict):
        super().add_fields(log_record, record, message_dict)
        log_record["trace_id"] = get_trace_id()
        log_record["session_id"] = get_session_id()
        log_record["component"] = record.name
        log_record["severity"] = record.levelname


def setup_logging():
    """
    Configure structured JSON logging for all ScamShield modules.

    Call once at application startup (e.g., in main.py).
    """
    handler = logging.StreamHandler()
    formatter = ScamShieldJsonFormatter(
        fmt="%(asctime)s %(severity)s %(component)s %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(logging.INFO)


def new_trace_id() -> str:
    """Generate a new trace ID for a request."""
    return uuid.uuid4().hex[:16]


def timed(component: str = ""):
    """
    Decorator that logs execution time as duration_ms.

    Usage:
        @timed("gemini.classify")
        def classify_scam(...):
            ...
    """
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            logger = logging.getLogger(component or fn.__module__)
            start = time.monotonic()
            try:
                result = fn(*args, **kwargs)
                duration_ms = (time.monotonic() - start) * 1000
                logger.info(
                    f"{fn.__name__} completed",
                    extra={"duration_ms": round(duration_ms, 1)},
                )
                return result
            except Exception:
                duration_ms = (time.monotonic() - start) * 1000
                logger.exception(
                    f"{fn.__name__} failed",
                    extra={"duration_ms": round(duration_ms, 1)},
                )
                raise
        return wrapper
    return decorator
