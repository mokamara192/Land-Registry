# Phase 5 development runbook

Current continuation: use the [Phase 6 runbook](../phase-6/development-runbook.md) for IAM and current API startup. This dated Phase 5 dependency/database record is preserved; its original API environment lacks the now-required introspection credential configuration.

2026-09-24. [Index](README.md). Run from `C:\Digital Land Registry` in PowerShell unless a command changes directory. This profile uses only synthetic data and a separate Docker project; it does not start or change Fabric.

## Validated environment

Python 3.14.7 on Windows x64; FastAPI 0.141.1, Pydantic 2.13.5, SQLAlchemy 2.0.54, Alembic 1.20.0, Psycopg 3.3.6, PyJWT 2.15.0, cryptography 50.0.1, HTTPX 0.28.1, Uvicorn 0.53.0, pytest 9.1.1, Ruff 0.16.8. [Resolved dependencies and installed hashes](dependencies.json); [complete hashed lock](../../apps/api/requirements.lock). All 37 installed packages have compatible wheels; `pip check` and a full hash-required installation dry-run passed. Other application deployment platforms need their own validation.

The Linux/amd64 image is `postgis/postgis:18-3.6@sha256:60f6ad1d21ea86a67d47780b9a0d1e1d200500f62b19293fa834d0dea80b8677`. Actual runtime: PostgreSQL 18.6, PostGIS 3.6.4, GEOS 3.14.1, PROJ 9.8.1 with network lookup disabled. The image reports GEOS/PROJ compiled against earlier compatible library versions; foundation schema/queries pass, but cadastral transformation/accuracy acceptance remains DBI-10/11. No authoritative CRS or national survey tolerance is selected.

The official image documents PostgreSQL 18's `/var/lib/postgresql` volume location. This profile pins its manifest digest and uses that location. [Official PostGIS image](https://github.com/postgis/docker-postgis). Python compatibility was checked against exact PyPI metadata and the FastAPI release record before installation. [FastAPI release notes](https://fastapi.tiangolo.com/release-notes/). Version/hash validation is not a completed vulnerability, provenance or production supply-chain review.

## Install and start

The existing workspace already contains the validated `.venv`; create it only when absent. Installation changes only this project virtual environment. Review the lock before updates.

```powershell
python -m venv apps/api/.venv
apps/api/.venv/Scripts/python.exe -m pip install --require-hashes --only-binary=:all: -r apps/api/requirements.lock
apps/api/.venv/Scripts/python.exe infrastructure/development/database/dev.py up
apps/api/.venv/Scripts/python.exe infrastructure/development/database/dev.py migrate
apps/api/.venv/Scripts/python.exe infrastructure/development/database/dev.py status
```

`up` starts only `sl-dlrbvp-foundation-dev`, publishes PostgreSQL on `127.0.0.1:55432`, provisions separate roles and creates `dlrbvp_foundation_dev` with PostGIS/pgcrypto. It waits for authenticated TCP readiness as well as container health. `migrate` uses the separate migrator, upgrades the reviewed revisions, then provisions the local context key. It seeds no users, grants, legal policy or registry records. Running it again does not rotate credentials or erase data.

The helper generates random credentials and a context key in ignored `infrastructure/development/database/.runtime`. On Windows it restricts inherited file access and grants the custodian/SYSTEM access; local administrators retain their operating-system powers. It uses restrictive modes on other hosts, which are not validated here. Keep `.runtime` together with the database volume; never paste its contents into chat or source control. Compose uses a password file, and passwords are not command-line arguments.

If the Compose fingerprint changes, credentials are missing beside an existing volume, or role privileges drift, the helper refuses to reset/adopt the state. Investigate and perform a reviewed preservation/migration step. Do not delete `.runtime`, recreate its key beside an existing database, run `down -v`, or run a destructive downgrade as a troubleshooting shortcut.

## Run the API

```powershell
Set-Location apps/api
.venv/Scripts/python.exe -m uvicorn app.main:create_app --factory --env-file ../../infrastructure/development/database/.runtime/api.env --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers
```

Expected: `/health/live` and `/health/ready` return 200; `/docs` shows the foundation contracts. `/api/v1/auth/me` and `/api/v1/admin/health` return 401 without an access token. The generated issuer/JWKS settings point to the intended local Keycloak realm, which is **not deployed in Phase 5**. A real authenticated request needs the configured issuer and a provisioned active local user; a signed token alone never creates a user or grants authority. Tests use ephemeral RSA keys and an in-memory JWKS transport, never a development authentication bypass.

Readiness checks the database, migration head and safe runtime role. It does not assert Keycloak, object storage, Fabric, legal workflows or public certificate availability. Staging/production settings require HTTPS OIDC and `sslmode=verify-full` database TLS; deployment certificates, hostnames, custody and readiness orchestration still need environment validation.

Stop the API with Ctrl+C. A short automated live-server check starts on loopback port 58005 and stops itself:

```powershell
# From apps/api
.venv/Scripts/python.exe -m scripts.smoke
```

## Validate and stop safely

```powershell
# From repository root
apps/api/.venv/Scripts/python.exe infrastructure/development/database/dev.py test
apps/api/.venv/Scripts/python.exe -m ruff check --config apps/api/pyproject.toml apps/api infrastructure/development/database
apps/api/.venv/Scripts/python.exe -m pip check
apps/api/.venv/Scripts/python.exe infrastructure/development/database/dev.py verify-preservation
apps/api/.venv/Scripts/python.exe infrastructure/development/database/dev.py stop
```

`test` creates a uniquely named `dlrbvp_test_*` database, applies all migrations from zero and runs unit/HTTP/PostgreSQL tests. Fixtures contain synthetic policy/account/evidence metadata only; no evidence-provider success is claimed. Test databases are retained for inspection, so repeated runs consume disk until an explicitly reviewed disposal step. Running pytest directly without the test environment skips database tests; that is not equivalent to the helper's full suite.

`verify-preservation` stops/resumes only this database, repeats the migration and compares database identity, context keys and all existing credential files without printing secrets. `stop` retains the named volume and every credential. `up` resumes the same state. There is no reset, drop-database, volume-delete or automatic credential-regeneration command. Backup/restore, production secret rotation, load/failure testing and platform hardening remain explicit gates.

One upstream test-tool warning remains: Starlette 1.7 deprecates its HTTPX TestClient compatibility path in favor of HTTPX2. The pinned path still passes; production JWKS HTTP uses HTTPX directly. Review the test-client migration alongside the next dependency update rather than adding an unvalidated runtime package.
