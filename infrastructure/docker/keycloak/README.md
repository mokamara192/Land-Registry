# Keycloak configuration (PR1-M2)

> **PROTOTYPE REALM — synthetic data only.** Nothing here is production-ready.

## Files

| Path | Purpose |
|---|---|
| `import/realm-sl-dlrbvp.json` | Realm, roles and clients, imported on first start |
| `init/configure-realm.sh` | Post-import step: sets the web client secret and creates synthetic test users, all from environment variables |

## No secrets are committed

`realm-sl-dlrbvp.json` contains **no** credential of any kind. It is parsed strictly by
Keycloak, so it carries no comment keys either — this file is the commentary.

Everything credential-bearing is applied after import by `configure-realm.sh`, reading
from `.env`:

| Value | Environment variable |
|---|---|
| Web client secret | `KEYCLOAK_WEB_CLIENT_SECRET` |
| Test-harness client secret | `KEYCLOAK_TEST_CLIENT_SECRET` |
| Synthetic user password | `KEYCLOAK_DEMO_USER_PASSWORD` |

## Roles

PR1 has six roles. Five are Keycloak realm roles; the sixth is the absence of
authentication.

| PR1 role | Keycloak realm role |
|---|---|
| Citizen / Landowner | `citizen` |
| Surveyor | `surveyor` |
| Land Officer | `land_officer` |
| District Administrator | `district_admin` |
| National Administrator | `national_admin` |
| **Public User** | *none — unauthenticated access to `/api/v1/verify/*` only* |

`default-roles-sl-dlrbvp` includes `citizen`, so self-registration produces a citizen and
nothing more. Officer and administrator accounts are created by a national administrator.

## Clients

| Client | Type | Flow | Used by |
|---|---|---|---|
| `sl-dlrbvp-api` | bearer-only | none | The FastAPI resource server. Validates tokens; never issues them |
| `sl-dlrbvp-web` | confidential | Authorization Code + PKCE, exchanged server-side | Next.js portal. The browser only ever holds an httpOnly session cookie |
| `sl-dlrbvp-mobile` | public | Authorization Code + PKCE, no secret | React Native app. Tokens in Keychain/Keystore |
| `sl-dlrbvp-test-harness` | confidential | Direct Access Grants | **Automated tests only.** Not an application client |

### About the test-harness client

The authentication tests need real tokens from real Keycloak. Driving a browser
authorization-code flow in a test suite is slow and brittle, so a dedicated confidential
client with Direct Access Grants exists for that purpose alone.

It is deliberately separate from the application clients so the deprecated password grant
is never enabled on a client that a user-facing app can use. **It must be deleted before
any deployment that is not a local prototype**, and that is recorded in
`docs/security/SECURITY.md` under known prototype weaknesses.

## Token policy

| Setting | Value | Why |
|---|---|---|
| Access token lifespan | 15 minutes | Short enough to limit a leaked token |
| SSO session idle / max | 8 hours | Matches the refresh-token window in ADR-0005 |
| Refresh token rotation | on, `refreshTokenMaxReuse: 0` | Reusing a rotated token invalidates the session |
| PKCE | `S256` required on web and mobile | |
| Brute-force protection | on, 10 failures | |
| Password policy | 12+ chars, upper, lower, digit, not the username | |

## Development-only settings

| Setting | Dev value | Production requirement |
|---|---|---|
| `sslRequired` | `none` | `all` — local dev runs over HTTP on loopback |
| Keycloak mode | `start-dev` | `start` with a real hostname and TLS |
| `webOrigins` on mobile | `*` | Not needed once the app uses only its custom scheme |
| Test-harness client | present | **deleted** |

## Re-importing the realm

The realm is imported only when it does not already exist. To rebuild it from this file:

```powershell
docker compose --profile core down
docker volume rm sl-dlrbvp-postgis-data   # destroys ALL data, including the registry DB
docker compose --profile core up -d
```

To re-run only the post-import configuration (safe and idempotent):

```powershell
docker compose --profile core up -d --force-recreate keycloak-init
```
