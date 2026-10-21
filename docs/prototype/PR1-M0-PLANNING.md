# SL-DLRBVP — PR1-M0 Prototype Planning & Readiness

**System:** Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP)
**Release:** Prototype Release 1 (PR1)
**Milestone:** PR1-M0 — Prototype Planning & Readiness
**Tagline:** Secure Land. Verified Ownership. Transparent Transactions.
**Status:** Planning complete — awaiting approval to begin PR1-M1
**Document owner:** SL-DLRBVP engineering team
**Last updated:** 2026-10-08

> **PROTOTYPE NOTICE**
> SL-DLRBVP PR1 is a technical prototype. It does not legally register land and does not
> issue legally binding Sierra Leone land titles. All users, parcels, districts, documents
> and certificates in PR1 are synthetic demonstration data. Every statement in this plan
> about Sierra Leone statutory process, institutional mandate or legal effect is marked
> **LEGAL VALIDATION REQUIRED** and must be confirmed by the Ministry of Lands, Housing
> and Country Planning, the Office of the Administrator and Registrar-General, and
> qualified Sierra Leone legal counsel before any production interpretation.

---

## 0. How to read this document

This is the single planning artifact for PR1-M0. It contains the 22 required planning
outputs in order. No application feature code is produced in M0. The detailed
source-of-truth documents seeded from this plan are:

| Document | Purpose |
|---|---|
| `README.md` | Entry point, prototype disclaimer, quick start (populated in M1) |
| `AGENTS.md` | Working rules for AI/human contributors |
| `docs/prototype/PR1-SCOPE.md` | Authoritative scope, out-of-scope, acceptance criteria |
| `docs/architecture/ARCHITECTURE.md` | System architecture and component responsibilities |
| `docs/architecture/adr/` | Architecture Decision Records |
| `docs/database/DATABASE.md` | Entity overview, naming conventions, GIS storage rules |
| `docs/api/API.md` | API conventions and planned endpoint surface |
| `docs/blockchain/BLOCKCHAIN.md` | Fabric topology, chaincode contract, on/off-chain rule |
| `docs/security/SECURITY.md` | Security baseline and controls |
| `docs/prototype/DEMO-GUIDE.md` | Demo scenarios and run order |

---

## 1. Prototype objective

Build one technically credible, fully functional vertical slice of a national land
registration platform, using the same architecture and stack intended for production, so
that stakeholders can watch a single residential land parcel travel the complete lifecycle:

> Citizen application → document submission → survey assignment → offline field survey →
> parcel mapping → server-side GIS validation → officer review → approval →
> parcel registration → ownership registration → blockchain anchoring → certificate
> issuance → QR verification → ownership transfer → preserved ownership history.

### 1.1 What "objective met" means

PR1 meets its objective when the 28-step completion sequence in §26 of the master prompt
executes end to end against running services, with real Hyperledger Fabric transactions,
real PostGIS geometry operations, and a real offline-then-sync survey — not stubs,
not screenshots, not mocked ledger responses.

### 1.2 What this prototype is for

- Proving architectural feasibility of the intended production stack.
- De-risking the four hardest problems early: offline field survey sync, server-side
  spatial conflict detection, permissioned ledger anchoring, and verifiable certificates.
- Giving institutional stakeholders something concrete to react to before production
  requirements are frozen.
- Producing code and documentation that carry forward into production rather than
  being discarded.

### 1.3 What this prototype is explicitly not for

- Legal registration of any real land parcel.
- Holding real citizen personal data.
- Replacing or asserting authority over existing Sierra Leone land records.
- Performance or scale benchmarking.

---

## 2. PR1 scope

Scope is organised by the capability areas that the vertical slice requires. Everything
listed here is in scope for PR1 and is traced to an acceptance criterion in §19.

### 2.1 Authentication and authorisation

- Keycloak realm with the six PR1 roles.
- OIDC Authorization Code + PKCE login for web and mobile.
- Access/refresh token handling, token refresh, logout.
- Role-based access control enforced at the API layer (authoritative).
- Protected Next.js routes and protected React Native screens (UX layer, not the
  security boundary).

### 2.2 Citizen land registration

- Start application, save draft, resume draft.
- Property/parcel declaration details (district, chiefdom, community, locality
  description, claimed area, acquisition basis).
- Document upload to object storage with type/size validation and SHA-256 hashing.
- Submit application, immutable submission record, status tracking timeline.
- Notifications on status change (in-app; delivery channels mocked).

### 2.3 Survey assignment

- Officer review queue filtered by district.
- Surveyor assignment with instructions and due date.
- Survey task lifecycle: `ASSIGNED → DOWNLOADED → IN_PROGRESS → SUBMITTED → ACCEPTED/REJECTED`.

### 2.4 Surveyor mobile workflow (offline-first)

- Assigned survey list, task download for offline use.
- GPS boundary point capture with accuracy metadata.
- Polygon construction from ordered points, local validation (minimum 3 points, closure,
  self-intersection warning).
- Photo capture with geotag, survey notes.
- Local area and perimeter preview (authoritative values come from PostGIS).
- Encrypted local persistence, outbound sync queue, retry with backoff, sync status
  indicator, conflict detection.

### 2.5 Server-side GIS validation

- `ST_IsValid` / `ST_MakeValid` geometry validation.
- Authoritative area (`ST_Area`) and perimeter (`ST_Perimeter`) in a projected CRS.
- Overlap and intersection detection against registered parcels (`ST_Overlaps`,
  `ST_Intersects`).
- Duplicate geometry detection, containment (`ST_Contains`) and adjacency (`ST_Touches`)
  lookups.
- Spatial (GiST) indexes on all geometry columns.

### 2.6 Officer review and decision

- Application detail view: declaration, documents, survey, polygon on map, overlap report.
- Request correction, reject with reason, approve.
- Approval transaction that registers the parcel, creates the ownership interest, opens
  ownership history, writes the audit event, and triggers anchoring + certificate issuance.

### 2.7 Blockchain anchoring

- Local Hyperledger Fabric development network, two organisations, one channel.
- Chaincode with `registerParcel`, `registerOwnership`, `transferOwnership`,
  `issueCertificate`, `revokeCertificate`, `verifyRecord`, `getParcelHistory`.
- Backend Fabric Gateway client, hash-only payloads, persisted transaction references.

### 2.8 Certificates and verification

- Server-generated certificate PDF with prototype watermark and the mandatory, prominent
  disclaimer **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE**.
- Certificate number, parcel ID, owner, location, area, registration date, QR code,
  verification reference, and the issuing-authority label
  **SL-DLRBVP Prototype Registry Authority**.
- No real authority's name or branding (National Land Commission, Ministry of Lands,
  Government of Sierra Leone or any other) may be used in a way that could make a
  prototype certificate appear officially issued. The label is configuration and may be
  replaced only after institutional/legal validation.
- Public verification page returning `VALID`, `INVALID`, `REVOKED`, `SUPERSEDED`,
  `SUSPENDED`, including hash comparison and ledger confirmation.
- Verification attempts logged.

### 2.9 Ownership transfer

- Owner-initiated transfer request with buyer details.
- Current-ownership verification, parcel status check, restriction/encumbrance check.
- Officer review and approval.
- Previous interest closed (never deleted), new interest opened, history retained.
- Ledger transfer event, new certificate issued, previous certificate superseded.

### 2.10 Administration, audit, reporting

- National admin: users, roles, districts, reference data, system-wide records,
  blockchain transaction browser.
- District admin: district caseload, assignment, officer activity, district map, audit log view.
- Append-only audit log covering all events in §17 of the master prompt.
- Lightweight counters report (applications, pending, registered parcels, completed
  surveys, transfers, overlap alerts, certificates, ledger transactions).

### 2.11 Demonstration data

Seed dataset exactly as specified in §14 of the master prompt, all records flagged as
synthetic.

**Approved seed districts: Western Area Urban and Western Area Rural**, with clearly
labelled synthetic/demo boundaries and synthetic parcel data. This keeps PR1
geographically concentrated, which suits the residential registration lifecycle and avoids
pulling nationwide tenure complexity (and the two-UTM-zone problem in ADR-0009) into the
prototype. District and chiefdom boundaries are synthetic and are **not** authoritative
administrative geometry.

---

## 3. Out-of-scope items for PR1

Deferred deliberately. Each is recorded so it is not mistaken for an oversight.

### 3.1 Out of scope — platform and operations

| Item | Reason / deferred to |
|---|---|
| Kubernetes, Helm, service mesh | Prohibited in PR1; production hardening phase |
| Multi-region or HA deployment | Prototype runs on Docker Compose, single host |
| Managed cloud infrastructure, IaC (Terraform) | Production phase |
| Backup/restore, DR runbooks | Production phase |
| Observability stack (Prometheus/Grafana/tracing) | Structured logs only in PR1 |
| Load, stress, soak and scale testing | Not a PR1 success criterion |
| Formal penetration test and security audit | Recommended before any pilot |
| CI/CD pipelines beyond basic lint/test | Optional in M10, not required |

### 3.2 Out of scope — functional

| Item | Reason / deferred to |
|---|---|
| Real integration with OARG, MLHCP, NRA, ECSL, NCRA systems | Mocked; **LEGAL VALIDATION REQUIRED** |
| National Civil Registration Authority identity verification | Mocked identity only |
| Payments, fees, stamp duty, tax assessment | PR2 candidate |
| Mortgage, lease, caveat and full encumbrance lifecycle | Table stubs only in PR1 |
| Dispute resolution and adjudication workflow | PR2 candidate |
| Customary tenure, family land and chiefdom consent workflows | Significant legal modelling; **LEGAL VALIDATION REQUIRED** |
| Subdivision, amalgamation, boundary amendment | PR2 candidate |
| Bulk import/migration of legacy paper records | PR2/production |
| Cadastral index map production and survey plan drafting (CAD) | Out of scope |
| Total-station / differential GNSS instrument integration | Phone GNSS only in PR1 |
| SMS/email/push delivery to real gateways | In-app notifications only |
| Krio and other local language localisation | English only in PR1; i18n-ready structure |
| Public open-data portal and bulk data APIs | Out of scope |
| Offline operation for officer web portal | Online only |
| Biometric capture | Out of scope |
| Blockchain-based legal title, tokenisation, NFTs, crypto | Prohibited |

### 3.3 Explicitly prohibited (not merely deferred)

- Replacing React Native with Flutter or building separate native apps.
- Storing parcel geometry as text coordinate strings instead of PostGIS geometry.
- Replacing Hyperledger Fabric with Ethereum or any public chain.
- Faking or stubbing ledger responses in a delivered milestone.
- Writing personal data on-chain.
- Hard-coded secrets or committed credentials.
- Any claim that a prototype certificate is legally binding.

---

## 4. Assumptions

Assumptions are grouped and flagged where they carry legal or institutional risk. Each
has an owner action if it proves false.

### 4.1 Legal and institutional assumptions

| ID | Assumption | Flag |
|---|---|---|
| A-01 | PR1 has no legal effect and requires no statutory authority to operate | **LEGAL VALIDATION REQUIRED** |
| A-02 | The registration workflow modelled (application → survey → officer approval → registration → certificate) is a *plausible* approximation, not a verified statutory process | **LEGAL VALIDATION REQUIRED** |
| A-03 | Role names (Land Officer, District Administrator, National Administrator) approximate but do not assert real institutional mandates | **LEGAL VALIDATION REQUIRED** |
| A-04 | Certificate content and wording are illustrative; statutory certificate form is unknown | **LEGAL VALIDATION REQUIRED** |
| A-05 | PR1 models individual freehold-style residential ownership only; customary/family tenure is deferred | **LEGAL VALIDATION REQUIRED** |
| A-06 | Evidentiary weight of a ledger anchor under Sierra Leone law is undetermined | **LEGAL VALIDATION REQUIRED** |
| A-07 | Data protection obligations are satisfied in PR1 by using only synthetic data | **LEGAL VALIDATION REQUIRED** for production |

### 4.2 Technical assumptions

| ID | Assumption |
|---|---|
| A-08 | Development host can run PostGIS, Keycloak, object storage, FastAPI, Next.js and a Fabric dev network under Docker Compose (target: 16 GB RAM, 8 cores, 40 GB free disk) |
| A-09 | Developers have Docker Desktop (or Docker Engine + Compose v2), Node.js LTS, Python 3.12+, and either Android Studio or Xcode |
| A-10 | Phone GNSS accuracy (3–10 m typical) is acceptable for prototype demonstration; it is **not** survey-grade and is labelled as such in the UI |
| A-11 | A single Fabric channel with two orgs is sufficient to demonstrate the trust model |
| A-12 | WGS 84 (EPSG:4326) is the storage CRS; a projected CRS is used for measurement (see §16) |
| A-13 | Sample district/chiefdom/community names and boundaries are synthetic and not authoritative administrative geometry |
| A-14 | Internet access is available at build time for package installation; runtime demo can be offline for the mobile survey scenario |
| A-15 | React Native development build (not Expo Go) is required because of native GNSS, camera, SQLCipher and secure-storage modules |

### 4.3 Process assumptions

| ID | Assumption |
|---|---|
| A-16 | Work proceeds milestone by milestone with approval gates between milestones |
| A-17 | Architectural change requires an ADR before implementation |
| A-18 | The master prompt is the requirements baseline; this plan is its elaboration |

---

## 5. User roles

Six PR1 roles. Keycloak realm roles in brackets. The API is the authoritative
enforcement point for every permission below.

### 5.1 Citizen / Landowner — `citizen`

| Capability | Notes |
|---|---|
| Register, login, manage profile | Self-registration permitted in PR1 (synthetic identity) |
| Create and save draft application | Own applications only |
| Enter parcel/property declaration | Validated server-side |
| Upload supporting documents | Type and size validated, hashed |
| Submit application | Idempotent submission, duplicate-submit guarded |
| Track application status | Own applications only |
| View registered property and certificate | Own parcels only |
| Scan/verify a certificate QR | Any certificate (public verification data only) |
| Request ownership transfer | Only as current owner of record |
| Receive notifications | In-app |

### 5.2 Surveyor — `surveyor`

| Capability | Notes |
|---|---|
| Login | Keycloak |
| View assigned surveys | Only own assignments |
| Download survey task for offline use | Task payload cached encrypted |
| Capture GPS boundary points offline | Accuracy recorded per point |
| Construct and preview parcel polygon | Local preview; server is authoritative |
| Capture photographs, add notes | Stored encrypted offline, uploaded on sync |
| Save locally, synchronise, submit | Queue with retry and conflict detection |

### 5.3 Land Officer — `land_officer`

| Capability | Notes |
|---|---|
| Login | Keycloak |
| Review applications and documents | Scoped to own district |
| Assign surveyor, add instructions | Surveyors in same district |
| Review submitted survey and parcel map | Includes overlap report |
| View overlap/conflict warnings | Server-generated, cannot be dismissed silently |
| Request correction, approve, reject | Reason required for reject/correction |
| Register land and ownership, issue certificate | Single atomic approval transaction |
| Review transfer requests | Scoped to own district |

### 5.4 District Administrator — `district_admin`

| Capability | Notes |
|---|---|
| Manage district applications and caseload | Own district |
| Assign and reassign cases to officers | Own district |
| Review officer activity | Own district |
| Review parcels, view district map | Own district |
| View district reports and audit logs | Read-only audit access |

### 5.5 National Administrator — `national_admin`

| Capability | Notes |
|---|---|
| Manage users and role assignments | All districts |
| Manage districts, chiefdoms, communities | Reference data |
| View system-wide records | All districts |
| View blockchain transaction references | Read-only |
| View national audit information | Read-only, append-only log |
| Configure prototype reference data | Document types, certificate authority label, etc. |

### 5.6 Public User — unauthenticated

| Capability | Notes |
|---|---|
| Verify certificate by QR, number or parcel ID | Rate-limited per IP and per lookup value |
| View limited non-sensitive parcel information | Parcel ID, certificate number, registration status, certificate status, area, general location, blockchain integrity status, encumbrance flag. Owner name masked. No contacts, documents, coordinates or notes |

### 5.7 Role separation rules

- No role may approve its own submission. A citizen cannot approve an application; a
  surveyor cannot approve a survey they submitted.
- District scoping is enforced server-side on every officer/district-admin query.
- Public endpoints never return personal data. The owner's name is **masked by default**
  on the public verification portal (`M****** O**** K*****`), applied server-side and
  controlled by `PUBLIC_OWNER_NAME_DISCLOSURE` (default `MASKED`). Full names are visible
  only to the owner of record and to authorised officials per RBAC. See ADR-0010.
  **LEGAL VALIDATION REQUIRED** on the statutory public-disclosure rule.

---

## 6. Core workflow

### 6.1 Primary registration workflow

```
CITIZEN                 OFFICER              SURVEYOR            SYSTEM
   |                       |                     |                  |
 [1] create draft ---------|---------------------|----------------->| DRAFT
 [2] upload docs ----------|---------------------|----------------->| hash + store
 [3] submit ---------------|---------------------|----------------->| SUBMITTED + audit
   |                     [4] review              |                  |
   |                     [5] assign surveyor --->|                  | SURVEY_ASSIGNED
   |                       |                   [6] download task    |
   |                       |                   [7] capture GPS      | (offline)
   |                       |                   [8] photos + notes   | (offline)
   |                       |                   [9] save local ----->| encrypted local DB
   |                       |                  [10] sync ----------->| SURVEY_SUBMITTED
   |                       |                     |                [11] PostGIS validate
   |                       |                     |                [12] overlap check
   |                    [13] review parcel + map |                  |
   |                    [14] approve ------------|----------------->| APPROVED
   |                       |                     |                [15] register parcel
   |                       |                     |                [16] create ownership
   |                       |                     |                [17] anchor to Fabric
   |                       |                     |                [18] issue certificate
 [19] view certificate ----|---------------------|----------------->| REGISTERED
```

### 6.2 Application state machine

```
DRAFT
  └─ submit ──────────────> SUBMITTED
                              ├─ assign ───────> SURVEY_ASSIGNED
                              └─ reject ───────> REJECTED (terminal)
SURVEY_ASSIGNED
  ├─ survey synced ────────> SURVEY_SUBMITTED
  └─ reassign ─────────────> SURVEY_ASSIGNED
SURVEY_SUBMITTED
  ├─ request correction ───> CORRECTION_REQUESTED
  ├─ approve ──────────────> APPROVED
  └─ reject ───────────────> REJECTED (terminal)
CORRECTION_REQUESTED
  └─ resubmit ─────────────> SUBMITTED | SURVEY_SUBMITTED
APPROVED
  └─ registration complete > REGISTERED (terminal for the application)
```

Rules:
- Transitions are validated server-side; illegal transitions return `409 Conflict`.
- Every transition writes an audit record with previous state and new state.
- `REJECTED` and `REGISTERED` are terminal. A rejected application is never mutated;
  the citizen starts a new application.

### 6.3 Transfer workflow

```
TRANSFER_REQUESTED
  ├─ ownership verified, parcel check, restriction check (automatic)
  ├─ officer rejects ──────> TRANSFER_REJECTED (terminal)
  └─ officer approves ─────> TRANSFER_APPROVED
                               └─ atomic completion:
                                    close previous ownership_interest (end_date set)
                                    create new ownership_interest (current)
                                    append ownership_history entries
                                    submit transferOwnership to Fabric
                                    issue new certificate
                                    mark previous certificate SUPERSEDED
                                    write audit events
                               └─> TRANSFER_COMPLETED (terminal)
```

Invariant: ownership rows are never updated in place to change the owner and never
deleted. Transfer is close-and-open, not overwrite.

### 6.4 Verification workflow

```
QR scan / certificate number / parcel ID
   └─> lookup certificate
         ├─ not found ──────────────────────> INVALID
         ├─ found: recompute record hash
         │     ├─ hash mismatch ───────────> INVALID (tamper detected)
         │     └─ hash match
         │           ├─ status REVOKED ────> REVOKED
         │           ├─ status SUSPENDED ──> SUSPENDED
         │           ├─ status SUPERSEDED ─> SUPERSEDED (+ pointer to successor)
         │           └─ status ACTIVE
         │                 └─ confirm ledger anchor via verifyRecord
         │                       ├─ ledger mismatch/absent ─> INVALID
         │                       └─ ledger confirms ───────> VALID
         └─> log verification attempt (certificate_verifications)
```

---

## 7. Deliverables

### 7.1 Software deliverables

| # | Deliverable | Milestone |
|---|---|---|
| D-01 | Monorepo with workspace tooling and Git configuration | M1 |
| D-02 | Docker Compose stack: PostGIS, Keycloak, object storage, API, web, Fabric | M1, M7 |
| D-03 | FastAPI backend with service/repository layers and OpenAPI | M1→M9 |
| D-04 | Next.js officer/admin/public web application | M1→M9 |
| D-05 | React Native + TypeScript mobile application (one app, role-aware) | M1→M9 |
| D-06 | PostgreSQL/PostGIS schema with Alembic migrations and spatial indexes | M3 |
| D-07 | Keycloak realm export with roles and clients | M2 |
| D-08 | GIS validation service (validity, area, perimeter, overlap, duplicate, adjacency) | M3 |
| D-09 | Offline-capable survey module with encrypted store and sync engine | M5 |
| D-10 | Hyperledger Fabric dev network, chaincode, backend gateway client | M7 |
| D-11 | Certificate PDF generator with QR and watermark | M8 |
| D-12 | Public verification endpoint and page with the five statuses | M8 |
| D-13 | Ownership transfer workflow with preserved history | M9 |
| D-14 | Audit logging across all required events | M3→M9 |
| D-15 | Reporting counters | M6→M9 |
| D-16 | Seed/demo dataset | M10 (stub from M3) |
| D-17 | Test suites: unit, integration, API, GIS, blockchain, mobile, E2E | M10 (added per milestone) |
| D-18 | `.env.example` and environment configuration | M1 |

### 7.2 Documentation deliverables

| # | Deliverable | Milestone |
|---|---|---|
| D-19 | `README.md` | M0 skeleton, M1 quick start, updated each milestone |
| D-20 | `AGENTS.md` working rules | M0 |
| D-21 | `docs/prototype/PR1-SCOPE.md` | M0 |
| D-22 | `docs/architecture/ARCHITECTURE.md` | M0, refined per milestone |
| D-23 | `docs/architecture/adr/*` | M0 baseline ADRs, then as needed |
| D-24 | `docs/database/DATABASE.md` | M0 overview, M3 detail |
| D-25 | `docs/api/API.md` | M0 conventions, then per milestone |
| D-26 | `docs/blockchain/BLOCKCHAIN.md` | M0 design, M7 detail |
| D-27 | `docs/security/SECURITY.md` | M0 baseline, updated per milestone |
| D-28 | `docs/prototype/DEMO-GUIDE.md` | M0 outline, M10 final |
| D-29 | Installation guide | M10 |
| D-30 | This planning document | M0 |

### 7.3 M0 deliverable set (produced now)

`docs/prototype/PR1-M0-PLANNING.md`, `docs/prototype/PR1-SCOPE.md`,
`docs/architecture/ARCHITECTURE.md`, `docs/architecture/adr/` (index + 8 baseline ADRs),
`docs/database/DATABASE.md`, `docs/api/API.md`, `docs/blockchain/BLOCKCHAIN.md`,
`docs/security/SECURITY.md`, `docs/prototype/DEMO-GUIDE.md`, `README.md`, `AGENTS.md`.

No application code, no Docker Compose, no package manifests. Those begin at M1.

---

## 8. Technology confirmation

The mandated stack is confirmed without deviation. No substitutions are proposed.

| Layer | Technology | Status | Notes |
|---|---|---|---|
| Mobile | React Native + TypeScript | **Confirmed, mandatory** | One shared app, Android + iOS, role-aware navigation. Android is the PR1 hands-on device-validation platform; iOS parity is maintained in code and configuration (ADR-0011) |
| Web | Next.js + React + TypeScript | **Confirmed** | App Router, server components where sensible |
| Backend | Python + FastAPI | **Confirmed** | Pydantic v2, SQLAlchemy 2.x, Alembic, DI, service + repository layers |
| Database | PostgreSQL + PostGIS | **Confirmed, mandatory** | Geometry columns only; no coordinate text |
| Blockchain | Hyperledger Fabric | **Confirmed, mandatory** | Permissioned trust/audit layer; no public chain, no tokens |
| Identity | Keycloak | **Confirmed** | OIDC, OAuth 2.0, RBAC, refresh tokens |
| Object storage | S3-compatible object storage — **SeaweedFS** in PR1 | **Changed at M1, flagged** | MinIO's community edition was archived and its public images withdrawn, so it cannot be pulled. The requirement ("MinIO or another S3-compatible object storage solution") is unchanged. Access is exclusively via the S3 API, so the store is interchangeable. See **ADR-0012** |
| Infrastructure | Docker + Docker Compose | **Confirmed** | No Kubernetes in PR1 |

### 8.1 Supporting library choices (prototype defaults, revisable without ADR)

| Concern | Choice | Rationale |
|---|---|---|
| API migrations | Alembic | Mandated |
| Spatial ORM binding | GeoAlchemy2 | Standard PostGIS binding for SQLAlchemy |
| PDF generation | WeasyPrint (HTML/CSS → PDF) | Server-side, templated, watermark-friendly, no headless browser |
| QR generation | `qrcode` + Pillow (API side) | Simple, embeds into PDF |
| Fabric client | Fabric Gateway (gRPC) from the API service | Current Fabric client model |
| Chaincode language | TypeScript (`fabric-contract-api`) | Shares types/tooling with the rest of the repo |
| Mobile maps | MapLibre GL Native (React Native) | Open source, offline tile support, no vendor key required |
| Web maps | MapLibre GL JS | Same renderer family as mobile |
| Mobile local DB | SQLite via OP-SQLite with SQLCipher encryption | See §14 and ADR-0004 |
| Mobile secure key storage | OS keystore/keychain via react-native-keychain | DB key never in JS storage |
| Mobile state/data | TanStack Query + Zustand | Server cache + local UI state separation |
| Web/mobile forms | React Hook Form + Zod (shared `packages/validation`) | Single validation source mirrored to Pydantic |
| Testing | pytest + httpx (API), Vitest/Jest + RTL (web/mobile), Playwright (E2E), Detox optional (mobile E2E) | Conventional per ecosystem |

### 8.2 Change control

Any change to a row in §8 table (the mandated stack) requires an ADR and explicit
approval. Changes to §8.1 supporting choices require a note in the milestone report.

---

## 9. Repository structure

Monorepo, pnpm workspaces for JS/TS packages, uv/pip + venv for the Python API.

```
sl-dlrbvp/
├── apps/
│   ├── api/                          # FastAPI backend
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── core/                 # config, security, logging, errors, deps
│   │   │   ├── db/                   # session, base, PostGIS types
│   │   │   ├── models/               # SQLAlchemy ORM models
│   │   │   ├── schemas/              # Pydantic request/response models
│   │   │   ├── repositories/         # data access
│   │   │   ├── services/             # business logic
│   │   │   │   ├── applications/
│   │   │   │   ├── surveys/
│   │   │   │   ├── gis/
│   │   │   │   ├── ownership/
│   │   │   │   ├── certificates/
│   │   │   │   ├── blockchain/
│   │   │   │   ├── audit/
│   │   │   │   └── storage/
│   │   │   ├── api/v1/routers/       # HTTP routers
│   │   │   └── workers/              # async jobs (anchoring, PDF, sync post-processing)
│   │   ├── alembic/
│   │   ├── tests/                    # unit, integration, api, gis, blockchain
│   │   ├── pyproject.toml
│   │   └── Dockerfile
│   ├── web/                          # Next.js officer/admin/public portal
│   │   ├── src/app/
│   │   │   ├── (auth)/
│   │   │   ├── (officer)/
│   │   │   ├── (admin)/
│   │   │   └── (public)/verify/
│   │   ├── src/components/
│   │   ├── src/lib/                  # api client, auth, map helpers
│   │   ├── tests/
│   │   └── Dockerfile
│   └── mobile/                       # React Native (one app, Android + iOS)
│       ├── src/
│       │   ├── navigation/           # role-aware navigators
│       │   ├── screens/
│       │   │   ├── shared/
│       │   │   ├── citizen/
│       │   │   └── surveyor/
│       │   ├── features/
│       │   │   ├── auth/
│       │   │   ├── applications/
│       │   │   ├── survey/
│       │   │   ├── gps/
│       │   │   ├── camera/
│       │   │   ├── qr/
│       │   │   └── sync/
│       │   ├── offline/              # schema, migrations, repositories, queue
│       │   ├── native/               # thin TS interfaces over native modules
│       │   ├── services/             # api client, token store
│       │   └── theme/
│       ├── android/
│       ├── ios/
│       └── __tests__/
├── blockchain/
│   ├── network/                      # Fabric dev network compose, crypto config, channel artifacts
│   ├── chaincode/
│   │   └── landregistry/             # TypeScript chaincode + unit tests
│   └── scripts/                      # up/down, channel create, chaincode deploy
├── packages/
│   ├── shared-types/                 # DTOs, enums, status unions shared web+mobile
│   ├── validation/                   # Zod schemas mirrored to Pydantic
│   └── config/                       # shared eslint/tsconfig/prettier presets
├── infrastructure/
│   ├── docker/                       # service Dockerfiles, keycloak realm, objectstore cfg, postgis init
│   └── scripts/                      # bootstrap, seed, reset, health-check
├── docs/
│   ├── architecture/
│   │   ├── ARCHITECTURE.md
│   │   └── adr/
│   ├── database/DATABASE.md
│   ├── api/API.md
│   ├── blockchain/BLOCKCHAIN.md
│   ├── security/SECURITY.md
│   └── prototype/
│       ├── PR1-SCOPE.md
│       ├── PR1-M0-PLANNING.md
│       └── DEMO-GUIDE.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── AGENTS.md
└── README.md
```

### 9.1 Deviation from the suggested layout

Two refinements, both minor and recorded in ADR-0008:

1. The suggested layout lists `apps/mobile`, `apps/web`, `apps/api`; this plan keeps the
   same three apps but orders directories `api`, `web`, `mobile` alphabetically. Cosmetic.
2. `infrastructure/docker/` holds per-service Dockerfiles for infrastructure-only
   containers (Keycloak DB init, object store config, PostGIS init). Application Dockerfiles live
   beside their app for build-context simplicity.

The root of the Git repository is the workspace root (`c:\Land Reg Prt`). The
`sl-dlrbvp/` name above denotes the repository itself, not an extra nested folder.

---

## 10. Architecture diagram

### 10.1 System context

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                               CLIENT LAYER                                  │
│                                                                             │
│  ┌──────────────────────────────┐    ┌──────────────────────────────────┐   │
│  │  React Native (TypeScript)   │    │  Next.js (React + TypeScript)    │   │
│  │  ONE shared app              │    │                                  │   │
│  │  ├─ Citizen navigator        │    │  ├─ Officer portal               │   │
│  │  ├─ Surveyor navigator       │    │  ├─ District admin               │   │
│  │  ├─ Offline survey engine    │    │  ├─ National admin               │   │
│  │  ├─ Encrypted SQLite store   │    │  └─ Public verification (open)   │   │
│  │  └─ Sync queue               │    │                                  │   │
│  └───────────┬──────────────────┘    └───────────────┬──────────────────┘   │
└──────────────┼───────────────────────────────────────┼──────────────────────┘
               │  HTTPS / JSON (OIDC bearer tokens)    │
               └───────────────────┬───────────────────┘
                                   ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                        APPLICATION LAYER — FastAPI                          │
│                                                                             │
│  Routers (API v1)  →  Services (business logic)  →  Repositories            │
│  ├─ auth           ├─ ApplicationService      ├─ ParcelRepository           │
│  ├─ applications   ├─ SurveyService           ├─ SurveyRepository           │
│  ├─ surveys        ├─ GisValidationService    ├─ OwnershipRepository        │
│  ├─ sync           ├─ OwnershipService        ├─ CertificateRepository      │
│  ├─ parcels        ├─ CertificateService      ├─ AuditRepository            │
│  ├─ certificates   ├─ BlockchainService       └─ ...                        │
│  ├─ transfers      ├─ AuditService                                          │
│  ├─ verify (public)├─ StorageService                                        │
│  ├─ admin          └─ NotificationService                                   │
│  └─ reports                                                                 │
│                                                                             │
│  Cross-cutting: OIDC validation · RBAC guards · district scoping ·          │
│  Pydantic validation · structured logging · correlation IDs ·               │
│  error sanitisation · rate limiting · audit interceptor                     │
└───┬──────────────┬─────────────────┬──────────────────┬─────────────────┬───┘
    │              │                 │                  │                 │
    ▼              ▼                 ▼                  ▼                 ▼
┌─────────┐  ┌───────────┐  ┌────────────────┐  ┌─────────────┐  ┌────────────┐
│Keycloak │  │ ObjStore  │  │ PostgreSQL 16  │  │ Hyperledger │  │ Notif.     │
│ OIDC    │  │ S3 object │  │ + PostGIS 3.x  │  │ Fabric      │  │ (in-app)   │
│ realms  │  │ storage   │  │                │  │ dev network │  │            │
│ roles   │  │ ├─docs    │  │ ├─ relational  │  │ ├─ Org:NLA  │  │            │
│ clients │  │ ├─photos  │  │ ├─ geometry    │  │ ├─ Org:DLA  │  │            │
│ tokens  │  │ └─certs   │  │ ├─ GiST index  │  │ ├─ orderer  │  │            │
│         │  │           │  │ └─ audit log   │  │ ├─ channel  │  │            │
│         │  │           │  │                │  │ └─ chaincode│  │            │
└─────────┘  └───────────┘  └────────────────┘  └─────────────┘  └────────────┘
```

### 10.2 Registration sequence (component view)

```
Mobile          API              PostGIS          ObjStore     Fabric
  │  POST /surveys/{id}/sync       │                │             │
  ├──────────────►│                │                │             │
  │               │ upload photos  │                │             │
  │               ├───────────────────────────────►  │             │
  │               │ validate geometry (ST_IsValid)  │             │
  │               ├──────────────►│                 │             │
  │               │ area/perimeter (projected CRS)  │             │
  │               ├──────────────►│                 │             │
  │               │ overlap (ST_Overlaps/Intersects)│             │
  │               ├──────────────►│                 │             │
  │  202 + report │                │                │             │
  ◄───────────────┤                │                │             │
                  │   [officer approves via web]    │             │
                  │ INSERT parcel + ownership + history + audit   │
                  ├──────────────►│                 │             │
                  │ compute record hash             │             │
                  │ registerParcel / registerOwnership           │
                  ├────────────────────────────────────────────► │
                  │  txId + timestamp                            │
                  ◄──────────────────────────────────────────────┤
                  │ render certificate PDF + QR     │             │
                  │ store PDF ──────────────────►   │             │
                  │ issueCertificate(certHash) ─────────────────► │
                  │ persist blockchain_transactions, certificates │
                  ├──────────────►│                 │             │
```

### 10.3 Architectural principles

1. **API is the only writer of record.** Mobile and web never talk to PostGIS, object storage,
   Keycloak admin APIs or Fabric directly.
2. **Database is the system of record; the ledger is the integrity witness.** Fabric
   holds hashes and event references, not authoritative business records.
3. **Server-side authority for all validation.** Client-side checks are UX affordances.
4. **Append-only history.** Ownership, audit and certificate lifecycle are never
   destructively mutated.
5. **Thin native surface.** Native modules are OS-capability adapters behind TypeScript
   interfaces, with no business logic.
6. **Modular monolith, not microservices.** One API service with clear internal module
   boundaries.

---

## 11. Database entity overview

PostgreSQL 16 + PostGIS 3.x. Conventions: `snake_case` plural table names, `uuid`
primary keys (`gen_random_uuid()`), `created_at`/`updated_at` timestamptz, soft
transitions via status columns rather than deletes, foreign keys always declared.

### 11.1 Entity groups

**Identity & access**
| Table | Purpose | Key fields |
|---|---|---|
| `users` | Local projection of Keycloak subjects | `id`, `keycloak_sub` (unique), `email`, `status`, `district_id` |
| `roles` | Role catalogue mirroring Keycloak realm roles | `id`, `code`, `name` |
| `permissions` | Fine-grained permission catalogue | `id`, `code`, `description` |
| `user_roles` | User↔role assignment | `user_id`, `role_id` |
| `role_permissions` | Role↔permission mapping | `role_id`, `permission_id` |
| `persons` | Natural-person details (citizens, buyers) | `id`, `user_id?`, `full_name`, `national_id_ref`, `phone`, `is_synthetic` |

**Administrative geography**
| Table | Purpose | Key fields |
|---|---|---|
| `districts` | Prototype districts | `id`, `code`, `name`, `boundary geometry(MultiPolygon,4326)` |
| `chiefdoms` | Chiefdoms within districts | `id`, `district_id`, `name`, `boundary` |
| `communities` | Communities/localities | `id`, `chiefdom_id`, `name`, `centroid geometry(Point,4326)` |

**Parcels & spatial**
| Table | Purpose | Key fields |
|---|---|---|
| `parcels` | Registered/provisional parcels | `id`, `parcel_code` (unique), `district_id`, `chiefdom_id`, `community_id`, `geometry geometry(MultiPolygon,4326)`, `area_sqm`, `perimeter_m`, `status`, `land_use`, `record_hash` |
| `parcel_boundaries` | Ordered boundary vertices as registered | `id`, `parcel_id`, `sequence`, `point geometry(Point,4326)`, `source` |
| `restrictions` | Restrictions on dealings (stub) | `id`, `parcel_id`, `type`, `status`, `note` |
| `encumbrances` | Charges/mortgages (stub) | `id`, `parcel_id`, `type`, `status`, `holder` |

**Applications & documents**
| Table | Purpose | Key fields |
|---|---|---|
| `registration_applications` | Citizen applications | `id`, `reference_no` (unique), `applicant_person_id`, `district_id`, `chiefdom_id`, `community_id`, `declared_area_sqm`, `locality_description`, `acquisition_basis`, `status`, `submitted_at`, `parcel_id?` |
| `application_documents` | Uploaded documents | `id`, `application_id`, `document_type`, `object_key`, `mime_type`, `size_bytes`, `sha256`, `uploaded_by` |
| `document_hashes` | Hash ledger for any stored object | `id`, `object_key`, `sha256`, `algorithm`, `computed_at`, `anchored_tx_id?` |

**Surveys**
| Table | Purpose | Key fields |
|---|---|---|
| `surveys` | Survey tasks and results | `id`, `application_id`, `assigned_surveyor_id`, `assigned_by`, `instructions`, `due_date`, `status`, `captured_geometry geometry(Polygon,4326)`, `computed_area_sqm`, `computed_perimeter_m`, `device_id`, `client_survey_uuid` (unique), `synced_at` |
| `survey_points` | Captured GNSS vertices | `id`, `survey_id`, `sequence`, `point geometry(Point,4326)`, `accuracy_m`, `altitude_m`, `captured_at` |
| `survey_photos` | Field photographs | `id`, `survey_id`, `object_key`, `sha256`, `taken_at`, `location geometry(Point,4326)`, `caption` |
| `survey_validations` | Server GIS validation results | `id`, `survey_id`, `is_valid`, `validity_reason`, `overlap_count`, `duplicate_detected`, `report jsonb`, `validated_at` |

**Ownership & transfers**
| Table | Purpose | Key fields |
|---|---|---|
| `ownership_interests` | Ownership of record (current and closed) | `id`, `parcel_id`, `person_id`, `interest_type`, `share_numerator`, `share_denominator`, `start_date`, `end_date?`, `is_current`, `created_by`, `source_event` |
| `ownership_history` | Append-only ownership event log | `id`, `parcel_id`, `ownership_interest_id`, `event_type`, `previous_interest_id?`, `effective_at`, `recorded_at`, `blockchain_tx_id?` |
| `transfers` | Transfer requests and outcomes | `id`, `reference_no`, `parcel_id`, `from_person_id`, `to_person_id`, `requested_by`, `status`, `reviewed_by?`, `decision_reason?`, `requested_at`, `completed_at?` |

**Certificates & verification**
| Table | Purpose | Key fields |
|---|---|---|
| `certificates` | Issued prototype certificates | `id`, `certificate_no` (unique), `parcel_id`, `ownership_interest_id`, `status`, `issued_at`, `issued_by`, `object_key`, `content_hash`, `qr_token` (unique), `superseded_by_id?`, `revoked_reason?` |
| `certificate_verifications` | Verification attempt log | `id`, `certificate_id?`, `lookup_value`, `lookup_type`, `result_status`, `hash_match`, `chain_match`, `client_ip_hash`, `verified_at` |

**Blockchain**
| Table | Purpose | Key fields |
|---|---|---|
| `blockchain_transactions` | Ledger submission records | `id`, `tx_id`, `channel`, `chaincode`, `function_name`, `payload_hash`, `entity_type`, `entity_id`, `status`, `submitted_at`, `confirmed_at?`, `error?`, `correlation_id` |

**Workflow, audit, notifications**
| Table | Purpose | Key fields |
|---|---|---|
| `workflow_tasks` | Assigned work items | `id`, `task_type`, `entity_type`, `entity_id`, `assignee_id`, `status`, `due_date` |
| `approval_records` | Officer decisions | `id`, `entity_type`, `entity_id`, `decision`, `decided_by`, `reason?`, `decided_at` |
| `audit_logs` | Append-only audit trail | `id`, `actor_user_id?`, `actor_role`, `event_type`, `target_type`, `target_id`, `previous_state jsonb?`, `new_state jsonb?`, `correlation_id`, `ip_hash`, `occurred_at` |
| `notifications` | In-app notifications | `id`, `user_id`, `type`, `title`, `body`, `entity_type?`, `entity_id?`, `read_at?`, `created_at` |
| `institutions` | Reference institutions (issuing authority labels) | `id`, `code`, `name`, `type` |

### 11.2 Relationship summary

```
districts ─< chiefdoms ─< communities
districts ─< parcels >─ communities
persons ─< registration_applications >─ districts
registration_applications ─< application_documents
registration_applications ─1 surveys ─< survey_points
                                     ─< survey_photos
                                     ─1 survey_validations
registration_applications ─1 parcels (on approval)
parcels ─< parcel_boundaries
parcels ─< ownership_interests >─ persons
parcels ─< ownership_history
parcels ─< certificates
parcels ─< transfers
parcels ─< restrictions, encumbrances
certificates ─< certificate_verifications
certificates ─0..1 certificates (superseded_by_id, self-reference)
* ─< audit_logs (polymorphic target)
* ─< blockchain_transactions (polymorphic entity)
```

### 11.3 Spatial and integrity rules

- All geometry columns are typed PostGIS geometry with SRID 4326. No text coordinates.
- GiST indexes: `parcels.geometry`, `survey_points.point`, `districts.boundary`,
  `chiefdoms.boundary`, `survey_photos.location`, `surveys.captured_geometry`.
- Partial unique index enforcing one current full-ownership interest per parcel:
  `UNIQUE (parcel_id) WHERE is_current AND interest_type = 'FREEHOLD_SOLE'`.
- Partial unique index enforcing one active certificate per parcel:
  `UNIQUE (parcel_id) WHERE status = 'ACTIVE'`.
- `audit_logs` has no UPDATE/DELETE grant for the application role.
- `is_synthetic` flag defaults true on `persons` for PR1; seed data sets it explicitly.

---

## 12. Blockchain topology overview

### 12.1 Development network topology (PR1)

```
┌────────────────────────── Fabric dev network (Docker Compose) ──────────────────────────┐
│                                                                                         │
│   Org1: NationalLandAuthority (NLA)         Org2: DistrictLandAuthority (DLA)           │
│   ┌─────────────────────────────┐           ┌─────────────────────────────┐             │
│   │ peer0.nla.sl-dlrbvp.local   │           │ peer0.dla.sl-dlrbvp.local   │             │
│   │  ├─ chaincode: landregistry │           │  ├─ chaincode: landregistry │             │
│   │  ├─ CouchDB state DB        │           │  ├─ CouchDB state DB        │             │
│   │  └─ endorsing + committing  │           │  └─ endorsing + committing  │             │
│   └─────────────────────────────┘           └─────────────────────────────┘             │
│   ┌─────────────────────────────┐           ┌─────────────────────────────┐             │
│   │ ca.nla.sl-dlrbvp.local      │           │ ca.dla.sl-dlrbvp.local      │             │
│   └─────────────────────────────┘           └─────────────────────────────┘             │
│                                                                                         │
│   Orderer org: OrdererOrg                                                               │
│   ┌──────────────────────────────────────────────────────────────┐                      │
│   │ orderer.sl-dlrbvp.local — Raft, single node (dev only)       │                      │
│   └──────────────────────────────────────────────────────────────┘                      │
│                                                                                         │
│   Channel: landchannel   (members: NLA, DLA)                                            │
│   Endorsement policy: AND('NLAMSP.peer','DLAMSP.peer')                                  │
│   State DB: CouchDB (rich query for history endpoints)                                  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
                                   ▲
                                   │ gRPC (Fabric Gateway), mTLS
                                   │
                    ┌──────────────┴───────────────┐
                    │ FastAPI BlockchainService    │
                    │  ├─ identity: NLA app user   │
                    │  ├─ submit (write) / evaluate │
                    │  ├─ retry + idempotency key  │
                    │  └─ persists tx to Postgres  │
                    └──────────────────────────────┘
```

Dev-only simplifications, all documented in ADR-0003: single orderer (no Raft cluster),
TLS with locally generated test certificates, cryptogen-generated material, both peers on
one host. Production topology (multiple orderers, HSM-backed identities, per-district
orgs) is explicitly out of scope.

### 12.2 Chaincode contract (`landregistry`)

| Function | Type | Arguments (hash-only payloads) | Effect |
|---|---|---|---|
| `registerParcel` | submit | `parcelId`, `recordHash`, `districtCode`, `approvalRef`, `timestamp` | Creates parcel anchor state |
| `registerOwnership` | submit | `parcelId`, `ownershipRef`, `ownershipHash`, `effectiveAt`, `approvalRef` | Creates current ownership anchor |
| `transferOwnership` | submit | `parcelId`, `previousOwnershipRef`, `newOwnershipRef`, `newOwnershipHash`, `transferRef`, `effectiveAt` | Closes previous anchor, opens new, preserves history |
| `issueCertificate` | submit | `certificateNo`, `parcelId`, `ownershipRef`, `certificateHash`, `issuedAt` | Records certificate anchor as ACTIVE |
| `revokeCertificate` | submit | `certificateNo`, `reasonCode`, `revokedAt` | Marks anchor REVOKED |
| `supersedeCertificate` | submit | `certificateNo`, `successorCertificateNo`, `supersededAt` | Marks anchor SUPERSEDED (used by transfer) |
| `verifyRecord` | evaluate | `recordType`, `recordId`, `expectedHash` | Returns match/mismatch + anchor status |
| `getParcelHistory` | evaluate | `parcelId` | Returns ordered key history for the parcel anchor |

Notes:
- `supersedeCertificate` is additive to the master-prompt list; it keeps supersession a
  first-class ledger event instead of overloading `revokeCertificate`. Recorded in ADR-0003.
- All submits are idempotent on a `correlationId` so retries cannot double-anchor.
- Chaincode rejects any argument that looks like personal data (length/shape checks on
  hash fields: 64-char lowercase hex required).

### 12.3 On-chain / off-chain split

| Data | Location | Reason |
|---|---|---|
| Parcel reference (`parcel_code`/UUID) | On-chain | Non-identifying pointer |
| Parcel record hash | On-chain | Integrity witness |
| Ownership state reference + hash | On-chain | Integrity without identity |
| Certificate number + certificate hash | On-chain | Public verification |
| Registration/transfer/approval events + timestamps | On-chain | Auditability |
| Transaction ID | Off-chain mirror of on-chain fact | Lookup convenience |
| Owner names, national ID refs, contacts, addresses | **Off-chain only** | Immutable ledger must not hold personal data |
| Documents, survey photos, notes | **Off-chain only (object storage)** | Size + privacy |
| Full parcel geometry | **Off-chain only (PostGIS)** | Size; only its hash is anchored |
| Application content, officer notes, dispute data | **Off-chain only** | Privacy |

### 12.4 Hash construction

`record_hash = SHA256(canonical_json(record_projection))` where `canonical_json` sorts
keys, normalises numbers to fixed precision, and includes an explicit `hash_version`.
Projections are defined per entity in `docs/blockchain/BLOCKCHAIN.md` so hashes are
reproducible at verification time. Geometry contributes as its EWKB SHA-256, computed in
PostGIS, so re-reading the geometry yields the identical digest.

### 12.5 Failure handling

Anchoring is asynchronous and retried. If anchoring fails, the parcel/ownership record
still exists with `blockchain_status = PENDING`, the certificate is **not** issued, and
the officer sees an explicit "awaiting ledger confirmation" state. No milestone may ship
a fabricated transaction ID.

---

## 13. Mobile architecture

One React Native + TypeScript application for Android and iOS, with role-aware
navigation. No separate native apps, no Flutter.

### 13.1 Layered structure

```
┌────────────────────────────────────────────────────────────────────┐
│ Presentation: screens + components (role-scoped folders)           │
├────────────────────────────────────────────────────────────────────┤
│ Navigation: RootNavigator → AuthStack | CitizenTabs | SurveyorTabs │
│             role resolved from ID token claims                     │
├────────────────────────────────────────────────────────────────────┤
│ Feature modules: auth · applications · survey · gps · camera · qr  │
│                  · sync · notifications                            │
├────────────────────────────────────────────────────────────────────┤
│ Domain/business logic (pure TypeScript, unit-testable)             │
│   polygon builder · local area/perimeter · validation (shared Zod) │
├────────────────────────────────────────────────────────────────────┤
│ Data layer                                                         │
│   ├─ ApiClient (fetch + token refresh + retry)                     │
│   ├─ OfflineRepository (encrypted SQLite)                          │
│   ├─ OutboxQueue (sync jobs)                                       │
│   └─ TanStack Query cache                                          │
├────────────────────────────────────────────────────────────────────┤
│ Native adapter interfaces (TypeScript contracts, no logic)         │
│   IGeolocation · ICamera · ISecureStore · IQrScanner · IFileSystem │
├────────────────────────────────────────────────────────────────────┤
│ Native modules (minimal, justified, documented)                    │
│   Kotlin: foreground GNSS service (continuous capture)             │
│   Swift: equivalent background location authorisation bridge       │
└────────────────────────────────────────────────────────────────────┘
```

### 13.2 Native module policy

Only two native additions are anticipated, both OS-capability adapters:

| Module | Justification | Business logic |
|---|---|---|
| GNSS foreground/background location service (Kotlin + Swift) | Reliable continuous high-accuracy capture during a field survey requires OS foreground-service / background-location handling that JS alone cannot guarantee | None — emits raw fixes to TS |
| SQLCipher-backed SQLite binding | Encryption at rest for survey data; provided by OP-SQLite, not hand-written | None |

Both sit behind the TypeScript interfaces in §13.1. Any further native module needs an
ADR.

### 13.3 Role-aware navigation

```
RootNavigator
├─ unauthenticated → AuthStack (Splash, Login, Register, ForgotPassword)
└─ authenticated → role switch on realm_access.roles
   ├─ citizen → CitizenTabs
   │    ├─ Dashboard · MyProperties → PropertyDetails → Certificate
   │    ├─ Applications → NewApplication → ApplicationForm → DocumentUpload → Status
   │    ├─ Verify (QRScanner → VerificationResult)
   │    ├─ Transfer (TransferRequest)
   │    └─ Notifications · Profile
   └─ surveyor → SurveyorTabs
        ├─ Dashboard · AssignedSurveys → SurveyDetails
        ├─ Capture (GpsCapture → BoundaryMap → Photos → Notes → SubmitSurvey)
        ├─ Offline (OfflineRecords → SyncStatus)
        └─ Notifications · Profile
```

A user holding both roles sees a role switcher; navigation is driven by token claims, and
every screen's data access is still authorised server-side.

### 13.4 Screens committed for PR1

Citizen: Splash, Login, Register, Dashboard, New Land Application, Application Form,
Document Upload, Application Status, My Properties, Property Details, Certificate,
QR Scanner, Transfer Request, Notifications, Profile.

Surveyor: Dashboard, Assigned Surveys, Survey Details, GPS Capture, Boundary Map,
Photos, Notes, Offline Records, Sync Status, Submit Survey.

---

## 14. Offline-sync approach

### 14.1 Local persistence decision

**Chosen: SQLite via OP-SQLite with SQLCipher (AES-256) encryption at rest, plus a
hand-rolled outbox queue.**

Evaluation:

| Option | Verdict | Reasoning |
|---|---|---|
| Realm | **Rejected** | MongoDB announced deprecation of the Atlas Device SDKs in September 2024 with end-of-life on 30 September 2025. Shipping a prototype on a dead SDK violates the "no deprecated packages" requirement. |
| WatermelonDB | **Rejected for PR1** | Strong sync protocol and good RN performance, but encryption at rest is not a first-class, officially supported feature, and PR1 mandates encrypted local storage for survey data. |
| Plain SQLite (unencrypted) | **Rejected** | Fails the encrypted-local-storage requirement. |
| PowerSync / RxDB with a hosted sync service | **Rejected** | Introduces an external sync backend outside the mandated stack and shifts conflict authority away from the API. |
| **SQLite + SQLCipher via OP-SQLite** | **Selected** | Actively maintained, high-performance JSI binding; SQLCipher support available in the OP-SQLite package; AES-256 encryption at rest; raw SQL suits the geometry/point-sequence data; sync semantics stay under our control and under API authority. |

Sources consulted for currency of the above:
[Atlas Device SDKs deprecation notice](https://www.mongodb.com/docs/atlas/device-sdks/deprecation) ·
[realm-js deprecation statement](https://github.com/realm/realm-js/blob/main/DEPRECATION.md) ·
[SQLCipher support in OP-SQLite](https://releases.powersync.com/announcements/announcing-sqlcipher-support) ·
[Zetetic SQLCipher for React Native](https://www.zetetic.net/sqlcipher/react-native/).
Content was rephrased for compliance with licensing restrictions.

Recorded as **ADR-0004**.

Key management: the SQLCipher passphrase is a random 256-bit key generated on first run,
stored in the OS keystore/keychain via `react-native-keychain` with
`WHEN_UNLOCKED_THIS_DEVICE_ONLY`-class protection. The key never touches AsyncStorage,
JS bundles, or logs. Losing the key means local survey data is unrecoverable, which is
the intended security property; unsynced work is therefore flagged prominently in the UI.

### 14.2 Local schema (mobile)

```
survey_tasks        (client_uuid PK, server_id, application_ref, status, instructions,
                     due_date, downloaded_at, dirty, version)
survey_points_local (id PK, client_uuid FK, sequence, lat, lon, accuracy_m, altitude_m,
                     captured_at, dirty)
survey_photos_local (id PK, client_uuid FK, file_path, sha256, taken_at, lat, lon,
                     caption, upload_state)
survey_notes_local  (id PK, client_uuid FK, body, updated_at, dirty)
outbox              (id PK, job_type, entity_uuid, payload_json, attempts, next_attempt_at,
                     last_error, state, idempotency_key, created_at)
sync_meta           (key PK, value)   -- last_pull_at, device_id, schema_version
```

### 14.3 Sync protocol

**Pull (task download)**
`GET /api/v1/surveys/assigned?updated_since=<cursor>` → upsert tasks locally, store new
cursor. Tasks are downloaded with everything needed to work fully offline (parcel context,
instructions, neighbouring parcel outlines for reference, basemap tiles pre-cached for the
task bounding box).

**Push (outbox drain)**
1. Outbox jobs are ordered and typed: `UPLOAD_PHOTO` → `SYNC_SURVEY` → `SUBMIT_SURVEY`.
2. Photos upload first (binary, resumable, hashed); the survey payload references object
   keys.
3. `POST /api/v1/surveys/{client_survey_uuid}/sync` carries points, polygon, notes, photo
   references, device ID, capture timestamps, and an `Idempotency-Key` header.
4. The server is authoritative: it rebuilds the polygon, runs PostGIS validation, and
   returns a validation report. Local area/perimeter values are replaced by server values.
5. `SUBMIT_SURVEY` transitions the task to `SURVEY_SUBMITTED`.

**Retry policy**
Exponential backoff with jitter: 5s, 15s, 60s, 5m, 30m, then hourly to a 24h cap.
Retries are triggered by connectivity regain (NetInfo), app foreground, and a periodic
timer. Jobs never silently drop; after the cap they stay `BLOCKED` and surface in Sync
Status with the last error.

**Idempotency**
Every outbox job carries a stable `idempotency_key` = `client_survey_uuid + job_type +
content_hash`. The server stores processed keys and returns the original result on
replay, so retry storms cannot create duplicates.

**Conflict detection**
- Each task carries a server `version`. Push includes the version the client last saw.
- Version mismatch → `409 Conflict` with the server's current state.
- Resolution rules: task reassigned to another surveyor → local work is preserved
  read-only and the surveyor is told; task cancelled → local work archived locally and
  flagged; concurrent edits to the same survey from two devices → server keeps the first
  accepted submission, second device enters `CONFLICT` state and can export its capture.
- No silent overwrite in either direction.

**Sync status indicator**
Global badge with five states: `OFFLINE`, `PENDING (n)`, `SYNCING`, `SYNCED`,
`ATTENTION (n)`. Tapping opens Sync Status listing every outbox job, attempt count and
last error.

### 14.4 Offline capability matrix

| Capability | Offline | Notes |
|---|---|---|
| Login | No | Token must be obtained online; cached tokens allow offline session continuation until refresh expiry |
| View assigned tasks | Yes | From local DB |
| GPS capture | Yes | Core requirement |
| Polygon construction + preview | Yes | Local geometry math |
| Map basemap | Yes | Pre-cached tiles for task bbox |
| Photo capture | Yes | Stored in app sandbox, hashed |
| Notes | Yes | |
| Local area/perimeter | Yes | Marked "provisional — pending server validation" |
| Overlap detection | **No** | Server-side only, by design |
| Save survey | Yes | |
| Submit survey | Queued | Executes on reconnect |

---

## 15. Authentication architecture

### 15.1 Components

```
┌──────────────┐   Authorization Code + PKCE   ┌─────────────────────────────┐
│ Next.js web  ├──────────────────────────────►│ Keycloak                    │
│ (confidential│◄──────────────────────────────┤ realm: sl-dlrbvp            │
│  BFF route)  │   code → tokens (server-side) │  clients:                   │
└──────┬───────┘                               │   sl-dlrbvp-web (conf.)     │
       │ httpOnly cookie session               │   sl-dlrbvp-mobile (public, │
       │                                       │     PKCE, no secret)        │
┌──────┴───────┐   Authorization Code + PKCE   │   sl-dlrbvp-api (bearer-only│
│ React Native ├──────────────────────────────►│  realm roles: citizen,      │
│ (public      │◄──────────────────────────────┤    surveyor, land_officer,  │
│  client)     │   tokens in Keychain/Keystore │    district_admin,          │
└──────┬───────┘                               │    national_admin           │
       │                                       │  token lifetimes:           │
       │ Bearer access token                   │    access 15m, refresh 8h   │
       ▼                                       └──────────────┬──────────────┘
┌─────────────────────────────────────────────────────────────┴──────────────┐
│ FastAPI — bearer-only resource server                                      │
│  ├─ JWKS fetch + cache + rotation handling                                 │
│  ├─ verify: signature (RS256), iss, aud, exp, nbf, azp                     │
│  ├─ extract: sub, realm_access.roles, preferred_username, district claim   │
│  ├─ map sub → users row (auto-provision on first call)                     │
│  ├─ dependency guards: require_roles(...), require_district_scope(...)      │
│  └─ audit: every authenticated request carries a correlation ID             │
└────────────────────────────────────────────────────────────────────────────┘
```

### 15.2 Decisions

- **Keycloak is the only identity authority.** The API never stores passwords.
  `users` holds a projection keyed by `keycloak_sub`.
- **Web uses a confidential client with a server-side session.** Tokens live in
  httpOnly, Secure, SameSite=Lax cookies; the browser never holds a raw access token.
  Next.js route handlers proxy API calls and attach the bearer token server-side.
- **Mobile uses a public client with PKCE** (`react-native-app-auth`). Access and
  refresh tokens are stored in Keychain/Keystore, never in AsyncStorage.
- **Refresh**: single-flight refresh with request queueing; refresh-token rotation
  enabled in Keycloak; reuse of a rotated token invalidates the session.
- **Logout**: local token clear + Keycloak RP-initiated logout (`end_session_endpoint`).
- **Authorisation is API-side and role + scope based.** Route guards in web/mobile are
  UX only and are never trusted.
- **District scoping** is applied as a mandatory repository filter for `land_officer`
  and `district_admin`, derived from the user record, not from a client-supplied value.
- **Public endpoints** (`/api/v1/verify/*`) are unauthenticated, rate-limited, and return
  a minimised projection with the owner's name masked server-side. Public and
  authenticated responses use separate schemas, never one schema with conditional
  fields (ADR-0010).
- **Self-registration** is permitted for the `citizen` role only, via Keycloak
  registration, and only in the prototype realm. Officer/admin accounts are created by
  the national admin.

Recorded as **ADR-0005**.

---

## 16. GIS architecture

### 16.1 Coordinate reference systems

| Use | CRS | Reason |
|---|---|---|
| Storage (all geometry columns) | EPSG:4326 (WGS 84) | GNSS-native, interoperable, web-map friendly |
| Measurement (area, perimeter) — PR1 | EPSG:32628 (WGS 84 / UTM zone 28N) | Correct zone for the approved PR1 geography: Western Area Urban and Western Area Rural sit near 13.2°W, inside zone 28N (18°W–12°W). Metric computation requires a projected CRS |
| Display | EPSG:3857 via MapLibre | Standard web mercator tiles |

Measurement rule: `ST_Area(ST_Transform(geom, :measurement_srid))` and
`ST_Perimeter(ST_Transform(geom, :measurement_srid))`, where `measurement_srid` comes from
configuration (`GIS_MEASUREMENT_SRID`, default `32628`) and is resolved in exactly one
place, `GisValidationService`. Computing area directly on 4326 degrees is a defect, not an
option.

**EPSG:32628 is the PR1 measurement CRS, not a nationwide one.** Sierra Leone spans UTM
zones 28N and 29N (the boundary is 12°W), so a national platform requires a zone-aware
transformation or an authoritative national cadastral CRS. That is a recorded, deferred
architectural requirement — see **ADR-0009** — and is out of scope for PR1. To prevent
silent mis-measurement, the validation pipeline rejects geometry whose centroid falls
outside the configured zone's valid longitude band.

**LEGAL / SURVEYING AUTHORITY VALIDATION REQUIRED** on the official national grid or
projection used for cadastral survey in Sierra Leone, and on the accepted geodetic datum.

### 16.2 Validation pipeline (server-side, authoritative)

```
incoming survey points (ordered, with accuracy)
  │
  ├─ 0. zone guard        : centroid within the configured measurement zone's longitude band
  ├─ 1. point sanity      : ≥3 distinct points, lat/lon in national bbox, accuracy ≤ threshold
  ├─ 2. build ring        : ST_MakeLine → ST_AddPoint(close) → ST_MakePolygon
  ├─ 3. validity          : ST_IsValid + ST_IsValidReason
  │                         invalid → report reason; offer ST_MakeValid preview,
  │                         never auto-accept a repaired geometry without officer sight
  ├─ 4. normalise         : ST_Multi, ST_Normalize, consistent ring orientation
  ├─ 5. measurement       : ST_Area / ST_Perimeter in GIS_MEASUREMENT_SRID (PR1: 32628)
  ├─ 6. plausibility      : area within configured min/max for residential parcels
  ├─ 7. duplicate check   : ST_Equals OR (ST_Overlaps AND IoU ≥ 0.98) against registered parcels
  ├─ 8. overlap check     : ST_Intersects (index) → ST_Overlaps/ST_Contains/ST_Within
  │                         → ST_Intersection area + % of candidate parcel
  ├─ 9. adjacency         : ST_Touches, plus ST_DWithin(5m) near-miss advisory
  ├─ 10. containment      : parcel must be ST_Within its declared district boundary
  └─ 11. persist report   : survey_validations.report (jsonb) + audit event
```

Overlap severity classification:

| Severity | Condition | Officer effect |
|---|---|---|
| `NONE` | No intersection | Approve path open |
| `ADVISORY` | Touches only, or within 5 m of a neighbour | Visible note |
| `WARNING` | Overlap area < 1% of either parcel | Must acknowledge with a recorded reason |
| `BLOCKING` | Overlap ≥ 1%, containment, or duplicate | Approval blocked; correction or rejection required |

Thresholds are configuration, not hard-coded, and defaults are documented.

### 16.3 Spatial indexing and performance

- GiST index on every geometry column used in a predicate.
- Overlap queries always lead with the `&&` bounding-box operator so the index is used,
  then refine with the exact predicate.
- `parcels` carries a generated `bbox` column only if profiling shows a need; not
  assumed.

### 16.4 Map delivery

- Officer/admin web map: MapLibre GL JS consuming parcel GeoJSON from
  `GET /api/v1/parcels/geojson?bbox=...` with district scoping applied server-side.
- Mobile map: MapLibre GL Native with pre-cached raster/vector tiles for the task bbox;
  survey polygon rendered from local data so it works fully offline.
- No parcel-overlap logic runs in any client. Clients render the server's report.

---

## 17. Security baseline

### 17.1 Controls committed for PR1

| Area | Control |
|---|---|
| Authentication | Keycloak OIDC, RS256 JWT verification, JWKS rotation, PKCE for mobile, confidential client + httpOnly session for web |
| Authorisation | Role guards on every non-public endpoint; mandatory district scoping; ownership checks on citizen resources; no client-trusted authorisation |
| Transport | TLS-ready configuration; HSTS, secure cookies and TLS termination documented for deployment; local dev may use HTTP on loopback only |
| Input validation | Pydantic v2 models on every request; Zod mirrors on clients; strict types; rejection of unknown fields |
| File upload | Allowlist of MIME types (PDF, JPEG, PNG), magic-byte sniffing (not just extension), per-file size cap (10 MB documents / 8 MB photos), per-application count cap, filename sanitisation, randomised object keys |
| Object storage | Private buckets; no public read; time-limited presigned URLs (≤5 min) issued only after an authorisation check; object keys are opaque UUIDs (secure object references) |
| SQL injection | SQLAlchemy parameter binding throughout; no string-concatenated SQL; PostGIS functions called with bound parameters |
| Rate limiting | Public verification, login proxy, and upload endpoints rate-limited per IP and per subject |
| Error handling | Sanitised client-facing errors with error codes and correlation IDs; stack traces and DB messages never returned |
| Logging | Structured JSON logs with correlation ID; PII and token redaction filters; no secrets logged |
| Audit | Append-only `audit_logs` for every event in §17 of the master prompt, with actor, role, event, target, timestamps, previous/new state, correlation ID |
| Secrets | Environment variables only; `.env.example` holds placeholders; `.env` git-ignored; no credentials in code, compose files, or docs |
| Mobile storage | SQLCipher AES-256 local DB; key in Keystore/Keychain; tokens in secure storage; screenshot suppression on certificate/document screens; no sensitive data in logs |
| Ledger privacy | Hash-only payloads; chaincode argument shape checks to prevent accidental PII anchoring |
| Dependencies | Pinned versions; no deprecated packages (hence no Realm); lockfiles committed |
| Data minimisation | Public verification returns a minimised projection with no contacts, documents, coordinates or notes; owner name masked server-side by default (`PUBLIC_OWNER_NAME_DISCLOSURE=MASKED`); separate public and authenticated response schemas (ADR-0010) |

### 17.2 Deliberately deferred (documented, not silently skipped)

MFA, full penetration test, WAF, field-level database encryption, key management via
HSM/KMS, formal threat model sign-off, SIEM integration, automated dependency scanning in
CI. All recommended before any pilot with real data.

### 17.3 Prototype-data safety rule

PR1 must never be loaded with real citizen data. The seed loader refuses to run against a
database whose `institutions.code` reference data is not flagged as prototype, and every
UI surface carries a prototype banner.

---

## 18. Prototype milestone plan

Order is fixed. Each milestone ends with a report, updated docs, and an approval gate.

| Milestone | Objective | Key deliverables | Exit condition |
|---|---|---|---|
| **M0** | Planning & readiness | This plan + source-of-truth docs + baseline ADRs | Plan approved |
| **M1** | Foundation | Monorepo, Git config, `.env.example`, Docker Compose (PostGIS, Keycloak, object storage), FastAPI starter, Next.js starter, React Native starter, health checks | All core services start; `/health` green for API, DB, Keycloak, object storage |
| **M2** | Authentication & roles | Keycloak realm + 6 roles + 3 clients, login on web and mobile, bearer verification, role guards, protected routes/screens | A user sees only authorised functions; unauthorised calls return 403 with audit entries |
| **M3** | Database & GIS | Full schema, Alembic migrations, parcel/survey/ownership models, geometry columns, GiST indexes, GIS validation service | Valid polygons store and retrieve; overlaps detected server-side with a report |
| **M4** | Citizen registration | Application screens (mobile + web where relevant), application API, document upload, draft save, submit, status tracking | Citizen submits a complete application with documents and tracks status |
| **M5** | Surveyor mobile workflow | Assigned surveys, GPS capture, polygon build, photos, notes, encrypted offline store, outbox sync | Surveyor completes a survey fully offline and syncs it successfully |
| **M6** | Officer portal | Review queue, application detail, survey assignment, GIS map with overlap report, approve/reject/request-correction | Officer processes an application end to end to APPROVED |
| **M7** | Blockchain | Fabric dev network, `landregistry` chaincode, backend gateway, registration + ownership + certificate-hash anchoring | Approval creates a real, verifiable Fabric transaction with a persisted tx ID |
| **M8** | Certificates & verification | Certificate PDF with watermark and QR, public verification page, hash verification, ledger verification, five statuses | QR scan returns the correct status; tampered certificate returns INVALID |
| **M9** | Ownership transfer | Transfer request, officer approval, close-and-open ownership, ledger transfer event, new certificate, supersession | Transfer completes with full history preserved and previous certificate SUPERSEDED |
| **M10** | Testing & demo readiness | Unit/integration/API/GIS/blockchain/mobile/E2E tests, seed dataset, demo guide, installation guide | All six demo scenarios pass from a clean environment |

Dependency notes: M3 blocks M4–M9. M5 depends on M2+M3+M4. M7 blocks M8. M8 blocks M9.
Audit logging is added incrementally from M3 onward rather than retrofitted in M10.

---

## 19. Acceptance criteria

PR1 is accepted when all of the following are demonstrated on a clean environment.

### 19.1 Functional acceptance

| ID | Criterion |
|---|---|
| AC-01 | All services start from `docker compose up` plus the documented Fabric script, and health checks pass |
| AC-02 | Each of the six roles logs in and sees only its authorised navigation and data |
| AC-03 | An unauthorised API call (wrong role, wrong district, other user's resource) returns 403 and is audited |
| AC-04 | A citizen creates a draft, uploads documents, submits, and tracks status changes |
| AC-05 | Documents are stored in object storage with recorded SHA-256 hashes and are retrievable only via authorised presigned URLs |
| AC-06 | An officer assigns a surveyor with instructions, and the task appears on the surveyor's device |
| AC-07 | A surveyor captures ≥4 GPS points, builds a polygon, adds ≥1 photo and notes, with the device in airplane mode |
| AC-08 | The offline survey persists across an app restart while still offline, in an encrypted database |
| AC-09 | On reconnect, the outbox drains, photos upload, and the survey syncs with no duplicates after a forced retry |
| AC-10 | The server rebuilds the polygon, runs `ST_IsValid`, and returns authoritative area and perimeter computed in the configured projected CRS (PR1: EPSG:32628, UTM 28N) |
| AC-11 | An overlapping submission produces a `BLOCKING` overlap report with intersection area, and approval is blocked |
| AC-12 | An invalid (self-intersecting) polygon is rejected with a readable reason |
| AC-13 | A duplicate geometry submission is detected and flagged |
| AC-14 | The officer views the parcel on a map, reviews documents and the overlap report, and approves |
| AC-15 | Approval atomically registers the parcel, creates the ownership interest, opens ownership history, and writes audit events |
| AC-16 | A real Fabric transaction is submitted; the returned tx ID is persisted and visible in the admin blockchain view |
| AC-17 | `verifyRecord` evaluated against the ledger confirms the stored parcel/ownership/certificate hashes |
| AC-18 | A certificate PDF is generated containing the watermark, the prominent text "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE", certificate number, parcel ID, owner, location, area, registration date, the issuing-authority label "SL-DLRBVP Prototype Registry Authority", QR code, and verification reference |
| AC-19 | Scanning the QR opens the verification page and returns `VALID`, with the owner's name masked and no contacts, documents, coordinates or notes exposed |
| AC-19b | No certificate, screen or document uses the name or branding of the National Land Commission, the Ministry of Lands, the Government of Sierra Leone or any other real authority in a way that could imply official issuance |
| AC-20 | A tampered certificate (modified content or hash) returns `INVALID` |
| AC-21 | A revoked certificate returns `REVOKED`; a suspended one returns `SUSPENDED` |
| AC-22 | An owner requests a transfer; ownership, parcel status and restrictions are verified automatically |
| AC-23 | An officer approves the transfer; the previous interest is closed (not deleted), a new interest becomes current |
| AC-24 | Ownership history shows both owners with correct dates after the transfer |
| AC-25 | A Fabric transfer transaction is recorded, a new certificate is issued, and the previous certificate returns `SUPERSEDED` with a pointer to its successor |
| AC-26 | The audit trail shows every required event with actor, role, event, target, previous and new state, and correlation ID |
| AC-27 | Reporting shows correct counts for applications, pending, registered parcels, completed surveys, transfers, overlap alerts, certificates and ledger transactions |
| AC-28 | The seed dataset matches §14 of the master prompt and every record is flagged synthetic |

### 19.2 Non-functional acceptance

| ID | Criterion |
|---|---|
| AC-29 | No secret value is present in Git history; `.env.example` contains placeholders only |
| AC-30 | No personal data appears in any ledger payload (verified by inspecting world state and the chaincode argument guard tests) |
| AC-31 | No parcel geometry is stored as text; all geometry columns are PostGIS types with SRID 4326 |
| AC-32 | No overlap or validity logic exists in client code |
| AC-33 | Ownership rows are never deleted or owner-mutated in place (verified by test) |
| AC-34 | Every required test in §21 of the master prompt exists and passes |
| AC-35 | API, web and mobile builds complete with no type errors and no lint errors |
| AC-36 | Every documented source-of-truth file is present and current |
| AC-37 | Every legal or institutional uncertainty is marked **LEGAL VALIDATION REQUIRED** |
| AC-38 | The prototype disclaimer is visible on web, mobile, certificates and the verification page |

---

## 20. Demo scenarios

Six scenarios, run in order from seeded data. Full step-by-step scripts live in
`docs/prototype/DEMO-GUIDE.md` and are finalised in M10.

### Demo 1 — New registration (the happy path)
Citizen `aminata.citizen` submits an application for a parcel in Western Area Rural with
two documents. Officer `fatmata.officer` reviews and assigns surveyor `musa.surveyor`.
The surveyor captures the parcel, syncs, PostGIS validates with no overlap, the officer
approves, Fabric records `registerParcel` + `registerOwnership` + `issueCertificate`, and
the certificate PDF is issued. **Shows:** the complete vertical slice.

### Demo 2 — Offline survey
Surveyor enables airplane mode, opens a downloaded task, captures boundary points,
photos and notes, saves, force-quits and relaunches the app (data persists, encrypted),
then reconnects and watches the outbox drain. A forced duplicate retry is triggered to
prove idempotency. **Shows:** offline-first capability and sync integrity.

### Demo 3 — Overlap detection
A second survey is captured deliberately overlapping an already-registered parcel. The
server returns a `BLOCKING` overlap report with the intersecting geometry and the
affected parcel code. The officer's approve action is disabled with the reason shown.
**Shows:** server-side PostGIS conflict detection.

### Demo 4 — QR verification
A public user (logged out, separate browser) scans the certificate QR from Demo 1. The
verification page returns `VALID`, showing certificate status, current ownership state,
hash match and ledger confirmation, with no personal data beyond the permitted owner
name. **Shows:** public verifiability.

### Demo 5 — Ownership transfer
The Demo 1 owner requests a transfer to buyer `ibrahim.citizen`. Automatic checks pass.
The officer approves. The previous interest closes, the new one opens, ownership history
shows both, Fabric records `transferOwnership`, a new certificate is issued, and
re-scanning the old QR now returns `SUPERSEDED` with a pointer to the new certificate.
**Shows:** transfer with preserved history.

### Demo 6 — Tampered certificate
A copy of the certificate PDF is altered (or its stored hash is perturbed in a controlled
test fixture) and re-verified. The system detects the hash mismatch against the ledger
anchor and returns `INVALID`. **Shows:** tamper detection and the value of anchoring.

Supporting demo: the audit trail and blockchain transaction views are shown after
Demos 1 and 5 to evidence AC-26 and AC-16.

---

## 21. Risks

Scored as Likelihood × Impact (L/M/H). Mitigations are commitments, not aspirations.

### 21.1 Technical risks

| ID | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R-01 | Fabric dev network complexity consumes disproportionate time | H | H | Keep two orgs / one channel / single orderer; script `up`/`down`/`deploy`; treat BlockchainService behind an interface so M8/M9 work can proceed while the network is being stabilised — but never ship fake transactions |
| R-02 | Offline sync edge cases (duplicates, partial photo upload, clock skew) | H | H | Idempotency keys, typed outbox ordering, server-authoritative validation, explicit conflict states, forced-retry tests in M5 and M10 |
| R-03 | Phone GNSS accuracy is not survey-grade; parcels may look wrong | H | M | Record and display per-point accuracy, label parcels "prototype survey — not survey-grade", tolerate accuracy in overlap thresholds |
| R-04 | Area/perimeter computed in the wrong CRS or wrong UTM zone yields distorted values | M | H | Measurement SRID is configuration resolved in one service (PR1: EPSG:32628, correct for the Western Area); centroid zone guard rejects out-of-zone geometry; unit tests with known-area fixtures; national zone-aware strategy recorded as ADR-0009 |
| R-05 | React Native native-module friction (SQLCipher, GNSS service, MapLibre) across iOS/Android | H | M | Development build from M1, pin versions, keep native surface to two adapters, two-platform dependency check before adoption, maintained iOS configuration. **Partly deferred, not retired:** Android is the PR1 hands-on validation platform, so iOS gaps are labelled `IOS DEVICE VALIDATION PENDING` until a real iOS build and smoke test run on macOS/Xcode (ADR-0011) |
| R-06 | Keycloak + mobile PKCE + token refresh misconfiguration | M | M | Realm exported as code, M2 dedicated to auth, single-flight refresh with tests |
| R-07 | Docker Compose resource exhaustion on developer machines (PostGIS + Keycloak + object store + 2 peers + 2 CouchDB + orderer) | M | M | Split compose profiles (`core`, `fabric`); document 16 GB baseline; allow running Fabric only when needed |
| R-08 | PDF generation fidelity / fonts in containers | M | L | WeasyPrint with bundled fonts in the image; golden-file test on certificate render |
| R-09 | Hash reproducibility drift (JSON ordering, float formatting, geometry encoding) | M | H | Canonical JSON with `hash_version`, geometry hashed as EWKB from PostGIS, round-trip tests |
| R-10 | Scope creep into deferred modules (encumbrances, disputes, payments) | H | M | §3 out-of-scope list is binding; new scope needs explicit approval |
| R-11 | Schema churn late in the project breaking migrations | M | M | Full schema designed in M3, additive migrations only thereafter |

### 21.2 Legal, institutional and data risks

| ID | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R-12 | Prototype mistaken for a legally operative registry | M | H | Watermarks, mandatory disclaimer text on every certificate and screen, explicit statement in README and demo script |
| R-13 | Modelled workflow diverges from actual statutory process | H | H | **LEGAL VALIDATION REQUIRED** markers; workflow kept configurable; no invented legal requirements |
| R-14 | Customary and family tenure (a large share of Sierra Leone land) is unmodelled | H | H | Declared out of scope for PR1 and recorded as the top PR2 requirement; no implicit assumption that freehold-style sole ownership is general |
| R-15 | Real personal data accidentally loaded into the prototype | L | H | Synthetic-only rule, `is_synthetic` flags, seed guard, prototype banner |
| R-16 | Ledger immutability conflicts with data-protection erasure rights | M | H | Hash-only anchoring, no PII on-chain; documented in SECURITY.md; **LEGAL VALIDATION REQUIRED** |
| R-17 | Synthetic district/chiefdom geometry mistaken for authoritative administrative boundaries | M | M | Clearly labelled synthetic; real boundaries sourced only with institutional approval |
| R-18 | Stakeholders expect production readiness after a successful demo | M | M | §3.1 deferred-items list presented alongside every demo; Definition of Done states prototype status |

---

## 22. Definition of Done

### 22.1 Definition of Done — per task

A task is done when:
1. Code compiles and type-checks with no errors (`mypy`/`pyright` for Python strictness
   targets, `tsc --noEmit` for TS).
2. Lint and format pass (Ruff for Python, ESLint + Prettier for TS).
3. Input is validated and errors are handled and sanitised.
4. Authorisation is enforced server-side for any new endpoint.
5. Audit events are written for any state-changing operation.
6. Tests exist for the happy path and at least one failure path, and pass.
7. No secret, credential or real personal datum is introduced.
8. Naming follows the established conventions; no business logic is duplicated.

### 22.2 Definition of Done — per milestone

A milestone is done when:
1. Every listed deliverable exists and runs.
2. The documented exit condition is demonstrated, not asserted.
3. The full test suite passes from a clean checkout.
4. Affected source-of-truth documents are updated in the same change.
5. Any architectural deviation has an ADR.
6. No technology, naming, layout, API, auth or ledger convention was changed silently.
7. A completion report states what was built, what was verified, what was not verified,
   and any new risks.
8. Approval is given before the next milestone starts.

### 22.3 Definition of Done — PR1 as a whole

PR1 is done when:
1. All 38 acceptance criteria in §19 pass on a clean environment.
2. The 28-step completion sequence in §26 of the master prompt executes end to end with
   real services, real PostGIS operations and real Fabric transactions.
3. All six demo scenarios in §20 pass, run from the seed dataset by someone following
   `DEMO-GUIDE.md` alone.
4. Every test listed in §21 of the master prompt exists and passes.
5. Installation and demo guides let a new developer reach a working demo from a clean
   machine.
6. All source-of-truth documents are current, and the ADR log explains every
   architectural decision taken.
7. No prohibited item in §3.3 is present anywhere in the codebase.
8. The prototype disclaimer is unavoidable on web, mobile, certificates and verification
   output.

### 22.4 Explicitly not part of Definition of Done

Production deployment, legal validity, real-data readiness, scale/performance targets,
security certification, and institutional integration. PR1 ending successfully means the
architecture is proven, not that the system is deployable to the public.

---

## PR1-M0 status

**Approved 2026-10-08**, subject to one CRS correction which has been applied.

Produced: this plan plus the source-of-truth document set and eight baseline ADRs.
Not produced (intentionally): any application code, package manifests, Docker Compose
files, or infrastructure configuration. Those are PR1-M1 deliverables.

### Approval decisions (2026-10-08)

| # | Question raised at M0 | Decision | Recorded in |
|---|---|---|---|
| 1 | Seed districts | **Western Area Urban** and **Western Area Rural**, synthetic/demo boundaries and synthetic parcels, clearly labelled | §2.11 |
| 2 | Public owner-name visibility | **Masked by default** (`M****** O**** K*****`), applied server-side; configuration flag retained for later policy change after legal/privacy validation; full name visible to the owner and authorised officials per RBAC | ADR-0010, §5.6, §5.7, §15.2, §17.1, API.md |
| 3 | Certificate issuing authority | **SL-DLRBVP Prototype Registry Authority**, alongside the prominent **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE** notice. No real authority's name or branding may imply official issuance | ADR-0007, §2.8, AC-18, AC-19b |
| 4 | iOS testing scope for M5 | **Android physical-device testing accepted** as the required hands-on field-test platform, under binding cross-platform constraints: one shared codebase, no Android-only business logic, thin OS adapters only, two-platform dependency checks, maintained iOS configuration, shared TS tests, `IOS DEVICE VALIDATION PENDING` labelling, and a real iOS build plus smoke test before claiming dual-platform validation | ADR-0011, §8, R-05 |

### CRS correction applied (2026-10-08)

The PR1 measurement CRS was corrected from **EPSG:32629 (UTM 29N)** to **EPSG:32628
(UTM 28N)**. The original value was wrong for the approved geography: the Western Area
sits near 13.2°W, inside zone 28N (18°W–12°W). The measurement SRID is now configuration
(`GIS_MEASUREMENT_SRID`), resolved in one service, with a centroid zone guard. Sierra
Leone spans zones 28N and 29N, so the nationwide strategy is recorded as a deferred
requirement in **ADR-0009**, marked **LEGAL / SURVEYING AUTHORITY VALIDATION REQUIRED**.
Updated: ADR-0002 (with an amendment record), ARCHITECTURE.md, DATABASE.md, AGENTS.md and
this document (§16.1, §16.2, AC-10, R-04).

The underlying principle is unchanged: geometry is stored canonically in EPSG:4326 and
metric calculations are performed by transforming to an appropriate projected CRS.

### Next step

**PR1-M1 — Foundation:** monorepo, Git configuration, `.gitignore`, `.env.example`,
Docker Compose development environment, PostgreSQL/PostGIS, Keycloak, object storage, FastAPI
starter, Next.js starter, React Native + TypeScript starter, health checks, development
documentation.

M1 exit criterion: **all core development services and application starters start
successfully, communicate as designed, and pass their defined health/readiness checks.**
No M2 functionality (authentication enforcement, roles) is implemented in M1.
