"""Real-token claim assertions (PR1-M2).

Every token here is issued by the running Keycloak. Nothing is constructed,
stubbed or hand-signed: the point is to prove the identity provider is
configured correctly, which a fabricated token could never show.

This suite exists because of a real defect. The realm import originally
declared `"clientScopes": []`, which suppressed Keycloak's built-in client
scopes. Tokens were still issued happily — they simply carried no
`realm_access.roles`, so every role check saw a user with no roles. Structurally
healthy, functionally useless. These assertions are the guard against that
class of silent failure returning.
"""

from __future__ import annotations

import time

import jwt
import pytest

#: Synthetic users and the application roles each must hold.
EXPECTED_ROLES: dict[str, set[str]] = {
    "citizen": {"citizen"},
    "surveyor": {"surveyor"},
    "land_officer": {"land_officer"},
    "district_admin": {"district_admin"},
    "national_admin": {"national_admin"},
    # PR2-M1 sixth role
    "lfc_audit": {"legal_finance_compliance"},
    "no_roles": set(),
}

EXPECTED_USERNAME: dict[str, str] = {
    "citizen": "aminata.citizen",
    "surveyor": "musa.surveyor",
    "land_officer": "fatmata.officer",
    "district_admin": "saidu.district",
    "national_admin": "admin.national",
    "lfc_audit": "lfc.audit",
    "no_roles": "noroles.test",
}

#: The six application roles (PR2-M1, ADR-0018).
APPLICATION_ROLES = {
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "legal_finance_compliance",
    "national_admin",
}

PRIVILEGED_ROLES = {
    "land_officer",
    "district_admin",
    "legal_finance_compliance",
    "national_admin",
}

ROLE_KEYS = [
    "citizen",
    "surveyor",
    "land_officer",
    "district_admin",
    "national_admin",
    "lfc_audit",
]


def claims_of(token: str) -> dict[str, object]:
    """Read claims without verification.

    Safe here: the token came straight from Keycloak over the local network,
    and this suite is asserting what Keycloak *put in* the token. Verification
    is proven separately by sending the same tokens through the API.
    """
    return jwt.decode(token, options={"verify_signature": False})


# =============================================================================
# 1. Role claims — positive and negative, per role
# =============================================================================
class TestRoleClaims:
    @pytest.mark.parametrize("role_key", list(EXPECTED_ROLES))
    def test_token_carries_exactly_the_expected_application_roles(
        self, token_factory, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory(role_key))
        realm_access = claims.get("realm_access") or {}
        token_roles = set(realm_access.get("roles") or [])  # type: ignore[union-attr]
        application_roles = token_roles & APPLICATION_ROLES
        assert application_roles == EXPECTED_ROLES[role_key], (
            f"{role_key} token carries {sorted(application_roles)}, "
            f"expected {sorted(EXPECTED_ROLES[role_key])}"
        )

    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_realm_access_roles_claim_is_present_for_role_holders(
        self, token_factory, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        """The specific regression guard: a missing `roles` client scope removes
        this claim entirely, and every authorisation check then silently sees an
        unprivileged user.

        Scoped to users who actually hold a role. Keycloak omits `realm_access`
        altogether for a user with no roles, which is correct and is asserted
        separately below — so including the role-less user here would make this
        guard fail for the wrong reason.
        """
        claims = claims_of(token_factory(role_key))
        assert "realm_access" in claims, (
            "realm_access is absent for a user who holds a role. The 'roles' "
            "client scope is probably not attached to the client as a default scope."
        )
        assert (claims["realm_access"] or {}).get("roles"), (  # type: ignore[union-attr]
            "realm_access.roles is present but empty for a user who holds a role."
        )

    def test_citizen_holds_no_privileged_role(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory("citizen"))
        roles = set((claims.get("realm_access") or {}).get("roles") or [])  # type: ignore[union-attr]
        assert not (roles & PRIVILEGED_ROLES)

    def test_surveyor_holds_no_privileged_role(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory("surveyor"))
        roles = set((claims.get("realm_access") or {}).get("roles") or [])  # type: ignore[union-attr]
        assert not (roles & PRIVILEGED_ROLES)

    def test_land_officer_is_not_an_administrator(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory("land_officer"))
        roles = set((claims.get("realm_access") or {}).get("roles") or [])  # type: ignore[union-attr]
        assert "district_admin" not in roles
        assert "national_admin" not in roles

    def test_district_admin_is_not_a_national_admin(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory("district_admin"))
        roles = set((claims.get("realm_access") or {}).get("roles") or [])  # type: ignore[union-attr]
        assert "national_admin" not in roles

    def test_no_role_user_holds_no_application_role(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        """Authentication alone must grant nothing.

        The realm's default-roles composite includes `citizen`, so this user
        only ends up role-less because provisioning strips that composite. If
        that step regressed, this user would silently be a citizen and every
        negative test would be proving the wrong thing.
        """
        claims = claims_of(token_factory("no_roles"))
        # Keycloak omits realm_access entirely when a user has no roles at all,
        # so both "claim absent" and "claim present but empty of application
        # roles" are correct outcomes here.
        roles = set((claims.get("realm_access") or {}).get("roles") or [])  # type: ignore[union-attr]
        assert not (roles & APPLICATION_ROLES)

    def test_no_keycloak_role_named_public_is_ever_issued(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        """Public access is the absence of authentication, never a role."""
        for role_key in EXPECTED_ROLES:
            claims = claims_of(token_factory(role_key))
            roles = set((claims.get("realm_access") or {}).get("roles") or [])  # type: ignore[union-attr]
            assert "public" not in roles


# =============================================================================
# 2. Identity claims
# =============================================================================
class TestIdentityClaims:
    @pytest.mark.parametrize("role_key", list(EXPECTED_ROLES))
    def test_required_claims_are_present(self, token_factory, role_key: str) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory(role_key))
        for required in ("sub", "preferred_username", "iss", "aud", "azp", "exp"):
            assert required in claims, f"{role_key} token is missing '{required}'"

    @pytest.mark.parametrize("role_key", list(EXPECTED_ROLES))
    def test_preferred_username_matches_the_account(self, token_factory, role_key: str) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory(role_key))
        assert claims["preferred_username"] == EXPECTED_USERNAME[role_key]

    @pytest.mark.parametrize("role_key", list(EXPECTED_ROLES))
    def test_email_claim_is_present_for_synthetic_accounts(
        self, token_factory, role_key: str
    ) -> None:  # type: ignore[no-untyped-def]
        """Every synthetic account has an email, so the claim must appear.

        A missing `email` claim means the `email` client scope is not attached.
        """
        claims = claims_of(token_factory(role_key))
        assert "email" in claims, f"{role_key} token is missing the 'email' claim"
        # .invalid is reserved by RFC 2606 and can never route.
        assert str(claims["email"]).endswith("@prototype.invalid")

    @pytest.mark.parametrize("role_key", list(EXPECTED_ROLES))
    def test_subject_is_a_stable_opaque_identifier(self, token_factory, role_key: str) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory(role_key))
        subject = str(claims["sub"])
        assert len(subject) >= 20
        # The subject must not be the username: it is an opaque key.
        assert subject != EXPECTED_USERNAME[role_key]

    def test_subject_is_stable_across_two_logins(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        first = claims_of(token_factory("citizen"))["sub"]
        second = claims_of(token_factory("citizen"))["sub"]
        assert first == second

    def test_distinct_users_have_distinct_subjects(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        subjects = {claims_of(token_factory(role_key))["sub"] for role_key in EXPECTED_ROLES}
        assert len(subjects) == len(EXPECTED_ROLES)


# =============================================================================
# 3. Token addressing and validity
# =============================================================================
class TestTokenAddressing:
    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_audience_includes_this_api(self, token_factory, role_key: str) -> None:  # type: ignore[no-untyped-def]
        """Without this, a token minted for another service could be replayed here."""
        claims = claims_of(token_factory(role_key))
        audience = claims["aud"]
        audiences = audience if isinstance(audience, list) else [audience]
        assert "sl-dlrbvp-api" in audiences

    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_issuer_matches_the_configured_realm(
        self, token_factory, role_key: str, settings
    ) -> None:  # type: ignore[no-untyped-def]
        """Keycloak's hostname is pinned, so the issuer is identical whether a
        token is fetched from the host or from inside the Docker network."""
        claims = claims_of(token_factory(role_key))
        assert claims["iss"] == settings.keycloak_issuer

    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_authorized_party_is_the_requesting_client(
        self, token_factory, role_key: str, test_client_id: str
    ) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory(role_key))
        assert claims["azp"] == test_client_id

    @pytest.mark.parametrize("role_key", ROLE_KEYS)
    def test_token_is_currently_valid_and_short_lived(self, token_factory, role_key: str) -> None:  # type: ignore[no-untyped-def]
        claims = claims_of(token_factory(role_key))
        expiry = int(claims["exp"])  # type: ignore[arg-type]
        now = int(time.time())
        assert expiry > now, "token is already expired"
        # Realm policy is a 15-minute access token; allow headroom for clock skew.
        assert expiry - now <= 20 * 60, "access token lifetime is longer than expected"

    def test_algorithm_is_asymmetric(self, token_factory) -> None:  # type: ignore[no-untyped-def]
        """A symmetric algorithm would open an algorithm-confusion attack."""
        header = jwt.get_unverified_header(token_factory("citizen"))
        assert header["alg"] == "RS256"
        assert header.get("kid"), "token has no key id, so key rotation could not work"
