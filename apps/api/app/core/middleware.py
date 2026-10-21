"""Request-scoped middleware: correlation IDs and request logging."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import correlation_id_var, get_logger

logger = get_logger(__name__)

CORRELATION_HEADER = "X-Correlation-Id"

#: Accept a client-supplied correlation ID only if it is plausibly one of ours.
_MAX_CORRELATION_LENGTH = 64


def _sanitise_correlation_id(raw: str | None) -> str:
    """Use the caller's correlation ID when it is safe, otherwise mint one.

    A client-supplied value is echoed into logs, so it must not be able to carry
    newlines, control characters or unbounded length.
    """
    if not raw:
        return str(uuid.uuid4())
    candidate = raw.strip()
    if not candidate or len(candidate) > _MAX_CORRELATION_LENGTH:
        return str(uuid.uuid4())
    if not all(char.isalnum() or char in "-_." for char in candidate):
        return str(uuid.uuid4())
    return candidate


class CorrelationIdMiddleware(BaseHTTPMiddleware):
    """Assign a correlation ID to every request and echo it back."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        correlation_id = _sanitise_correlation_id(request.headers.get(CORRELATION_HEADER))
        token = correlation_id_var.set(correlation_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.error(
                "request_failed",
                method=request.method,
                path=request.url.path,
                duration_ms=duration_ms,
            )
            raise
        finally:
            correlation_id_var.reset(token)

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers[CORRELATION_HEADER] = correlation_id
        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response
