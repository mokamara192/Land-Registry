"""Cadastral services (PR1-M3): parcel registration foundation and survey persistence.

Orchestration only. Spatial truth comes from PostGIS through GisValidationService,
and integrity is backstopped by the database's constraints and triggers.

Scope boundary:
- Parcels are created PROVISIONAL here. Registration (REGISTERED) happens only
  through the PR1-M6 officer approval workflow in `app.services.review`.
- Surveys are persisted with their points and a draft polygon. Submission and
  acceptance are PR1-M5 / PR1-M6. A survey never writes to a parcel's geometry.
- No ledger interaction (PR1-M7). No identifier here is a blockchain identifier.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.security import AuthorizationError, Principal
from app.db.errors import translate_db_error
from app.gis.crs import resolve_measurement_crs
from app.gis.errors import (
    GeometryRejectedError,
    RecordConflictError,
    ReferenceNotFoundError,
    ResourceNotFoundError,
    SpatialConflictError,
)
from app.gis.validation import GisValidationService, ValidationReport
from app.repositories import cadastre as repo
from app.repositories import review as review_repo
from app.services.authorization import Capability, capabilities_for
from app.services.workflow import SURVEY_ASSIGNABLE_STATUSES

logger = get_logger(__name__)

#: Capabilities that may read any parcel's cadastral record in M3. District
#: scoping is a stated limitation until the local users table exists.
PARCEL_READ_CAPABILITIES = (
    Capability.PARCEL_REGISTER,
    Capability.SURVEY_REVIEW,
    Capability.DISTRICT_MAP_VIEW,
    Capability.RECORD_VIEW_NATIONAL,
)

#: Capabilities that may run the validation pipeline. Surveyors may pre-check a
#: boundary in the field; reviewers check before deciding.
GEOMETRY_CHECK_CAPABILITIES = (
    Capability.SURVEY_CAPTURE,
    Capability.SURVEY_REVIEW,
    Capability.PARCEL_REGISTER,
)

#: Capabilities that may read any survey (not only their own assignment).
SURVEY_OVERSIGHT_CAPABILITIES = (
    Capability.SURVEY_REVIEW,
    Capability.SURVEY_ASSIGN,
    Capability.RECORD_VIEW_NATIONAL,
)


def gis_service(settings: Settings) -> GisValidationService:
    return GisValidationService(
        resolve_measurement_crs(settings),
        near_duplicate_iou=settings.gis_near_duplicate_iou,
        max_vertices=settings.gis_max_vertices,
    )


async def _guarded(_session: AsyncSession, coro: Any) -> Any:
    """Await a DB operation, translating integrity failures to domain errors."""
    try:
        return await coro
    except DBAPIError as exc:
        translated = translate_db_error(exc)
        if translated is None:
            raise
        # The enclosing `session.begin()` block rolls the transaction back as
        # this propagates; nothing partial is committed.
        logger.info(
            "db_rule_refused_write", code=translated.code, rule=translated.details.get("rule")
        )
        raise translated from None


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------
async def validate_geometry(
    session: AsyncSession, settings: Settings, geometry: Any, exclude_parcel_id: UUID | None
) -> ValidationReport:
    """Run the pipeline. Never writes. A failed geometry is a report, not an error."""
    return await gis_service(settings).validate(
        session, geometry, exclude_parcel_id=exclude_parcel_id
    )


# ---------------------------------------------------------------------------
# Parcels
# ---------------------------------------------------------------------------
async def create_parcel(
    session: AsyncSession,
    settings: Settings,
    principal: Principal,
    *,
    district_code: str,
    community_code: str | None,
    geometry: Any,
    land_use: str | None,
    tenure_type: str | None,
) -> tuple[repo.ParcelRow, ValidationReport]:
    service = gis_service(settings)
    async with session.begin():
        district = await repo.find_district_by_code(session, district_code)
        if district is None:
            raise ReferenceNotFoundError(
                "Unknown district code.", details={"field": "districtCode"}
            )
        community_id: UUID | None = None
        if community_code is not None:
            community_id = await repo.find_community_id(session, district.id, community_code)
            if community_id is None:
                raise ReferenceNotFoundError(
                    "Unknown community code for this district.", details={"field": "communityCode"}
                )

        report = await service.validate(session, geometry)
        if report.failure is not None:
            raise GeometryRejectedError(
                report.failure.code,
                report.failure.message,
                details={"step": report.failure.step, **report.failure.details},
            )
        if report.has_conflicts:
            conflicts = [r for r in report.relations if r.relationship.is_conflict]
            raise SpatialConflictError(
                "The boundary's interior intersects an existing active parcel.",
                details={
                    "spatialStatus": report.spatial_status.value,
                    "conflicts": [
                        {"parcelRef": r.parcel_ref, "relationship": r.relationship.value}
                        for r in conflicts
                    ],
                },
            )

        assert report.submitted_geojson is not None  # guaranteed by a passing report
        parcel_id = await _guarded(
            session,
            repo.insert_parcel(
                session,
                district=district,
                community_id=community_id,
                geojson=report.submitted_geojson,
                storage_srid=service.crs.storage_srid,
                measurement_srid=service.crs.measurement_srid,
                land_use=land_use,
                tenure_type=tenure_type,
                data_origin="PROTOTYPE_API",
                created_by_subject=principal.subject,
            ),
        )
        parcel = await repo.get_parcel(session, parcel_id)
    assert parcel is not None
    logger.info(
        "parcel_created",
        parcel_ref=parcel.parcel_ref,
        district=parcel.district_code,
        subject=principal.subject,
        area_sqm=str(parcel.area_sqm),
    )
    return parcel, report


async def get_parcel(session: AsyncSession, parcel_id: UUID) -> repo.ParcelRow:
    parcel = await repo.get_parcel(session, parcel_id)
    if parcel is None:
        raise ResourceNotFoundError("Parcel not found.")
    return parcel


async def adjacent_parcels(
    session: AsyncSession, settings: Settings, parcel_id: UUID
) -> tuple[repo.ParcelRow, list]:
    parcel = await get_parcel(session, parcel_id)
    return parcel, await gis_service(settings).adjacent_parcels(session, parcel_id)


# ---------------------------------------------------------------------------
# Surveys
# ---------------------------------------------------------------------------
def _can_oversee_surveys(principal: Principal) -> bool:
    held = capabilities_for(principal.roles)
    return any(c in held for c in SURVEY_OVERSIGHT_CAPABILITIES)


def _require_survey_visibility(principal: Principal, survey: repo.SurveyRow) -> None:
    held = capabilities_for(principal.roles)
    is_assignee = (
        Capability.SURVEY_VIEW_ASSIGNED in held
        and survey.assigned_surveyor_subject == principal.subject
    )
    if not (is_assignee or _can_oversee_surveys(principal)):
        # Indistinguishable from "not found" would also be defensible; 403 is
        # used so the 401/403 contract stays uniform across the API.
        raise AuthorizationError("This survey is not assigned to you.")


async def create_survey(
    session: AsyncSession, principal: Principal, values: dict[str, Any]
) -> repo.SurveyRow:
    if values["parcel_id"] is None and values["application_id"] is None:
        raise GeometryRejectedError(
            "survey_subject_required",
            "A survey must reference a parcel or a registration application.",
        )
    async with session.begin():
        if values["parcel_id"] is not None and not await repo.parcel_exists(
            session, values["parcel_id"]
        ):
            raise ReferenceNotFoundError("Parcel not found.", details={"field": "parcelId"})
        if values["application_id"] is not None:
            # PR1-M6: a survey may be assigned only to a submitted application
            # that is still open for survey work, and only when no other survey
            # is open on it. The application row lock serialises concurrent
            # assignments (and the M6 correction flow, which takes the same lock).
            application = await review_repo.lock_application_for_assignment(
                session, values["application_id"]
            )
            if application is None:
                raise ReferenceNotFoundError(
                    "Registration application not found.",
                    details={"field": "registrationApplicationId"},
                )
            if application.status not in SURVEY_ASSIGNABLE_STATUSES:
                raise RecordConflictError(
                    "review_state_invalid",
                    "A survey can be assigned only to a submitted application under review.",
                    details={"applicationStatus": application.status},
                )
            expected = values.get("expected_application_version")
            if expected is not None and expected != application.version:
                raise RecordConflictError(
                    "review_version_conflict",
                    "The case changed since it was loaded. Reload it before assigning.",
                    details={"currentVersion": application.version},
                )
            if application.open_survey_count > 0:
                raise RecordConflictError(
                    "survey_already_assigned",
                    "This application already has an open survey assignment.",
                    details={"openSurveys": application.open_survey_count},
                )
        survey_id = await _guarded(
            session,
            repo.insert_survey(
                session,
                {
                    **{k: v for k, v in values.items() if k != "expected_application_version"},
                    "parcel_id": str(values["parcel_id"]) if values["parcel_id"] else None,
                    "application_id": str(values["application_id"])
                    if values["application_id"]
                    else None,
                    "client_uuid": str(values["client_uuid"]) if values["client_uuid"] else None,
                    "assigned_by": principal.subject,
                },
            ),
        )
        survey = await repo.get_survey(session, survey_id)
    assert survey is not None
    logger.info("survey_created", survey_id=str(survey.id), subject=principal.subject)
    return survey


async def get_survey(
    session: AsyncSession, principal: Principal, survey_id: UUID
) -> tuple[repo.SurveyRow, list]:
    survey = await repo.get_survey(session, survey_id)
    if survey is None:
        raise ResourceNotFoundError("Survey not found.")
    _require_survey_visibility(principal, survey)
    return survey, await repo.list_survey_points(session, survey_id)


async def add_survey_points(
    session: AsyncSession,
    principal: Principal,
    survey_id: UUID,
    expected_version: int,
    points: list[dict[str, Any]],
) -> tuple[repo.SurveyRow, list]:
    """Append captured points. Only the assigned surveyor may capture."""
    async with session.begin():
        survey = await repo.get_survey(session, survey_id, for_update=True)
        if survey is None:
            raise ResourceNotFoundError("Survey not found.")
        if survey.assigned_surveyor_subject != principal.subject:
            raise AuthorizationError(
                "Only the assigned surveyor may capture points for this survey."
            )
        if survey.status not in ("ASSIGNED", "IN_PROGRESS"):
            raise RecordConflictError(
                "invalid_state", f"The survey is {survey.status} and no longer accepts points."
            )
        if survey.version != expected_version:
            raise RecordConflictError(
                "survey_version_conflict",
                "Survey changed elsewhere. Refresh before retrying.",
                details={"currentVersion": survey.version},
            )
        sequences = [p["sequence"] for p in points]
        if len(set(sequences)) != len(sequences):
            raise RecordConflictError(
                "duplicate_point_sequence", "Point sequence numbers must be unique."
            )
        await _guarded(session, repo.insert_survey_points(session, survey_id, points))
        await repo.refresh_survey_draft(session, survey_id)
        refreshed = await repo.get_survey(session, survey_id)
        stored = await repo.list_survey_points(session, survey_id)
    assert refreshed is not None
    logger.info(
        "survey_points_captured",
        survey_id=str(survey_id),
        added=len(points),
        total=len(stored),
        subject=principal.subject,
    )
    return refreshed, stored


async def validate_survey_draft(
    session: AsyncSession, settings: Settings, principal: Principal, survey_id: UUID
) -> ValidationReport:
    """Run the pipeline on the survey's draft polygon, against the active register."""
    survey, _points = await get_survey(session, principal, survey_id)
    return await gis_service(settings).validate(
        session, survey.draft_geometry, exclude_parcel_id=survey.parcel_id
    )
