# Keycloak configuration (PR1-M2)

> **PROTOTYPE REALM — synthetic data only.** Nothing here is production-ready.

## Files

| Path | Purpose |
|---|---|
| `import/realm-sl-dlrbvp.json` | Realm, roles and clients, imported on first start |
| `init/configure-realm.sh` | Post-import step: sets the web client secret and creates synthetic test users, all from environment variables |
| `provision/` | Idempotent provisioner run by the `keycloak-init` service (scopes, secrets, users, login theme, portal base URL) |
| `themes/sl-dlrbvp/login/` | SL-DLRBVP login theme, mounted read-only at `/opt/keycloak/themes/sl-dlrbvp` |

## Login theme

The staff sign-in form is Keycloak's own login page. The portal never renders or receives
a password (ADR-0005). The `sl-dlrbvp` theme only restyles it to match the portal.

| File | Role |
|---|---|
| `theme.properties` | `parent=keycloak.v2`; adds `css/sl-dlrbvp.css` after the parent stylesheet; dark mode off |
| `template.ftl` | Page shell: prototype banner, brand bar, **Back to the portal** link (the client's base URL), card with eyebrow, title and subtitle, explanatory panel with role routing and assurances, legal footer. The head and the card internals are kept from the parent. For the `sl-dlrbvp-web` client the "New user? Register" link is not shown, because staff accounts are created by a national administrator (presentation only: registration stays enabled for the mobile client) |
| `footer.ftl` | Card footer: the synthetic demo-account note |
| `messages/messages_en.properties` | Theme text. Keycloak runs every message through `MessageFormat`, so apostrophes and quotes are written as `\u` escapes |
| `resources/` | Stylesheet and the generic brand mark (no real authority's emblem) |

Every form template is inherited unchanged from `keycloak.v2`, including `login.ftl`
with `id="kc-form-login"` and its `username`, `password` and `credentialId` fields. The
test harnesses post to the **first** `action="…"` on the page, so the shell must never
place a form ahead of the card. The panel wording is staff-specific for the
`sl-dlrbvp-web` client and neutral for the mobile client.

The realm import sets `loginTheme`. For an already-imported realm, `keycloak-init` sets it
(and the web client's `baseUrl`) idempotently, and fails if Keycloak has not loaded the
theme. `start-dev` disables theme caching, so template and CSS edits show on reload. A
new mount needs the container recreated:

```powershell
docker compose --profile core up -d --no-deps --force-recreate keycloak
docker compose --profile core run --rm --no-deps -T keycloak-init
```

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
