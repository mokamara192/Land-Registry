# ARCHITECTURE — SL-DLRBVP Prototype Release 1

**Status:** Baseline at PR1-M0; refined through the verified PR1-M4 citizen application/document workflow and the PR1-M5 surveyor offline field workflow (assigned-task download, SQLCipher store, ordered `SYNC_POINTS → UPLOAD_PHOTO → SUBMIT_SURVEY` outbox, server-side PostGIS validation, stop at `SUBMITTED_FOR_REVIEW`; see `docs/prototype/PR1-M5-WORKFLOW.md`), and the PR1-M6 officer review and prototype registration workflow (complete; see `docs/prototype/PR1-M6-WORKFLOW.md` and ADR-0014). Fabric, certificates and transfers remain deferred.
**Decision log:** `docs/architecture/adr/`
**Planning source:** `docs/prototype/PR1-M0-PLANNING.md`

> PROTOTYPE. Synthetic data only. Not legally authoritative.

---

## 1. Style

Modular monolith backend with clear internal module boundaries, two thin clients, and
four supporting infrastructure services. Deliberately not microservices.

```
React Native app  ─┐
                   ├─► FastAPI (routers → services → repositories) ─┬─► PostgreSQL + PostGIS
Next.js web app   ─┘                                                ├─► ObjStore(S3)
                                                                    ├─► Keycloak (OIDC)
                                                                    └─► Hyperledger Fabric
```

Full diagrams: `PR1-M0-PLANNING.md` §10.

---

## 2. Component responsibilities

| Component | Owns | Must not |
|---|---|---|
| React Native app | Citizen + surveyor UX, offline capture, encrypted local store, sync queue | Contain authorisation decisions, overlap logic, or ledger access |
| Next.js web app | Officer/admin/public UX, server-side session, map rendering | Hold raw access tokens in the browser; compute spatial validation |
| FastAPI | All business rules, validation, authorisation, persistence, GIS calls, ledger submission, certificate generation, audit | Trust any client-supplied authorisation or district value |
| PostgreSQL + PostGIS | System of record, geometry, spatial operations, append-only audit | Store geometry as text |
| Object storage (S3 API) | Documents, photos, certificate PDFs | Serve objects publicly; be accessed by anything other than the S3 API |
| Keycloak | Identity, credentials, roles, tokens | Hold business data |
| Fabric | Integrity anchors and event history | Hold personal data or be treated as the legal authority |

---

## 3. Layering inside the API

```
api/v1/routers/     HTTP only: parse, delegate, serialise. No business logic.
services/           Business rules, orchestration, transactions, audit emission.
repositories/       Data access and bound SQL / query construction. No authorisation decisions.
gis/                Single CRS boundary and PostGIS-orchestrated validation pipeline.
schemas/            Pydantic request/response contracts.
core/               Config, security, logging, errors, DI providers.
workers/            Async jobs: ledger anchoring, PDF rendering, post-sync processing.
```

Rules: routers parse, delegate and serialise; services own transactions and workflow rules;
repositories contain only bound SQL/data access; GIS orchestration lives in `gis/` and asks
PostGIS for authoritative spatial facts. No router makes a direct repository call. No
client, router or service calculates authoritative spatial values itself.

---

## 4. Invariants

1. The API is the only writer to PostGIS, object storage and Fabric.
2. The relational database is the system of record; the ledger is the integrity witness.
3. All validation is authoritative server-side; client checks are UX only.
4. Ownership, audit and certificate lifecycle records are append-only.
5. Geometry is stored canonically as PostGIS geometry, SRID 4326. PR1 parcels are
   `MultiPolygon` as locked by ADR-0002; a single survey/submission Polygon is promoted by
   the database with `ST_Multi`. Administrative boundaries are also `MultiPolygon`. Metric measurement
   is performed **only** by PostGIS after transform to configured
   `GIS_MEASUREMENT_SRID` (PR1: EPSG:32628 / UTM 28N). The zone guard refuses geometry
   outside the configured band. The national zone-aware CRS strategy remains deferred
   (ADR-0009).
6. Active parcel interiors may not overlap. Boundary contact is a reported spatial fact,
   not a legal ownership conclusion. The API pre-check and a database trigger enforce
   this consistently.
7. Ledger payloads contain hashes and references only, never personal data.
   Before PR1-M7 a registered parcel is `NOT_ANCHORED`; no ledger state is ever implied.
   A registered parcel's geometry is copied in SQL from the accepted survey review,
   never supplied by a client.
8. Native mobile modules are OS adapters behind TypeScript interfaces with no business logic.
9. No milestone ships a simulated blockchain transaction.

---

## 5. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Correlation | A correlation ID is generated per request, propagated to services, logs, audit records and ledger submissions |
| Idempotency | `Idempotency-Key` honoured on sync, submission, M6 officer decisions and (later) anchoring paths. M6 stores the key and a request SHA-256 on the decision row |
| Transactions | M3 parcel/survey/ownership changes run in database transactions. M6 registration approval is one transaction (decision, `REGISTERED` parcel, initial ownership, history, audit), serialised against other parcel writers by a PostgreSQL advisory lock. Transfer completion (M9) follows the same rule; ledger anchoring (M7) is a retried post-commit job |
| Workflow history and audit | Every post-submission application status change writes a transition row to `application_events`, enforced by a deferred constraint trigger; officer requests (including refusals) write `audit_events` (ADR-0014) |
| Officer web mutations | Same-origin HTML form POSTs to Next.js route handlers (Origin / `Sec-Fetch-Site` check), forwarded server-side with the session's bearer token. The portal shows only actions the API lists in `allowedActions` |
| Database migration | Alembic is the only schema writer. `db-migrate` runs before API startup; readiness checks the Alembic revision expected by the running code |
| Spatial integrity | PostGIS typed geometries, GiST prefilters, DB constraints/triggers; `GisValidationService` is the sole measurement-CRS boundary |
| Errors | Typed domain errors mapped to sanitised HTTP responses with stable error codes |
| Logging | Structured JSON, PII and token redaction |
| Configuration | Environment variables only, validated at startup by a Pydantic settings model |

---

## 6. Technology decisions

Mandated stack confirmed without deviation: React Native + TypeScript, Next.js + React +
TypeScript, Python + FastAPI, PostgreSQL + PostGIS, Hyperledger Fabric, Keycloak, S3-compatible object storage,
Docker Compose. See `PR1-M0-PLANNING.md` §8 for supporting library choices and
`adr/` for the reasoning behind each locked decision.

---

## 7. Change control

Technology stack, mobile architecture, API conventions, database naming, blockchain model,
repository layout and the authentication model must not change silently. Any change
requires a new ADR plus approval.
