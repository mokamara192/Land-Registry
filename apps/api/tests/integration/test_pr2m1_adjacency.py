"""PR2-M1 correction: the adjacent-parcel query is filtered to the caller's jurisdiction.

Real Keycloak tokens, the running API and real PostGIS; nothing is mocked. A module
fixture registers three synthetic PROVISIONAL test parcels on the synthetic WAU/WAR
district line (latitude 8.38), at a location the server first confirms is CLEAR:

    A (WAU)  B (WAU)        A touches B along an edge (same district)
    C (WAR)                 A touches C along an edge (across the district line)

The adjacency of A is therefore a mixed result, and every caller below must receive only
the neighbours inside its own jurisdiction, with no trace of the others: not in the list,
the count, an identifier, a reference or an error detail.

Officer membership changes made here are reverted in `finally` blocks and audited.
"""

from __future__ import annotations

import random
from typing import Any

import httpx
import pytest

from tests.integration.fixture_types import AuthHeaderFactory
from tests.integration.test_pr2m1_jurisdiction import active_membership, code, detail

API_BASE = "http://localhost:8000"
NO_SUCH_ID = "00000000-0000-4000-8000-0000000000ab"
SIDE = 0.0002
#: The synthetic WAU/WAR boundary (app.db.seed DISTRICTS) and a free longitude band on it.
BORDER_LAT = 8.38
LON_BAND = (-13.29, -13.17)


def square(lon: float, lat: float) -> dict[str, Any]:
    ring = [[lon, lat], [lon + SIDE, lat], [lon + SIDE, lat + SIDE], [lon, lat + SIDE], [lon, lat]]
    return {"type": "Polygon", "coordinates": [[[round(x, 7), round(y, 7)] for x, y in ring]]}


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=30.0)


@pytest.fixture(scope="module")
def border(client: httpx.Client, token_factory) -> dict[str, dict[str, str]]:  # type: ignore[no-untyped-def]
    """A (WAU), B (WAU, east of A) and C (WAR, south of A), created by fatmata.officer."""
    header = {"Authorization": f"Bearer {token_factory('land_officer')}"}
    rng = random.SystemRandom()
    for _ in range(25):
        lon = round(rng.uniform(*LON_BAND), 4)
        lat = BORDER_LAT
        envelope = {
            "type": "Polygon",
            "coordinates": [
                [
                    [lon - SIDE, lat - 2 * SIDE],
                    [lon + 3 * SIDE, lat - 2 * SIDE],
                    [lon + 3 * SIDE, lat + 2 * SIDE],
                    [lon - SIDE, lat + 2 * SIDE],
                    [lon - SIDE, lat - 2 * SIDE],
                ]
            ],
        }
        probe = client.post("/api/v1/gis/validate", json={"geometry": envelope}, headers=header)
        if probe.status_code == 200 and probe.json()["spatialStatus"] == "CLEAR":
            break
    else:
        raise AssertionError("no clear location on the district line")
    created: dict[str, dict[str, str]] = {}
    for name, district, geometry in (
        ("A", "WAU", square(lon, lat)),
        ("B", "WAU", square(lon + SIDE, lat)),
        ("C", "WAR", square(lon, lat - SIDE)),
    ):
        response = client.post(
            "/api/v1/parcels",
            json={"districtCode": district, "geometry": geometry, "landUse": "RESIDENTIAL"},
            headers=header,
        )
        assert response.status_code == 201, response.text
        parcel = response.json()["parcel"]
        created[name] = {"id": parcel["id"], "ref": parcel["parcelRef"]}
    return created


def adjacency(client: httpx.Client, header: dict[str, str], parcel_id: str) -> httpx.Response:
    return client.get(f"/api/v1/parcels/{parcel_id}/adjacent-parcels", headers=header)


def refs(response: httpx.Response) -> set[str]:
    assert response.status_code == 200, response.text
    return {a["parcelRef"] for a in response.json()["adjacent"]}


def hides(response: httpx.Response, *parcels: dict[str, str]) -> bool:
    """None of the parcels' id or reference appears anywhere in the response."""
    body = response.text
    return all(p["id"] not in body and p["ref"] not in body for p in parcels)


class TestAdjacentParcelJurisdiction:
    def test_fixture_is_really_mixed_for_an_officer_of_both_districts(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        both = adjacency(client, auth_header("land_officer"), border["A"]["id"])
        assert refs(both) == {border["B"]["ref"], border["C"]["ref"]}

    def test_district_a_caller_gets_the_district_a_neighbour(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        response = adjacency(client, auth_header("officer_wau"), border["A"]["id"])
        assert border["B"]["ref"] in refs(response)

    def test_district_a_caller_never_sees_the_district_b_neighbour(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        response = adjacency(client, auth_header("officer_wau"), border["A"]["id"])
        assert refs(response) == {border["B"]["ref"]}
        # No count, id, reference or boundary of C anywhere in the body.
        assert len(response.json()["adjacent"]) == 1
        assert hides(response, border["C"])

    def test_district_b_caller_reading_its_own_parcel_sees_no_district_a_neighbour(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        response = adjacency(client, auth_header("officer_war"), border["C"]["id"])
        assert refs(response) == set()
        assert response.json()["adjacent"] == []
        assert hides(response, border["A"], border["B"])

    def test_district_b_caller_is_refused_a_district_a_parcel_without_leaking_it(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        response = adjacency(client, auth_header("officer_war"), border["A"]["id"])
        assert response.status_code == 403 and code(response) == "outside_jurisdiction"
        assert hides(response, border["B"], border["C"])
        assert border["A"]["ref"] not in response.text

    def test_national_caller_with_explicit_permission_and_scope_sees_both(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        for key in ("national_admin", "national_admin_checker"):
            response = adjacency(client, auth_header(key), border["A"]["id"])
            assert refs(response) == {border["B"]["ref"], border["C"]["ref"]}, key

    @pytest.mark.parametrize(
        "key", ["citizen", "citizen_other", "surveyor", "lfc_audit", "lfc_finance", "no_roles"]
    )
    def test_callers_without_a_parcel_read_permission_cannot_enumerate(
        self,
        client: httpx.Client,
        auth_header: AuthHeaderFactory,
        border: dict[str, Any],
        key: str,
    ) -> None:
        response = adjacency(client, auth_header(key), border["A"]["id"])
        assert response.status_code == 403 and code(response) == "forbidden", response.text
        assert hides(response, border["B"], border["C"])

    def test_a_nonexistent_parcel_stays_404(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        assert adjacency(client, auth_header("officer_wau"), NO_SUCH_ID).status_code == 404

    def test_unauthenticated_request_is_401(
        self, client: httpx.Client, border: dict[str, Any]
    ) -> None:
        response = client.get(f"/api/v1/parcels/{border['A']['id']}/adjacent-parcels")
        assert response.status_code == 401 and hides(response, border["B"], border["C"])

    def test_the_refused_anchor_is_audited_with_its_district(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        adjacency(client, auth_header("officer_war"), border["A"]["id"])
        found = client.get(
            "/api/v1/compliance/audit-events?action=PARCEL_VIEWED&outcome=DENIED&districtCode=WAU",
            headers=auth_header("national_admin"),
        )
        assert found.status_code == 200, found.text
        assert any(i["resourceId"] == border["A"]["id"] for i in found.json()["items"])

    def test_inactive_scope_fails_closed_and_restoring_it_restores_access(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        admin = auth_header("national_admin")
        officer = auth_header("officer_wau")
        membership = active_membership(
            detail(client, admin, "officer.wau"), "land_officer", "SLP-DLO-WAU"
        )
        scope = next(s for s in membership["scopes"] if s["status"] == "ACTIVE")
        geography = client.get("/api/v1/admin/reference/geography", headers=admin).json()
        wau = next(d["id"] for d in geography["districts"] if d["code"] == "WAU")
        revoked = client.post(
            f"/api/v1/admin/scopes/{scope['id']}/revoke",
            json={"reason": "PR2-M1 adjacency test: scope inactive"},
            headers=admin,
        )
        assert revoked.status_code == 200, revoked.text
        try:
            # Same token: with no ACTIVE scope the membership grants nothing.
            response = adjacency(client, officer, border["A"]["id"])
            assert response.status_code == 403, response.text
            assert hides(response, border["B"], border["C"])
        finally:
            restored = client.post(
                f"/api/v1/admin/memberships/{membership['id']}/scopes",
                json={
                    "scope": {"level": "DISTRICT", "districtId": wau},
                    "reason": "PR2-M1 adjacency test: scope restored",
                },
                headers=admin,
            )
            assert restored.status_code == 201, restored.text
        assert refs(adjacency(client, officer, border["A"]["id"])) == {border["B"]["ref"]}

    def test_inactive_membership_fails_closed_and_a_new_one_restores_access(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, border: dict[str, Any]
    ) -> None:
        admin = auth_header("national_admin")
        officer = auth_header("officer_wau")
        account = detail(client, admin, "officer.wau")
        membership = active_membership(account, "land_officer", "SLP-DLO-WAU")
        geography = client.get("/api/v1/admin/reference/geography", headers=admin).json()
        wau = next(d["id"] for d in geography["districts"] if d["code"] == "WAU")
        orgs = client.get("/api/v1/admin/organizations", headers=admin).json()["items"]
        office = next(o["id"] for o in orgs if o["code"] == "SLP-DLO-WAU")
        ended = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/end",
            json={"reason": "PR2-M1 adjacency test: membership inactive"},
            headers=admin,
        )
        assert ended.status_code == 200, ended.text
        try:
            response = adjacency(client, officer, border["A"]["id"])
            assert response.status_code == 403, response.text
            assert hides(response, border["B"], border["C"])
        finally:
            added = client.post(
                f"/api/v1/admin/users/{account['id']}/memberships",
                json={
                    "organizationId": office,
                    "role": "land_officer",
                    "scopes": [{"level": "DISTRICT", "districtId": wau}],
                    "reason": "PR2-M1 adjacency test: membership restored",
                },
                headers=admin,
            )
            assert added.status_code == 201, added.text
        assert refs(adjacency(client, officer, border["A"]["id"])) == {border["B"]["ref"]}
