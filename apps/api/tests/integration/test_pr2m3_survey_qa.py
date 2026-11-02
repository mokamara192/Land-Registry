"""PR2-M3 survey QA end to end (real Keycloak tokens, PostgreSQL/PostGIS, object storage).

Field Capture -> Survey QA -> Registry Review -> Authoritative Parcel (ADR-0022 C-1, C-3,
C-4). Every request goes to the running API with a token issued to a synthetic user
seeded by `app.ops.identity_seed`. Nothing is mocked. Scenarios:

1. QA approval by a distinct WAU QA surveyor, then registry acceptance and registration;
   QA is idempotent and audited;
2. the land officer cannot accept a survey before QA approval;
3. SoD-2: the assigned surveyor cannot QA their own survey, even holding the QA grant;
4. jurisdiction: a WAR QA surveyor cannot open or decide a WAU survey, nor list it;
5. QA return: reason required, a new revision opens for the same surveyor, the returned
   revision is final;
6. certification needs `survey:certify`;
7. citizens, land officers and the public hold no QA permission;
8. QA never changes a registered parcel (status, geometry version count).

The records created are synthetic and stay.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration import m6_flow
from tests.integration.fixture_types import AuthHeaderFactory

API_BASE = "http://localhost:8000"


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


def qa_detail(client: httpx.Client, qa: dict[str, str], survey: str) -> dict[str, Any]:
    return ok(client.get(f"/api/v1/survey-qa/surveys/{survey}", headers=qa))


def start(client: httpx.Client, qa: dict[str, str], survey: str, version: int) -> httpx.Response:
    return client.post(
        f"/api/v1/survey-qa/surveys/{survey}/start",
        json={"expectedSurveyVersion": version},
        headers=qa,
    )


def approve(
    client: httpx.Client,
    qa: dict[str, str],
    survey: str,
    version: int,
    *,
    key: str | None = None,
    certify: bool = False,
) -> httpx.Response:
    return client.post(
        f"/api/v1/survey-qa/surveys/{survey}/approve",
        json={"expectedSurveyVersion": version, "certify": certify},
        headers={**qa, "Idempotency-Key": key or f"qa-{uuid4()}"},
    )


def audit_actions(client: httpx.Client, auditor: dict[str, str], survey: str) -> set[str]:
    items = ok(
        client.get(
            "/api/v1/compliance/audit-events?resourceType=SURVEY_QA&pageSize=100",
            headers=auditor,
        )
    )["items"]
    return {i["action"] for i in items if str(i.get("resourceId")) == survey}


class TestHappyPath:
    def test_qa_then_registry_acceptance_then_registration(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        officer = auth_header("land_officer")
        qa = auth_header(m6_flow.QA_ROLE)
        case = m6_flow.case_with_submitted_survey(client, auth_header, qa=False)
        survey = case["survey"]["id"]

        detail = qa_detail(client, qa, survey)
        assert detail["status"] == "SUBMITTED_FOR_REVIEW"
        assert detail["allowedActions"] == ["START_QA"]
        assert {c["code"] for c in detail["checks"]} >= {
            "POINT_COUNT",
            "SELF_INTERSECTION",
            "AREA_PERIMETER",
            "OVERLAP",
            "ADJACENT_PARCELS",
            "ACCURACY",
            "EVIDENCE",
        }
        assert not [c for c in detail["checks"] if c["status"] == "FAIL"]
        assert "LEGAL VALIDATION REQUIRED" in detail["notice"]
        version = detail["captureVersion"]

        # The registry review may not accept before QA approval.
        early = m6_flow.accept(client, officer, survey)
        assert early.status_code == 409 and code(early) == "survey_qa_required"
        assert (
            "ACCEPT_SURVEY"
            not in ok(client.get(f"/api/v1/officer/surveys/{survey}", headers=officer))[
                "allowedActions"
            ]
        )

        assert ok(start(client, qa, survey, version))["surveyStatus"] == "QA_IN_REVIEW"
        replay_start = ok(start(client, qa, survey, version))
        assert replay_start["replayed"] is True

        key = f"qa-{uuid4()}"
        approved = ok(approve(client, qa, survey, version, key=key))
        assert approved["surveyStatus"] == "QA_APPROVED" and approved["replayed"] is False
        review = approved["review"]
        assert review["decision"] == "APPROVED" and review["certified"] is False
        assert len(review["reviewedGeometrySha256"]) == 64
        assert (
            review["reviewedBySubject"]
            != client.get("/api/v1/me", headers=auth_header("surveyor")).json()["subject"]
        )
        again = ok(approve(client, qa, survey, version, key=key))
        assert again["replayed"] is True and again["review"]["id"] == review["id"]
        reused = approve(client, qa, survey, version, key=key, certify=True)
        assert reused.status_code == 409 and code(reused) == "idempotency_key_reused"

        officer_view = ok(client.get(f"/api/v1/officer/surveys/{survey}", headers=officer))
        assert officer_view["qaBasis"] == "QA_APPROVED"
        assert "ACCEPT_SURVEY" in officer_view["allowedActions"]
        assert ok(m6_flow.accept(client, officer, survey))["surveyStatus"] == "ACCEPTED"
        registered = ok(m6_flow.approve(client, officer, case["app"]["id"]))
        assert registered["applicationStatus"] == "REGISTERED"

        actions = audit_actions(client, auth_header("lfc_audit"), survey)
        assert {"SURVEY_QA_OPENED", "SURVEY_QA_STARTED", "SURVEY_QA_APPROVED"} <= actions


class TestSeparationOfDutiesAndJurisdiction:
    def test_assigned_surveyor_cannot_qa_their_own_survey(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        officer = auth_header("land_officer")
        qa = auth_header(m6_flow.QA_ROLE)  # holds the QA grants AND is the capturer here
        app = m6_flow.submit_application(client, auth_header("citizen"))
        m6_flow.start_review(client, officer, app["id"])
        shape = m6_flow.clear_square(client, officer)
        survey = m6_flow.assign_and_submit_survey(client, officer, qa, app["id"], shape)["id"]
        detail = qa_detail(client, qa, survey)
        assert detail["allowedActions"] == []
        refused = start(client, qa, survey, detail["captureVersion"])
        assert refused.status_code == 403 and code(refused) == "qa_forbidden"
        assert refused.json()["error"]["details"]["rule"] == "assigned_surveyor_cannot_qa"
        assert "SURVEY_QA_STARTED" in audit_actions(client, auth_header("lfc_audit"), survey)

    def test_the_capturing_pr1_surveyor_holds_no_qa_permission(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        case = m6_flow.case_with_submitted_survey(client, auth_header, qa=False)
        survey = case["survey"]["id"]
        surveyor = auth_header("surveyor")
        for response in (
            client.get(f"/api/v1/survey-qa/surveys/{survey}", headers=surveyor),
            start(client, surveyor, survey, 3),
            client.get("/api/v1/survey-qa/queue", headers=surveyor),
        ):
            assert response.status_code == 403, response.text

    def test_other_district_qa_surveyor_is_refused(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        case = m6_flow.case_with_submitted_survey(client, auth_header, qa=False)
        survey = case["survey"]["id"]
        war = auth_header("surveyor_war")
        for response in (
            client.get(f"/api/v1/survey-qa/surveys/{survey}", headers=war),
            start(client, war, survey, 3),
            approve(client, war, survey, 3),
        ):
            assert response.status_code == 403, response.text
            assert code(response) == "outside_jurisdiction"
        listed = ok(client.get("/api/v1/survey-qa/queue?pageSize=100", headers=war))["items"]
        assert survey not in {i["surveyId"] for i in listed}
        wau = ok(
            client.get("/api/v1/survey-qa/queue?pageSize=100", headers=auth_header(m6_flow.QA_ROLE))
        )
        assert wau["total"] >= 1 and all(i["districtCode"] == "WAU" for i in wau["items"])

    @pytest.mark.parametrize("role", ["citizen", "land_officer", "district_admin", "no_roles"])
    def test_non_qa_roles_are_refused(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, role: str
    ) -> None:
        response = client.get("/api/v1/survey-qa/queue", headers=auth_header(role))
        assert response.status_code == 403, response.text

    def test_the_public_is_refused(self, client: httpx.Client) -> None:
        assert client.get("/api/v1/survey-qa/queue").status_code == 401


class TestReturnAndCertification:
    def test_return_opens_a_new_revision_and_is_final(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        qa = auth_header(m6_flow.QA_ROLE)
        surveyor = auth_header("surveyor")
        case = m6_flow.case_with_submitted_survey(client, auth_header, qa=False)
        survey = case["survey"]["id"]
        detail = qa_detail(client, qa, survey)
        version, revision = detail["captureVersion"], detail["revision"]
        ok(start(client, qa, survey, version))
        path = f"/api/v1/survey-qa/surveys/{survey}/return"
        missing = client.post(
            path,
            json={"expectedSurveyVersion": version, "reason": " "},
            headers={**qa, "Idempotency-Key": f"r-{uuid4()}"},
        )
        assert missing.status_code == 422, missing.text
        reason = "Synthetic QA: re-observe the south-west corner."
        comment = "Synthetic QA reviewer comment, not for the surveyor."
        returned = ok(
            client.post(
                path,
                json={"expectedSurveyVersion": version, "reason": reason, "comment": comment},
                headers={**qa, "Idempotency-Key": f"r-{uuid4()}"},
            )
        )
        assert returned["surveyStatus"] == "QA_RETURNED"
        successor = returned["review"]["successorSurveyId"]
        assert successor
        listing = ok(client.get("/api/v1/surveys/assigned", headers=surveyor))
        mine = {s["id"]: s for s in listing["items"]}
        # PR2-M3 C-7: the structured, authoritative QA return (from survey_qa_reviews) is
        # the only thing the app treats as feedback; the instructions stay ordinary text.
        # Reviewer comment, identity, review time and checks never reach the surveyor.
        assert successor in mine
        assert mine[successor]["qaFeedback"] == {
            "status": "QA_RETURNED",
            "revision": revision,
            "reason": reason,
        }
        assert mine[successor]["assignmentInstructions"] == (
            f"QA RETURNED (revision {revision}): {reason}"
        )
        assert comment not in str(listing)
        assert returned["review"]["reviewedBySubject"] not in str(listing)
        assert returned["review"]["reviewedAt"] not in str(listing)
        assert set(mine[successor]) == {
            "id",
            "surveyPurpose",
            "status",
            "version",
            "captureMethod",
            "horizontalAccuracyTargetM",
            "assignmentInstructions",
            "pointCount",
            "updatedAt",
            "qaFeedback",
            "notice",
        }
        assert survey not in mine
        # Only the assigned surveyor sees it: the QA reviewer and a WAR surveyor do not,
        # a citizen is refused, the public is unauthenticated.
        for other in ("surveyor_war", m6_flow.QA_ROLE):
            theirs = ok(client.get("/api/v1/surveys/assigned", headers=auth_header(other)))
            assert successor not in {s["id"] for s in theirs["items"]}, other
            assert reason not in str(theirs), other
        citizen_list = client.get("/api/v1/surveys/assigned", headers=auth_header("citizen"))
        assert citizen_list.status_code == 403
        assert client.get("/api/v1/surveys/assigned").status_code == 401
        # The returned revision is final: no QA decision, no registry acceptance.
        assert approve(client, qa, survey, version).status_code == 409
        refused = m6_flow.accept(client, auth_header("land_officer"), survey)
        assert refused.status_code == 409
        # The new revision goes through capture, QA and acceptance as normal.
        m6_flow.capture_and_submit(client, surveyor, successor, case["geometry"])
        m6_flow.qa_approve(client, qa, successor)
        assert m6_flow.accept(client, auth_header("land_officer"), successor).status_code == 200

    def test_certified_approval(self, client: httpx.Client, auth_header: AuthHeaderFactory) -> None:
        qa = auth_header(m6_flow.QA_ROLE)
        case = m6_flow.case_with_submitted_survey(client, auth_header, qa=False)
        survey = case["survey"]["id"]
        version = qa_detail(client, qa, survey)["captureVersion"]
        ok(start(client, qa, survey, version))
        assert "APPROVE_AND_CERTIFY" in qa_detail(client, qa, survey)["allowedActions"]
        certified = ok(approve(client, qa, survey, version, certify=True))
        assert certified["review"]["certified"] is True


class TestRegisteredParcelsUnaffected:
    def test_qa_activity_changes_no_registered_parcel(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        officer = auth_header("land_officer")
        case = m6_flow.case_with_submitted_survey(client, auth_header)
        assert m6_flow.accept(client, officer, case["survey"]["id"]).status_code == 200
        registered = ok(m6_flow.approve(client, officer, case["app"]["id"]))
        parcel = registered["parcel"]
        before = ok(client.get(f"/api/v1/parcels/{parcel['id']}", headers=officer))
        # Further QA activity elsewhere does not touch this parcel.
        other = m6_flow.case_with_submitted_survey(client, auth_header, qa=False)
        m6_flow.qa_approve(client, auth_header(m6_flow.QA_ROLE), other["survey"]["id"])
        after = ok(client.get(f"/api/v1/parcels/{parcel['id']}", headers=officer))
        assert after["status"] == before["status"] == "REGISTERED"
        assert after["geometry"] == before["geometry"]


class TestStructuredQaFeedback:
    """PR2-M3 C-7 follow-up: free text never counts as an authoritative QA return."""

    def test_staff_text_imitating_a_qa_return_is_not_qa_feedback(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        # Imported here: the resurvey module's helpers need a registered parcel.
        from tests.integration.test_pr2m3_resurvey import (
            case_detail,
            open_case,
            registered_parcel,
            subject,
        )

        officer = auth_header("land_officer")
        surveyor = auth_header("surveyor")
        parcel = registered_parcel(client, auth_header)
        case = open_case(client, officer, parcel["ref"])
        imitation = "QA RETURNED (revision 1): Synthetic staff text, not a QA decision."
        version = case_detail(client, officer, case["id"])["case"]["version"]
        ok(
            client.post(
                f"/api/v1/resurvey-cases/{case['id']}/surveys",
                json={
                    "expectedCaseVersion": version,
                    "assignedSurveyorSubject": subject(client, surveyor),
                    "captureMethod": "GNSS_HANDHELD",
                    "instructions": imitation,
                },
                headers=officer,
            ),
            201,
        )
        survey = str(case_detail(client, officer, case["id"])["surveys"][-1]["id"])
        mine = {
            s["id"]: s
            for s in ok(client.get("/api/v1/surveys/assigned", headers=surveyor))["items"]
        }
        assert survey in mine
        assert mine[survey]["assignmentInstructions"] == imitation
        assert mine[survey]["qaFeedback"] is None
