"""PR1-M10 release proof: the complete PR1 lifecycle over HTTP, end to end.

Real Keycloak tokens, the real API (uvicorn in the test container), PostGIS,
private S3 storage and the real Fabric ledger. Every step of the master demo
scenario (PR1-M10 §40) is asserted in order and recorded as evidence:

    citizen application -> evidence upload -> submit -> officer review ->
    surveyor assignment -> field capture (points, photo) -> lost-ack replay ->
    sync -> submit with PostGIS validation -> officer accepts -> registration
    (parcel + initial ownership) -> Fabric anchor -> MATCH -> certificate PDF ->
    anchored -> VALID -> public verification -> genuine PDF MATCH / tampered
    MISMATCH -> transfer request -> officer approval -> ownership closed and
    opened -> transfer anchor -> MATCH -> previous certificate SUPERSEDED ->
    replacement certificate anchored and VALID -> history shows both periods.

Mobile-only steps are exercised through the same HTTP contract the shared React
Native app uses (assignment list, idempotent point sync, photo upload, replayed
sync after a lost acknowledgement). On-device offline storage (SQLCipher) and
GNSS are NOT exercised here: ANDROID NATIVE FIELD VALIDATION PENDING,
IOS DEVICE VALIDATION PENDING.

Also: the PR1 demo dataset (§38), failure demonstrations (§44, §45), HTTP
concurrency smoke (§50) and a prototype-scale latency smoke (§49).

Evidence (ids, refs, tx-id prefixes; no tokens, no personal data) is written to
$M10_EVIDENCE_DIR (default /test-results) when that directory exists. Records
are synthetic and stay in the development database. Not a legal title.
"""

from __future__ import annotations

import hashlib
import json
import os
import statistics
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration.conftest import ROLE_USERS
from tests.integration.m6_flow import PDF, complete_draft, neighbour, officer_view
from tests.integration.test_gis_api import clear_square

API_BASE = "http://localhost:8000"
EVIDENCE_DIR = Path(os.environ.get("M10_EVIDENCE_DIR", "/test-results"))
JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")
HEX64 = 64


def key(prefix: str) -> str:
    return f"m10-{prefix}-{uuid4()}"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ok(response: httpx.Response, *codes: int) -> dict[str, Any]:
    allowed = codes or (200,)
    assert response.status_code in allowed, f"{response.status_code}: {response.text[:600]}"
    return response.json() if response.content else {}


def poll(fn: Callable[[], Any], done: Callable[[Any], bool], seconds: float, what: str) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        value = fn()
        if done(value):
            return value
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out after {seconds:.0f} s waiting for {what}: {value}")
        time.sleep(3)


def write_evidence(name: str, data: Any) -> None:
    if EVIDENCE_DIR.is_dir():
        (EVIDENCE_DIR / name).write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    ready = httpx.get(f"{API_BASE}/api/v1/prototype-info", timeout=10.0).json()
    if ready.get("fabricEnabled") is not True:
        pytest.skip("FABRIC_ENABLED is false for the API under test; the release proof needs it")
    return httpx.Client(base_url=API_BASE, timeout=180.0)


# ---------------------------------------------------------------------------
# Lifecycle building blocks (each one asserts its own step)
# ---------------------------------------------------------------------------
def citizen_application(client: httpx.Client, citizen: dict[str, str]) -> dict[str, Any]:
    created = ok(client.post("/api/v1/applications", headers=citizen), 201)
    saved = ok(
        client.patch(
            f"/api/v1/applications/{created['id']}",
            headers=citizen,
            json=complete_draft(created["version"]),
        )
    )
    uploaded = ok(
        client.post(
            f"/api/v1/applications/{created['id']}/documents",
            headers=citizen,
            data={"documentType": "PROOF_OF_CLAIM", "expectedVersion": str(saved["version"])},
            files={"file": ("synthetic-m10-claim.pdf", PDF, "application/pdf")},
        ),
        201,
    )
    assert len(uploaded["document"]["sha256"]) == HEX64
    submitted = ok(
        client.post(
            f"/api/v1/applications/{created['id']}/submit",
            headers={**citizen, "Idempotency-Key": key("submit")},
            json={"expectedVersion": uploaded["applicationVersion"]},
        )
    )
    assert submitted["status"] == "SUBMITTED"
    return {"app": submitted, "document": uploaded["document"]}


def start_review(client: httpx.Client, officer: dict[str, str], app_id: str) -> None:
    version = officer_view(client, officer, app_id)["version"]
    started = ok(
        client.post(
            f"/api/v1/officer/applications/{app_id}/start-review",
            headers=officer,
            json={"expectedVersion": version},
        )
    )
    assert started["status"] == "UNDER_REVIEW"


def assign_survey(
    client: httpx.Client, officer: dict[str, str], surveyor: dict[str, str], app_id: str
) -> dict[str, Any]:
    subject = ok(client.get("/api/v1/me", headers=surveyor))["subject"]
    return ok(
        client.post(
            "/api/v1/surveys",
            headers=officer,
            json={
                "registrationApplicationId": app_id,
                "surveyPurpose": "NEW_REGISTRATION",
                "assignedSurveyorSubject": subject,
                "captureMethod": "GNSS_HANDHELD",
            },
        ),
        201,
    )


def field_points(geometry: dict[str, Any], captured: datetime) -> list[dict[str, Any]]:
    ring = geometry["coordinates"][0][:-1]
    return [
        {
            "clientPointUuid": str(uuid4()),
            "sequence": index,
            "latitude": lat,
            "longitude": lon,
            "horizontalAccuracyM": 3.5,
            "capturedAt": (captured + timedelta(seconds=20 * index)).isoformat(),
            "source": "DEVICE_GNSS",
        }
        for index, (lon, lat) in enumerate(ring, 1)
    ]


def capture_sync_submit(
    client: httpx.Client, surveyor: dict[str, str], survey: dict[str, Any], geometry: dict[str, Any]
) -> dict[str, Any]:
    """The field-capture contract of the mobile app, including a lost-ack replay."""
    survey_id = survey["id"]
    # Captured "offline" a few minutes ago; delivered on reconnect.
    points = field_points(geometry, datetime.now(UTC) - timedelta(minutes=10))
    sync_key = key("sync")
    synced = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/sync",
            headers={**surveyor, "Idempotency-Key": sync_key},
            json={"expectedVersion": survey.get("version", 1), "points": points},
        )
    )
    # The device never saw the acknowledgement and replays the same outbox entry.
    replay = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/sync",
            headers={**surveyor, "Idempotency-Key": sync_key},
            json={"expectedVersion": survey.get("version", 1), "points": points},
        )
    )
    assert replay["replayed"] is True and replay["version"] == synced["version"]
    assert len(replay["points"]) == len(points), "a replay must not duplicate points"
    photo_key = key("photo")
    photo = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/photos",
            headers={**surveyor, "Idempotency-Key": photo_key},
            data={"expectedVersion": str(synced["version"])},
            files={"file": ("m10-field.jpg", JPEG, "image/jpeg")},
        ),
        201,
    )
    again = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/photos",
            headers={**surveyor, "Idempotency-Key": photo_key},
            data={"expectedVersion": str(synced["version"])},
            files={"file": ("m10-field.jpg", JPEG, "image/jpeg")},
        ),
        201,
    )
    assert again["replayed"] is True and again["id"] == photo["id"]
    assert "objectKey" not in photo
    submitted = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/submit",
            headers={**surveyor, "Idempotency-Key": key("survey-submit")},
            json={"expectedVersion": photo["surveyVersion"]},
        )
    )
    assert submitted["status"] == "SUBMITTED_FOR_REVIEW"
    return {"submitted": submitted, "points": len(points), "photo": photo["id"]}


def qa_approve(client: httpx.Client, qa: dict[str, str], survey_id: str) -> dict[str, Any]:
    """PR2-M3: technical QA by a synthetic QA surveyor who is not the assigned surveyor."""
    detail = ok(client.get(f"/api/v1/survey-qa/surveys/{survey_id}", headers=qa))
    assert "START_QA" in detail["allowedActions"], detail["allowedActions"]
    version = detail["captureVersion"]
    ok(
        client.post(
            f"/api/v1/survey-qa/surveys/{survey_id}/start",
            headers=qa,
            json={"expectedSurveyVersion": version},
        )
    )
    approved = ok(
        client.post(
            f"/api/v1/survey-qa/surveys/{survey_id}/approve",
            headers={**qa, "Idempotency-Key": key("qa")},
            json={"expectedSurveyVersion": version},
        )
    )
    assert approved["surveyStatus"] == "QA_APPROVED"
    return approved


def accept_survey(client: httpx.Client, officer: dict[str, str], survey_id: str) -> None:
    detail = ok(client.get(f"/api/v1/officer/surveys/{survey_id}", headers=officer))
    ok(
        client.post(
            f"/api/v1/officer/surveys/{survey_id}/accept",
            headers={**officer, "Idempotency-Key": key("accept")},
            json={
                "expectedApplicationVersion": detail["application"]["version"],
                "expectedSurveyVersion": detail["captureVersion"],
            },
        )
    )


def approve_registration(
    client: httpx.Client, officer: dict[str, str], app_id: str, idem: str | None = None
) -> httpx.Response:
    version = officer_view(client, officer, app_id)["version"]
    return client.post(
        f"/api/v1/officer/applications/{app_id}/approve-registration",
        headers={**officer, "Idempotency-Key": idem or key("approve")},
        json={"expectedVersion": version, "interestType": "FREEHOLD_SOLE"},
    )


def surveyed_case(client: httpx.Client, h: dict[str, dict[str, str]], geometry=None):  # type: ignore[no-untyped-def]
    case = citizen_application(client, h["citizen"])
    app_id = case["app"]["id"]
    start_review(client, h["officer"], app_id)
    shape = geometry or clear_square(client, h["officer"])
    survey = assign_survey(client, h["officer"], h["surveyor"], app_id)
    capture = capture_sync_submit(client, h["surveyor"], survey, shape)
    qa_approve(client, h["qa"], survey["id"])
    accept_survey(client, h["officer"], survey["id"])
    return {**case, "survey": survey, "capture": capture, "geometry": shape}


def anchor_registration(client: httpx.Client, officer: dict[str, str], parcel: str) -> dict:  # type: ignore[type-arg]
    def attempt() -> dict[str, Any]:
        return ok(
            client.post(
                f"/api/v1/parcels/{parcel}/ledger/anchor",
                headers=officer,
                json={"processNow": True},
            )
        )

    return poll(attempt, lambda r: r["ledger"]["ledgerStatus"] == "ANCHORED", 180, "anchor")


def issue_certificate(client: httpx.Client, officer: dict[str, str], parcel: str) -> dict:  # type: ignore[type-arg]
    issued = ok(
        client.post(
            f"/api/v1/parcels/{parcel}/certificates",
            headers={**officer, "Idempotency-Key": key("issue")},
            json={"processNow": True},
        ),
        200,
        201,
    )["certificate"]

    def current() -> dict[str, Any]:
        return ok(client.get(f"/api/v1/certificates/{issued['id']}", headers=officer))

    return poll(current, lambda c: c["status"] == "ISSUED", 180, "certificate ISSUED")


def public_view(client: httpx.Client, public_id: str) -> dict[str, Any]:
    return ok(client.get(f"/api/v1/public/certificates/{public_id}"))


def pdf_check(client: httpx.Client, public_id: str, payload: bytes) -> dict[str, Any]:
    return ok(
        client.post(
            f"/api/v1/public/certificates/{public_id}/pdf-check",
            files={"file": ("certificate.pdf", payload, "application/pdf")},
        )
    )


def registered_certified(client: httpx.Client, h: dict[str, dict[str, str]]) -> dict[str, Any]:
    case = surveyed_case(client, h)
    approved = ok(approve_registration(client, h["officer"], case["app"]["id"]))
    parcel = approved["parcel"]["id"]
    anchor_registration(client, h["officer"], parcel)
    return {
        **case,
        "parcel": parcel,
        "certificate": issue_certificate(client, h["officer"], parcel),
    }


@pytest.fixture(scope="module")
def roles(
    keycloak_token_endpoint: str,
    test_client_id: str,
    test_client_secret: str,
    demo_password: str,
) -> dict[str, dict[str, str]]:
    """Module-scoped headers built from fresh tokens.

    The function-scoped ``auth_header`` cannot back a module fixture, and its session
    cache may hold tokens minted long before this module starts (lifespan 900 s), so
    this module logs each synthetic user in once, at module start.
    """

    def header(role_key: str) -> dict[str, str]:
        response = httpx.post(
            keycloak_token_endpoint,
            data={
                "grant_type": "password",
                "client_id": test_client_id,
                "client_secret": test_client_secret,
                "username": ROLE_USERS[role_key],
                "password": demo_password,
                "scope": "openid profile email",
            },
            timeout=20.0,
        )
        assert response.status_code == 200, f"login failed for {role_key}: {response.status_code}"
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return {
        "citizen": header("citizen"),
        "other": header("citizen_other"),
        "surveyor": header("surveyor"),
        # PR2-M3: the synthetic QA surveyor of WAU (never the capturing surveyor).
        "qa": header("surveyor_wau"),
        "officer": header("land_officer"),
        "district": header("district_admin"),
        "national": header("national_admin"),
    }


# ---------------------------------------------------------------------------
# The master demo scenario (§40): one module-scoped run, asserted step by step
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def lifecycle(client: httpx.Client, roles: dict[str, dict[str, str]]) -> dict[str, Any]:
    h = roles
    steps: list[dict[str, Any]] = []
    started = time.monotonic()

    def step(n: int, title: str, **facts: Any) -> None:
        steps.append(
            {"step": n, "title": title, "atSeconds": round(time.monotonic() - started, 1), **facts}
        )

    me = ok(client.get("/api/v1/me", headers=h["citizen"]))
    assert "citizen" in me["roles"]
    step(1, "citizen authenticated (Keycloak token, citizen role)")

    case = citizen_application(client, h["citizen"])
    app_id = case["app"]["id"]
    step(2, "citizen started an application", applicationRef=case["app"]["referenceNo"])
    step(3, "citizen uploaded synthetic evidence", documentSha256=case["document"]["sha256"][:12])
    step(4, "citizen submitted", status=case["app"]["status"])

    start_review(client, h["officer"], app_id)
    step(5, "officer started the review", status="UNDER_REVIEW")
    geometry = clear_square(client, h["officer"])
    survey = assign_survey(client, h["officer"], h["surveyor"], app_id)
    step(6, "officer assigned the surveyor", surveyId=survey["id"])
    assigned = ok(client.get("/api/v1/surveys/assigned", headers=h["surveyor"]))["items"]
    assert survey["id"] in {s["id"] for s in assigned}
    step(7, "surveyor downloaded the task (assignment list)")
    capture = capture_sync_submit(client, h["surveyor"], survey, geometry)
    step(8, "field capture recorded offline (points time-stamped before delivery)")
    step(9, "GPS boundary points captured", points=capture["points"])
    step(10, "photo evidence attached (private storage, idempotent)", photoId=capture["photo"])
    step(11, "reconnect: lost acknowledgement replayed without duplicates")
    validation = capture["submitted"]["validation"]
    step(12, "survey synced and submitted", status=capture["submitted"]["status"])
    assert validation["geometryValid"] is True and validation["spatialStatus"] == "CLEAR"
    assert validation["measurementSrid"] == 32628
    step(
        13,
        "PostGIS validated the geometry",
        spatialStatus=validation["spatialStatus"],
        areaSqm=validation["measurement"]["areaSqm"],
    )
    # PR2-M3 (ADR-0022 C-4, AC2-29): the one inserted, mandatory QA step before PR1 step 14.
    # The capturing surveyor cannot QA their own survey; a distinct QA surveyor does.
    own = client.post(
        f"/api/v1/survey-qa/surveys/{survey['id']}/start",
        headers=h["surveyor"],
        json={"expectedSurveyVersion": capture["submitted"]["version"]},
    )
    assert own.status_code == 403, own.text
    qa = qa_approve(client, h["qa"], survey["id"])
    steps.append(
        {
            "step": "13a",
            "title": "QA surveyor approved the technical QA (PR2-M3)",
            "atSeconds": round(time.monotonic() - started, 1),
            "qaReviewId": qa["review"]["id"],
        }
    )
    accept_survey(client, h["officer"], survey["id"])
    step(14, "officer reviewed and accepted the survey")

    approved = ok(approve_registration(client, h["officer"], app_id))
    parcel = approved["parcel"]
    assert approved["applicationStatus"] == "REGISTERED" and parcel["status"] == "REGISTERED"
    step(15, "officer approved the registration", decision=approved["decision"]["decision"])
    step(
        16,
        "authoritative parcel created",
        parcelRef=parcel["parcelRef"],
        measurementSrid=parcel["measurementSrid"],
    )
    ownership = ok(client.get(f"/api/v1/parcels/{parcel['id']}/ownership", headers=h["officer"]))
    assert [i["isCurrent"] for i in ownership["interests"]] == [True]
    step(17, "initial ownership created", interests=len(ownership["interests"]))

    anchored = anchor_registration(client, h["officer"], parcel["id"])["ledger"]["anchor"]
    assert len(anchored["fabricTxId"]) == HEX64
    step(
        18,
        "registration anchored on Fabric",
        txPrefix=anchored["fabricTxId"][:16],
        block=anchored["blockNumber"],
    )
    verified = ok(
        client.post(f"/api/v1/parcels/{parcel['id']}/ledger/verify", headers=h["officer"])
    )
    assert verified["result"] == "MATCH", verified
    step(19, "registration verifies MATCH")

    certificate = issue_certificate(client, h["officer"], parcel["id"])
    pdf = client.get(f"/api/v1/certificates/{certificate['id']}/pdf", headers=h["officer"])
    assert pdf.status_code == 200 and pdf.headers["content-type"].startswith("application/pdf")
    genuine = pdf.content
    assert sha256(genuine) == certificate["pdfSha256"]
    step(
        20,
        "certificate PDF generated",
        certificateNumber=certificate["certificateNumber"],
        pdfSha256=certificate["pdfSha256"][:16],
    )
    assert len(certificate["issueTxId"] or "") == HEX64
    step(21, "certificate hash anchored", txPrefix=certificate["issueTxId"][:16])
    step(22, "certificate VALID (ISSUED)", status=certificate["status"])

    public_id = certificate["publicVerificationId"]
    assert certificate["verificationUrl"].endswith(f"/verify/{public_id}")
    view = public_view(client, public_id)
    assert view["result"] == "VALID" and view["integrity"] == "MATCH"
    assert "*" in (view["ownerName"] or "") and "Synthetic M6 Applicant" not in json.dumps(view)
    by_number = ok(
        client.get(f"/api/v1/public/certificate-numbers/{certificate['certificateNumber']}")
    )
    assert by_number["result"] == "VALID"
    step(23, "QR/public verification succeeds (owner masked)", publicResult=view["result"])
    assert pdf_check(client, public_id, genuine)["result"] == "MATCH"
    step(24, "genuine PDF verifies MATCH")
    tampered = genuine[:-2] + b"\n\n"
    assert pdf_check(client, public_id, tampered)["result"] == "MISMATCH"
    step(25, "tampered PDF verifies MISMATCH")

    recipient_code = ok(client.get("/api/v1/me/transfer-recipient-code", headers=h["other"]))[
        "recipientCode"
    ]
    holdings = ok(client.get("/api/v1/me/parcels", headers=h["citizen"]))["items"]
    mine = next(x for x in holdings if x["parcelId"] == parcel["id"])
    assert mine["canRequestTransfer"] is True
    transfer = ok(
        client.post(
            "/api/v1/me/transfers",
            headers={**h["citizen"], "Idempotency-Key": key("transfer")},
            json={
                "parcelId": parcel["id"],
                "recipientCode": recipient_code,
                "expectedOwnershipStateRef": mine["ownershipStateRef"],
                "notes": "Synthetic PR1-M10 release-proof transfer.",
            },
        ),
        201,
    )
    assert transfer["status"] == "SUBMITTED"
    step(26, "current owner requested the transfer", transferRef=transfer["transferRef"])

    detail = ok(client.get(f"/api/v1/officer/transfers/{transfer['id']}", headers=h["officer"]))
    started_review = ok(
        client.post(
            f"/api/v1/officer/transfers/{transfer['id']}/start-review",
            headers=h["officer"],
            json={"expectedVersion": detail["version"]},
        )
    )
    decided = ok(
        client.post(
            f"/api/v1/officer/transfers/{transfer['id']}/approve",
            headers={**h["officer"], "Idempotency-Key": key("transfer-approve")},
            json={"expectedVersion": started_review["version"], "processNow": True},
        )
    )["transfer"]
    assert decided["status"] == "APPROVED"
    step(27, "officer approved the transfer", decision=decided["decision"]["decision"])
    history = decided["ownershipHistory"]
    assert [i["isCurrent"] for i in history] == [False, True]
    assert history[0]["endReason"] == "TRANSFER" and history[0]["closedByTransferRef"]
    step(28, "previous ownership closed historically", endReason=history[0]["endReason"])
    step(29, "new ownership current", transferRef=history[1]["transferRef"])
    assert all(
        x["parcelId"] != parcel["id"]
        for x in ok(client.get("/api/v1/me/parcels", headers=h["citizen"]))["items"]
    )
    assert any(
        x["parcelId"] == parcel["id"]
        for x in ok(client.get("/api/v1/me/parcels", headers=h["other"]))["items"]
    )

    def transfer_detail() -> dict[str, Any]:
        return ok(client.get(f"/api/v1/officer/transfers/{transfer['id']}", headers=h["officer"]))

    def nudge_transfer() -> dict[str, Any]:
        current = transfer_detail()
        if current["ledgerStatus"] in ("FAILED_RETRYABLE", "FAILED_PERMANENT"):
            client.post(
                f"/api/v1/officer/transfers/{transfer['id']}/ledger/retry",
                headers=h["officer"],
                json={"processNow": True},
            )
        return current

    anchored_transfer = poll(
        nudge_transfer, lambda t: t["ledgerStatus"] == "ANCHORED", 240, "transfer anchor"
    )
    transfer_tx = anchored_transfer["anchor"]["fabricTxId"]
    step(
        30,
        "transfer anchored on Fabric",
        txPrefix=transfer_tx[:16],
        block=anchored_transfer["anchor"]["blockNumber"],
    )
    transfer_verified = ok(
        client.post(f"/api/v1/officer/transfers/{transfer['id']}/verify", headers=h["officer"])
    )
    assert transfer_verified["result"] == "MATCH", transfer_verified
    step(31, "transfer verifies MATCH")
    old_view = public_view(client, public_id)
    assert old_view["result"] == "SUPERSEDED" and old_view["integrity"] is None
    step(32, "previous certificate SUPERSEDED (not INVALID)", publicResult=old_view["result"])

    def replacement() -> dict[str, Any]:
        return ok(
            client.post(
                f"/api/v1/officer/transfers/{transfer['id']}/replacement-certificate",
                headers=h["officer"],
                json={"processNow": True},
            )
        )

    issued = poll(
        replacement,
        lambda r: r["certificate"] is not None and r["certificate"]["status"] == "ISSUED",
        240,
        "replacement certificate ISSUED",
    )["certificate"]
    new_detail = ok(client.get(f"/api/v1/certificates/{issued['id']}", headers=h["officer"]))
    assert new_detail["supersedesCertificateId"] == certificate["id"]
    assert new_detail["transferId"] == transfer["id"]
    step(33, "replacement certificate generated", certificateNumber=issued["certificateNumber"])
    assert len(issued["issueTxId"] or "") == HEX64
    step(34, "replacement certificate anchored", txPrefix=issued["issueTxId"][:16])
    new_view = public_view(client, new_detail["publicVerificationId"])
    assert new_view["result"] == "VALID" and new_view["integrity"] == "MATCH"
    old_view = public_view(client, public_id)
    assert old_view["supersededBy"] == issued["certificateNumber"]
    step(
        35,
        "new certificate verifies VALID; old one points to it",
        supersededBy=old_view["supersededBy"],
    )
    final = ok(client.get(f"/api/v1/parcels/{parcel['id']}/ownership", headers=h["officer"]))
    assert sorted(i["isCurrent"] for i in final["interests"]) == [False, True]
    events = [e["eventType"] for e in final["history"]]
    assert events.count("INTEREST_OPENED") == 2 and events.count("INTEREST_CLOSED") == 1
    step(36, "ownership history shows both ownership periods", historyEvents=events)

    context = {
        "steps": steps,
        "applicationId": app_id,
        "documentId": case["document"]["id"],
        "surveyId": survey["id"],
        "photoId": capture["photo"],
        "parcel": parcel,
        "geometry": geometry,
        "certificate": certificate,
        "replacement": new_detail,
        "transfer": transfer,
        "genuinePdf": genuine,
        "tamperedPdf": tampered,
    }
    write_evidence(
        "m10-vertical-evidence.json",
        {
            "steps": steps,
            "parcelRef": parcel["parcelRef"],
            "applicationRef": case["app"]["referenceNo"],
            "certificate": certificate["certificateNumber"],
            "replacement": issued["certificateNumber"],
            "transferRef": transfer["transferRef"],
            "publicVerificationId": public_id,
            "elapsedSeconds": round(time.monotonic() - started, 1),
        },
    )
    if EVIDENCE_DIR.is_dir():
        (EVIDENCE_DIR / "m10-demo-genuine.pdf").write_bytes(genuine)
        (EVIDENCE_DIR / "m10-demo-tampered.pdf").write_bytes(tampered)
    return context


class TestMasterDemoScenario:
    def test_all_36_steps_completed_in_order(self, lifecycle: dict[str, Any]) -> None:
        # PR2-M3 (AC2-29): the 36 PR1 steps plus one inserted, mandatory QA step (13a)
        # between PostGIS validation (13) and the officer's acceptance (14).
        expected: list[int | str] = [*range(1, 14), "13a", *range(14, 37)]
        assert [s["step"] for s in lifecycle["steps"]] == expected
        for s in lifecycle["steps"]:
            print(
                f"M10 STEP {s['step']!s:>3} {s['title']} "
                + " ".join(f"{k}={v}" for k, v in s.items() if k not in ("step", "title"))
            )


# ---------------------------------------------------------------------------
# Failure demonstrations
# ---------------------------------------------------------------------------
class TestFailureDemonstrations:
    def test_unauthorised_actions_are_refused(  # §45
        self, client: httpx.Client, roles: dict[str, dict[str, str]], lifecycle: dict[str, Any]
    ) -> None:
        h = roles
        app_id = lifecycle["applicationId"]
        doc_id = lifecycle["documentId"]
        # A citizen cannot perform officer approval.
        citizen_approve = client.post(
            f"/api/v1/officer/applications/{app_id}/approve-registration",
            headers={**h["citizen"], "Idempotency-Key": key("x")},
            json={"expectedVersion": 1, "interestType": "FREEHOLD_SOLE"},
        )
        assert citizen_approve.status_code == 403
        # A surveyor cannot approve a transfer.
        surveyor_approve = client.post(
            f"/api/v1/officer/transfers/{lifecycle['transfer']['id']}/approve",
            headers={**h["surveyor"], "Idempotency-Key": key("x")},
            json={"expectedVersion": 1},
        )
        assert surveyor_approve.status_code == 403
        # An unrelated citizen cannot read another citizen's private application or evidence.
        assert client.get(f"/api/v1/applications/{app_id}", headers=h["other"]).status_code in (
            403,
            404,
        )
        other_doc = client.get(
            f"/api/v1/applications/{app_id}/documents/{doc_id}/download", headers=h["other"]
        )
        assert other_doc.status_code in (403, 404)
        # ...nor download a certificate that is not theirs (the original owner's old one).
        assert (
            client.get(
                f"/api/v1/me/certificates/{lifecycle['replacement']['id']}/pdf",
                headers=h["citizen"],
            ).status_code
            == 404
        )
        # A public (unauthenticated) user cannot reach private evidence or officer data.
        for path in (
            f"/api/v1/applications/{app_id}/documents/{doc_id}/download",
            f"/api/v1/officer/applications/{app_id}/documents/{doc_id}/download",
            f"/api/v1/officer/surveys/{lifecycle['surveyId']}/photos/{lifecycle['photoId']}/download",
            f"/api/v1/certificates/{lifecycle['certificate']['id']}/pdf",
            f"/api/v1/parcels/{lifecycle['parcel']['id']}/ownership",
            f"/api/v1/officer/transfers/{lifecycle['transfer']['id']}",
        ):
            assert client.get(path).status_code == 401, path
        # Read-only roles cannot decide; the district administrator cannot approve registration.
        district = client.post(
            f"/api/v1/officer/applications/{app_id}/approve-registration",
            headers={**h["district"], "Idempotency-Key": key("x")},
            json={"expectedVersion": 1, "interestType": "FREEHOLD_SOLE"},
        )
        assert district.status_code == 403

    def test_overlapping_parcel_cannot_be_registered(  # §44
        self, client: httpx.Client, roles: dict[str, dict[str, str]], lifecycle: dict[str, Any]
    ) -> None:
        # A new survey half a cell into the registered parcel of the lifecycle.
        overlapping = neighbour(lifecycle["geometry"], 0.5)
        case = citizen_application(client, roles["citizen"])
        app_id = case["app"]["id"]
        start_review(client, roles["officer"], app_id)
        survey = assign_survey(client, roles["officer"], roles["surveyor"], app_id)
        capture = capture_sync_submit(client, roles["surveyor"], survey, overlapping)
        # The field submission is accepted as evidence, with the conflict reported...
        validation = capture["submitted"]["validation"]
        assert validation["hasConflicts"] is True and validation["spatialStatus"] == "OVERLAP"
        # ...but QA cannot approve it: the server re-runs the PostGIS check (PR2-M3).
        qa = roles["qa"]
        qa_detail = ok(client.get(f"/api/v1/survey-qa/surveys/{survey['id']}", headers=qa))
        assert "OVERLAP" in {c["code"] for c in qa_detail["checks"] if c["status"] == "FAIL"}
        ok(
            client.post(
                f"/api/v1/survey-qa/surveys/{survey['id']}/start",
                headers=qa,
                json={"expectedSurveyVersion": qa_detail["captureVersion"]},
            )
        )
        qa_refused = client.post(
            f"/api/v1/survey-qa/surveys/{survey['id']}/approve",
            headers={**qa, "Idempotency-Key": key("qa-conflict")},
            json={"expectedSurveyVersion": qa_detail["captureVersion"]},
        )
        assert qa_refused.status_code == 422, qa_refused.text
        assert qa_refused.json()["error"]["code"] == "qa_checks_failed"
        assert "OVERLAP" in qa_refused.json()["error"]["details"]["failedChecks"]
        # ...and the officer cannot accept a survey that has not passed QA.
        detail = ok(client.get(f"/api/v1/officer/surveys/{survey['id']}", headers=roles["officer"]))
        refused = client.post(
            f"/api/v1/officer/surveys/{survey['id']}/accept",
            headers={**roles["officer"], "Idempotency-Key": key("accept-conflict")},
            json={
                "expectedApplicationVersion": detail["application"]["version"],
                "expectedSurveyVersion": detail["captureVersion"],
            },
        )
        assert refused.status_code == 409, refused.text
        error = refused.json()["error"]
        assert error["code"] == "review_state_invalid"
        # ...and registration cannot be forced past it.
        forced = approve_registration(client, roles["officer"], app_id)
        assert forced.status_code == 409, forced.text
        assert forced.json()["error"]["code"] in ("survey_not_accepted", "parcel_conflict")
        assert officer_view(client, roles["officer"], app_id)["status"] != "REGISTERED"
        write_evidence(
            "m10-conflict-case.json",
            {
                "applicationRef": case["app"]["referenceNo"],
                "qaApproveRefused": qa_refused.json()["error"]["code"],
                "acceptRefused": error["code"],
                "approveRefused": forced.json()["error"]["code"],
            },
        )

    def test_superseded_is_not_reported_as_invalid(  # §47
        self, client: httpx.Client, lifecycle: dict[str, Any]
    ) -> None:
        old = public_view(client, lifecycle["certificate"]["publicVerificationId"])
        new = public_view(client, lifecycle["replacement"]["publicVerificationId"])
        assert old["result"] == "SUPERSEDED" and new["result"] == "VALID"
        # The superseded artefact is preserved and still recognised as the original file.
        check = pdf_check(
            client, lifecycle["certificate"]["publicVerificationId"], lifecycle["genuinePdf"]
        )
        assert check["result"] == "MATCH" and check["certificateStatus"] == "SUPERSEDED"
        # The tampered copy is still a MISMATCH, never MATCH.
        tampered = pdf_check(
            client, lifecycle["certificate"]["publicVerificationId"], lifecycle["tamperedPdf"]
        )
        assert tampered["result"] == "MISMATCH"


# ---------------------------------------------------------------------------
# Demo dataset (§38): the remaining states a presenter needs
# ---------------------------------------------------------------------------
class TestDemoDataset:
    def test_prepare_demo_records(
        self, client: httpx.Client, roles: dict[str, dict[str, str]], lifecycle: dict[str, Any]
    ) -> None:
        h = roles
        records: dict[str, Any] = {
            "registeredAnchoredParcelWithTransfer": lifecycle["parcel"]["parcelRef"],
            "supersededCertificate": lifecycle["certificate"]["certificateNumber"],
            "replacementValidCertificate": lifecycle["replacement"]["certificateNumber"],
            "transferRef": lifecycle["transfer"]["transferRef"],
            "tamperedPdfFixture": "m10-demo-tampered.pdf (results directory, outside Git)",
        }
        # A citizen application waiting for a survey assignment.
        waiting = citizen_application(client, h["citizen"])
        start_review(client, h["officer"], waiting["app"]["id"])
        records["applicationRequiringSurvey"] = waiting["app"]["referenceNo"]
        # A surveyor task assigned and not yet captured.
        task_case = citizen_application(client, h["citizen"])
        start_review(client, h["officer"], task_case["app"]["id"])
        task = assign_survey(client, h["officer"], h["surveyor"], task_case["app"]["id"])
        records["openSurveyorTask"] = {
            "applicationRef": task_case["app"]["referenceNo"],
            "surveyId": task["id"],
        }
        # A registered, anchored parcel with a VALID certificate (no transfer).
        valid = registered_certified(client, h)
        records["validCertificate"] = valid["certificate"]["certificateNumber"]
        records["validCertificatePublicId"] = valid["certificate"]["publicVerificationId"]
        # A revoked certificate.
        revoked_case = registered_certified(client, h)
        revoked = ok(
            client.post(
                f"/api/v1/certificates/{revoked_case['certificate']['id']}/revoke",
                headers={**h["national"], "Idempotency-Key": key("revoke")},
                json={
                    "reasonCode": "SYNTHETIC_TEST",
                    "reason": "Synthetic PR1-M10 demo revocation.",
                    "processNow": True,
                },
            )
        )["certificate"]
        assert revoked["status"] == "REVOKED"
        public_revoked = public_view(client, revoked["publicVerificationId"])
        assert public_revoked["result"] == "REVOKED"
        records["revokedCertificate"] = revoked["certificateNumber"]
        write_evidence("m10-demo-dataset.json", records)
        print("M10 demo dataset:", json.dumps(records))


# ---------------------------------------------------------------------------
# Concurrency smoke over HTTP (§50)
# ---------------------------------------------------------------------------
def in_parallel(*calls: Callable[[], httpx.Response]) -> list[httpx.Response]:
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return [f.result() for f in [pool.submit(c) for c in calls]]


class TestConcurrencySmoke:
    def test_concurrent_operations_create_one_authoritative_state(
        self, roles: dict[str, dict[str, str]]
    ) -> None:
        h = roles
        clients = [httpx.Client(base_url=API_BASE, timeout=180.0) for _ in range(2)]
        main = httpx.Client(base_url=API_BASE, timeout=180.0)
        try:
            case = surveyed_case(main, h)
            app_id = case["app"]["id"]
            # Duplicate registration approval (different keys, same moment).
            version = officer_view(main, h["officer"], app_id)["version"]
            approvals = in_parallel(
                *[
                    (
                        lambda c=c: c.post(
                            f"/api/v1/officer/applications/{app_id}/approve-registration",
                            headers={**h["officer"], "Idempotency-Key": key("par-approve")},
                            json={"expectedVersion": version, "interestType": "FREEHOLD_SOLE"},
                        )
                    )
                    for c in clients
                ]
            )
            codes = sorted(r.status_code for r in approvals)
            assert codes[0] == 200 and codes[1] == 409, [r.text[:200] for r in approvals]
            parcel = next(r for r in approvals if r.status_code == 200).json()["parcel"]["id"]
            ownership = ok(main.get(f"/api/v1/parcels/{parcel}/ownership", headers=h["officer"]))
            assert len(ownership["interests"]) == 1
            # Duplicate anchor requests.
            anchors = in_parallel(
                *[
                    (
                        lambda c=c: c.post(
                            f"/api/v1/parcels/{parcel}/ledger/anchor",
                            headers=h["officer"],
                            json={"processNow": True},
                        )
                    )
                    for c in clients
                ]
            )
            assert all(r.status_code == 200 for r in anchors), [r.text[:200] for r in anchors]
            anchor_registration(main, h["officer"], parcel)
            diag = ok(
                main.get(f"/api/v1/blockchain/parcels/{parcel}/anchor", headers=h["national"])
            )
            commits = [a for a in diag["attempts"] if a["outcome"] == "COMMITTED"]
            assert len(commits) <= 1 and diag["anchor"]["fabricTxId"]
            # Concurrent certificate issuance (different keys).
            issues = in_parallel(
                *[
                    (
                        lambda c=c: c.post(
                            f"/api/v1/parcels/{parcel}/certificates",
                            headers={**h["officer"], "Idempotency-Key": key("par-issue")},
                            json={"processNow": True},
                        )
                    )
                    for c in clients
                ]
            )
            assert {r.status_code for r in issues} <= {200, 201, 409}, [
                r.text[:200] for r in issues
            ]
            listed = ok(main.get(f"/api/v1/parcels/{parcel}/certificates", headers=h["officer"]))
            live = [c for c in listed["certificates"] if c["status"] not in ("FAILED",)]
            assert len(live) == 1, live
            issue_certificate(main, h["officer"], parcel)
            # Concurrent transfer approval.
            code = ok(main.get("/api/v1/me/transfer-recipient-code", headers=h["other"]))
            mine = next(
                x
                for x in ok(main.get("/api/v1/me/parcels", headers=h["citizen"]))["items"]
                if x["parcelId"] == parcel
            )
            transfer = ok(
                main.post(
                    "/api/v1/me/transfers",
                    headers={**h["citizen"], "Idempotency-Key": key("par-transfer")},
                    json={
                        "parcelId": parcel,
                        "recipientCode": code["recipientCode"],
                        "expectedOwnershipStateRef": mine["ownershipStateRef"],
                    },
                ),
                201,
            )
            detail = ok(
                main.get(f"/api/v1/officer/transfers/{transfer['id']}", headers=h["officer"])
            )
            reviewed = ok(
                main.post(
                    f"/api/v1/officer/transfers/{transfer['id']}/start-review",
                    headers=h["officer"],
                    json={"expectedVersion": detail["version"]},
                )
            )
            decisions = in_parallel(
                *[
                    (
                        lambda c=c: c.post(
                            f"/api/v1/officer/transfers/{transfer['id']}/approve",
                            headers={**h["officer"], "Idempotency-Key": key("par-xfer-approve")},
                            json={"expectedVersion": reviewed["version"], "processNow": False},
                        )
                    )
                    for c in clients
                ]
            )
            codes = sorted(r.status_code for r in decisions)
            assert codes[0] == 200 and codes[1] == 409, [r.text[:200] for r in decisions]
            final = ok(main.get(f"/api/v1/parcels/{parcel}/ownership", headers=h["officer"]))
            assert sorted(i["isCurrent"] for i in final["interests"]) == [False, True]
            print(
                f"M10 concurrency: approvals={[r.status_code for r in approvals]} "
                f"issues={[r.status_code for r in issues]} "
                f"transfer-approvals={[r.status_code for r in decisions]}"
            )
        finally:
            for c in [*clients, main]:
                c.close()


# ---------------------------------------------------------------------------
# Prototype-scale latency smoke (§49). Detects hangs and gross regressions only.
# ---------------------------------------------------------------------------
class TestPerformanceSmoke:
    def test_representative_operations_latency(
        self,
        client: httpx.Client,
        roles: dict[str, dict[str, str]],
        lifecycle: dict[str, Any],
        keycloak_token_endpoint: str,
        test_client_id: str,
        test_client_secret: str,
        demo_password: str,
    ) -> None:
        h = roles
        parcel = lifecycle["parcel"]["id"]
        public_id = lifecycle["replacement"]["publicVerificationId"]

        def login() -> httpx.Response:
            return httpx.post(
                keycloak_token_endpoint,
                data={
                    "grant_type": "password",
                    "client_id": test_client_id,
                    "client_secret": test_client_secret,
                    "username": "aminata.citizen",
                    "password": demo_password,
                    "scope": "openid",
                },
                timeout=30.0,
            )

        operations: dict[str, tuple[int, Callable[[], httpx.Response]]] = {
            "login (Keycloak token)": (5, login),
            "citizen application list": (
                10,
                lambda: client.get("/api/v1/applications", headers=h["citizen"]),
            ),
            "parcel lookup (officer)": (
                10,
                lambda: client.get(f"/api/v1/parcels/{parcel}/ownership", headers=h["officer"]),
            ),
            "officer review queue": (
                10,
                lambda: client.get("/api/v1/officer/review-queue", headers=h["officer"]),
            ),
            "public certificate verification": (
                10,
                lambda: client.get(f"/api/v1/public/certificates/{public_id}"),
            ),
            "blockchain verification": (
                5,
                lambda: client.post(
                    f"/api/v1/parcels/{parcel}/ledger/verify", headers=h["officer"]
                ),
            ),
            "officer transfer list": (
                10,
                lambda: client.get("/api/v1/officer/transfers", headers=h["officer"]),
            ),
        }
        results: dict[str, dict[str, float]] = {}
        for name, (n, call) in operations.items():
            timings = []
            for _ in range(n):
                t0 = time.perf_counter()
                response = call()
                timings.append((time.perf_counter() - t0) * 1000)
                assert response.status_code == 200, (name, response.status_code)
            ordered = sorted(timings)
            results[name] = {
                "n": n,
                "medianMs": round(statistics.median(ordered), 1),
                "p95Ms": round(ordered[max(0, round(0.95 * n) - 1)], 1),
                "maxMs": round(ordered[-1], 1),
            }
        write_evidence("m10-performance-smoke.json", results)
        for name, r in results.items():
            print(
                f"M10 PERF {name}: n={r['n']} median={r['medianMs']} ms "
                f"p95={r['p95Ms']} ms max={r['maxMs']} ms"
            )
        # Hang / gross-regression guard only; not a capacity claim.
        assert all(r["maxMs"] < 15_000 for r in results.values()), results
