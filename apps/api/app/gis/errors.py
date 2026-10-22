"""Typed GIS and register errors.

Each carries a stable machine code. Messages are safe for clients: they
describe the submitted geometry, never database internals.
"""

from __future__ import annotations

from fastapi import status

from app.core.errors import DomainError


class GeometryRejectedError(DomainError):
    """The submitted geometry failed the validation pipeline. Maps to 422."""

    code = "geometry_invalid"
    http_status = status.HTTP_422_UNPROCESSABLE_CONTENT
    safe_message = "The geometry is not a valid parcel boundary."

    def __init__(
        self, code: str, message: str, *, details: dict[str, object] | None = None
    ) -> None:
        self.code = code
        super().__init__(message, details=details)


class MeasurementZoneError(GeometryRejectedError):
    """Centroid outside the configured measurement zone (ADR-0002 zone guard)."""

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__("geometry_outside_measurement_zone", message, details=details)


class SpatialConflictError(DomainError):
    """The geometry conflicts with an active parcel. Maps to 409."""

    code = "spatial_conflict"
    http_status = status.HTTP_409_CONFLICT
    safe_message = "The geometry conflicts with an existing active parcel."


class RecordConflictError(DomainError):
    """A uniqueness rule or state rule refused the write. Maps to 409."""

    code = "conflict"
    http_status = status.HTTP_409_CONFLICT
    safe_message = "The request conflicts with the current state of the record."

    def __init__(
        self, code: str, message: str, *, details: dict[str, object] | None = None
    ) -> None:
        self.code = code
        super().__init__(message, details=details)


class ReferenceNotFoundError(DomainError):
    """A referenced record does not exist. Maps to 422 (the request is wrong)."""

    code = "reference_not_found"
    http_status = status.HTTP_422_UNPROCESSABLE_CONTENT
    safe_message = "A referenced record does not exist."


class ResourceNotFoundError(DomainError):
    """The addressed resource does not exist. Maps to 404."""

    code = "not_found"
    http_status = status.HTTP_404_NOT_FOUND
    safe_message = "The requested resource was not found."
