"""Request and response contracts for the PR1-M3 GIS and cadastral endpoints.

Request models forbid unknown fields. That is a security property, not tidiness:
a client cannot slip in `areaSqm`, `perimeterM`, `status`, `createdBySubject`
or a role claim. Server and database values are the only authority.

Responses carry no owner, person or document information. Spatial endpoints
expose spatial facts and parcel references only (SECURITY.md).
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.blockchain import LedgerStatus

SYNTHETIC_NOTICE = (
    "PROTOTYPE — synthetic cadastral data. Parcels, boundaries and measurements have "
    "no legal effect, and spatial relationships are facts, not legal findings."
)


class _Request(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class _Response(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


# ---------------------------------------------------------------------------
# Geometry validation
# ---------------------------------------------------------------------------
class GeometryValidationRequest(_Request):
    # Deliberately loose: the pipeline reports *why* a geometry is wrong
    # (wrong type, unclosed ring, ...) instead of a generic schema error.
    geometry: dict[str, Any] | None = Field(
        description="GeoJSON Polygon in WGS 84 [longitude, latitude] (RFC 7946)."
    )
    exclude_parcel_id: UUID | None = Field(
        default=None,
        alias="excludeParcelId",
        description="Ignore this parcel in relationship checks (e.g. when re-checking it).",
    )


class ValidationStepResponse(_Response):
    step: int
    name: str
    status: Literal["PASSED", "FAILED", "SKIPPED"]
    detail: str | None = None


class ValidationFailureResponse(_Response):
    code: str
    message: str
    step: str
    details: dict[str, Any] = Field(default_factory=dict)


class CentroidResponse(_Response):
    longitude: float
    latitude: float


class MeasurementResponse(_Response):
    area_sqm: float = Field(alias="areaSqm", description="Square metres, 2 decimal places.")
    perimeter_m: float = Field(alias="perimeterM", description="Metres, 2 decimal places.")
    measurement_srid: int = Field(alias="measurementSrid")
    area_unit: Literal["m2"] = Field(default="m2", alias="areaUnit")
    length_unit: Literal["m"] = Field(default="m", alias="lengthUnit")
    centroid: CentroidResponse


class RelationshipResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    relationship: Literal[
        "CLEAR", "TOUCHING", "OVERLAP", "CONTAINED", "CONTAINS", "NEAR_DUPLICATE", "DUPLICATE"
    ]
    overlap_area_sqm: float | None = Field(default=None, alias="overlapAreaSqm")
    overlap_pct_of_existing: float | None = Field(default=None, alias="overlapPctOfExisting")
    intersection_over_union: float | None = Field(default=None, alias="intersectionOverUnion")
    shared_boundary_m: float | None = Field(default=None, alias="sharedBoundaryM")


class GeometryValidationResponse(_Response):
    geometry_valid: bool = Field(alias="geometryValid")
    failure: ValidationFailureResponse | None = None
    steps: list[ValidationStepResponse]
    storage_srid: int = Field(alias="storageSrid")
    measurement_srid: int = Field(alias="measurementSrid")
    measurement: MeasurementResponse | None = None
    spatial_status: str = Field(alias="spatialStatus")
    has_conflicts: bool = Field(alias="hasConflicts")
    relationships: list[RelationshipResponse]
    notice: str = SYNTHETIC_NOTICE


# ---------------------------------------------------------------------------
# Reference geography
# ---------------------------------------------------------------------------
class CommunityResponse(_Response):
    code: str
    name: str
    synthetic: bool


class DistrictResponse(_Response):
    code: str
    name: str
    boundary_source: Literal["SYNTHETIC", "AUTHORITATIVE"] = Field(alias="boundarySource")
    communities: list[CommunityResponse]


# ---------------------------------------------------------------------------
# Parcels
# ---------------------------------------------------------------------------
LandUse = Literal["RESIDENTIAL", "COMMERCIAL", "AGRICULTURAL", "MIXED", "INSTITUTIONAL", "OTHER"]
TenureType = Literal["FREEHOLD", "LEASEHOLD", "CUSTOMARY", "STATE", "UNDETERMINED"]


class ParcelCreateRequest(_Request):
    district_code: str = Field(
        alias="districtCode", min_length=2, max_length=6, pattern=r"^[A-Z]{2,6}$"
    )
    community_code: str | None = Field(default=None, alias="communityCode", max_length=40)
    geometry: dict[str, Any] | None
    land_use: LandUse | None = Field(default=None, alias="landUse")
    tenure_type: TenureType | None = Field(
        default=None,
        alias="tenureType",
        description="Placeholder vocabulary. LEGAL VALIDATION REQUIRED.",
    )


class ParcelResponse(_Response):
    id: UUID
    parcel_ref: str = Field(alias="parcelRef")
    district_code: str = Field(alias="districtCode")
    community_code: str | None = Field(default=None, alias="communityCode")
    status: str
    land_use: str | None = Field(default=None, alias="landUse")
    tenure_type: str | None = Field(default=None, alias="tenureType")
    geometry: dict[str, Any]
    area_sqm: float = Field(alias="areaSqm")
    perimeter_m: float = Field(alias="perimeterM")
    measurement_srid: int = Field(alias="measurementSrid")
    storage_srid: int = Field(alias="storageSrid")
    measured_at: datetime = Field(alias="measuredAt")
    data_origin: str = Field(alias="dataOrigin")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    registration_application_id: UUID | None = Field(
        default=None, alias="registrationApplicationId"
    )
    source_survey_id: UUID | None = Field(default=None, alias="sourceSurveyId")
    registered_at: datetime | None = Field(default=None, alias="registeredAt")
    ledger_status: LedgerStatus = Field(
        default="NOT_ANCHORED",
        alias="ledgerStatus",
        description=(
            "PR1-M7 ledger anchoring state (hash-only integrity evidence). A parcel is "
            "REGISTERED in PostgreSQL whatever this value is."
        ),
    )
    notice: str = SYNTHETIC_NOTICE


class ParcelCreatedResponse(_Response):
    parcel: ParcelResponse
    validation: GeometryValidationResponse


class AdjacentParcelResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    touch_type: Literal["EDGE", "POINT"] = Field(alias="touchType")
    shared_boundary_m: float = Field(alias="sharedBoundaryM")


class AdjacentParcelsResponse(_Response):
    parcel_id: UUID = Field(alias="parcelId")
    parcel_ref: str = Field(alias="parcelRef")
    adjacent: list[AdjacentParcelResponse]
    notice: str = (
        "Adjacency is a spatial fact: these parcels share boundary with this one. It does "
        "not establish a legally recognised neighbouring owner."
    )


# ---------------------------------------------------------------------------
# Surveys
# ---------------------------------------------------------------------------
class SurveyCreateRequest(_Request):
    parcel_id: UUID | None = Field(default=None, alias="parcelId")
    registration_application_id: UUID | None = Field(
        default=None, alias="registrationApplicationId"
    )
    survey_purpose: Literal["NEW_REGISTRATION", "RESURVEY", "VERIFICATION"] = Field(
        alias="surveyPurpose"
    )
    assigned_surveyor_subject: str = Field(
        alias="assignedSurveyorSubject",
        min_length=1,
        max_length=64,
        description="Keycloak subject of the surveyor (until the local users table exists).",
    )
    capture_method: Literal["GNSS_HANDHELD", "GNSS_RTK", "TOTAL_STATION", "DIGITISED"] = Field(
        alias="captureMethod"
    )
    horizontal_accuracy_target_m: float | None = Field(
        default=None, alias="horizontalAccuracyTargetM", gt=0, le=1000
    )
    notes: str | None = Field(default=None, max_length=2000)
    client_survey_uuid: UUID | None = Field(default=None, alias="clientSurveyUuid")
    expected_application_version: int | None = Field(
        default=None,
        alias="expectedApplicationVersion",
        ge=1,
        description="PR1-M6: optimistic-concurrency check when assigning to an application.",
    )


class SurveyPointRequest(_Request):
    sequence: int = Field(ge=1, le=10_000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    altitude_m: float | None = Field(default=None, alias="altitudeM", ge=-500, le=9000)
    horizontal_accuracy_m: float | None = Field(
        default=None, alias="horizontalAccuracyM", ge=0, le=10_000
    )
    vertical_accuracy_m: float | None = Field(
        default=None, alias="verticalAccuracyM", ge=0, le=10_000
    )
    captured_at: datetime = Field(alias="capturedAt")
    source: str | None = Field(default=None, max_length=200)


class SurveyPointsRequest(_Request):
    expected_version: int = Field(alias="expectedVersion", ge=1)
    points: list[SurveyPointRequest] = Field(min_length=1, max_length=500)


class SurveyPointResponse(_Response):
    sequence: int
    latitude: float
    longitude: float
    altitude_m: float | None = Field(default=None, alias="altitudeM")
    horizontal_accuracy_m: float | None = Field(default=None, alias="horizontalAccuracyM")
    vertical_accuracy_m: float | None = Field(default=None, alias="verticalAccuracyM")
    captured_at: datetime = Field(alias="capturedAt")
    source: str | None = None


class SurveyResponse(_Response):
    id: UUID
    parcel_id: UUID | None = Field(default=None, alias="parcelId")
    registration_application_id: UUID | None = Field(
        default=None, alias="registrationApplicationId"
    )
    survey_purpose: str = Field(alias="surveyPurpose")
    status: str
    capture_method: str = Field(alias="captureMethod")
    version: int
    assigned_surveyor_subject: str = Field(alias="assignedSurveyorSubject")
    horizontal_accuracy_target_m: float | None = Field(
        default=None, alias="horizontalAccuracyTargetM"
    )
    point_count: int = Field(alias="pointCount")
    points: list[SurveyPointResponse]
    draft_geometry: dict[str, Any] | None = Field(
        default=None,
        alias="draftGeometry",
        description="Polygon built from the points in sequence order. A draft, never the register.",
    )
    started_at: datetime | None = Field(default=None, alias="startedAt")
    completed_at: datetime | None = Field(default=None, alias="completedAt")
    submitted_at: datetime | None = Field(default=None, alias="submittedAt")
    created_at: datetime = Field(alias="createdAt")
    notice: str = SYNTHETIC_NOTICE
