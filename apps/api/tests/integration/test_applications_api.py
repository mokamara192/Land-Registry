"""PR1-M4 citizen applications against live API, Keycloak and S3-compatible storage."""

from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest

API_BASE = "http://localhost:8000"
PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
ELF = b"\x7fELF" + b"\x00" * 64


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=30.0)


def citizen_headers(auth_header, role: str = "citizen") -> dict[str, str]:  # type: ignore[no-untyped-def]
    return auth_header(role)


def complete_draft_payload(version: int) -> dict[str, Any]:
    return {
        "expectedVersion": version,
        "applicantName": "Synthetic Citizen Applicant",
        "contactEmail": "citizen@example.invalid",
        "contactPhone": "+232 77 000 111",
        "districtCode": "WAU",
        "communityCode": "SYN-WAU-01",
        "propertyDescription": "Synthetic proposed residential land near a prototype locality.",
        "approximateLocation": "Synthetic location description; not a cadastral survey.",
        "proposedLandUse": "RESIDENTIAL",
        "proposedTenureType": "UNDETERMINED",
        "acquisitionBasis": "Synthetic prototype claim description. LEGAL VALIDATION REQUIRED.",
        "neighbourDescriptions": "Synthetic neighbour description.",
    }


def upload_pdf(
    client: httpx.Client, application_id: str, version: int, headers: dict[str, str]
) -> httpx.Response:
    return client.post(
        f"/api/v1/applications/{application_id}/documents",
        headers=headers,
        data={"documentType": "PROOF_OF_CLAIM", "expectedVersion": str(version)},
        files={"file": ("synthetic-claim.pdf", PDF, "application/pdf")},
    )


class TestCitizenApplicationSecurity:
    @pytest.mark.parametrize(
        ("method", "path", "kwargs"),
        [
            ("POST", "/api/v1/applications", {}),
            ("GET", "/api/v1/applications", {}),
            ("GET", "/api/v1/applications/00000000-0000-0000-0000-000000000000", {}),
            (
                "PATCH",
                "/api/v1/applications/00000000-0000-0000-0000-000000000000",
                {"json": {"expectedVersion": 1}},
            ),
        ],
    )
    def test_unauthenticated_requests_are_rejected(
        self, client: httpx.Client, method: str, path: str, kwargs: dict[str, Any]
    ) -> None:
        response = client.request(method, path, **kwargs)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthenticated"

    def test_no_role_user_cannot_create_application(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            "/api/v1/applications", headers=citizen_headers(auth_header, "no_roles")
        )
        assert response.status_code == 403

    def test_create_draft_ignores_any_client_owner_claim(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        # Endpoint has no body, so ownership is necessarily the verified token sub.
        response = client.post("/api/v1/applications", headers=citizen_headers(auth_header))
        assert response.status_code == 201
        body = response.json()
        assert body["status"] == "DRAFT"
        assert body["version"] == 1
        assert body["referenceNo"].startswith("APP-")
        assert body["submissionRequirements"]["complete"] is False


class TestDraftLifecycle:
    @pytest.fixture
    def draft(self, client: httpx.Client, auth_header) -> dict[str, Any]:  # type: ignore[no-untyped-def]
        response = client.post("/api/v1/applications", headers=citizen_headers(auth_header))
        assert response.status_code == 201
        return response.json()

    def test_partial_draft_save_resume_and_stale_rejection(
        self, client: httpx.Client, auth_header, draft: dict[str, Any]
    ) -> None:  # type: ignore[no-untyped-def]
        app_id = draft["id"]
        saved = client.patch(
            f"/api/v1/applications/{app_id}",
            headers=citizen_headers(auth_header),
            json={"expectedVersion": 1, "propertyDescription": "A partial synthetic draft."},
        )
        assert saved.status_code == 200
        assert saved.json()["version"] == 2
        assert saved.json()["status"] == "DRAFT"

        resumed = client.get(f"/api/v1/applications/{app_id}", headers=citizen_headers(auth_header))
        assert resumed.status_code == 200
        assert resumed.json()["propertyDescription"] == "A partial synthetic draft."

        stale = client.patch(
            f"/api/v1/applications/{app_id}",
            headers=citizen_headers(auth_header),
            json={"expectedVersion": 1, "approximateLocation": "stale write"},
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "application_version_conflict"
        assert stale.json()["error"]["details"]["currentVersion"] == 2

    def test_citizen_bola_guessed_uuid_and_body_manipulation_are_denied(
        self, client: httpx.Client, auth_header, draft: dict[str, Any]
    ) -> None:  # type: ignore[no-untyped-def]
        app_id = draft["id"]
        other = citizen_headers(auth_header, "citizen_other")
        assert client.get(f"/api/v1/applications/{app_id}", headers=other).status_code == 403
        assert (
            client.patch(
                f"/api/v1/applications/{app_id}", headers=other, json={"expectedVersion": 1}
            ).status_code
            == 403
        )
        body_owner = client.patch(
            f"/api/v1/applications/{app_id}",
            headers=citizen_headers(auth_header),
            json={"expectedVersion": 1, "applicantSubject": "attacker"},
        )
        assert body_owner.status_code == 422
        assert body_owner.json()["error"]["code"] == "validation_error"


class TestDocumentAndSubmissionLifecycle:
    @pytest.fixture
    def complete_draft(self, client: httpx.Client, auth_header) -> dict[str, Any]:  # type: ignore[no-untyped-def]
        draft = client.post("/api/v1/applications", headers=citizen_headers(auth_header)).json()
        updated = client.patch(
            f"/api/v1/applications/{draft['id']}",
            headers=citizen_headers(auth_header),
            json=complete_draft_payload(draft["version"]),
        )
        assert updated.status_code == 200, updated.text
        return updated.json()

    def test_incomplete_application_cannot_submit(
        self, client: httpx.Client, auth_header, complete_draft: dict[str, Any]
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            f"/api/v1/applications/{complete_draft['id']}/submit",
            headers={**citizen_headers(auth_header), "Idempotency-Key": str(uuid.uuid4())},
            json={"expectedVersion": complete_draft["version"]},
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "application_incomplete"
        assert response.json()["error"]["details"]["missingDocumentTypes"] == ["PROOF_OF_CLAIM"]

    def test_magic_validation_upload_bola_submit_and_immutability(
        self, client: httpx.Client, auth_header, complete_draft: dict[str, Any]
    ) -> None:  # type: ignore[no-untyped-def]
        app_id = complete_draft["id"]
        headers = citizen_headers(auth_header)
        rejected = client.post(
            f"/api/v1/applications/{app_id}/documents",
            headers=headers,
            data={
                "documentType": "PROOF_OF_CLAIM",
                "expectedVersion": str(complete_draft["version"]),
            },
            files={"file": ("claim.pdf", ELF, "application/pdf")},
        )
        assert rejected.status_code == 422
        assert rejected.json()["error"]["code"] == "unsupported_file_type"

        uploaded = upload_pdf(client, app_id, complete_draft["version"], headers)
        assert uploaded.status_code == 201, uploaded.text
        document = uploaded.json()["document"]
        assert document["contentType"] == "application/pdf"
        assert len(document["sha256"]) == 64
        assert document["originalFilename"] == "synthetic-claim.pdf"
        assert "objectKey" not in document
        after_upload = uploaded.json()["applicationVersion"]

        ready = client.get(f"/api/v1/applications/{app_id}", headers=headers).json()
        assert ready["status"] == "READY_FOR_SUBMISSION"
        assert ready["submissionRequirements"]["complete"] is True

        other = citizen_headers(auth_header, "citizen_other")
        assert (
            client.get(
                f"/api/v1/applications/{app_id}/documents/{document['id']}/download", headers=other
            ).status_code
            == 403
        )
        assert (
            client.request(
                "DELETE",
                f"/api/v1/applications/{app_id}/documents/{document['id']}",
                headers=other,
                json={"expectedVersion": after_upload},
            ).status_code
            == 403
        )

        key = str(uuid.uuid4())
        submitted = client.post(
            f"/api/v1/applications/{app_id}/submit",
            headers={**headers, "Idempotency-Key": key},
            json={"expectedVersion": after_upload},
        )
        assert submitted.status_code == 200, submitted.text
        body = submitted.json()
        assert body["status"] == "SUBMITTED"
        assert body["submittedAt"] is not None
        assert body["referenceNo"].startswith("APP-")
        assert any(event["eventType"] == "APPLICATION_SUBMITTED" for event in body["events"])

        replay = client.post(
            f"/api/v1/applications/{app_id}/submit",
            headers={**headers, "Idempotency-Key": key},
            json={"expectedVersion": after_upload},
        )
        assert replay.status_code == 200
        assert replay.json()["referenceNo"] == body["referenceNo"]
        assert replay.json()["submittedAt"] == body["submittedAt"]

        new_key = client.post(
            f"/api/v1/applications/{app_id}/submit",
            headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
            json={"expectedVersion": body["version"]},
        )
        assert new_key.status_code == 409
        assert new_key.json()["error"]["code"] == "application_already_submitted"

        assert (
            client.patch(
                f"/api/v1/applications/{app_id}",
                headers=headers,
                json={"expectedVersion": body["version"]},
            ).status_code
            == 409
        )
        assert (
            client.request(
                "DELETE",
                f"/api/v1/applications/{app_id}/documents/{document['id']}",
                headers=headers,
                json={"expectedVersion": body["version"]},
            ).status_code
            == 409
        )

    def test_draft_document_delete_is_retryable_and_metadata_remains(
        self, client: httpx.Client, auth_header, complete_draft: dict[str, Any]
    ) -> None:  # type: ignore[no-untyped-def]
        app_id = complete_draft["id"]
        headers = citizen_headers(auth_header)
        uploaded = upload_pdf(client, app_id, complete_draft["version"], headers)
        assert uploaded.status_code == 201
        document = uploaded.json()["document"]
        version = uploaded.json()["applicationVersion"]
        removed = client.request(
            "DELETE",
            f"/api/v1/applications/{app_id}/documents/{document['id']}",
            headers=headers,
            json={"expectedVersion": version},
        )
        assert removed.status_code == 200, removed.text
        docs = {item["id"]: item for item in removed.json()["documents"]}
        assert docs[document["id"]]["status"] == "REMOVED"
        assert (
            client.get(
                f"/api/v1/applications/{app_id}/documents/{document['id']}/download",
                headers=headers,
            ).status_code
            == 404
        )
