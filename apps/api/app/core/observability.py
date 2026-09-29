"""Allowlisted request metadata only; no URL, body, claims or exception text."""

import json
import logging
import re
import time
from uuid import UUID, uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

logger = logging.getLogger("dlrbvp.requests")


class BodyLimit:
    """Bound JSON administration input, including bodies without Content-Length."""

    def __init__(self, app, limit=16384):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            return await self.app(scope, receive, send)
        body = bytearray()
        limit = self.limit
        if scope["method"] == "POST" and scope["path"] == "/api/v1/field/submissions":
            limit = 2 * 1024 * 1024
        elif scope["method"] == "PUT" and re.fullmatch(
            r"/api/v1/field/uploads/[0-9a-f-]{36}/chunks/[0-9]{1,8}", scope["path"]
        ):
            limit = 262144
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > limit:
                response = JSONResponse(
                    status_code=413,
                    content=dict(
                        success=False,
                        error=dict(code="REQUEST_TOO_LARGE", message="The request is too large."),
                        correlationId=scope["state"]["correlation_id"],
                    ),
                )
                return await response(scope, receive, send)
            if not message.get("more_body", False):
                break
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        return await self.app(scope, bounded_receive, send)


def configure_logging():
    if not any(getattr(handler, "dlrbvp_json", False) for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        handler.dlrbvp_json = True
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


class RequestMetadata:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        try:
            correlation = str(UUID(Headers(scope=scope).get("x-correlation-id", "")))
        except ValueError:
            correlation = str(uuid4())
        scope.setdefault("state", {})["correlation_id"] = correlation
        started, status, response_started = time.monotonic(), 500, False

        async def metadata_send(message):
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status = message["status"]
                response_started = True
                headers = MutableHeaders(scope=message)
                headers["x-correlation-id"] = correlation
                headers["x-content-type-options"] = "nosniff"
                headers["cache-control"] = "no-store"
                headers["referrer-policy"] = "no-referrer"
            await send(message)

        try:
            await self.app(scope, receive, metadata_send)
        except Exception:
            # Do not let a server traceback serialize sensitive dependency exceptions.
            # A partial streamed response is terminated; foundation routes do not stream.
            if not response_started:
                response = JSONResponse(
                    status_code=500,
                    content=dict(
                        success=False,
                        error=dict(
                            code="INTERNAL_ERROR", message="The request could not be completed."
                        ),
                        correlationId=correlation,
                    ),
                )
                await response(scope, receive, metadata_send)
        finally:
            route = getattr(scope.get("route"), "path", "unmatched")
            method = (
                scope["method"]
                if scope["method"] in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
                else "OTHER"
            )
            logger.info(
                json.dumps(
                    dict(
                        correlationId=correlation,
                        method=method,
                        route=route,
                        status=status,
                        durationMs=round((time.monotonic() - started) * 1000, 2),
                    )
                )
            )
