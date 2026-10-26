"""The PR1-M2 authorization matrix (exit criterion).

M2 is not satisfied by roles merely appearing inside JWTs. What matters is that
the API *acts* on them. Every role is driven through every protected area and
every capability boundary, with both positive and negative assertions, using
real Keycloak-issued tokens.

Two rules this suite enforces beyond "does it work":

  - 401 means "authenticate"; 403 means "authenticated, but not permitted".
    Collapsing them would leave a client unable to tell a session problem from
    a permissions problem.
  - A capability a role should not hold must be absent, not merely unused.
"""

from __future__ import annotations

import httpx
import pytest

API_BASE = "http://localhost:8000"

#: PR2-M1: six roles. `lfc_audit` is the legal_finance_compliance user (lfc.audit) with
#: its seeded grants; land_officer is fatmata.officer, which holds the registrar grants.
ROLE_KEYS = [
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "national_admin",
    "lfc_audit",
]
ALL_SUBJECTS = [*ROLE_KEYS, "no_roles"]

#: Protected areas and the roles permitted to enter them.
#: The route guards are the source of truth; this is the independent statement
#: of the same intent, so a guard changed by accident fails a test.
AREA_PERMISSIONS: dict[str, set[str]] = {
    "/api/v1/citizen/scope": {"citizen"},
    "/api/v1/surveyor/scope": {"surveyor"},
    "/api/v1/officer/scope": {"land_officer", "district_admin"},
    "/api/v1/admin/scope": {"national_admin"},
}

#: Capabilities each role MUST hold.
REQUIRED_CAPABILITIES: dict[str, set[str]] = {
    "citizen": {
        "application:create",
        "application:submit",
        "application:view_own",
        "document:upload_own",
        "parcel:view_own",
        "certificate:view_own",
        "transfer:request",
    },
    "surveyor": {
        "survey:view_assigned",
        "survey:capture",
        "survey:sync",
        "survey:submit",
    },
    "land_officer": {
        "application:review",
        "survey:assign",
        "survey:review",
        "application:approve",
        "application:reject",
        "parcel:register",
        "ownership:register",
        "certificate:issue",
        "transfer:review",
        "transfer:approve",
        # PR1-M7
        "blockchain:status_view",
        "blockchain:anchor_request",
        "blockchain:verify",
        # PR1-M8
        "certificate:view",
    },
    "district_admin": {
        "district:caseload_manage",
        "case:assign",
        "officer:activity_view",
        "district:map_view",
        "district:report_view",
        "audit:view_district",
        # PR1-M7: may see and verify, not request anchoring
        "blockchain:status_view",
        "blockchain:verify",
        # PR1-M8: may view certificates, not issue or revoke them
        "certificate:view",
        # PR2-M1: own-district surveyor / land officer memberships
        "user:view",
        "membership:manage",
        "organization:view",
    },
    "lfc_audit": {
        # PR2-M1 baseline plus the seeded modular grants of lfc.audit
        "certificate:verify",
        "organization:view",
        "audit:read",
        "report:read",
        "compliance:review",
    },
    "national_admin": {
        # PR2-M1 access administration
        "user:view",
        "membership:manage",
        "grant:manage",
        "organization:view",
        "user:manage",
        "role:manage",
        "district:manage",
        "reference_data:manage",
        "record:view_national",
        "blockchain:tx_view",
        "audit:view_national",
        "report:view_national",
        "blockchain:status_view",
        "blockchain:anchor_request",
        "blockchain:verify",
        # PR1-M8: revocation is an administrator control, separate from issuance
        "certificate:view",
        "certificate:revoke",
    },
}

#: Capabilities each role MUST NOT hold. These are the privilege boundaries.
FORBIDDEN_CAPABILITIES: dict[str, set[str]] = {
    "citizen": {
        # Citizens must never be able to decide their own application.
        "application:approve",
        "application:reject",
        "application:review",
        "parcel:register",
        "ownership:register",
        "certificate:issue",
        "transfer:approve",
        "transfer:review",
        "survey:assign",
        "survey:capture",
        "user:manage",
        "role:manage",
        "audit:view_national",
        # PR1-M7: citizens see a plain status label only, never ledger operations
        "blockchain:status_view",
        "blockchain:anchor_request",
        "blockchain:verify",
        "blockchain:tx_view",
        # PR1-M8: own certificates only, never the officer views or revocation
        "certificate:view",
        "certificate:revoke",
    },
    "surveyor": {
        # A surveyor may capture a survey but never approve one.
        "survey:review",
        "application:approve",
        "application:reject",
        "parcel:register",
        "certificate:issue",
        "transfer:approve",
        "transfer:review",
        "transfer:request",
        "user:manage",
        "role:manage",
        "audit:view_national",
        "blockchain:status_view",
        "blockchain:anchor_request",
        "blockchain:verify",
        "blockchain:tx_view",
        "certificate:view",
        "certificate:revoke",
        "certificate:view_own",
    },
    "land_officer": {
        # An officer processes cases; national administration is separate.
        "user:manage",
        "role:manage",
        "district:manage",
        "reference_data:manage",
        "audit:view_national",
        "report:view_national",
        "blockchain:tx_view",
        "survey:capture",
        # PR1-M8: the issuing officer cannot revoke (administrator-only control)
        "certificate:revoke",
        # PR2-M1: no access administration
        "user:view",
        "membership:manage",
        "grant:manage",
    },
    "district_admin": {
        # District administration stops short of national configuration.
        "user:manage",
        "role:manage",
        "district:manage",
        "reference_data:manage",
        "audit:view_national",
        "report:view_national",
        "blockchain:tx_view",
        "blockchain:anchor_request",
        # PR1-M8: read-only for certificates
        "certificate:issue",
        "certificate:revoke",
        # PR1-M9: may not review, approve or request ownership transfers
        "transfer:review",
        "transfer:approve",
        "transfer:request",
        # PR2-M1: no grants, no final approval
        "grant:manage",
        "application:approve",
        "parcel:register",
    },
    "lfc_audit": {
        # PR2-M1: legal/finance/compliance never processes or decides cases, and
        # holds only the modular permissions individually granted to it.
        "application:review",
        "application:approve",
        "parcel:register",
        "ownership:register",
        "survey:review",
        "survey:assign",
        "transfer:review",
        "transfer:approve",
        "certificate:issue",
        "certificate:revoke",
        "user:view",
        "user:manage",
        "role:manage",
        "membership:manage",
        "grant:manage",
        "record:view_national",
        # lfc.audit holds no finance grant (lfc.finance does)
        "fee:assess",
        "payment:verify",
        "receipt:manage",
    },
    "national_admin": {
        # A national administrator configures the system; they do not perform
        # field work or decide individual cases.
        "survey:capture",
        "survey:submit",
        "application:approve",
        "certificate:issue",
        # PR1-M9: views transfers nationally, never decides one
        "transfer:review",
        "transfer:approve",
    },
}


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        httpx.get(f"{API_BASE}/health", timeout=5.0).raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=20.0)


def capabilities_of(client: httpx.Client, headers: dict[str, str]) -> set[str]:
    response = client.get("/api/v1/me", headers=headers)
    assert response.status_code == 200, response.text
    return set(response.json()["capabilities"])


# =============================================================================
# 1. Capability matrix — positive
# =============================================================================
class TestCapabilitiesGranted:
    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_role_holds_all_of_its_required_capabilities(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        granted = capabilities_of(client, auth_header(role_key))
        missing = REQUIRED_CAPABILITIES[role_key] - granted
        assert not missing, f"{role_key} is missing capabilities: {sorted(missing)}"


# =============================================================================
# 2. Capability matrix — negative
# =============================================================================
class TestCapabilitiesDenied:
    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_role_holds_none_of_its_forbidden_capabilities(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        granted = capabilities_of(client, auth_header(role_key))
        leaked = FORBIDDEN_CAPABILITIES[role_key] & granted
        assert not leaked, f"{role_key} unexpectedly holds: {sorted(leaked)}"

    def test_no_role_user_holds_no_capability_at_all(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        assert capabilities_of(client, auth_header("no_roles")) == set()

    def test_roles_do_not_all_collapse_to_the_same_capability_set(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        """Guard against a bug that grants everyone everything, which would make
        every positive test above pass for the wrong reason."""
        sets = {
            role_key: frozenset(capabilities_of(client, auth_header(role_key)))
            for role_key in ROLE_KEYS
        }
        assert len(set(sets.values())) == len(ROLE_KEYS), (
            "two or more roles have identical capabilities, which suggests the "
            "role-to-capability mapping is not being applied"
        )


# =============================================================================
# 3. Area access matrix
# =============================================================================
class TestAreaAccessMatrix:
    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    @pytest.mark.parametrize("role_key", ALL_SUBJECTS)
    def test_every_role_against_every_area(
        self, client: httpx.Client, auth_header, path: str, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        permitted = AREA_PERMISSIONS[path]
        response = client.get(path, headers=auth_header(role_key))

        if role_key in permitted:
            assert response.status_code == 200, (
                f"{role_key} should be admitted to {path}: {response.text}"
            )
            assert response.json()["granted"] is True
        else:
            assert response.status_code == 403, (
                f"{role_key} should be refused {path}, got {response.status_code}"
            )
            assert response.json()["error"]["code"] == "forbidden"


# =============================================================================
# 4. Public surface
# =============================================================================
class TestPublicSurface:
    @pytest.mark.parametrize(
        "path",
        ["/health", "/health/ready", "/api/v1/prototype-info", "/api/v1/auth/config"],
    )
    def test_public_endpoints_need_no_token(self, client: httpx.Client, path: str) -> None:
        # /health/ready answers 503 when a dependency is down; both are "open".
        assert client.get(path).status_code in (200, 503)

    @pytest.mark.parametrize(
        "path",
        [
            "/api/v1/me",
            "/api/v1/citizen/scope",
            "/api/v1/surveyor/scope",
            "/api/v1/officer/scope",
            "/api/v1/admin/scope",
        ],
    )
    def test_everything_else_requires_authentication(self, client: httpx.Client, path: str) -> None:
        assert client.get(path).status_code == 401

    def test_public_certificate_verification_needs_no_token_and_is_generic(
        self, client: httpx.Client
    ) -> None:
        """PR1-M8: unknown references give the same INVALID body, no ids, no stack."""
        for path in (
            "/api/v1/public/certificates/" + "A" * 32,
            "/api/v1/public/certificates/not-a-reference",
            "/api/v1/public/certificate-numbers/SLP-2026-AAAA-AAAA",
        ):
            response = client.get(path)
            assert response.status_code == 200, (path, response.text)
            body = response.json()
            assert body["result"] == "INVALID" and body["certificateNumber"] is None
            assert (
                "Traceback" not in response.text and "NOT A LEGALLY BINDING" in body["disclaimer"]
            )

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/v1/certificates"),
            ("GET", "/api/v1/me/certificates"),
            ("GET", "/api/v1/certificates/00000000-0000-4000-8000-000000000000"),
            ("POST", "/api/v1/certificates/00000000-0000-4000-8000-000000000000/revoke"),
            ("POST", "/api/v1/parcels/00000000-0000-4000-8000-000000000000/certificates"),
        ],
    )
    def test_certificate_mutations_and_views_require_authentication(
        self, client: httpx.Client, method: str, path: str
    ) -> None:
        assert client.request(method, path, json={}).status_code == 401

    def test_public_config_exposes_no_secret(self, client: httpx.Client) -> None:
        body = client.get("/api/v1/auth/config").text.lower()
        for forbidden in ("secret", "password", "client_secret", "private"):
            assert forbidden not in body


# =============================================================================
# 5. 401 versus 403
# =============================================================================
class TestStatusSemantics:
    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    def test_no_token_is_401_not_403(self, client: httpx.Client, path: str) -> None:
        response = client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthenticated"

    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    def test_wrong_role_is_403_not_401(self, client: httpx.Client, auth_header, path: str) -> None:  # type: ignore[no-untyped-def]
        """A role-less authenticated user is the cleanest case: credentials are
        valid, permission is absent."""
        response = client.get(path, headers=auth_header("no_roles"))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "forbidden"

    def test_invalid_token_is_401_not_403(self, client: httpx.Client) -> None:
        response = client.get(
            "/api/v1/admin/scope", headers={"Authorization": "Bearer not.a.token"}
        )
        assert response.status_code == 401

    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    def test_every_denial_carries_a_correlation_id(self, client: httpx.Client, path: str) -> None:
        """A refusal has to be traceable to a server-side record."""
        response = client.get(path)
        assert response.json()["error"]["correlationId"]
        assert response.headers.get("X-Correlation-Id")


# =============================================================================
# 6. PR1-M8 certificate endpoint boundaries (server-side, not UI hiding)
# =============================================================================
_NO_CERT = "00000000-0000-4000-8000-000000000000"


class TestCertificateBoundaries:
    @pytest.mark.parametrize(
        "role_key", ["citizen", "surveyor", "land_officer", "district_admin", "no_roles"]
    )
    def test_only_the_national_administrator_may_revoke(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            f"/api/v1/certificates/{_NO_CERT}/revoke",
            json={"reasonCode": "SYNTHETIC_TEST", "reason": "matrix probe"},
            headers={**auth_header(role_key), "Idempotency-Key": "matrix-probe-0001"},
        )
        assert response.status_code == 403, (role_key, response.text)

    def test_national_administrator_passes_the_revocation_guard(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            f"/api/v1/certificates/{_NO_CERT}/revoke",
            json={"reasonCode": "SYNTHETIC_TEST", "reason": "matrix probe"},
            headers={**auth_header("national_admin"), "Idempotency-Key": "matrix-probe-0002"},
        )
        # Past the capability guard: the certificate does not exist.
        assert (
            response.status_code == 404
            and response.json()["error"]["code"] == "certificate_not_found"
        )

    @pytest.mark.parametrize(
        "role_key", ["citizen", "surveyor", "district_admin", "national_admin", "no_roles"]
    )
    def test_only_the_land_officer_may_issue(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.post(
            f"/api/v1/parcels/{_NO_CERT}/certificates",
            json={},
            headers={**auth_header(role_key), "Idempotency-Key": "matrix-probe-0003"},
        )
        assert response.status_code == 403, (role_key, response.text)

    @pytest.mark.parametrize("role_key", ["citizen", "surveyor", "no_roles"])
    def test_officer_certificate_views_are_refused(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        for path in (
            f"/api/v1/certificates/{_NO_CERT}",
            f"/api/v1/certificates/{_NO_CERT}/pdf",
            "/api/v1/certificates",
        ):
            assert client.get(path, headers=auth_header(role_key)).status_code == 403, (
                role_key,
                path,
            )

    def test_citizen_cannot_reach_another_owners_certificate(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.get(
            f"/api/v1/me/certificates/{_NO_CERT}/pdf", headers=auth_header("citizen")
        )
        assert response.status_code == 404
        listing = client.get("/api/v1/me/certificates", headers=auth_header("citizen_other"))
        assert listing.status_code == 200 and isinstance(listing.json()["items"], list)
