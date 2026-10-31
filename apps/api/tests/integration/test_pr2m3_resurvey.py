"""PR2-M3 increment 2 end to end (real Keycloak tokens, PostgreSQL/PostGIS, object storage).

Registered parcel -> resurvey case -> field capture with evidence -> technical QA ->
registry acceptance -> boundary-correction PROPOSAL -> review -> rejection. Every request
goes to the running API with a token issued to a synthetic user seeded by
`app.ops.identity_seed`. Nothing is mocked. Proven here:

1. a parcel-only resurvey case needs no application, and its survey's registry review is
   parented by the case;
2. the assigned surveyor records field evidence (file stored privately, SHA-256 kept);
3. a resurvey cannot be accepted before QA approval, and never by its surveyor;
4. a proposal copies the accepted geometry, is labelled "not applied", is never applied,
   and its requester and surveyor cannot review it;
5. throughout, the registered parcel keeps its status, geometry and geometry history;
6. WAR staff, citizens and the public are refused; lists are filtered by jurisdiction;
7. the GIS workspace shows history, hashes and the proposal; export needs `gis:export`;
8. the legacy QA route refuses surveys that already have a QA basis.

The records created are synthetic and stay.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration import m6_flow
from tests.integration.fixture_types import AuthHeaderFactory
from tests.integration.test_gis_api import SIDE, square

API_BASE = "http://localhost:8000"
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x35\x81"
    b"\x84\x00\x00\x00\x00IEND\xaeB`\x82"
)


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


def key(prefix: str) -> dict[str, str]:
    return {"Idempotency-Key": f"{prefix}-{uuid4()}"}


def subject(client: httpx.Client, header: dict[str, str]) -> str:
    return str(ok(client.get("/api/v1/me", headers=header))["subject"])


def registered_parcel(client: httpx.Client, auth_header: AuthHeaderFactory) -> dict[str, Any]:
    """A WAU parcel registered through the full PR1 + QA path."""
    officer = auth_header("land_officer")
    case = m6_flow.case_with_submitted_survey(client, auth_header)
    assert m6_flow.accept(client, officer, case["survey"]["id"]).status_code == 200
    registered = ok(m6_flow.approve(client, officer, case["app"]["id"]))
    parcel = registered["parcel"]
    return {"id": parcel["id"], "ref": parcel["parcelRef"], "geometry": case["geometry"]}


def inset(geometry: dict[str, Any]) -> dict[str, Any]:
    """A square strictly inside the registered square (a re-observed, smaller boundary)."""
    lon, lat = geometry["coordinates"][0][0]
    return square(lon + SIDE * 0.1, lat + SIDE * 0.1, SIDE * 0.8)


def case_detail(client: httpx.Client, header: dict[str, str], case_id: str) -> dict[str, Any]:
    return ok(client.get(f"/api/v1/resurvey-cases/{case_id}", headers=header))


def open_case(client: httpx.Client, officer: dict[str, str], parcel_ref: str) -> dict[str, Any]:
    created = ok(
        client.post(
            "/api/v1/resurvey-cases",
            json={"parcelRef": parcel_ref, "reason": "Synthetic: re-check the north boundary."},
            headers={**officer, **key("case")},
        ),
        201,
    )
    assert created["replayed"] is False and created["case"]["status"] == "OPEN"
    return created["case"]  # type: ignore[no-any-return]


def assign(
    client: httpx.Client, officer: dict[str, str], case_id: str, surveyor_subject: str
) -> str:
    version = case_detail(client, officer, case_id)["case"]["version"]
    ok(
        client.post(
            f"/api/v1/resurvey-cases/{case_id}/surveys",
            json={
                "expectedCaseVersion": version,
                "assignedSurveyorSubject": surveyor_subject,
                "captureMethod": "GNSS_HANDHELD",
                "instructions": "Synthetic resurvey instructions.",
            },
            headers=officer,
        ),
        201,
    )
    surveys = case_detail(client, officer, case_id)["surveys"]
    return str(surveys[-1]["id"])


def capture_with_evidence(
    client: httpx.Client, surveyor: dict[str, str], survey_id: str, geometry: dict[str, Any]
) -> dict[str, Any]:
    """Sync points, record one evidence item with a PNG, then submit."""
    synced = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/sync",
            json={"expectedVersion": 1, "points": m6_flow.points(geometry)},
            headers={**surveyor, **key("sync")},
        )
    )
    lon, lat = geometry["coordinates"][0][0]
    # A file that is not PDF / JPEG / PNG by its bytes is refused before anything changes.
    html = client.post(
        f"/api/v1/surveys/{survey_id}/field-evidence",
        data={
            "expectedVersion": str(synced["version"]),
            "kind": "SITE_PHOTO",
            "description": "Synthetic.",
        },
        files={"file": ("page.png", b"<html>not an image</html>", "image/png")},
        headers={**surveyor, **key("evidence")},
    )
    assert html.status_code == 422 and code(html) == "unsupported_file_type", html.text
    recorded = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/field-evidence",
            data={
                "expectedVersion": str(synced["version"]),
                "kind": "BOUNDARY_MARKER",
                "description": "Synthetic concrete marker at the south-west corner.",
                "longitude": str(lon),
                "latitude": str(lat),
            },
            files={"file": ("marker.png", PNG, "image/png")},
            headers={**surveyor, **key("evidence")},
        ),
        201,
    )
    evidence = recorded["evidence"]
    assert evidence["hasFile"] is True and len(evidence["sha256"]) == 64
    submitted = ok(
        client.post(
            f"/api/v1/surveys/{survey_id}/submit",
            json={"expectedVersion": evidence["surveyCaptureVersion"]},
            headers={**surveyor, **key("submit")},
        )
    )
    return {"evidence": evidence, "submitted": submitted}


def decide(
    client: httpx.Client,
    officer: dict[str, str],
    case_id: str,
    survey_id: str,
    action: str,
    reason: str | None = None,
    *,
    reader: dict[str, str] | None = None,
) -> httpx.Response:
    """Post a registry decision as `officer`; versions are read as `reader` (default the
    same caller) so a caller without read access can still be shown to be refused."""
    detail = case_detail(client, reader or officer, case_id)
    survey = next(s for s in detail["surveys"] if s["id"] == survey_id)
    body: dict[str, Any] = {
        "expectedCaseVersion": detail["case"]["version"],
        "expectedSurveyVersion": survey["captureVersion"],
    }
    if reason is not None:
        body["reason"] = reason
    return client.post(
        f"/api/v1/resurvey-cases/{case_id}/surveys/{survey_id}/{action}",
        json=body,
        headers={**officer, **key(action)},
    )


def parcel_state(client: httpx.Client, officer: dict[str, str], parcel_id: str) -> tuple[Any, ...]:
    parcel = ok(client.get(f"/api/v1/parcels/{parcel_id}", headers=officer))
    workspace = ok(client.get(f"/api/v1/parcels/{parcel_id}/gis-workspace", headers=officer))
    return (
        parcel["status"],
        parcel["geometry"],
        workspace["liveGeometrySha256"],
        len(workspace["boundaryHistory"]),
    )


def accepted_case(client: httpx.Client, auth_header: AuthHeaderFactory) -> dict[str, Any]:
    officer = auth_header("land_officer")
    surveyor = auth_header("surveyor")
    parcel = registered_parcel(client, auth_header)
    case = open_case(client, officer, parcel["ref"])
    survey = assign(client, officer, case["id"], subject(client, surveyor))
    capture_with_evidence(client, surveyor, survey, inset(parcel["geometry"]))
    m6_flow.qa_approve(client, auth_header(m6_flow.QA_ROLE), survey)
    ok(decide(client, officer, case["id"], survey, "accept"))
    return {"parcel": parcel, "case": case, "survey": survey}


class TestResurveyLifecycle:
    def test_case_capture_qa_acceptance_and_proposal_review(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        officer = auth_header("land_officer")  # fatmata.officer: requester
        reviewer = auth_header("registrar_wau")  # a second WAU land officer
        surveyor = auth_header("surveyor")
        qa = auth_header(m6_flow.QA_ROLE)
        parcel = registered_parcel(client, auth_header)
        before = parcel_state(client, officer, parcel["id"])

        case = open_case(client, officer, parcel["ref"])
        assert case["caseRef"].startswith("RSC-") and case["districtCode"] == "WAU"
        again = client.post(
            "/api/v1/resurvey-cases",
            json={"parcelRef": parcel["ref"], "reason": "Synthetic: a second case."},
            headers={**officer, **key("case")},
        )
        assert again.status_code == 409 and code(again) == "resurvey_case_exists"

        survey = assign(client, officer, case["id"], subject(client, surveyor))
        captured = capture_with_evidence(client, surveyor, survey, inset(parcel["geometry"]))
        evidence_id = captured["evidence"]["id"]

        # The registry review cannot accept before QA approval.
        early = decide(client, officer, case["id"], survey, "accept")
        assert early.status_code == 409 and code(early) == "survey_qa_required"
        qa_view = ok(client.get(f"/api/v1/survey-qa/surveys/{survey}", headers=qa))
        assert qa_view["resurveyCaseRef"] == case["caseRef"]
        assert qa_view["resurveyCaseId"] == case["id"]
        assert evidence_id in {e["id"] for e in qa_view["fieldEvidence"]}
        m6_flow.qa_approve(client, qa, survey)

        accepted = ok(decide(client, officer, case["id"], survey, "accept"))
        assert accepted["case"]["status"] == "SURVEY_ACCEPTED"
        assert accepted["review"]["decision"] == "ACCEPTED"
        detail = case_detail(client, officer, case["id"])
        assert detail["surveys"][-1]["qaBasis"] == "QA_APPROVED"
        assert {e["eventType"] for e in detail["events"]} >= {
            "CREATED",
            "SURVEY_ASSIGNED",
            "SURVEY_REVIEWED",
            "SURVEY_ACCEPTED",
        }
        assert "CREATE_PROPOSAL" in detail["allowedActions"]
        assert parcel_state(client, officer, parcel["id"]) == before

        created = ok(
            client.post(
                f"/api/v1/resurvey-cases/{case['id']}/boundary-proposals",
                json={"reason": "Synthetic: the observed boundary is smaller."},
                headers={**officer, **key("proposal")},
            ),
            201,
        )["proposal"]
        assert created["status"] == "REQUESTED" and created["applied"] is False
        assert "not applied" in created["label"]
        assert created["registeredBoundaryUnchanged"] is True
        assert created["currentGeometrySha256"] == created["liveGeometrySha256"] == before[2]
        assert created["proposedGeometrySha256"] != created["currentGeometrySha256"]
        assert not any("APPROVE" in a or "APPLY" in a for a in created["allowedActions"])
        proposal = created["id"]
        path = f"/api/v1/boundary-corrections/{proposal}"

        # Requester cannot review their own proposal.
        own = client.post(f"{path}/start-review", json={"expectedVersion": 1}, headers=officer)
        assert own.status_code == 403, own.text
        started = ok(
            client.post(f"{path}/start-review", json={"expectedVersion": 1}, headers=reviewer)
        )
        assert started["status"] == "UNDER_REVIEW"
        noted = ok(
            client.post(f"{path}/notes", json={"note": "Synthetic review note."}, headers=reviewer)
        )
        assert "REVIEW_NOTE" in {e["eventType"] for e in noted["events"]}
        no_reason = client.post(
            f"{path}/reject", json={"expectedVersion": noted["version"]}, headers=reviewer
        )
        assert no_reason.status_code == 422, no_reason.text
        rejected = ok(
            client.post(
                f"{path}/reject",
                json={"expectedVersion": noted["version"], "reason": "Synthetic: insufficient."},
                headers=reviewer,
            )
        )
        assert rejected["status"] == "REJECTED" and rejected["applied"] is False
        final = client.post(
            f"{path}/withdraw",
            json={"expectedVersion": rejected["version"], "reason": "late"},
            headers=officer,
        )
        assert final.status_code == 409, final.text

        # No route applies a proposal.
        for suffix in ("apply", "approve"):
            assert client.post(f"{path}/{suffix}", json={}, headers=reviewer).status_code in (
                404,
                405,
            )
        assert parcel_state(client, officer, parcel["id"]) == before

        history = ok(client.get(f"/api/v1/parcels/{parcel['id']}/status-history", headers=officer))
        assert [i["toStatus"] for i in history["items"]][-1] == "REGISTERED"

        workspace = ok(client.get(f"/api/v1/parcels/{parcel['id']}/gis-workspace", headers=officer))
        assert proposal in {p["id"] for p in workspace["proposals"]}
        assert workspace["disputedOverlay"]["available"] is False
        restricted = workspace["restrictedOverlay"]
        assert restricted is not None and restricted["enforced"] is False
        assert "not enforced" in restricted["label"]
        assert workspace["exportAllowed"] is False

        closed = ok(
            client.post(
                f"/api/v1/resurvey-cases/{case['id']}/close",
                json={
                    "expectedVersion": case_detail(client, officer, case["id"])["case"]["version"],
                    "reason": "Synthetic: proposal rejected.",
                },
                headers=officer,
            )
        )
        assert closed["status"] == "CLOSED"
        assert parcel_state(client, officer, parcel["id"]) == before

    def test_requester_can_withdraw_an_open_proposal(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        officer = auth_header("land_officer")
        scenario = accepted_case(client, auth_header)
        created = ok(
            client.post(
                f"/api/v1/resurvey-cases/{scenario['case']['id']}/boundary-proposals",
                json={"reason": "Synthetic proposal."},
                headers={**officer, **key("proposal")},
            ),
            201,
        )["proposal"]
        path = f"/api/v1/boundary-corrections/{created['id']}"
        withdrawn = ok(
            client.post(
                f"{path}/withdraw",
                json={"expectedVersion": 1, "reason": "Synthetic: raised in error."},
                headers=officer,
            )
        )
        assert withdrawn["status"] == "WITHDRAWN"
        events = [e["eventType"] for e in withdrawn["events"]]
        assert events == ["REQUESTED", "WITHDRAWN"]


class TestRefusals:
    def test_jurisdiction_roles_and_public(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        scenario = accepted_case(client, auth_header)
        case_id = scenario["case"]["id"]
        parcel_id = scenario["parcel"]["id"]
        war = auth_header("officer_war")
        for response in (
            client.get(f"/api/v1/resurvey-cases/{case_id}", headers=war),
            client.post(
                f"/api/v1/resurvey-cases/{case_id}/boundary-proposals",
                json={"reason": "x"},
                headers={**war, **key("p")},
            ),
            client.get(f"/api/v1/parcels/{parcel_id}/gis-workspace", headers=war),
        ):
            assert response.status_code == 403, response.text
            assert code(response) == "outside_jurisdiction"
        listed = ok(client.get("/api/v1/resurvey-cases?pageSize=100", headers=war))["items"]
        assert case_id not in {c["id"] for c in listed}
        refused_create = client.post(
            "/api/v1/resurvey-cases",
            json={"parcelRef": scenario["parcel"]["ref"], "reason": "x"},
            headers={**war, **key("c")},
        )
        assert refused_create.status_code == 404, refused_create.text

        for role in ("citizen", "surveyor", "no_roles"):
            header = auth_header(role)
            assert client.get("/api/v1/resurvey-cases", headers=header).status_code == 403, role
            assert client.get("/api/v1/boundary-corrections", headers=header).status_code == 403, (
                role
            )
        assert client.get("/api/v1/resurvey-cases").status_code == 401
        assert client.get(f"/api/v1/parcels/{parcel_id}/gis-workspace").status_code == 401
        assert client.get(f"/api/v1/parcels/{parcel_id}/gis-export").status_code == 401

    def test_export_needs_the_grant(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        parcel = registered_parcel(client, auth_header)
        refused = client.get(
            f"/api/v1/parcels/{parcel['id']}/gis-export", headers=auth_header("land_officer")
        )
        assert refused.status_code == 403, refused.text
        exported = ok(
            client.get(
                f"/api/v1/parcels/{parcel['id']}/gis-export", headers=auth_header("registrar_wau")
            )
        )
        assert exported["type"] == "FeatureCollection"
        layers = {f["properties"]["layer"] for f in exported["features"]}
        assert {"AUTHORITATIVE_PARCEL", "BOUNDARY_HISTORY"} <= layers
        text = str(exported)
        assert "ownerName" not in text and "applicantName" not in text

    def test_surveyor_cannot_decide_own_resurvey_and_reason_rules(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        officer = auth_header("land_officer")
        surveyor = auth_header("surveyor")
        parcel = registered_parcel(client, auth_header)
        case = open_case(client, officer, parcel["ref"])
        # The capturing surveyor holds no registry-review permission on their resurvey.
        survey = assign(client, officer, case["id"], subject(client, surveyor))
        capture_with_evidence(client, surveyor, survey, inset(parcel["geometry"]))
        refused = decide(client, surveyor, case["id"], survey, "reject", "x", reader=officer)
        assert refused.status_code == 403, refused.text
        assert code(refused) == "forbidden"
        missing = decide(client, officer, case["id"], survey, "reject", " ")
        assert missing.status_code == 422, missing.text
        rejected = ok(decide(client, officer, case["id"], survey, "reject", "Synthetic reject."))
        assert rejected["review"]["decision"] == "REJECTED"
        assert rejected["case"]["status"] == "OPEN"
        # A rejected case survey cannot be proposed from.
        proposal = client.post(
            f"/api/v1/resurvey-cases/{case['id']}/boundary-proposals",
            json={"reason": "x"},
            headers={**officer, **key("p")},
        )
        assert proposal.status_code == 409, proposal.text


class TestLegacyRoute:
    def test_legacy_route_refuses_a_survey_with_a_qa_basis(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        qa = auth_header(m6_flow.QA_ROLE)
        officer = auth_header("land_officer")
        case = m6_flow.case_with_submitted_survey(client, auth_header)
        survey = case["survey"]["id"]
        assert m6_flow.accept(client, officer, survey).status_code == 200
        version = ok(client.get(f"/api/v1/survey-qa/surveys/{survey}", headers=qa))[
            "captureVersion"
        ]
        refused = client.post(
            f"/api/v1/survey-qa/surveys/{survey}/legacy-review",
            json={"expectedSurveyVersion": version, "decision": "APPROVED"},
            headers={**qa, **key("legacy")},
        )
        assert refused.status_code == 409 and code(refused) == "legacy_qa_not_required"
        listed = ok(client.get("/api/v1/survey-qa/legacy-exceptions?pageSize=100", headers=qa))
        assert survey not in {i["surveyId"] for i in listed["items"]}
        for role in ("land_officer", "citizen"):
            assert (
                client.get(
                    "/api/v1/survey-qa/legacy-exceptions", headers=auth_header(role)
                ).status_code
                == 403
            ), role
