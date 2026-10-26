"""Per-request authorization context and jurisdiction coverage (ADR-0018, ADR-0019).

Pure data and pure functions: no I/O, so the rules can be unit-tested exhaustively.

Coverage rules (fail closed):

* NATIONAL covers every resource, including one whose district is unknown.
* DISTRICT covers resources in that district.
* ADMIN_AREA covers resources whose community lies in that administrative area.
* COMMUNITY covers resources in that community.
* A resource with no resolvable district is covered by NATIONAL only.
* RELATION marks a citizen or surveyor permission: the jurisdiction check does not
  apply, because the service checks the relationship (own record, own assignment).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.services.authorization import Capability


@dataclass(frozen=True, slots=True)
class Jurisdiction:
    """Where a resource is. Any part may be unknown (None)."""

    district_id: UUID | None
    community_id: UUID | None = None
    administrative_area_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ScopeSet:
    """Union of the active scopes behind one permission."""

    national: bool = False
    relation: bool = False
    districts: frozenset[UUID] = frozenset()
    #: (district_id, administrative_area_id)
    areas: frozenset[tuple[UUID, UUID]] = frozenset()
    #: (district_id, community_id)
    communities: frozenset[tuple[UUID, UUID]] = frozenset()

    @property
    def empty(self) -> bool:
        return not (
            self.national or self.relation or self.districts or self.areas or self.communities
        )

    def union(self, other: ScopeSet) -> ScopeSet:
        return ScopeSet(
            national=self.national or other.national,
            relation=self.relation or other.relation,
            districts=self.districts | other.districts,
            areas=self.areas | other.areas,
            communities=self.communities | other.communities,
        )

    def covers(self, where: Jurisdiction) -> bool:
        if self.relation or self.national:
            return True
        district = where.district_id
        if district is None:
            return False
        if district in self.districts:
            return True
        if where.administrative_area_id is not None and (
            (district, where.administrative_area_id) in self.areas
        ):
            return True
        return where.community_id is not None and (district, where.community_id) in self.communities

    def sql_params(self) -> dict[str, object]:
        """Bind parameters for a scope filter in SQL (see `scope_sql`).

        RELATION is not a geographic scope, so it filters nothing in; national scope
        admits everything.
        """
        return {
            "scope_all": self.national,
            "scope_districts": [str(d) for d in sorted(self.districts, key=str)],
            "scope_areas": [str(a) for _, a in sorted(self.areas, key=str)],
            "scope_communities": [str(c) for _, c in sorted(self.communities, key=str)],
        }


#: SQL predicate for `ScopeSet.sql_params`. `{d}`, `{c}`, `{a}` are the resource's
#: district, community and administrative-area expressions.
SCOPE_SQL_TEMPLATE = (
    "(CAST(:scope_all AS boolean)"
    " OR {d} = ANY(CAST(:scope_districts AS uuid[]))"
    " OR {c} = ANY(CAST(:scope_communities AS uuid[]))"
    " OR {a} = ANY(CAST(:scope_areas AS uuid[])))"
)


def scope_sql(district: str, community: str, area: str) -> str:
    """The scope predicate for one query's column expressions (static SQL only)."""
    return SCOPE_SQL_TEMPLATE.format(d=district, c=community, a=area)


@dataclass(frozen=True, slots=True)
class MembershipView:
    """An active membership as the context sees it."""

    membership_id: UUID
    organization_id: UUID
    organization_code: str
    organization_type: str
    organization_district_id: UUID | None
    role: str
    scopes: ScopeSet
    #: Baseline of the role plus active grants inside the role ceiling.
    effective_permissions: frozenset[str]
    #: Active grants as stored (including any outside the ceiling, which are inert).
    grants: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class AuthzContext:
    """What the caller may do, and where. Built once per request from PostgreSQL."""

    user_account_id: UUID | None = None
    account_status: str = "UNKNOWN"
    token_roles: frozenset[str] = frozenset()
    memberships: tuple[MembershipView, ...] = ()
    permissions: dict[str, ScopeSet] = field(default_factory=dict)
    #: District id (as text) to code, for labels only.
    district_codes: dict[str, str] = field(default_factory=dict)

    @property
    def disabled(self) -> bool:
        return self.account_status == "DISABLED"

    @property
    def active(self) -> bool:
        return self.account_status == "ACTIVE"

    def permission_names(self) -> frozenset[str]:
        return frozenset(self.permissions)

    def has(self, permission: Capability | str) -> bool:
        return str(permission) in self.permissions

    def has_any(self, *permissions: Capability | str) -> bool:
        return any(self.has(p) for p in permissions)

    def scope_for(self, *permissions: Capability | str) -> ScopeSet:
        """Union of the scopes behind any of the permissions (empty if none held)."""
        result = ScopeSet()
        for p in permissions:
            scope = self.permissions.get(str(p))
            if scope is not None:
                result = result.union(scope)
        return result

    def covers(self, permission: Capability | str, where: Jurisdiction) -> bool:
        scope = self.permissions.get(str(permission))
        return scope is not None and scope.covers(where)

    def organization_for(self, permission: Capability | str, where: Jurisdiction | None):
        """The organization whose membership supplies the permission (for audit)."""
        for m in self.memberships:
            if str(permission) in m.effective_permissions and (
                where is None or m.scopes.covers(where)
            ):
                return m.organization_id
        return None


EMPTY_CONTEXT = AuthzContext()
