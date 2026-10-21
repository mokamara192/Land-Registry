"""Domain errors and sanitised HTTP error handling.

Clients receive a stable error code, a safe message and a correlation ID.
They never receive stack traces, database messages, file paths or dependency
internals. The detail needed for debugging goes to the structured log, keyed by
the same correlation ID.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import correlation_id_var, get_logger

logger = get_logger(__name__)


class DomainError(Exception):
    """Base class for errors that map to a deliberate client response."""

    code: str = "internal_error"
    http_status: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    safe_message: str = "An unexpected error occurred."

    def __init__(
        self,
        safe_message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.details = details or {}
        if safe_message is not None:
            self.safe_message = safe_message
        super().__init__(self.safe_message)


class ConfigurationError(DomainError):
    code = "configuration_error"
    http_status = status.HTTP_500_INTERNAL_SERVER_ERROR
    safe_message = "The service is misconfigured."


class DependencyUnavailableError(DomainError):
    code = "dependency_unavailable"
    http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    safe_message = "A required dependency is unavailable."


def _envelope(
    code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "code": code,
        "message": message,
        "correlationId": correlation_id_var.get() or "unknown",
    }
    if details:
        body["details"] = details
    return {"error": body}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach the sanitising exception handlers to the application."""

    @app.exception_handler(DomainError)
    async def _domain_error_handler(_request: Request, exc: DomainError) -> JSONResponse:
        logger.warning(
            "domain_error",
            error_code=exc.code,
            http_status=exc.http_status,
            details=exc.details,
        )
        return JSONResponse(
            status_code=exc.http_status,
            content=_envelope(exc.code, exc.safe_message, details=exc.details or None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Field-level validation feedback is safe and useful; it describes the
        # client's own request, not server internals.
        safe_errors = [
            {
                "field": ".".join(str(part) for part in error.get("loc", ())),
                "issue": error.get("msg", "invalid value"),
                "type": error.get("type", "validation_error"),
            }
            for error in exc.errors()
        ]
        logger.info("request_validation_failed", error_count=len(safe_errors))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=_envelope(
                "validation_error",
                "The request did not pass validation.",
                details={"errors": jsonable_encoder(safe_errors)},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            401: "unauthenticated",
            403: "forbidden",
            404: "not_found",
            405: "method_not_allowed",
            409: "conflict",
            413: "payload_too_large",
            415: "unsupported_media_type",
            429: "rate_limited",
        }.get(exc.status_code, "http_error")
        message = exc.detail if isinstance(exc.detail, str) else "Request could not be completed."
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(code, message),
        )

    @app.exception_handler(Exception)
    async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
        # Full detail to the log, nothing identifying to the client.
        logger.error(
            "unhandled_exception",
            exc_info=exc,
            exception_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_envelope("internal_error", "An unexpected error occurred."),
        )
