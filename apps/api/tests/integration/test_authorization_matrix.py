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

ROLE_KEYS = ["citizen", "surveyor", "land_officer", "district_admin", "national_admin"]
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
    },
    "national_admin": {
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
    },
    "surveyor": {
        # A surveyor may capture a survey but never approve one.
        "survey:review",
        "application:approve",
        "application:reject",
        "parcel:register",
        "certificate:issue",
        "transfer:approve",
        "user:manage",
        "role:manage",
        "audit:view_national",
        "blockchain:status_view",
        "blockchain:anchor_request",
        "blockchain:verify",
        "blockchain:tx_view",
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
    },
    "national_admin": {
        # A national administrator configures the system; they do not perform
        # field work or decide individual cases.
        "survey:capture",
        "survey:submit",
        "application:approve",
        "certificate:issue",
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
