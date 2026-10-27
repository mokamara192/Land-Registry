"""PR2-M2 landholding groups and the rights register, end to end (real Keycloak tokens).

Every request goes to the running API with a token issued by the running Keycloak to a
synthetic user seeded by `app.ops.identity_seed`; PostgreSQL/PostGIS and object storage
are real. Nothing is mocked. Scenarios (PR2-M2 prompt §30):

1. a PR1 registration made through the API produces exactly one linked OWNERSHIP right;
2. an individual-held right: holder type, parcel, type, history, jurisdiction;
3. a synthetic family group with members, representatives and evidence holding a right;
4. representative A is replaced by B; A stays in history;
5. ending a right keeps it, with an ENDED event;
6. a restriction is recorded, visible, audited, RECORDED_ONLY (the non-blocking PR1
   transfer on the real ledger is in tests/integration/test_m9_fabric_transfers.py);
7. district isolation for groups, members, representatives, rights, restrictions, search;
8. citizens, surveyors and the public cannot read any of it.

The records created are synthetic and stay (the register never deletes).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration import m6_flow
from tests.integration.fixture_types import AuthHeaderFactory

API_BASE = "http://localhost:8000"
NO_SUCH_ID = "00000000-0000-4000-8000-0000000000ab"
TODAY = datetime.now(UTC).date().isoformat()


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=60.0)


def code(response: httpx.Response) -> str:
    return str(response.json()["error"]["code"])


def ok(response: httpx.Response, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    return response.json()  # type: ignore[no-any-return]


def district_ids(client: httpx.Client, header: dict[str, str]) -> dict[str, str]:
    geo = ok(client.get("/api/v1/admin/reference/geography", headers=header))
    return {d["code"]: d["id"] for d in geo["districts"]}


def rights_of(client: httpx.Client, header: dict[str, str], parcel: str) -> dict[str, Any]:
    return ok(client.get(f"/api/v1/parcels/{parcel}/land-rights", headers=header))


@pytest.fixture(scope="module")
def world(client: httpx.Client, token_factory) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """A WAU parcel registered through the PR1 API, a WAU family group with three
    members and a representative change, and a WAR group.

    Module-scoped, so it builds headers from the session-scoped `token_factory` (the
    `auth_header` fixture is function-scoped)."""

    def auth_header(key: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token_factory(key)}"}

    officer = auth_header("land_officer")
    case = m6_flow.case_with_submitted_survey(client, auth_header)
    assert m6_flow.accept(client, officer, case["survey"]["id"]).status_code == 200
    approved = m6_flow.approve(client, officer, case["app"]["id"])
    assert approved.status_code == 200, approved.text
    parcel = m6_flow.officer_view(client, officer, case["app"]["id"])["registeredParcelId"]
    assert parcel is not None
    ownership = ok(client.get(f"/api/v1/parcels/{parcel}/ownership", headers=officer))
    wau = auth_header("officer_wau")
    found = ok(client.get("/api/v1/land-register/persons?q=Synthetic", headers=wau))["items"]
    assert len(found) >= 3, found
    a, b, c = (p["id"] for p in found[:3])
    districts = district_ids(client, wau)
    group = ok(
        client.post(
            "/api/v1/landholding-groups",
            headers=wau,
            json={
                "name": f"Synthetic Family {uuid4().hex[:6]}",
                "classificationCode": "FAMILY",
                "districtId": districts["WAU"],
                "evidenceReference": "SYN-EVIDENCE-0001",
                "evidenceNote": "Synthetic family declaration (prototype).",
            },
        ),
        201,
    )["id"]
    members = {
        p: ok(
            client.post(
                f"/api/v1/landholding-groups/{group}/members",
                headers=wau,
                json={"personId": p, "startDate": TODAY, "evidenceReference": "SYN-MEMBER-01"},
            ),
            201,
        )["id"]
        for p in (a, b, c)
    }
    rep_a = ok(
        client.post(
            f"/api/v1/landholding-groups/{group}/representatives",
            headers=wau,
            json={"personId": a, "startDate": TODAY, "evidenceReference": "SYN-REP-01"},
        ),
        201,
    )["id"]
    war_group = ok(
        client.post(
            "/api/v1/landholding-groups",
            headers=auth_header("district_war"),
            json={
                "name": f"Synthetic Community {uuid4().hex[:6]}",
                "classificationCode": "COMMUNITY",
                "districtId": districts["WAR"],
            },
        ),
        201,
    )["id"]
    return {
        "parcel": parcel,
        "interests": ownership["interests"],
        "group": group,
        "war_group": war_group,
        "persons": (a, b, c),
        "members": members,
        "rep_a": rep_a,
    }


# =============================================================================
# Scenario 1 and 2: the PR1 link and an individual-held right
# =============================================================================
class TestPr1OwnershipLink:
    def test_api_registration_produces_one_linked_ownership_right(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        view = rights_of(client, auth_header("registrar_wau"), world["parcel"])
        owners = [r for r in view["rights"] if r["rightTypeCode"] == "OWNERSHIP"]
        current = [i for i in world["interests"] if i.get("isCurrent", True)]
        assert len(owners) == 1 and len(current) == 1
        own = owners[0]
        assert own["pr1OwnershipInterestId"] == current[0]["id"]
        assert own["origin"] == "PR1_SYNC" and own["status"] == "ACTIVE"
        assert own["holderType"] == "PERSON" and own["pr1InterestType"] == "FREEHOLD_SOLE"
        assert (own["shareNumerator"], own["shareDenominator"]) == (1, 1)
        assert view["districtCode"] == "WAU" and view["parcelStatus"] == "REGISTERED"
        assert [e["eventType"] for e in view["events"] if e["landRightId"] == own["id"]] == [
            "CREATED"
        ]
        assert "LEGAL VALIDATION REQUIRED" in view["notice"]

    def test_ownership_is_never_registered_or_ended_through_the_register(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        registrar = auth_header("registrar_wau")
        refused = client.post(
            f"/api/v1/parcels/{world['parcel']}/land-rights",
            headers=registrar,
            json={
                "rightTypeCode": "OWNERSHIP",
                "holderType": "PERSON",
                "holderId": world["persons"][0],
                "effectiveFrom": TODAY,
            },
        )
        assert refused.status_code == 422 and code(refused) == "ownership_is_pr1"
        own = next(
            r
            for r in rights_of(client, registrar, world["parcel"])["rights"]
            if r["rightTypeCode"] == "OWNERSHIP"
        )
        ended = client.post(
            f"/api/v1/land-rights/{own['id']}/end",
            headers=auth_header("registrar_wau"),
            json={"effectiveTo": TODAY, "reason": "must be refused"},
        )
        assert ended.status_code == 409 and code(ended) == "pr1_linked_right"

    def test_individual_held_right_with_history(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        registrar = auth_header("registrar_wau")
        right = ok(
            client.post(
                f"/api/v1/parcels/{world['parcel']}/land-rights",
                headers=registrar,
                json={
                    "rightTypeCode": "LEASEHOLD",
                    "holderType": "PERSON",
                    "holderId": world["persons"][1],
                    "effectiveFrom": TODAY,
                    "sourceInstrumentReference": "SYN-LEASE-0001",
                },
            ),
            201,
        )["id"]
        detail = ok(client.get(f"/api/v1/land-rights/{right}", headers=registrar))
        r = detail["right"]
        assert (r["holderType"], r["holderId"], r["parcelId"]) == (
            "PERSON",
            world["persons"][1],
            world["parcel"],
        )
        assert r["rightTypeCode"] == "LEASEHOLD" and r["origin"] == "RIGHTS_REGISTER"
        assert r["status"] == "ACTIVE" and r["rightRef"].startswith("LR-")
        assert [e["eventType"] for e in detail["events"]] == ["CREATED"]
        # Jurisdiction: the WAR registrar is refused the same right.
        war = client.get(f"/api/v1/land-rights/{right}", headers=auth_header("officer_war"))
        assert war.status_code == 403 and code(war) == "outside_jurisdiction"

    def test_register_writes_need_the_grant(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        refused = client.post(
            f"/api/v1/parcels/{world['parcel']}/land-rights",
            headers=auth_header("officer_wau"),
            json={
                "rightTypeCode": "OCCUPANCY_USE",
                "holderType": "PERSON",
                "holderId": world["persons"][0],
                "effectiveFrom": TODAY,
            },
        )
        assert refused.status_code == 403 and code(refused) == "forbidden"
        unknown = client.post(
            f"/api/v1/parcels/{world['parcel']}/land-rights",
            headers=auth_header("registrar_wau"),
            json={"rightTypeCode": "OCCUPANCY_USE", "effectiveFrom": TODAY, "isLegal": True},
        )
        assert unknown.status_code == 422


# =============================================================================
# Scenarios 3, 4 and 5: group, representative history, rights history
# =============================================================================
class TestGroupsAndRights:
    def test_group_detail_members_and_evidence(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        g = ok(
            client.get(
                f"/api/v1/landholding-groups/{world['group']}", headers=auth_header("officer_wau")
            )
        )
        assert g["groupRef"].startswith("LHG-") and g["classificationCode"] == "FAMILY"
        assert g["districtCode"] == "WAU" and g["evidenceReference"] == "SYN-EVIDENCE-0001"
        assert {m["personId"] for m in g["members"] if m["status"] == "ACTIVE"} == set(
            world["persons"]
        )
        assert "LEGAL VALIDATION REQUIRED" in g["notice"]
        duplicate = client.post(
            f"/api/v1/landholding-groups/{world['group']}/members",
            headers=auth_header("officer_wau"),
            json={"personId": world["persons"][0], "startDate": TODAY},
        )
        assert duplicate.status_code == 409 and code(duplicate) == "member_already_active"

    def test_representative_a_is_replaced_by_b_and_kept_in_history(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        wau = auth_header("officer_wau")
        a, b, _ = world["persons"]
        second_primary = client.post(
            f"/api/v1/landholding-groups/{world['group']}/representatives",
            headers=wau,
            json={"personId": b, "startDate": TODAY},
        )
        assert second_primary.status_code == 409
        assert code(second_primary) == "primary_representative_exists"
        rep_b = ok(
            client.post(
                f"/api/v1/landholding-groups/{world['group']}/representatives",
                headers=wau,
                json={
                    "personId": b,
                    "startDate": TODAY,
                    "replacesRepresentativeId": world["rep_a"],
                    "replacementReason": "Synthetic change of representative",
                },
            ),
            201,
        )["id"]
        g = ok(client.get(f"/api/v1/landholding-groups/{world['group']}", headers=wau))
        reps = {r["id"]: r for r in g["representatives"]}
        assert reps[world["rep_a"]]["status"] == "ENDED" and reps[world["rep_a"]]["personId"] == a
        assert reps[world["rep_a"]]["endReason"] == "Synthetic change of representative"
        assert reps[rep_b]["status"] == "ACTIVE" and reps[rep_b]["personId"] == b
        kinds = [h["kind"] for h in g["history"]]
        assert kinds.count("REPRESENTATIVE_APPOINTED") == 2 and "REPRESENTATIVE_ENDED" in kinds
        world["rep_b"] = rep_b

    def test_member_end_and_consent_evidence(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        wau = auth_header("officer_wau")
        c = world["persons"][2]
        ok(
            client.post(
                f"/api/v1/landholding-groups/{world['group']}/members/{world['members'][c]}/end",
                headers=wau,
                json={"endDate": TODAY, "reason": "Synthetic end of membership"},
            )
        )
        again = client.post(
            f"/api/v1/landholding-groups/{world['group']}/members/{world['members'][c]}/end",
            headers=wau,
            json={"endDate": TODAY, "reason": "Synthetic end of membership"},
        )
        assert again.status_code == 409 and code(again) == "already_ended"
        b = world["persons"][1]
        ok(
            client.post(
                f"/api/v1/landholding-groups/{world['group']}/consent-records",
                headers=wau,
                json={
                    "subjectKind": "OTHER",
                    "subjectReference": "SYN-CASE-0001",
                    "respondentKind": "MEMBER",
                    "memberId": world["members"][b],
                    "response": "ACKNOWLEDGED",
                    "respondedOn": TODAY,
                    "evidenceReference": "SYN-MINUTES-0001",
                },
            ),
            201,
        )
        ended_respondent = client.post(
            f"/api/v1/landholding-groups/{world['group']}/consent-records",
            headers=wau,
            json={
                "subjectKind": "OTHER",
                "respondentKind": "MEMBER",
                "memberId": world["members"][c],
                "response": "CONSENTED",
                "respondedOn": TODAY,
            },
        )
        assert ended_respondent.status_code == 409
        g = ok(client.get(f"/api/v1/landholding-groups/{world['group']}", headers=wau))
        assert [m["status"] for m in g["members"] if m["personId"] == c] == ["ENDED"]
        assert len(g["consents"]) == 1 and "does not count" in g["consentNotice"]
        assert not any("threshold" in k.lower() or "quorum" in k.lower() for k in g)

    def test_group_held_right_then_ended(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        registrar = auth_header("registrar_wau")
        group_ownership = client.post(
            f"/api/v1/parcels/{world['parcel']}/land-rights",
            headers=registrar,
            json={
                "rightTypeCode": "FAMILY_COMMUNITY_OWNERSHIP",
                "holderType": "LANDHOLDING_GROUP",
                "holderId": world["group"],
                "effectiveFrom": TODAY,
            },
        )
        # The PR1 sole owner already holds the whole parcel.
        assert group_ownership.status_code == 409
        assert code(group_ownership) == "ownership_share_exceeded"
        right = ok(
            client.post(
                f"/api/v1/parcels/{world['parcel']}/land-rights",
                headers=registrar,
                json={
                    "rightTypeCode": "OCCUPANCY_USE",
                    "holderType": "LANDHOLDING_GROUP",
                    "holderId": world["group"],
                    "effectiveFrom": TODAY,
                    "sourceInstrumentReference": "SYN-OCCUPANCY-0001",
                },
            ),
            201,
        )["id"]
        g = ok(client.get(f"/api/v1/landholding-groups/{world['group']}", headers=registrar))
        assert [h["id"] for h in g["heldRights"]] == [right]
        ok(
            client.post(
                f"/api/v1/land-rights/{right}/end",
                headers=registrar,
                json={"effectiveTo": TODAY, "reason": "Synthetic end of occupancy"},
            )
        )
        detail = ok(client.get(f"/api/v1/land-rights/{right}", headers=registrar))
        assert detail["right"]["status"] == "ENDED" and detail["right"]["effectiveTo"] == TODAY
        assert [e["eventType"] for e in detail["events"]] == ["CREATED", "ENDED"]
        listed = rights_of(client, registrar, world["parcel"])["rights"]
        assert any(r["id"] == right and r["status"] == "ENDED" for r in listed)
        again = client.post(
            f"/api/v1/land-rights/{right}/end",
            headers=registrar,
            json={"effectiveTo": TODAY, "reason": "Synthetic end of occupancy"},
        )
        assert again.status_code == 409 and code(again) == "already_ended"

    def test_parcel_classification_is_historised(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        registrar = auth_header("registrar_wau")
        body = {"classificationCode": "FAMILY", "basisNote": "Synthetic basis for the demo"}
        ok(
            client.post(
                f"/api/v1/parcels/{world['parcel']}/landholding-classification",
                headers=registrar,
                json=body,
            ),
            201,
        )
        same = client.post(
            f"/api/v1/parcels/{world['parcel']}/landholding-classification",
            headers=registrar,
            json=body,
        )
        assert same.status_code == 409 and code(same) == "classification_unchanged"
        wrong = client.post(
            f"/api/v1/parcels/{world['parcel']}/landholding-classification",
            headers=registrar,
            json={"classificationCode": "OTHER_GROUP", "basisNote": "Synthetic basis"},
        )
        assert wrong.status_code == 422 and code(wrong) == "classification_not_for_parcels"


# =============================================================================
# Scenario 6: restrictions are recorded, visible, audited and RECORDED ONLY
# =============================================================================
class TestRestrictions:
    def test_record_view_audit_and_release(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        registrar = auth_header("registrar_wau")
        own = next(
            r
            for r in rights_of(client, registrar, world["parcel"])["rights"]
            if r["rightTypeCode"] == "OWNERSHIP"
        )
        restriction = ok(
            client.post(
                f"/api/v1/parcels/{world['parcel']}/restrictions",
                headers=registrar,
                json={
                    "rightTypeCode": "ADMINISTRATIVE_RESTRICTION",
                    "basis": "ADMINISTRATIVE",
                    "sourceAuthority": "SL-DLRBVP Prototype Registry Authority",
                    "sourceReference": "SYN-ORDER-0002",
                    "affectedRightId": own["id"],
                    "effectiveFrom": TODAY,
                },
            ),
            201,
        )["id"]
        for viewer in ("lfc_audit", "national_admin", "officer_wau", "district_admin"):
            view = rights_of(client, auth_header(viewer), world["parcel"])
            found = [r for r in view["restrictions"] if r["id"] == restriction]
            assert found, viewer
            facts = found[0]["restriction"]
            assert facts["enforcement"] == "RECORDED_ONLY" and facts["affectedRightId"] == own["id"]
            assert "RECORDED ONLY" in view["restrictionNotice"]
        # lfc.audit holds restriction:view but no right:view? It holds both; a restriction
        # never appears among the rights.
        assert all(
            r["id"] != restriction for r in rights_of(client, registrar, world["parcel"])["rights"]
        )
        audit = ok(
            client.get(
                "/api/v1/compliance/audit-events?action=RESTRICTION_RECORDED&pageSize=100",
                headers=auth_header("lfc_audit"),
            )
        )
        assert any(str(i.get("resourceId")) == restriction for i in audit["items"])
        # restriction:apply records but does not release; restriction:manage releases.
        refused = client.post(
            f"/api/v1/land-rights/{restriction}/release",
            headers=registrar,
            json={"effectiveTo": TODAY, "reason": "registrar cannot release"},
        )
        assert refused.status_code == 403
        ended = client.post(
            f"/api/v1/land-rights/{restriction}/end",
            headers=registrar,
            json={"effectiveTo": TODAY, "reason": "a restriction is not ended"},
        )
        assert ended.status_code == 409 and code(ended) == "use_release"
        ok(
            client.post(
                f"/api/v1/land-rights/{restriction}/release",
                headers=auth_header("lfc_audit"),
                json={"effectiveTo": TODAY, "reason": "Synthetic release"},
            )
        )
        detail = ok(
            client.get(f"/api/v1/land-rights/{restriction}", headers=auth_header("lfc_audit"))
        )
        assert detail["right"]["status"] == "RELEASED"
        assert [e["eventType"] for e in detail["events"]] == ["CREATED", "RELEASED"]

    def test_restriction_types_only(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        bad = client.post(
            f"/api/v1/parcels/{world['parcel']}/restrictions",
            headers=auth_header("registrar_wau"),
            json={
                "rightTypeCode": "LEASEHOLD",
                "basis": "OTHER",
                "sourceAuthority": "Synthetic",
                "sourceReference": "SYN-X",
                "effectiveFrom": TODAY,
            },
        )
        assert bad.status_code == 422 and code(bad) == "not_a_restriction_type"


# =============================================================================
# Scenario 7: district isolation
# =============================================================================
class TestDistrictIsolation:
    def test_war_staff_cannot_reach_wau_groups_rights_or_restrictions(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        war = auth_header("officer_war")
        group = world["group"]
        for path in (
            f"/api/v1/landholding-groups/{group}",
            f"/api/v1/parcels/{world['parcel']}/land-rights",
        ):
            response = client.get(path, headers=war)
            assert response.status_code == 403 and code(response) == "outside_jurisdiction", path
        listed = ok(client.get("/api/v1/landholding-groups?pageSize=100", headers=war))
        assert all(i["districtCode"] == "WAR" for i in listed["items"])
        assert group not in {i["id"] for i in listed["items"]}
        assert world["war_group"] in {i["id"] for i in listed["items"]}
        for path, body in (
            (
                f"/api/v1/landholding-groups/{group}/members",
                {"personId": world["persons"][0], "startDate": TODAY},
            ),
            (
                f"/api/v1/landholding-groups/{group}/representatives",
                {"personId": world["persons"][0], "startDate": TODAY},
            ),
            (
                f"/api/v1/parcels/{world['parcel']}/restrictions",
                {
                    "rightTypeCode": "RESTRICTION",
                    "basis": "OTHER",
                    "sourceAuthority": "Synthetic",
                    "sourceReference": "SYN-X",
                    "effectiveFrom": TODAY,
                },
            ),
        ):
            response = client.post(path, headers=war, json=body)
            assert response.status_code == 403 and code(response) == "outside_jurisdiction", path
        parcel_ref = rights_of(client, auth_header("registrar_wau"), world["parcel"])["parcelRef"]
        lookup = client.get(f"/api/v1/land-register/parcels?ref={parcel_ref}", headers=war)
        assert lookup.status_code == 404  # never confirms another district's parcel exists
        persons = ok(client.get("/api/v1/land-register/persons?q=Synthetic", headers=war))["items"]
        assert not set(world["persons"]) & {p["id"] for p in persons}

    def test_wau_staff_cannot_reach_the_war_group(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        wau = auth_header("officer_wau")
        response = client.get(f"/api/v1/landholding-groups/{world['war_group']}", headers=wau)
        assert response.status_code == 403 and code(response) == "outside_jurisdiction"
        listed = ok(client.get("/api/v1/landholding-groups?pageSize=100", headers=wau))
        assert world["war_group"] not in {i["id"] for i in listed["items"]}
        # A WAU registrar cannot name a WAR group as a holder (body-addressed check).
        holder = client.post(
            f"/api/v1/parcels/{world['parcel']}/land-rights",
            headers=auth_header("registrar_wau"),
            json={
                "rightTypeCode": "OCCUPANCY_USE",
                "holderType": "LANDHOLDING_GROUP",
                "holderId": world["war_group"],
                "effectiveFrom": TODAY,
            },
        )
        assert holder.status_code == 403 and code(holder) == "outside_jurisdiction"
        # Creating a group in another district is refused.
        geo = district_ids(client, wau)
        create = client.post(
            "/api/v1/landholding-groups",
            headers=wau,
            json={
                "name": "Synthetic Probe",
                "classificationCode": "FAMILY",
                "districtId": geo["WAR"],
            },
        )
        assert create.status_code == 403 and code(create) == "outside_jurisdiction"

    def test_national_reads_both_and_writes_nothing(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any]
    ) -> None:
        admin = auth_header("national_admin")
        listed = ok(client.get("/api/v1/landholding-groups?pageSize=100", headers=admin))
        ids = {i["id"] for i in listed["items"]}
        assert {world["group"], world["war_group"]} <= ids
        create = client.post(
            "/api/v1/landholding-groups",
            headers=admin,
            json={
                "name": "Synthetic Probe",
                "classificationCode": "FAMILY",
                "districtId": NO_SUCH_ID,
            },
        )
        assert create.status_code == 403 and code(create) == "forbidden"

    def test_unknown_ids_are_404_not_403(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        wau = auth_header("officer_wau")
        for path in (
            f"/api/v1/landholding-groups/{NO_SUCH_ID}",
            f"/api/v1/land-rights/{NO_SUCH_ID}",
        ):
            assert client.get(path, headers=wau).status_code == 404, path


# =============================================================================
# Scenario 8: citizens, surveyors and the public
# =============================================================================
class TestPrivacy:
    @pytest.mark.parametrize("who", ["citizen", "citizen_other", "surveyor", "lfc_finance"])
    def test_no_register_access(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, world: dict[str, Any], who: str
    ) -> None:
        header = auth_header(who)
        for path in (
            "/api/v1/landholding-groups",
            f"/api/v1/landholding-groups/{world['group']}",
            f"/api/v1/parcels/{world['parcel']}/land-rights",
            "/api/v1/land-register/reference",
            "/api/v1/land-register/persons?q=Synthetic",
        ):
            response = client.get(path, headers=header)
            assert response.status_code == 403 and code(response) == "forbidden", (who, path)
            assert "members" not in response.text and "Synthetic Person" not in response.text

    def test_public_gets_401(self, client: httpx.Client, world: dict[str, Any]) -> None:
        for path in (
            f"/api/v1/landholding-groups/{world['group']}",
            f"/api/v1/parcels/{world['parcel']}/land-rights",
        ):
            response = client.get(path)
            assert response.status_code == 401, path
