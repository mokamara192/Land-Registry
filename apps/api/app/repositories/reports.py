"""Scope-filtered registry summary counts (PR2-M1 lightweight reporting, PR1 S-14).

Counts only, grouped by district and status. The caller's scope is applied inside
SQL; a district outside it is never counted or named.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet, scope_sql


@dataclass(frozen=True, slots=True)
class CountRow:
    district_code: str | None
    status: str
    count: int


def _rows(result) -> list[CountRow]:  # type: ignore[no-untyped-def]
    return [CountRow(district_code=r.district_code, status=r.status, count=r.n) for r in result]


async def registry_summary(session: AsyncSession, scope: ScopeSet) -> dict[str, list[CountRow]]:
    params = scope.sql_params()
    applications = await session.execute(
        text(
            f"""
            SELECT d.code AS district_code, a.status, count(*) AS n
              FROM registration_applications a
              LEFT JOIN districts d ON d.id = a.district_id
              LEFT JOIN communities c ON c.id = a.community_id
             WHERE {scope_sql("a.district_id", "a.community_id", "c.administrative_area_id")}
             GROUP BY d.code, a.status ORDER BY d.code NULLS LAST, a.status
            """  # noqa: S608 - scope_sql emits static SQL; scope values are bound
        ),
        params,
    )
    parcels = await session.execute(
        text(
            f"""
            SELECT d.code AS district_code, p.status, count(*) AS n
              FROM parcels p
              JOIN districts d ON d.id = p.district_id
              LEFT JOIN communities c ON c.id = p.community_id
             WHERE {scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")}
             GROUP BY d.code, p.status ORDER BY d.code, p.status
            """  # noqa: S608 - scope_sql emits static SQL; scope values are bound
        ),
        params,
    )
    transfers = await session.execute(
        text(
            f"""
            SELECT d.code AS district_code, t.status, count(*) AS n
              FROM ownership_transfers t
              JOIN parcels p ON p.id = t.parcel_id
              JOIN districts d ON d.id = p.district_id
              LEFT JOIN communities c ON c.id = p.community_id
             WHERE {scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")}
             GROUP BY d.code, t.status ORDER BY d.code, t.status
            """  # noqa: S608 - scope_sql emits static SQL; scope values are bound
        ),
        params,
    )
    certificates = await session.execute(
        text(
            f"""
            SELECT d.code AS district_code, x.status, count(*) AS n
              FROM certificates x
              JOIN parcels p ON p.id = x.parcel_id
              JOIN districts d ON d.id = p.district_id
              LEFT JOIN communities c ON c.id = p.community_id
             WHERE {scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")}
             GROUP BY d.code, x.status ORDER BY d.code, x.status
            """  # noqa: S608 - scope_sql emits static SQL; scope values are bound
        ),
        params,
    )
    return {
        "applications": _rows(applications),
        "parcels": _rows(parcels),
        "transfers": _rows(transfers),
        "certificates": _rows(certificates),
    }
