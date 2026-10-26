"""PR2-M1 authorization model: pure unit tests (no database, no Keycloak).

User -> Role -> Permissions -> Organization -> Jurisdiction -> Resource. These tests pin
the rules in `app.authz` and the permission catalogue (ADR-0018 / ADR-0019 with their
PR2-M1 acceptance clarifications), including every fail-closed branch.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from app.authz.context import EMPTY_CONTEXT, Jurisdiction, ScopeSet, scope_sql
from app.authz.loader import GrantRow, MembershipRow, ScopeRow, compute_context, scope_set_of
from app.core.security import Principal
from app.services.authorization import (
    PRIMARY_ROLE_ORDER,
    ROLE_BASELINE,
    ROLE_CEILING,
    ROLE_GRANTABLE,
    ROLES,
    SCOPED_ROLES,
    Capability,
    is_grantable,
    parse_permission,
    primary_role_of,
)

WAU = UUID("11111111-1111-4111-8111-111111111111")
WAR = UUID("22222222-2222-4222-8222-222222222222")
AREA_WAU = UUID("33333333-3333-4333-8333-333333333333")
COMMUNITY_WAU = UUID("44444444-4444-4444-8444-444444444444")
OTHER_COMMUNITY = UUID("55555555-5555-4555-8555-555555555555")


def membership(role: str, org_type: str = "DISTRICT_LAND_OFFICE", district: UUID | None = WAU):
    return MembershipRow(
        membership_id=uuid4(),
        organization_id=uuid4(),
        organization_code="SLP-DLO-WAU" if org_type == "DISTRICT_LAND_OFFICE" else "SLP-NR",
        organization_type=org_type,
        organization_district_id=district,
        role=role,
    )


def scope(m: MembershipRow, level: str, **refs: UUID | None) -> ScopeRow:
    return ScopeRow(
        membership_id=m.membership_id,
        scope_level=level,
        district_id=refs.get("district"),
        administrative_area_id=refs.get("area"),
        community_id=refs.get("community"),
    )


def context(roles, memberships=(), scopes=(), grants=(), status="ACTIVE"):  # type: ignore[no-untyped-def]
    return compute_context(
        user_account_id=uuid4(),
        account_status=status,
        token_roles=roles,
        memberships=memberships,
        scopes=scopes,
        grants=grants,
    )


IN_WAU = Jurisdiction(district_id=WAU, community_id=COMMUNITY_WAU, administrative_area_id=AREA_WAU)
IN_WAR = Jurisdiction(district_id=WAR)
NO_DISTRICT = Jurisdiction(district_id=None)


# =============================================================================
# 1. Catalogue invariants
# =============================================================================
class TestCatalogue:
    def test_exactly_six_roles_and_no_public_role(self) -> None:
        assert ROLES == (
            "citizen",
            "surveyor",
            "land_officer",
            "district_admin",
            "legal_finance_compliance",
            "national_admin",
        )
        assert "public" not in ROLES
        assert set(PRIMARY_ROLE_ORDER) == set(ROLES)

    def test_grantable_never_overlaps_the_baseline(self) -> None:
        for role in ROLES:
            assert not (ROLE_BASELINE[role] & ROLE_GRANTABLE[role]), role
            assert ROLE_CEILING[role] == ROLE_BASELINE[role] | ROLE_GRANTABLE[role]

    def test_final_approval_powers_are_grants_not_baseline(self) -> None:
        for power in (
            Capability.APPLICATION_APPROVE,
            Capability.PARCEL_REGISTER,
            Capability.OWNERSHIP_REGISTER,
            Capability.TRANSFER_APPROVE,
        ):
            assert power not in ROLE_BASELINE["land_officer"]
            assert is_grantable("land_officer", power)
            for role in ROLES:
                if role != "land_officer":
                    assert power not in ROLE_CEILING[role], (role, power)

    def test_lfc_baseline_is_minimal_and_its_powers_are_individual_grants(self) -> None:
        assert ROLE_BASELINE["legal_finance_compliance"] == {
            Capability.CERTIFICATE_VERIFY,
            Capability.ORGANIZATION_VIEW,
        }
        for p in (
            Capability.AUDIT_READ,
            Capability.REPORT_READ,
            Capability.FEE_ASSESS,
            Capability.PAYMENT_VERIFY,
        ):
            assert is_grantable("legal_finance_compliance", p)
        # LFC can never be granted case-processing or administration powers.
        for p in (
            Capability.APPLICATION_REVIEW,
            Capability.APPLICATION_APPROVE,
            Capability.USER_MANAGE,
            Capability.GRANT_MANAGE,
        ):
            assert p not in ROLE_CEILING["legal_finance_compliance"]

    def test_surveyor_cannot_approve_and_officer_cannot_administer(self) -> None:
        assert not any(c.value.endswith(":approve") for c in ROLE_CEILING["surveyor"])
        for p in (
            Capability.USER_MANAGE,
            Capability.ROLE_MANAGE,
            Capability.GRANT_MANAGE,
            Capability.MEMBERSHIP_MANAGE,
            Capability.RECORD_VIEW_NATIONAL,
        ):
            assert p not in ROLE_CEILING["land_officer"]

    def test_parse_permission_accepts_only_catalogue_values(self) -> None:
        assert parse_permission("audit:read") is Capability.AUDIT_READ
        assert parse_permission("audit:everything") is None
        assert parse_permission("") is None

    def test_primary_role_prefers_the_broadest_scope(self) -> None:
        assert primary_role_of({"citizen", "national_admin"}) == "national_admin"
        assert primary_role_of({"land_officer", "legal_finance_compliance"}) == (
            "legal_finance_compliance"
        )
        assert primary_role_of(set()) is None


# =============================================================================
# 2. Effective permissions (compute_context)
# =============================================================================
class TestEffectivePermissions:
    @pytest.mark.parametrize("role", sorted(SCOPED_ROLES))
    def test_staff_role_alone_grants_nothing(self, role: str) -> None:
        assert context({role}).permissions == {}

    def test_membership_without_an_active_scope_grants_nothing(self) -> None:
        m = membership("land_officer")
        assert context({"land_officer"}, [m]).permissions == {}

    def test_membership_without_the_token_role_grants_nothing(self) -> None:
        m = membership("land_officer")
        ctx = context({"citizen"}, [m], [scope(m, "DISTRICT", district=WAU)])
        assert not ctx.has(Capability.APPLICATION_REVIEW)

    def test_land_officer_gets_the_baseline_inside_the_scope_only(self) -> None:
        m = membership("land_officer")
        ctx = context({"land_officer"}, [m], [scope(m, "DISTRICT", district=WAU)])
        assert ctx.has(Capability.APPLICATION_REVIEW)
        assert not ctx.has(Capability.APPLICATION_APPROVE)
        assert ctx.covers(Capability.APPLICATION_REVIEW, IN_WAU)
        assert not ctx.covers(Capability.APPLICATION_REVIEW, IN_WAR)

    def test_grant_inside_the_ceiling_applies_and_outside_is_inert(self) -> None:
        m = membership("land_officer")
        ctx = context(
            {"land_officer"},
            [m],
            [scope(m, "DISTRICT", district=WAU)],
            [
                GrantRow(m.membership_id, "application:approve"),
                GrantRow(m.membership_id, "user:manage"),  # outside the ceiling
            ],
        )
        assert ctx.has(Capability.APPLICATION_APPROVE)
        assert not ctx.has(Capability.USER_MANAGE)
        assert "user:manage" in ctx.memberships[0].grants  # stored, but inert

    def test_disabled_account_holds_nothing_whatever_the_token_says(self) -> None:
        m = membership("national_admin", "NATIONAL_REGISTRY", None)
        ctx = context({"national_admin", "citizen"}, [m], [scope(m, "NATIONAL")], status="DISABLED")
        assert ctx.permissions == {} and ctx.disabled

    def test_unknown_account_status_holds_nothing(self) -> None:
        assert context({"citizen"}, status="UNKNOWN").permissions == {}

    def test_citizen_and_surveyor_are_relationship_scoped_without_membership(self) -> None:
        ctx = context({"citizen", "surveyor"})
        assert ctx.has(Capability.APPLICATION_VIEW_OWN)
        assert ctx.has(Capability.SURVEY_CAPTURE)
        assert ctx.scope_for(Capability.SURVEY_CAPTURE).relation
        # RELATION passes the geographic check; the service checks the relationship.
        assert ctx.covers(Capability.SURVEY_CAPTURE, NO_DISTRICT)

    def test_surveyor_membership_adds_no_permission(self) -> None:
        m = membership("surveyor")
        ctx = context({"surveyor"}, [m], [scope(m, "DISTRICT", district=WAU)])
        assert ctx.memberships[0].effective_permissions == frozenset()
        assert not ctx.has(Capability.APPLICATION_REVIEW)

    def test_two_memberships_union_their_scopes_per_permission(self) -> None:
        a = membership("land_officer", district=WAU)
        b = membership("land_officer", district=WAR)
        ctx = context(
            {"land_officer"},
            [a, b],
            [scope(a, "DISTRICT", district=WAU), scope(b, "DISTRICT", district=WAR)],
            [GrantRow(b.membership_id, "application:approve")],
        )
        assert ctx.covers(Capability.APPLICATION_REVIEW, IN_WAU)
        assert ctx.covers(Capability.APPLICATION_REVIEW, IN_WAR)
        # The grant is on the WAR membership only: approve covers WAR, not WAU.
        assert ctx.covers(Capability.APPLICATION_APPROVE, IN_WAR)
        assert not ctx.covers(Capability.APPLICATION_APPROVE, IN_WAU)

    def test_unknown_token_roles_are_ignored(self) -> None:
        assert context({"superuser", "public"}).permissions == {}

    def test_empty_context_grants_nothing(self) -> None:
        assert EMPTY_CONTEXT.permissions == {}
        p = Principal(subject="s", username="u", email=None, roles=frozenset(), client_id="c")
        assert p.permissions == frozenset() and not p.can("certificate:verify")


# =============================================================================
# 3. Jurisdiction coverage (fail closed)
# =============================================================================
class TestCoverage:
    def test_national_covers_everything_including_unknown_district(self) -> None:
        s = ScopeSet(national=True)
        assert s.covers(IN_WAU) and s.covers(IN_WAR) and s.covers(NO_DISTRICT)

    def test_district_scope_never_covers_a_resource_without_district(self) -> None:
        s = ScopeSet(districts=frozenset({WAU}))
        assert s.covers(IN_WAU)
        assert not s.covers(IN_WAR)
        assert not s.covers(NO_DISTRICT)

    def test_admin_area_scope_covers_its_communities_only(self) -> None:
        s = ScopeSet(areas=frozenset({(WAU, AREA_WAU)}))
        assert s.covers(IN_WAU)
        assert not s.covers(Jurisdiction(district_id=WAU))  # area unknown
        assert not s.covers(Jurisdiction(district_id=WAR, administrative_area_id=AREA_WAU))

    def test_community_scope_covers_that_community_only(self) -> None:
        s = ScopeSet(communities=frozenset({(WAU, COMMUNITY_WAU)}))
        assert s.covers(IN_WAU)
        assert not s.covers(Jurisdiction(district_id=WAU, community_id=OTHER_COMMUNITY))

    def test_empty_scope_covers_nothing(self) -> None:
        assert ScopeSet().empty and not ScopeSet().covers(IN_WAU)

    @pytest.mark.parametrize(
        "row",
        [
            # NATIONAL naming a place, DISTRICT without a district, an area scope with a
            # community, an unknown level: all malformed, all ignored.
            {"level": "NATIONAL", "district": WAU},
            {"level": "DISTRICT"},
            {"level": "DISTRICT", "district": WAU, "community": COMMUNITY_WAU},
            {"level": "ADMIN_AREA", "district": WAU},
            {"level": "COMMUNITY", "district": WAU, "area": AREA_WAU, "community": COMMUNITY_WAU},
            {"level": "EVERYWHERE"},
        ],
    )
    def test_malformed_scope_rows_never_widen_access(self, row: dict) -> None:  # type: ignore[type-arg]
        m = membership("land_officer")
        level = row.pop("level")
        assert scope_set_of([scope(m, level, **row)]).empty

    def test_sql_params_bind_values_and_the_template_has_no_values(self) -> None:
        s = ScopeSet(districts=frozenset({WAU}))
        params = s.sql_params()
        assert params["scope_all"] is False and params["scope_districts"] == [str(WAU)]
        sql = scope_sql("a.district_id", "a.community_id", "c.administrative_area_id")
        assert str(WAU) not in sql and ":scope_districts" in sql
