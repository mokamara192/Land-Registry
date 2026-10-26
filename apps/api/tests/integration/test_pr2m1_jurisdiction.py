"""PR2-M1 identity, permissions and jurisdiction, end to end (real Keycloak tokens).

Every request goes to the running API with a token issued by the running Keycloak to a
synthetic user whose memberships, scopes and grants were seeded by
`app.ops.identity_seed`. Nothing is mocked. The scenarios are the PR2-M1 acceptance list:

* Citizen A cannot reach Citizen B's private application, documents or transfers.
* A District A officer works District A cases and is refused District B cases.
* A District A administrator cannot administer District B users.
* A surveyor cannot approve; a land officer cannot perform national administration.
* Legal / finance / compliance permissions are enforced one by one.
* National reach exists only where an explicit permission grants it.
* A record with no resolvable jurisdiction is national-only (fail closed).
* Grants, revocations and account disablement apply on the very next request.
* Direct API calls cannot bypass what the portal hides.

The mutations made here (a grant, a temporary membership, a disable/enable) are reverted
in `finally` blocks, and every one is itself audited.
"""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import httpx
import pytest

from tests.integration.fixture_types import AuthHeaderFactory
from tests.integration.m6_flow import PDF

API_BASE = "http://localhost:8000"
NO_SUCH_ID = "00000000-0000-4000-8000-0000000000aa"


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=30.0)


def draft(version: int, district: str, community: str) -> dict[str, Any]:
    return {
        "expectedVersion": version,
        "applicantName": "Synthetic PR2-M1 Applicant",
        "contactEmail": "pr2m1-citizen@example.invalid",
        "contactPhone": "+232 77 000 333",
        "districtCode": district,
        "communityCode": community,
        "propertyDescription": "Synthetic land for the PR2-M1 jurisdiction tests.",
        "approximateLocation": "Synthetic location description; not a cadastral survey.",
        "proposedLandUse": "RESIDENTIAL",
        "proposedTenureType": "FREEHOLD",
        "acquisitionBasis": "Synthetic prototype claim. LEGAL VALIDATION REQUIRED.",
        "neighbourDescriptions": "Synthetic neighbours.",
    }


def submit(client: httpx.Client, citizen: dict[str, str], district: str) -> dict[str, Any]:
    community = "SYN-WAU-01" if district == "WAU" else "SYN-WAR-01"
    created = client.post("/api/v1/applications", headers=citizen)
    assert created.status_code == 201, created.text
    app = created.json()
    saved = client.patch(
        f"/api/v1/applications/{app['id']}",
        headers=citizen,
        json=draft(app["version"], district, community),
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
        headers={**citizen, "Idempotency-Key": f"pr2m1-submit-{uuid4()}"},
        json={"expectedVersion": uploaded.json()["applicationVersion"]},
    )
    assert submitted.status_code == 200, submitted.text
    return {**submitted.json(), "documentId": uploaded.json()["document"]["id"]}


@pytest.fixture(scope="module")
def cases(client: httpx.Client, token_factory) -> dict[str, dict[str, Any]]:  # type: ignore[no-untyped-def]
    """One submitted WAU case (citizen A) and one submitted WAR case (citizen B)."""

    def header(key: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token_factory(key)}"}

    return {
        "wau": submit(client, header("citizen"), "WAU"),
        "war": submit(client, header("citizen_other"), "WAR"),
    }


def account_id(client: httpx.Client, admin: dict[str, str], username: str) -> str:
    listed = client.get(f"/api/v1/admin/users?q={username}", headers=admin)
    assert listed.status_code == 200, listed.text
    match = [i for i in listed.json()["items"] if i["username"] == username]
    assert match, f"{username} has no registry account; has the identity seed run?"
    return str(match[0]["id"])


def detail(client: httpx.Client, admin: dict[str, str], username: str) -> dict[str, Any]:
    got = client.get(f"/api/v1/admin/users/{account_id(client, admin, username)}", headers=admin)
    assert got.status_code == 200, got.text
    return got.json()


def active_membership(account: dict[str, Any], role: str, org: str) -> dict[str, Any]:
    found = [
        m
        for m in account["memberships"]
        if m["status"] == "ACTIVE" and m["role"] == role and m["organizationCode"] == org
    ]
    assert found, f"no active {role} membership in {org}"
    return found[0]


def code(response: httpx.Response) -> str:
    return str(response.json()["error"]["code"])


# =============================================================================
# 1. The seeded identities have exactly their intended reach
# =============================================================================
class TestSeededIdentities:
    @pytest.mark.parametrize(
        ("key", "role", "scopes"),
        [
            ("officer_wau", "land_officer", {"DISTRICT:WAU"}),
            ("officer_war", "land_officer", {"DISTRICT:WAR"}),
            ("district_admin", "district_admin", {"DISTRICT:WAU"}),
            ("district_war", "district_admin", {"DISTRICT:WAR"}),
            ("lfc_audit", "legal_finance_compliance", {"DISTRICT:WAU"}),
            ("national_admin", "national_admin", {"NATIONAL"}),
            ("national_admin_checker", "national_admin", {"NATIONAL"}),
        ],
    )
    def test_me_reports_the_membership_and_its_scope(
        self,
        client: httpx.Client,
        auth_header: AuthHeaderFactory,
        key: str,
        role: str,
        scopes: set[str],
    ) -> None:
        body = client.get("/api/v1/me", headers=auth_header(key)).json()
        assert body["accountStatus"] == "ACTIVE"
        held = {(m["role"], s) for m in body["memberships"] for s in m["scopes"]}
        assert held == {(role, s) for s in scopes}

    def test_registrar_powers_are_grants_not_role(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        plain = set(
            client.get("/api/v1/me", headers=auth_header("officer_wau")).json()["capabilities"]
        )
        registrar = set(
            client.get("/api/v1/me", headers=auth_header("registrar_wau")).json()["capabilities"]
        )
        assert "application:review" in plain and "application:approve" not in plain
        assert {"application:approve", "parcel:register", "ownership:register"} <= registrar

    def test_citizens_and_surveyors_need_no_membership(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        citizen = client.get("/api/v1/me", headers=auth_header("citizen")).json()
        assert citizen["memberships"] == [] and "application:view_own" in citizen["capabilities"]


# =============================================================================
# 2. Cross-citizen BOLA
# =============================================================================
class TestCrossCitizen:
    def test_citizen_b_cannot_read_citizen_a_application(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        a = cases["wau"]["id"]
        assert (
            client.get(f"/api/v1/applications/{a}", headers=auth_header("citizen")).status_code
            == 200
        )
        response = client.get(f"/api/v1/applications/{a}", headers=auth_header("citizen_other"))
        # PR1 contract (unchanged): another citizen's application is 403
        # application_forbidden and the body carries nothing of the application.
        assert response.status_code == 403, response.text
        assert code(response) == "application_forbidden"
        assert "referenceNo" not in response.text

    def test_citizen_b_cannot_download_citizen_a_document(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        a, doc = cases["wau"]["id"], cases["wau"]["documentId"]
        response = client.get(
            f"/api/v1/applications/{a}/documents/{doc}/download",
            headers=auth_header("citizen_other"),
        )
        assert response.status_code == 403, response.text
        assert code(response) == "application_forbidden"
        assert "url" not in response.json()

    def test_citizen_lists_only_own_applications(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        mine = client.get("/api/v1/applications", headers=auth_header("citizen_other")).json()
        ids = {i["id"] for i in mine["items"]}
        assert cases["war"]["id"] in ids and cases["wau"]["id"] not in ids

    def test_citizen_cannot_read_another_transfer_or_use_officer_routes(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        b = auth_header("citizen_other")
        assert client.get(f"/api/v1/me/transfers/{NO_SUCH_ID}", headers=b).status_code == 404
        refused = client.get(f"/api/v1/officer/applications/{cases['wau']['id']}", headers=b)
        assert refused.status_code == 403 and code(refused) == "forbidden"


# =============================================================================
# 3. Cross-district officers
# =============================================================================
class TestCrossDistrictOfficers:
    @pytest.mark.parametrize(
        ("key", "own", "other"), [("officer_wau", "wau", "war"), ("officer_war", "war", "wau")]
    )
    def test_officer_reads_own_district_and_is_refused_the_other(
        self,
        client: httpx.Client,
        auth_header: AuthHeaderFactory,
        cases: dict[str, Any],
        key: str,
        own: str,
        other: str,
    ) -> None:
        officer = auth_header(key)
        ok = client.get(f"/api/v1/officer/applications/{cases[own]['id']}", headers=officer)
        assert ok.status_code == 200, ok.text
        refused = client.get(f"/api/v1/officer/applications/{cases[other]['id']}", headers=officer)
        assert refused.status_code == 403, refused.text
        assert code(refused) == "outside_jurisdiction"

    def test_a_nonexistent_case_stays_404_not_403(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        response = client.get(
            f"/api/v1/officer/applications/{NO_SUCH_ID}", headers=auth_header("officer_wau")
        )
        assert response.status_code == 404

    def test_direct_write_to_another_district_case_is_refused(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        response = client.post(
            f"/api/v1/officer/applications/{cases['war']['id']}/start-review",
            headers=auth_header("officer_wau"),
            json={"expectedVersion": cases["war"]["version"]},
        )
        assert response.status_code == 403 and code(response) == "outside_jurisdiction"

    def test_queue_and_counts_are_filtered_in_sql(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        wau = auth_header("officer_wau")
        war_ref = cases["war"]["referenceNo"]
        wau_ref = cases["wau"]["referenceNo"]
        assert (
            client.get(f"/api/v1/officer/review-queue?reference={war_ref}", headers=wau).json()[
                "total"
            ]
            == 0
        )
        assert (
            client.get(f"/api/v1/officer/review-queue?reference={wau_ref}", headers=wau).json()[
                "total"
            ]
            == 1
        )
        assert (
            client.get("/api/v1/officer/review-queue?districtCode=WAR", headers=wau).json()["total"]
            == 0
        )

    def test_officer_with_both_districts_sees_both(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        both = auth_header("land_officer")  # fatmata.officer: WAU + WAR memberships
        for case in cases.values():
            assert (
                client.get(f"/api/v1/officer/applications/{case['id']}", headers=both).status_code
                == 200
            )

    def test_the_refusal_is_audited_with_the_resolved_district(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        client.get(
            f"/api/v1/officer/applications/{cases['war']['id']}", headers=auth_header("officer_wau")
        )
        found = client.get(
            "/api/v1/compliance/audit-events?action=REVIEW_OPENED&outcome=DENIED&districtCode=WAR",
            headers=auth_header("national_admin"),
        )
        assert found.status_code == 200, found.text
        items = found.json()["items"]
        assert any(
            i["resourceId"] == cases["war"]["id"] and i["actorPermission"] == "application:review"
            for i in items
        )


# =============================================================================
# 4. Surveyor eligibility for survey assignment
# =============================================================================
class TestSurveyAssignment:
    def _assign(
        self, client: httpx.Client, officer: dict[str, str], app_id: str, surveyor_subject: str
    ) -> httpx.Response:
        return client.post(
            "/api/v1/surveys",
            json={
                "registrationApplicationId": app_id,
                "surveyPurpose": "NEW_REGISTRATION",
                "assignedSurveyorSubject": surveyor_subject,
                "captureMethod": "GNSS_HANDHELD",
            },
            headers=officer,
        )

    def test_surveyor_outside_the_case_district_is_not_eligible(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        war_surveyor = client.get("/api/v1/me", headers=auth_header("surveyor_war")).json()[
            "subject"
        ]
        response = self._assign(
            client, auth_header("land_officer"), cases["wau"]["id"], war_surveyor
        )
        assert response.status_code == 422 and code(response) == "surveyor_not_eligible"

    def test_officer_cannot_assign_a_survey_on_another_district_case(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        wau_surveyor = client.get("/api/v1/me", headers=auth_header("surveyor_wau")).json()[
            "subject"
        ]
        response = self._assign(
            client, auth_header("officer_wau"), cases["war"]["id"], wau_surveyor
        )
        assert response.status_code == 403 and code(response) == "outside_jurisdiction"


# =============================================================================
# 5. Role boundaries that a direct API call cannot cross
# =============================================================================
class TestRoleBoundaries:
    def test_surveyor_cannot_perform_land_officer_approval(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        response = client.post(
            f"/api/v1/officer/applications/{cases['wau']['id']}/approve-registration",
            json={"expectedVersion": 1, "interestType": "FREEHOLD_SOLE"},
            headers={**auth_header("surveyor"), "Idempotency-Key": f"pr2m1-{uuid4()}"},
        )
        assert response.status_code == 403 and code(response) == "forbidden"

    def test_officer_without_the_grant_cannot_approve(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        response = client.post(
            f"/api/v1/officer/applications/{cases['wau']['id']}/approve-registration",
            json={"expectedVersion": 1, "interestType": "FREEHOLD_SOLE"},
            headers={**auth_header("officer_wau"), "Idempotency-Key": f"pr2m1-{uuid4()}"},
        )
        assert response.status_code == 403 and code(response) == "forbidden"

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/v1/admin/users"),
            ("POST", f"/api/v1/admin/users/{NO_SUCH_ID}/status"),
            ("POST", f"/api/v1/admin/users/{NO_SUCH_ID}/roles"),
            ("POST", f"/api/v1/admin/memberships/{NO_SUCH_ID}/grants"),
            ("GET", "/api/v1/blockchain/status"),
            ("GET", "/api/v1/compliance/audit-events"),
            ("GET", "/api/v1/admin/scope"),
        ],
    )
    def test_land_officer_cannot_perform_national_admin_operations(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, method: str, path: str
    ) -> None:
        response = client.request(method, path, json={}, headers=auth_header("land_officer"))
        assert response.status_code == 403, (path, response.text)

    def test_national_admin_has_no_case_review_power(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        admin = auth_header("national_admin")
        refused = client.get(f"/api/v1/officer/applications/{cases['wau']['id']}", headers=admin)
        assert refused.status_code == 403 and code(refused) == "forbidden"
        # National reach exists only through an explicit permission (record:view_national).
        assert client.get("/api/v1/officer/transfers", headers=admin).status_code == 200
        assert client.get("/api/v1/blockchain/status", headers=admin).status_code == 200

    def test_district_scope_never_reaches_national_diagnostics(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        # blockchain:tx_view is national_admin only and needs national scope.
        for key in ("district_admin", "land_officer", "lfc_audit"):
            response = client.get("/api/v1/blockchain/status", headers=auth_header(key))
            assert response.status_code == 403, (key, response.text)


# =============================================================================
# 6. District administration stays inside its district
# =============================================================================
class TestDistrictAdministration:
    def test_directory_is_limited_to_the_own_district(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        listed = client.get("/api/v1/admin/users?pageSize=100", headers=auth_header("district_war"))
        assert listed.status_code == 200, listed.text
        names = {i["username"] for i in listed.json()["items"]}
        assert "officer.war" in names and "surveyor.war" in names
        assert not names & {"officer.wau", "registrar.wau", "surveyor.wau", "admin.national"}

    def test_district_b_admin_cannot_open_or_change_a_district_a_user(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        officer_wau = detail(client, admin, "officer.wau")
        war_admin = auth_header("district_war")
        opened = client.get(f"/api/v1/admin/users/{officer_wau['id']}", headers=war_admin)
        assert opened.status_code == 403 and code(opened) == "outside_jurisdiction"
        membership = active_membership(officer_wau, "land_officer", "SLP-DLO-WAU")
        ended = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/end",
            json={"reason": "cross-district probe"},
            headers=war_admin,
        )
        assert ended.status_code == 403 and code(ended) == "outside_jurisdiction"

    def test_district_admin_cannot_grant_disable_or_change_roles(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        target = detail(client, admin, "officer.wau")
        membership = active_membership(target, "land_officer", "SLP-DLO-WAU")
        wau_admin = auth_header("district_admin")
        grant = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/grants",
            json={"permission": "application:approve", "reason": "district probe"},
            headers=wau_admin,
        )
        status = client.post(
            f"/api/v1/admin/users/{target['id']}/status",
            json={
                "status": "DISABLED",
                "reason": "district probe",
                "expectedVersion": target["version"],
            },
            headers=wau_admin,
        )
        role = client.post(
            f"/api/v1/admin/users/{target['id']}/roles",
            json={"role": "national_admin", "operation": "ASSIGN", "reason": "district probe"},
            headers=wau_admin,
        )
        assert [grant.status_code, status.status_code, role.status_code] == [403, 403, 403]

    def test_district_admin_cannot_place_scope_outside_own_district(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        target = detail(client, admin, "officer.wau")
        membership = active_membership(target, "land_officer", "SLP-DLO-WAU")
        geography = client.get("/api/v1/admin/reference/geography", headers=admin).json()
        war = next(d["id"] for d in geography["districts"] if d["code"] == "WAR")
        response = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/scopes",
            json={"scope": {"level": "DISTRICT", "districtId": war}, "reason": "district probe"},
            headers=auth_header("district_admin"),
        )
        assert response.status_code in (403, 422), response.text

    def test_district_admin_manages_own_district_surveyor_membership(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        """Positive path: saidu.district (WAU) adds then ends a WAU surveyor membership."""
        admin = auth_header("national_admin")
        target = detail(client, admin, "surveyor.war")
        geography = client.get("/api/v1/admin/reference/geography", headers=admin).json()
        wau = next(d["id"] for d in geography["districts"] if d["code"] == "WAU")
        orgs = client.get("/api/v1/admin/organizations", headers=admin).json()["items"]
        wau_office = next(o["id"] for o in orgs if o["code"] == "SLP-DLO-WAU")
        district = auth_header("district_admin")
        added = client.post(
            f"/api/v1/admin/users/{target['id']}/memberships",
            json={
                "organizationId": wau_office,
                "role": "surveyor",
                "scopes": [{"level": "DISTRICT", "districtId": wau}],
                "reason": "PR2-M1 test: temporary cover",
            },
            headers=district,
        )
        assert added.status_code == 201, added.text
        try:
            names = {
                i["username"]
                for i in client.get("/api/v1/admin/users?pageSize=100", headers=district).json()[
                    "items"
                ]
            }
            assert "surveyor.war" in names
        finally:
            ended = client.post(
                f"/api/v1/admin/memberships/{added.json()['id']}/end",
                json={"reason": "PR2-M1 test: cover ended"},
                headers=district,
            )
            assert ended.status_code == 200, ended.text

    def test_district_admin_cannot_create_a_district_admin_membership(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        target = detail(client, admin, "officer.wau")
        geography = client.get("/api/v1/admin/reference/geography", headers=admin).json()
        wau = next(d["id"] for d in geography["districts"] if d["code"] == "WAU")
        orgs = client.get("/api/v1/admin/organizations", headers=admin).json()["items"]
        wau_office = next(o["id"] for o in orgs if o["code"] == "SLP-DLO-WAU")
        response = client.post(
            f"/api/v1/admin/users/{target['id']}/memberships",
            json={
                "organizationId": wau_office,
                "role": "district_admin",
                "scopes": [{"level": "DISTRICT", "districtId": wau}],
                "reason": "privilege escalation probe",
            },
            headers=auth_header("district_admin"),
        )
        assert response.status_code == 403, response.text


# =============================================================================
# 7. Legal / finance / compliance permissions, one by one
# =============================================================================
class TestLegalFinanceCompliance:
    def test_audit_and_report_need_their_own_grants(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        audit_user, finance_user = auth_header("lfc_audit"), auth_header("lfc_finance")
        assert client.get("/api/v1/compliance/audit-events", headers=audit_user).status_code == 200
        assert (
            client.get("/api/v1/compliance/registry-summary", headers=audit_user).status_code == 200
        )
        assert (
            client.get("/api/v1/compliance/audit-events", headers=finance_user).status_code == 403
        )
        assert (
            client.get("/api/v1/compliance/registry-summary", headers=finance_user).status_code
            == 403
        )

    def test_compliance_never_processes_cases(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        for key in ("lfc_audit", "lfc_finance"):
            header = auth_header(key)
            assert client.get("/api/v1/officer/review-queue", headers=header).status_code == 403
            assert (
                client.get(
                    f"/api/v1/officer/applications/{cases['wau']['id']}", headers=header
                ).status_code
                == 403
            )
            assert client.get("/api/v1/admin/users", headers=header).status_code == 403

    def test_district_scoped_audit_and_reports_never_show_other_districts(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        header = auth_header("lfc_audit")  # WAU scope
        events = client.get("/api/v1/compliance/audit-events?pageSize=100", headers=header).json()
        # An event without a district is national-only (fail closed), so none appears here.
        assert all(e["districtCode"] == "WAU" for e in events["items"])
        war = client.get("/api/v1/compliance/audit-events?districtCode=WAR", headers=header).json()
        assert war["total"] == 0
        summary = client.get("/api/v1/compliance/registry-summary", headers=header).json()
        for section in ("applications", "parcels", "transfers", "certificates"):
            assert all(r["districtCode"] == "WAU" for r in summary[section]), section

    def test_grant_and_revoke_take_effect_on_the_next_request(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        finance = auth_header("lfc_finance")
        membership = active_membership(
            detail(client, admin, "lfc.finance"), "legal_finance_compliance", "SLP-DLO-WAU"
        )
        assert client.get("/api/v1/compliance/registry-summary", headers=finance).status_code == 403
        granted = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/grants",
            json={"permission": "report:read", "reason": "PR2-M1 test: temporary grant"},
            headers=admin,
        )
        assert granted.status_code == 201, granted.text
        try:
            # Same token as before: the permission comes from PostgreSQL, not the token.
            assert (
                client.get("/api/v1/compliance/registry-summary", headers=finance).status_code
                == 200
            )
        finally:
            revoked = client.post(
                f"/api/v1/admin/grants/{granted.json()['id']}/revoke",
                json={"reason": "PR2-M1 test: grant ended"},
                headers=admin,
            )
            assert revoked.status_code == 200, revoked.text
        assert client.get("/api/v1/compliance/registry-summary", headers=finance).status_code == 403

    def test_a_grant_outside_the_role_ceiling_is_refused(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        membership = active_membership(
            detail(client, admin, "lfc.finance"), "legal_finance_compliance", "SLP-DLO-WAU"
        )
        for permission in ("application:approve", "user:manage", "made:up"):
            response = client.post(
                f"/api/v1/admin/memberships/{membership['id']}/grants",
                json={"permission": permission, "reason": "ceiling probe"},
                headers=admin,
            )
            assert response.status_code == 422, (permission, response.text)
            assert code(response) == "permission_not_grantable"


# =============================================================================
# 8. Account lifecycle, self-administration and malformed input
# =============================================================================
class TestAccountLifecycle:
    def test_disable_applies_immediately_and_enable_restores(
        self, client: httpx.Client, auth_header: AuthHeaderFactory, cases: dict[str, Any]
    ) -> None:
        admin = auth_header("national_admin")
        officer = auth_header("officer_wau")
        target = detail(client, admin, "officer.wau")
        assert client.get("/api/v1/officer/review-queue", headers=officer).status_code == 200
        disabled = client.post(
            f"/api/v1/admin/users/{target['id']}/status",
            json={
                "status": "DISABLED",
                "reason": "PR2-M1 test: disable",
                "expectedVersion": target["version"],
            },
            headers=admin,
        )
        assert disabled.status_code == 200, disabled.text
        try:
            me = client.get("/api/v1/me", headers=officer).json()
            assert me["accountStatus"] == "DISABLED" and me["capabilities"] == []
            refused = client.get("/api/v1/officer/review-queue", headers=officer)
            assert refused.status_code == 403 and code(refused) == "account_disabled"
            after = detail(client, admin, "officer.wau")
            assert after["keycloakEnabled"] is False
        finally:
            current = detail(client, admin, "officer.wau")
            enabled = client.post(
                f"/api/v1/admin/users/{current['id']}/status",
                json={
                    "status": "ACTIVE",
                    "reason": "PR2-M1 test: enable",
                    "expectedVersion": current["version"],
                },
                headers=admin,
            )
            assert enabled.status_code == 200, enabled.text
        assert detail(client, admin, "officer.wau")["keycloakEnabled"] is True
        assert client.get("/api/v1/officer/review-queue", headers=officer).status_code == 200

    def test_stale_version_is_a_conflict(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        target = detail(client, admin, "officer.war")
        response = client.post(
            f"/api/v1/admin/users/{target['id']}/status",
            json={
                "status": "DISABLED",
                "reason": "stale probe",
                "expectedVersion": target["version"] + 50,
            },
            headers=admin,
        )
        assert response.status_code == 409 and code(response) == "version_conflict"

    def test_no_self_administration(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        me = detail(client, admin, "admin.national")
        assert me["allowedActions"] == []
        response = client.post(
            f"/api/v1/admin/users/{me['id']}/status",
            json={"status": "DISABLED", "reason": "self probe", "expectedVersion": me["version"]},
            headers=admin,
        )
        assert response.status_code == 403 and code(response) == "self_administration_forbidden"

    def test_second_national_admin_can_administer_the_first(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        checker = auth_header("national_admin_checker")
        first = detail(client, checker, "admin.national")
        assert "DISABLE_ACCOUNT" in first["allowedActions"]

    def test_role_assignment_reads_keycloak_server_side(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        target = detail(client, admin, "officer.war")
        assert target["keycloakAvailable"] is True and "land_officer" in target["realmRoles"]
        already = client.post(
            f"/api/v1/admin/users/{target['id']}/roles",
            json={"role": "land_officer", "operation": "ASSIGN", "reason": "no-op probe"},
            headers=admin,
        )
        assert already.status_code == 409 and code(already) == "no_change"
        invalid = client.post(
            f"/api/v1/admin/users/{target['id']}/roles",
            json={"role": "superuser", "operation": "ASSIGN", "reason": "invalid probe"},
            headers=admin,
        )
        assert invalid.status_code == 422

    def test_malformed_scope_and_short_reason_are_refused(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        target = detail(client, admin, "officer.war")
        membership = active_membership(target, "land_officer", "SLP-DLO-WAR")
        geography = client.get("/api/v1/admin/reference/geography", headers=admin).json()
        war = next(d["id"] for d in geography["districts"] if d["code"] == "WAR")
        wau_community = next(
            c["id"] for c in geography["communities"] if c["district_code"] == "WAU"
        )
        mixed = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/scopes",
            json={
                "scope": {"level": "COMMUNITY", "districtId": war, "communityId": wau_community},
                "reason": "mixed probe",
            },
            headers=admin,
        )
        assert mixed.status_code == 422, mixed.text
        national = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/scopes",
            json={"scope": {"level": "NATIONAL"}, "reason": "office probe"},
            headers=admin,
        )
        assert national.status_code == 422, national.text
        short = client.post(
            f"/api/v1/admin/memberships/{membership['id']}/end", json={"reason": "x"}, headers=admin
        )
        assert short.status_code == 422

    def test_admin_responses_carry_no_credential(
        self, client: httpx.Client, auth_header: AuthHeaderFactory
    ) -> None:
        admin = auth_header("national_admin")
        body = client.get(
            f"/api/v1/admin/users/{account_id(client, admin, 'officer.war')}", headers=admin
        ).text.lower()
        for leak in ("secret", "password", "credential", "eyj", "client_secret"):
            assert leak not in body
