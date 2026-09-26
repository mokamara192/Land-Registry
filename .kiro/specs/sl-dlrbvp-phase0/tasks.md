# Implementation Plan: SL-DLRBVP Phase 0 — Foundational Scaffolding

## Overview

This task list covers the complete foundational scaffolding for the Sierra Leone Digital Land Registry & Blockchain Verification Platform. Phase 0 establishes every structural, infrastructure, and tooling layer that all subsequent implementation phases (Phases 1–24) build upon. No business logic is implemented here — only the skeleton that makes the system buildable, runnable, and testable from day one.

The monorepo root is `sl-land-registry/`. All file paths in tasks are relative to that root unless stated otherwise.

Languages in use:
- **Backend API**: Python 3.12 + FastAPI
- **Web frontend**: TypeScript + Next.js 14 (App Router)
- **Mobile**: TypeScript + Bare React Native
- **Chaincode**: Go 1.21
- **Shared packages**: TypeScript

---

## Tasks

- [ ] 1. Initialize monorepo root and workspace tooling
  - Create the `sl-land-registry/` root directory with top-level `package.json` configured for npm workspaces referencing `apps/web`, `apps/mobile`, `packages/shared-types`, and `packages/validation`
  - Create root `turbo.json` (or npm workspace scripts) with pipeline tasks: `build`, `lint`, `test`, `type-check`
  - Add root `.gitignore` covering node_modules, Python venvs, `.env` files, build artifacts, Fabric crypto material, and IDE folders
  - Add root `.editorconfig` enforcing UTF-8, LF line endings, 2-space indent for TS/JS and 4-space for Python
  - Create root `README.md` with: project name, tagline, architecture summary, repository map, and quick-start instructions (≥ 200 words, referencing each app)
  - _Requirements: 27.1, 27.2, 27.3_

  - [ ] 1.1 Create monorepo directory skeleton
    - `mkdir -p apps/web apps/mobile apps/api blockchain/network blockchain/chaincode blockchain/scripts packages/shared-types packages/validation packages/ui infrastructure/docker/dockerfiles infrastructure/kubernetes/base infrastructure/kubernetes/overlays/staging infrastructure/kubernetes/overlays/production infrastructure/nginx infrastructure/observability/prometheus infrastructure/observability/grafana infrastructure/observability/loki docs/architecture docs/api docs/database docs/blockchain docs/deployment docs/guides scripts .github/workflows`
    - Verify every directory exists with a `.gitkeep` placeholder where no files are yet present
    - _Requirements: 27.1_

  - [ ]* 1.2 Configure Husky pre-commit hooks and lint-staged
    - Install `husky` and `lint-staged` as root dev dependencies
    - Configure `.husky/pre-commit` to run `lint-staged` on staged TypeScript/JavaScript files (ESLint + Prettier) and staged Python files (ruff format check)
    - Add `lint-staged` configuration to root `package.json`
    - _Requirements: 27.2_

- [ ] 2. Shared TypeScript tooling and packages
  - [ ] 2.1 Configure root TypeScript and linting
    - Create root `tsconfig.base.json` with strict mode, `target: ES2022`, `moduleResolution: bundler`, and path alias support
    - Create root `.eslintrc.js` with `@typescript-eslint/recommended`, `eslint-plugin-import`, and `eslint-plugin-react` rules
    - Create root `prettier.config.js` with `singleQuote: true`, `trailingComma: 'all'`, `printWidth: 100`
    - _Requirements: 27.2_

  - [ ] 2.2 Create `packages/shared-types` package
    - Initialize `packages/shared-types/package.json` with name `@sl-dlr/shared-types`, version `0.1.0`, `exports` map for ESM + CJS
    - Create `packages/shared-types/src/parcel.ts`: export TypeScript interfaces `Parcel`, `ParcelGeometry`, `ParcelStatus`, `TenureType`, `LandUseType`
    - Create `packages/shared-types/src/application.ts`: export `LandRegistrationApplication`, `ApplicationStatus`, `ApplicationStateHistory`
    - Create `packages/shared-types/src/survey.ts`: export `Survey`, `SurveyStatus`, `GPSPoint`, `SurveyAccuracy`
    - Create `packages/shared-types/src/ownership.ts`: export `OwnershipInterest`, `OwnershipType`
    - Create `packages/shared-types/src/certificate.ts`: export `Certificate`, `CertificateStatus`, `VerificationResult`
    - Create `packages/shared-types/src/user.ts`: export `User`, `UserRole`, `Person`
    - Create `packages/shared-types/src/api.ts`: export `ApiResponse<T>`, `PaginatedResponse<T>`, `ErrorResponse`, `PaginationMeta`, `CorrelationId`
    - Create `packages/shared-types/src/index.ts` re-exporting all above
    - Create `packages/shared-types/tsconfig.json` extending root base
    - _Requirements: 27.1, 28.2_

  - [ ]* 2.3 Write type-level tests for shared-types
    - Use `tsd` or `expect-type` to assert that `ApiResponse<Parcel>` satisfies the expected shape
    - Assert `PaginatedResponse<Certificate>` includes `pagination` field matching `PaginationMeta`
    - _Requirements: 28.2_

  - [ ] 2.4 Create `packages/validation` package
    - Initialize `packages/validation/package.json` with name `@sl-dlr/validation`, peer dependency on `zod ^3`
    - Create `packages/validation/src/parcel.ts`: Zod schema `ParcelSubmissionSchema` validating GeoJSON polygon, area ≥ 1 m², min 4 coordinate points, coordinates within Sierra Leone bounding box (~−14°W to −9°W, 6°N to 10°N)
    - Create `packages/validation/src/application.ts`: Zod schema `ApplicationSubmissionSchema` with required fields, file reference array, parcel reference
    - Create `packages/validation/src/survey.ts`: Zod schema `SurveySubmissionSchema` with GPS accuracy metadata, digital signature field, photo references
    - Create `packages/validation/src/index.ts` re-exporting all schemas
    - _Requirements: 23.4, 6.3, 17.4_

  - [ ]* 2.5 Write unit tests for validation schemas
    - Test `ParcelSubmissionSchema` rejects self-intersecting geometry placeholder, coordinates outside Sierra Leone, and area < 1 m²
    - Test `SurveySubmissionSchema` rejects missing digital signature
    - _Requirements: 23.4_

- [ ] 3. Backend API — Python FastAPI project initialization
  - [ ] 3.1 Initialize Python project with Poetry
    - Create `apps/api/pyproject.toml` with project name `sl-dlr-api`, Python `^3.12`, and dependencies: `fastapi[standard]^0.111`, `pydantic^2.7`, `pydantic-settings^2.3`, `sqlalchemy^2.0`, `asyncpg^0.29`, `alembic^1.13`, `python-jose[cryptography]^3.3`, `python-keycloak^3.9`, `structlog^24.1`, `prometheus-fastapi-instrumentator^7.0`, `celery[redis]^5.4`, `httpx^0.27`, `shapely^2.0`, `python-multipart^0.0.9`
    - Add dev dependencies: `pytest^8`, `pytest-asyncio^0.23`, `pytest-cov^5`, `hypothesis^6.100`, `httpx^0.27` (for `TestClient`), `factory-boy^3.3`, `ruff^0.4`
    - Create `apps/api/.env.example` documenting all required environment variables: `DATABASE_URL`, `REDIS_URL`, `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `KEYCLOAK_SERVER_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`, `KEYCLOAK_CLIENT_SECRET`, `FABRIC_PEER_ENDPOINT`, `SECRET_KEY`, `ENVIRONMENT`, `LOG_LEVEL`, `CORS_ORIGINS`
    - _Requirements: 26.3, 27.4, 17.12_

  - [ ] 3.2 Create FastAPI project structure
    - Create `apps/api/app/__init__.py`
    - Create `apps/api/app/main.py` instantiating the FastAPI app with: title "SL-DLRBVP API", version "0.1.0", OpenAPI URL `/api/openapi.json`, docs URL `/api/docs` (disabled in production via env flag), and include all domain routers under `/api/v1`
    - Create `apps/api/app/core/__init__.py`
    - Create `apps/api/app/core/config.py` with a `pydantic_settings.BaseSettings` subclass reading all env vars; include `model_config = SettingsConfigDict(env_file=".env")` and a `get_settings()` lru_cache function
    - Create all domain package directories with `__init__.py`: `app/domains/parcel/`, `app/domains/survey/`, `app/domains/application/`, `app/domains/ownership/`, `app/domains/certificate/`, `app/domains/encumbrance/`, `app/domains/dispute/`, `app/domains/document/`, `app/domains/notification/`, `app/domains/admin/`, `app/domains/verification/`
    - Create all integration directories: `app/integrations/blockchain/`, `app/integrations/minio/`, `app/integrations/gis/`, `app/integrations/adapters/`
    - Create `app/workers/` directory
    - _Requirements: 26.3, 27.1, 28.1_

  - [ ] 3.3 Implement core database session and connection
    - Create `apps/api/app/core/database.py` with: async SQLAlchemy engine using `asyncpg` driver, `AsyncSession` factory, `get_db()` FastAPI dependency yielding a session, and `Base` declarative base class
    - Configure connection pool: `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`
    - Create `apps/api/app/core/models.py` with `TimestampMixin` (adds `created_at`, `updated_at` columns with server defaults) and `UUIDPrimaryKeyMixin` (UUID PK using `gen_random_uuid()`)
    - _Requirements: 26.4, 19.4_

  - [ ] 3.4 Configure structured logging and correlation ID middleware
    - Create `apps/api/app/core/logging.py` configuring `structlog` with JSON renderer in production and console renderer in development; bind `correlation_id`, `environment`, and `service_name` to every log entry
    - Create `apps/api/app/core/middleware.py` with `CorrelationIDMiddleware`: reads `X-Correlation-ID` from incoming request headers, generates a UUID v4 if absent, stores in request state, and adds it to every response header
    - Register middleware in `main.py`
    - _Requirements: 17.10, 22.1, 28.4, 29.3_

  - [ ] 3.5 Implement error handlers and standard response schemas
    - Create `apps/api/app/core/errors.py` defining: `SLDLRException` base class, and domain-specific subclasses: `ParcelOverlapError`, `AuthInsufficientRoleError`, `ResourceNotFoundError`, `WorkflowTransitionError`, `BlockchainAnchorError`, `DocumentTamperError`; each carries `error_code`, `message`, and optional `details`
    - Create `apps/api/app/core/responses.py` with Pydantic v2 models: `SuccessResponse[T]`, `ErrorResponseBody`, `PaginatedSuccessResponse[T]`, matching the standard format from the design (`success`, `data`, `pagination`, `correlationId`, `error`)
    - Register FastAPI exception handlers in `main.py` for `SLDLRException`, `RequestValidationError`, and generic `Exception` (returns `SERVER_UNEXPECTED_ERROR` without stack trace)
    - _Requirements: 29.1, 29.2, 29.3, 29.4_

  - [ ] 3.6 Implement JWT validation middleware for Keycloak
    - Create `apps/api/app/core/auth.py` with: async JWKS fetcher caching Keycloak public keys with a 5-minute TTL using `httpx`; `validate_token(token: str) → dict` decoding and verifying the JWT signature, expiry, issuer, and audience using `python-jose`; `get_current_user(token: HTTPAuthorizationCredentials) → AuthenticatedUser` FastAPI dependency extracting user ID and roles from `realm_access.roles`; `require_roles(*roles)` dependency factory returning a 403 if none of the specified roles are present
    - Create `AuthenticatedUser` Pydantic model with `user_id: UUID`, `keycloak_id: str`, `roles: list[str]`, `email: str`
    - _Requirements: 4.10, 17.3, 26.6_

  - [ ] 3.7 Create health check and readiness endpoints
    - Create `apps/api/app/domains/health/router.py` with two endpoints:
      - `GET /api/v1/health` — returns `{"status": "ok", "version": "0.1.0"}` without auth; no DB query
      - `GET /api/v1/health/ready` — queries DB with `SELECT 1`, pings Redis, checks MinIO connectivity; returns 200 if all pass, 503 with details if any fail
    - Include these routers in `main.py` before auth middleware so infra probes work without tokens
    - _Requirements: 20.5, 26.3_

  - [ ]* 3.8 Write unit tests for core auth and error handling
    - Test `validate_token` rejects expired tokens, tokens with wrong issuer, and tokens with wrong audience
    - Test `require_roles` returns 403 when user lacks required role
    - Test `CorrelationIDMiddleware` injects a UUID when `X-Correlation-ID` is absent and echoes it when present
    - Test each `SLDLRException` subclass produces the correct `error_code` in the response body
    - _Requirements: 17.3, 29.2_

- [ ] 4. Alembic database migrations — initial schema
  - [ ] 4.1 Initialize Alembic and enable PostGIS
    - Run `alembic init apps/api/migrations` and configure `env.py` to use the async SQLAlchemy engine from `app/core/database.py`
    - Create migration `0001_enable_postgis.py`: executes `CREATE EXTENSION IF NOT EXISTS postgis` and `CREATE EXTENSION IF NOT EXISTS "pgcrypto"`
    - _Requirements: 23.1, 26.4_

  - [ ] 4.2 Create core reference tables migration
    - Create migration `0002_reference_tables.py` creating:
      - `districts` table: `id UUID PK`, `name VARCHAR(100) NOT NULL`, `code CHAR(2) UNIQUE NOT NULL`, `boundary_geom GEOMETRY(MULTIPOLYGON, 32629)`, `created_at TIMESTAMPTZ DEFAULT NOW()`
      - `chiefdoms` table: `id UUID PK`, `district_id UUID FK→districts`, `name VARCHAR(100) NOT NULL`, `boundary_geom GEOMETRY(MULTIPOLYGON, 32629)`, `created_at TIMESTAMPTZ DEFAULT NOW()`
      - GiST indexes on both `boundary_geom` columns
      - B-tree index on `districts.code`
    - _Requirements: 6.8, 23.2, 23.3_

  - [ ] 4.3 Create users and persons tables migration
    - Create migration `0003_users_persons.py` creating:
      - `persons` table: `id UUID PK DEFAULT gen_random_uuid()`, `full_name VARCHAR(200) NOT NULL`, `national_id_ref VARCHAR(100)`, `phone_encrypted TEXT`, `address_encrypted TEXT`, `created_at TIMESTAMPTZ`, `updated_at TIMESTAMPTZ`
      - `users` table: `id UUID PK DEFAULT gen_random_uuid()`, `keycloak_id UUID UNIQUE NOT NULL`, `email VARCHAR(255) UNIQUE NOT NULL`, `role VARCHAR(50) NOT NULL`, `person_id UUID FK→persons`, `created_at TIMESTAMPTZ`, `updated_at TIMESTAMPTZ`
      - B-tree indexes on `users.keycloak_id`, `users.email`, `users.role`
    - _Requirements: 4.1, 18.4_

  - [ ] 4.4 Create parcels and geometry history tables migration
    - Create migration `0004_parcels.py` creating:
      - `parcels` table with all columns from the design data model: `id UUID PK`, `official_parcel_number VARCHAR(20) UNIQUE`, `blockchain_identifier VARCHAR(50)`, `boundary_geom GEOMETRY(POLYGON, 32629) NOT NULL`, `area_sqm NUMERIC(15,4)`, `perimeter_m NUMERIC(15,4)`, `tenure_type VARCHAR(50)`, `land_use_type VARCHAR(50)`, `status VARCHAR(30) NOT NULL DEFAULT 'PENDING'`, `district_id UUID FK→districts`, `chiefdom_id UUID FK→chiefdoms`, `geometry_version INT NOT NULL DEFAULT 1`, `registered_at TIMESTAMPTZ`, `registered_by UUID FK→users`, `created_at TIMESTAMPTZ`, `updated_at TIMESTAMPTZ`
      - GiST index on `boundary_geom`; B-tree indexes on `official_parcel_number`, `status`, `district_id`
      - PostGIS CHECK constraint: `ST_IsValid(boundary_geom) AND ST_NPoints(boundary_geom) >= 4 AND ST_Area(boundary_geom) >= 1.0 AND ST_SRID(boundary_geom) = 32629`
      - `parcel_geometry_history` table: `id UUID PK`, `parcel_id UUID FK→parcels`, `boundary_geom GEOMETRY(POLYGON, 32629)`, `version_number INT`, `change_reason TEXT`, `changed_by UUID FK→users`, `created_at TIMESTAMPTZ`
      - GiST index on `parcel_geometry_history.boundary_geom`
    - _Requirements: 6.1, 6.2, 6.7, 6.10, 23.2, 23.3_

  - [ ] 4.5 Create applications and state history tables migration
    - Create migration `0005_applications.py` creating:
      - `land_registration_applications` table: all columns from design; ENUM type for `status` with all 14 states: `DRAFT, SUBMITTED, UNDER_REVIEW, SURVEY_REQUIRED, SURVEY_COMPLETED, DOCUMENT_VERIFICATION, PUBLIC_NOTICE, OBJECTION_RECEIVED, AWAITING_APPROVAL, APPROVED, REJECTED, REGISTERED, SUSPENDED, CANCELLED`
      - `application_state_history` table: `id UUID PK`, `application_id UUID FK`, `from_state VARCHAR(30)`, `to_state VARCHAR(30)`, `transitioned_by UUID FK→users`, `notes TEXT`, `created_at TIMESTAMPTZ`
      - B-tree indexes on `applications.status`, `applications.applicant_id`, `applications.assigned_officer_id`, `applications.parcel_id`
      - BRIN index on `applications.created_at`
    - _Requirements: 5.1, 5.3, 22.3_

  - [ ] 4.6 Create surveys, ownership, certificates, encumbrances tables migration
    - Create migration `0006_core_domain_tables.py` creating:
      - `surveys` table from design model; `captured_geom GEOMETRY(POLYGON, 32629)`; GiST index on geometry
      - `ownership_interests` table from design model; CHECK `interest_percentage > 0 AND interest_percentage <= 100`; B-tree index on `(parcel_id, end_date)` for active-interest queries
      - `certificates` table from design model; `qr_token CHAR(32) UNIQUE`; ENUM for `status`: `ACTIVE, REVOKED, SUPERSEDED, SUSPENDED`
      - `encumbrances` table from design model; ENUM for `encumbrance_type`: `MORTGAGE, LEASE, COURT_RESTRICTION, CAVEAT, GOVERNMENT_RESTRICTION, DEVELOPMENT_RESTRICTION, OTHER`
    - _Requirements: 8.1, 8.2, 8.4, 9.1, 11.1_

  - [ ] 4.7 Create disputes, documents, blockchain events, audit log, notifications tables migration
    - Create migration `0007_remaining_tables.py` creating:
      - `disputes` table from design model; ENUM for `dispute_type` and `status`
      - `documents` table from design model; enforce `version_number >= 1`
      - `blockchain_events` table from design model; ENUM for `status`: `PENDING, CONFIRMED, FAILED, RETRYING`
      - `audit_log` table with BRIN index on `created_at`; partitioned by month (`PARTITION BY RANGE (created_at)`) with initial partition for current and next month
      - `notifications` table from design model
      - Grant-level comment on `audit_log`: enforce in a subsequent migration that `sl_dlr_app` role has only `INSERT` + `SELECT` (not `UPDATE`/`DELETE`)
    - _Requirements: 22.1, 22.2, 12.5, 15.1_

  - [ ] 4.8 Create database roles and audit protection migration
    - Create migration `0008_db_roles_and_audit_protection.py`:
      - Create PostgreSQL role `sl_dlr_app`; grant `SELECT, INSERT, UPDATE, DELETE` on all tables except `audit_log`
      - Grant only `SELECT, INSERT` on `audit_log` to `sl_dlr_app`
      - Create a `BEFORE UPDATE OR DELETE` trigger on `audit_log` that raises an exception: "Audit log entries cannot be modified or deleted"
    - _Requirements: 17.8, 22.2_

  - [ ]* 4.9 Write migration tests
    - Use `pytest` with `testcontainers` to spin up a PostgreSQL + PostGIS container and run all migrations from scratch
    - Assert PostGIS extension is installed, all tables exist, all indexes exist, and the `audit_log` trigger blocks UPDATE and DELETE
    - _Requirements: 22.2, 23.1_

- [ ] 5. Reference data seed script
  - [ ] 5.1 Create district and chiefdom seed data
    - Create `scripts/seed_database.py` (Python) that inserts all 16 Sierra Leone districts with their 2-character codes: `WA` (Western Area Urban), `WR` (Western Area Rural), `BO` (Bo), `BM` (Bombali), `KA` (Kambia), `KE` (Kono), `KO` (Koinadugu), `MO` (Moyamba), `PO` (Port Loko), `PU` (Pujehun), `TN` (Tonkolili), `KL` (Kailahun), `KN` (Kenema), `FA` (Falaba), `KS` (Karene), `NW` (North West)
    - Seed common chiefdom names per district (minimum 3 per district for dev/testing purposes)
    - Seed reference enum values for land tenure types and land use types
    - _Requirements: 27.1, 6.7_

  - [ ]* 5.2 Write seed data idempotency test
    - Assert running `seed_database.py` twice does not create duplicates (uses `INSERT ... ON CONFLICT DO NOTHING`)
    - Assert all 16 district codes are present after seeding
    - _Requirements: 27.1_

- [ ] 6. Docker development environment
  - [ ] 6.1 Create core services Docker Compose file
    - Create `infrastructure/docker/docker-compose.yml` with services:
      - `db`: `postgis/postgis:15-3.4`, port 5432, named volume `pgdata`, environment vars for `POSTGRES_DB=sl_dlr`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, health check `pg_isready`
      - `redis`: `redis:7.2-alpine`, port 6379, health check `redis-cli ping`
      - `minio`: `minio/minio:latest`, ports 9000/9001, command `server /data --console-address ':9001'`, health check, named volume `miniodata`
      - `keycloak`: `quay.io/keycloak/keycloak:24.0`, port 8080, `start-dev` mode, depends on `db`, imports realm JSON from `./keycloak/realm-export.json`
    - All services use an explicit `sl-dlr-network` bridge network
    - _Requirements: 26.8, 30.3_

  - [ ] 6.2 Add application services to Docker Compose
    - Add to `docker-compose.yml`:
      - `api`: built from `infrastructure/docker/dockerfiles/Dockerfile.api`, port 8000, depends_on `db`, `redis`, `minio`, `keycloak` with `service_healthy` conditions, mounts `apps/api` for hot reload, env_file `apps/api/.env`
      - `worker`: same image as `api`, command `celery -A app.workers.celery_app worker --loglevel=info`, depends on same services
      - `web`: built from `infrastructure/docker/dockerfiles/Dockerfile.web`, port 3000, depends_on `api`, env_file `apps/web/.env`
    - Create `infrastructure/docker/docker-compose.override.yml` for developer-specific overrides: volume mounts for live-reload, debug ports
    - _Requirements: 26.8_

  - [ ] 6.3 Write Dockerfiles for API and Web
    - Create `infrastructure/docker/dockerfiles/Dockerfile.api`:
      - Multi-stage: `builder` stage installs Poetry and exports `requirements.txt`; `runtime` stage uses `python:3.12-slim`, copies only requirements and app code, runs as non-root user `appuser`, exposes 8000, `CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]`
    - Create `infrastructure/docker/dockerfiles/Dockerfile.web`:
      - Multi-stage Next.js build using `node:20-alpine`; standalone output mode; non-root user; exposes 3000
    - _Requirements: 26.8, 17.5_

  - [ ]* 6.4 Write Docker Compose smoke test
    - Create `scripts/smoke_test.sh` that: runs `docker compose up -d`, waits for all health checks to pass, curls `http://localhost:8000/api/v1/health` and asserts 200, curls MinIO health endpoint, then runs `docker compose down`
    - _Requirements: 20.5_

- [ ] 7. Keycloak realm configuration
  - [ ] 7.1 Configure Keycloak realm and clients
    - Create `infrastructure/docker/keycloak/realm-export.json` defining the `sl-land-registry` realm with:
      - Realm settings: access token lifespan 900s (15 min), SSO session idle 8 hours, offline session idle 30 days, brute force detection enabled (max failure 5, wait 60s)
      - Client `sl-dlrbvp-api`: `confidential`, service account enabled, direct access grants disabled
      - Client `sl-dlrbvp-web`: `public`, PKCE enabled, valid redirect URIs for localhost development and production domain placeholder, web origins for CORS
    - _Requirements: 26.6, 17.1, 17.5, 17.9_

  - [ ] 7.2 Define Keycloak realm roles and MFA policy
    - Add to realm JSON:
      - Realm roles: `PUBLIC_USER`, `CITIZEN`, `SURVEYOR`, `REGISTRATION_OFFICER`, `DISTRICT_ADMIN`, `NATIONAL_ADMIN`, `COMMUNITY_AUTHORITY`, `FINANCIAL_INSTITUTION`
      - Conditional OTP authenticator flow: require TOTP for users with roles `REGISTRATION_OFFICER`, `DISTRICT_ADMIN`, `NATIONAL_ADMIN`, `FINANCIAL_INSTITUTION`; make TOTP optional but recommended for `CITIZEN` and `SURVEYOR`
    - Create development test users (passwords in `.env.example`, not in realm JSON): one per role for local testing
    - _Requirements: 4.1, 17.1, 17.2_

  - [ ] 7.3 Implement FastAPI Keycloak token introspection and RBAC
    - Extend `apps/api/app/core/auth.py`: implement `get_keycloak_public_keys()` with 5-minute TTL cache using `httpx` AsyncClient against `{KEYCLOAK_SERVER_URL}/realms/{REALM}/protocol/openid-connect/certs`
    - Implement `RBACPermissionMatrix` as a Python dict mapping endpoint tags to required roles, referenced by `require_roles()` dependency
    - Write integration test confirming a token with role `CITIZEN` is rejected by an endpoint requiring `REGISTRATION_OFFICER`
    - _Requirements: 4.10, 17.3_

- [ ] 8. Hyperledger Fabric development network
  - [ ] 8.1 Generate Fabric crypto materials configuration
    - Create `blockchain/network/config/crypto-config.yaml` defining:
      - `PeerOrgs`: `NLA` (2 peers, 1 CA, 1 admin user) and `DistrictOrg` (1 peer, 1 CA, 1 admin user)
      - `OrdererOrgs`: `OrdererOrg` with 3 orderers (Raft)
    - Create `blockchain/network/config/configtx.yaml` with:
      - Organizations section for NLA, DistrictOrg, OrdererOrg
      - Capabilities: `Channel: V2_0`, `Orderer: V2_0`, `Application: V2_0`
      - Orderer section: Raft consensus, batch timeout 2s, max message count 10
      - Channel profile `LandRegistryChannel` with NLA + DistrictOrg as application organizations
      - Endorsement policies: `AND('NLA.peer','DistrictOrg.peer')` for RegisterParcel, TransferOwnership, IssueCertificate, RevokeCertificate; `OR('NLA.peer','DistrictOrg.peer')` for RegisterEncumbrance, DocumentHashAnchor
    - _Requirements: 24.1, 24.3, 24.4, 12.6_

  - [ ] 8.2 Create Fabric dev network Docker Compose
    - Create `blockchain/network/docker/docker-compose-fabric.yml` with services:
      - `nla-ca`: `hyperledger/fabric-ca:1.5`, port 7054, volumes for crypto material
      - `district-ca`: `hyperledger/fabric-ca:1.5`, port 8054
      - `orderer1.nla.sl-dlr.local`, `orderer2.nla.sl-dlr.local`, `orderer3.district.sl-dlr.local`: `hyperledger/fabric-orderer:2.5`
      - `peer0.nla.sl-dlr.local`, `peer1.nla.sl-dlr.local`: `hyperledger/fabric-peer:2.5`, port 7051/8051
      - `peer0.district.sl-dlr.local`: `hyperledger/fabric-peer:2.5`, port 9051
      - `fabric-cli`: `hyperledger/fabric-tools:2.5` for admin operations
      - All services on `fabric-network` bridge network
    - _Requirements: 24.1, 24.2_

  - [ ] 8.3 Write Fabric network bootstrap scripts
    - Create `blockchain/scripts/generate-crypto.sh`: calls `cryptogen generate --config=config/crypto-config.yaml`
    - Create `blockchain/scripts/create-channel.sh`: calls `configtxgen` to create genesis block and channel transaction; uses `peer channel create` to create `land-registry-channel`; calls `peer channel join` for all peers
    - Create `blockchain/scripts/start-network.sh`: orchestrates full startup: generate crypto → start Docker services → create channel → verify peer connectivity
    - Create `blockchain/scripts/stop-network.sh`: `docker compose -f docker-compose-fabric.yml down -v` with a warning that this destroys ledger state
    - _Requirements: 24.1, 24.5_

  - [ ] 8.4 Scaffold Go chaincode: LandRegistryContract
    - Create `blockchain/chaincode/land-registry/go.mod` with module `github.com/sl-dlr/chaincode/land-registry`, `go 1.21`, dependency `github.com/hyperledger/fabric-contract-api-go v1.2.1`
    - Create `blockchain/chaincode/land-registry/landregistry.go` implementing `LandRegistryContract struct` with:
      - `RegisterParcel(ctx, parcelId, registrationEvent, officerRef, timestamp, parcelHash string) (string, error)` — validates caller MSP is NLA or DistrictOrg, checks parcel does not already exist, writes `ParcelRecord` to ledger state, returns TxID
      - `GetParcel(ctx, parcelId string) (*ParcelRecord, error)` — reads and returns ledger state
      - `VerifyParcel(ctx, parcelId, expectedHash string) (bool, error)` — reads record and compares hash
      - `GetParcelHistory(ctx, parcelId string) ([]*HistoryRecord, error)` — iterates `GetHistoryForKey`
      - `UpdateParcelReference(ctx, parcelId, newHash, officerRef, timestamp string) (string, error)`
    - Define `ParcelRecord` and `HistoryRecord` structs with JSON tags
    - Return `INVALID_PARCEL_ID` error if parcelId is empty; return `PARCEL_ALREADY_EXISTS` if state already populated
    - _Requirements: 24.2, 24.7, 24.9, 24.10_

  - [ ]* 8.5 Write LandRegistryContract unit tests
    - Create `blockchain/chaincode/land-registry/landregistry_test.go` using `github.com/hyperledger/fabric-contract-api-go/contractapi/testing` mock stub
    - Test `RegisterParcel` stores correct state and returns non-empty TxID
    - Test `VerifyParcel` returns `true` for matching hash and `false` for mismatching hash
    - Test `GetParcelHistory` returns the record submitted by `RegisterParcel`
    - Test `RegisterParcel` with empty parcelId returns error
    - Test double-registration of the same parcelId returns `PARCEL_ALREADY_EXISTS`
    - **Property (Property 3: Blockchain anchor round-trip)**: for any valid `(parcelId, parcelHash)` pair, `RegisterParcel` followed by `GetParcelHistory` returns a record with matching `parcelId` and `parcelHash`
    - **Validates: Requirements 24.10, 12.1, 34.1**
    - _Requirements: 24.10, 34.1_

  - [ ] 8.6 Scaffold remaining chaincode packages
    - Create `blockchain/chaincode/ownership/` with `go.mod`, skeleton `OwnershipContract` implementing `RegisterOwnership`, `TransferOwnership`, `GetCurrentOwnership`, `GetOwnershipHistory`, `VerifyOwnership` — all functions return `NOT_IMPLEMENTED` error until Phase 12
    - Create `blockchain/chaincode/certificate/` with skeleton `CertificateContract`: `IssueCertificate`, `RevokeCertificate`, `SupersedeCertificate`, `VerifyCertificate`
    - Create `blockchain/chaincode/encumbrance/` with skeleton `EncumbranceContract`: `RegisterEncumbrance`, `DischargeEncumbrance`, `GetActiveEncumbrances`
    - Create `blockchain/chaincode/dispute-audit/` with skeleton `DisputeAuditContract`: `RecordDisputeOpened`, `RecordDisputeStatus`, `RecordDisputeResolution`
    - Each skeleton chaincode must compile successfully (`go build ./...`)
    - _Requirements: 24.2_

- [ ] 9. Next.js web application foundation
  - [ ] 9.1 Initialize Next.js project
    - Run `npx create-next-app@latest apps/web --typescript --tailwind --eslint --app --src-dir --import-alias '@/*'`
    - Add `apps/web/package.json` dependency on `@sl-dlr/shared-types` and `@sl-dlr/validation` via workspace protocol
    - Create `apps/web/tsconfig.json` extending root `tsconfig.base.json`
    - Create `apps/web/.env.example` with: `NEXT_PUBLIC_API_BASE_URL`, `NEXT_PUBLIC_KEYCLOAK_URL`, `NEXT_PUBLIC_KEYCLOAK_REALM`, `NEXT_PUBLIC_KEYCLOAK_CLIENT_ID`, `NEXTAUTH_URL`, `NEXTAUTH_SECRET`
    - _Requirements: 26.1, 27.4_

  - [ ] 9.2 Install and configure Shadcn/ui
    - Run `npx shadcn-ui@latest init` in `apps/web/` selecting: style Default, base color Slate, CSS variables enabled
    - Install core components: `button`, `card`, `dialog`, `dropdown-menu`, `form`, `input`, `label`, `select`, `table`, `badge`, `alert`, `toast`, `navigation-menu`, `sidebar`, `skeleton`
    - Configure `apps/web/src/lib/utils.ts` with `cn()` helper
    - _Requirements: 26.1, 21.1, 21.2_

  - [ ] 9.3 Configure NextAuth.js with Keycloak OIDC
    - Install `next-auth@5` (Auth.js v5) and configure `apps/web/src/auth.ts` with Keycloak provider using `NEXT_PUBLIC_KEYCLOAK_URL`, realm, and client ID
    - Create `apps/web/src/app/api/auth/[...nextauth]/route.ts` handler
    - Extend NextAuth session to include `user.roles: string[]` extracted from JWT `realm_access.roles`
    - Create `apps/web/src/lib/auth-utils.ts` with `hasRole(session, role)` and `requireRole(session, role)` helpers
    - _Requirements: 26.6, 4.2, 4.3_

  - [ ] 9.4 Create base layout and role-based navigation shell
    - Create `apps/web/src/app/layout.tsx`: root layout with NextAuth `SessionProvider`, global Toaster, and font configuration
    - Create `apps/web/src/components/layout/AppShell.tsx`: sidebar navigation that renders different nav items based on `session.user.roles`; includes user avatar dropdown with logout
    - Create `apps/web/src/components/layout/RoleGuard.tsx`: client component that redirects to `/login` if unauthenticated or to `/unauthorized` if role requirement not met
    - Create route placeholder pages (each renders role-gated layout with "Coming in Phase N" placeholder content):
      - `apps/web/src/app/(authenticated)/dashboard/page.tsx`
      - `apps/web/src/app/(authenticated)/parcels/page.tsx`
      - `apps/web/src/app/(authenticated)/applications/page.tsx`
      - `apps/web/src/app/(authenticated)/surveys/page.tsx`
      - `apps/web/src/app/(authenticated)/certificates/page.tsx`
      - `apps/web/src/app/(authenticated)/disputes/page.tsx`
      - `apps/web/src/app/(authenticated)/admin/page.tsx`
      - `apps/web/src/app/verify/page.tsx` (public, no auth required)
    - _Requirements: 4.2, 4.3, 4.5, 4.7, 21.1_

  - [ ] 9.5 Set up Leaflet map component
    - Install `leaflet@1.9`, `react-leaflet@4`, `@types/leaflet`
    - Create `apps/web/src/components/map/ParcelMap.tsx`: a `'use client'` component wrapping `react-leaflet` with OpenStreetMap tiles (`https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`), default center on Freetown (~8.49°N, 13.23°W), zoom 12; accepts an optional `parcels: GeoJSON.FeatureCollection` prop and renders each feature as a `GeoJSON` layer
    - Handle `dynamic(() => import('...'), { ssr: false })` pattern to avoid SSR issues with Leaflet
    - _Requirements: 23.9, 6.8_

  - [ ] 9.6 Create typed API client
    - Create `apps/web/src/lib/api-client.ts`: a `fetch`-based client that injects the NextAuth JWT as `Authorization: Bearer {token}`, adds `X-Correlation-ID` header (UUID v4), and wraps responses in the `ApiResponse<T>` shape from `@sl-dlr/shared-types`
    - Define typed request functions: `get<T>`, `post<T>`, `put<T>`, `del<T>` returning `ApiResponse<T>`
    - On 401 response, call `signOut()` and redirect to login
    - _Requirements: 28.4, 17.6_

  - [ ]* 9.7 Write web component tests
    - Use Jest + React Testing Library configured for Next.js App Router
    - Test `RoleGuard` redirects unauthenticated users to `/login`
    - Test `AppShell` shows only officer-relevant nav items when session contains `REGISTRATION_OFFICER` role
    - Test `ParcelMap` renders without crashing when `parcels` prop is undefined
    - _Requirements: 4.2, 4.5_

- [ ] 10. React Native mobile application foundation
  - [ ] 10.1 Initialize bare React Native project
    - Run `npx react-native@latest init SLLandRegistry --template react-native-template-typescript --directory apps/mobile`
    - Configure `apps/mobile/tsconfig.json` extending root `tsconfig.base.json` with React Native-specific lib targets
    - Add `apps/mobile/package.json` dependency on `@sl-dlr/shared-types` and `@sl-dlr/validation`
    - Create `apps/mobile/.env.example` with: `API_BASE_URL`, `KEYCLOAK_URL`, `KEYCLOAK_REALM`, `KEYCLOAK_CLIENT_ID`
    - _Requirements: 26.2, 25.10_

  - [ ] 10.2 Configure EAS Build
    - Create `apps/mobile/eas.json` with three build profiles:
      - `development`: `buildType: "development-client"`, `distribution: "internal"`
      - `staging`: `buildType: "apk"`, `distribution: "internal"`
      - `production`: `buildType: "app-bundle"`, `distribution: "store"`
    - Add `apps/mobile/app.json` with `name: "SL Land Registry"`, `bundleIdentifier: "sl.gov.dlr.app"`, `package: "sl.gov.dlr.app"`
    - _Requirements: 25.10_

  - [ ] 10.3 Install and configure React Navigation
    - Install `@react-navigation/native`, `@react-navigation/native-stack`, `@react-navigation/bottom-tabs`, and required peer dependencies (`react-native-screens`, `react-native-safe-area-context`)
    - Create `apps/mobile/src/navigation/AppNavigator.tsx`: root navigator checking auth state; renders `AuthStack` if unauthenticated, `MainNavigator` if authenticated
    - Create `apps/mobile/src/navigation/AuthStack.tsx`: stack with `LoginScreen`
    - Create `apps/mobile/src/navigation/SurveyorTabs.tsx`: bottom tabs for `SurveyorDashboard`, `MapView`, `SurveyForm`, `Profile`
    - Create `apps/mobile/src/navigation/CitizenTabs.tsx`: bottom tabs for `CitizenDashboard`, `MyParcels`, `Applications`, `Certificates`, `Profile`
    - Role-based navigator selection in `MainNavigator.tsx`
    - _Requirements: 26.2, 4.4, 4.3_

  - [ ] 10.4 Install and configure WatermelonDB with SQLCipher
    - Install `@nozbe/watermelondb`, `@nozbe/with-observables`, `react-native-quick-sqlite` (SQLCipher variant)
    - Create `apps/mobile/src/database/schema.ts` defining WatermelonDB schema (appSchema version 1) with tables:
      - `surveys`: columns `server_id`, `application_id`, `status`, `notes`, `digital_signature`, `field_date`, `is_synced`, `sync_conflict`, `created_at`, `updated_at`
      - `survey_points`: columns `survey_id`, `latitude`, `longitude`, `altitude`, `accuracy`, `sequence`, `created_at`
      - `cached_parcels`: columns `server_id`, `official_number`, `status`, `geojson_boundary`, `district_id`, `updated_at`
    - Create `apps/mobile/src/database/index.ts` initializing `Database` with SQLCipher adapter using a device-bound key from secure storage
    - Create WatermelonDB model classes: `Survey`, `SurveyPoint`, `CachedParcel` in `apps/mobile/src/database/models/`
    - _Requirements: 25.1, 25.6, 7.2_

  - [ ] 10.5 Implement offline authentication strategy
    - Install `react-native-keychain` for secure credential storage
    - Create `apps/mobile/src/auth/offlineAuth.ts`:
      - `cacheAuthToken(token, expiresAt)`: stores encrypted token in Keychain with 24h TTL
      - `getCachedToken()`: retrieves token if not expired; returns null if expired
      - `clearCachedToken()`: called on explicit logout or remote-wipe signal
    - Install `react-native-biometrics` for biometric re-authentication
    - Create `apps/mobile/src/auth/biometricAuth.ts`: wraps `react-native-biometrics` to prompt fingerprint/face ID before exposing cached token after inactivity
    - Create placeholder `LoginScreen.tsx` with: username/password fields, submit button, biometric re-auth button (shown when cached token exists)
    - _Requirements: 25.2, 25.6, 17.11_

  - [ ] 10.6 Create placeholder mobile screens
    - Create `apps/mobile/src/screens/surveyor/SurveyorDashboardScreen.tsx`: list of assigned surveys (empty state for now)
    - Create `apps/mobile/src/screens/surveyor/SurveyFormScreen.tsx`: skeleton form with GPS capture button placeholder
    - Create `apps/mobile/src/screens/surveyor/MapViewScreen.tsx`: `react-native-maps` `MapView` centered on Freetown (8.49°N, 13.23°W)
    - Create `apps/mobile/src/screens/citizen/CitizenDashboardScreen.tsx`: "My Parcels" and "My Applications" count cards (zeroed)
    - Create `apps/mobile/src/screens/shared/ProfileScreen.tsx`: shows cached user email and role; logout button
    - _Requirements: 26.2, 4.4, 4.3_

  - [ ]* 10.7 Write mobile unit tests
    - Configure Jest for React Native with `@testing-library/react-native`
    - Test `getCachedToken()` returns null when TTL is exceeded
    - Test `AppNavigator` renders `LoginScreen` when no cached token exists
    - Test `SurveyorTabs` is rendered (not `CitizenTabs`) when role is `SURVEYOR`
    - _Requirements: 25.2_

- [ ] 11. Checkpoint — Integration smoke test
  - Start Docker Compose stack (`docker compose up -d`), run the Fabric dev network (`blockchain/scripts/start-network.sh`), and run `scripts/smoke_test.sh`
  - Verify: API health check returns 200, Keycloak admin console accessible at `:8080`, MinIO console accessible at `:9001`, web app renders login page at `:3000`, all Alembic migrations applied cleanly, Fabric channel created and all peers joined
  - Ensure all tests pass (`pytest apps/api/tests/ --cov` and `npm test --workspaces`), ask the user if questions arise.

- [ ] 12. CI/CD pipeline foundation
  - [ ] 12.1 Create GitHub Actions CI workflow
    - Create `.github/workflows/ci.yml` triggered on `pull_request` to `main` and `develop`
    - Jobs (all run in parallel after a `setup` job):
      - `lint-api`: runs `ruff check apps/api/ && ruff format --check apps/api/`
      - `test-api`: spins up `services: postgres` (PostGIS image) and `redis`, runs `cd apps/api && poetry run pytest --cov=app --cov-report=xml --cov-fail-under=70`
      - `lint-web`: runs `cd apps/web && npm run lint && npx tsc --noEmit`
      - `test-web`: runs `cd apps/web && npm test -- --coverage`
      - `lint-mobile`: runs `cd apps/mobile && npm run lint && npx tsc --noEmit`
      - `build-chaincode`: runs `cd blockchain/chaincode/land-registry && go build ./... && go test ./...`
      - `type-check-packages`: runs `npm run type-check --workspaces --if-present`
    - _Requirements: 26.9, 33.1_

  - [ ] 12.2 Create GitHub Actions staging CD workflow
    - Create `.github/workflows/cd-staging.yml` triggered on push to `main`
    - Jobs:
      - `build-and-push-api`: builds `Dockerfile.api`, tags `ghcr.io/sl-dlr/api:{sha}`, pushes to GHCR
      - `build-and-push-web`: same for web
      - `deploy-staging`: placeholder job that echoes "Deploy step — configure Kubernetes credentials and Helm chart in Phase 22"
    - _Requirements: 26.9_

  - [ ]* 12.3 Configure Dependabot
    - Create `.github/dependabot.yml` with update schedules for: `npm` (weekly, `apps/web`, `apps/mobile`, `packages/`), `pip` (weekly, `apps/api`), `gomod` (weekly, `blockchain/chaincode/`), `docker` (monthly)
    - _Requirements: 17.6_

- [ ] 13. Property-based test infrastructure
  - [ ] 13.1 Set up Hypothesis test infrastructure for Python
    - Create `apps/api/tests/conftest.py` with pytest fixtures: `db_session` (async session against test PostGIS container), `test_client` (FastAPI `AsyncClient`), `auth_headers(role)` (returns mock JWT headers for a given role)
    - Create `apps/api/tests/strategies.py` with Hypothesis custom strategies:
      - `valid_polygon_geojson()`: generates valid convex GeoJSON polygons with ≥ 4 points within Sierra Leone bounding box (EPSG:4326)
      - `valid_ownership_splits(n)`: generates lists of `n` positive floats summing to exactly 100.0
      - `overlapping_polygon_pair()`: generates two GeoJSON polygons guaranteed to overlap
    - _Requirements: 34.1, 34.3, 34.4, 34.7, 34.9_

  - [ ] 13.2 Write Property 7 test: spatial overlap symmetry
    - Create `apps/api/tests/properties/test_gis_properties.py`
    - Write `test_overlap_symmetry` decorated with `@given(overlapping_polygon_pair())`:
      - Insert both polygons into the test PostGIS database as parcel records
      - Call `gis_service.detect_overlaps(parcel_a_geojson, exclude_id=parcel_b_id)` and assert `parcel_b_id` is in results
      - Call `gis_service.detect_overlaps(parcel_b_geojson, exclude_id=parcel_a_id)` and assert `parcel_a_id` is in results
    - Tag test: `# Feature: sl-dlrbvp-phase0, Property 7: Spatial overlap symmetry`
    - **Validates: Requirements 6.4, 23.5, 34.9**
    - _Requirements: 34.9_

  - [ ] 13.3 Write Property 4 test: ownership interest sum invariant
    - In `apps/api/tests/properties/test_ownership_properties.py`
    - Write `test_ownership_sum_invariant` decorated with `@given(valid_ownership_splits(st.integers(min_value=1, max_value=4)))`:
      - Insert ownership records for a test parcel using the generated percentage splits
      - Query active ownership interests from the DB
      - Assert `abs(sum(r.interest_percentage for r in active) - 100.0) < 0.001`
    - Tag test: `# Feature: sl-dlrbvp-phase0, Property 4: Ownership interest sum invariant`
    - **Validates: Requirements 8.1, 34.4**
    - _Requirements: 34.4_

  - [ ] 13.4 Set up fast-check in web and mobile test suites
    - Add `fast-check` as dev dependency in `apps/web` and `apps/mobile`
    - Create `apps/web/src/__tests__/properties/apiResponse.property.test.ts`:
      - Property: for any string `data`, wrapping in `ApiResponse` and extracting `.data` returns the original value
      - Property: `PaginatedResponse.pagination.totalPages` always equals `Math.ceil(totalItems / pageSize)` for any positive `totalItems` and `pageSize`
    - Tag tests with `// Feature: sl-dlrbvp-phase0`
    - _Requirements: 34.8_

  - [ ]* 13.5 Write Property 9 test: RBAC consistency
    - Create `apps/api/tests/properties/test_rbac_properties.py`
    - Write `test_rbac_consistency` decorated with `@given(st.sampled_from(UserRole), st.sampled_from(list(PERMISSION_MATRIX.keys())))`:
      - For a user with the sampled role, call `check_permission(user, action)` twice with different call orderings
      - Assert both calls return the same result
    - Tag test: `# Feature: sl-dlrbvp-phase0, Property 9: RBAC consistency`
    - **Validates: Requirements 4.10, 17.3, 34.8**
    - _Requirements: 34.8_

- [ ] 14. Phase 0 documentation
  - [ ] 14.1 Create `docs/ARCHITECTURE.md`
    - Write architecture overview (≥ 800 words) covering: modular monolith rationale, three runtime deployables (web, mobile, API), data layer, blockchain layer, and the six design principles from `design.md`
    - Include the C4 Level 1 system context Mermaid diagram (copy from design)
    - Include the C4 Level 2 container architecture Mermaid diagram
    - _Requirements: 33.2_

  - [ ] 14.2 Create `docs/SETUP.md`
    - Write local development setup guide covering: prerequisites (Node.js 20+, Python 3.12+, Docker Desktop, Go 1.21+, Poetry), repository clone, `npm install`, `docker compose up -d`, `poetry install && alembic upgrade head`, seed data script, and how to access each service (API docs at `:8000/api/docs`, web at `:3000`, Keycloak at `:8080`, MinIO at `:9001`)
    - _Requirements: 33.2_

  - [ ] 14.3 Create `docs/API.md`
    - Document: base URL convention `/api/v1/{resource}`, standard success response shape, standard error response shape, pagination query parameters, correlation ID convention, list of all 14 resource groups with brief descriptions
    - Include the full error code taxonomy table from `design.md`
    - _Requirements: 28.1, 28.2, 28.3, 28.4, 28.5, 28.6_

  - [ ] 14.4 Create `docs/SECURITY.md`
    - Document: authentication flow (Keycloak OIDC, JWT validation, JWKS caching), RBAC permission matrix (copy from design), MFA policy, rate limiting strategy, encryption at rest and in transit, secrets management approach, and OWASP mitigations table
    - _Requirements: 17.1–17.12_

  - [ ] 14.5 Create `docs/BLOCKCHAIN.md`
    - Document: Fabric network topology, organization design (NLA + DistrictOrg), channel strategy, chaincode module responsibilities, endorsement policies, on-chain vs off-chain data table, and the fail-safe anchoring design principle
    - _Requirements: 24.1–24.10_

  - [ ] 14.6 Create `docs/GIS.md`
    - Document: CRS strategy table (storage EPSG:32629, display EPSG:4326, survey EPSG:4326), coordinate transformation pipeline, spatial overlap detection SQL query (copy from design), geometry validation constraints, and PostGIS spatial index configuration
    - Include the `LEGAL_VALIDATION_REQUIRED` note on CRS confirmation from the Office of the Surveyor General
    - _Requirements: 23.1, 23.2, 23.3, 6.2_

- [ ] 15. Final checkpoint — Ensure all tests pass
  - Run full test suite: `cd apps/api && poetry run pytest --cov=app`, `cd apps/web && npm test`, `cd apps/mobile && npm test`, `cd blockchain/chaincode/land-registry && go test ./...`
  - All Hypothesis property tests must pass with ≥ 100 iterations
  - All TypeScript packages must compile without errors (`npx tsc --noEmit`)
  - All ruff lint checks must pass
  - Ensure all tests pass, ask the user if questions arise.

---

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster skeleton setup
- Every task references specific requirements for full traceability to `requirements.md`
- The `LEGAL_VALIDATION_REQUIRED` items in requirements (CRS confirmation, parcel numbering, MFA policies) are noted in documentation tasks — no implementation decisions have been made that contradict them
- Blockchain tasks (Section 8) and GIS tasks (Sections 4.4, 13.2) have cross-cutting dependencies: the Fabric dev network must be running before any integration tests involving chaincode, and PostGIS must be available before any spatial property tests run
- The WatermelonDB schema (Task 10.4) defines version 1 — any schema changes in later phases require a migration via `addColumns` or schema version bump
- All `.env` values in seed/test scripts must be read from environment variables, never hardcoded
- Property tests are tagged with `# Feature: sl-dlrbvp-phase0, Property N: ...` for traceability to the Correctness Properties section of `design.md`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1"] },
    { "id": 2, "tasks": ["2.2", "2.4", "3.1"] },
    { "id": 3, "tasks": ["2.3", "2.5", "3.2"] },
    { "id": 4, "tasks": ["3.3", "3.4", "3.5"] },
    { "id": 5, "tasks": ["3.6", "3.7", "4.1"] },
    { "id": 6, "tasks": ["3.8", "4.2", "4.3"] },
    { "id": 7, "tasks": ["4.4", "4.5"] },
    { "id": 8, "tasks": ["4.6", "4.7"] },
    { "id": 9, "tasks": ["4.8", "5.1"] },
    { "id": 10, "tasks": ["4.9", "5.2", "6.1"] },
    { "id": 11, "tasks": ["6.2", "7.1", "8.1"] },
    { "id": 12, "tasks": ["6.3", "7.2", "8.2", "9.1", "10.1"] },
    { "id": 13, "tasks": ["6.4", "7.3", "8.3", "9.2", "10.2"] },
    { "id": 14, "tasks": ["8.4", "9.3", "10.3"] },
    { "id": 15, "tasks": ["8.5", "8.6", "9.4", "10.4"] },
    { "id": 16, "tasks": ["9.5", "9.6", "10.5"] },
    { "id": 17, "tasks": ["9.7", "10.6", "13.1"] },
    { "id": 18, "tasks": ["10.7", "12.1", "13.2", "13.3"] },
    { "id": 19, "tasks": ["12.2", "12.3", "13.4", "13.5"] },
    { "id": 20, "tasks": ["14.1", "14.2", "14.3", "14.4", "14.5", "14.6"] }
  ]
}
```
