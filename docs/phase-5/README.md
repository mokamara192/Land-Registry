# Phase 5 — Backend Foundation

Current continuation: [Phase 6](../phase-6/README.md) is complete for synthetic development as of 2026-09-26. The dated Phase 5 record below is preserved; use the [Phase 6 runbook](../phase-6/development-runbook.md) for the current API environment and IAM setup.

Implemented on 2026-09-24 following explicit user authorization. The FastAPI foundation and isolated PostgreSQL/PostGIS migrations are delivered; the validation record distinguishes executed foundation checks from pending domain, IAM, institutional and production gates. Phase 6 is not authorized or started. Phase 4's remaining gates are preserved.

## Package

- [Backend architecture and security boundary](backend-architecture.md): modules, HTTP contracts, OIDC, database context, runtime roles and collection seals.
- [Development runbook](development-runbook.md): validated versions, installation, migrations, API startup, tests and safe stop/resume.
- [Validation and Phase 6 handoff](traceability-and-handoff.md): all eleven master deliverables, execution evidence and every DBI-01–DBI-22 obligation.
- [ADR-020–ADR-022](../adr/phase-5-decisions.md): migration boundary, additive infrastructure and token/runtime decisions.
- [Additive catalogue](schema-additions.json), [dictionary](data-dictionary.md) and [canonical SQL](../../apps/api/migrations/assets/foundation-tables.sql): two technical tables; the 85-table Phase 3 domain model is preserved.
- [Dependency evidence](dependencies.json), [hashed lock](../../apps/api/requirements.lock), [API source](../../apps/api/README.md) and [isolated database helper](../../infrastructure/development/database/dev.py).

## Implementation session

- **Objective:** a runnable FastAPI modular monolith, validated PostgreSQL/PostGIS integration, ordered Alembic migrations, OIDC authentication, current scoped authorization, safe errors/logging, versioned APIs, health/readiness and OpenAPI.
- **Dependencies:** validated Python 3.14.7, 37 hash-pinned packages, isolated PostgreSQL 18.6/PostGIS 3.6.4, and configured issuer/JWKS for real authenticated requests. Keycloak realm deployment and user/MFA provisioning remain Phase 6.
- **Architecture decisions:** [ADR-020–ADR-022](../adr/phase-5-decisions.md). The approved 85-table Phase 3 model remains the domain baseline. Two private foundation tables add context-key custody and collection seals.
- **Files:** `apps/api`, `infrastructure/development/database`, `docs/phase-5` and the Phase 5 ADR. Earlier source documents and Fabric state are preserved.
- **Database changes:** four executable, forward-only Alembic revisions applied to isolated synthetic databases from a frozen Phase 3 catalogue; separate deployment/runtime roles; forced RLS; narrow read policies; structural/history/collection/actor guards. No real registry records or legal policies are seeded. Application startup never runs migrations.
- **API changes:** health/readiness and versioned authenticated identity/technical administration endpoints. Legal workflow and public registry endpoints stay closed until their authorized feature phases implement their guards.
- **Security review:** signature/issuer/audience/token-type validation; no token-role trust; current local grants; transaction-bound HMAC context prevents GUC spoofing; runtime cannot own tables, read context secrets, or mutate domain history.
- **Tests:** 51 passed, including real PostgreSQL migration/constraint/RLS tests, cryptographic OIDC and API/error/logging tests, pooled-context isolation, collection sealing, canonical-human separation and native PostGIS predicates. Lint, dependency checks, live HTTP and preservation checks also passed. Exact evidence and remaining obligations are in the validation record; blocked domain writes are not passing business acceptance.
- **Running/expected result:** the runbook starts loopback database/API services; health/readiness return 200, protected routes require a real access token plus current local authority, and `/docs` exposes development OpenAPI. No fake-success IAM, evidence or Fabric adapter exists.
- **Integration/next step:** prior entity names, rights pointers, evidence/proof/outbox structures and Fabric state are retained. Phase 6 adds actual Keycloak, login/MFA, provisioning and scoped administration after user authorization. It must close applicable DBI gates before enabling new access paths.

All D-01–D-18 remain open. LV-01–LV-08 remain **LEGAL VALIDATION REQUIRED**. Technical development limits are not approved service targets or institutional policy.
