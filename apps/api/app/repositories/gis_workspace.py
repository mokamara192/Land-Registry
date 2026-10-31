"""PR2-M3 GIS QA workspace and parcel status history: SQL only (read-only).

Every neighbour or overlap query carries the caller's jurisdiction IN SQL, so a parcel
outside it is never read, counted or returned. Boundary history comes from the
authoritative, append-only `parcel_geometry_versions`; its hash is computed on read with
the anchor algorithm (SHA-256/EWKB-NDR/SRID4326, ADR-0022 C-8). Nothing here writes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet, scope_sql
from app.gis.validation import ACTIVE_PARCEL_STATUSES


@dataclass(frozen=True, slots=True)
class GeometryVersionRow:
    id: UUID
    version_no: int
    recorded_at: datetime
    area_sqm: Decimal
    perimeter_m: Decimal
    measurement_srid: int
    source_survey_id: UUID | None
    geometry_sha256: str
    geometry: dict[str, Any]


@dataclass(frozen=True, slots=True)
class StatusHistoryRow:
    id: UUID
    from_status: str | None
    to_status: str
    effective_at: datetime | None
    recorded_at: datetime
    actor_subject: str
    origin: str
    note: str | None


@dataclass(frozen=True, slots=True)
class NearbyRow:
    id: UUID
    parcel_ref: str
    status: str
    relationship: str  # TOUCHING | OVERLAP | NEARBY
    geometry: dict[str, Any]


async def geometry_history(session: AsyncSession, parcel_id: UUID) -> list[GeometryVersionRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, version_no, recorded_at, area_sqm, perimeter_m, measurement_srid,
                   source_survey_id,
                   encode(sha256(ST_AsEWKB(geometry, 'NDR')), 'hex') AS geometry_sha256,
                   ST_AsGeoJSON(geometry, 9) AS geometry
              FROM parcel_geometry_versions WHERE parcel_id = CAST(:p AS uuid)
             ORDER BY version_no
            """
        ),
        {"p": str(parcel_id)},
    )
    return [
        GeometryVersionRow(
            r.id,
            r.version_no,
            r.recorded_at,
            r.area_sqm,
            r.perimeter_m,
            r.measurement_srid,
            r.source_survey_id,
            r.geometry_sha256,
            json.loads(r.geometry),
        )
        for r in rows
    ]


async def live_geometry_sha256(session: AsyncSession, parcel_id: UUID) -> str | None:
    found: str | None = (
        await session.execute(
            text(
                "SELECT encode(sha256(ST_AsEWKB(geometry, 'NDR')), 'hex') FROM parcels "
                "WHERE id = CAST(:p AS uuid)"
            ),
            {"p": str(parcel_id)},
        )
    ).scalar_one_or_none()
    return found


async def status_history(session: AsyncSession, parcel_id: UUID) -> list[StatusHistoryRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, from_status, to_status, effective_at, recorded_at, actor_subject,
                   origin, note
              FROM parcel_status_history WHERE parcel_id = CAST(:p AS uuid)
             ORDER BY recorded_at, id
            """
        ),
        {"p": str(parcel_id)},
    )
    return [StatusHistoryRow(*r) for r in rows]


_NEARBY_SCOPE = scope_sql("n.district_id", "n.community_id", "nc.administrative_area_id")
_NEARBY_SQL = f"""
    SELECT n.id, n.parcel_ref, n.status,
           CASE WHEN ST_Relate(n.geometry, t.geometry, 'T********') THEN 'OVERLAP'
                WHEN ST_Touches(n.geometry, t.geometry) THEN 'TOUCHING'
                ELSE 'NEARBY' END AS relationship,
           ST_AsGeoJSON(n.geometry, 9) AS geometry
      FROM parcels t
      JOIN parcels n
        ON n.id <> t.id
       AND n.geometry && ST_Expand(t.geometry, CAST(:margin AS double precision))
      LEFT JOIN communities nc ON nc.id = n.community_id
     WHERE t.id = CAST(:p AS uuid)
       AND n.status = ANY(CAST(:active AS text[]))
       AND {_NEARBY_SCOPE}
     ORDER BY n.parcel_ref
     LIMIT :limit
"""  # noqa: S608 - static scope fragment; values are bound


async def nearby_parcels(
    session: AsyncSession,
    parcel_id: UUID,
    scope: ScopeSet,
    *,
    margin_deg: float = 0.002,
    limit: int = 50,
) -> list[NearbyRow]:
    """Active parcels around a parcel, ONLY inside `scope` (an empty scope returns none)."""
    rows = await session.execute(
        text(_NEARBY_SQL),
        {
            "p": str(parcel_id),
            "margin": margin_deg,
            "active": list(ACTIVE_PARCEL_STATUSES),
            "limit": limit,
            **scope.sql_params(),
        },
    )
    return [
        NearbyRow(r.id, r.parcel_ref, r.status, r.relationship, json.loads(r.geometry))
        for r in rows
    ]


async def active_restriction_count(session: AsyncSession, parcel_id: UUID) -> int:
    """ACTIVE restriction rights recorded on the parcel (PR2-M2; RECORDED ONLY)."""
    return int(
        (
            await session.execute(
                text(
                    """
                    SELECT count(*) FROM land_rights r JOIN right_types t ON t.code = r.right_type_code
                     WHERE r.parcel_id = CAST(:p AS uuid) AND t.is_restriction
                       AND r.status = 'ACTIVE'
                    """
                ),
                {"p": str(parcel_id)},
            )
        ).scalar_one()
    )
