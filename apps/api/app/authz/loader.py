"""Build the authorization context for a verified token from PostgreSQL (ADR-0018/0019).

The token supplies identity (subject, username, name) and the realm roles. Everything
else - account status, memberships, scopes and grants - is read here on every
authenticated request, so a grant, a revocation or a disabled account takes effect on
the caller's next API call, not when their token expires.

`compute_context` is pure, so the effective-permission rules are unit-tested without a
database; `load_context` only fetches rows and calls it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import AuthzContext, MembershipView, ScopeSet
from app.services.authorization import (
    APPLICATION_ROLES,
    ROLE_BASELINE,
    ROLE_CEILING,
    ROLE_GRANTABLE,
    SCOPED_ROLES,
)

#: Write `last_seen_at` at most this often per account, to keep reads cheap.
LAST_SEEN_INTERVAL = "5 minutes"


@dataclass(frozen=True, slots=True)
class MembershipRow:
    membership_id: UUID
    organization_id: UUID
    organization_code: str
    organization_type: str
    organization_district_id: UUID | None
    role: str


@dataclass(frozen=True, slots=True)
class ScopeRow:
    membership_id: UUID
    scope_level: str
    district_id: UUID | None
    administrative_area_id: UUID | None
    community_id: UUID | None


@dataclass(frozen=True, slots=True)
class GrantRow:
    membership_id: UUID
    permission: str


def scope_set_of(rows: Iterable[ScopeRow]) -> ScopeSet:
    """Union of well-formed scope rows. A malformed row contributes nothing (fail closed)."""
    national = False
    districts: set[UUID] = set()
    areas: set[tuple[UUID, UUID]] = set()
    communities: set[tuple[UUID, UUID]] = set()
    for r in rows:
        if r.scope_level == "NATIONAL" and not (
            r.district_id or r.administrative_area_id or r.community_id
        ):
            national = True
        elif (
            r.scope_level == "DISTRICT"
            and r.district_id
            and not (r.administrative_area_id or r.community_id)
        ):
            districts.add(r.district_id)
        elif (
            r.scope_level == "ADMIN_AREA"
            and r.district_id
            and r.administrative_area_id
            and not r.community_id
        ):
            areas.add((r.district_id, r.administrative_area_id))
        elif (
            r.scope_level == "COMMUNITY"
            and r.district_id
            and r.community_id
            and not r.administrative_area_id
        ):
            communities.add((r.district_id, r.community_id))
        # Anything else is ignored: an unrecognised scope never widens access.
    return ScopeSet(
        national=national,
        districts=frozenset(districts),
        areas=frozenset(areas),
        communities=frozenset(communities),
    )


def compute_context(
    *,
    user_account_id: UUID | None,
    account_status: str,
    token_roles: Iterable[str],
    memberships: Iterable[MembershipRow],
    scopes: Iterable[ScopeRow],
    grants: Iterable[GrantRow],
) -> AuthzContext:
    """Effective permissions per ADR-0018 (with its PR2-M1 acceptance clarifications)."""
    roles = frozenset(r for r in token_roles if r in APPLICATION_ROLES)
    if account_status != "ACTIVE":
        # A disabled (or unknown) account holds nothing, whatever its token says.
        return AuthzContext(
            user_account_id=user_account_id, account_status=account_status, token_roles=roles
        )

    permissions: dict[str, ScopeSet] = {}

    def add(permission: str, scope: ScopeSet) -> None:
        current = permissions.get(permission)
        permissions[permission] = scope if current is None else current.union(scope)

    # Relationship- and assignment-scoped roles: no membership needed.
    relation = ScopeSet(relation=True)
    for role in ("citizen", "surveyor"):
        if role in roles:
            for permission in ROLE_BASELINE[role]:
                add(permission.value, relation)

    scopes_by_membership: dict[UUID, list[ScopeRow]] = {}
    for s in scopes:
        scopes_by_membership.setdefault(s.membership_id, []).append(s)
    grants_by_membership: dict[UUID, set[str]] = {}
    for g in grants:
        grants_by_membership.setdefault(g.membership_id, set()).add(g.permission)

    views: list[MembershipView] = []
    for m in memberships:
        scope = scope_set_of(scopes_by_membership.get(m.membership_id, ()))
        stored = frozenset(grants_by_membership.get(m.membership_id, set()))
        effective: frozenset[str] = frozenset()
        # Staff role permissions need the role in the token, an active membership of
        # that role (this row) and at least one active scope. Surveyor memberships
        # record coverage for survey assignment; since PR2-M3 they also carry the
        # surveyor's QA grants, scoped like any other grant (the surveyor baseline stays
        # assignment-scoped above).
        if m.role in SCOPED_ROLES and m.role in roles and not scope.empty:
            ceiling = {p.value for p in ROLE_CEILING[m.role]}
            baseline = {p.value for p in ROLE_BASELINE[m.role]}
            effective = frozenset(baseline | (stored & ceiling))
            for permission in effective:
                add(permission, scope)
        elif m.role == "surveyor" and m.role in roles and not scope.empty:
            grantable = {p.value for p in ROLE_GRANTABLE[m.role]}
            effective = frozenset(stored & grantable)
            for permission in effective:
                add(permission, scope)
        views.append(
            MembershipView(
                membership_id=m.membership_id,
                organization_id=m.organization_id,
                organization_code=m.organization_code,
                organization_type=m.organization_type,
                organization_district_id=m.organization_district_id,
                role=m.role,
                scopes=scope,
                effective_permissions=effective,
                grants=stored,
            )
        )
    return AuthzContext(
        user_account_id=user_account_id,
        account_status=account_status,
        token_roles=roles,
        memberships=tuple(views),
        permissions=permissions,
    )


_UPSERT_ACCOUNT = text(
    f"""
    INSERT INTO user_accounts (keycloak_subject, username, display_name, first_seen_at,
                               last_seen_at)
    VALUES (:subject, :username, :display_name, now(), now())
    ON CONFLICT (keycloak_subject) DO UPDATE
       SET last_seen_at = now(),
           first_seen_at = COALESCE(user_accounts.first_seen_at, now()),
           username = EXCLUDED.username,
           display_name = EXCLUDED.display_name
     WHERE user_accounts.last_seen_at IS NULL
        OR user_accounts.last_seen_at < now() - interval '{LAST_SEEN_INTERVAL}'
        OR user_accounts.username IS DISTINCT FROM EXCLUDED.username
        OR user_accounts.display_name IS DISTINCT FROM EXCLUDED.display_name
    """  # noqa: S608 - LAST_SEEN_INTERVAL is a module constant; values are bound
)

_ACCOUNT = text("SELECT id, account_status FROM user_accounts WHERE keycloak_subject = :subject")

_MEMBERSHIPS = text(
    """
    SELECT m.id AS membership_id, o.id AS organization_id, o.code AS organization_code,
           o.organization_type, o.district_id AS organization_district_id, m.role
      FROM user_memberships m
      JOIN organizations o ON o.id = m.organization_id
     WHERE m.user_account_id = CAST(:account AS uuid)
       AND m.status = 'ACTIVE'
       AND o.is_active
     ORDER BY o.code, m.role
    """
)

_SCOPES = text(
    """
    SELECT s.membership_id, s.scope_level, s.district_id, s.administrative_area_id,
           s.community_id, d.code AS district_code
      FROM membership_scopes s
      LEFT JOIN districts d ON d.id = s.district_id
     WHERE s.membership_id = ANY(CAST(:ids AS uuid[])) AND s.status = 'ACTIVE'
    """
)

_GRANTS = text(
    """
    SELECT membership_id, permission
      FROM membership_permission_grants
     WHERE membership_id = ANY(CAST(:ids AS uuid[])) AND status = 'ACTIVE'
    """
)


async def load_context(
    session: AsyncSession,
    *,
    subject: str,
    username: str,
    display_name: str | None,
    token_roles: frozenset[str],
) -> AuthzContext:
    """Record the account (first and last seen) and compute its context.

    Runs in its own short transaction, so the caller's session is idle afterwards and
    the endpoint can open its own `session.begin()`.
    """
    async with session.begin():
        await session.execute(
            _UPSERT_ACCOUNT,
            {
                "subject": subject,
                # The token's preferred_username; never empty in the account table.
                "username": (username or subject)[:255],
                "display_name": display_name[:255] if display_name else None,
            },
        )
        account = (await session.execute(_ACCOUNT, {"subject": subject})).one()
        member_rows = [
            MembershipRow(
                membership_id=r.membership_id,
                organization_id=r.organization_id,
                organization_code=r.organization_code,
                organization_type=r.organization_type,
                organization_district_id=r.organization_district_id,
                role=r.role,
            )
            for r in await session.execute(_MEMBERSHIPS, {"account": str(account.id)})
        ]
        ids = [str(m.membership_id) for m in member_rows]
        scope_rows: list[ScopeRow] = []
        grant_rows: list[GrantRow] = []
        district_codes: dict[str, str] = {}
        if ids:
            for r in await session.execute(_SCOPES, {"ids": ids}):
                scope_rows.append(
                    ScopeRow(
                        membership_id=r.membership_id,
                        scope_level=r.scope_level,
                        district_id=r.district_id,
                        administrative_area_id=r.administrative_area_id,
                        community_id=r.community_id,
                    )
                )
                if r.district_id is not None and r.district_code:
                    district_codes[str(r.district_id)] = r.district_code
            grant_rows = [
                GrantRow(membership_id=r.membership_id, permission=r.permission)
                for r in await session.execute(_GRANTS, {"ids": ids})
            ]
    context = compute_context(
        user_account_id=account.id,
        account_status=account.account_status,
        token_roles=token_roles,
        memberships=member_rows,
        scopes=scope_rows,
        grants=grant_rows,
    )
    return replace(context, district_codes=district_codes)
