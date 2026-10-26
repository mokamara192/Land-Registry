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

PR2-M1 (ADR-0018/0019): after the token is verified, `get_principal` loads the
caller's registry account, memberships, scopes and grants from PostgreSQL
(`app.authz.loader`). Permissions and jurisdiction are never read from a token
claim: the token supplies identity and the realm role, nothing else. A disabled
account, or a staff role without an active membership and scope, holds no
permission.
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

from app.authz.context import EMPTY_CONTEXT, AuthzContext
from app.authz.loader import load_context
from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.core.logging import get_logger
from app.db.session import session_factory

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


class AccountDisabledError(AuthorizationError):
    """The registry account is disabled: no permission applies (PR2-M1)."""

    code = "account_disabled"
    safe_message = "This account is disabled."


class OutsideJurisdictionError(AuthorizationError):
    """The resource lies outside every scope that grants the permission (PR2-M1).

    Deliberately carries no detail about the resource.
    """

    code = "outside_jurisdiction"
    safe_message = "This record is outside your jurisdiction."


# ---------------------------------------------------------------------------
# Principal
# ---------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class Principal:
    """The authenticated caller: a verified token plus its registry authorization context."""

    subject: str
    username: str
    email: str | None
    roles: frozenset[str]
    client_id: str
    token_id: str | None = None
    full_name: str | None = None
    #: Effective permissions, memberships and scopes (PR2-M1). Empty until loaded,
    #: and an empty context grants nothing.
    authz: AuthzContext = EMPTY_CONTEXT

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def has_any_role(self, *roles: str) -> bool:
        return any(role in self.roles for role in roles)

    @property
    def permissions(self) -> frozenset[str]:
        """Effective permission names, in any scope. Navigation hints use this."""
        return self.authz.permission_names()

    def can(self, permission: str) -> bool:
        return self.authz.has(permission)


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
    """Require a valid bearer token and load the caller's authorization context.

    Use on every non-public endpoint. The token is verified FIRST, so a missing or
    invalid credential is answered 401 without touching the database. Only then is
    the context loaded, in its own short-lived session and transaction that are
    closed before the endpoint runs (the endpoint keeps its own session).
    """
    if credentials is None or not credentials.credentials:
        logger.info("request_unauthenticated", path=request.url.path)
        raise AuthenticationError("Authentication is required.")
    principal = verify_token(credentials.credentials, settings)
    async with session_factory()() as session:
        context = await load_context(
            session,
            subject=principal.subject,
            username=principal.username,
            display_name=principal.full_name,
            token_roles=principal.roles,
        )
    principal = Principal(
        subject=principal.subject,
        username=principal.username,
        email=principal.email,
        roles=principal.roles,
        client_id=principal.client_id,
        token_id=principal.token_id,
        full_name=principal.full_name,
        authz=context,
    )
    logger.info(
        "request_authenticated",
        path=request.url.path,
        subject=principal.subject,
        roles=sorted(principal.roles),
        client_id=principal.client_id,
        account_status=context.account_status,
        memberships=len(context.memberships),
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


def require_capability(*required: str) -> Any:
    """Build a coarse gate admitting callers holding ANY of the listed permissions.

    Permissions come from the caller's authorization context (PR2-M1): the token's
    realm role plus active memberships, scopes and grants read from PostgreSQL.
    Nothing a client sends (headers, query parameters, body fields) can add one.

    This gate does not check jurisdiction. Endpoints that address a staff resource
    use `app.authz.guards.permission_guard`, which also resolves the resource's
    jurisdiction and audits denials; citizen and surveyor endpoints keep their
    relationship checks in the service.

    Usage:

        principal: Annotated[Principal, Depends(require_capability("parcel:register"))]
    """
    if not required:
        raise ValueError("require_capability() needs at least one capability.")

    allowed = frozenset(str(r) for r in required)

    async def _guard(request: Request, principal: CurrentPrincipal) -> Principal:
        if principal.authz.disabled:
            logger.warning(
                "authorization_denied_account_disabled",
                path=request.url.path,
                subject=principal.subject,
            )
            raise AccountDisabledError("This account is disabled.")
        if principal.permissions.isdisjoint(allowed):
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
