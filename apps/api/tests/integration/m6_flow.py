"""Shared HTTP helpers that drive a real case into each M6 review state.

Every step goes through the public API with real Keycloak tokens: a citizen
creates and submits an application, an officer assigns a NEW_REGISTRATION
survey, the surveyor syncs and submits it. Geometry is a server-confirmed CLEAR
square in the reserved API test strip, so runs do not collide.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import httpx

from tests.integration.fixture_types import AuthHeaderFactory
from tests.integration.test_gis_api import SIDE, clear_square, square

PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def complete_draft(version: int) -> dict[str, Any]:
    return {
        "expectedVersion": version,
        "applicantName": "Synthetic M6 Applicant",
        "contactEmail": "m6-citizen@example.invalid",
        "contactPhone": "+232 77 000 222",
        "districtCode": "WAU",
        "communityCode": "SYN-WAU-01",
        "propertyDescription": "Synthetic residential land for the M6 review workflow.",
        "approximateLocation": "Synthetic location description; not a cadastral survey.",
        "proposedLandUse": "RESIDENTIAL",
        "proposedTenureType": "FREEHOLD",
        "acquisitionBasis": "Synthetic prototype claim. LEGAL VALIDATION REQUIRED.",
        "neighbourDescriptions": "Synthetic neighbours.",
    }


def submit_application(client: httpx.Client, citizen: dict[str, str]) -> dict[str, Any]:
    created = client.post("/api/v1/applications", headers=citizen)
    assert created.status_code == 201, created.text
    app = created.json()
    saved = client.patch(
        f"/api/v1/applications/{app['id']}", headers=citizen, json=complete_draft(app["version"])
    )
    assert saved.status_code == 200, saved.text
    uploaded = client.post(
        f"/api/v1/applications/{app['id']}/documents",
        headers=citizen,
        data={"documentType": "PROOF_OF_CLAIM", "expectedVersion": str(saved.json()["version"])},
        files={"file": ("synthetic-claim.pdf", PDF, "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    submitted = client.post(
        f"/api/v1/applications/{app['id']}/submit",
        headers={**citizen, "Idempotency-Key": f"submit-{uuid4()}"},
        json={"expectedVersion": uploaded.json()["applicationVersion"]},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "SUBMITTED"
    return submitted.json()


def points(geometry: dict[str, Any]) -> list[dict[str, Any]]:
    now = datetime.now(UTC).isoformat()
    return [
        {
            "clientPointUuid": str(uuid4()),
            "sequence": index,
            "latitude": lat,
            "longitude": lon,
            "horizontalAccuracyM": 3.0,
            "capturedAt": now,
            "source": "DEVICE_GNSS",
        }
        for index, (lon, lat) in enumerate(geometry["coordinates"][0][:-1], 1)
    ]


def officer_view(client: httpx.Client, officer: dict[str, str], app_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/officer/applications/{app_id}", headers=officer)
    assert response.status_code == 200, response.text
    return response.json()


def start_review(client: httpx.Client, officer: dict[str, str], app_id: str) -> dict[str, Any]:
    version = officer_view(client, officer, app_id)["version"]
    started = client.post(
        f"/api/v1/officer/applications/{app_id}/start-review",
        headers=officer,
        json={"expectedVersion": version},
    )
    assert started.status_code == 200, started.text
    return started.json()


def assign_and_submit_survey(
    client: httpx.Client,
    officer: dict[str, str],
    surveyor: dict[str, str],
    app_id: str,
    geometry: dict[str, Any],
) -> dict[str, Any]:
    subject = client.get("/api/v1/me", headers=surveyor).json()["subject"]
    assigned = client.post(
        "/api/v1/surveys",
        json={
            "registrationApplicationId": app_id,
            "surveyPurpose": "NEW_REGISTRATION",
            "assignedSurveyorSubject": subject,
            "captureMethod": "GNSS_HANDHELD",
        },
        headers=officer,
    )
    assert assigned.status_code == 201, assigned.text
    return capture_and_submit(client, surveyor, assigned.json()["id"], geometry)


def capture_and_submit(
    client: httpx.Client, surveyor: dict[str, str], survey_id: str, geometry: dict[str, Any]
) -> dict[str, Any]:
    synced = client.post(
        f"/api/v1/surveys/{survey_id}/sync",
        json={"expectedVersion": 1, "points": points(geometry)},
        headers={**surveyor, "Idempotency-Key": f"sync-{uuid4()}"},
    )
    assert synced.status_code == 200, synced.text
    submitted = client.post(
        f"/api/v1/surveys/{survey_id}/submit",
        json={"expectedVersion": synced.json()["version"]},
        headers={**surveyor, "Idempotency-Key": f"submit-{uuid4()}"},
    )
    assert submitted.status_code == 200, submitted.text
    return submitted.json()


#: PR2-M3 synthetic QA surveyor for the WAU test cases (holds the QA grants; never the
#: capturing `musa.surveyor`, so SoD-2 holds).
QA_ROLE = "surveyor_wau"


def qa_approve(
    client: httpx.Client, qa: dict[str, str], survey_id: str, *, certify: bool = False
) -> dict[str, Any]:
    """PR2-M3 technical QA: SUBMITTED_FOR_REVIEW -> QA_IN_REVIEW -> QA_APPROVED."""
    detail = client.get(f"/api/v1/survey-qa/surveys/{survey_id}", headers=qa)
    assert detail.status_code == 200, detail.text
    version = detail.json()["captureVersion"]
    started = client.post(
        f"/api/v1/survey-qa/surveys/{survey_id}/start",
        json={"expectedSurveyVersion": version},
        headers=qa,
    )
    assert started.status_code == 200, started.text
    approved = client.post(
        f"/api/v1/survey-qa/surveys/{survey_id}/approve",
        json={"expectedSurveyVersion": version, "certify": certify},
        headers={**qa, "Idempotency-Key": f"qa-{uuid4()}"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["surveyStatus"] == "QA_APPROVED"
    return approved.json()


def case_with_submitted_survey(
    client: httpx.Client,
    auth_header: AuthHeaderFactory,
    geometry: dict[str, Any] | None = None,
    *,
    qa: bool = True,
) -> dict[str, Any]:
    """SUBMITTED application -> UNDER_REVIEW with one submitted survey.

    From PR2-M3 the survey has passed technical QA (QA_APPROVED, ready for the registry
    review) unless `qa=False`, which leaves it SUBMITTED_FOR_REVIEW.
    """
    officer = auth_header("land_officer")
    app = submit_application(client, auth_header("citizen"))
    start_review(client, officer, app["id"])
    shape = geometry or clear_square(client, officer)
    survey = assign_and_submit_survey(client, officer, auth_header("surveyor"), app["id"], shape)
    if qa:
        qa_approve(client, auth_header(QA_ROLE), survey["id"])
    return {"app": app, "survey": survey, "geometry": shape}


def decision_body(
    client: httpx.Client, officer: dict[str, str], survey_id: str, **extra: Any
) -> dict[str, Any]:
    detail = client.get(f"/api/v1/officer/surveys/{survey_id}", headers=officer)
    assert detail.status_code == 200, detail.text
    body = detail.json()
    return {
        "expectedApplicationVersion": body["application"]["version"],
        "expectedSurveyVersion": body["captureVersion"],
        **extra,
    }


def accept(client: httpx.Client, officer: dict[str, str], survey_id: str) -> httpx.Response:
    return client.post(
        f"/api/v1/officer/surveys/{survey_id}/accept",
        json=decision_body(client, officer, survey_id),
        headers={**officer, "Idempotency-Key": f"accept-{uuid4()}"},
    )


def approve(
    client: httpx.Client, officer: dict[str, str], app_id: str, key: str | None = None
) -> httpx.Response:
    version = officer_view(client, officer, app_id)["version"]
    return client.post(
        f"/api/v1/officer/applications/{app_id}/approve-registration",
        json={"expectedVersion": version, "interestType": "FREEHOLD_SOLE"},
        headers={**officer, "Idempotency-Key": key or f"approve-{uuid4()}"},
    )


def neighbour(geometry: dict[str, Any], dx: float, dy: float = 0.0) -> dict[str, Any]:
    lon, lat = geometry["coordinates"][0][0]
    return square(lon + dx * SIDE, lat + dy * SIDE)
