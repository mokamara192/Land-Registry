"""Health, readiness and prototype-info endpoints.

These are the only PR1-M1 endpoints. They are intentionally unauthenticated:
they expose no business data and no secrets, and an orchestrator must be able
to probe them. Authentication and role enforcement arrive in PR1-M2.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from app import __version__
from app.core.config import Settings, get_settings
from app.schemas.health import (
    DependencyCheckResponse,
    LivenessResponse,
    PrototypeInfoResponse,
    ReadinessResponse,
)
from app.services.health import run_readiness_checks

router = APIRouter(tags=["health"])

SettingsDependency = Annotated[Settings, Depends(get_settings)]

PROTOTYPE_DISCLAIMER = (
    "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE. "
    "This system does not legally register land. All data is synthetic."
)


@router.get(
    "/health",
    response_model=LivenessResponse,
    summary="Liveness probe",
    description="Returns 200 whenever the API process is running. Does not touch dependencies.",
)
async def liveness(settings: SettingsDependency) -> LivenessResponse:
    return LivenessResponse(
        service=settings.service_name,
        version=__version__,
        environment=settings.sl_environment,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    summary="Readiness probe",
    description=(
        "Probes every dependency the API needs: PostgreSQL/PostGIS, Keycloak and "
        "S3-compatible object storage. Returns 503 when a required dependency is "
        "unavailable, so this endpoint is usable as an orchestration gate."
    ),
    responses={503: {"description": "At least one required dependency is unavailable."}},
)
async def readiness(
    response: Response,
    settings: SettingsDependency,
) -> ReadinessResponse:
    overall_status, checks, total_latency_ms = await run_readiness_checks(settings)

    if overall_status == "not_ready":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status=overall_status,  # type: ignore[arg-type]
        service=settings.service_name,
        version=__version__,
        environment=settings.sl_environment,
        checkedAt=datetime.now(UTC).isoformat(),
        totalLatencyMs=round(total_latency_ms, 2),
        checks=[DependencyCheckResponse.model_validate(c.to_payload()) for c in checks],
    )


@router.get(
    "/api/v1/prototype-info",
    response_model=PrototypeInfoResponse,
    summary="Prototype configuration summary",
    description=(
        "Non-sensitive configuration and policy summary for the PR1-M1 status page. "
        "Contains no credentials, connection strings or personal data."
    ),
)
async def prototype_info(settings: SettingsDependency) -> PrototypeInfoResponse:
    return PrototypeInfoResponse(
        service=settings.service_name,
        version=__version__,
        environment=settings.sl_environment,
        prototype=settings.is_prototype,
        disclaimer=PROTOTYPE_DISCLAIMER,
        issuingAuthority=settings.certificate_issuing_authority,
        gisStorageSrid=settings.gis_storage_srid,
        gisMeasurementSrid=settings.gis_measurement_srid,
        gisMeasurementNote=(
            "EPSG:32628 (WGS 84 / UTM zone 28N) is the PR1 measurement CRS, correct for "
            "Western Area Urban and Western Area Rural. It is not a nationwide value: "
            "Sierra Leone spans UTM zones 28N and 29N. See ADR-0009."
        ),
        publicOwnerNameDisclosure=settings.public_owner_name_disclosure.value,
        fabricEnabled=settings.fabric_enabled,
        milestone="PR1-M7 — Hyperledger Fabric registration anchoring",
    )
