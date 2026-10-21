# ADR-0005 — Keycloak OIDC with web BFF session and mobile PKCE

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

Six roles, two clients, and a public unauthenticated verification surface. Keycloak,
OpenID Connect, OAuth 2.0, RBAC and refresh tokens are mandated. Tokens must be handled
securely on both a browser and a mobile device.

## Decision

**Keycloak is the sole identity authority.** The API stores no passwords; `users` holds a
local projection keyed by `keycloak_sub`, auto-provisioned on first authenticated call.

Realm `sl-dlrbvp`, clients:

| Client | Type | Flow |
|---|---|---|
| `sl-dlrbvp-web` | confidential | Authorization Code + PKCE, tokens exchanged server-side |
| `sl-dlrbvp-mobile` | public | Authorization Code + PKCE, no client secret |
| `sl-dlrbvp-api` | bearer-only | resource server |

Realm roles: `citizen`, `surveyor`, `land_officer`, `district_admin`, `national_admin`.
Public verification needs no role.

**Web:** Next.js acts as a backend-for-frontend. The browser holds only an httpOnly,
Secure, SameSite=Lax session cookie; route handlers attach the bearer token server-side.
The browser never sees a raw access token.

**Mobile:** `react-native-app-auth` with PKCE. Access and refresh tokens are stored in
Keychain/Keystore, never AsyncStorage. Single-flight refresh with request queueing;
refresh-token rotation enabled, and reuse of a rotated token invalidates the session.

**API:** bearer-only resource server. Verifies RS256 signature against cached JWKS with
rotation handling, plus `iss`, `aud`, `exp`, `nbf`, `azp`. Authorisation is enforced by
dependency guards (`require_roles`, `require_district_scope`). District scope is derived
from the user record, never from a client-supplied value.

Token lifetimes: access 15 minutes, refresh 8 hours. Logout clears local tokens and
performs RP-initiated logout at the `end_session_endpoint`.

Self-registration is enabled for `citizen` only, in the prototype realm. Officer and
admin accounts are created by the national administrator.

## Consequences

- Route guards in web and mobile are UX affordances only; the API is the security
  boundary. Every endpoint needs an explicit guard, and missing guards are a review item.
- The BFF pattern adds a proxy hop for web API calls, in exchange for keeping tokens out
  of the browser.
- The realm is exported as code so auth configuration is reproducible and reviewable.
- Keycloak must be running for any login, which makes it a hard dependency of the demo.

## Alternatives considered

- **Tokens in browser localStorage:** rejected; XSS-exposed.
- **API-managed passwords:** rejected; duplicates Keycloak and weakens the security story.
- **Implicit or password grant on mobile:** rejected; deprecated patterns.
- **Keycloak authorisation services for fine-grained policy:** deferred; role guards plus
  district scoping are sufficient for PR1 and keep authorisation visible in code.
