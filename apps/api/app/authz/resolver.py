"""Resolve where a protected resource is (ADR-0019).

One query per resource kind, all static SQL with bound parameters. The administrative
area is taken from the resource's community (no new columns on PR1 tables in PR2-M1).

`resolve` returns None when the resource does not exist, so the endpoint can answer
with its own 404; a resource that exists but has no district resolves to a
`Jurisdiction` with `district_id=None`, which only NATIONAL scope covers.
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction


class ResourceKind(StrEnum):
    APPLICATION = "application"
    SURVEY = "survey"
    PARCEL = "parcel"
    TRANSFER = "transfer"
    CERTIFICATE = "certificate"
    #: PR2-M2: a group is where it was registered (district, optional community).
    LANDHOLDING_GROUP = "landholding_group"
    #: PR2-M2: a right (or restriction) is where its parcel is.
    LAND_RIGHT = "land_right"


_SQL: dict[ResourceKind, str] = {
    # A citizen's unsubmitted application does not exist for staff (PR1: 404), so it
    # resolves to "not found" and the handler answers 404, never a jurisdiction 403
    # that would confirm the id exists.
    ResourceKind.APPLICATION: """
        SELECT a.district_id, a.community_id, c.administrative_area_id
          FROM registration_applications a
          LEFT JOIN communities c ON c.id = a.community_id
         WHERE a.id = CAST(:id AS uuid)
           AND a.status NOT IN ('DRAFT', 'READY_FOR_SUBMISSION')
    """,
    ResourceKind.SURVEY: """
        SELECT COALESCE(a.district_id, p.district_id) AS district_id,
               COALESCE(a.community_id, p.community_id) AS community_id,
               c.administrative_area_id
          FROM surveys s
          LEFT JOIN registration_applications a ON a.id = s.registration_application_id
          LEFT JOIN parcels p ON p.id = s.parcel_id
          LEFT JOIN communities c ON c.id = COALESCE(a.community_id, p.community_id)
         WHERE s.id = CAST(:id AS uuid)
    """,
    ResourceKind.PARCEL: """
        SELECT p.district_id, p.community_id, c.administrative_area_id
          FROM parcels p
          LEFT JOIN communities c ON c.id = p.community_id
         WHERE p.id = CAST(:id AS uuid)
    """,
    ResourceKind.TRANSFER: """
        SELECT p.district_id, p.community_id, c.administrative_area_id
          FROM ownership_transfers t
          JOIN parcels p ON p.id = t.parcel_id
          LEFT JOIN communities c ON c.id = p.community_id
         WHERE t.id = CAST(:id AS uuid)
    """,
    ResourceKind.CERTIFICATE: """
        SELECT p.district_id, p.community_id, c.administrative_area_id
          FROM certificates x
          JOIN parcels p ON p.id = x.parcel_id
          LEFT JOIN communities c ON c.id = p.community_id
         WHERE x.id = CAST(:id AS uuid)
    """,
    ResourceKind.LANDHOLDING_GROUP: """
        SELECT g.district_id, g.community_id, c.administrative_area_id
          FROM landholding_groups g
          LEFT JOIN communities c ON c.id = g.community_id
         WHERE g.id = CAST(:id AS uuid)
    """,
    ResourceKind.LAND_RIGHT: """
        SELECT p.district_id, p.community_id, c.administrative_area_id
          FROM land_rights r
          JOIN parcels p ON p.id = r.parcel_id
          LEFT JOIN communities c ON c.id = p.community_id
         WHERE r.id = CAST(:id AS uuid)
    """,
}


async def resolve(
    session: AsyncSession, kind: ResourceKind, resource_id: UUID
) -> Jurisdiction | None:
    """The resource's jurisdiction, or None if no such resource exists.

    Runs in its own short transaction so the caller's session is left idle.
    """
    async with session.begin():
        row = (await session.execute(text(_SQL[kind]), {"id": str(resource_id)})).one_or_none()
    if row is None:
        return None
    return Jurisdiction(
        district_id=row.district_id,
        community_id=row.community_id,
        administrative_area_id=row.administrative_area_id,
    )


async def resolve_in_transaction(
    session: AsyncSession, kind: ResourceKind, resource_id: UUID
) -> Jurisdiction | None:
    """As `resolve`, for a caller that already holds an open transaction."""
    row = (await session.execute(text(_SQL[kind]), {"id": str(resource_id)})).one_or_none()
    if row is None:
        return None
    return Jurisdiction(
        district_id=row.district_id,
        community_id=row.community_id,
        administrative_area_id=row.administrative_area_id,
    )
