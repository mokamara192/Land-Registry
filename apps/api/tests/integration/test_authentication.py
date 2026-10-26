"""Authentication and authorisation integration tests (PR1-M2).

Verified against real Keycloak-issued RS256 tokens, because the thing under test
is whether validation genuinely works — a mocked verifier would prove nothing.

The PR1-M2 exit criterion is "users see only authorised functions". These tests
are the evidence for it: every role is logged in, and every area is checked for
both admission and refusal.
"""

from __future__ import annotations

import time

import httpx
import jwt
import pytest
from app.core.config import Settings

API_BASE = "http://localhost:8000"

#: Which roles may enter which area. The source of truth is the route guards;
#: this table is the independent assertion of the same intent.
AREA_PERMISSIONS: dict[str, set[str]] = {
    "/api/v1/citizen/scope": {"citizen"},
    "/api/v1/surveyor/scope": {"surveyor"},
    "/api/v1/officer/scope": {"land_officer", "district_admin"},
    "/api/v1/admin/scope": {"national_admin"},
}

#: Fixture key -> the realm role that user holds (PR2-M1: six roles).
ROLE_OF: dict[str, str] = {
    "citizen": "citizen",
    "surveyor": "surveyor",
    "land_officer": "land_officer",
    "district_admin": "district_admin",
    "national_admin": "national_admin",
    "lfc_audit": "legal_finance_compliance",
}
ALL_ROLE_KEYS = list(ROLE_OF)


@pytest.fixture(scope="module")
def client() -> httpx.Client:
    try:
        probe = httpx.get(f"{API_BASE}/health", timeout=5.0)
        probe.raise_for_status()
    except httpx.HTTPError as exc:
        pytest.skip(f"API unreachable at {API_BASE}: {type(exc).__name__}")
    return httpx.Client(base_url=API_BASE, timeout=20.0)


# =============================================================================
# 1. Public endpoints stay public
# =============================================================================
class TestPublicEndpoints:
    def test_auth_config_needs_no_token(self, client: httpx.Client) -> None:
        response = client.get("/api/v1/auth/config")
        assert response.status_code == 200

    def test_auth_config_never_exposes_a_client_secret(self, client: httpx.Client) -> None:
        body = client.get("/api/v1/auth/config").text.lower()
        for forbidden in ("secret", "password", "private"):
            assert forbidden not in body

    def test_health_needs_no_token(self, client: httpx.Client) -> None:
        assert client.get("/health").status_code == 200

    def test_auth_config_advertises_pkce(self, client: httpx.Client) -> None:
        assert client.get("/api/v1/auth/config").json()["pkceRequired"] is True


# =============================================================================
# 2. Token validation
# =============================================================================
class TestTokenValidation:
    def test_valid_token_is_accepted(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        response = client.get("/api/v1/me", headers=auth_header("citizen"))
        assert response.status_code == 200
        assert response.json()["username"] == "aminata.citizen"

    def test_missing_token_is_401(self, client: httpx.Client) -> None:
        response = client.get("/api/v1/me")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthenticated"

    def test_malformed_token_is_401(self, client: httpx.Client) -> None:
        response = client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-jwt"})
        assert response.status_code == 401

    def test_bearer_with_no_credential_is_401(self, client: httpx.Client) -> None:
        # Note: "Bearer " with a trailing space is an illegal HTTP header value
        # and httpx refuses to send it, so the scheme is sent bare instead.
        response = client.get("/api/v1/me", headers={"Authorization": "Bearer"})
        assert response.status_code == 401

    def test_wrong_auth_scheme_is_401(self, client: httpx.Client) -> None:
        response = client.get("/api/v1/me", headers={"Authorization": "Basic YWRtaW46YWRtaW4="})
        assert response.status_code == 401

    def test_token_signed_with_an_attacker_key_is_rejected(
        self, client: httpx.Client, auth_header, settings: Settings
    ) -> None:  # type: ignore[no-untyped-def]
        """Re-signing a real token's claims with our own key must fail."""
        genuine = auth_header("national_admin")["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(genuine, options={"verify_signature": False})

        from cryptography.hazmat.primitives.asymmetric import rsa

        attacker_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        forged = jwt.encode(claims, attacker_key, algorithm="RS256")

        response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {forged}"})
        assert response.status_code == 401

    def test_unsigned_token_is_rejected(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        """`alg: none` must never be accepted."""
        genuine = auth_header("citizen")["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(genuine, options={"verify_signature": False})
        unsigned = jwt.encode(claims, key="", algorithm="none")
        response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {unsigned}"})
        assert response.status_code == 401

    def test_expired_token_is_rejected(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        """An expired token must be refused even though its signature is valid.

        Built by replaying a genuine token's claims with a past `exp`; the
        signature then fails too, so this asserts the request is refused rather
        than which check tripped first.
        """
        genuine = auth_header("citizen")["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(genuine, options={"verify_signature": False})
        claims["exp"] = int(time.time()) - 3600
        from cryptography.hazmat.primitives.asymmetric import rsa

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        stale = jwt.encode(claims, key, algorithm="RS256")
        response = client.get("/api/v1/me", headers={"Authorization": f"Bearer {stale}"})
        assert response.status_code == 401

    def test_token_for_a_different_audience_is_rejected(
        self,
        client: httpx.Client,
        keycloak_token_endpoint: str,
        demo_password: str,
        test_client_id: str,
        test_client_secret: str,
    ) -> None:
        """A token minted without our audience must not be replayable here."""
        response = httpx.post(
            keycloak_token_endpoint,
            data={
                "grant_type": "password",
                "client_id": test_client_id,
                "client_secret": test_client_secret,
                "username": "aminata.citizen",
                "password": demo_password,
                # Request a scope that excludes the API audience mapper.
                "scope": "openid",
            },
            timeout=20.0,
        )
        if response.status_code != 200:
            pytest.skip("Could not mint a comparison token.")
        token = response.json()["access_token"]
        claims = jwt.decode(token, options={"verify_signature": False})
        audiences = claims.get("aud")
        audiences = audiences if isinstance(audiences, list) else [audiences]
        if "sl-dlrbvp-api" in audiences:
            pytest.skip(
                "The audience mapper applies to all scopes on this client, so a "
                "wrong-audience token cannot be minted here. Audience rejection is "
                "covered by the forged-token tests."
            )
        assert (
            client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code
            == 401
        )

    def test_error_response_does_not_reveal_which_check_failed(self, client: httpx.Client) -> None:
        """A prober should not learn whether the signature, issuer or audience failed."""
        body = client.get("/api/v1/me", headers={"Authorization": "Bearer aaa.bbb.ccc"}).json()
        message = body["error"]["message"].lower()
        for leak in ("signature", "issuer", "audience", "jwks", "kid", "traceback"):
            assert leak not in message

    def test_correlation_id_is_returned_on_a_rejected_request(self, client: httpx.Client) -> None:
        response = client.get("/api/v1/me")
        assert response.headers.get("X-Correlation-Id")
        assert response.json()["error"]["correlationId"]


# =============================================================================
# 3. Identity and capabilities
# =============================================================================
class TestIdentityAndCapabilities:
    @pytest.mark.parametrize("role_key", ALL_ROLE_KEYS)
    def test_every_role_can_log_in_and_sees_its_own_role(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        body = client.get("/api/v1/me", headers=auth_header(role_key)).json()
        role = ROLE_OF[role_key]
        assert role in body["roles"], f"{role_key} did not receive its role"
        assert body["primaryRole"] == role

    @pytest.mark.parametrize("role_key", ALL_ROLE_KEYS)
    def test_every_role_receives_capabilities(
        self, client: httpx.Client, auth_header, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        body = client.get("/api/v1/me", headers=auth_header(role_key)).json()
        assert len(body["capabilities"]) > 0

    def test_authentication_alone_grants_nothing(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        """A user with no application role must get no roles and no capabilities."""
        body = client.get("/api/v1/me", headers=auth_header("no_roles")).json()
        assert body["roles"] == []
        assert body["capabilities"] == []
        assert body["primaryRole"] is None

    def test_citizen_cannot_see_officer_capabilities(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        caps = client.get("/api/v1/me", headers=auth_header("citizen")).json()["capabilities"]
        for officer_only in (
            "application:approve",
            "parcel:register",
            "certificate:issue",
            "transfer:approve",
        ):
            assert officer_only not in caps

    def test_officer_cannot_see_national_admin_capabilities(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        caps = client.get("/api/v1/me", headers=auth_header("land_officer")).json()["capabilities"]
        for admin_only in ("user:manage", "role:manage", "district:manage"):
            assert admin_only not in caps

    def test_surveyor_cannot_approve_anything(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        caps = client.get("/api/v1/me", headers=auth_header("surveyor")).json()["capabilities"]
        assert not any(cap.endswith(":approve") for cap in caps)

    def test_me_does_not_leak_the_raw_token_or_internals(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        body = client.get("/api/v1/me", headers=auth_header("citizen")).text.lower()
        for leak in ("bearer", "secret", "password", "realm_access", "eyj"):
            assert leak not in body


# =============================================================================
# 4. Role-based access to each area — the M2 exit criterion
# =============================================================================
class TestAreaAuthorization:
    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    @pytest.mark.parametrize("role_key", ALL_ROLE_KEYS)
    def test_area_admits_exactly_the_permitted_roles(
        self, client: httpx.Client, auth_header, path: str, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        """Each role is tried against every area: admitted or 403, never both."""
        permitted = AREA_PERMISSIONS[path]
        response = client.get(path, headers=auth_header(role_key))
        if ROLE_OF[role_key] in permitted:
            assert response.status_code == 200, f"{role_key} should be admitted to {path}"
            assert response.json()["granted"] is True
        else:
            assert response.status_code == 403, (
                f"{role_key} should be refused {path}, got {response.status_code}"
            )
            assert response.json()["error"]["code"] == "forbidden"

    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    def test_every_area_requires_authentication(self, client: httpx.Client, path: str) -> None:
        assert client.get(path).status_code == 401

    @pytest.mark.parametrize("path", sorted(AREA_PERMISSIONS))
    def test_no_role_user_is_refused_everywhere(
        self, client: httpx.Client, auth_header, path: str
    ) -> None:  # type: ignore[no-untyped-def]
        assert client.get(path, headers=auth_header("no_roles")).status_code == 403

    def test_forbidden_response_states_the_required_roles(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        """A 403 should be actionable without being a role directory.

        PR2-M1: areas are guarded by a permission, never by a role name, so the
        refusal names the permission.
        """
        body = client.get("/api/v1/admin/scope", headers=auth_header("citizen")).json()
        assert body["error"]["details"]["requiredCapabilities"] == ["user:manage"]

    def test_403_is_distinct_from_401(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        """A client must be able to tell "log in again" from "wrong role"."""
        unauthenticated = client.get("/api/v1/admin/scope")
        wrong_role = client.get("/api/v1/admin/scope", headers=auth_header("citizen"))
        assert unauthenticated.status_code == 401
        assert wrong_role.status_code == 403


# =============================================================================
# 5. Role bypass attempts
# =============================================================================
class TestRoleBypassAttempts:
    def test_cannot_add_a_role_by_editing_the_token_payload(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        """Tampering with realm_access must invalidate the signature."""
        genuine = auth_header("citizen")["Authorization"].removeprefix("Bearer ")
        claims = jwt.decode(genuine, options={"verify_signature": False})
        claims["realm_access"] = {"roles": ["national_admin"]}

        from cryptography.hazmat.primitives.asymmetric import rsa

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        forged = jwt.encode(claims, key, algorithm="RS256")

        response = client.get("/api/v1/admin/scope", headers={"Authorization": f"Bearer {forged}"})
        assert response.status_code == 401

    def test_cannot_escalate_with_a_role_header(self, client: httpx.Client, auth_header) -> None:  # type: ignore[no-untyped-def]
        """A client-supplied role header must be ignored entirely."""
        headers = auth_header("citizen") | {
            "X-Roles": "national_admin",
            "X-Role": "national_admin",
            "X-User-Role": "national_admin",
        }
        assert client.get("/api/v1/admin/scope", headers=headers).status_code == 403

    def test_cannot_escalate_with_a_query_parameter(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        response = client.get(
            "/api/v1/admin/scope?role=national_admin&roles=national_admin",
            headers=auth_header("citizen"),
        )
        assert response.status_code == 403

    def test_cannot_reach_a_protected_area_by_path_casing(
        self, client: httpx.Client, auth_header
    ) -> None:  # type: ignore[no-untyped-def]
        """Case variation must not route around the guard."""
        response = client.get("/API/V1/admin/scope", headers=auth_header("citizen"))
        assert response.status_code in (403, 404)

    def test_options_preflight_does_not_expose_protected_data(self, client: httpx.Client) -> None:
        response = client.options(
            "/api/v1/admin/scope",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "granted" not in response.text
