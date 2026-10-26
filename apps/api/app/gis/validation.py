"""GisValidationService: the authoritative server-side geometry pipeline.

ADR-0002 routes every measurement through this one service. It orchestrates;
PostGIS decides. Python performs only structural checks on the submitted GeoJSON
(type, nesting, ring closure, coordinate ranges): those describe the payload, not
spatial truth. Validity, self-intersection, area, perimeter, centroid,
relationships and adjacency all come from PostGIS.

Pipeline (each step is reported, in order):

  1  geometry_present
  2  geometry_type            Polygon input (promoted to ADR-0002 MultiPolygon storage)
  3  storage_crs              GeoJSON is WGS 84 (RFC 7946); any other declared CRS is refused
  4  structure                numeric [lon, lat] positions, ranges, vertex limit
  5  minimum_points           >= 3 distinct positions per ring (4 with closure)
  6  ring_closed              first position == last position, every ring
  7  geometry_valid           ST_IsValid
  8  no_self_intersection     ST_IsValidReason classification
  9  non_zero_area            area in the measurement CRS > 0
 10  measurement_zone         centroid longitude inside the configured zone
 11  metric_area              ST_Area(ST_Transform(g, measurement_srid))
 12  metric_perimeter         ST_Perimeter(ST_Transform(g, measurement_srid))
 13  duplicate_check          ST_Equals, then intersection-over-union
 14  overlap_check            ST_Relate interior test behind the && index probe

Relationships are spatial FACTS (CLEAR, TOUCHING, OVERLAP, CONTAINED, CONTAINS,
NEAR_DUPLICATE, DUPLICATE). They carry no legal conclusion.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.authz.context import ScopeSet, scope_sql
from app.gis.crs import WGS84_SRID, MeasurementCrs

# PR2-M1: adjacency AND visibility (active statuses) AND the caller's jurisdiction, all
# in one query. Static SQL: scope_sql() emits fixed column expressions and bound arrays.
_ADJACENT_SCOPE = scope_sql("n.district_id", "n.community_id", "nc.administrative_area_id")
_ADJACENT_SQL = text(
    f"""
    SELECT n.id, n.parcel_ref,
           round(ST_Length(ST_Transform(
               ST_Intersection(ST_Boundary(p.geometry), ST_Boundary(n.geometry)),
               CAST(:msrid AS integer)))::numeric, 2) AS shared_m
      FROM parcels p
      JOIN parcels n
        ON n.id <> p.id
       AND n.geometry && p.geometry
       AND ST_Touches(n.geometry, p.geometry)
      LEFT JOIN communities nc ON nc.id = n.community_id
     WHERE p.id = CAST(:parcel_id AS uuid)
       AND n.status = ANY(CAST(:active AS text[]))
       AND {_ADJACENT_SCOPE}
     ORDER BY n.parcel_ref
    """  # noqa: S608 - _ADJACENT_SCOPE is a constant fragment; values are bound
)

#: Statuses that participate in the register's spatial-integrity rule.
ACTIVE_PARCEL_STATUSES = ("PROVISIONAL", "REGISTERED")

_ACCEPTED_CRS_NAMES = frozenset(
    {
        "EPSG:4326",
        "urn:ogc:def:crs:EPSG::4326",
        "urn:ogc:def:crs:OGC:1.3:CRS84",
        "urn:ogc:def:crs:OGC::CRS84",
        "CRS84",
    }
)


class StepStatus(StrEnum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class Relationship(StrEnum):
    """Spatial relationship of a candidate geometry to one existing parcel."""

    CLEAR = "CLEAR"
    TOUCHING = "TOUCHING"
    OVERLAP = "OVERLAP"
    CONTAINED = "CONTAINED"  # candidate lies within the existing parcel
    CONTAINS = "CONTAINS"  # candidate covers the existing parcel
    NEAR_DUPLICATE = "NEAR_DUPLICATE"
    DUPLICATE = "DUPLICATE"

    @property
    def severity(self) -> int:
        return _SEVERITY[self]

    @property
    def is_conflict(self) -> bool:
        """Interior intersection with an active parcel. Touching is not a conflict."""
        return self not in (Relationship.CLEAR, Relationship.TOUCHING)


_SEVERITY = {
    Relationship.CLEAR: 0,
    Relationship.TOUCHING: 1,
    Relationship.OVERLAP: 2,
    Relationship.CONTAINS: 3,
    Relationship.CONTAINED: 3,
    Relationship.NEAR_DUPLICATE: 4,
    Relationship.DUPLICATE: 5,
}

STEP_NAMES = (
    "geometry_present",
    "geometry_type",
    "storage_crs",
    "structure",
    "minimum_points",
    "ring_closed",
    "geometry_valid",
    "no_self_intersection",
    "non_zero_area",
    "measurement_zone",
    "metric_area",
    "metric_perimeter",
    "duplicate_check",
    "overlap_check",
)


@dataclass(slots=True)
class StepResult:
    step: int
    name: str
    status: StepStatus
    detail: str | None = None


@dataclass(frozen=True, slots=True)
class Measurement:
    area_sqm: Decimal
    perimeter_m: Decimal
    measurement_srid: int
    centroid_lon: float
    centroid_lat: float


@dataclass(frozen=True, slots=True)
class ParcelRelation:
    parcel_id: UUID
    parcel_ref: str
    relationship: Relationship
    overlap_area_sqm: Decimal | None
    overlap_pct_of_existing: Decimal | None
    intersection_over_union: Decimal | None
    shared_boundary_m: Decimal | None


@dataclass(slots=True)
class ValidationFailure:
    code: str
    message: str
    step: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ValidationReport:
    storage_srid: int
    measurement_srid: int
    steps: list[StepResult] = field(default_factory=list)
    failure: ValidationFailure | None = None
    measurement: Measurement | None = None
    relations: list[ParcelRelation] = field(default_factory=list)
    #: Canonical GeoJSON as PostGIS parsed it (SRID 4326), when parsing succeeded.
    canonical_geojson: str | None = None
    #: The 2-D GeoJSON actually sent to PostGIS (altitude and extra members stripped).
    submitted_geojson: str | None = None

    @property
    def geometry_valid(self) -> bool:
        return self.failure is None and self.measurement is not None

    @property
    def spatial_status(self) -> Relationship:
        if not self.relations:
            return Relationship.CLEAR
        return max((r.relationship for r in self.relations), key=lambda r: r.severity)

    @property
    def has_conflicts(self) -> bool:
        return any(r.relationship.is_conflict for r in self.relations)


class _Stop(Exception):
    """Internal control flow: the pipeline stopped at a failing step. Never escapes."""


class GisValidationService:
    """Run the pipeline against live PostGIS. Stateless apart from configuration."""

    def __init__(
        self, crs: MeasurementCrs, *, near_duplicate_iou: float, max_vertices: int
    ) -> None:
        self._crs = crs
        self._near_duplicate_iou = near_duplicate_iou
        self._max_vertices = max_vertices

    @property
    def crs(self) -> MeasurementCrs:
        return self._crs

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    async def validate(
        self,
        db: AsyncSession | AsyncConnection,
        geometry: Any,
        *,
        exclude_parcel_id: UUID | None = None,
        check_relationships: bool = True,
    ) -> ValidationReport:
        report = ValidationReport(
            storage_srid=self._crs.storage_srid, measurement_srid=self._crs.measurement_srid
        )
        steps = iter(enumerate(STEP_NAMES, start=1))

        def passed(detail: str | None = None) -> None:
            number, name = next(steps)
            report.steps.append(StepResult(number, name, StepStatus.PASSED, detail))

        def mark(status: StepStatus, detail: str | None = None) -> None:
            """Record a step outcome without stopping (used before a later fail)."""
            number, name = next(steps)
            report.steps.append(StepResult(number, name, status, detail))

        def fail(code: str, message: str, detail: str | None = None, **details: Any) -> None:
            number, name = next(steps)
            report.steps.append(StepResult(number, name, StepStatus.FAILED, detail or message))
            report.failure = ValidationFailure(code, message, name, dict(details))
            for remaining_number, remaining_name in steps:
                report.steps.append(
                    StepResult(remaining_number, remaining_name, StepStatus.SKIPPED)
                )
            raise _Stop

        try:
            rings = self._structural_checks(geometry, passed, fail)
            await self._spatial_checks(db, rings, report, passed, mark, fail)
            if check_relationships:
                await self._relationship_checks(db, report, exclude_parcel_id, passed)
            else:
                for number, name in steps:
                    report.steps.append(
                        StepResult(
                            number, name, StepStatus.SKIPPED, "Relationship checks not requested."
                        )
                    )
        except _Stop:
            pass
        return report

    async def adjacent_parcels(
        self, db: AsyncSession | AsyncConnection, parcel_id: UUID, *, scope: ScopeSet
    ) -> list[ParcelRelation]:
        """Active parcels whose boundary touches this parcel AND lie inside `scope`.

        Spatial fact only. PR2-M1: the caller's jurisdiction is part of the query, so a
        neighbour outside it is never read, counted or returned (an empty scope returns
        nothing). The scope is required: there is no unscoped variant.
        """
        rows = await db.execute(
            _ADJACENT_SQL,
            {
                "msrid": self._crs.measurement_srid,
                "parcel_id": str(parcel_id),
                "active": list(ACTIVE_PARCEL_STATUSES),
                **scope.sql_params(),
            },
        )
        return [
            ParcelRelation(
                parcel_id=row.id,
                parcel_ref=row.parcel_ref,
                relationship=Relationship.TOUCHING,
                overlap_area_sqm=None,
                overlap_pct_of_existing=None,
                intersection_over_union=None,
                shared_boundary_m=row.shared_m,
            )
            for row in rows
        ]

    # ------------------------------------------------------------------
    # Steps 1-6: structure of the payload (not spatial truth)
    # ------------------------------------------------------------------
    def _structural_checks(self, geometry: Any, passed: Any, fail: Any) -> list[list[list[float]]]:
        if geometry is None or (isinstance(geometry, dict) and not geometry):
            fail("geometry_missing", "A geometry is required.")
        passed()

        if not isinstance(geometry, dict) or geometry.get("type") != "Polygon":
            found = geometry.get("type") if isinstance(geometry, dict) else type(geometry).__name__
            fail(
                "geometry_wrong_type",
                "A parcel submission must be a GeoJSON Polygon; the database promotes it to canonical "
                "MultiPolygon storage.",
                f"Received {found!s:.40}.",
                receivedType=str(found)[:40],
            )
        passed("Polygon")

        crs = geometry.get("crs")
        if crs is not None:
            props = crs.get("properties") if isinstance(crs, dict) else None
            name = props.get("name") if isinstance(props, dict) else None
            if name not in _ACCEPTED_CRS_NAMES:
                fail(
                    "geometry_wrong_srid",
                    "Geometry must be WGS 84 longitude/latitude (EPSG:4326).",
                    f"Declared CRS {name!s:.60} is not accepted.",
                )
        passed(f"EPSG:{WGS84_SRID}")

        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, list) or not coordinates:
            fail("geometry_malformed", "Polygon coordinates must be a non-empty list of rings.")
        vertex_count = 0
        rings: list[list[list[float]]] = []
        for ring_index, ring in enumerate(coordinates):
            if not isinstance(ring, list) or not ring:
                fail("geometry_malformed", f"Ring {ring_index} is not a list of positions.")
            parsed_ring: list[list[float]] = []
            for position in ring:
                if (
                    not isinstance(position, list)
                    or len(position) not in (2, 3)
                    or not all(
                        isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
                        for v in position
                    )
                ):
                    fail("geometry_malformed", f"Ring {ring_index} contains a malformed position.")
                lon, lat = float(position[0]), float(position[1])
                if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
                    fail(
                        "geometry_malformed",
                        "Positions must be [longitude, latitude] within WGS 84 ranges.",
                    )
                parsed_ring.append([lon, lat])
            vertex_count += len(parsed_ring)
            rings.append(parsed_ring)
        if vertex_count > self._max_vertices:
            fail(
                "geometry_too_complex",
                f"A parcel boundary may have at most {self._max_vertices} vertices.",
                vertexCount=vertex_count,
            )
        passed(f"{len(rings)} ring(s), {vertex_count} position(s)")

        for ring_index, ring in enumerate(rings):
            distinct = {tuple(p) for p in ring}
            if len(ring) < 4 or len(distinct) < 3:
                fail(
                    "geometry_too_few_points",
                    "Each ring needs at least three distinct boundary points.",
                    f"Ring {ring_index} has {len(distinct)} distinct position(s).",
                    ring=ring_index,
                )
        passed()

        for ring_index, ring in enumerate(rings):
            if ring[0] != ring[-1]:
                fail(
                    "geometry_ring_not_closed",
                    "Each ring must end at its starting position.",
                    f"Ring {ring_index} is open.",
                    ring=ring_index,
                )
        passed()
        return rings

    # ------------------------------------------------------------------
    # Steps 7-12: PostGIS validity, area, zone guard, measurement
    # ------------------------------------------------------------------
    async def _spatial_checks(
        self,
        db: AsyncSession | AsyncConnection,
        rings: list[list[list[float]]],
        report: ValidationReport,
        passed: Any,
        mark: Any,
        fail: Any,
    ) -> None:
        # Only the type and the 2-D coordinates reach PostGIS. Altitude is not
        # part of a cadastral boundary and any extra GeoJSON members are dropped.
        geojson = json.dumps({"type": "Polygon", "coordinates": rings}, separators=(",", ":"))
        report.submitted_geojson = geojson
        row = (
            await db.execute(
                text(
                    """
                    WITH g AS (
                        SELECT ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj AS text)), CAST(:srid AS integer)) AS geom
                    )
                    SELECT ST_IsValid(geom)                         AS is_valid,
                           ST_IsValidReason(geom)                   AS reason,
                           ST_AsGeoJSON((ST_IsValidDetail(geom)).location) AS location,
                           ST_Area(geom)                            AS degree_area,
                           -- Classification only (ADR-0002 §8): a repaired
                           -- shape is NEVER accepted, it only tells a collapsed
                           -- ring (no area at all) from a crossing boundary.
                           CASE WHEN ST_IsValid(geom) THEN NULL
                                ELSE ST_Area(ST_MakeValid(geom)) END AS repaired_area,
                           ST_X(ST_Centroid(geom))                  AS centroid_lon,
                           ST_Y(ST_Centroid(geom))                  AS centroid_lat,
                           ST_AsGeoJSON(geom)                       AS canonical
                      FROM g
                    """
                ),
                {"gj": geojson, "srid": self._crs.storage_srid},
            )
        ).one()
        report.canonical_geojson = row.canonical

        # Steps 7-9. Whether a ring encloses any area at all does not depend on
        # the CRS, so it is decided here in storage coordinates. The metric
        # VALUE is computed only after the zone guard (steps 10-12).
        if not row.is_valid:
            location = json.loads(row.location)["coordinates"] if row.location else None
            reason = str(row.reason or "invalid")
            if not row.repaired_area:
                mark(StepStatus.FAILED, f"ST_IsValid = false: {reason}")
                mark(StepStatus.SKIPPED, "Not applicable to a collapsed boundary.")
                fail(
                    "geometry_zero_area",
                    "The boundary encloses no area (collinear or collapsed points).",
                    reason,
                )
            if "self-intersection" in reason.lower() or "self intersection" in reason.lower():
                mark(StepStatus.FAILED, f"ST_IsValid = false: {reason}")
                fail(
                    "geometry_self_intersecting",
                    "The boundary crosses itself.",
                    reason,
                    location=location,
                )
            fail("geometry_invalid", "The geometry is not valid.", reason, location=location)
        passed("ST_IsValid = true")
        passed("ST_IsValidReason = Valid Geometry")
        if not row.degree_area or row.degree_area <= 0:
            fail("geometry_zero_area", "The boundary encloses no area.")
        passed("Encloses a non-zero area")

        if not self._crs.contains_longitude(float(row.centroid_lon)):
            fail(
                "geometry_outside_measurement_zone",
                (
                    f"The geometry's centroid (longitude {float(row.centroid_lon):.4f}) lies outside the "
                    f"PR1 measurement zone [{self._crs.zone_min_lon}, {self._crs.zone_max_lon}) for "
                    f"{self._crs.label}. It is refused rather than measured in the wrong zone (ADR-0009)."
                ),
                measurementSrid=self._crs.measurement_srid,
                zoneMinLon=self._crs.zone_min_lon,
                zoneMaxLon=self._crs.zone_max_lon,
            )

        measured = (
            await db.execute(
                text(
                    """
                    WITH g AS (
                        SELECT ST_Transform(
                                   ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj AS text)), CAST(:srid AS integer)),
                                   CAST(:msrid AS integer)) AS projected
                    )
                    SELECT round(ST_Area(projected)::numeric, 2)      AS area_sqm,
                           round(ST_Perimeter(projected)::numeric, 2) AS perimeter_m
                      FROM g
                    """
                ),
                {
                    "gj": geojson,
                    "srid": self._crs.storage_srid,
                    "msrid": self._crs.measurement_srid,
                },
            )
        ).one()
        passed(f"Centroid longitude {float(row.centroid_lon):.6f} inside {self._crs.label} zone")
        if measured.area_sqm is None or measured.area_sqm <= 0:
            fail("geometry_zero_area", "The boundary encloses less than 0.01 m².")
        passed(f"{measured.area_sqm} m² in {self._crs.label}")
        if measured.perimeter_m is None or measured.perimeter_m <= 0:
            fail("geometry_zero_perimeter", "The boundary has no measurable perimeter.")
        passed(f"{measured.perimeter_m} m in {self._crs.label}")

        report.measurement = Measurement(
            area_sqm=measured.area_sqm,
            perimeter_m=measured.perimeter_m,
            measurement_srid=self._crs.measurement_srid,
            centroid_lon=float(row.centroid_lon),
            centroid_lat=float(row.centroid_lat),
        )

    # ------------------------------------------------------------------
    # Steps 13-14: relationships with active parcels
    # ------------------------------------------------------------------
    async def _relationship_checks(
        self,
        db: AsyncSession | AsyncConnection,
        report: ValidationReport,
        exclude_parcel_id: UUID | None,
        passed: Any,
    ) -> None:
        rows = await db.execute(
            text(
                """
                WITH c AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj AS text)), 4326) AS g)
                SELECT p.id, p.parcel_ref,
                       ST_Equals(p.geometry, c.g)                  AS is_equal,
                       ST_Within(c.g, p.geometry)                  AS candidate_within,
                       ST_Contains(c.g, p.geometry)                AS candidate_contains,
                       ST_Relate(p.geometry, c.g, 'T********')     AS interiors_meet,
                       ST_Touches(p.geometry, c.g)                 AS touches,
                       ST_Area(ST_Transform(p.geometry, CAST(:msrid AS integer))) AS existing_area,
                       CASE WHEN ST_Relate(p.geometry, c.g, 'T********') THEN
                           ST_Area(ST_Transform(ST_Intersection(p.geometry, c.g), CAST(:msrid AS integer)))
                       END AS overlap_area,
                       CASE WHEN ST_Relate(p.geometry, c.g, 'T********') THEN
                           ST_Area(ST_Transform(ST_Union(p.geometry, c.g), CAST(:msrid AS integer)))
                       END AS union_area,
                       CASE WHEN ST_Touches(p.geometry, c.g) THEN
                           ST_Length(ST_Transform(
                               ST_Intersection(ST_Boundary(p.geometry), ST_Boundary(c.g)),
                               CAST(:msrid AS integer)))
                       END AS shared_boundary
                  FROM parcels p, c
                 WHERE p.status = ANY(CAST(:active AS text[]))
                   AND p.geometry && c.g
                   AND ST_Intersects(p.geometry, c.g)
                   AND (CAST(:exclude AS uuid) IS NULL OR p.id <> CAST(:exclude AS uuid))
                 ORDER BY p.parcel_ref
                """
            ),
            {
                # The exact submitted coordinates, not the 9-decimal canonical
                # rendering, so ST_Equals compares like with like.
                "gj": report.submitted_geojson,
                "msrid": self._crs.measurement_srid,
                "active": list(ACTIVE_PARCEL_STATUSES),
                "exclude": str(exclude_parcel_id) if exclude_parcel_id else None,
            },
        )

        for row in rows:
            iou: Decimal | None = None
            overlap: Decimal | None = None
            pct: Decimal | None = None
            if row.interiors_meet and row.union_area:
                overlap = _dec(row.overlap_area)
                iou = _dec(row.overlap_area / row.union_area, 4)
                pct = (
                    _dec(100.0 * row.overlap_area / row.existing_area, 2)
                    if row.existing_area
                    else None
                )

            if row.is_equal:
                relationship = Relationship.DUPLICATE
            elif (
                row.interiors_meet
                and iou is not None
                and iou >= Decimal(str(self._near_duplicate_iou))
            ):
                relationship = Relationship.NEAR_DUPLICATE
            elif row.candidate_within:
                relationship = Relationship.CONTAINED
            elif row.candidate_contains:
                relationship = Relationship.CONTAINS
            elif row.interiors_meet:
                relationship = Relationship.OVERLAP
            elif row.touches:
                relationship = Relationship.TOUCHING
            else:  # pragma: no cover - ST_Intersects implies one of the above
                continue

            report.relations.append(
                ParcelRelation(
                    parcel_id=row.id,
                    parcel_ref=row.parcel_ref,
                    relationship=relationship,
                    overlap_area_sqm=overlap,
                    overlap_pct_of_existing=pct,
                    intersection_over_union=iou,
                    shared_boundary_m=_dec(row.shared_boundary)
                    if row.shared_boundary is not None
                    else None,
                )
            )

        duplicates = [
            r
            for r in report.relations
            if r.relationship in (Relationship.DUPLICATE, Relationship.NEAR_DUPLICATE)
        ]
        passed(
            f"{len(duplicates)} duplicate/near-duplicate (ST_Equals; IoU >= {self._near_duplicate_iou})"
        )
        conflicts = [r for r in report.relations if r.relationship.is_conflict]
        touching = [r for r in report.relations if r.relationship is Relationship.TOUCHING]
        passed(f"{len(conflicts)} interior conflict(s), {len(touching)} touching")


def _dec(value: float | Decimal, places: int = 2) -> Decimal:
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-places))


def _num(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def report_to_dict(report: ValidationReport) -> dict[str, Any]:
    """A stable, JSON-safe record of a validation run (stored with M6 decisions).

    Contains spatial facts and parcel references only: no owner or personal data.
    """
    measurement = report.measurement
    return {
        "geometryValid": report.geometry_valid,
        "storageSrid": report.storage_srid,
        "measurementSrid": report.measurement_srid,
        "spatialStatus": report.spatial_status.value,
        "hasConflicts": report.has_conflicts,
        "failure": (
            {
                "code": report.failure.code,
                "message": report.failure.message,
                "step": report.failure.step,
            }
            if report.failure
            else None
        ),
        "measurement": (
            {
                "areaSqm": float(measurement.area_sqm),
                "perimeterM": float(measurement.perimeter_m),
                "measurementSrid": measurement.measurement_srid,
                "centroid": [measurement.centroid_lon, measurement.centroid_lat],
            }
            if measurement
            else None
        ),
        "relationships": [
            {
                "parcelId": str(r.parcel_id),
                "parcelRef": r.parcel_ref,
                "relationship": r.relationship.value,
                "overlapAreaSqm": _num(r.overlap_area_sqm),
                "sharedBoundaryM": _num(r.shared_boundary_m),
            }
            for r in report.relations
        ],
        "steps": [{"name": s.name, "status": s.status.value} for s in report.steps],
    }
