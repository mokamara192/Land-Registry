# Backend foundation architecture and boundary

2026-09-24. [Index](README.md). [ADR-020–ADR-022](../adr/phase-5-decisions.md).

FastAPI supplies one modular monolith. `core` owns settings/errors/observability, the identity module owns token verification and foundation HTTP contracts, and infrastructure owns short synchronous SQLAlchemy/Psycopg transactions. Synchronous routes/dependencies run in FastAPI worker threads. Other domain modules will be added in their authorized phases against the existing schema; empty service facades and successful external-provider stubs are deliberately absent.

```mermaid
flowchart LR
  C[Client bearer token] --> V[Fixed-issuer RS256 verifier]
  J[Configured HTTPS JWKS] --> V
  V --> I[Verified issuer and subject]
  I --> T[Short database transaction]
  T --> H[HMAC context bound to database, backend and transaction]
  H --> G[Private guard functions]
  G --> U[Current active local identity]
  G --> P[Current scoped grant and policy activation]
  U --> R[Allowlisted identity response]
  P --> A[Technical health permission]
```

## HTTP contracts

| Method/path | Authorization | Response / purpose |
| --- | --- | --- |
| GET `/health/live` | Process liveness | `data.status=alive` |
| GET `/health/ready` | Database/schema/role readiness | `data.status=ready`; safe 503 on dependency failure |
| GET `/api/v1/auth/me` | Valid access token and currently active local identity | Only `id`, `principalKind`, decimal-string `authorizationVersion` |
| GET `/api/v1/admin/health` | Above plus current `system.health.read` grant scoped to ADMINISTRATION | Technical readiness; no registry or institutional data |
| GET `/openapi.json`, `/docs` | Local development/test only | OpenAPI and Swagger; disabled in staging/production |

Success envelope: `{"success":true,"data":{...},"correlationId":"uuid"}`. Application errors use `{"success":false,"error":{"code":"...","message":"..."},"correlationId":"uuid"}`. Missing/invalid token is 401 with a Bearer challenge; inactive/unprovisioned local user or missing grant is 403. JWKS/database outage is 503, unmatched application route is 404. Framework host rejection happens before routing. No exception text, SQL parameters, request inputs or private claims appear in error bodies.

Correlation IDs accept only UUIDs; other values are replaced. Response headers disable caching and MIME sniffing. Logs contain only correlation ID, normalized method, route template, status and elapsed milliseconds. Unknown paths are logged as `unmatched`. The run command disables Uvicorn access logs and proxy-header trust. Request logging has its own JSON handler; unexpected application exceptions are contained without raw server traceback output. No cookie authentication, browser CORS grant, refresh-token endpoint or business audit-write flow is introduced.

## Authentication and authorization

The verifier accepts RS256 with configured issuer/audience, expiry, issued-at and nonempty subject. It requires an access-token `typ=Bearer` payload and JWT/at+jwt header, rejects token-supplied key locations and unsupported critical headers, and ignores all role claims. The configured JWKS must share the issuer origin. HTTPS is mandatory except loopback development/test. The HTTP client does not follow redirects or inherit proxy settings.

JWKS has a 64 KiB/32-key bound, RSA keys require at least 2048 bits, and cached keys expire within 300 seconds. Unknown keys trigger a throttled refresh; expired cache plus outage fails closed. These are implementation limits, not measured IAM revocation targets. Keycloak deployment, issuer-specific claim validation, session revocation/introspection, MFA, login and user provisioning belong to Phase 6. The cryptographic test issuer is a test fixture only.

The API signs a separate HMAC context after token validation. The database checks its short lifetime, exact bytes, key activation, database name, backend PID and transaction ID before resolving an active user. Context is transaction-local and cannot be replayed into another transaction/connection. A forged GUC alone cannot authorize access. Compromise of the API process and its signing secret is outside this SQL-credential-only isolation boundary; managed secret custody and rotation are required for deployment.

Current grants are read from database versions, scoped exactly, time-bounded and backed by the latest effective enabled policy activation. `SYNTHETIC_ONLY` policies are usable only with a development/test context key. No inherited jurisdiction/parcel/party authority is inferred. The only exposed permission-gated operation is technical health. Future legal commands must add current mandate, canonical-human verification, fresh IAM assurance, scope resolution and the shared principal/parcel locking protocol before gaining a mutation entry point.

## Database deployment and roles

The four revisions create the frozen 85-table Phase 3 model, its 276 foreign keys and 242 indexes, then add two technical tables and an Alembic version table. All 88 tables have enabled and forced RLS. History triggers cover the 59 immutable/versioned-reference domain tables. `public.spatial_ref_sys` belongs to the PostGIS extension, outside this count; deployment receives SELECT/REFERENCES only.

| Role | Capability |
| --- | --- |
| `dlrbvp_owner` | NOLOGIN schema/table owner; used through migration role; forced RLS still applies |
| `dlrbvp_migrator` | Dedicated login that can SET ROLE owner; never an API credential |
| `dlrbvp_guard` | NOLOGIN, non-owner, no BYPASSRLS; narrowly reads authentication/seal/actor tables behind fixed-search-path SECURITY DEFINER functions |
| `dlrbvp_api` | Own active identity columns, schema version and three explicit context/permission functions; no domain mutations |
| `dlrbvp_worker`, `dlrbvp_session`, `dlrbvp_audit` | Reserved separate logins; no domain privileges until their guarded features are implemented |
| Local `postgres` | Isolated bootstrap/test administrator; never an application account |

Alembic validates the migration login, serializes migration runs with an advisory lock and applies each revision transactionally. Runtime startup neither migrates nor owns tables. Destructive downgrade is refused; recovery requires reviewed roll-forward or restore procedures. Applying `upgrade head` again preserves data and credentials. The catalogue snapshot and its recorded SHA-256 prevent silent source drift. Later catalogue changes require a new explicit migration.

RLS is not sufficient for TRUNCATE or privileged maintenance, so table privileges and immutable-history triggers also apply. Database owners/superusers remain trusted deployment administrators capable of changing DDL; this is not a defense against a malicious database administrator. [PostgreSQL 18 row security](https://www.postgresql.org/docs/18/ddl-rowsecurity.html).

Collection seals serialize against child INSERT with a transaction advisory lock and require READ COMMITTED. Nine collection types are explicitly allowlisted. The seal records row count and a database membership digest; it is not a canonical ADR-009 commitment, signature verification or evidence-finalization result. Future trusted commands must validate the entire collection, seal it before acceptance/reference, and never receive general INSERT permissions. The fixture administrator can exercise sealing; runtime cannot call it.

The decision trigger rejects service/inactive/unlinked actors, two accounts sharing one canonical Person and a preparer different from the case preparer. It does not establish verified identity, legal mandate or valid approval evidence. Domain writes remain unavailable pending the [DBI gate register](traceability-and-handoff.md).
