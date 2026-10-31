"""SL-DLRBVP API application factory.

PROTOTYPE: backs a demonstration land registry on synthetic data. It does not
legally register land and does not issue legally binding Sierra Leone land
titles.

Scope to PR1-M9: configuration, logging, error handling, bearer authentication,
M3 GIS foundations, M4 citizen applications, the M5 surveyor capture workflow,
M6 officer review and prototype registration, M7 hash-only Hyperledger Fabric
anchoring of registrations (through the internal gateway adapter), M8
prototype certificates (PDF, QR, ledger commitment, public verification,
revocation), and M9 prototype ownership transfer (atomic close-and-open of
ownership, asynchronous ledger transfer anchor, certificate supersession and
the replacement certificate).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1.routers import access as access_router
from app.api.v1.routers import applications as applications_router
from app.api.v1.routers import auth as auth_router
from app.api.v1.routers import blockchain as blockchain_router
from app.api.v1.routers import boundary_corrections as boundary_corrections_router
from app.api.v1.routers import certificates as certificates_router
from app.api.v1.routers import field_evidence as field_evidence_router
from app.api.v1.routers import gis as gis_router
from app.api.v1.routers import gis_workspace as gis_workspace_router
from app.api.v1.routers import health as health_router
from app.api.v1.routers import land_rights as land_rights_router
from app.api.v1.routers import officer as officer_router
from app.api.v1.routers import public as public_router
from app.api.v1.routers import resurvey as resurvey_router
from app.api.v1.routers import survey_qa as survey_qa_router
from app.api.v1.routers import surveys as surveys_router
from app.api.v1.routers import transfers as transfers_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import CorrelationIdMiddleware, SecurityHeadersMiddleware
from app.core.security import warm_jwks_cache
from app.db.session import dispose_engine, init_engine
from app.services.storage import init_object_storage

DESCRIPTION = """
**Sierra Leone Digital Land Registry & Blockchain Verification Platform** — Prototype Release 1.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.**
> This API does not legally register land and does not issue legally binding
> Sierra Leone land titles. All users, parcels, documents and certificates are
> synthetic demonstration data.

Milestone **PR1-M7 (Hyperledger Fabric anchoring)** anchors each prototype
registration on a development Fabric network as hash-only integrity evidence.
Milestone **PR1-M8 (prototype certificates)** issues an immutable prototype
certificate PDF for an anchored registration, anchors the SHA-256 of the exact
PDF bytes on the ledger, embeds a QR code to a public verification page, and
supports revocation. Milestone **PR1-M9 (ownership transfer)** lets a current
owner request a prototype transfer, which an officer approves in one database
transaction (previous ownership closed and preserved, new ownership current,
previous certificate SUPERSEDED); the transfer is then anchored on Fabric
asynchronously and a replacement certificate is issued once it verifies.
PostgreSQL remains the system of record. A prototype transfer is not a legal
conveyance: LEGAL VALIDATION REQUIRED.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialise dependencies on startup and release them on shutdown."""
    settings = get_settings()
    configure_logging(level=settings.api_log_level, log_format=settings.api_log_format)
    logger = get_logger(__name__)

    logger.info(
        "api_starting",
        version=__version__,
        environment=settings.sl_environment,
        prototype_mode=settings.sl_prototype_mode,
        gis_storage_srid=settings.gis_storage_srid,
        gis_measurement_srid=settings.gis_measurement_srid,
        owner_name_disclosure=settings.public_owner_name_disclosure.value,
        fabric_enabled=settings.fabric_enabled,
    )

    if not settings.is_prototype:
        # Loud warning rather than a hard failure: a future environment may
        # legitimately differ, but it must never happen silently.
        logger.warning(
            "prototype_mode_disabled",
            detail=(
                "SL_PROTOTYPE_MODE/SL_ENVIRONMENT indicate this is not a prototype "
                "environment. PR1 is not approved for real data."
            ),
        )

    init_engine(settings)
    storage = init_object_storage(settings)

    # Pre-fetch the realm's signing keys so the first authenticated request does
    # not pay for the JWKS round trip. Best effort: a failure here only means a
    # cold cache, and Keycloak may still be starting.
    await warm_jwks_cache(settings)

    # Provision buckets here rather than in an init container: the service that
    # owns them owns their creation, and the operation is idempotent.
    try:
        await storage.ensure_buckets()
    except Exception as exc:
        logger.error(
            "bucket_provisioning_error_at_startup",
            exception_type=type(exc).__name__,
            detail="Readiness will report object_storage as down until this resolves.",
        )

    logger.info("api_started")
    try:
        yield
    finally:
        await dispose_engine()
        logger.info("api_stopped")


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="SL-DLRBVP API (Prototype Release 1)",
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        contact={"name": "SL-DLRBVP engineering team"},
    )

    # PR1-M10: baseline security headers on every routed response, including the
    # enveloped errors from the exception handlers. Added first, so it is the
    # innermost of the three; CORS preflight answers come from CORSMiddleware
    # itself and carry only CORS headers.
    app.add_middleware(SecurityHeadersMiddleware)
    # Correlation IDs first so every later layer and log line carries one.
    app.add_middleware(CorrelationIdMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Correlation-Id", "Idempotency-Key"],
        expose_headers=["X-Correlation-Id"],
    )

    register_exception_handlers(app)
    app.include_router(health_router.router)
    app.include_router(auth_router.router)
    app.include_router(applications_router.router)
    # M5-specific /surveys/assigned must be registered before the M3 UUID route.
    app.include_router(surveys_router.router)
    # M6 officer routes use distinct /officer/* paths plus /parcels/{id}/ownership.
    app.include_router(officer_router.router)
    # M7 ledger routes: /parcels/{id}/ledger*, /blockchain/*.
    app.include_router(blockchain_router.router)
    # M8 certificates: /parcels/{id}/certificates, /certificates/*, /me/certificates*,
    # and the public, unauthenticated /public/* verification routes.
    app.include_router(certificates_router.router)
    app.include_router(public_router.router)
    # M9 ownership transfers: /me/transfer*, /me/parcels, /officer/transfers*,
    # /parcels/{id}/transfers. No public transfer route exists.
    app.include_router(transfers_router.router)
    app.include_router(gis_router.router)
    # PR2-M1 identity administration (/admin/users*, /admin/memberships*, /admin/scopes*,
    # /admin/grants*, /admin/organizations, /admin/reference/*) and compliance reads
    # (/compliance/*).
    app.include_router(access_router.router)
    # PR2-M2: landholding groups and the land-rights register (/landholding-groups*,
    # /parcels/{id}/land-rights, /parcels/{id}/restrictions, /land-rights/*, /land-register/*).
    app.include_router(land_rights_router.router)
    # PR2-M3: technical survey QA between field capture and registry review
    # (/survey-qa/queue, /survey-qa/surveys/{id}[/start|/approve|/return]).
    app.include_router(survey_qa_router.router)
    # PR2-M3 increment 2: parcel-only resurvey cases (/resurvey-cases*), boundary-correction
    # PROPOSALS (/boundary-corrections*; never applied), field evidence
    # (/surveys/{id}/field-evidence, /field-evidence/*), the GIS QA workspace, parcel status
    # history and controlled export (/parcels/{id}/gis-workspace|status-history|gis-export).
    app.include_router(resurvey_router.router)
    app.include_router(boundary_corrections_router.router)
    app.include_router(field_evidence_router.router)
    app.include_router(gis_workspace_router.router)

    return app


app = create_app()
