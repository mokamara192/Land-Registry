"""PR2-M2 unit tests: permission catalogue, role ceilings and request contracts."""

from __future__ import annotations

from uuid import uuid4

import pytest
from app.authz.guards import KIND_BY_RESOURCE_TYPE
from app.authz.resolver import _SQL, ResourceKind
from app.db.identity_fixtures import REGISTRAR_GRANTS, STAFF
from app.schemas.land_rights import (
    ConsentCreateRequest,
    GroupCreateRequest,
    RestrictionCreateRequest,
    RightCreateRequest,
)
from app.services.authorization import (
    ROLE_BASELINE,
    ROLE_CEILING,
    ROLE_GRANTABLE,
    Capability,
)
from app.services.land_rights import CONSENT_NOTICE, RESTRICTION_NOTICE
from pydantic import ValidationError

C = Capability
M2 = {
    C.GROUP_VIEW,
    C.GROUP_MANAGE,
    C.RIGHT_VIEW,
    C.RIGHT_REGISTER,
    C.RIGHT_END,
    C.RESTRICTION_VIEW,
    C.RESTRICTION_APPLY,
}


class TestCatalogue:
    def test_citizens_and_surveyors_hold_no_m2_permission(self) -> None:
        for role in ("citizen", "surveyor"):
            assert not (ROLE_CEILING[role] & (M2 | {C.RESTRICTION_MANAGE})), role

    def test_register_writes_are_grants_not_baseline(self) -> None:
        for p in (C.RIGHT_REGISTER, C.RIGHT_END, C.RESTRICTION_APPLY, C.RESTRICTION_MANAGE):
            assert all(p not in ROLE_BASELINE[r] for r in ROLE_BASELINE), p
        assert {C.RIGHT_REGISTER, C.RIGHT_END, C.RESTRICTION_APPLY} <= ROLE_GRANTABLE[
            "land_officer"
        ]
        assert C.RESTRICTION_MANAGE in ROLE_GRANTABLE["legal_finance_compliance"]

    def test_reads_and_group_management(self) -> None:
        for role in ("land_officer", "district_admin"):
            assert {C.GROUP_VIEW, C.GROUP_MANAGE, C.RIGHT_VIEW, C.RESTRICTION_VIEW} <= (
                ROLE_BASELINE[role]
            )
        assert {C.GROUP_VIEW, C.RIGHT_VIEW, C.RESTRICTION_VIEW} <= ROLE_BASELINE["national_admin"]
        # National administration reads; it never writes the register.
        assert not (
            {C.GROUP_MANAGE, C.RIGHT_REGISTER, C.RIGHT_END, C.RESTRICTION_APPLY}
            & ROLE_CEILING["national_admin"]
        )
        assert not (M2 & ROLE_BASELINE["legal_finance_compliance"])

    def test_seeded_grants_are_inside_the_ceilings(self) -> None:
        assert {"right:register", "right:end", "restriction:apply"} <= set(REGISTRAR_GRANTS)
        for staff in STAFF:
            for a in staff.assignments:
                ceiling = {p.value for p in ROLE_GRANTABLE[a.role]}
                assert set(a.grants) <= ceiling, (staff.username, a.role)


class TestResolver:
    def test_new_kinds_resolve_from_their_own_record(self) -> None:
        assert ResourceKind.LANDHOLDING_GROUP in _SQL and ResourceKind.LAND_RIGHT in _SQL
        assert "landholding_groups" in _SQL[ResourceKind.LANDHOLDING_GROUP]
        assert "JOIN parcels" in _SQL[ResourceKind.LAND_RIGHT]
        for resource in ("GROUP_MEMBER", "GROUP_REPRESENTATIVE", "GROUP_CONSENT"):
            assert KIND_BY_RESOURCE_TYPE[resource] is ResourceKind.LANDHOLDING_GROUP
        assert KIND_BY_RESOURCE_TYPE["LAND_RIGHT"] is ResourceKind.LAND_RIGHT


class TestContracts:
    def test_unknown_fields_and_bad_codes_are_refused(self) -> None:
        base = {
            "name": "Synthetic Family",
            "classificationCode": "FAMILY",
            "districtId": str(uuid4()),
        }
        assert GroupCreateRequest.model_validate(base).classification_code == "FAMILY"
        for bad in ({**base, "isLegal": True}, {**base, "classificationCode": "family"}):
            with pytest.raises(ValidationError):
                GroupCreateRequest.model_validate(bad)

    def test_right_and_restriction_requests(self) -> None:
        ok = RightCreateRequest.model_validate(
            {
                "rightTypeCode": "OCCUPANCY_USE",
                "holderType": "PERSON",
                "holderId": str(uuid4()),
                "effectiveFrom": "2026-10-20",
            }
        )
        assert ok.holder_type == "PERSON"
        with pytest.raises(ValidationError):
            RightCreateRequest.model_validate(
                {
                    "rightTypeCode": "OCCUPANCY_USE",
                    "holderType": "ROBOT",
                    "effectiveFrom": "2026-10-20",
                }
            )
        with pytest.raises(ValidationError):
            RestrictionCreateRequest.model_validate(
                {
                    "rightTypeCode": "RESTRICTION",
                    "basis": "DISPUTE",
                    "sourceAuthority": "abc",
                    "sourceReference": "abc",
                    "effectiveFrom": "2026-10-20",
                }
            )

    def test_consent_has_no_threshold_field(self) -> None:
        fields = set(ConsentCreateRequest.model_fields)
        assert not any(w in f for f in fields for w in ("threshold", "quorum", "percent"))

    def test_notices_state_the_boundaries(self) -> None:
        assert "RECORDED ONLY" in RESTRICTION_NOTICE and "PR2-M5" in RESTRICTION_NOTICE
        assert "LEGAL VALIDATION REQUIRED" in CONSENT_NOTICE
