# Phase 8 development runbook

2026-09-27. Synthetic loopback development. Read [contracts](registration-api-and-security.md), [migration dictionary](data-dictionary.md) and [validation/handoff](traceability-and-handoff.md). Preserve database and identity `.runtime` directories, all retained test databases, the named volume, realm and context keys. Fabric is unchanged.

## Upgrade the preserved environment

Use the existing Python 3.14.7 environment, locked dependencies, PostgreSQL 18.6/PostGIS 3.6.4 image and Keycloak 26.7.4 profile. No package, image or dependency version changes are required.

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py up
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py migrate
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py up
```

`up` provisions the restricted NOLOGIN registration function owner while preserving credentials and databases. Run it before migration on a host without that role. `migrate` applies forward 0009–0011: registration tables/functions/role revision 3; a qualified task-column correction; and proof-schema visibility for the internal read-only link check. Applied migrations 0001–0008 remain unchanged. The corrections preserve 0009/0010 already applied to retained development test databases. No destructive downgrade exists.

No person, user grant, legal profile, document verification or accepted survey is seeded in the normal database. A real institution must validate rules and evidence before a future reviewed migration could enable real registration. Synthetic profiles cannot be promoted by editing existing history or passing an API flag.

## Run and inspect the API

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --env-file ../../infrastructure/development/identity/.runtime/api.env --no-access-log --no-proxy-headers
```

Use the Phase 6 environment with required live introspection. Startup never migrates. Readiness requires `0011_registration_proof_read` and an API role without owner/guard/identity/GIS/registration membership. Development OpenAPI is at `/docs`; anonymous applications return 401. Normal development has no registration profiles or accepted evidence; this is deliberate, not a reason to insert invented approvals into it.

Use explicit sealed role revision 3 via independently reviewed identity change requests. Earlier revisions retain their old powers. The applicant can submit/revise/withdraw an attributed assisted draft. Officer review and final approval require different canonical humans. See the action table for required fields and guards.

## Run acceptance

From the repository root:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py test --tb=short
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py test-registration
.\apps\api\.venv\Scripts\python.exe -m ruff check --config apps/api/pyproject.toml apps/api infrastructure/development
.\apps\api\.venv\Scripts\python.exe -m pip check
```

For focused diagnosis, append a pytest path/filter, for example `test tests/test_registration.py -x --tb=short`. Each run retains fresh synthetic databases. Registration tests use a separate database from Phase 7's deliberately unsupported accepted-boundary fixtures; final registration correctly fails closed when a complete common frame cannot be established. No test database is dropped.

`test-registration` verifies the existing realm, creates six synthetic Keycloak users, performs real authorization-code/PKCE login and MFA, and starts a temporary API on **58008**. It uses a new migrated test database. Bootstrap fixture actors/evidence are explicitly synthetic; the final approver obtains revision-2 then revision-3 powers through actual independent HTTP review. The harness tests old-role denial, the registration lifecycle, immutable history, replay and current revocation. Provider and survey records are administrator fixtures, not cryptographic or institutional acceptance. Actual external-check/signature ingestion belongs to later reviewed interfaces.

Reports contain `passed:true`, a retained database name and explicit evidence limitations. User credentials and reports remain only in protected ignored identity `.runtime`; no token/password/form is printed. OTP anti-reuse may wait for the next 30-second interval. The temporary API stops automatically, and realm users are retained for diagnosis. Pending proof/certificate/notification jobs are expected; no external consumer is run.

From `apps/api`, `python -m scripts.smoke` with its `.venv` interpreter checks real HTTP startup, readiness, anonymous route protection and OpenAPI on port 58005, then stops the temporary API. Use the Phase 6/7 runbooks for their independent preserved checks.

## Safe stop and recovery

Stop any API, then stop Keycloak before its shared PostgreSQL service:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py stop
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py stop
```

For the preservation check: stop Keycloak; run database `verify-preservation`; resume Keycloak with `up`; run identity `verify-preservation`. Do this without concurrent test sessions. These commands preserve database identity, context keys, credentials, realm/client IDs and signing keys. Do not reset, recreate the realm, drop databases, use `down -v` or regenerate Fabric credentials/genesis. Repeated upgrade and normal restart do not validate coordinated backup restore. Cross-store recovery, worker fencing and reconciliation of adverse state remain release gates.
