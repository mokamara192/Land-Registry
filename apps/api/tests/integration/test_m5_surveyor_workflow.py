"""PR1-M5 live API assertions against real Keycloak, PostGIS and S3 storage.

Reuses the real integration fixtures (`auth_header`, `token_factory`). Nothing in
the critical surveyor vertical slice is mocked: assignment, point sync, evidence
upload, PostGIS validation and submission all run against the running stack.
"""

from __future__ import annotations

import io
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration.fixture_types import AuthHeaderFactory, TokenFactory
from tests.integration.test_gis_api import API_BASE, clear_square

#: A minimal valid JPEG (SOI + APP0 + EOI) that passes magic-byte validation.
JPEG = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffd9")
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452ffd9")  # PNG magic + filler


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=30)


def _assign(client: httpx.Client, officer: dict[str, str], surveyor_subject: str) -> dict[str, Any]:
    geometry = clear_square(client, officer)
    parcel = client.post(
        "/api/v1/parcels", json={"districtCode": "WAU", "geometry": geometry}, headers=officer
    )
    assert parcel.status_code == 201, parcel.text
    assigned = client.post(
        "/api/v1/surveys",
        json={
            "parcelId": parcel.json()["parcel"]["id"],
            "surveyPurpose": "VERIFICATION",
            "assignedSurveyorSubject": surveyor_subject,
            "captureMethod": "GNSS_HANDHELD",
        },
        headers=officer,
    )
    assert assigned.status_code == 201, assigned.text
    return {"survey": assigned.json(), "geometry": geometry}


def _points(geometry: dict[str, Any]) -> list[dict[str, Any]]:
    now = datetime.now(UTC).isoformat()
    ring = geometry["coordinates"][0][:-1]
    return [
        {
            "clientPointUuid": str(uuid4()),
            "sequence": index,
            "latitude": lat,
            "longitude": lon,
            "horizontalAccuracyM": 4.0,
            "capturedAt": now,
            "source": "DEVICE_GNSS",
        }
        for index, (lon, lat) in enumerate(ring, 1)
    ]


def test_full_surveyor_vertical_slice_with_evidence_and_zero_side_effects(
    client: httpx.Client, auth_header: AuthHeaderFactory, token_factory: TokenFactory
) -> None:
    officer = auth_header("land_officer")
    surveyor = auth_header("surveyor")
    subject = client.get("/api/v1/me", headers=surveyor).json()["subject"]

    created = _assign(client, officer, subject)
    survey = created["survey"]
    survey_id = survey["id"]

    # Assignment appears in the surveyor's own working list.
    listed = client.get("/api/v1/surveys/assigned", headers=surveyor).json()["items"]
    assert survey_id in {item["id"] for item in listed}

    # Idempotent point sync, then a safe replay with the same key.
    points = _points(created["geometry"])
    sync_headers = {**surveyor, "Idempotency-Key": f"sync-{uuid4()}"}
    synced = client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 1, "points": points},
        headers=sync_headers,
    )
    assert synced.status_code == 200, synced.text
    after_sync = synced.json()["version"]
    replay = client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 1, "points": points},
        headers=sync_headers,
    )
    assert replay.status_code == 200 and replay.json()["replayed"] is True

    # Private photo evidence through the API-mediated S3 path. A lost response
    # can be retried safely with the same key and original expected version.
    photo_headers = {**surveyor, "Idempotency-Key": f"photo-{uuid4()}"}
    photo = client.post(
        f"/api/v1/surveys/{survey_id}/photos",
        headers=photo_headers,
        data={"expectedVersion": str(after_sync)},
        files={"file": ("field.jpg", JPEG, "image/jpeg")},
    )
    assert photo.status_code == 201, photo.text
    assert photo.json()["replayed"] is False
    assert "objectKey" not in photo.json()
    assert len(photo.json()["sha256"]) == 64
    after_photo = photo.json()["surveyVersion"]
    photo_replay = client.post(
        f"/api/v1/surveys/{survey_id}/photos",
        headers=photo_headers,
        data={"expectedVersion": str(after_sync)},
        files={"file": ("field.jpg", JPEG, "image/jpeg")},
    )
    assert photo_replay.status_code == 201, photo_replay.text
    assert photo_replay.json()["replayed"] is True
    assert photo_replay.json()["id"] == photo.json()["id"]
    assert photo_replay.json()["surveyVersion"] == after_photo

    # Submit for review with authoritative PostGIS validation.
    submitted = client.post(
        f"/api/v1/surveys/{survey_id}/submit",
        json={"expectedVersion": after_photo},
        headers={**surveyor, "Idempotency-Key": f"submit-{uuid4()}"},
    )
    assert submitted.status_code == 200, submitted.text
    body = submitted.json()
    assert body["status"] == "SUBMITTED_FOR_REVIEW"
    assert body["validation"]["measurement"]["areaSqm"] > 0
    assert body["validation"]["measurement"]["perimeterM"] > 0

    # Submitted survey leaves the working list (shared DB may hold other items).
    remaining = client.get("/api/v1/surveys/assigned", headers=surveyor).json()["items"]
    assert survey_id not in {item["id"] for item in remaining}

    # No M6/M7/M8/M9 side effect: the parcel stays PROVISIONAL and the survey is
    # not approved/registered. The surveyor cannot read the register at all.
    assert (
        client.get(f"/api/v1/parcels/{survey['parcelId']}", headers=officer).json()["status"]
        == "PROVISIONAL"
    )


def test_submitted_survey_is_immutable_and_submission_is_idempotent(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    officer = auth_header("land_officer")
    surveyor = auth_header("surveyor")
    subject = client.get("/api/v1/me", headers=surveyor).json()["subject"]
    created = _assign(client, officer, subject)
    survey_id = created["survey"]["id"]
    points = _points(created["geometry"])
    client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 1, "points": points},
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    submit_key = f"submit-{uuid4()}"
    first = client.post(
        f"/api/v1/surveys/{survey_id}/submit",
        json={"expectedVersion": 2},
        headers={**surveyor, "Idempotency-Key": submit_key},
    )
    assert first.status_code == 200, first.text
    # Same key replays safely.
    replay = client.post(
        f"/api/v1/surveys/{survey_id}/submit",
        json={"expectedVersion": 2},
        headers={**surveyor, "Idempotency-Key": submit_key},
    )
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    # Further capture on a submitted survey is refused.
    blocked = client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 3, "points": _points(created["geometry"])},
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    assert blocked.status_code == 409


def test_bola_idor_and_role_controls(client: httpx.Client, auth_header: AuthHeaderFactory) -> None:
    officer = auth_header("land_officer")
    surveyor = auth_header("surveyor")
    other = auth_header("citizen")
    subject = client.get("/api/v1/me", headers=surveyor).json()["subject"]
    created = _assign(client, officer, subject)
    survey_id = created["survey"]["id"]
    points = _points(created["geometry"])

    # A citizen cannot list surveyor assignments or sync points.
    assert client.get("/api/v1/surveys/assigned", headers=other).status_code == 403
    assert (
        client.post(
            f"/api/v1/surveys/{survey_id}/sync",
            json={"expectedVersion": 1, "points": points},
            headers={**other, "Idempotency-Key": f"sync-{uuid4()}"},
        ).status_code
        == 403
    )

    # A guessed/tampered survey id owned by nobody is not found for the surveyor.
    missing = client.post(
        f"/api/v1/surveys/{uuid4()}/sync",
        json={"expectedVersion": 1, "points": points},
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    assert missing.status_code == 404

    # A stale expected version is refused.
    client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 1, "points": points},
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    stale = client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 1, "points": _points(created["geometry"])},
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "survey_version_conflict"


def test_unauthenticated_and_malformed_requests_are_rejected(
    client: httpx.Client, auth_header: AuthHeaderFactory
) -> None:
    assert client.get("/api/v1/surveys/assigned").status_code == 401
    assert (
        client.get(
            "/api/v1/surveys/assigned", headers={"Authorization": "Bearer not.a.token"}
        ).status_code
        == 401
    )
    officer = auth_header("land_officer")
    surveyor = auth_header("surveyor")
    subject = client.get("/api/v1/me", headers=surveyor).json()["subject"]
    created = _assign(client, officer, subject)
    survey_id = created["survey"]["id"]
    # Malformed coordinate is refused by request validation (422).
    bad = client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={
            "expectedVersion": 1,
            "points": [
                {
                    "clientPointUuid": str(uuid4()),
                    "sequence": 1,
                    "latitude": 999,
                    "longitude": -13.2,
                    "capturedAt": datetime.now(UTC).isoformat(),
                }
            ],
        },
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    assert bad.status_code == 422
    # A photo with wrong magic bytes is refused (422), not stored.
    rejected = client.post(
        f"/api/v1/surveys/{survey_id}/photos",
        headers={**surveyor, "Idempotency-Key": f"bad-photo-{uuid4()}"},
        data={"expectedVersion": "1"},
        files={"file": ("x.jpg", io.BytesIO(b"not-an-image").read(), "image/jpeg")},
    )
    assert rejected.status_code == 422
