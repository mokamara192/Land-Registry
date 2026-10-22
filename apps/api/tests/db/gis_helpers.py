"""Geometry builders for the real-PostGIS test suites."""

from __future__ import annotations

import json
from typing import Any

from app.db.seed import CELL, WAR_ORIGIN, WAU_ORIGIN, square
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

__all__ = ["CELL", "WAR_ORIGIN", "WAU_ORIGIN", "insert_parcel", "polygon", "square", "utm_square"]


def polygon(*rings: list[list[float]]) -> dict[str, Any]:
    return {"type": "Polygon", "coordinates": [list(r) for r in rings]}


async def utm_square(
    conn: AsyncConnection, easting: float, northing: float, side_m: float
) -> dict[str, Any]:
    """A square defined EXACTLY in UTM 28N metres, expressed in EPSG:4326.

    Its true area and perimeter are known independently of the code under test
    (side_m**2 and 4*side_m), which is what makes the measurement assertions
    meaningful rather than circular.
    """
    geojson = (
        await conn.execute(
            text(
                "SELECT ST_AsGeoJSON(ST_Transform(ST_MakeEnvelope(:e, :n, :e2, :n2, 32628), 4326), 15)"
            ),
            {"e": easting, "n": northing, "e2": easting + side_m, "n2": northing + side_m},
        )
    ).scalar_one()
    return json.loads(geojson)


async def insert_parcel(
    conn: AsyncConnection,
    ref: str,
    geometry: dict[str, Any],
    *,
    district: str = "WAU",
    status: str = "PROVISIONAL",
    msrid: int = 32628,
) -> Any:
    return (
        await conn.execute(
            text(
                """
                INSERT INTO parcels (parcel_ref, district_id, geometry, measurement_srid, status,
                                     data_origin, created_by_subject)
                SELECT :ref, d.id, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326)), :msrid, :status,
                       'SYNTHETIC_TEST', 'test'
                  FROM districts d WHERE d.code = :district
                RETURNING id
                """
            ),
            {
                "ref": ref,
                "g": json.dumps(geometry),
                "msrid": msrid,
                "status": status,
                "district": district,
            },
        )
    ).scalar_one()
