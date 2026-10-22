"""Bearer token validation and role-based authorisation.

The API is a **bearer-only OIDC resource server** (ADR-0005). It issues no
tokens and starts no flows: it verifies what Keycloak issued.

What is verified on every authenticated request:

| Check | Why |
|---|---|
| RS256 signature against the realm's JWKS | Proves Keycloak issued it |
| `iss` | Proves it came from our realm, not another Keycloak |
| `aud` has `sl-dlrbvp-api` | Proves it was minted for THIS API, so a token
  for another service cannot be replayed |
| `exp` / `nbf` | Proves it is currently valid |
| `azp` is a known client | Proves it came through a client we recognise |
| algorithm allowlist | Blocks `alg: none` and HMAC confusion attacks |

**This is the only authorisation boundary.** Route guards in the web and mobile
clients are presentation concerns; they are never trusted.

District scoping is deliberately NOT here. It is derived from the local user
record, not from a token claim, and the `users` table arrives in PR1-M3.
Implementing it from a claim now would mean trusting a client-influenced value,
which ADR-0005 explicitly forbids.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Annotated, Any

import httpx
import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidTokenError,
)

from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.services.authorization import capabilities_for

logger = get_logger(__name__)

#: Only asymmetric RS256 is accepted. Allowing a symmetric algorithm would let a
#: caller sign a token with a value they might know (algorithm confusion).
ALLOWED_ALGORITHMS = ["RS256"]

#: Clients permitted to mint tokens for this API, matched against `azp`.
#: The test harness is included because the automated auth suite uses it; it is
#: a prototype-only client and is documented for deletion.
KNOWN_CLIENT_IDS = frozenset(
    {
        "sl-dlrbvp-web",
        "sl-dlrbvp-mobile",
        "sl-dlrbvp-test-harness",
    }
)


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------
class AuthenticationError(DomainError):
    """No valid credentials. Maps to 401."""

    code = "unauthenticated"
    http_status = status.HTTP_401_UNAUTHORIZED
    safe_message = "Authentication is required."


class AuthorizationError(DomainError):
    """Valid credentials, insufficient permission. Maps to 403.

    Distinguishing 403 from 401 matters: a client must be able to tell
    "log in again" from "your role does not permit this".
    """

    code = "forbidden"
    http_status = status.HTTP_403_FORBIDDEN
    safe_message = "Your role does not permit this action."


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Principal:
    """The authenticated caller, as asserted by a verified token."""

    subject: str
    username: str
    email: str | None
    roles: frozenset[str]
    client_id: str
    token_id: str | None = None
    full_name: str | None = None

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def has_any_role(self, *roles: str) -> bool:
        return any(role in self.roles for role in roles)


# ---------------------------------------------------------------------------
# JWKS handling
# ---------------------------------------------------------------------------
@dataclass
class _JwksState:
    client: PyJWKClient | None = None
    last_refresh: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)


_jwks_state = _JwksState()

#: Do not refetch JWKS more often than this, so an invalid-token flood cannot
#: be turned into a request amplifier against Keycloak.
_JWKS_MIN_REFRESH_INTERVAL_SECONDS = 30.0


def _build_jwks_client(settings: Settings) -> PyJWKClient:
    """PyJWKClient caches keys and refetches on an unknown `kid`.

    That is what makes key rotation work: when Keycloak rotates its signing
    key, the next token carries a new `kid`, the cache misses, and the keys are
    fetched again.
    """
    return PyJWKClient(
        settings.keycloak_jwks_url,
        cache_keys=True,
        max_cached_keys=16,
        lifespan=300,
    )


def get_jwks_client(settings: Settings) -> PyJWKClient:
    with _jwks_state.lock:
        now = time.monotonic()
        if _jwks_state.client is None:
            _jwks_state.client = _build_jwks_client(settings)
            _jwks_state.last_refresh = now
        return _jwks_state.client


def reset_jwks_client() -> None:
    """Drop the cached JWKS client. Used by tests and on forced rotation."""
    with _jwks_state.lock:
        _jwks_state.client = None
        _jwks_state.last_refresh = 0.0


def _refresh_jwks_client(settings: Settings) -> PyJWKClient:
    """Rebuild the JWKS client, rate-limited."""
    with _jwks_state.lock:
        now = time.monotonic()
        rate_limited = now - _jwks_state.last_refresh < _JWKS_MIN_REFRESH_INTERVAL_SECONDS
        if rate_limited and _jwks_state.client is not None:
            return _jwks_state.client
        _jwks_state.client = _build_jwks_client(settings)
        _jwks_state.last_refresh = now
        return _jwks_state.client


async def warm_jwks_cache(settings: Settings) -> bool:
    """Pre-fetch the realm's signing keys at startup.

    Best effort: a cold cache only costs the first request a fetch. Returning a
    boolean rather than raising keeps startup resilient when Keycloak is still
    coming up.
    """
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.get(settings.keycloak_jwks_url)
            response.raise_for_status()
            keys = response.json().get("keys", [])
        logger.info("jwks_warmed", key_count=len(keys))
        return bool(keys)
    except Exception as exc:
        logger.warning(
            "jwks_warm_failed",
            exception_type=type(exc).__name__,
            detail="Keys will be fetched on first authenticated request.",
        )
        return False


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
def _extract_roles(claims: dict[str, Any]) -> frozenset[str]:
    """Realm roles live in `realm_access.roles`."""
    realm_access = claims.get("realm_access") or {}
    roles = realm_access.get("roles") or []
    return frozenset(str(role) for role in roles)


def verify_token(token: str, settings: Settings) -> Principal:
    """Verify a bearer token and return the principal it asserts.

    Raises AuthenticationError for anything that fails. The reason is logged;
    the client is told only that authentication failed, so a prober learns
    nothing about which check tripped.
    """
    if not token or token.count(".") != 2:
        logger.info("token_rejected", reason="malformed")
        raise AuthenticationError("The access token is invalid.")

    jwks_client = get_jwks_client(settings)

    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
    except Exception:
        # Unknown kid usually means the signing key rotated; retry once with a
        # fresh JWKS before rejecting.
        try:
            jwks_client = _refresh_jwks_client(settings)
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            logger.info("jwks_refreshed_for_unknown_kid")
        except Exception:
            logger.info("token_rejected", reason="signing_key_unavailable")
            raise AuthenticationError("The access token is invalid.") from None

    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=ALLOWED_ALGORITHMS,
            audience=settings.keycloak_api_audience,
            issuer=settings.keycloak_issuer,
            options={
                "require": ["exp", "iat", "sub", "aud", "iss"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_aud": True,
                "verify_iss": True,
            },
            leeway=10,
        )
    except ExpiredSignatureError:
        logger.info("token_rejected", reason="expired")
        raise AuthenticationError("The access token has expired.") from None
    except InvalidAudienceError:
        logger.warning("token_rejected", reason="wrong_audience")
        raise AuthenticationError("The access token is invalid.") from None
    except InvalidIssuerError:
        logger.warning("token_rejected", reason="wrong_issuer")
        raise AuthenticationError("The access token is invalid.") from None
    except InvalidSignatureError:
        logger.warning("token_rejected", reason="bad_signature")
        raise AuthenticationError("The access token is invalid.") from None
    except InvalidTokenError as exc:
        logger.info("token_rejected", reason=type(exc).__name__)
        raise AuthenticationError("The access token is invalid.") from None

    client_id = str(claims.get("azp") or "")
    if client_id not in KNOWN_CLIENT_IDS:
        logger.warning("token_rejected", reason="unknown_client", client_id=client_id)
        raise AuthenticationError("The access token is invalid.") from None

    subject = str(claims.get("sub") or "")
    if not subject:
        logger.warning("token_rejected", reason="missing_subject")
        raise AuthenticationError("The access token is invalid.") from None

    return Principal(
        subject=subject,
        username=str(claims.get("preferred_username") or ""),
        email=claims.get("email"),
        roles=_extract_roles(claims),
        client_id=client_id,
        token_id=claims.get("jti"),
        full_name=claims.get("name"),
    )


# ---------------------------------------------------------------------------
# FastAPI dependencies
# ---------------------------------------------------------------------------
_bearer_scheme = HTTPBearer(auto_error=False, description="Keycloak-issued access token")

BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def get_principal(
    request: Request,
    credentials: BearerCredentials,
    settings: SettingsDep,
) -> Principal:
    """Require a valid bearer token. Use on every non-public endpoint."""
    if credentials is None or not credentials.credentials:
        logger.info("request_unauthenticated", path=request.url.path)
        raise AuthenticationError("Authentication is required.")
    principal = verify_token(credentials.credentials, settings)
    logger.info(
        "request_authenticated",
        path=request.url.path,
        subject=principal.subject,
        roles=sorted(principal.roles),
        client_id=principal.client_id,
    )
    return principal


async def get_optional_principal(
    credentials: BearerCredentials,
    settings: SettingsDep,
) -> Principal | None:
    """Accept a token if present, but do not require one.

    For endpoints that are public yet behave differently for a signed-in user —
    for example certificate verification, where an authenticated owner may see
    their own full name while the public sees it masked (ADR-0010).
    """
    if credentials is None or not credentials.credentials:
        return None
    try:
        return verify_token(credentials.credentials, settings)
    except AuthenticationError:
        # A bad token on a public endpoint is treated as anonymous rather than
        # as an error, so a stale token cannot break public verification.
        return None


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
OptionalPrincipal = Annotated[Principal | None, Depends(get_optional_principal)]


def require_roles(*required: str) -> Any:
    """Build a dependency that admits only the listed roles (any-of).

    Usage:

        @router.get("/applications", dependencies=[Depends(require_roles("land_officer"))])

    or, when the handler needs the principal:

        async def handler(principal: Principal = Depends(require_roles("land_officer"))):
    """
    if not required:
        raise ValueError("require_roles() needs at least one role.")

    allowed = frozenset(required)

    async def _guard(
        request: Request,
        principal: CurrentPrincipal,
    ) -> Principal:
        if not principal.has_any_role(*allowed):
            # Logged as a security event: a denial is audit-relevant, and from
            # PR1-M3 this becomes an audit_logs row.
            logger.warning(
                "authorization_denied",
                path=request.url.path,
                method=request.method,
                subject=principal.subject,
                held_roles=sorted(principal.roles),
                required_roles=sorted(allowed),
            )
            raise AuthorizationError(
                "Your role does not permit this action.",
                details={"requiredRoles": sorted(allowed)},
            )
        return principal

    return _guard


def require_capability(*required: str) -> Any:
    """Build a dependency that admits callers holding ANY of the listed capabilities.

    Capabilities are derived server-side from the verified `realm_access.roles`
    through `app.services.authorization.capabilities_for`. Nothing a client sends
    (headers, query parameters, body fields) can add one.

    Usage:

        principal: Annotated[Principal, Depends(require_capability("parcel:register"))]
    """
    if not required:
        raise ValueError("require_capability() needs at least one capability.")

    allowed = frozenset(required)

    async def _guard(request: Request, principal: CurrentPrincipal) -> Principal:
        held = {c.value for c in capabilities_for(principal.roles)}
        if held.isdisjoint(allowed):
            logger.warning(
                "authorization_denied",
                path=request.url.path,
                method=request.method,
                subject=principal.subject,
                held_roles=sorted(principal.roles),
                required_capabilities=sorted(allowed),
            )
            raise AuthorizationError(
                "Your role does not permit this action.",
                details={"requiredCapabilities": sorted(allowed)},
            )
        return principal

    return _guard
