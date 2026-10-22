"""Translate database integrity failures into safe domain errors.

The database is the final authority on integrity: its constraints and triggers
refuse writes that the API's own checks should already have caught. When that
backstop fires, the client receives a stable error code and the name of the
rule that refused the write, never the SQL or the database message.
"""

from __future__ import annotations

from sqlalchemy.exc import DBAPIError

from app.core.errors import DomainError
from app.gis.errors import (
    GeometryRejectedError,
    MeasurementZoneError,
    RecordConflictError,
    ReferenceNotFoundError,
    SpatialConflictError,
)

#: Unique constraints with a meaningful client-facing code.
_UNIQUE_CODES: dict[str, str] = {
    "parcels_parcel_ref_key": "duplicate_parcel_ref",
    "survey_points_survey_sequence_key": "duplicate_point_sequence",
    "surveys_client_survey_uuid_key": "duplicate_client_survey",
    "registration_applications_submission_key": "duplicate_submission_request",
    "application_notifications_submission_once": "duplicate_submission_notification",
    "ownership_interests_one_current_sole_owner": "sole_owner_exists",
}


def pg_attribute(exc: BaseException, name: str) -> str | None:
    """Find an attribute on the driver exception chain (SQLAlchemy wraps asyncpg)."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        value = getattr(current, name, None)
        if isinstance(value, str) and value:
            return value
        current = current.__cause__ or getattr(current, "orig", None)
    return None


def translate_db_error(exc: DBAPIError) -> DomainError | None:
    """Map a database error to a DomainError, or None if it is not a rule violation."""
    sqlstate = pg_attribute(exc, "sqlstate") or pg_attribute(exc, "pgcode")
    constraint = pg_attribute(exc, "constraint_name")
    details: dict[str, object] = {"rule": constraint} if constraint else {}

    if sqlstate == "23505":
        code = _UNIQUE_CODES.get(constraint or "", "duplicate_record")
        return RecordConflictError(
            code, "A record with the same unique value already exists.", details=details
        )
    if sqlstate == "23503":
        return ReferenceNotFoundError("A referenced record does not exist.", details=details)
    if sqlstate == "23P01":
        return SpatialConflictError(
            "The geometry's interior intersects an existing active parcel.", details=details
        )
    if sqlstate == "23514":
        if constraint == "parcels_within_measurement_zone":
            return MeasurementZoneError(
                "The parcel lies outside the configured measurement zone.", details=details
            )
        if constraint in ("parcels_geometry_valid", "parcels_geometry_not_empty"):
            return GeometryRejectedError(
                "geometry_invalid", "The geometry is not valid.", details=details
            )
        return GeometryRejectedError(
            "constraint_violation", "The record violates a data-integrity rule.", details=details
        )
    if sqlstate in ("23502", "22P02", "22023"):
        return GeometryRejectedError(
            "constraint_violation", "The record violates a data-integrity rule.", details=details
        )
    if sqlstate == "55000":
        return RecordConflictError(
            "invalid_state", "The record cannot be changed in its current state.", details=details
        )
    return None
