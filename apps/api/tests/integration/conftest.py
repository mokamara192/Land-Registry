"""Fixtures for integration tests that need real Keycloak tokens.

Tokens are obtained from the running Keycloak via the `sl-dlrbvp-test-harness`
client (Direct Access Grants). That client exists only so automated tests can
get genuine tokens without driving a browser; no application client enables the
password grant. See infrastructure/docker/keycloak/README.md.

These are real RS256 tokens from the real realm. Nothing is mocked, because the
point of the suite is to prove that token validation actually works against
Keycloak rather than against a stub.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import httpx
import pytest
from app.core.config import Settings, get_settings

from tests.integration.fixture_types import AuthHeaderFactory, TokenFactory

#: Synthetic users created by configure-realm.sh, one per role.
ROLE_USERS: dict[str, str] = {
    "citizen": "aminata.citizen",
    "citizen_other": "ibrahim.citizen",
    "surveyor": "musa.surveyor",
    "land_officer": "fatmata.officer",
    "district_admin": "saidu.district",
    "national_admin": "admin.national",
    "no_roles": "noroles.test",
    # PR2-M1 synthetic users (jurisdiction, maker-checker and LFC tests). Memberships,
    # scopes and grants are seeded by `app.ops.identity_seed` (identity_fixtures.py).
    "officer_wau": "officer.wau",
    "registrar_wau": "registrar.wau",
    "officer_war": "officer.war",
    "district_war": "district.war",
    "surveyor_wau": "surveyor.wau",
    "surveyor_war": "surveyor.war",
    "lfc_audit": "lfc.audit",
    "lfc_finance": "lfc.finance",
    "national_admin_checker": "admin.checker",
}


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def test_client_id() -> str:
    return os.environ.get("KEYCLOAK_TEST_CLIENT_ID", "sl-dlrbvp-test-harness")


@pytest.fixture(scope="session")
def test_client_secret() -> str:
    secret = os.environ.get("KEYCLOAK_TEST_CLIENT_SECRET", "")
    if not secret:
        pytest.skip("KEYCLOAK_TEST_CLIENT_SECRET not set; skipping Keycloak integration tests.")
    return secret


@pytest.fixture(scope="session")
def demo_password() -> str:
    password = os.environ.get("KEYCLOAK_DEMO_USER_PASSWORD", "")
    if not password:
        pytest.skip("KEYCLOAK_DEMO_USER_PASSWORD not set; skipping Keycloak integration tests.")
    return password


@pytest.fixture(scope="session")
def keycloak_token_endpoint(settings: Settings) -> str:
    """Token endpoint reached over the internal network.

    Keycloak's hostname is pinned, so the `iss` claim is identical whether the
    token is fetched from the host or from inside the Docker network.
    """
    base = settings.keycloak_internal_url.rstrip("/")
    return f"{base}/realms/{settings.keycloak_realm}/protocol/openid-connect/token"


@pytest.fixture(scope="session")
def token_factory(
    keycloak_token_endpoint: str,
    test_client_id: str,
    test_client_secret: str,
    demo_password: str,
) -> Iterator[TokenFactory]:
    """Return a callable that logs a synthetic user in and yields their token."""
    cache: dict[str, str] = {}

    def _get_token(role_key: str) -> str:
        username = ROLE_USERS.get(role_key)
        if username is None:
            raise KeyError(f"Unknown test role key: {role_key}")
        if username in cache:
            return cache[username]

        try:
            response = httpx.post(
                keycloak_token_endpoint,
                data={
                    "grant_type": "password",
                    "client_id": test_client_id,
                    "client_secret": test_client_secret,
                    "username": username,
                    "password": demo_password,
                    "scope": "openid profile email",
                },
                timeout=20.0,
            )
        except httpx.HTTPError as exc:
            pytest.skip(f"Keycloak unreachable, skipping auth tests: {type(exc).__name__}")

        if response.status_code != 200:
            pytest.skip(
                f"Could not obtain a token for '{username}' "
                f"(HTTP {response.status_code}). Has keycloak-init run?"
            )

        token = str(response.json()["access_token"])
        cache[username] = token
        return token

    yield _get_token


@pytest.fixture
def auth_header(token_factory: TokenFactory) -> AuthHeaderFactory:
    """Build an Authorization header for a given role key."""

    def _header(role_key: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token_factory(role_key)}"}

    return _header
