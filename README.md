# SL-DLRBVP — Sierra Leone Digital Land Registry & Blockchain Verification Platform

**Prototype Release 1 (PR1)**
*Secure Land. Verified Ownership. Transparent Transactions.*

---

> ## ⚠ PROTOTYPE NOTICE
>
> This is a **technical prototype**. It does **not** legally register land and does
> **not** issue legally binding Sierra Leone land titles. All users, parcels, documents
> and certificates are **synthetic demonstration data**.
>
> Certificates produced by this system are marked
> **"PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"** and are issued under the placeholder
> label **"SL-DLRBVP Prototype Registry Authority"**. No real authority's name or branding
> is used, and nothing here is officially issued.
>
> Prototype geography is limited to synthetic **Western Area Urban** and **Western Area
> Rural** boundaries, which are not authoritative administrative geometry.
>
> The blockchain record is an integrity and audit witness, not a legal determination of
> ownership. Every legal or institutional uncertainty in this project is marked
> **LEGAL VALIDATION REQUIRED** and must be confirmed with the relevant Sierra Leone
> authorities and qualified legal counsel.

---

## What this is

One complete, working vertical slice of a national land registration platform, built on
the architecture and technology stack intended for production:

> Citizen application → document submission → survey assignment → offline field survey →
> parcel mapping → server-side GIS validation → officer review → approval → parcel
> registration → ownership registration → blockchain anchoring → certificate issuance →
> QR verification → ownership transfer → preserved ownership history.

## Technology stack

| Layer | Technology |
|---|---|
| Mobile | React Native + TypeScript (one shared app, Android + iOS, role-aware) |
| Web | Next.js + React + TypeScript |
| Backend | Python + FastAPI (Pydantic, SQLAlchemy, Alembic, OpenAPI) |
| Database | PostgreSQL + PostGIS |
| Blockchain | Hyperledger Fabric (permissioned) |
| Identity | Keycloak (OIDC / OAuth 2.0, RBAC) |
| Object storage | S3-compatible (SeaweedFS in PR1 — see ADR-0012) |
| Infrastructure | Docker + Docker Compose |

## Roles

Citizen/Landowner · Surveyor · Land Officer · District Administrator ·
National Administrator · Public User (unauthenticated verification)

---

## Project status

| Milestone | Scope | Status |
|---|---|---|
| **PR1-M0** | Planning & readiness | **Approved** (CRS correction applied) |
| **PR1-M1** | Foundation: monorepo, Docker Compose, app starters, health checks | **COMPLETE — corrective verification passed** (Git foundation fixed in M2) |
| **PR1-M2** | Authentication & roles | **COMPLETE** — verified baseline `25d4c1af9be782beaa4427d6d29011cccca6fbbc` |
| PR1-M3 | Database & GIS | **COMPLETE** — Alembic/PostGIS foundation verified; M3 baseline evidence and commit SHA in [`PR1-M3-COMPLETION.md`](docs/prototype/PR1-M3-COMPLETION.md) |
| PR1-M4 | Citizen registration | **COMPLETE** — verified citizen-owned draft, private document and idempotent submission workflow; no M5/M6/M7 work |
| PR1-M5 | Surveyor mobile workflow (offline) | **COMPLETE** — verified assigned-survey download, encrypted offline store, ordered idempotent point/photo/submit outbox and server-side PostGIS submission to `SUBMITTED_FOR_REVIEW`; evidence and baseline SHA in [`PR1-M5-COMPLETION.md`](docs/prototype/PR1-M5-COMPLETION.md). Native device runs remain `ANDROID NATIVE FIELD VALIDATION PENDING` / `IOS DEVICE VALIDATION PENDING` |
| PR1-M6 | Officer review, survey acceptance & prototype registration | **COMPLETE** — officer review queue and web portal, survey accept / correct / reject, atomic registration (decision, `REGISTERED` parcel, initial ownership, history) with a registration-time PostGIS conflict check, `NOT_ANCHORED` until M7; workflow in [`PR1-M6-WORKFLOW.md`](docs/prototype/PR1-M6-WORKFLOW.md), evidence in [`PR1-M6-COMPLETION.md`](docs/prototype/PR1-M6-COMPLETION.md). No Fabric, certificate, QR or transfer |
| PR1-M7 | Blockchain | **COMPLETE** — real **development** Hyperledger Fabric 2.5 network (two synthetic orgs, single Raft orderer, `landchannel`; not a production topology), `landregistry` chaincode, internal gateway adapter (ADR-0015, Accepted), hash-only registration anchors with a durable worker, reconciliation and verification; evidence in [`PR1-M7-COMPLETION.md`](docs/prototype/PR1-M7-COMPLETION.md). No certificate, QR or transfer |
| PR1-M8 | Certificates & verification | **PR1-M8 — COMPLETE** — prototype certificates (immutable snapshot, WeasyPrint PDF, SHA-256 of the exact bytes committed to Fabric by `landregistry` 1.1.0, `ISSUED` only after ledger confirmation), QR to a public `/verify` page with masked owner name, PDF file check, administrator-only revocation (ADR-0016, Accepted); workflow in [`PR1-M8-WORKFLOW.md`](docs/prototype/PR1-M8-WORKFLOW.md), evidence in [`PR1-M8-COMPLETION.md`](docs/prototype/PR1-M8-COMPLETION.md). No transfer |
| PR1-M9 | Ownership transfer | **PR1-M9 — COMPLETE** — current owner → one transferee (whole `FREEHOLD_SOLE` 1/1), officer review/approve/reject, ownership closed historically and a new interest opened atomically, previous certificate SUPERSEDED, hash-only transfer anchor on Fabric (`landregistry` 1.2.0, seq 3), replacement certificate issued after the transfer verifies MATCH (ADR-0017, Accepted; S-11 narrowed to one sole owner → one transferee, whole share); workflow in [`PR1-M9-WORKFLOW.md`](docs/prototype/PR1-M9-WORKFLOW.md), evidence in [`PR1-M9-COMPLETION.md`](docs/prototype/PR1-M9-COMPLETION.md). Not a legal conveyance (LEGAL VALIDATION REQUIRED) |
| PR1-M10 | Testing, security hardening, demo readiness & release preparation | **PR1-M10 — COMPLETE.** Release candidate **PR1-RC1**: **SL-DLRBVP Prototype Release 1 — COMPLETE / DEMO READY — LOCAL SYNTHETIC-DATA DEMO READY, NOT PRODUCTION READY.** Placeholder local secrets must be replaced before the stack is shared or network-exposed (PR1-LIMITATIONS §0). Release checklist [`PR1-M10-RELEASE-CHECKLIST.md`](docs/prototype/PR1-M10-RELEASE-CHECKLIST.md), limitations [`PR1-LIMITATIONS.md`](docs/prototype/PR1-LIMITATIONS.md), manifest [`PR1-RC1-MANIFEST.md`](docs/prototype/PR1-RC1-MANIFEST.md), evidence [`PR1-M10-COMPLETION.md`](docs/prototype/PR1-M10-COMPLETION.md). Demo ready is **not** production ready |
| **PR2-M0** | PR2 planning, requirements & baseline freeze | **PR2-M0 — COMPLETE** (planning baseline `30aea09bdeea68046702a5c43ebfe59137257cda`, SHA record `30083559fae08adac5cefba4057eb4b8570c216b`). Delivered as planning only: no PR2 code was written in M0. Later PR2 code is recorded in the rows below. Scope [`PR2-SCOPE.md`](docs/prototype/PR2-SCOPE.md), plan [`PR2-M0-PLANNING.md`](docs/prototype/PR2-M0-PLANNING.md), role/permission matrix, workflow catalogue, ADR-0018 … ADR-0030 (all Proposed at M0; current status in the [ADR index](docs/architecture/adr/README.md)), report [`PR2-M0-COMPLETION.md`](docs/prototype/PR2-M0-COMPLETION.md). Requirements: `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md` |
| PR2-M1 | Identity, permissions & jurisdiction | **PR2-M1 — COMPLETE** (baseline `d565d42`, record `c7cb4bf`). Six roles (adds `legal_finance_compliance`), permissions from role baseline + memberships + jurisdiction scopes + grants in PostgreSQL, server-side cross-district enforcement, user/role/membership/scope/grant administration (closes PR1 S-12 user/role gap), scoped audit search and registry summary, migration `0013_pr2m1_identity_access` (ADR-0018, ADR-0019 Accepted; ADR-0029 audit part Accepted). Report [`PR2-M1-COMPLETION.md`](docs/prototype/PR2-M1-COMPLETION.md) |
| PR2-M2 | Landholding groups & rights registry | **PR2-M2 — COMPLETE AND FROZEN** (implementation baseline `604aed51ff1157004839ff7d849358c9d97a8965`, on `origin/main`; SHA-record documentation commit `f23998e92ee614bf24875724369762623576dd07`, local and not pushed). Migration `0014_pr2m2_land_rights`: landholding groups with historised members and representatives, consent evidence (never counted), configurable classifications and right types, the `land_rights` register with history, restrictions **recorded only** (not enforced until PR2-M5). Every PR1 ownership interest has exactly one linked OWNERSHIP right, kept in step by the database; PR1 anchors and certificates unchanged. Staff `/register` workspace. Report [`PR2-M2-COMPLETION.md`](docs/prototype/PR2-M2-COMPLETION.md); ADR-0020 and ADR-0021 (Option A) Accepted |
| PR2-M3 | Survey QA & advanced GIS | **PR2-M3 — CLOSED by the project owner (2026-11-02)** (implementation authorized 2026-10-28 from planning commit `8ebbb41`; C-7 baseline `128fe9f`, cleanup-only commit `5003742`, SHA record `9837876`, local and not on `origin/main` when recorded). Increment 1 committed by the operator in `14e4ebd`: migration `0015_pr2m3_survey_qa`, the survey technical QA gate (QA states, SoD-2 enforced in the service and the database, registry acceptance only after QA approval, legacy `PR1_PRE_QA` marker) and C-5 registered-parcel status protection. Increment 2 committed as `e3e9d8349b52dba82b698edbcce6c9ab69853e30` (on `origin/main`; SHA-record commit `cce3d2b`, local): migration `0016_pr2m3_resurvey_boundary` with the legacy QA route, parcel-only resurvey cases (OI-9), field evidence, append-only parcel status history, boundary-correction **proposals** (never applied), the GIS QA workspace and audited export, and the web pages `/survey-qa`, `/officer/resurvey-cases`, `/officer/boundary-proposals`, `/officer/parcels/<id>/gis`. Mobile QA feedback (C-7) implemented 2026-10-31 in shared React Native code (first version committed by the operator as `c4f733a`, on `origin/main`; the structured-feedback follow-up committed separately on 2026-11-02 after the full unit + DB suite and an isolated full integration run, SHA in the report §C12): the surveyor app shows the QA return reason and the returned revision from a structured `qaFeedback` field of `GET /api/v1/surveys/assigned`, derived from the authoritative QA review (Part C of the report; native validation PENDING). ADR-0022 Accepted (Option A). Report [`PR2-M3-COMPLETION.md`](docs/prototype/PR2-M3-COMPLETION.md); plan [`PR2-M0-PLANNING.md`](docs/prototype/PR2-M0-PLANNING.md) §16a |
| PR2-M4 | Workflow, tasks & maker-checker | **In progress — authorized 2026-11-02 for increments M4-0 (documentation alignment) and M4-A (code-defined workflow registry) only.** ADR-0023 Accepted with the owner's decision package (PR2-M0-PLANNING §16b). No boundary correction is executed or applied in PR2-M4. Report [`PR2-M4-COMPLETION.md`](docs/prototype/PR2-M4-COMPLETION.md) |

Implemented so far: the development stack and health checks (M1), authentication and
role-based access across API/web/mobile (M2), the M3 relational/PostGIS foundation, the
M4 citizen application/document workflow, the M5 offline surveyor workflow, M6 officer
review and prototype registration, and M7 hash-only anchoring of registrations on a
development Hyperledger Fabric network. Anchoring is integrity evidence for synthetic
records; it does not register land. M8 (PR1-M8 — COMPLETE) added prototype certificates
marked "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE", QR and public verification, and
revocation. M9 (PR1-M9 — COMPLETE) adds the prototype ownership
transfer: request, officer decision, preserved ownership history, a hash-only transfer
anchor, certificate supersession and a replacement certificate. A transfer is a prototype
record, not a legal conveyance (LEGAL VALIDATION REQUIRED).

**PR1 limitation:** the web session store is process-local memory and is valid only for
the single-process prototype deployment. It is not production-ready
([`docs/security/SESSION-STORE.md`](docs/security/SESSION-STORE.md)).

Native mobile validation: Android physical/native build **PENDING**; iOS physical/native
build **PENDING** — `IOS DEVICE VALIDATION PENDING`. Non-blocking for M2 under ADR-0011.

## Quick start

Full instructions: [`docs/development/SETUP.md`](docs/development/SETUP.md).

```powershell
# 1. Configure (then edit .env and change every "change-me" value)
Copy-Item .env.example .env

# 2. Start PostGIS, Keycloak, object storage, migrate/seed the synthetic M3 data, API and web
#    `db-migrate` and `db-seed` are one-shot compose services; API waits for migration.
docker compose --profile core up -d --build

# 3. Verify end to end. Cross-platform: needs Python 3.10+, not PowerShell.
#    Without pnpm: python3 infrastructure/scripts/health_check.py
pnpm health

# 4. Release verification (PR1-M10, non-destructive; results outside the repository)
python infrastructure/scripts/release_verify.py --results <dir outside the repo>
```

| URL | What |
|---|---|
| http://localhost:3000 | Web portal: public landing page. **Staff sign in** opens the SL-DLRBVP-branded sign-in form (served by Keycloak) for land officers, district and national administrators; each lands on their role's workspace |
| http://localhost:3000/sign-in | Sign-in status page: sign-in errors, and the already-signed-in state |
| http://localhost:3000/status | Live readiness of every dependency |
| http://localhost:8000/docs | OpenAPI / Swagger UI |
| http://localhost:8000/health/ready | Readiness, with per-dependency detail |
| http://localhost:8080 | Keycloak admin console |

Synthetic test accounts are listed in
[`infrastructure/docker/keycloak/README.md`](infrastructure/docker/keycloak/README.md);
their shared password is `KEYCLOAK_DEMO_USER_PASSWORD` in your `.env`.

Hyperledger Fabric (PR1-M7) is a separate `fabric` compose profile. The core profile
never starts or depends on it; with `FABRIC_ENABLED=false` readiness reports
`blockchain_fabric` *skipped* and registrations queue as `PENDING`. To run anchoring:

```bash
python blockchain/scripts/fabric_network.py bootstrap   # network, channel, chaincode, self-test
# set FABRIC_ENABLED=true in .env
docker compose --profile core --profile fabric up -d api anchor-worker
```

See [`docs/blockchain/FABRIC-NETWORK.md`](docs/blockchain/FABRIC-NETWORK.md).
`fabric_network.py reset --destroy-ledger` destroys the development ledger.

An existing M7 network (chaincode 1.0.0, sequence 1) moves to the M8 chaincode (1.1.0,
sequence 2) and adapter (0.2.0) in place, keeping the ledger:
`python blockchain/scripts/fabric_network.py upgrade`. The same command moves an M8
network to the M9 chaincode (1.2.0, sequence 3) and adapter (0.3.0). Full upgrade steps:
[`SETUP.md`](docs/development/SETUP.md).

For workspace development (`pnpm install`, typecheck, lint, test, mobile bundling) see the
setup guide.

---

## Documentation

| Document | Contents |
|---|---|
| [`docs/prototype/PR1-M0-PLANNING.md`](docs/prototype/PR1-M0-PLANNING.md) | The full plan: objective, scope, assumptions, workflows, milestones, acceptance criteria, risks, Definition of Done |
| [`docs/prototype/PR1-SCOPE.md`](docs/prototype/PR1-SCOPE.md) | Authoritative in-scope and out-of-scope list |
| [`docs/prototype/PR1-M3-COMPLETION.md`](docs/prototype/PR1-M3-COMPLETION.md) | Verified M3 database/GIS evidence, counts, limitations and baseline commit SHA |
| [`docs/prototype/PR1-M4-COMPLETION.md`](docs/prototype/PR1-M4-COMPLETION.md) | Verified M4 citizen application/document evidence, controls and remaining limitations |
| [`docs/prototype/PR1-M4-WORKFLOW.md`](docs/prototype/PR1-M4-WORKFLOW.md) | M4 draft/submission, BOLA, document consistency and provisional-location design |
| [`docs/prototype/PR1-M6-WORKFLOW.md`](docs/prototype/PR1-M6-WORKFLOW.md) | M6 review state machine, geometry promotion, registration transaction, idempotency, limitations |
| [`docs/prototype/PR1-M6-COMPLETION.md`](docs/prototype/PR1-M6-COMPLETION.md) | M6 verification evidence, live migration record and outstanding items |
| [`docs/prototype/PR1-M8-WORKFLOW.md`](docs/prototype/PR1-M8-WORKFLOW.md) | M8 certificate lifecycle, eligibility, idempotency, delivery, outage, revocation, M9 boundary |
| [`docs/prototype/PR1-M9-WORKFLOW.md`](docs/prototype/PR1-M9-WORKFLOW.md) | M9 ownership transfer flow, eligibility, failure behaviour and user interfaces |
| [`docs/prototype/TRANSFER-STATE-MACHINE.md`](docs/prototype/TRANSFER-STATE-MACHINE.md) | Transfer workflow and ledger states, events and audit actions |
| [`docs/prototype/CERTIFICATE-SUPERSESSION.md`](docs/prototype/CERTIFICATE-SUPERSESSION.md) | Supersession, replacement certificate, successor link, public view |
| [`docs/database/OWNERSHIP-HISTORY.md`](docs/database/OWNERSHIP-HISTORY.md) | How ownership history is preserved across transfers |
| [`docs/blockchain/TRANSFER-CANONICAL-PAYLOAD.md`](docs/blockchain/TRANSFER-CANONICAL-PAYLOAD.md) | Transfer request, ownership state, payload and ledger input |
| [`docs/blockchain/TRANSFER-FABRIC-CONTRACT.md`](docs/blockchain/TRANSFER-FABRIC-CONTRACT.md) | `landregistry` 1.2.0 transfer functions and guards |
| [`docs/blockchain/TRANSFER-RECONCILIATION.md`](docs/blockchain/TRANSFER-RECONCILIATION.md) | Transfer anchoring retry, reconciliation and recovery |
| [`docs/prototype/CERTIFICATE-SPECIFICATION.md`](docs/prototype/CERTIFICATE-SPECIFICATION.md) | Certificate snapshot, PDF content, numbering, time semantics, ledger commitments, hashing |
| [`docs/prototype/PUBLIC-VERIFICATION.md`](docs/prototype/PUBLIC-VERIFICATION.md) | Public verification endpoints, projection, masking, status mapping, PDF check, rate limits |
| [`docs/prototype/QR-DESIGN.md`](docs/prototype/QR-DESIGN.md) | QR content, encoding and decoding test |
| [`docs/blockchain/CERTIFICATE-REVOCATION-RECONCILIATION.md`](docs/blockchain/CERTIFICATE-REVOCATION-RECONCILIATION.md) | Certificate revocation, retry and reconciliation of ledger commitments |
| [`docs/development/REPOSITORY-HISTORY.md`](docs/development/REPOSITORY-HISTORY.md) | Note on the `42355c7` history-reconciliation merge |
| [`docs/architecture/ARCHITECTURE.md`](docs/architecture/ARCHITECTURE.md) | System architecture, component responsibilities, invariants |
| [`docs/architecture/adr/`](docs/architecture/adr/README.md) | Architecture Decision Records |
| [`docs/database/DATABASE.md`](docs/database/DATABASE.md) | M3 schema, Alembic, CRS/measurement semantics, relationships, indexes and live-PostGIS verification |
| [`docs/api/API.md`](docs/api/API.md) | API conventions and planned endpoint surface |
| [`docs/blockchain/BLOCKCHAIN.md`](docs/blockchain/BLOCKCHAIN.md) | Fabric topology, chaincode contract, on/off-chain rule |
| [`docs/security/SECURITY.md`](docs/security/SECURITY.md) | Security baseline and known prototype weaknesses |
| [`docs/security/SESSION-STORE.md`](docs/security/SESSION-STORE.md) | PR1 limitation: process-local web session store, and the production requirement |
| [`apps/mobile/docs/PLATFORM-VALIDATION.md`](apps/mobile/docs/PLATFORM-VALIDATION.md) | Android / iOS validation status (ADR-0011) |
| [`docs/prototype/DEMO-GUIDE.md`](docs/prototype/DEMO-GUIDE.md) | Demonstration scenarios |
| [`docs/prototype/PR2-SCOPE.md`](docs/prototype/PR2-SCOPE.md) | PR2 (Final Prototype) scope — proposed at PR2-M0 |
| [`docs/prototype/PR2-M0-PLANNING.md`](docs/prototype/PR2-M0-PLANNING.md) | PR2 plan: baseline, feature map, models, deltas, milestones, risks, acceptance, tests |
| [`docs/prototype/PR2-ROLE-PERMISSION-MATRIX.md`](docs/prototype/PR2-ROLE-PERMISSION-MATRIX.md) | PR2 six-role permission matrix and separation of duties (proposed) |
| [`docs/prototype/PR2-WORKFLOW-CATALOGUE.md`](docs/prototype/PR2-WORKFLOW-CATALOGUE.md) | PR2 workflow catalogue (proposed) |
| [`docs/prototype/PR2-LIMITATIONS.md`](docs/prototype/PR2-LIMITATIONS.md) | PR2 limitations register (seeded at PR2-M0) |
| [`docs/development/SETUP.md`](docs/development/SETUP.md) | Development setup, verification and troubleshooting |
| [`infrastructure/docker/keycloak/README.md`](infrastructure/docker/keycloak/README.md) | Realm, roles, clients, provisioning and test accounts |
| [`AGENTS.md`](AGENTS.md) | Working rules and locked decisions for contributors |

## Contributing

Read `AGENTS.md` first. Work proceeds one milestone at a time with an approval gate
between milestones. Locked architectural decisions must not change without a new ADR.
No secret, credential or real personal datum may be committed.
