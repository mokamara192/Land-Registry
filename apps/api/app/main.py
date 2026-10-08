from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import Settings
from app.core.contracts import ERROR_RESPONSES, HealthResponse
from app.core.errors import ServiceError
from app.core.observability import BodyLimit, RequestMetadata, configure_logging
from app.infrastructure.database import Database
from app.modules.citizen.routes import router as citizen_router
from app.modules.field.evidence import Evidence
from app.modules.field.routes import router as field_router
from app.modules.field.service import FieldService
from app.modules.identity.administration import router as identity_administration
from app.modules.identity.routes import router
from app.modules.identity.tokens import TokenVerifier
from app.modules.parcels.routes import router as parcels_router
from app.modules.registration.routes import router as registration_router


def create_app(settings: Settings | None = None, *, database=None, verifier=None) -> FastAPI:
    settings = settings or Settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app):
        app.state.database = database or Database(settings)
        app.state.verifier = verifier or TokenVerifier(settings)
        app.state.field = (
            FieldService(app.state.database, Evidence(settings.field_credentials_file))
            if settings.field_credentials_file
            else None
        )
        try:
            yield
        finally:
            app.state.verifier.close()
            app.state.database.close()

    local = settings.environment in {"development", "test"}
    app = FastAPI(
        title="SL-DLRBVP Foundation API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/docs" if local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if local else None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(BodyLimit)
    app.add_middleware(RequestMetadata)

    def error_response(request, status, code, message):
        correlation = getattr(request.state, "correlation_id", "unavailable")
        headers = {
            "x-correlation-id": correlation,
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
        }
        if status == 401:
            headers["www-authenticate"] = "Bearer"
        return JSONResponse(
            status_code=status,
            headers=headers,
            content=dict(
                success=False, error=dict(code=code, message=message), correlationId=correlation
            ),
        )

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, error: ServiceError):
        return error_response(request, error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        return error_response(request, 422, "INVALID_REQUEST", "The request is invalid.")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException):
        return error_response(
            request, error.status_code, "HTTP_ERROR", "The request cannot be served."
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception):
        return error_response(request, 500, "INTERNAL_ERROR", "The request could not be completed.")

    @app.get("/health/live", tags=["health"], response_model=HealthResponse)
    def live(request: Request):
        return dict(
            success=True, data={"status": "alive"}, correlationId=request.state.correlation_id
        )

    @app.get(
        "/health/ready", tags=["health"], response_model=HealthResponse, responses=ERROR_RESPONSES
    )
    def ready(request: Request):
        request.app.state.database.ready()
        return dict(
            success=True, data={"status": "ready"}, correlationId=request.state.correlation_id
        )

    app.include_router(router)
    app.include_router(identity_administration)
    app.include_router(parcels_router)
    app.include_router(registration_router)
    app.include_router(citizen_router)
    app.include_router(field_router)
    return app
