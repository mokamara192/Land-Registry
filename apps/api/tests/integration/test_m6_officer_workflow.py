"""PR1-M6 officer review and registration against the live API, Keycloak, PostGIS and S3.

Black-box over HTTP with real tokens. Each test builds its own case through the
public citizen, officer and surveyor APIs, so nothing depends on seed state.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration.fixture_types import AuthHeaderFactory
from tests.integration.m6_flow import (
    QA_ROLE,
    accept,
    approve,
    capture_and_submit,
    case_with_submitted_survey,
    decision_body,
    neighbour,
    officer_view,
    qa_approve,
    submit_application,
)
from tests.integration.test_gis_api import API_BASE, square

NIL = "00000000-0000-0000-0000-000000000000"


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=60)


def _race(requests: list[tuple[str, str, dict[str, Any], dict[str, str]]]) -> list[httpx.Response]:
    """Fire requests concurrently, each on its own connection."""

    def send(item: tuple[str, str, dict[str, Any], dict[str, str]]) -> httpx.Response:
        method, path, body, headers = item
        with httpx.Client(base_url=API_BASE, timeout=60) as c:
            return c.request(method, path, json=body, headers=headers)

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        return list(pool.map(send, requests))


# ---------------------------------------------------------------------------
# Happy path: accept -> approve -> authoritative parcel + ownership + history
# ---------------------------------------------------------------------------
def test_full_registration_creates_exactly_one_parcel_ownership_and_history(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    citizen = auth_header("citizen")
    case = case_with_submitted_survey(client, auth_header)
    app_id, survey_id = case["app"]["id"], case["survey"]["id"]

    queue = client.get(
        "/api/v1/officer/review-queue",
        params={"status": "UNDER_REVIEW", "reference": case["app"]["referenceNo"]},
        headers=officer,
    )
    assert queue.status_code == 200, queue.text
    assert [i["id"] for i in queue.json()["items"]] == [app_id]

    review = client.get(f"/api/v1/officer/surveys/{survey_id}", headers=officer).json()
    # PR2-M3: the registry review sees a survey that passed technical QA.
    assert review["status"] == "QA_APPROVED" and review["qaBasis"] == "QA_APPROVED"
    assert [q["decision"] for q in review["qaReviews"]] == ["APPROVED"]
    assert len(review["points"]) == 4 and review["points"][0]["horizontalAccuracyM"] == 3.0
    assert review["validation"]["geometryValid"] is True
    assert review["validation"]["spatialStatus"] in ("CLEAR", "TOUCHING")
    assert set(review["allowedActions"]) == {"ACCEPT_SURVEY", "REQUEST_CORRECTION", "REJECT_SURVEY"}

    accepted = accept(client, officer, survey_id)
    assert accepted.status_code == 200, accepted.text
    decision = accepted.json()
    assert decision["surveyStatus"] == "ACCEPTED"
    assert decision["applicationStatus"] == "SURVEY_ACCEPTED"
    accepted_area = decision["review"]["areaSqm"]
    assert accepted_area > 0

    # Survey acceptance is not registration.
    assert officer_view(client, officer, app_id)["registeredParcelId"] is None

    approved = approve(client, officer, app_id)
    assert approved.status_code == 200, approved.text
    result = approved.json()
    parcel = result["parcel"]
    assert result["applicationStatus"] == "REGISTERED" and result["replayed"] is False
    assert parcel["status"] == "REGISTERED"
    assert parcel["ledgerStatus"] == "NOT_ANCHORED"
    assert parcel["sourceSurveyId"] == survey_id
    assert parcel["registrationApplicationId"] == app_id
    assert parcel["parcelRef"].startswith("SL-WAU-")
    assert abs(parcel["areaSqm"] - accepted_area) < 0.01
    assert len(result["ownership"]) == 1
    interest = result["ownership"][0]
    assert interest["interestType"] == "FREEHOLD_SOLE"
    assert (interest["shareNumerator"], interest["shareDenominator"]) == (1, 1)
    assert interest["sourceEvent"] == "INITIAL_REGISTRATION"
    assert interest["registrationDecisionId"] == result["decision"]["id"]

    # Authoritative geometry is the accepted survey geometry, not anything else.
    stored = client.get(f"/api/v1/parcels/{parcel['id']}", headers=officer).json()
    assert stored["ledgerStatus"] == "NOT_ANCHORED"
    assert stored["geometry"]["type"] == "MultiPolygon"

    ownership = client.get(f"/api/v1/parcels/{parcel['id']}/ownership", headers=officer).json()
    assert [h["eventType"] for h in ownership["history"]] == ["INTEREST_OPENED"]
    assert len(ownership["interests"]) == 1

    view = officer_view(client, officer, app_id)
    assert view["status"] == "REGISTERED"
    assert view["registeredParcelId"] == parcel["id"]
    assert [h["action"] for h in view["history"]] == [
        "APPLICATION_SUBMITTED",
        "REVIEW_STARTED",
        "SURVEY_ACCEPTED",
        "REGISTRATION_APPROVED",
    ]
    audited = {(e["action"], e["outcome"]) for e in view["auditTrail"]}
    for expected in (
        ("REVIEW_STARTED", "SUCCESS"),
        ("SURVEY_ACCEPTED", "SUCCESS"),
        ("REGISTRATION_APPROVED", "SUCCESS"),
        ("PARCEL_CREATED", "SUCCESS"),
        ("OWNERSHIP_CREATED", "SUCCESS"),
    ):
        assert expected in audited, expected

    # Citizen sees simple wording and the prototype reference, nothing internal.
    mine = client.get(f"/api/v1/applications/{app_id}", headers=citizen).json()
    assert mine["status"] == "REGISTERED"
    assert mine["statusLabel"] == "Registered (prototype record)"
    assert mine["registeredParcelRef"] == parcel["parcelRef"]
    assert "internalNote" not in mine and "auditTrail" not in mine

    # Updated in PR1-M8: the certificate API now exists by design, but registration alone
    # creates no certificate (M8 issues one only on an explicit officer request after the
    # registration is anchored). Transfer (M9) endpoints still do not exist.
    certs = client.get(f"/api/v1/parcels/{parcel['id']}/certificates", headers=officer)
    assert certs.status_code == 200, certs.text
    assert certs.json()["certificates"] == [] and certs.json()["current"] is None
    for path in ("/api/v1/blockchain/transactions", "/api/v1/transfers"):
        assert client.get(path, headers=officer).status_code == 404, path


# ---------------------------------------------------------------------------
# Idempotency and concurrency
# ---------------------------------------------------------------------------
def test_approval_retry_replays_and_a_second_key_cannot_register_twice(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    key = f"approve-{uuid4()}"
    path = f"/api/v1/officer/applications/{case['app']['id']}/approve-registration"
    body = {
        "expectedVersion": officer_view(client, officer, case["app"]["id"])["version"],
        "interestType": "FREEHOLD_SOLE",
    }
    first = client.post(path, json=body, headers={**officer, "Idempotency-Key": key})
    assert first.status_code == 200, first.text
    # A retry after a lost response: same key and identical input, even though
    # the case version has since moved on.
    replay = client.post(path, json=body, headers={**officer, "Idempotency-Key": key})
    assert replay.status_code == 200, replay.text
    assert replay.json()["replayed"] is True
    assert replay.json()["parcel"]["id"] == first.json()["parcel"]["id"]
    again = approve(client, officer, case["app"]["id"])
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "registration_already_completed"
    ownership = client.get(
        f"/api/v1/parcels/{first.json()['parcel']['id']}/ownership", headers=officer
    ).json()
    assert len(ownership["interests"]) == 1


def test_concurrent_approvals_produce_exactly_one_registration(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    app_id = case["app"]["id"]
    version = officer_view(client, officer, app_id)["version"]
    path = f"/api/v1/officer/applications/{app_id}/approve-registration"
    body = {"expectedVersion": version, "interestType": "FREEHOLD_SOLE"}
    responses = _race(
        [("POST", path, body, {**officer, "Idempotency-Key": f"race-{uuid4()}"}) for _ in range(4)]
    )
    statuses = sorted(r.status_code for r in responses)
    assert statuses.count(200) == 1, [r.text for r in responses]
    assert all(s == 409 for s in statuses if s != 200)
    view = officer_view(client, officer, app_id)
    assert view["status"] == "REGISTERED"
    parcel_id = view["registeredParcelId"]
    ownership = client.get(f"/api/v1/parcels/{parcel_id}/ownership", headers=officer).json()
    assert len(ownership["interests"]) == 1
    assert [h["action"] for h in view["history"]].count("REGISTRATION_APPROVED") == 1


def test_accept_and_reject_race_yields_one_decision(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    survey_id = case["survey"]["id"]
    body = decision_body(client, officer, survey_id)
    responses = _race(
        [
            (
                "POST",
                f"/api/v1/officer/surveys/{survey_id}/accept",
                body,
                {**officer, "Idempotency-Key": f"a-{uuid4()}"},
            ),
            (
                "POST",
                f"/api/v1/officer/surveys/{survey_id}/reject",
                {**body, "reason": "Synthetic rejection in a race."},
                {**officer, "Idempotency-Key": f"r-{uuid4()}"},
            ),
            (
                "POST",
                f"/api/v1/officer/surveys/{survey_id}/accept",
                body,
                {**officer, "Idempotency-Key": f"a2-{uuid4()}"},
            ),
        ]
    )
    assert sorted(r.status_code for r in responses).count(200) == 1, [r.text for r in responses]
    reviews = officer_view(client, officer, case["app"]["id"])["surveyReviews"]
    assert len(reviews) == 1


def test_stale_versions_and_missing_keys_are_refused(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    survey_id = case["survey"]["id"]
    body = decision_body(client, officer, survey_id)
    stale_app = client.post(
        f"/api/v1/officer/surveys/{survey_id}/accept",
        json={**body, "expectedApplicationVersion": body["expectedApplicationVersion"] - 1},
        headers={**officer, "Idempotency-Key": f"s-{uuid4()}"},
    )
    assert stale_app.status_code == 409
    assert stale_app.json()["error"]["code"] == "review_version_conflict"
    stale_survey = client.post(
        f"/api/v1/officer/surveys/{survey_id}/accept",
        json={**body, "expectedSurveyVersion": body["expectedSurveyVersion"] + 5},
        headers={**officer, "Idempotency-Key": f"s-{uuid4()}"},
    )
    assert stale_survey.status_code == 409
    assert stale_survey.json()["error"]["code"] == "survey_version_conflict"
    no_key = client.post(f"/api/v1/officer/surveys/{survey_id}/accept", json=body, headers=officer)
    assert no_key.status_code == 422
    assert no_key.json()["error"]["code"] == "idempotency_key_required"
    # A different key replaying the same decision must not mutate either.
    reused = client.post(
        f"/api/v1/officer/surveys/{survey_id}/accept",
        json=body,
        headers={**officer, "Idempotency-Key": "fixed-key-" + survey_id},
    )
    assert reused.status_code == 200, reused.text
    changed = client.post(
        f"/api/v1/officer/surveys/{survey_id}/accept",
        json={**body, "internalNote": "different input"},
        headers={**officer, "Idempotency-Key": "fixed-key-" + survey_id},
    )
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "idempotency_key_reused"


# ---------------------------------------------------------------------------
# Correction and rejection
# ---------------------------------------------------------------------------
def test_correction_preserves_the_submitted_revision_and_opens_a_new_one(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    surveyor = auth_header("surveyor")
    case = case_with_submitted_survey(client, auth_header)
    survey_id = case["survey"]["id"]
    path = f"/api/v1/officer/surveys/{survey_id}/request-correction"
    missing = client.post(
        path,
        json=decision_body(client, officer, survey_id),
        headers={**officer, "Idempotency-Key": f"c-{uuid4()}"},
    )
    assert missing.status_code == 422
    assert missing.json()["error"]["code"] == "reason_required"

    reason = "Synthetic: re-walk the north boundary."
    corrected = client.post(
        path,
        json=decision_body(client, officer, survey_id, reason=reason, internalNote="officer only"),
        headers={**officer, "Idempotency-Key": f"c-{uuid4()}"},
    )
    assert corrected.status_code == 200, corrected.text
    body = corrected.json()
    assert body["surveyStatus"] == "CORRECTION_REQUESTED"
    assert body["applicationStatus"] == "SURVEY_CORRECTION_REQUESTED"
    successor = body["review"]["successorSurveyId"]
    assert successor

    # Original revision stays immutable and complete.
    original = client.get(f"/api/v1/officer/surveys/{survey_id}", headers=officer).json()
    assert original["status"] == "CORRECTION_REQUESTED" and len(original["points"]) == 4
    assert original["allowedActions"] == []
    # The surveyor sees the new revision with the reason, never the internal note.
    assigned = client.get("/api/v1/surveys/assigned", headers=surveyor).json()["items"]
    mine = {s["id"]: s for s in assigned}
    assert successor in mine
    assert reason in (mine[successor]["assignmentInstructions"] or "")
    # PR2-M3 C-7: a registry correction is not a QA return.
    assert mine[successor]["qaFeedback"] is None
    assert "officer only" not in str(assigned)
    # No parcel exists after a correction.
    assert officer_view(client, officer, case["app"]["id"])["registeredParcelId"] is None
    # The citizen sees simple wording only.
    citizen_view = client.get(
        f"/api/v1/applications/{case['app']['id']}", headers=auth_header("citizen")
    ).json()
    assert citizen_view["statusLabel"] == "Survey correction required"
    assert "officer only" not in str(citizen_view)

    # The corrected revision goes through the normal M5 path, then QA, and can be accepted.
    capture_and_submit(client, surveyor, successor, case["geometry"])
    qa_approve(client, auth_header(QA_ROLE), successor)
    assert accept(client, officer, successor).status_code == 200


def test_survey_rejection_keeps_evidence_and_case_under_review(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    survey_id = case["survey"]["id"]
    rejected = client.post(
        f"/api/v1/officer/surveys/{survey_id}/reject",
        json=decision_body(client, officer, survey_id, reason="Synthetic: wrong parcel walked."),
        headers={**officer, "Idempotency-Key": f"r-{uuid4()}"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["surveyStatus"] == "REJECTED"
    assert rejected.json()["applicationStatus"] == "UNDER_REVIEW"
    retained = client.get(f"/api/v1/officer/surveys/{survey_id}", headers=officer).json()
    assert len(retained["points"]) == 4 and retained["submittedGeometry"] is not None
    # Registration cannot be approved without an accepted survey.
    refused = approve(client, officer, case["app"]["id"])
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "survey_not_accepted"


def test_registration_rejection_creates_no_parcel_and_shows_only_the_public_reason(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    citizen = auth_header("citizen")
    case = case_with_submitted_survey(client, auth_header)
    app_id = case["app"]["id"]
    version = officer_view(client, officer, app_id)["version"]
    path = f"/api/v1/officer/applications/{app_id}/reject-registration"
    no_reason = client.post(
        path, json={"expectedVersion": version}, headers={**officer, "Idempotency-Key": "x-1"}
    )
    assert no_reason.status_code == 422
    rejected = client.post(
        path,
        json={
            "expectedVersion": version,
            "reason": "Synthetic: claim evidence insufficient.",
            "internalNote": "internal-only remark",
        },
        headers={**officer, "Idempotency-Key": f"rr-{uuid4()}"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["applicationStatus"] == "REJECTED"
    assert rejected.json()["parcel"] is None and rejected.json()["ownership"] == []
    mine = client.get(f"/api/v1/applications/{app_id}", headers=citizen).json()
    assert mine["status"] == "REJECTED"
    assert mine["decisionReason"] == "Synthetic: claim evidence insufficient."
    assert "internal-only remark" not in str(mine)
    # Terminal: nothing further is possible.
    assert approve(client, officer, app_id).status_code == 409
    assert accept(client, officer, case["survey"]["id"]).status_code == 409


# ---------------------------------------------------------------------------
# Final PostGIS conflict check at registration time
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("label", "make", "expected"),
    [
        ("duplicate", lambda g: g, "DUPLICATE"),
        ("overlap", lambda g: neighbour(g, 0.5), "OVERLAP"),
        ("contained", None, "CONTAINS"),
    ],
)
def test_conflict_registered_after_acceptance_blocks_registration(
    client: httpx.Client, auth_header: AuthHeaderFactory, label: str, make: Any, expected: str
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    geometry = case["geometry"]
    if make is None:  # a small parcel strictly inside the accepted boundary
        lon, lat = geometry["coordinates"][0][0]
        intruder = square(lon + 0.00005, lat + 0.00005, 0.0001)
    else:
        intruder = make(geometry)
    created = client.post(
        "/api/v1/parcels", json={"districtCode": "WAU", "geometry": intruder}, headers=officer
    )
    assert created.status_code == 201, created.text
    refused = approve(client, officer, case["app"]["id"])
    assert refused.status_code == 409, refused.text
    error = refused.json()["error"]
    assert error["code"] == "parcel_conflict"
    assert expected in {c["relationship"] for c in error["details"]["conflicts"]}, label
    view = officer_view(client, officer, case["app"]["id"])
    assert view["status"] == "SURVEY_ACCEPTED" and view["registeredParcelId"] is None


def test_boundary_touching_parcel_does_not_block_registration(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    touching = neighbour(case["geometry"], 1.0)
    check = client.post("/api/v1/gis/validate", json={"geometry": touching}, headers=officer).json()
    if check["spatialStatus"] != "CLEAR":
        pytest.skip("east neighbour location is occupied by an earlier run")
    assert (
        client.post(
            "/api/v1/parcels", json={"districtCode": "WAU", "geometry": touching}, headers=officer
        ).status_code
        == 201
    )
    approved = approve(client, officer, case["app"]["id"])
    assert approved.status_code == 200, approved.text


# ---------------------------------------------------------------------------
# Survey assignment guard
# ---------------------------------------------------------------------------
def test_survey_assignment_is_state_checked_server_side(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    surveyor_subject = client.get("/api/v1/me", headers=auth_header("surveyor")).json()["subject"]

    def assign(app_id: str, headers: dict[str, str], **extra: Any) -> httpx.Response:
        return client.post(
            "/api/v1/surveys",
            json={
                "registrationApplicationId": app_id,
                "surveyPurpose": "NEW_REGISTRATION",
                "assignedSurveyorSubject": surveyor_subject,
                "captureMethod": "GNSS_HANDHELD",
                **extra,
            },
            headers=headers,
        )

    draft = client.post("/api/v1/applications", headers=auth_header("citizen")).json()
    refused = assign(draft["id"], officer)
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "review_state_invalid"

    app = submit_application(client, auth_header("citizen"))
    assert assign(app["id"], auth_header("citizen")).status_code == 403
    stale = assign(app["id"], officer, expectedApplicationVersion=1)
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "review_version_conflict"
    assert assign(app["id"], officer).status_code == 201
    duplicate = assign(app["id"], officer)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "survey_already_assigned"
    assert assign(NIL, officer).status_code == 422

    rejected = submit_application(client, auth_header("citizen"))
    version = officer_view(client, officer, rejected["id"])["version"]
    client.post(
        f"/api/v1/officer/applications/{rejected['id']}/reject-registration",
        json={"expectedVersion": version, "reason": "Synthetic rejection."},
        headers={**officer, "Idempotency-Key": f"rj-{uuid4()}"},
    )
    assert assign(rejected["id"], officer).status_code == 409


# ---------------------------------------------------------------------------
# Citizen edit lock across every review state
# ---------------------------------------------------------------------------
def test_citizen_cannot_edit_or_resubmit_after_submission(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    citizen = auth_header("citizen")
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    app_id = case["app"]["id"]
    current = client.get(f"/api/v1/applications/{app_id}", headers=citizen).json()
    assert current["status"] == "UNDER_REVIEW" and current["statusLabel"] == "Under review"
    patched = client.patch(
        f"/api/v1/applications/{app_id}",
        headers=citizen,
        json={"expectedVersion": current["version"], "supportingNotes": "late edit"},
    )
    assert patched.status_code == 409
    assert patched.json()["error"]["code"] == "document_immutable"
    resubmit = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers={**citizen, "Idempotency-Key": f"other-{uuid4()}"},
        json={"expectedVersion": current["version"]},
    )
    assert resubmit.status_code == 409
    assert resubmit.json()["error"]["code"] == "application_already_submitted"
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    accepted = client.get(f"/api/v1/applications/{app_id}", headers=citizen).json()
    assert accepted["statusLabel"] == "Survey accepted"
    assert (
        client.patch(
            f"/api/v1/applications/{app_id}",
            headers=citizen,
            json={"expectedVersion": accepted["version"], "supportingNotes": "x"},
        ).status_code
        == 409
    )


# ---------------------------------------------------------------------------
# Authorisation, BOLA and audit of refusals
# ---------------------------------------------------------------------------
M6_ENDPOINTS = [
    ("GET", "/api/v1/officer/review-queue", None),
    ("GET", f"/api/v1/officer/applications/{NIL}", None),
    ("POST", f"/api/v1/officer/applications/{NIL}/start-review", {"expectedVersion": 1}),
    ("GET", f"/api/v1/officer/surveys/{NIL}", None),
    (
        "POST",
        f"/api/v1/officer/surveys/{NIL}/accept",
        {"expectedApplicationVersion": 1, "expectedSurveyVersion": 1},
    ),
    (
        "POST",
        f"/api/v1/officer/applications/{NIL}/approve-registration",
        {"expectedVersion": 1, "interestType": "FREEHOLD_SOLE"},
    ),
    (
        "POST",
        f"/api/v1/officer/applications/{NIL}/reject-registration",
        {"expectedVersion": 1, "reason": "x"},
    ),
    ("GET", f"/api/v1/parcels/{NIL}/ownership", None),
]


@pytest.mark.parametrize(("method", "path", "body"), M6_ENDPOINTS)
def test_every_m6_endpoint_requires_a_token(
    client: httpx.Client, method: str, path: str, body: Any
) -> None:
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize("role", ["citizen", "surveyor", "no_roles"])
@pytest.mark.parametrize(("method", "path", "body"), M6_ENDPOINTS)
def test_citizens_surveyors_and_roleless_users_are_refused(
    client: httpx.Client,
    auth_header: AuthHeaderFactory,
    role: str,
    method: str,
    path: str,
    body: Any,
) -> None:
    response = client.request(method, path, json=body, headers=auth_header(role))
    assert response.status_code == 403, response.text
    assert "requiredCapabilities" in response.json()["error"]["details"]


def test_district_admin_may_view_but_not_decide(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    district = auth_header("district_admin")
    case = case_with_submitted_survey(client, auth_header)
    app_id = case["app"]["id"]
    assert client.get(f"/api/v1/officer/applications/{app_id}", headers=district).status_code == 200
    denied = client.post(
        f"/api/v1/officer/applications/{app_id}/approve-registration",
        json={"expectedVersion": 1, "interestType": "FREEHOLD_SOLE"},
        headers={**district, "Idempotency-Key": f"d-{uuid4()}"},
    )
    assert denied.status_code == 403
    assert (
        client.post(
            f"/api/v1/officer/surveys/{case['survey']['id']}/accept",
            json={"expectedApplicationVersion": 1, "expectedSurveyVersion": 1},
            headers={**district, "Idempotency-Key": f"d-{uuid4()}"},
        ).status_code
        == 403
    )
    # The refusal is in the case's audit trail with the actor and outcome.
    trail = officer_view(client, officer, app_id)["auditTrail"]
    assert any(e["action"] == "REGISTRATION_APPROVED" and e["outcome"] == "DENIED" for e in trail)


def test_guessed_ids_and_citizen_drafts_are_not_reviewable(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    random_id = str(uuid4())
    assert (
        client.get(f"/api/v1/officer/applications/{random_id}", headers=officer).status_code == 404
    )
    assert client.get(f"/api/v1/officer/surveys/{random_id}", headers=officer).status_code == 404
    assert client.get(f"/api/v1/parcels/{random_id}/ownership", headers=officer).status_code == 404
    draft = client.post("/api/v1/applications", headers=auth_header("citizen")).json()
    assert (
        client.get(f"/api/v1/officer/applications/{draft['id']}", headers=officer).status_code
        == 404
    )


def test_officer_evidence_access_is_a_short_lived_private_grant(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    view = officer_view(client, officer, case["app"]["id"])
    document = view["documents"][0]
    grant = client.get(
        f"/api/v1/officer/applications/{case['app']['id']}/documents/{document['id']}/download",
        headers=officer,
    )
    assert grant.status_code == 200, grant.text
    assert "X-Amz-Signature" in grant.json()["url"] and grant.json()["expiresInSeconds"] <= 900
    assert "objectKey" not in str(view)
    citizen_attempt = client.get(
        f"/api/v1/officer/applications/{case['app']['id']}/documents/{document['id']}/download",
        headers=auth_header("citizen"),
    )
    assert citizen_attempt.status_code == 403
    other = submit_application(client, auth_header("citizen_other"))
    cross = client.get(
        f"/api/v1/officer/applications/{other['id']}/documents/{document['id']}/download",
        headers=officer,
    )
    assert cross.status_code == 404


def test_second_survey_on_a_registered_case_is_refused(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    case = case_with_submitted_survey(client, auth_header)
    assert accept(client, officer, case["survey"]["id"]).status_code == 200
    assert approve(client, officer, case["app"]["id"]).status_code == 200
    subject = client.get("/api/v1/me", headers=auth_header("surveyor")).json()["subject"]
    refused = client.post(
        "/api/v1/surveys",
        json={
            "registrationApplicationId": case["app"]["id"],
            "surveyPurpose": "NEW_REGISTRATION",
            "assignedSurveyorSubject": subject,
            "captureMethod": "GNSS_HANDHELD",
        },
        headers=officer,
    )
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "review_state_invalid"
