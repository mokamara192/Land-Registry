# Phase 6 development runbook

2026-09-26. Synthetic loopback development only. Read [ADR-023–ADR-025](../adr/phase-6-decisions.md) and [acceptance/handoff](traceability-and-handoff.md) before operating this profile. Preserve the database volume and both database/identity `.runtime` directories. Do not reset realms, rotate passwords in place, delete volumes, or repeat first-time bootstrap against lost credentials.

## Prerequisites and reviewed versions

Use the existing Python 3.14.7 environment and 37-package hashed lock from [Phase 5](../phase-5/development-runbook.md). No Python dependency was added for Phase 6. Docker Desktop must be available. PostgreSQL 18.6/PostGIS 3.6.4 remains in its existing pinned container; Keycloak owns a separate `dlrbvp_keycloak_dev` database and cannot connect to registry databases through its dedicated database login.

Keycloak **26.7.4**, Linux amd64, is pinned to `sha256:82a77884f3af238beab1e7afd63b5f530e1b5c0590bd7aa60b40a40463e29b2c`. The [version record](../../infrastructure/development/identity/versions.json) records the reviewed release and PostgreSQL compatibility sources. Digest pinning is separate from production vulnerability/provenance acceptance. See the official [release](https://www.keycloak.org/2026/09/keycloak-2674-released), [database support](https://www.keycloak.org/server/db), and [temporary bootstrap service account](https://www.keycloak.org/server/bootstrap-admin-recovery) documentation.

## Resume and migrate

Run from the repository root in PowerShell. `up` preserves state; `migrate` applies reviewed forward revisions 0005/0006 to the isolated registry database. API startup never applies migrations.

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py up
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py migrate
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py up
```

For a realm created during the interrupted Phase 6 implementation, run the reviewed preserving correction once before `up` verification if drift is reported:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py configure
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py verify
```

`configure` requires the existing realm operator. It makes the copied Conditional 2FA flow and OTP mandatory, disables unused alternatives, updates authenticator AMR configuration by ID, defines category labels, and enables assigned service-account role scope. It never resets accounts or keys. `verify` checks the actual graph, clients, callbacks, PKCE, token mappers, revocation-service role and realm policy. Keycloak masks authenticator configuration values in administrative reads; the live harness verifies their signed AMR output separately. A verification failure is a stop for inspection, not permission to recreate state.

The local Keycloak login endpoint is `http://localhost:8080/realms/sl-dlrbvp-dev`. It is accessible only through loopback publishing. The realm operator is a confidential service identity; there is no committed administrator password. Its protected credential has broad authority within this synthetic realm. The separate revoker has `manage-users` only; fine-grained production service custody remains a gate. Successful bootstrap disables the temporary master bootstrap client. Lost operator/bootstrap state requires recovery review, never enabling a new master administrator blindly.

## Start the API

The Phase 6 environment file enables mandatory live token introspection. The preserved Phase 5 environment is historical and is insufficient for this phase's API.

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --env-file ../../infrastructure/development/identity/.runtime/api.env --no-access-log --no-proxy-headers
```

`/health/live` and `/health/ready` return 200 after migrations; readiness checks the database revision/runtime role, not all dependencies. Protected endpoints additionally require a current Keycloak session and local identity/grants. Development OpenAPI is at `/docs`. Authentication still succeeds at Keycloak for an unmapped account, but the registry returns 403 until reviewed provisioning maps it to an existing canonical Person. No real user grants or policy are seeded in the normal development database.

## Validation and reconciliation

From the root:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py test
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py test
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py test-registry
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py reconcile
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py verify-preservation
.\apps\api\.venv\Scripts\ruff.exe check --config apps/api/pyproject.toml apps/api infrastructure/development/database infrastructure/development/identity
.\apps\api\.venv\Scripts\python.exe -m pip check
```

The database suite creates and retains a fresh `dlrbvp_test_*` database. The protocol suite creates new synthetic accounts, enrolls OTP through Keycloak's actual required-action UI, and tests both clients without printing passwords, OTP secrets, authorization codes or tokens. It waits up to one 30-second interval between uses because OTP codes cannot be reused. Expect several minutes. Its form harness handles Keycloak's Secure localhost cookies explicitly for loopback HTTP; this is not production browser, native UI, or TLS acceptance. State, issuer, nonce, trusted form destinations, signatures, audience, PKCE, refresh reuse and logout are checked.

`test-registry` starts a temporary loopback Uvicorn server on port 58006, uses actual tokens, applies reviewed commands through HTTP and the restricted API database role, and reconciles logout with the separate worker. Only its isolated test database receives synthetic privileged fixture records. Fixture evidence is metadata, not verified institutional documentation. Credentials and reports remain in ignored protected `.runtime` files; test servers stop automatically. Existing ad hoc root probe files from the interrupted session are preserved and explicitly ignored; use the maintained harness instead.

`reconcile` processes at most one due logout job in the normal development database. Outcomes are `IDLE`, `SUCCEEDED`, `RETRY_REQUIRED`, `RECONCILIATION_REQUIRED`, or `LEASE_LOST`. A retry is due after 60 seconds; generation/owner/expiry checks fence completion. Investigate reconciliation-required jobs against the configured issuer and subject; never mark success manually as an operational shortcut. There is no scheduler or production daemon deployment in this phase. A later worker scheduler must invoke this boundary with bounded retries/monitoring.

For real HTTP smoke checks:

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m scripts.smoke
```

## Safe stop, preservation and recovery

`verify-preservation` stops/resumes only Keycloak and compares realm/client IDs, public signing keys, user count and private runtime file bytes. Run it while no other identity test or operator changes the realm. This tests a normal restart, not backup restoration. Keep a separate encrypted database/credential backup and rehearse recovery before pilot. Restore registry deny/cutoff/audit state and IAM session/key state consistently; keep sensitive operations closed until reconciliation.

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py stop
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py stop
```

Stop the API first. The database is shared by this local IAM profile, so stop Keycloak before the database. These commands retain all volumes, databases, users, credentials and keys. Fabric has its own runbook; these commands do not operate it. No service is exposed or deployed beyond local development.
