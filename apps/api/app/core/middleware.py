"""Request-scoped middleware: correlation IDs, request logging and security headers."""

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


#: Interactive API documentation pages load Swagger UI / ReDoc assets and inline
#: scripts, so they get a CSP that allows exactly that and nothing more.
_DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc"})
#: Every other response is JSON (or a certificate PDF): nothing in it may run,
#: load sub-resources or be framed.
_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
_DOCS_CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://fonts.googleapis.com; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly; "
    "font-src https://fonts.gstatic.com; connect-src 'self'; worker-src blob:; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
#: Set only on HTTPS requests. PR1 runs plain HTTP locally, where a
#: Strict-Transport-Security header is meaningless (browsers ignore it over
#: HTTP) and must not be claimed as active (PR1-M10, SECURITY.md).
_HSTS = "max-age=31536000; includeSubDomains"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Baseline HTTP security headers for every API response (PR1-M10).

    Never overwrites a header a route set deliberately (for example the
    certificate PDF route's own Cache-Control). Authenticated responses default
    to `Cache-Control: no-store` so private records are not kept by shared or
    browser caches.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        headers = response.headers
        headers.setdefault("X-Content-Type-Options", "nosniff")
        headers.setdefault("X-Frame-Options", "DENY")
        headers.setdefault("Referrer-Policy", "no-referrer")
        headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
        )
        headers.setdefault(
            "Content-Security-Policy",
            _DOCS_CSP if request.url.path in _DOCS_PATHS else _API_CSP,
        )
        if request.headers.get("authorization") is not None:
            headers.setdefault("Cache-Control", "no-store")
        if request.url.scheme == "https":
            headers.setdefault("Strict-Transport-Security", _HSTS)
        return response
