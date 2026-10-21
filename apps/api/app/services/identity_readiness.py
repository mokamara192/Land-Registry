"""Application-level identity-provider readiness.

WHY THIS EXISTS
---------------
Keycloak's own `/health/ready` reports that the *server* is up. It says nothing
about whether the realm is usable. PR1-M2 was blocked by exactly that gap: a
Keycloak that was structurally healthy and functionally useless, because the
realm's built-in client scopes had been suppressed. Tokens were issued happily
and carried no `realm_access.roles`, so every authorisation check saw an
unprivileged user.

So readiness asks a harder question: **can this platform actually authenticate
and authorise a user right now?**

HOW IT ANSWERS IT
-----------------
By obtaining a real token for a known synthetic user and inspecting the result.
That single act proves, functionally, everything that matters:

| Requirement | How a successful token probe proves it |
|---|---|
| Realm exists | The token endpoint for the realm responded |
| Required clients exist | The client authenticated and minted a token |
| Required client scopes exist and are LINKED | `realm_access.roles`,
  `preferred_username` and `email` are present — they are absent unless
  `roles`/`profile`/`email` are attached as default scopes |
| Required roles exist | The expected role name appears in the token |
| Required test users exist | The named user authenticated |
| Token claims are correct | `iss`, `aud` and the role set are asserted |

This is stronger evidence than reading configuration, because it exercises the
whole chain rather than inspecting its parts.

DELIBERATE CONSTRAINTS
----------------------
- **No admin credentials.** The API is a resource server; giving it Keycloak
  administrator rights to introspect configuration would be a worse security
  position than the problem it solves. Structural checks belong to the
  provisioner, which already fails loudly.
- **Prototype only.** The deep probe needs the test-harness client secret and a
  synthetic user's password. It runs only when the environment is a prototype
  and those values are present; otherwise it reports `skipped`.
- **Nothing is logged.** No token, no claim value, no secret appears in logs or
  in the readiness response.
"""

from __future__ import annotations

import base64
import binascii
import json
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)

PROBE_TIMEOUT_SECONDS = 8.0

#: The user the probe authenticates, and the role it must come back with.
#: A citizen is used deliberately: it is the least privileged role, so a
#: successful probe cannot be an artefact of an over-permissive account.
PROBE_USERNAME = "aminata.citizen"
PROBE_EXPECTED_ROLE = "citizen"

#: Claims that must be present, or authorisation cannot work.
REQUIRED_CLAIMS = ("sub", "preferred_username", "email", "iss", "aud", "azp", "exp")


@dataclass(frozen=True, slots=True)
class IdentityReadiness:
    """Outcome of the deep identity check."""

    status: str  # "up" | "degraded" | "down" | "skipped"
    detail: str


def _decode_claims(token: str) -> dict[str, Any]:
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("not a JWT")
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        return dict(json.loads(base64.urlsafe_b64decode(payload)))
    except (binascii.Error, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("unreadable JWT payload") from exc


def deep_probe_enabled(settings: Settings) -> bool:
    """The probe needs prototype-only credentials to mint a real token."""
    return bool(
        settings.is_prototype
        and settings.keycloak_test_client_id
        and settings.keycloak_test_client_secret.get_secret_value()
        and settings.keycloak_probe_user_password.get_secret_value()
    )


async def probe_identity_usable(settings: Settings) -> IdentityReadiness:
    """Mint a real token and assert the claims authorisation depends on."""
    if not deep_probe_enabled(settings):
        return IdentityReadiness(
            status="skipped",
            detail=(
                "Deep identity verification is disabled. It requires prototype mode "
                "and the test-harness credentials."
            ),
        )

    token_url = (
        f"{settings.keycloak_internal_url.rstrip('/')}"
        f"/realms/{settings.keycloak_realm}/protocol/openid-connect/token"
    )

    try:
        async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_SECONDS) as client:
            response = await client.post(
                token_url,
                data={
                    "grant_type": "password",
                    "client_id": settings.keycloak_test_client_id,
                    "client_secret": settings.keycloak_test_client_secret.get_secret_value(),
                    "username": PROBE_USERNAME,
                    "password": settings.keycloak_probe_user_password.get_secret_value(),
                    "scope": "openid profile email",
                },
            )
    except httpx.HTTPError as exc:
        logger.warning("identity_probe_transport_failure", exception_type=type(exc).__name__)
        return IdentityReadiness("down", f"Token endpoint unreachable ({type(exc).__name__}).")

    if response.status_code != 200:
        # Surface the OAuth error code, never the body: it echoes request
        # parameters, which include a password.
        try:
            error_code = str(response.json().get("error", "unknown"))
        except (json.JSONDecodeError, ValueError):
            error_code = "unparseable"
        logger.warning(
            "identity_probe_rejected",
            http_status=response.status_code,
            oauth_error=error_code,
        )
        return IdentityReadiness(
            "down",
            f"Could not obtain a token for the probe user "
            f"(HTTP {response.status_code}, error={error_code}). Has provisioning run?",
        )

    try:
        access_token = str(response.json()["access_token"])
        claims = _decode_claims(access_token)
    except (KeyError, ValueError, json.JSONDecodeError):
        return IdentityReadiness("down", "Token response could not be read.")

    # --- claim presence -------------------------------------------------
    missing = [claim for claim in REQUIRED_CLAIMS if claim not in claims]
    if missing:
        return IdentityReadiness(
            "down",
            f"Token is missing required claims: {', '.join(missing)}. "
            "The 'roles', 'profile' or 'email' client scope is probably not "
            "attached as a default scope.",
        )

    # --- the claim that caused the M2 block ------------------------------
    realm_access = claims.get("realm_access") or {}
    roles = set(realm_access.get("roles") or [])
    if not roles:
        return IdentityReadiness(
            "down",
            "Token carries no realm_access.roles, so no user could be authorised. "
            "The 'roles' client scope is not attached as a default client scope.",
        )

    if PROBE_EXPECTED_ROLE not in roles:
        return IdentityReadiness(
            "down",
            f"Probe user does not hold the expected '{PROBE_EXPECTED_ROLE}' role. "
            "Role assignment provisioning has not completed.",
        )

    # --- addressing ------------------------------------------------------
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if settings.keycloak_api_audience not in audiences:
        return IdentityReadiness(
            "down",
            f"Token is not addressed to '{settings.keycloak_api_audience}'. "
            "The audience mapper is missing, so this API would reject every token.",
        )

    if claims.get("iss") != settings.keycloak_issuer:
        return IdentityReadiness(
            "degraded",
            "Token issuer does not match the configured issuer, so verification "
            "would fail. Check Keycloak's pinned hostname.",
        )

    logger.info("identity_probe_succeeded", role_count=len(roles))
    return IdentityReadiness(
        "up",
        "Real token verified: realm, client, default scopes, role assignment and "
        "audience are all usable.",
    )
