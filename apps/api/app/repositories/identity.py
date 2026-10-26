"""Bound SQL for accounts, organizations, memberships, scopes and grants (PR2-M1).

No authorisation lives here: callers pass the scope they are allowed to see. Every
statement is static SQL with bound parameters. History is never rewritten: memberships
are ended, scopes and grants revoked, and the database guards refuse anything else.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import Jurisdiction, ScopeSet


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class OrganizationRow:
    id: UUID
    code: str
    name: str
    organization_type: str
    district_id: UUID | None
    district_code: str | None
    is_active: bool


@dataclass(frozen=True, slots=True)
class AccountRow:
    id: UUID
    keycloak_subject: str
    username: str
    display_name: str | None
    account_status: str
    status_changed_at: datetime | None
    status_changed_by_subject: str | None
    status_reason: str | None
    first_seen_at: datetime | None
    last_seen_at: datetime | None
    version: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class MembershipDetailRow:
    id: UUID
    user_account_id: UUID
    organization_id: UUID
    organization_code: str
    organization_name: str
    organization_type: str
    organization_district_id: UUID | None
    organization_district_code: str | None
    role: str
    status: str
    reason: str
    created_by_subject: str
    created_at: datetime
    ended_at: datetime | None
    ended_by_subject: str | None
    end_reason: str | None


@dataclass(frozen=True, slots=True)
class ScopeDetailRow:
    id: UUID
    membership_id: UUID
    scope_level: str
    district_id: UUID | None
    district_code: str | None
    administrative_area_id: UUID | None
    administrative_area_code: str | None
    community_id: UUID | None
    community_code: str | None
    status: str
    reason: str
    created_by_subject: str
    created_at: datetime
    revoked_at: datetime | None
    revoked_by_subject: str | None
    revoke_reason: str | None


@dataclass(frozen=True, slots=True)
class GrantDetailRow:
    id: UUID
    membership_id: UUID
    permission: str
    status: str
    reason: str
    granted_by_subject: str
    granted_at: datetime
    revoked_at: datetime | None
    revoked_by_subject: str | None
    revoke_reason: str | None


@dataclass(frozen=True, slots=True)
class DirectoryRow:
    id: UUID
    username: str
    display_name: str | None
    account_status: str
    last_seen_at: datetime | None
    roles: list[str]
    organizations: list[str]


# ---------------------------------------------------------------------------
# Organizations and reference geography
# ---------------------------------------------------------------------------
_ORG_SELECT = """
    SELECT o.id, o.code, o.name, o.organization_type, o.district_id, d.code AS district_code,
           o.is_active
      FROM organizations o
      LEFT JOIN districts d ON d.id = o.district_id
"""


def _org(r: Any) -> OrganizationRow:
    return OrganizationRow(
        id=r.id,
        code=r.code,
        name=r.name,
        organization_type=r.organization_type,
        district_id=r.district_id,
        district_code=r.district_code,
        is_active=r.is_active,
    )


async def list_organizations(session: AsyncSession) -> list[OrganizationRow]:
    rows = await session.execute(text(_ORG_SELECT + " ORDER BY o.organization_type, o.code"))
    return [_org(r) for r in rows]


async def get_organization(session: AsyncSession, organization_id: UUID) -> OrganizationRow | None:
    row = (
        await session.execute(
            text(_ORG_SELECT + " WHERE o.id = CAST(:id AS uuid)"), {"id": str(organization_id)}
        )
    ).one_or_none()
    return _org(row) if row else None


async def get_organization_by_code(session: AsyncSession, code: str) -> OrganizationRow | None:
    row = (
        await session.execute(text(_ORG_SELECT + " WHERE o.code = :code"), {"code": code})
    ).one_or_none()
    return _org(row) if row else None


async def list_reference_geography(session: AsyncSession) -> dict[str, list[dict[str, Any]]]:
    districts = await session.execute(
        text("SELECT id, code, name FROM districts WHERE is_active ORDER BY code")
    )
    areas = await session.execute(
        text(
            """
            SELECT a.id, a.code, a.name, a.area_type, d.code AS district_code
              FROM administrative_areas a JOIN districts d ON d.id = a.district_id
             ORDER BY d.code, a.code
            """
        )
    )
    communities = await session.execute(
        text(
            """
            SELECT c.id, c.code, c.name, d.code AS district_code, a.code AS area_code
              FROM communities c
              JOIN districts d ON d.id = c.district_id
              LEFT JOIN administrative_areas a ON a.id = c.administrative_area_id
             ORDER BY d.code, c.code
            """
        )
    )
    return {
        "districts": [dict(r._mapping) for r in districts],
        "areas": [dict(r._mapping) for r in areas],
        "communities": [dict(r._mapping) for r in communities],
    }


async def area_district(session: AsyncSession, area_id: UUID) -> UUID | None:
    return (
        await session.execute(
            text("SELECT district_id FROM administrative_areas WHERE id = CAST(:id AS uuid)"),
            {"id": str(area_id)},
        )
    ).scalar_one_or_none()


async def community_district(session: AsyncSession, community_id: UUID) -> UUID | None:
    return (
        await session.execute(
            text("SELECT district_id FROM communities WHERE id = CAST(:id AS uuid)"),
            {"id": str(community_id)},
        )
    ).scalar_one_or_none()


async def district_exists(session: AsyncSession, district_id: UUID) -> bool:
    return bool(
        (
            await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM districts WHERE id = CAST(:id AS uuid))"),
                {"id": str(district_id)},
            )
        ).scalar_one()
    )


async def upsert_organization(
    session: AsyncSession,
    *,
    code: str,
    name: str,
    organization_type: str,
    district_code: str | None,
    parent_code: str | None,
) -> tuple[UUID, bool]:
    """Idempotent synthetic seed of one organization. Returns (id, created)."""
    existing = await get_organization_by_code(session, code)
    if existing is not None:
        return existing.id, False
    new_id = (
        await session.execute(
            text(
                """
                INSERT INTO organizations (code, name, organization_type, district_id, parent_id)
                VALUES (:code, :name, :type,
                        (SELECT id FROM districts WHERE code = CAST(:district AS text)),
                        (SELECT id FROM organizations WHERE code = CAST(:parent AS text)))
                RETURNING id
                """
            ),
            {
                "code": code,
                "name": name,
                "type": organization_type,
                "district": district_code,
                "parent": parent_code,
            },
        )
    ).scalar_one()
    return new_id, True


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
_ACCOUNT_SELECT = """
    SELECT id, keycloak_subject, username, display_name, account_status, status_changed_at,
           status_changed_by_subject, status_reason, first_seen_at, last_seen_at, version,
           created_at
      FROM user_accounts
"""


def _account(r: Any) -> AccountRow:
    return AccountRow(
        id=r.id,
        keycloak_subject=r.keycloak_subject,
        username=r.username,
        display_name=r.display_name,
        account_status=r.account_status,
        status_changed_at=r.status_changed_at,
        status_changed_by_subject=r.status_changed_by_subject,
        status_reason=r.status_reason,
        first_seen_at=r.first_seen_at,
        last_seen_at=r.last_seen_at,
        version=r.version,
        created_at=r.created_at,
    )


async def get_account(
    session: AsyncSession, account_id: UUID, *, for_update: bool = False
) -> AccountRow | None:
    sql = _ACCOUNT_SELECT + " WHERE id = CAST(:id AS uuid)" + (" FOR UPDATE" if for_update else "")
    row = (await session.execute(text(sql), {"id": str(account_id)})).one_or_none()
    return _account(row) if row else None


async def get_account_by_subject(session: AsyncSession, subject: str) -> AccountRow | None:
    row = (
        await session.execute(
            text(_ACCOUNT_SELECT + " WHERE keycloak_subject = :s"), {"s": subject}
        )
    ).one_or_none()
    return _account(row) if row else None


async def ensure_account(
    session: AsyncSession, *, subject: str, username: str, display_name: str | None
) -> tuple[UUID, bool]:
    """Create the account record for a known Keycloak subject if missing. (id, created)."""
    existing = await get_account_by_subject(session, subject)
    if existing is not None:
        return existing.id, False
    new_id = (
        await session.execute(
            text(
                """
                INSERT INTO user_accounts (keycloak_subject, username, display_name)
                VALUES (:subject, :username, :name)
                ON CONFLICT (keycloak_subject) DO UPDATE SET username = EXCLUDED.username
                RETURNING id
                """
            ),
            {"subject": subject, "username": username[:255], "name": display_name},
        )
    ).scalar_one()
    return new_id, True


async def set_account_status(
    session: AsyncSession,
    account_id: UUID,
    *,
    expected_version: int,
    status: str,
    actor_subject: str,
    reason: str,
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE user_accounts
               SET account_status = :status, status_changed_at = clock_timestamp(),
                   status_changed_by_subject = :actor, status_reason = :reason,
                   version = version + 1
             WHERE id = CAST(:id AS uuid) AND version = :version
            """
        ),
        {
            "id": str(account_id),
            "status": status,
            "actor": actor_subject,
            "reason": reason,
            "version": expected_version,
        },
    )
    return result.rowcount == 1


# A district-scoped administrator sees the accounts that hold an active membership in an
# organization inside its scope; national scope sees every account.
_DIRECTORY_FROM = """
      FROM user_accounts u
     WHERE (CAST(:scope_all AS boolean) OR EXISTS (
              SELECT 1 FROM user_memberships m
                JOIN organizations o ON o.id = m.organization_id
               WHERE m.user_account_id = u.id AND m.status = 'ACTIVE'
                 AND o.district_id = ANY(CAST(:scope_districts AS uuid[]))))
       AND (CAST(:q AS text) IS NULL
            OR u.username ILIKE '%' || CAST(:q AS text) || '%'
            OR u.display_name ILIKE '%' || CAST(:q AS text) || '%')
       AND (CAST(:status AS text) IS NULL OR u.account_status = CAST(:status AS text))
       AND (CAST(:role AS text) IS NULL OR EXISTS (
              SELECT 1 FROM user_memberships m2
               WHERE m2.user_account_id = u.id AND m2.status = 'ACTIVE'
                 AND m2.role = CAST(:role AS text)))
"""


async def directory(
    session: AsyncSession,
    scope: ScopeSet,
    *,
    query: str | None,
    status: str | None,
    role: str | None,
    page: int,
    page_size: int,
) -> tuple[list[DirectoryRow], int]:
    params: dict[str, Any] = {
        "scope_all": scope.national,
        "scope_districts": [str(d) for d in scope.districts],
        "q": query,
        "status": status,
        "role": role,
    }
    total = (await session.execute(text("SELECT count(*) " + _DIRECTORY_FROM), params)).scalar_one()
    rows = await session.execute(
        text(
            """
            SELECT u.id, u.username, u.display_name, u.account_status, u.last_seen_at,
                   COALESCE((SELECT array_agg(DISTINCT m.role ORDER BY m.role)
                               FROM user_memberships m
                              WHERE m.user_account_id = u.id AND m.status = 'ACTIVE'),
                            ARRAY[]::text[]) AS roles,
                   COALESCE((SELECT array_agg(DISTINCT o.code ORDER BY o.code)
                               FROM user_memberships m
                               JOIN organizations o ON o.id = m.organization_id
                              WHERE m.user_account_id = u.id AND m.status = 'ACTIVE'),
                            ARRAY[]::text[]) AS organizations
            """  # noqa: S608 - _DIRECTORY_FROM is a constant; values are bound
            + _DIRECTORY_FROM
            + " ORDER BY u.username, u.id LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return [
        DirectoryRow(
            id=r.id,
            username=r.username,
            display_name=r.display_name,
            account_status=r.account_status,
            last_seen_at=r.last_seen_at,
            roles=list(r.roles or []),
            organizations=list(r.organizations or []),
        )
        for r in rows
    ], total


async def account_districts(session: AsyncSession, account_id: UUID) -> set[UUID]:
    """Districts of the organizations in which the account holds an active membership."""
    rows = await session.execute(
        text(
            """
            SELECT DISTINCT o.district_id
              FROM user_memberships m JOIN organizations o ON o.id = m.organization_id
             WHERE m.user_account_id = CAST(:id AS uuid) AND m.status = 'ACTIVE'
               AND o.district_id IS NOT NULL
            """
        ),
        {"id": str(account_id)},
    )
    return {r.district_id for r in rows}


# ---------------------------------------------------------------------------
# Memberships, scopes and grants
# ---------------------------------------------------------------------------
_MEMBERSHIP_SELECT = """
    SELECT m.id, m.user_account_id, m.organization_id, o.code AS organization_code,
           o.name AS organization_name, o.organization_type,
           o.district_id AS organization_district_id, d.code AS organization_district_code,
           m.role, m.status, m.reason, m.created_by_subject, m.created_at, m.ended_at,
           m.ended_by_subject, m.end_reason
      FROM user_memberships m
      JOIN organizations o ON o.id = m.organization_id
      LEFT JOIN districts d ON d.id = o.district_id
"""


def _membership(r: Any) -> MembershipDetailRow:
    return MembershipDetailRow(
        id=r.id,
        user_account_id=r.user_account_id,
        organization_id=r.organization_id,
        organization_code=r.organization_code,
        organization_name=r.organization_name,
        organization_type=r.organization_type,
        organization_district_id=r.organization_district_id,
        organization_district_code=r.organization_district_code,
        role=r.role,
        status=r.status,
        reason=r.reason,
        created_by_subject=r.created_by_subject,
        created_at=r.created_at,
        ended_at=r.ended_at,
        ended_by_subject=r.ended_by_subject,
        end_reason=r.end_reason,
    )


async def list_memberships(session: AsyncSession, account_id: UUID) -> list[MembershipDetailRow]:
    rows = await session.execute(
        text(
            _MEMBERSHIP_SELECT + " WHERE m.user_account_id = CAST(:id AS uuid)"
            " ORDER BY (m.status = 'ACTIVE') DESC, o.code, m.role, m.created_at"
        ),
        {"id": str(account_id)},
    )
    return [_membership(r) for r in rows]


async def get_membership(
    session: AsyncSession, membership_id: UUID, *, for_update: bool = False
) -> MembershipDetailRow | None:
    sql = _MEMBERSHIP_SELECT + " WHERE m.id = CAST(:id AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF m"
    row = (await session.execute(text(sql), {"id": str(membership_id)})).one_or_none()
    return _membership(row) if row else None


async def find_active_membership(
    session: AsyncSession, account_id: UUID, organization_id: UUID, role: str
) -> UUID | None:
    return (
        await session.execute(
            text(
                """
                SELECT id FROM user_memberships
                 WHERE user_account_id = CAST(:a AS uuid) AND organization_id = CAST(:o AS uuid)
                   AND role = :role AND status = 'ACTIVE'
                """
            ),
            {"a": str(account_id), "o": str(organization_id), "role": role},
        )
    ).scalar_one_or_none()


async def insert_membership(
    session: AsyncSession,
    *,
    account_id: UUID,
    organization_id: UUID,
    role: str,
    reason: str,
    actor_subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO user_memberships
                    (user_account_id, organization_id, role, reason, created_by_subject)
                VALUES (CAST(:a AS uuid), CAST(:o AS uuid), :role, :reason, :actor)
                RETURNING id
                """
            ),
            {
                "a": str(account_id),
                "o": str(organization_id),
                "role": role,
                "reason": reason,
                "actor": actor_subject,
            },
        )
    ).scalar_one()


async def end_membership(
    session: AsyncSession, membership_id: UUID, *, actor_subject: str, reason: str
) -> bool:
    """End an active membership and revoke its active scopes and grants (same transaction)."""
    result = await session.execute(
        text(
            """
            UPDATE user_memberships
               SET status = 'ENDED', ended_at = clock_timestamp(), ended_by_subject = :actor,
                   end_reason = :reason
             WHERE id = CAST(:id AS uuid) AND status = 'ACTIVE'
            """
        ),
        {"id": str(membership_id), "actor": actor_subject, "reason": reason},
    )
    if result.rowcount != 1:
        return False
    for table in ("membership_scopes", "membership_permission_grants"):
        await session.execute(
            text(
                f"""
                UPDATE {table}
                   SET status = 'REVOKED', revoked_at = clock_timestamp(),
                       revoked_by_subject = :actor, revoke_reason = :reason
                 WHERE membership_id = CAST(:id AS uuid) AND status = 'ACTIVE'
                """  # noqa: S608 - table name is one of two literals above
            ),
            {"id": str(membership_id), "actor": actor_subject, "reason": reason},
        )
    return True


_SCOPE_SELECT = """
    SELECT s.id, s.membership_id, s.scope_level, s.district_id, d.code AS district_code,
           s.administrative_area_id, a.code AS administrative_area_code, s.community_id,
           c.code AS community_code, s.status, s.reason, s.created_by_subject, s.created_at,
           s.revoked_at, s.revoked_by_subject, s.revoke_reason
      FROM membership_scopes s
      LEFT JOIN districts d ON d.id = s.district_id
      LEFT JOIN administrative_areas a ON a.id = s.administrative_area_id
      LEFT JOIN communities c ON c.id = s.community_id
"""


def _scope(r: Any) -> ScopeDetailRow:
    return ScopeDetailRow(
        id=r.id,
        membership_id=r.membership_id,
        scope_level=r.scope_level,
        district_id=r.district_id,
        district_code=r.district_code,
        administrative_area_id=r.administrative_area_id,
        administrative_area_code=r.administrative_area_code,
        community_id=r.community_id,
        community_code=r.community_code,
        status=r.status,
        reason=r.reason,
        created_by_subject=r.created_by_subject,
        created_at=r.created_at,
        revoked_at=r.revoked_at,
        revoked_by_subject=r.revoked_by_subject,
        revoke_reason=r.revoke_reason,
    )


async def list_scopes(session: AsyncSession, membership_ids: list[UUID]) -> list[ScopeDetailRow]:
    if not membership_ids:
        return []
    rows = await session.execute(
        text(
            _SCOPE_SELECT + " WHERE s.membership_id = ANY(CAST(:ids AS uuid[]))"
            " ORDER BY (s.status = 'ACTIVE') DESC, s.scope_level, d.code, s.created_at"
        ),
        {"ids": [str(i) for i in membership_ids]},
    )
    return [_scope(r) for r in rows]


async def get_scope(
    session: AsyncSession, scope_id: UUID, *, for_update: bool = False
) -> ScopeDetailRow | None:
    sql = (
        _SCOPE_SELECT
        + " WHERE s.id = CAST(:id AS uuid)"
        + (" FOR UPDATE OF s" if for_update else "")
    )
    row = (await session.execute(text(sql), {"id": str(scope_id)})).one_or_none()
    return _scope(row) if row else None


async def find_active_scope(
    session: AsyncSession,
    membership_id: UUID,
    level: str,
    district_id: UUID | None,
    area_id: UUID | None,
    community_id: UUID | None,
) -> UUID | None:
    return (
        await session.execute(
            text(
                """
                SELECT id FROM membership_scopes
                 WHERE membership_id = CAST(:m AS uuid) AND status = 'ACTIVE'
                   AND scope_level = :level
                   AND district_id IS NOT DISTINCT FROM CAST(:d AS uuid)
                   AND administrative_area_id IS NOT DISTINCT FROM CAST(:a AS uuid)
                   AND community_id IS NOT DISTINCT FROM CAST(:c AS uuid)
                """
            ),
            {
                "m": str(membership_id),
                "level": level,
                "d": str(district_id) if district_id else None,
                "a": str(area_id) if area_id else None,
                "c": str(community_id) if community_id else None,
            },
        )
    ).scalar_one_or_none()


async def insert_scope(
    session: AsyncSession,
    *,
    membership_id: UUID,
    level: str,
    district_id: UUID | None,
    area_id: UUID | None,
    community_id: UUID | None,
    reason: str,
    actor_subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO membership_scopes
                    (membership_id, scope_level, district_id, administrative_area_id,
                     community_id, reason, created_by_subject)
                VALUES (CAST(:m AS uuid), :level, CAST(:d AS uuid), CAST(:a AS uuid),
                        CAST(:c AS uuid), :reason, :actor)
                RETURNING id
                """
            ),
            {
                "m": str(membership_id),
                "level": level,
                "d": str(district_id) if district_id else None,
                "a": str(area_id) if area_id else None,
                "c": str(community_id) if community_id else None,
                "reason": reason,
                "actor": actor_subject,
            },
        )
    ).scalar_one()


async def revoke_scope(
    session: AsyncSession, scope_id: UUID, *, actor_subject: str, reason: str
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE membership_scopes
               SET status = 'REVOKED', revoked_at = clock_timestamp(),
                   revoked_by_subject = :actor, revoke_reason = :reason
             WHERE id = CAST(:id AS uuid) AND status = 'ACTIVE'
            """
        ),
        {"id": str(scope_id), "actor": actor_subject, "reason": reason},
    )
    return result.rowcount == 1


_GRANT_SELECT = """
    SELECT id, membership_id, permission, status, reason, granted_by_subject, granted_at,
           revoked_at, revoked_by_subject, revoke_reason
      FROM membership_permission_grants
"""


def _grant(r: Any) -> GrantDetailRow:
    return GrantDetailRow(
        id=r.id,
        membership_id=r.membership_id,
        permission=r.permission,
        status=r.status,
        reason=r.reason,
        granted_by_subject=r.granted_by_subject,
        granted_at=r.granted_at,
        revoked_at=r.revoked_at,
        revoked_by_subject=r.revoked_by_subject,
        revoke_reason=r.revoke_reason,
    )


async def list_grants(session: AsyncSession, membership_ids: list[UUID]) -> list[GrantDetailRow]:
    if not membership_ids:
        return []
    rows = await session.execute(
        text(
            _GRANT_SELECT + " WHERE membership_id = ANY(CAST(:ids AS uuid[]))"
            " ORDER BY (status = 'ACTIVE') DESC, permission, granted_at"
        ),
        {"ids": [str(i) for i in membership_ids]},
    )
    return [_grant(r) for r in rows]


async def get_grant(
    session: AsyncSession, grant_id: UUID, *, for_update: bool = False
) -> GrantDetailRow | None:
    sql = _GRANT_SELECT + " WHERE id = CAST(:id AS uuid)" + (" FOR UPDATE" if for_update else "")
    row = (await session.execute(text(sql), {"id": str(grant_id)})).one_or_none()
    return _grant(row) if row else None


async def find_active_grant(
    session: AsyncSession, membership_id: UUID, permission: str
) -> UUID | None:
    return (
        await session.execute(
            text(
                """
                SELECT id FROM membership_permission_grants
                 WHERE membership_id = CAST(:m AS uuid) AND permission = :p AND status = 'ACTIVE'
                """
            ),
            {"m": str(membership_id), "p": permission},
        )
    ).scalar_one_or_none()


async def insert_grant(
    session: AsyncSession,
    *,
    membership_id: UUID,
    permission: str,
    reason: str,
    actor_subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO membership_permission_grants
                    (membership_id, permission, reason, granted_by_subject)
                VALUES (CAST(:m AS uuid), :p, :reason, :actor)
                RETURNING id
                """
            ),
            {"m": str(membership_id), "p": permission, "reason": reason, "actor": actor_subject},
        )
    ).scalar_one()


async def revoke_grant(
    session: AsyncSession, grant_id: UUID, *, actor_subject: str, reason: str
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE membership_permission_grants
               SET status = 'REVOKED', revoked_at = clock_timestamp(),
                   revoked_by_subject = :actor, revoke_reason = :reason
             WHERE id = CAST(:id AS uuid) AND status = 'ACTIVE'
            """
        ),
        {"id": str(grant_id), "actor": actor_subject, "reason": reason},
    )
    return result.rowcount == 1


async def end_memberships_for_role(
    session: AsyncSession, account_id: UUID, role: str, *, actor_subject: str, reason: str
) -> list[UUID]:
    """End every active membership of `role` for the account (role removed in Keycloak)."""
    ids = [
        r.id
        for r in await session.execute(
            text(
                """
                SELECT id FROM user_memberships
                 WHERE user_account_id = CAST(:a AS uuid) AND role = :role AND status = 'ACTIVE'
                 FOR UPDATE
                """
            ),
            {"a": str(account_id), "role": role},
        )
    ]
    for membership_id in ids:
        await end_membership(session, membership_id, actor_subject=actor_subject, reason=reason)
    return ids


# ---------------------------------------------------------------------------
# Survey assignment eligibility
# ---------------------------------------------------------------------------
async def surveyor_covers(session: AsyncSession, subject: str, where: Jurisdiction) -> bool:
    """True when the subject's active account holds an active surveyor membership with an
    active scope covering `where` (same coverage rules as `ScopeSet.covers`)."""
    return bool(
        (
            await session.execute(
                text(
                    """
                    SELECT EXISTS (
                        SELECT 1
                          FROM user_accounts u
                          JOIN user_memberships m
                            ON m.user_account_id = u.id AND m.status = 'ACTIVE'
                           AND m.role = 'surveyor'
                          JOIN organizations o ON o.id = m.organization_id AND o.is_active
                          JOIN membership_scopes s
                            ON s.membership_id = m.id AND s.status = 'ACTIVE'
                         WHERE u.keycloak_subject = :subject
                           AND u.account_status = 'ACTIVE'
                           AND (s.scope_level = 'NATIONAL'
                                OR (CAST(:d AS uuid) IS NOT NULL AND (
                                    (s.scope_level = 'DISTRICT' AND s.district_id = CAST(:d AS uuid))
                                    OR (s.scope_level = 'COMMUNITY'
                                        AND s.community_id = CAST(:c AS uuid))
                                    OR (s.scope_level = 'ADMIN_AREA'
                                        AND s.administrative_area_id = CAST(:a AS uuid)))))
                    )
                    """
                ),
                {
                    "subject": subject,
                    "d": str(where.district_id) if where.district_id else None,
                    "c": str(where.community_id) if where.community_id else None,
                    "a": str(where.administrative_area_id)
                    if where.administrative_area_id
                    else None,
                },
            )
        ).scalar_one()
    )
