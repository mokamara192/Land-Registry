# Phase 7 development runbook

2026-09-27. Synthetic loopback development only. Read [contracts](parcel-api-and-security.md), [decisions](../adr/phase-7-decisions.md) and [validation](traceability-and-handoff.md). Preserve both protected `.runtime` directories and the named database volume. No reset, destructive downgrade, realm recreation or credential rotation is part of this phase.

## Resume and apply reviewed additions

Use the existing Python 3.14.7 environment, hash-pinned dependency lock, PostgreSQL 18.6/PostGIS 3.6.4 container and Keycloak 26.7.4 profile. No package or image change is required. From the repository root in PowerShell:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py up
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py migrate
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py up
```

`up` verifies existing roles/credentials and provisions the new GIS NOLOGIN role if absent. `migrate` applies reviewed 0007/0008, preserving 0001–0006. It adds private preparation tables/guards, versioned role definitions and the root draft pointer, then corrects spatial operator qualification through 0008. It does not seed citizens, authority grants, accepted surveys or legal policies. `migrate` must follow `up` on a host that does not yet have the GIS role. Repeating upgrade is safe; editing applied revisions is not. API startup never migrates.

## Run the API

Use the Phase 6 environment with live introspection, not the historical Phase 5 environment:

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --env-file ../../infrastructure/development/identity/.runtime/api.env --no-access-log --no-proxy-headers
```

Readiness requires revision `0008_parcel_spatial_resolution` and the restricted API role with no GIS/identity/owner/guard membership. Development OpenAPI is at `/docs`. Anonymous parcel/map calls return 401; unmapped or ungranted identities return 403. The normal development database remains unseeded with real authority. Use the harness below for a complete synthetic scenario.

Assign the exact sealed role revision 2 through independently reviewed identity requests; do not add permissions to old role rows or grant them using JWT labels. A current scoped policy, sealed evidence manifest, active canonical human and fresh OTP are required for draft mutation. Registration/acceptance is closed even when draft permissions exist. Do not insert invented survey/decision metadata into the normal database to bypass that boundary.

## Executable checks

From the repository root:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py test
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py test-parcels
.\apps\api\.venv\Scripts\ruff.exe check --config apps/api/pyproject.toml apps/api infrastructure/development
.\apps\api\.venv\Scripts\python.exe -m pip check
```

The database suite creates and retains a new `dlrbvp_test_*` database. Administrator fixtures are restricted to isolated tests; API operations use the restricted application role and transaction-bound signed context. Accepted-record fixtures test read presentation and denial of mutations only; their invented metadata is not survey or legal acceptance. The spatial-index test uses a populated geometry grid and actual EXPLAIN ANALYZE without disabling sequential scans. This demonstrates the index path, not a nationwide latency SLA.

`test-parcels` reuses the maintained Phase 6 live harness. It creates synthetic Keycloak users with actual login/OTP, maps/provisions the test officer through independent HTTP review, proves revision 1 does not acquire parcel powers, explicitly assigns revision 2, then exercises create/read/edit, duplicate detection, maps, scope denial, retirement, history, replay and revocation. A valid session cannot bypass a revoked registry grant. It runs a temporary Uvicorn server on **58006**; do not run it simultaneously with `test-registry`. OTP anti-reuse can require waiting for the next 30-second interval. Expected report has `passed:true` and the retained test database name. Credentials/reports remain only in the ignored protected identity `.runtime`; no token/password is printed. The temporary server stops automatically.

Use the [Phase 6 runbook](../phase-6/development-runbook.md) for independent OIDC/session/logout checks. Bodies, coordinates, evidence, tokens and query parameters are excluded from normal request logs. Do not add them when investigating a failed spatial request.

## Safe stop and recovery

Stop the API, then Keycloak, then the database:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py stop
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py stop
```

The database service also hosts Keycloak's separate database. Both commands preserve data and credentials; Fabric is separate. For a preserving restart check while no concurrent identity test runs, stop Keycloak first, run the database `verify-preservation` command, resume Keycloak with `up`, then run identity `verify-preservation`. Do not use `down -v`, drop retained test databases, reset keys, or regenerate existing state. Normal restart preservation does not validate backup restoration. Coordinated restore of identity, receipts, draft history, audit and later legal/proof state remains an operational gate.
