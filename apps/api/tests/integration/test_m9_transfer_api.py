"""PR1-M9 ownership transfer over HTTP with REAL Keycloak tokens, the REAL ledger and S3.

Every step goes through the public API: the M6 flow registers a parcel for
`aminata.citizen`, the registration is anchored and its certificate issued, then
aminata transfers it to `ibrahim.citizen` and `fatmata.officer` approves.

Proves server-side authorisation (BOLA, wrong roles, read-only roles, parties
cannot decide), the opaque recipient code, the state machine over HTTP and the
privacy of the citizen views. Skips when the API, Keycloak or the ledger are not
reachable. Records are synthetic and live in the development database.
"""

from __future__ import annotations

import time
from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration.m6_flow import accept, approve, case_with_submitted_survey

API_BASE = "http://localhost:8000"
NO_SUCH = "00000000-0000-4000-8000-000000000000"


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=120.0)


def key() -> str:
    return f"m9-http-{uuid4()}"


def registered_and_certified(client: httpx.Client, auth_header) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """A parcel registered for aminata.citizen, anchored, with an ISSUED certificate."""
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    approved = approve(client, officer, case["app"]["id"])
    assert approved.status_code == 200, approved.text
    parcel = approved.json()["parcel"]["id"]
    deadline = time.monotonic() + 120
    while True:
        anchored = client.post(
            f"/api/v1/parcels/{parcel}/ledger/anchor", headers=officer, json={"processNow": True}
        )
        assert anchored.status_code == 200, anchored.text
        if anchored.json()["ledger"]["ledgerStatus"] == "ANCHORED":
            break
        if time.monotonic() > deadline:
            pytest.skip("the ledger did not anchor the registration within 120 s")
        time.sleep(3)
    issued = client.post(
        f"/api/v1/parcels/{parcel}/certificates",
        headers={**officer, "Idempotency-Key": key()},
        json={"processNow": True},
    )
    assert issued.status_code in (200, 201), issued.text
    certificate = issued.json()["certificate"]
    assert certificate["status"] == "ISSUED", certificate["status"]
    return {"parcel": parcel, "certificate": certificate}


def holding(client: httpx.Client, citizen: dict[str, str], parcel: str) -> dict[str, Any] | None:
    listed = client.get("/api/v1/me/parcels", headers=citizen)
    assert listed.status_code == 200, listed.text
    return next((h for h in listed.json()["items"] if h["parcelId"] == parcel), None)


def officer_detail(client: httpx.Client, officer: dict[str, str], transfer: str) -> dict[str, Any]:
    got = client.get(f"/api/v1/officer/transfers/{transfer}", headers=officer)
    assert got.status_code == 200, got.text
    return got.json()


class TestTransferRoutesAuthorisation:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/v1/me/parcels"),
            ("GET", "/api/v1/me/transfers"),
            ("POST", "/api/v1/me/transfers"),
            ("GET", "/api/v1/me/transfer-recipient-code"),
            ("POST", "/api/v1/me/transfer-recipients/resolve"),
            ("GET", "/api/v1/officer/transfers"),
            ("GET", f"/api/v1/officer/transfers/{NO_SUCH}"),
            ("POST", f"/api/v1/officer/transfers/{NO_SUCH}/approve"),
            ("GET", f"/api/v1/parcels/{NO_SUCH}/transfers"),
        ],
    )
    def test_every_transfer_route_requires_authentication(
        self, client: httpx.Client, method: str, path: str
    ) -> None:
        assert client.request(method, path, json={}).status_code == 401

    def test_there_is_no_public_transfer_or_ownership_route(self, client: httpx.Client) -> None:
        for path in ("/api/v1/transfers", "/api/v1/public/transfers", "/api/v1/public/owners"):
            assert client.get(path).status_code == 404, path

    @pytest.mark.parametrize("role_key", ["surveyor", "land_officer", "district_admin", "no_roles"])
    def test_only_citizens_request_transfers(self, client, auth_header, role_key: str) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/me/transfers",
            headers={**auth_header(role_key), "Idempotency-Key": key()},
            json={
                "parcelId": NO_SUCH,
                "recipientCode": "RCP-0000-0000-0000",
                "expectedOwnershipStateRef": f"osr:v1:{NO_SUCH}",
            },
        )
        assert response.status_code == 403, (role_key, response.text)

    @pytest.mark.parametrize("role_key", ["citizen", "surveyor", "district_admin", "no_roles"])
    def test_officer_transfer_views_are_refused(self, client, auth_header, role_key: str) -> None:  # type: ignore[no-untyped-def]
        headers = auth_header(role_key)
        assert client.get("/api/v1/officer/transfers", headers=headers).status_code == 403
        assert (
            client.get(f"/api/v1/officer/transfers/{NO_SUCH}", headers=headers).status_code == 403
        )

    @pytest.mark.parametrize(
        "role_key", ["citizen", "surveyor", "district_admin", "national_admin"]
    )
    def test_only_the_land_officer_may_decide(self, client, auth_header, role_key: str) -> None:  # type: ignore[no-untyped-def]
        headers = {**auth_header(role_key), "Idempotency-Key": key()}
        for action, body in (
            ("start-review", {"expectedVersion": 1}),
            ("approve", {"expectedVersion": 1}),
            ("reject", {"expectedVersion": 1, "reason": "Synthetic."}),
        ):
            response = client.post(
                f"/api/v1/officer/transfers/{NO_SUCH}/{action}", headers=headers, json=body
            )
            assert response.status_code == 403, (role_key, action, response.text)

    def test_land_officer_passes_the_guard(self, client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            f"/api/v1/officer/transfers/{NO_SUCH}/start-review",
            headers=auth_header("land_officer"),
            json={"expectedVersion": 1},
        )
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "transfer_not_found"

    def test_request_bodies_forbid_extra_fields(self, client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/me/transfers",
            headers={**auth_header("citizen"), "Idempotency-Key": key()},
            json={
                "parcelId": NO_SUCH,
                "recipientCode": "RCP-0000-0000-0000",
                "expectedOwnershipStateRef": f"osr:v1:{NO_SUCH}",
                "shareNumerator": 1,
                "toPersonId": NO_SUCH,
            },
        )
        assert response.status_code == 422, response.text


class TestTransferFlowOverHttp:
    def test_request_review_approve_with_bola_and_privacy(self, client, auth_header) -> None:  # type: ignore[no-untyped-def]
        owner, recipient = auth_header("citizen"), auth_header("citizen_other")
        officer, national = auth_header("land_officer"), auth_header("national_admin")
        case = registered_and_certified(client, auth_header)
        parcel = case["parcel"]

        code = client.get("/api/v1/me/transfer-recipient-code", headers=recipient)
        assert code.status_code == 200, code.text
        recipient_code = code.json()["recipientCode"]
        mine = holding(client, owner, parcel)
        assert mine is not None and mine["canRequestTransfer"], mine
        assert holding(client, recipient, parcel) is None

        # BOLA: the recipient cannot transfer someone else's parcel.
        body = {
            "parcelId": parcel,
            "recipientCode": recipient_code,
            "expectedOwnershipStateRef": mine["ownershipStateRef"],
        }
        stolen = client.post(
            "/api/v1/me/transfers", headers={**recipient, "Idempotency-Key": key()}, json=body
        )
        assert stolen.status_code == 403, stolen.text
        assert stolen.json()["error"]["code"] == "transfer_not_current_owner"
        # Stale state is refused.
        stale = client.post(
            "/api/v1/me/transfers",
            headers={**owner, "Idempotency-Key": key()},
            json={**body, "expectedOwnershipStateRef": f"osr:v1:{uuid4()}"},
        )
        assert stale.status_code == 409 and stale.json()["error"]["code"] == "transfer_stale"

        preview = client.post(
            "/api/v1/me/transfer-recipients/resolve",
            headers=owner,
            json={"recipientCode": recipient_code.lower()},
        )
        assert preview.status_code == 200, preview.text
        assert set(preview.json()) == {"recipientCode", "maskedName", "notice"}
        assert "*" in (preview.json()["maskedName"] or "*")

        request_key = key()
        created = client.post(
            "/api/v1/me/transfers",
            headers={**owner, "Idempotency-Key": request_key},
            json={**body, "notes": "Synthetic M9 HTTP transfer."},
        )
        assert created.status_code == 201, created.text
        transfer = created.json()
        assert transfer["status"] == "SUBMITTED" and transfer["direction"] == "OUTGOING"
        replay = client.post(
            "/api/v1/me/transfers",
            headers={**owner, "Idempotency-Key": request_key},
            json={**body, "notes": "Synthetic M9 HTTP transfer."},
        )
        assert replay.status_code in (200, 201) and replay.json()["id"] == transfer["id"]
        for forbidden in ("toPersonId", "fromPersonId", "requestCanonical", "internalNote"):
            assert forbidden not in transfer
        # Not visible to the recipient before approval; never to an unrelated citizen.
        assert (
            client.get(f"/api/v1/me/transfers/{transfer['id']}", headers=recipient).status_code
            == 404
        )

        # National admin may view, never decide; the parties cannot decide.
        detail = officer_detail(client, national, transfer["id"])
        assert detail["allowedActions"] == []
        detail = officer_detail(client, officer, transfer["id"])
        assert "START_REVIEW" in detail["allowedActions"]
        started = client.post(
            f"/api/v1/officer/transfers/{transfer['id']}/start-review",
            headers=officer,
            json={"expectedVersion": detail["version"]},
        )
        assert started.status_code == 200, started.text
        assert started.json()["status"] == "UNDER_REVIEW"
        # The owner can no longer cancel once under review.
        late = client.post(
            f"/api/v1/me/transfers/{transfer['id']}/cancel",
            headers=owner,
            json={"expectedVersion": started.json()["version"]},
        )
        assert (
            late.status_code == 409 and late.json()["error"]["code"] == "transfer_not_cancellable"
        )

        approved = client.post(
            f"/api/v1/officer/transfers/{transfer['id']}/approve",
            headers={**officer, "Idempotency-Key": key()},
            json={"expectedVersion": started.json()["version"], "processNow": True},
        )
        assert approved.status_code == 200, approved.text
        result = approved.json()["transfer"]
        assert result["status"] == "APPROVED"
        assert result["previousCertificate"]["status"] == "SUPERSEDED"
        assert [i["isCurrent"] for i in result["ownershipHistory"]] == [False, True]
        print(
            f"M9 HTTP evidence: transfer={result['transferRef']} ledger={result['ledgerStatus']} "
            f"tx={(result['anchor'] or {}).get('fabricTxId')} detail={approved.json()['processDetail']}"
        )

        # Ownership followed the transfer.
        assert holding(client, owner, parcel) is None
        assert holding(client, recipient, parcel) is not None
        incoming = client.get(f"/api/v1/me/transfers/{transfer['id']}", headers=recipient)
        assert incoming.status_code == 200 and incoming.json()["direction"] == "INCOMING"
        assert "fabricTxId" not in incoming.text and "payloadSha256" not in incoming.text
        # The old owner may not transfer again; read-only roles still cannot act.
        again = client.post(
            "/api/v1/me/transfers",
            headers={**owner, "Idempotency-Key": key()},
            json={**body, "expectedOwnershipStateRef": result["newOwnershipStateRef"]},
        )
        assert again.status_code == 403 and again.json()["error"]["code"] == (
            "transfer_not_current_owner"
        )
