# Development setup

Gets you from a clean machine to a running SL-DLRBVP development stack.

> **PROTOTYPE.** Synthetic data only. The stack is not TLS-terminated, not hardened and
> not suitable for real data.

Current state: **PR1-M6 — Officer review and prototype registration complete** (M5 complete; Android native field validation and iOS device validation pending).
M6 adds the officer review queue and web portal, survey accept / correct / reject and
atomic prototype registration (`NOT_ANCHORED`); see `docs/prototype/PR1-M6-WORKFLOW.md`.
M1 health, M2 identity, M3 Alembic/PostGIS foundations and M4 citizen-owned
draft/private-document/submission tracking are complete. M5 adds surveyor assignment download,
encrypted local field capture, durable point/photo/submit sync and server-side validation through
`SUBMITTED_FOR_REVIEW`. PR1-M7 hash-only Fabric anchoring is complete (§5a). PR1-M8
prototype certificates, QR and public verification: **PR1-M8 — COMPLETE** (§5b).

---

## 1. Prerequisites

| Tool | Version used | Notes |
|---|---|---|
| Docker Desktop (or Engine + Compose v2) | 29.8.0 / Compose v5.5.1 | Allow it ~8 GB RAM for the `core` profile |
| Node.js | 24.20.0 (see `.nvmrc`) | 22 LTS or newer |
| pnpm | 12.10.1 | `npm install -g pnpm@12.10.1`, or `corepack pnpm <cmd>` |
| Python | 3.10+ on the host (3.12+ for API development) | Runs the canonical `pnpm health` check (standard library only). On Linux/WSL/macOS this is `python3`; on Windows `python` or `py -3`. The API container uses 3.13 |
| Git | 2.51+ | |
| PowerShell | optional | **Not** required for `pnpm health`. The audit and browser-E2E scripts in `infrastructure/scripts/*.ps1` run under Windows PowerShell 5.1 (`powershell.exe`) or PowerShell 7 (`pwsh`) |
| Android Studio | — | Needed from PR1-M5 for device work |
| Xcode (macOS) | — | Needed to clear `IOS DEVICE VALIDATION PENDING` labels (ADR-0011) |

Disk: roughly 10 GB for images and volumes.

### A note on pnpm

If `corepack enable` fails with `EPERM` on Windows, it is trying to write into
`C:\Program Files\nodejs`. Either run it from an elevated shell, or install pnpm through
npm instead:

```powershell
npm install -g --allow-scripts=pnpm pnpm@12.10.1
```

---

## 2. Configure the environment

```powershell
Copy-Item .env.example .env
```

Then edit `.env` and change every value marked `change-me`:

| Variable | Note |
|---|---|
| `POSTGRES_PASSWORD` | Used by both the API and Keycloak |
| `KEYCLOAK_ADMIN_PASSWORD` | Keycloak bootstrap admin |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | **Must match** `infrastructure/docker/objectstore/s3-config.json` |

`.env` is git-ignored. Only `.env.example`, which holds placeholders, is committed. Never
commit a real credential.

Compose fails fast with a readable message if a required variable is missing, rather than
starting a service with an empty password.

---

## 3. Start the stack

```powershell
docker compose --profile core up -d --build
```

Services in the `core` profile:

| Service | Host port | Purpose |
|---|---|---|
| `postgis` | 5432 | PostgreSQL 16 + PostGIS 3.5 |
| `keycloak` | 8080 (9000 management) | Identity. Realm and roles are configured in PR1-M2 |
| `objectstore` | 8333 (9333 admin) | S3-compatible object storage (ADR-0012) |
| `api` | 8000 | FastAPI |
| `web` | 3000 | Next.js portal |
| `keycloak-db-init` | — | One-shot: creates Keycloak's database. Exits 0 |
| `db-migrate` | — | One-shot: applies Alembic schema migration. API waits for it |
| `db-seed` | — | One-shot: idempotent synthetic M3 reference/parcel/survey/ownership seed plus minimal M4 synthetic draft fixture when M4 schema is present |

Hyperledger Fabric (PR1-M7) is a **separate** `fabric` profile, not started here — see
§5a. It adds peers,
CouchDB, an orderer, the chaincode server, the gateway adapter and the anchor worker,
roughly doubling the memory footprint. The core profile never depends on it.

First build takes several minutes. `keycloak` needs about a minute to become healthy.

---

## 4. Verify

### Canonical health check (any OS, no PowerShell)

```sh
pnpm health
# equivalent, without pnpm:
python3 infrastructure/scripts/health_check.py     # Linux, WSL, macOS
python  infrastructure/scripts/health_check.py     # Windows
```

`infrastructure/scripts/health_check.py` uses only the Python standard library and the
Docker CLI. `pnpm health` launches it through `infrastructure/scripts/run-python.mjs`,
which picks `python3`, `python` or `py -3` as appropriate for the platform and returns the
checker's exit code unchanged.

`infrastructure/scripts/health-check.ps1` remains as a **Windows convenience wrapper** that
delegates to the same Python file; the checks exist in one place only.

This is an end-to-end check, not a container-status read: it confirms the API reaches
PostGIS, Keycloak and object storage, that the identity provider issues usable tokens,
and that the web app reaches the API server-side. A container reporting "healthy" does
not prove any of that.

Expected result on PR1-RC1 with the `core` and `fabric` profiles running: **48 checks
passed**, exit code 0 (container state, API liveness and readiness, prototype policy,
service-to-service calls, error envelope, security headers, Fabric and anchor worker).

### Audits and browser E2E (PowerShell 5.1 or 7)

```powershell
# Git ignore rules and staged-secret audit
powershell -NoProfile -File ./infrastructure/scripts/git-ignore-audit.ps1

# Secret leakage across payloads, logs and exported configuration
powershell -NoProfile -File ./infrastructure/scripts/secret-audit.ps1

# Browser OIDC login / role routing / refresh / logout
powershell -NoProfile -File ./infrastructure/scripts/web-auth-e2e.ps1

# PR1-M6 officer portal: real form POSTs through the portal (adds synthetic cases each run;
# needs the web image rebuilt from current source and a migrated, seeded database)
powershell -NoProfile -File ./infrastructure/scripts/web-officer-e2e.ps1
```

`pwsh` works in place of `powershell` on Linux and macOS. Write any captured output from
these runs **outside** the repository: an E2E transcript can contain tokens and cookies.
`.gitignore` excludes the common capture patterns as a backstop, not as permission.

Useful URLs:

| URL | What |
|---|---|
| http://localhost:3000 | Web portal |
| http://localhost:3000/status | Live readiness of every dependency |
| http://localhost:8000/docs | OpenAPI / Swagger UI |
| http://localhost:8000/health | Liveness |
| http://localhost:8000/health/ready | Readiness, with per-dependency detail |
| http://localhost:8080 | Keycloak admin console |

### Reading readiness

From PR1-M2, readiness reports these dependencies:

| Check | Expected | Meaning |
|---|---|---|
| `database` | up | PostGIS present, required SRIDs available |
| `keycloak` | up | Realm discovery document reachable |
| `identity_usable` | up | **A real token was minted and its claims asserted** |
| `object_storage` | up | All three prototype buckets present |
| `blockchain_fabric` | skipped / up | `skipped` with `FABRIC_ENABLED=false`; `up` when the adapter reads the deployed contract (not required for readiness) |

`identity_usable` is the important one. A Keycloak container answering its own health
endpoint is not sufficient: PR1-M2 was blocked by a realm that was structurally healthy
and functionally unusable, issuing tokens that carried no roles. This check mints a real
token for `aminata.citizen` and asserts the claims authorisation depends on, so that
failure mode cannot pass readiness again (ADR-0013).

It reports `skipped` outside prototype mode, where the credentials it needs are
deliberately absent.

---

## 4a. Keycloak realm and provisioning (PR1-M2)

Realm **creation** happens by import on first Keycloak start. Realm **configuration** is
applied afterwards by the `keycloak-init` provisioner, which reconciles desired versus
actual state over the Admin REST API and fails loudly if the end state is wrong.

```powershell
# Re-run provisioning (idempotent: a second run applies no changes)
docker compose --profile core up keycloak-init

# Read-only report of the EFFECTIVE Keycloak configuration
docker compose --profile tools run --rm keycloak-diagnose
```

A healthy provisioning run ends with:

```
provision: changes applied: 0
provision: Keycloak provisioning verified. Identity provider is ready.
```

### Synthetic test users

Created by provisioning. All synthetic; the shared password is
`KEYCLOAK_DEMO_USER_PASSWORD` in your `.env`.

| Username | Role | Use |
|---|---|---|
| `aminata.citizen` | `citizen` | Citizen flows; also the readiness probe user |
| `ibrahim.citizen` | `citizen` | Second citizen, for transfer scenarios |
| `musa.surveyor` | `surveyor` | Survey flows |
| `fatmata.officer` | `land_officer` | Officer review and approval |
| `saidu.district` | `district_admin` | District administration |
| `admin.national` | `national_admin` | National administration |
| `noroles.test` | *(none)* | Proves authentication alone grants nothing |
| `officer.wau` | `land_officer` | PR2-M1: WAU only, no approval grant |
| `registrar.wau` | `land_officer` | PR2-M1: WAU, registrar grants (approve/register) |
| `officer.war` | `land_officer` | PR2-M1: WAR, registrar grants |
| `district.war` | `district_admin` | PR2-M1: WAR district administration |
| `surveyor.wau` / `surveyor.war` | `surveyor` | PR2-M1: surveyor eligible in one district |
| `lfc.audit` | `legal_finance_compliance` | PR2-M1: WAU, `audit:read`, `report:read`, `compliance:review` |
| `lfc.finance` | `legal_finance_compliance` | PR2-M1: WAU, finance grants only |
| `admin.checker` | `national_admin` | PR2-M1: second national administrator |

PR2-M1: a staff role grants nothing until the user has an active membership with a
jurisdiction scope. The compose one-shot `identity-seed` (`python -m
app.ops.identity_seed`, after `keycloak-init`) creates the registry accounts,
memberships, scopes and grants of the synthetic staff from
`apps/api/app/db/identity_fixtures.py`. It is idempotent: a second run reports nothing
created. Re-run it after re-provisioning Keycloak:

```powershell
docker compose --profile core run --rm --no-deps identity-seed
```

The provisioner needs `KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET` in `.env` (the API's
server-side identity-administration client; generate a strong value, never reuse the
placeholder).

Officers and administrators start at http://localhost:3000 and choose **Staff sign in**,
which goes straight to the username and password form. That form is Keycloak's own page,
styled by the `sl-dlrbvp` login theme (`infrastructure/docker/keycloak/themes/`), so the
portal never sees a password (ADR-0005). One sign-in serves every staff role; the
portal then opens the broadest workspace the account's CURRENT permissions open
(`/admin`, `/officer`, `/compliance` or `/access/users`). Citizens and surveyors use the
mobile app.

### Rebuilding the realm

Import does **not** overwrite an existing realm, so a change to
`infrastructure/docker/keycloak/import/realm-sl-dlrbvp.json` needs the realm rebuilt:

```powershell
docker compose --profile core down
docker volume rm sl-dlrbvp-postgis-data   # destroys ALL data, including the registry DB
docker compose --profile core up -d
```

Changes to client-scope links, role scope mappings, secrets or users do **not** need this:
re-running `keycloak-init` reconciles them.

### Running the authentication tests

They need real tokens, so the test-harness credentials are passed at exec time rather than
being baked into the API service:

```powershell
docker compose --profile core exec `
  -e KEYCLOAK_TEST_CLIENT_SECRET=$env:KEYCLOAK_TEST_CLIENT_SECRET `
  -e KEYCLOAK_DEMO_USER_PASSWORD=$env:KEYCLOAK_DEMO_USER_PASSWORD `
  api python -m pytest tests/integration -q
```

---

## 4b. PR1-M3 database, migration and GIS foundation

```powershell
# A clean schema migration. Compose normally runs this before API startup.
docker compose --profile core up --no-deps --force-recreate db-migrate

# Idempotent synthetic seed. Refuses a database without prototype_marker.
docker compose --profile core up --no-deps --force-recreate db-seed

# Inspect the live revision and PostGIS support from the API container.
docker compose --profile core exec api python -m alembic current
```

`db-migrate` uses the same API image as the application. After any API/M3/M4 source change,
rebuild the image before re-running migration or seed:

```powershell
docker compose --profile core build api
docker compose --profile core up --no-deps --force-recreate db-migrate db-seed
docker compose --profile core up -d --no-deps --force-recreate api
```

M3 seeds only synthetic data: WAU/Western Area Urban, WAR/Western Area Rural, synthetic
communities, 7 synthetic parcels, draft survey relationships and ownership fixtures. When
M4 schema is present it also adds one minimal synthetic citizen draft; it never seeds
real-looking identity documents or document bytes.

### PR1-M4 application development

M4 routes are private citizen APIs. After rebuilding/migrating the API image:

```powershell
docker compose --profile core build api
docker compose --profile core up --no-deps --force-recreate db-migrate db-seed
docker compose --profile core up -d --no-deps --force-recreate api

# Focused M4 database + real Keycloak/API tests
docker compose --profile core exec api python -m pytest `
  tests/db/test_m4_application_constraints.py `
  tests/integration/test_applications_api.py -q
```

M4 document uploads are API-mediated private `DOCUMENTS` bucket writes. The configured
`APPLICATION_REQUIRED_DOCUMENT_TYPES=PROOF_OF_CLAIM` is a prototype completeness rule, not
a statutory Sierra Leone checklist. Use a comma-separated controlled category list only
after policy/legal validation.

### PR1-M6 officer review development

Migration `0009_m6_officer_registration` is forward-only. Back up a development database
you care about before upgrading it (`pg_dump -Fc` inside the `postgis` container), then:

```powershell
docker compose --profile core up -d --build api
docker compose --profile core run --rm db-migrate      # 0008 -> 0009
docker compose --profile core run --rm db-seed         # adds APP-2026-996001..996006 once
docker compose --profile core up -d --build web        # officer portal pages

# Focused M6 database + real Keycloak/API tests (pass the test-harness credentials as in §4a)
docker compose --profile core exec api python -m pytest `
  tests/db/test_m6_review_constraints.py tests/db/test_m6_upgrade.py tests/db/test_m6_seed.py `
  tests/test_review_rules.py tests/integration/test_m6_officer_workflow.py -q
```

The officer portal is at http://localhost:3000/officer/queue (sign in as
`fatmata.officer`). Seeded documents are metadata only, so downloading one returns
"evidence not available"; documents of API-created cases download normally.

### 5. Install workspace dependencies

Needed for local (non-container) development of the web and mobile apps.

```powershell
pnpm install
```

| Command | Effect |
|---|---|
| `pnpm run typecheck` | Typechecks every workspace package |
| `pnpm run lint` | Lints every workspace package |
| `pnpm run test` | Runs all JS/TS tests |
| `pnpm run format` | Prettier across the repo |
| `pnpm web:dev` | Next.js dev server on :3000 |
| `pnpm mobile:start` | Metro bundler |

`pnpm peers check` reports unmet ESLint 10 peer ranges for three Next.js lint plugins.
Linting works; the plugins have not yet declared ESLint 10 support. See
`apps/mobile/docs/DEPENDENCIES.md`.

---

## 6. API development

The API runs in Docker. To work on it directly:

```powershell
cd apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Set `POSTGRES_HOST=localhost`, `KEYCLOAK_INTERNAL_URL=http://localhost:8080` and
`S3_INTERNAL_ENDPOINT=http://localhost:8333` so the service reaches the containers from
the host, then:

```powershell
uvicorn app.main:app --reload --port 8000
```

Tests, format and lint, in the container. The image bakes the source in, so **rebuild
first** or the gates describe an older tree:

```powershell
docker compose --profile core up -d --build api
docker compose --profile core exec api python -m ruff format --check .   # format gate
docker compose --profile core exec api python -m ruff check .            # lint gate
docker compose --profile core exec api python -m pytest -q

# M3 real-PostGIS suite only. It makes isolated scratch databases and deletes them.
docker compose --profile core exec api python -m pytest tests/db -q
```

Both Ruff gates are required and separate (`AGENTS.md` §6.1). The formatter targets 100
columns; E501 fails only above 120.

---

## 5a. Hyperledger Fabric development network (PR1-M7)

```powershell
# .env needs FABRIC_ADAPTER_TOKEN (>= 24 random chars) and FABRIC_COUCHDB_PASSWORD
python blockchain/scripts/fabric_network.py bootstrap   # up, channel, deploy, self-test
# then set FABRIC_ENABLED=true in .env and (re)start the API and worker
docker compose --profile core up -d --build api
docker compose --profile core --profile fabric up -d anchor-worker
```

`bootstrap` ends with `SELF-TEST PASSED` (contract answers on both peers; a DLA identity
is refused). Other commands: `status`, `stop`, `start`, `down`, and
`reset --destroy-ledger` (**destroys the development ledger**). Guide:
`docs/blockchain/FABRIC-NETWORK.md`.

M7 test suites (run inside the API container on the compose network):

```powershell
# unit + DB (test-only ledger double), part of the normal suite
docker compose --profile core exec api python -m pytest tests/test_m7_canonical.py tests/test_m7_anchoring_unit.py tests/db/test_m7_anchoring.py -q
# real Fabric: vertical slice, idempotency, conflict, unknown outcome, concurrency, tamper, privacy scan
docker compose --profile core exec api python -m pytest tests/integration/test_m7_fabric_ledger.py -q
# real Fabric outage and worker-restart scenarios (stops/starts containers from the host)
python blockchain/scripts/fabric_scenarios.py all
```

The chaincode (29) and adapter (8) unit tests run inside their `docker build` (M7 counts;
M8 counts will be recorded in `PR1-M8-COMPLETION.md`).

---

## 5b. PR1-M8 prototype certificates and public verification

Status: **PR1-M8 — COMPLETE**. Workflow:
`docs/prototype/PR1-M8-WORKFLOW.md`.

### New environment variables

| Variable | Default | Note |
|---|---|---|
| `PUBLIC_VERIFICATION_BASE_URL` | `http://localhost:3000` | Base of the public web verification page. The QR on each certificate encodes `<this>/verify/<id>` and is frozen into the PDF at issuance. Use an address a phone can reach (LAN IP or host name) before issuing certificates you intend to scan; `localhost` on a phone is the phone itself. http(s) only, no credentials, query or fragment |
| `FABRIC_CHAINCODE_VERSION` | `1.1.0` (M8; `1.2.0` since M9, §5c) | Chaincode definition version committed by `fabric_network.py deploy` / `upgrade` |

Optional API settings (defaults in `app/core/config.py`): `PUBLIC_VERIFY_RATE_PER_MINUTE`
(120), `PUBLIC_VERIFY_LOOKUP_RATE_PER_MINUTE` (30), `PUBLIC_PDF_CHECK_RATE_PER_MINUTE`
(20), `PUBLIC_PDF_CHECK_MAX_BYTES` (2 097 152). `PUBLIC_OWNER_NAME_DISCLOSURE=FULL` is
refused at startup.

The API image now installs WeasyPrint 70.0, Pillow 13.0.0 and qrcode 8.2, with
Pango/HarfBuzz and DejaVu fonts from apt; the dev extra adds pypdf 6.21.2 and zxing-cpp
3.1.1 for the M8 tests. A rebuild is required.

### Upgrading an existing M7 environment

Migration `0011_m8_certificates` is forward-only (downgrade refuses). Fabric is upgraded in
place; the ledger is kept.

```powershell
# 1. Back up the database (write the dump OUTSIDE the repository)
docker compose --profile core exec postgis pg_dump -U sl_dlrbvp_app -d sl_dlrbvp -Fc -f /tmp/pre-m8.dump
docker compose --profile core cp postgis:/tmp/pre-m8.dump <path-outside-repo>\pre-m8.dump

# 2. Add PUBLIC_VERIFICATION_BASE_URL and FABRIC_CHAINCODE_VERSION=1.1.0 to .env

# 3. Build the API and web images from the current tree
docker compose --profile core build api web

# 4. Migrate 0010 -> 0011 (the old worker idles: it waits for its own expected revision)
docker compose --profile core run --rm db-migrate

# 5. Chaincode 1.0.0/seq 1 -> 1.1.0/seq 2 and adapter 0.2.0, ledger volumes kept
python blockchain/scripts/fabric_network.py upgrade

# 6. Recreate the API, web portal and anchor worker on the new images
docker compose --profile core --profile fabric up -d --force-recreate api web anchor-worker
```

`upgrade` ends with `status`, which prints the committed definition (expect
`landregistry` version 1.1.0, sequence 2). A fresh environment needs none of this:
`bootstrap` commits 1.1.0 at sequence 1.

### M8 tests

```powershell
# unit (no database, no ledger; QR decoded independently with zxing-cpp)
docker compose --profile core exec api python -m pytest tests/test_m8_certificate_unit.py -q
# real PostGIS with a test-only ledger double and in-memory storage
docker compose --profile core exec api python -m pytest tests/db/test_m8_certificates.py -q
# real Fabric 1.1.0: vertical slice to public VALID, unknown outcome, concurrency,
# revocation, ledger privacy scan, M7 anchors still verify after the upgrade
docker compose --profile core exec api python -m pytest tests/integration/test_m8_fabric_certificates.py -q
# role x endpoint matrix incl. M8 boundaries (pass the test-harness credentials as in §4a)
docker compose --profile core exec api python -m pytest tests/integration/test_authorization_matrix.py -q
# real outage + worker-crash scenarios for certificates (stops/starts Fabric from the host)
python blockchain/scripts/fabric_scenarios.py m8
# portal end to end, section 2b: issue, QR page, public VALID, PDF check, citizen, revoke
powershell -NoProfile -File ./infrastructure/scripts/web-officer-e2e.ps1
```

`fabric_scenarios.py` also accepts `certificate-outage` and `certificate-restart`
separately; results go to `./.m7-results` (git-ignored). Mobile:
`pnpm --filter @sl-dlrbvp/mobile test` runs the `certificateApi` suite; native runs remain
`ANDROID NATIVE FIELD VALIDATION PENDING` / `IOS DEVICE VALIDATION PENDING`.

## 5c. PR1-M9 ownership transfer

Status: **PR1-M9 — COMPLETE** (ADR-0017, Accepted). Workflow:
`docs/prototype/PR1-M9-WORKFLOW.md`. A transfer is a prototype record, not a legal
conveyance.

No new required variables. `FABRIC_CHAINCODE_VERSION` now defaults to `1.2.0`; if your
`.env` pins `1.1.0`, change it (or remove the line). The anchor worker now also receives the
`S3_*` settings, `PUBLIC_VERIFICATION_BASE_URL` and `CERTIFICATE_ISSUING_AUTHORITY` from
compose: it prepares replacement certificates.

### Upgrading an existing M8 environment

Migration `0012_m9_ownership_transfers` is forward-only (downgrade refuses). Fabric is
upgraded in place; the ledger is kept.

```powershell
# 1. Back up the database (write the dump OUTSIDE the repository)
docker compose --profile core exec postgis pg_dump -U sl_dlrbvp_app -d sl_dlrbvp -Fc -f /tmp/pre-m9.dump
docker compose --profile core cp postgis:/tmp/pre-m9.dump <path-outside-repo>\pre-m9.dump

# 2. Build the API and web images from the current tree
docker compose --profile core build api web

# 3. Migrate 0011 -> 0012 (backfills a unique recipient code for every citizen profile)
docker compose --profile core run --rm db-migrate

# 4. Chaincode 1.1.0/seq 2 -> 1.2.0/seq 3 and adapter 0.3.0, ledger volumes kept
python blockchain/scripts/fabric_network.py upgrade

# 5. Recreate the API, web portal and anchor worker on the new images
docker compose --profile core --profile fabric up -d --force-recreate api web anchor-worker
```

`upgrade` ends with `status` (expect `landregistry` version 1.2.0, sequence 3, approvals
NLAMSP and DLAMSP true). A fresh `bootstrap` commits 1.2.0 at sequence 1.

### M9 tests

```powershell
# unit: canonical documents, v2 snapshot/template, adapter client, labels
docker compose --profile core exec api python -m pytest tests/test_m9_transfer_unit.py -q
# real PostGIS + test-only ledger double (FakeTransferLedger): eligibility, BOLA, atomic
# approval, concurrency, history, supersession, outage, crash, conflict, tamper, guards,
# migration policy (populated 0011 -> 0012)
docker compose --profile core exec api python -m pytest tests/db/test_m9_transfers.py -q
# real Fabric 1.2.0: vertical slice to a VALID replacement, unknown outcome, ledger
# conflict/stale refusal, privacy, M7/M8 regression on the live database
docker compose --profile core exec api python -m pytest tests/integration/test_m9_fabric_transfers.py -q
# HTTP with real Keycloak users (aminata.citizen -> ibrahim.citizen): authorisation + flow
docker compose --profile core exec api python -m pytest tests/integration/test_m9_transfer_api.py -q
# real outage (approval during the outage) + worker crash after a real commit
python blockchain/scripts/fabric_scenarios.py m9
# portal end to end, section 2c: transfer, approval, tx id, SUPERSEDED + VALID replacement
powershell -NoProfile -File ./infrastructure/scripts/web-officer-e2e.ps1
```

Mobile: `pnpm --filter @sl-dlrbvp/mobile test` includes the `transferApi` suite. Native
runs remain `ANDROID NATIVE FIELD VALIDATION PENDING` / `IOS DEVICE VALIDATION PENDING`.

## 5d. PR1-M10 release validation (PR1-RC1)

Release checklist: `docs/prototype/PR1-M10-RELEASE-CHECKLIST.md`. Limitations:
`docs/prototype/PR1-LIMITATIONS.md`. No new environment variables, migrations or
chaincode; M10 rebuilds the API and web images (security headers, pinned base images, the
certificate-rendering fix).

### Clean install from scratch (the order a new developer follows)

1. Install the prerequisites in §1. Standard Git is expected. (On the PR1-M10
   validation machine Git was not installed on the host and a session wrapper ran it in a
   container; nothing in the project depends on that.)
2. `Copy-Item .env.example .env`; set every `change-me` value, and generate random values
   for `WEB_SESSION_SECRET` (32+ bytes), `FABRIC_ADAPTER_TOKEN` (24+ chars) and
   `FABRIC_COUCHDB_PASSWORD`. `S3_ACCESS_KEY`/`S3_SECRET_KEY` must match
   `infrastructure/docker/objectstore/s3-config.json`.
3. `docker compose --profile core up -d --build` — PostGIS (with the prototype marker),
   Keycloak (realm import) and `keycloak-init` (clients, secrets, synthetic users),
   SeaweedFS (buckets are created by the API on start), `db-migrate` (base → head),
   `db-seed` (synthetic fixtures), API and web.
4. `pnpm health` — core checks pass; Fabric is reported disabled.
5. `python blockchain/scripts/fabric_network.py bootstrap` (fresh ledger: `landregistry`
   1.2.0 at sequence 1), then set `FABRIC_ENABLED=true` and
   `docker compose --profile core --profile fabric up -d api anchor-worker`.
6. `python infrastructure/scripts/health_check.py --fabric` — every core and Fabric check
   passes.
7. Mobile: `pnpm install`, then §7. Native builds need Android Studio (Android) or macOS +
   Xcode (iOS).

Ports used on the host: 3000 (web), 8000 (API), 5432 (PostgreSQL), 8080/9000 (Keycloak),
8333/9333 (object store). Fabric publishes none. Memory: allow Docker ~8 GB for `core`
and ~12 GB with `fabric`; disk ~15 GB for images, volumes and build cache.

### Release verification (non-destructive)

```powershell
python infrastructure/scripts/release_verify.py --results C:\path\outside\repo\rc1
```

Runs, and stops at the first failure: health (with Fabric), Fabric status, the data
integrity check, the ledger consistency scan, web security headers and accessibility
checks, Keycloak reconcile twice (second run must apply 0 changes), both Ruff gates, the
secret audit and the git-ignore audit. Every step's log stays in the results directory.
Individually:

```powershell
docker compose --profile core exec api python -m app.ops.integrity_check   # impossible states
docker compose --profile core exec api python -m app.ops.ledger_scan       # every anchor vs Fabric
python infrastructure/scripts/web_release_checks.py all                    # headers + a11y (static)
python infrastructure/scripts/health_check.py --fabric
```

Mutating suites stay separate: the live integration tests (including the M10 release
proof `tests/integration/test_m10_release_vertical.py`), the portal e2e scripts, and the
Fabric scenarios (`python blockchain/scripts/fabric_scenarios.py all|m8|m9|m10`, which
stop and start Fabric containers; `m10` proves the public `UNAVAILABLE` result during a
real outage).

### Database backup and restore

```powershell
# Backup (pg_dump -Fc) with a manifest: size, SHA-256, Alembic revision, per-table row
# counts and content fingerprints. --quiesce stops api/anchor-worker/web during the dump.
python infrastructure/scripts/db_backup.py backup --out C:\path\outside\repo\backups --quiesce

# Restore into a SEPARATE database and prove it is identical to the backup.
python infrastructure/scripts/db_backup.py restore --dump <file>.dump --target-db sl_dlrbvp_restore
python infrastructure/scripts/db_backup.py drop --target-db sl_dlrbvp_restore
```

The tool refuses to write dumps inside the repository and refuses to restore over the live
database unless `--replace --replace-live-database` is given (the destructive demo reset,
`docs/prototype/DEMO-GUIDE.md`). `--quiesce` restarts only the writer containers
(`up -d --no-deps --no-recreate`); it never re-runs `db-migrate`.

After rebuilding the API image, re-create the one-shot migration container too, so it is
not left on an older image (PR1-M10 finding F10):

```powershell
docker compose --profile core up --no-deps --force-recreate db-migrate
```

---

## 7. Mobile development

One shared React Native + TypeScript app for Android and iOS (ADR-0001). Android is the
PR1 hands-on validation platform; iOS parity is maintained in code and configuration
(ADR-0011).

```powershell
pnpm --filter @sl-dlrbvp/mobile typecheck
pnpm --filter @sl-dlrbvp/mobile lint
pnpm --filter @sl-dlrbvp/mobile test
pnpm mobile:start          # Metro
pnpm mobile:android        # requires Android Studio / a connected device
```

To check the bundle without a device or emulator:

```powershell
cd apps/mobile
npx react-native bundle --platform android --dev false --entry-file index.js --bundle-output ../../tmp-android.bundle
```

### Reaching the API from the device

Host resolution differs per platform, which is why `src/config/env.ts` branches on
`Platform.OS`:

| Target | API base URL |
|---|---|
| Android emulator | `http://10.0.2.2:8000` |
| iOS simulator | `http://localhost:8000` |
| Physical device | Your machine's LAN IP, e.g. `http://192.168.1.20:8000` — edit `src/config/env.ts` |

Before adding any mobile dependency, record its two-platform check in
`apps/mobile/docs/DEPENDENCIES.md` (ADR-0011 constraint 4).

---

## 8. Common operations

| Task | Command |
|---|---|
| Stop, keep data | `docker compose --profile core down` |
| Stop, destroy data | `docker compose --profile core down -v` |
| Follow logs | `docker compose --profile core logs -f` |
| Logs for one service | `docker compose --profile core logs -f api` |
| Rebuild one service | `docker compose --profile core up -d --build api` |
| Database shell | `docker compose --profile core exec postgis psql -U sl_dlrbvp_app -d sl_dlrbvp` |

---

## 9. Troubleshooting

**A host port is already in use.** Every port is configurable in `.env`
(`API_HOST_PORT`, `WEB_HOST_PORT`, `POSTGRES_HOST_PORT`, `KEYCLOAK_HOST_PORT`,
`S3_HOST_PORT`). Change it and re-run `up -d`.

**`POSTGRES_PASSWORD is required`.** You have no `.env`. See step 2.

**Keycloak restarts repeatedly.** It needs its database, created by `keycloak-db-init`.
Check `docker compose --profile core logs keycloak-db-init`; it should have exited 0.

**`object_storage` reports down.** Usually `S3_ACCESS_KEY`/`S3_SECRET_KEY` in `.env` not
matching `infrastructure/docker/objectstore/s3-config.json`. Fix both, then
`docker compose --profile core up -d --force-recreate objectstore api`.

**`pnpm install` fails with "Access is denied" renaming a staging directory.** A Windows
file lock, usually antivirus or an editor indexing `node_modules`. Re-run the install.

**Metro cannot resolve `@sl-dlrbvp/*`.** Metro does not follow symlinks or look outside
the project root by default. `apps/mobile/metro.config.js` sets `watchFolders` and
`nodeModulesPaths` for the workspace; if you changed it, that is the cause.

**A Docker build cannot reach the npm or PyPI registry.** Check proxy settings in Docker
Desktop. The API and web images install dependencies at build time.

**`identity_usable` reports down.** Run `docker compose --profile core up keycloak-init`
and read its output. If it reports missing client scopes, the realm was built from an older
import file — rebuild the realm as described above. The read-only
`keycloak-diagnose` service shows the effective configuration.

**Login redirects to Keycloak and then fails.** Check that `KEYCLOAK_WEB_CLIENT_SECRET` in
`.env` matches what provisioning applied; re-running `keycloak-init` reapplies it. Also
confirm `WEB_SESSION_SECRET` is set, or the portal cannot sign its session cookie.

**`database_schema` reports down.** The API code and `alembic_version` do not agree. Rebuild
and run the one-shot migration service: `docker compose --profile core build api`, then
`docker compose --profile core up --no-deps --force-recreate db-migrate`, then recreate
API. Never fix this by manually creating or altering schema objects.

**`db-seed` refuses to run.** It runs only against a database with
`prototype_marker.is_prototype = true`; do not bypass this guard. On a fresh Compose volume,
the PostGIS init script creates that marker before `db-migrate`/`db-seed` run.

**Parcel geometry is rejected as out of zone.** PR1 measures only the configured UTM 28N
longitude band. Check the geometry centroid and `GIS_MEASUREMENT_*` settings. Do not change
the request to EPSG:32629; nationwide multi-zone handling is deferred under ADR-0009.

**Sign-in loops back to the sign-in page.** PR1 LIMITATION: the web session store is
process-local memory, valid only for the single-process prototype deployment, so
restarting the web container invalidates every session. Sign in again. Never run more than
one web instance against it (`docs/security/SESSION-STORE.md`).

**`pnpm health` says no Python interpreter was found.** Install Python 3.10+ and make sure
`python3` (Linux/macOS/WSL) or `python` / `py` (Windows) is on `PATH`.
