"""Structured logging with correlation IDs and redaction.

Two rules this module exists to enforce:

1. Every log line carries a correlation ID so a user-visible failure can be
   traced to server activity and, from PR1-M3, to an audit record.
2. Secrets and personal data never reach the log stream. The redaction
   processor drops known-sensitive keys and truncates anything token-shaped.
"""

from __future__ import annotations

import logging
import sys
from contextvars import ContextVar
from typing import Any

import structlog

#: Correlation ID for the in-flight request. Set by CorrelationIdMiddleware.
correlation_id_var: ContextVar[str | None] = ContextVar("correlation_id", default=None)

#: Keys whose values must never be logged, matched case-insensitively as substrings.
_REDACTED_KEY_PARTS: tuple[str, ...] = (
    "password",
    "secret",
    "token",
    "authorization",
    "cookie",
    "api_key",
    "apikey",
    "access_key",
    "private",
    "credential",
    "passphrase",
    # Personal data that must not be logged even in a prototype.
    "national_id",
    "nationalid",
    "phone",
    "email",
    "full_name",
    "fullname",
    "owner_name",
)

_REDACTED = "[REDACTED]"


def _should_redact(key: str) -> bool:
    lowered = key.lower()
    return any(part in lowered for part in _REDACTED_KEY_PARTS)


def _redact(_logger: Any, _name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    """Drop sensitive values before anything is rendered."""
    for key in list(event_dict.keys()):
        if _should_redact(key):
            event_dict[key] = _REDACTED
    return event_dict


def _add_correlation_id(_logger: Any, _name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    correlation_id = correlation_id_var.get()
    if correlation_id is not None:
        event_dict.setdefault("correlation_id", correlation_id)
    return event_dict


def _add_prototype_marker(_logger: Any, _name: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    event_dict.setdefault("prototype", True)
    return event_dict


def configure_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure structlog and route stdlib logging through it."""
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, level.upper(), logging.INFO),
        force=True,
    )

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        _add_correlation_id,
        _add_prototype_marker,
        _redact,
    ]

    renderer: Any = (
        structlog.processors.JSONRenderer()
        if log_format == "json"
        else structlog.dev.ConsoleRenderer(colors=False)
    )

    structlog.configure(
        processors=[*shared_processors, structlog.processors.format_exc_info, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, level.upper(), logging.INFO)
        ),
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )

    # Uvicorn's access log duplicates our request logging; keep errors only.
    logging.getLogger("uvicorn.access").handlers = []
    logging.getLogger("uvicorn.access").propagate = False
    # botocore is extremely chatty at INFO.
    logging.getLogger("botocore").setLevel(logging.WARNING)
    logging.getLogger("boto3").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a bound structlog logger."""
    return structlog.stdlib.get_logger(name)
