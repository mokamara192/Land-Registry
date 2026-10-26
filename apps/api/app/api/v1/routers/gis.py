"""GIS and cadastral foundation endpoints (PR1-M3).

Only what is needed to exercise the M3 data foundation: reference geography,
geometry validation, provisional parcel creation and retrieval, adjacency, and
survey persistence. The application workflow (M4), field-capture app (M5),
officer approval (M6) and ledger anchoring (M7) are deliberately absent.

Every endpoint declares a capability guard (backend-derived from verified
token roles). Citizens hold none of the cadastral-management capabilities.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.guards import permission_guard
from app.core.config import Settings, get_settings
from app.core.security import Principal, require_capability
from app.db.session import get_session
from app.gis.validation import ValidationReport
from app.repositories import cadastre as repo
from app.schemas.gis import (
    AdjacentParcelResponse,
    AdjacentParcelsResponse,
    CentroidResponse,
    CommunityResponse,
    DistrictResponse,
    GeometryValidationRequest,
    GeometryValidationResponse,
    MeasurementResponse,
    ParcelCreatedResponse,
    ParcelCreateRequest,
    ParcelResponse,
    RelationshipResponse,
    SurveyCreateRequest,
    SurveyPointResponse,
    SurveyPointsRequest,
    SurveyResponse,
    ValidationFailureResponse,
    ValidationStepResponse,
)
from app.services import cadastre
from app.services.authorization import Capability

router = APIRouter(prefix="/api/v1", tags=["gis-cadastre"])

SettingsDependency = Annotated[Settings, Depends(get_settings)]
SessionDependency = Annotated[AsyncSession, Depends(get_session)]

_AUTH_RESPONSES: dict[int | str, dict[str, str]] = {
    401: {"description": "Not authenticated."},
    403: {"description": "The caller's role does not grant the required capability."},
}

# PR2-M1: routes addressing a parcel or survey by path use the audited permission +
# jurisdiction guard (`app.authz.guards`). Body-addressed writes check jurisdiction
# in the service.
ParcelReader = Annotated[
    Principal,
    Depends(permission_guard("PARCEL_VIEWED", "PARCEL", *cadastre.PARCEL_READ_CAPABILITIES)),
]
GeometryChecker = Annotated[
    Principal, Depends(require_capability(*(c.value for c in cadastre.GEOMETRY_CHECK_CAPABILITIES)))
]
ParcelRegistrar = Annotated[
    Principal, Depends(require_capability(Capability.PARCEL_REGISTER.value))
]
SurveyAssigner = Annotated[Principal, Depends(require_capability(Capability.SURVEY_ASSIGN.value))]
SurveyCapturer = Annotated[Principal, Depends(require_capability(Capability.SURVEY_CAPTURE.value))]
SurveyReader = Annotated[
    Principal,
    Depends(
        permission_guard(
            "SURVEY_VIEWED",
            "SURVEY",
            Capability.SURVEY_VIEW_ASSIGNED,
            *cadastre.SURVEY_OVERSIGHT_CAPABILITIES,
        )
    ),
]
ReferenceReader = Annotated[
    Principal,
    Depends(
        require_capability(
            *(c.value for c in cadastre.PARCEL_READ_CAPABILITIES),
            Capability.SURVEY_VIEW_ASSIGNED.value,
            Capability.SURVEY_ASSIGN.value,
        )
    ),
]


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------
def _report(report: ValidationReport) -> GeometryValidationResponse:
    measurement = None
    if report.measurement is not None:
        m = report.measurement
        measurement = MeasurementResponse(
            areaSqm=float(m.area_sqm),
            perimeterM=float(m.perimeter_m),
            measurementSrid=m.measurement_srid,
            centroid=CentroidResponse(longitude=m.centroid_lon, latitude=m.centroid_lat),
        )
    return GeometryValidationResponse(
        geometryValid=report.geometry_valid,
        failure=(
            ValidationFailureResponse(
                code=report.failure.code,
                message=report.failure.message,
                step=report.failure.step,
                details=report.failure.details,
            )
            if report.failure
            else None
        ),
        steps=[
            ValidationStepResponse(step=s.step, name=s.name, status=s.status.value, detail=s.detail)
            for s in report.steps
        ],
        storageSrid=report.storage_srid,
        measurementSrid=report.measurement_srid,
        measurement=measurement,
        spatialStatus=report.spatial_status.value,
        hasConflicts=report.has_conflicts,
        relationships=[
            RelationshipResponse(
                parcelId=r.parcel_id,
                parcelRef=r.parcel_ref,
                relationship=r.relationship.value,
                overlapAreaSqm=float(r.overlap_area_sqm)
                if r.overlap_area_sqm is not None
                else None,
                overlapPctOfExisting=(
                    float(r.overlap_pct_of_existing)
                    if r.overlap_pct_of_existing is not None
                    else None
                ),
                intersectionOverUnion=(
                    float(r.intersection_over_union)
                    if r.intersection_over_union is not None
                    else None
                ),
                sharedBoundaryM=float(r.shared_boundary_m)
                if r.shared_boundary_m is not None
                else None,
            )
            for r in report.relations
        ],
    )


def _parcel(p: repo.ParcelRow, storage_srid: int) -> ParcelResponse:
    return ParcelResponse(
        id=p.id,
        parcelRef=p.parcel_ref,
        districtCode=p.district_code,
        communityCode=p.community_code,
        status=p.status,
        landUse=p.land_use,
        tenureType=p.tenure_type,
        geometry=p.geometry,
        areaSqm=float(p.area_sqm),
        perimeterM=float(p.perimeter_m),
        measurementSrid=p.measurement_srid,
        storageSrid=storage_srid,
        measuredAt=p.measured_at,
        dataOrigin=p.data_origin,
        createdAt=p.created_at,
        updatedAt=p.updated_at,
        registrationApplicationId=p.registration_application_id,
        sourceSurveyId=p.source_survey_id,
        registeredAt=p.registered_at,
        ledgerStatus=p.ledger_status,
    )


def _opt(value: Decimal | float | None) -> float | None:
    return float(value) if value is not None else None


def _survey(s: repo.SurveyRow, points: list) -> SurveyResponse:
    return SurveyResponse(
        id=s.id,
        parcelId=s.parcel_id,
        registrationApplicationId=s.registration_application_id,
        surveyPurpose=s.survey_purpose,
        status=s.status,
        captureMethod=s.capture_method,
        version=s.version,
        assignedSurveyorSubject=s.assigned_surveyor_subject,
        horizontalAccuracyTargetM=_opt(s.horizontal_accuracy_target_m),
        pointCount=len(points),
        points=[
            SurveyPointResponse(
                sequence=pt.sequence,
                latitude=pt.latitude,
                longitude=pt.longitude,
                altitudeM=_opt(pt.altitude_m),
                horizontalAccuracyM=_opt(pt.horizontal_accuracy_m),
                verticalAccuracyM=_opt(pt.vertical_accuracy_m),
                capturedAt=pt.captured_at,
                source=pt.source,
            )
            for pt in points
        ],
        draftGeometry=s.draft_geometry,
        startedAt=s.started_at,
        completedAt=s.completed_at,
        submittedAt=s.submitted_at,
        createdAt=s.created_at,
    )


# ---------------------------------------------------------------------------
# Reference geography
# ---------------------------------------------------------------------------
@router.get(
    "/districts",
    response_model=list[DistrictResponse],
    summary="Districts and communities (synthetic prototype geography)",
    responses=_AUTH_RESPONSES,
)
async def list_districts(
    _principal: ReferenceReader, session: SessionDependency
) -> list[DistrictResponse]:
    rows = await repo.list_districts(session)
    return [
        DistrictResponse(
            code=d.code,
            name=d.name,
            boundarySource=d.boundary_source,
            communities=[CommunityResponse(code=c, name=n, synthetic=s) for c, n, s in communities],
        )
        for d, communities in rows
    ]


# ---------------------------------------------------------------------------
# Geometry validation (never writes)
# ---------------------------------------------------------------------------
@router.post(
    "/gis/validate",
    response_model=GeometryValidationResponse,
    summary="Run the server-side geometry validation pipeline",
    description=(
        "Validates a GeoJSON Polygon, measures it in the configured projected CRS, and "
        "reports its spatial relationship to every active parcel. Writes nothing. An "
        "invalid geometry returns 200 with `geometryValid: false` and the failing step."
    ),
    responses=_AUTH_RESPONSES,
)
async def validate_geometry(
    body: GeometryValidationRequest,
    _principal: GeometryChecker,
    session: SessionDependency,
    settings: SettingsDependency,
) -> GeometryValidationResponse:
    report = await cadastre.validate_geometry(
        session, settings, body.geometry, body.exclude_parcel_id
    )
    return _report(report)


# ---------------------------------------------------------------------------
# Parcels
# ---------------------------------------------------------------------------
@router.post(
    "/parcels",
    response_model=ParcelCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a PROVISIONAL parcel (prototype)",
    description=(
        "Validates, measures and conflict-checks the boundary, then stores it as a "
        "PROVISIONAL parcel. Area and perimeter are computed by the server and cannot be "
        "supplied. 422 for an invalid boundary, 409 for a spatial conflict."
    ),
    responses={
        **_AUTH_RESPONSES,
        409: {"description": "Interior intersects an active parcel."},
        422: {"description": "Invalid boundary or unknown reference."},
    },
)
async def create_parcel(
    body: ParcelCreateRequest,
    principal: ParcelRegistrar,
    session: SessionDependency,
    settings: SettingsDependency,
) -> ParcelCreatedResponse:
    parcel, report = await cadastre.create_parcel(
        session,
        settings,
        principal,
        district_code=body.district_code,
        community_code=body.community_code,
        geometry=body.geometry,
        land_use=body.land_use,
        tenure_type=body.tenure_type,
    )
    return ParcelCreatedResponse(
        parcel=_parcel(parcel, settings.gis_storage_srid), validation=_report(report)
    )


@router.get(
    "/parcels/{parcel_id}",
    response_model=ParcelResponse,
    summary="Parcel cadastral record (no ownership or personal data)",
    responses={**_AUTH_RESPONSES, 404: {"description": "No such parcel."}},
)
async def get_parcel(
    parcel_id: UUID,
    _principal: ParcelReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> ParcelResponse:
    return _parcel(await cadastre.get_parcel(session, parcel_id), settings.gis_storage_srid)


@router.get(
    "/parcels/{parcel_id}/adjacent-parcels",
    response_model=AdjacentParcelsResponse,
    summary="Active parcels sharing a boundary with this parcel, inside the caller's jurisdiction",
    responses={**_AUTH_RESPONSES, 404: {"description": "No such parcel."}},
)
async def adjacent_parcels(
    parcel_id: UUID,
    principal: ParcelReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> AdjacentParcelsResponse:
    # PR2-M1: neighbours are filtered to the caller's jurisdiction inside the query.
    parcel, neighbours = await cadastre.adjacent_parcels(session, settings, principal, parcel_id)
    return AdjacentParcelsResponse(
        parcelId=parcel.id,
        parcelRef=parcel.parcel_ref,
        adjacent=[
            AdjacentParcelResponse(
                parcelId=n.parcel_id,
                parcelRef=n.parcel_ref,
                touchType="EDGE" if n.shared_boundary_m and n.shared_boundary_m > 0 else "POINT",
                sharedBoundaryM=float(n.shared_boundary_m or 0),
            )
            for n in neighbours
        ],
    )


# ---------------------------------------------------------------------------
# Surveys
# ---------------------------------------------------------------------------
@router.post(
    "/surveys",
    response_model=SurveyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create (assign) a survey",
    responses={**_AUTH_RESPONSES, 409: {"description": "Duplicate client survey id."}},
)
async def create_survey(
    body: SurveyCreateRequest,
    principal: SurveyAssigner,
    session: SessionDependency,
) -> SurveyResponse:
    survey = await cadastre.create_survey(
        session,
        principal,
        {
            "parcel_id": body.parcel_id,
            "application_id": body.registration_application_id,
            "purpose": body.survey_purpose,
            "surveyor": body.assigned_surveyor_subject,
            "capture_method": body.capture_method,
            "accuracy_target": body.horizontal_accuracy_target_m,
            "notes": body.notes,
            "client_uuid": body.client_survey_uuid,
            "expected_application_version": body.expected_application_version,
        },
    )
    return _survey(survey, [])


@router.get(
    "/surveys/{survey_id}",
    response_model=SurveyResponse,
    summary="Survey with its captured points and draft polygon",
    responses={**_AUTH_RESPONSES, 404: {"description": "No such survey."}},
)
async def get_survey(
    survey_id: UUID, principal: SurveyReader, session: SessionDependency
) -> SurveyResponse:
    survey, points = await cadastre.get_survey(session, principal, survey_id)
    return _survey(survey, points)


@router.post(
    "/surveys/{survey_id}/points",
    response_model=SurveyResponse,
    summary="Append captured boundary points (assigned surveyor only)",
    responses={
        **_AUTH_RESPONSES,
        404: {"description": "No such survey."},
        409: {"description": "Survey closed to capture, or duplicate sequence."},
    },
)
async def add_survey_points(
    survey_id: UUID,
    body: SurveyPointsRequest,
    principal: SurveyCapturer,
    session: SessionDependency,
) -> SurveyResponse:
    survey, points = await cadastre.add_survey_points(
        session,
        principal,
        survey_id,
        body.expected_version,
        [
            {
                "sequence": p.sequence,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "altitude_m": p.altitude_m,
                "horizontal_accuracy_m": p.horizontal_accuracy_m,
                "vertical_accuracy_m": p.vertical_accuracy_m,
                "captured_at": p.captured_at,
                "source": p.source,
            }
            for p in body.points
        ],
    )
    return _survey(survey, points)


@router.get(
    "/surveys/{survey_id}/validation",
    response_model=GeometryValidationResponse,
    summary="Validate a survey's draft polygon against the active register",
    responses={**_AUTH_RESPONSES, 404: {"description": "No such survey."}},
)
async def validate_survey(
    survey_id: UUID,
    principal: SurveyReader,
    session: SessionDependency,
    settings: SettingsDependency,
) -> GeometryValidationResponse:
    return _report(await cadastre.validate_survey_draft(session, settings, principal, survey_id))
