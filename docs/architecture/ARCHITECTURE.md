# ARCHITECTURE — SL-DLRBVP Prototype Release 1

**Status:** Baseline at PR1-M0. Refined at the end of each milestone.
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
repositories/       Data access, query construction, district scoping, spatial SQL.
models/             SQLAlchemy ORM + GeoAlchemy2 geometry types.
schemas/            Pydantic request/response contracts.
core/               Config, security, logging, errors, DI providers.
workers/            Async jobs: ledger anchoring, PDF rendering, post-sync processing.
```

Rules: routers never touch repositories directly; services never build raw SQL strings;
repositories never make authorisation decisions beyond mandatory scoping filters.

---

## 4. Invariants

1. The API is the only writer to PostGIS, object storage and Fabric.
2. The relational database is the system of record; the ledger is the integrity witness.
3. All validation is authoritative server-side; client checks are UX only.
4. Ownership, audit and certificate lifecycle records are append-only.
5. Geometry is stored canonically as PostGIS geometry, SRID 4326. Metric measurement is
   performed by transforming to an appropriate projected CRS — for PR1, EPSG:32628
   (UTM 28N, correct for the Western Area), held as configuration rather than a literal.
   The national zone-aware CRS strategy is a deferred requirement (ADR-0009).
6. Ledger payloads contain hashes and references only, never personal data.
7. Native mobile modules are OS adapters behind TypeScript interfaces with no business logic.
8. No milestone ships a simulated blockchain transaction.

---

## 5. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Correlation | A correlation ID is generated per request, propagated to services, logs, audit records and ledger submissions |
| Idempotency | `Idempotency-Key` honoured on sync, submission and anchoring paths |
| Transactions | Approval and transfer completion run as single database transactions; ledger anchoring is a retried post-commit job |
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
