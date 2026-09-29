"""Bounded GeoJSON interchange; no implied survey accuracy or cadastral CRS approval."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Number = Annotated[float, Field(strict=True, allow_inf_nan=False)]
Position = tuple[Number, Number]
Ring = Annotated[list[Position], Field(min_length=4, max_length=500)]
PolygonCoordinates = Annotated[list[Ring], Field(min_length=1, max_length=16)]
Version = Annotated[str, Field(strict=True, pattern=r"^(0|[1-9][0-9]{0,18})$")]


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Geometry(ClosedModel):
    type: Literal["Polygon", "MultiPolygon"]
    coordinates: (
        PolygonCoordinates | Annotated[list[PolygonCoordinates], Field(min_length=1, max_length=16)]
    )

    @model_validator(mode="after")
    def bounded_geometry(self):
        # Shape must match the declared type; reject coercion into a different nesting depth.
        parts = [self.coordinates] if self.type == "Polygon" else self.coordinates
        positions = []
        for polygon in parts:
            for ring in polygon:
                if not isinstance(ring, list) or len(ring) < 4 or ring[0] != ring[-1]:
                    raise ValueError("Polygon rings must be closed")
                for point in ring:
                    if not isinstance(point, tuple) or len(point) != 2:
                        raise ValueError("Geometry type and coordinate nesting differ")
                    x, y = point
                    if not -180 <= x <= 180 or not -85 <= y <= 85:
                        raise ValueError("Coordinates exceed the preparation envelope")
                    positions.append(point)
        if not positions or len(positions) > 500:
            raise ValueError("Geometry vertex budget exceeded")
        xs, ys = zip(*positions, strict=True)
        if max(xs) - min(xs) > 1 or max(ys) - min(ys) > 1:
            raise ValueError("Geometry exceeds the preparation envelope")
        return self


class Command(ClosedModel):
    operationId: UUID
    expectedVersion: Version
    policyVersionId: UUID
    manifestId: UUID


class WriteParcel(Command):
    jurisdictionId: UUID
    landUseTypeId: UUID | None = None
    geometry: Geometry


class CreateParcel(WriteParcel):
    parcelId: UUID


class AnalyzeGeometry(ClosedModel):
    jurisdictionId: UUID
    geometry: Geometry
    comparison: Geometry | None = None


class Result(BaseModel):
    success: Literal[True]
    data: dict = Field(
        description="Private allowlisted parcel, history, analysis or GeoJSON result."
    )
    correlationId: UUID
