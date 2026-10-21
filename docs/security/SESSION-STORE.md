# Web session store — PR1 limitation

> **PR1 LIMITATION: the web session store is process-local memory and is valid only for
> the single-process prototype deployment.**
>
> It is accepted for PR1. It is **not** production-ready and must not be represented as
> such.

## What it is

The Next.js portal is an OIDC backend-for-frontend (ADR-0005). After the server-side code
exchange, the access, refresh and ID tokens are held in a `Map` on the server
(`apps/web/src/lib/auth/session.ts`). The browser receives only the signed, `HttpOnly`,
`Secure` (in production mode), `SameSite=Lax` cookie `sl_dlrbvp_session`, which carries a
session identifier and the display claims — never a token.

## Why the store is pinned to `globalThis`

Next.js compiles route handlers and server components into separate server bundles, each
with its own copy of module scope. A module-level `const store = new Map()` therefore
produced several stores in one process: the `/api/auth/callback` route wrote the session
into one, the `/officer` page read another, empty one, and every successful login bounced
straight back to sign-in. Pinning the map to `globalThis.__slDlrbvpSessionStore` gives
exactly one store per Node.js process. This fix is accepted for PR1.

It fixes duplication **within** a process. It does nothing **across** processes.

## Consequences in PR1

| Behaviour | Effect |
|---|---|
| Web process restarts | Every session is lost; users sign in again |
| A second web instance | Cannot see sessions created by the first; requests routed to it bounce to sign-in |
| Memory growth | Bounded only by session expiry (8 h, matching the Keycloak refresh window) |

The PR1 deployment is one `web` container running one Node.js process, so none of these
affects the prototype's correctness.

## Production requirement

**Any multi-instance (or restart-tolerant) deployment must use a shared server-side
session store**, for example Redis or the registry database, with:

- tokens stored server-side only — the browser must **still never receive an access or
  refresh token**, and the cookie continues to carry only a session identifier;
- session records encrypted at rest, since they contain refresh tokens;
- expiry aligned with the Keycloak session and refresh-token lifetimes;
- server-side invalidation on logout, so a replayed cookie is refused on every instance
  (the browser E2E's replay test must pass against the shared store).

Tracked in `SECURITY.md` under known prototype weaknesses. Replacing the store is a
production-readiness change and requires an ADR before implementation.
