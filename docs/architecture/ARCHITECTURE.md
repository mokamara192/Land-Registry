# ARCHITECTURE — SL-DLRBVP Prototype Release 1

**Status:** Baseline at PR1-M0; refined through the verified PR1-M4 citizen application/document workflow and the PR1-M5 surveyor offline field workflow (assigned-task download, SQLCipher store, ordered `SYNC_POINTS → UPLOAD_PHOTO → SUBMIT_SURVEY` outbox, server-side PostGIS validation, stop at `SUBMITTED_FOR_REVIEW`; see `docs/prototype/PR1-M5-WORKFLOW.md`), and the PR1-M6 officer review and prototype registration workflow (complete; see `docs/prototype/PR1-M6-WORKFLOW.md` and ADR-0014), and PR1-M7 hash-only Hyperledger Fabric anchoring through an internal gateway adapter (complete, development network only; see `docs/blockchain/` and ADR-0015, Accepted), and PR1-M8 prototype certificates, QR, public verification and revocation (PR1-M8 — COMPLETE; ADR-0016, Accepted; see §8), and the PR1-M9 prototype ownership transfer with preserved history, a hash-only transfer anchor and certificate supersession (PR1-M9 — COMPLETE; ADR-0017, Accepted; see §9). PR1-M10 (release candidate PR1-RC1) changes no architectural decision: it adds response security headers, read-only release tooling (`app.ops`), backup/restore tooling and patch-level dependency fixes; no new ADR (see `docs/prototype/PR1-M10-COMPLETION.md`). PR2-M1 adds the permission and jurisdiction model (ADR-0018, ADR-0019; §10).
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
                                                                    └─► Fabric gateway adapter ─► Hyperledger Fabric
                                         anchor-worker (same image) ──┘   (internal, ADR-0015)   (NLA + DLA peers, orderer)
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
| Fabric gateway adapter (Node, internal) | The Fabric client identity; translating allow-listed calls to the official Fabric Gateway client; error classification | Make business decisions, be reachable from the host, hold admin identities |
| Anchor worker | Discovering registrations, claiming due anchors and (M8) due certificate ISSUE / REVOKE commitments, reconcile-then-submit, retries | Run inside the API process; hold a DB transaction across a ledger call; prepare certificates or touch object storage |
| Fabric | Integrity anchors and event history | Hold personal data or be treated as the legal authority |

---

## 3. Layering inside the API

```
api/v1/routers/     HTTP only: parse, delegate, serialise. No business logic.
services/           Business rules, orchestration, transactions, audit emission.
repositories/       Data access and bound SQL / query construction. No authorisation decisions.
gis/                Single CRS boundary and PostGIS-orchestrated validation pipeline.
schemas/            Pydantic request/response contracts.
authz/              PR2-M1: per-request authorization context (role baseline + memberships,
                    scopes, grants from PostgreSQL), resource jurisdiction resolver and the
                    audited permission guard used by routers.
integrations/       PR2-M1: Keycloak admin client (service account, server-side only).
core/               Config, security, logging, errors, DI providers.
workers/            Async jobs: ledger anchoring and (M8) certificate commitment delivery,
                    post-sync processing. M8 PDF rendering runs in the API request
                    (worker thread), not in the worker.
```

Rules: routers parse, delegate and serialise; services own transactions and workflow rules;
repositories contain only bound SQL/data access; GIS orchestration lives in `gis/` and asks
PostGIS for authoritative spatial facts. No router makes a direct repository call. No
client, router or service calculates authoritative spatial values itself.

---

## 4. Invariants

1. The API (and its anchor worker, same code and image) is the only writer to PostGIS,
   object storage and Fabric. Fabric is reached only through `BlockchainGateway` and the
   internal adapter, the sole holder of the Fabric client identity (ADR-0015).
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
   A registered parcel is `NOT_ANCHORED` until a real Fabric commit (or a ledger read of
   the anchor) confirms it; no ledger state is ever implied or simulated (PR1-M7).
   A registered parcel's geometry is copied in SQL from the accepted survey review,
   never supplied by a client.
8. Native mobile modules are OS adapters behind TypeScript interfaces with no business logic.
9. No milestone ships a simulated blockchain transaction.
10. (M8) A certificate is publicly `VALID` only after the SHA-256 of its exact PDF bytes is
    confirmed on the ledger. The snapshot and the stored PDF are immutable; a certificate is
    never re-rendered. No raw object-storage URL reaches a browser, the mobile app or the
    public.

---

## 5. Cross-cutting concerns

| Concern | Approach |
|---|---|
| Correlation | A correlation ID is generated per request, propagated to services, logs, audit records and ledger submissions |
| Idempotency | `Idempotency-Key` honoured on sync, submission and M6 officer decisions; M6 stores the key and a request SHA-256 on the decision row. M7 anchoring is idempotent on the business key `reg:v1:<decision>` in both PostgreSQL (unique) and the chaincode (`ALREADY_ANCHORED`). M8 certificate issue and revoke require `Idempotency-Key` (unique per parcel with a request SHA-256); ledger commitments are idempotent on `cert:v1:<certificate>` (`ALREADY_ISSUED` / `ALREADY_REVOKED`) |
| Transactions | M3 parcel/survey/ownership changes run in database transactions. M6 registration approval is one transaction (decision, `REGISTERED` parcel, initial ownership, history, audit), serialised against other parcel writers by a PostgreSQL advisory lock. Transfer completion (M9) follows the same rule. Ledger anchoring (M7) is a durable, retried post-commit job: the worker discovers registrations, claims due anchors with `FOR UPDATE SKIP LOCKED` + lease, reconciles against the ledger before every submit, and never holds a database transaction across a ledger call (`docs/blockchain/RETRY-RECONCILIATION.md`) |
| Workflow history and audit | Every post-submission application status change writes a transition row to `application_events`, enforced by a deferred constraint trigger; officer requests (including refusals) write `audit_events` (ADR-0014) |
| Officer web mutations | Same-origin HTML form POSTs to Next.js route handlers (Origin / `Sec-Fetch-Site` check), forwarded server-side with the session's bearer token. The portal shows only actions the API lists in `allowedActions` |
| Staff workspace frame | `app/officer/layout.tsx` and `app/admin/layout.tsx` wrap every staff page in `components/workspace/WorkspaceShell` (role-aware side navigation, identity card), with `PageHeader` and `Panel` for page structure. Presentation only: each page keeps its own `requireAnyRole` guard, and the API authorises every request. Overview counts are API totals (`pageSize=1` queries), never computed client-side |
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

---

## 8. PR1-M8 certificates and public verification

**PR1-M8 — COMPLETE** (ADR-0016, Accepted).
Detail: `docs/prototype/PR1-M8-WORKFLOW.md`, `CERTIFICATE-SPECIFICATION.md`,
`PUBLIC-VERIFICATION.md`, `QR-DESIGN.md`,
`docs/blockchain/CERTIFICATE-REVOCATION-RECONCILIATION.md`.

### 8.1 Issuance flow

```
web /officer/parcels/<id> ─POST (Idempotency-Key)─► API POST /api/v1/parcels/{id}/certificates
  1. eligibility: REGISTERED, APPROVED decision, current ownership, M7 anchor ANCHORED,
     live registration verification = MATCH
  2. parcel row lock → immutable snapshot (sl-dlrbvp/certificate-snapshot/v1) → PREPARING
  3. WeasyPrint PDF from the snapshot (pr1-certificate-v1) → SHA-256 of the exact bytes
  4. private S3 bucket, HEAD size + sha256 metadata verified
  5. PENDING_ANCHOR + ISSUE commitment (sl-dlrbvp/certificate-anchor/v1, PENDING)
  6. reconcile-first delivery: inline (processNow) or anchor-worker
       BlockchainGateway ─► adapter 0.2.0 ─► IssueCertificate (landregistry 1.1.0;
       since PR1-M9 adapter 0.3.0 / landregistry 1.2.0, certificate functions unchanged)
  7. commit confirmed → commitment ANCHORED → certificate ISSUED (DB trigger enforces)
```

Steps 3–4 run outside any database transaction; no transaction is held across a ledger
call. A ledger outage leaves the certificate `PENDING_ANCHOR` (not valid) until the worker
confirms it.

### 8.2 Public verification path

```
QR → web /verify/<32-char id>  (no login, no session)   ─► API GET  /api/v1/public/certificates/{id}
     web /verify/number?number= ─────────────────────────► API GET  /api/v1/public/certificate-numbers/{n}
     web POST /verify/<id>/check (multipart, in memory) ─► API POST /api/v1/public/certificates/{id}/pdf-check
```

The API compares snapshot hash, stored PDF bytes, the ledger ISSUE record and the live
registration anchor, then returns only the minimised public schema (masked owner name,
ADR-0010). Public and authenticated responses use separate Pydantic schemas.

### 8.3 Other surfaces

- Officer/administrator: `/officer/certificates/<id>` (detail, QR, commitments, history,
  verify, PDF download, revoke, retry). PDF bytes are relayed by the portal from
  `GET /api/v1/certificates/{id}/pdf`, which re-checks the SHA-256 before serving.
- Citizen mobile: certificate section on the citizen home screen; the PDF opens through a
  2-minute HMAC-signed API link (`/api/v1/certificate-downloads/<token>`) handed to the OS.
  Shared code only. `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`.

### 8.4 Boundaries kept

- ADR-0015 holds: the adapter stays thin. It gains allow-listed functions and argument
  counts (`IssueCertificate`, `RevokeCertificate`, `GetCertificate`, `VerifyCertificate`,
  `GetCertificateHistory`, `ListCertificates`) and error-code classification only; every
  certificate decision is made in the API or the chaincode.
- One worker process drains both registration anchors and certificate commitments with the
  same lease and reconcile-first model and the shared `blockchain_transactions` log.
- Revocation is off-chain first (public verification fails closed to `REVOKED`) and then
  appended to the ledger; issuance records are never modified.
- The Fabric topology remains development-only: no production HA orderer, no production CA
  or HSM.

## 9. Ownership transfer (PR1-M9)

> PROTOTYPE workflow record, **not** a legal conveyance. LEGAL VALIDATION REQUIRED.
> Decision: ADR-0017 (Accepted). Detail: `docs/prototype/PR1-M9-WORKFLOW.md`.

```
citizen mobile ─► POST /api/v1/me/transfers (Idempotency-Key, expectedOwnershipStateRef)
                    eligibility + stale check + one-active index → SUBMITTED
web /officer/transfers/<id> ─► start-review ─► approve (Idempotency-Key, processNow)
  1. ledger checks OUTSIDE any transaction: verify_parcel + previous transfer
     (MISMATCH / ANCHOR_NOT_FOUND / NOT_ANCHORED block; LEDGER_UNAVAILABLE recorded)
  2. ONE transaction: lock transfer + parcel, stale check, close old interest,
     open new interest, decision, APPROVED, previous certificate SUPERSEDED,
     transfer anchor PENDING (sl-dlrbvp/transfer-anchor/v1), events, audit
  3. reconcile-first delivery (inline or anchor-worker)
       BlockchainGateway ─► adapter 0.3.0 ─► AnchorOwnershipTransfer (landregistry 1.2.0)
  4. after ANCHORED + verify MATCH: replacement certificate through the §8 pipeline
       (snapshot v2, template pr1-certificate-v2, key xfer-cert-<transfer>)
  5. replacement ISSUED → successor link on the superseded certificate
```

- PostgreSQL remains the system of record. A ledger failure never restores the previous
  owner, deletes the transfer, invents a transaction id or makes the replacement valid.
- Interests are closed, never overwritten; database triggers bind every transfer-created or
  transfer-closed interest to a transfer under review (`docs/database/OWNERSHIP-HISTORY.md`).
- The worker pass is: registration anchors → transfer anchors → replacement preparation →
  certificate commitments. It now needs S3 credentials.
- The adapter stays thin (ADR-0015): allow-lists and argument counts for the four transfer
  functions and classification of the new refusal codes only.
- No public transfer, owner or parcel search; the public certificate view gains only the
  successor certificate number on a SUPERSEDED certificate (ADR-0010).

## 10. Identity, permissions and jurisdiction (PR2-M1)

> PROTOTYPE. Organizations and jurisdictions are synthetic; which real office may
> exercise which power: LEGAL VALIDATION REQUIRED. ADR-0018 and ADR-0019 (Accepted with
> PR2-M1 clarifications), ADR-0029 (PR2-M1 audit part Accepted).

```
token (Keycloak, verified)          PostgreSQL (per request)
  realm roles ──────────────┐   user_accounts ─ status
                            ├─► user_memberships ─ role × organization
                            │   membership_scopes ─ NATIONAL | DISTRICT | ADMIN_AREA | COMMUNITY
                            │   membership_permission_grants ─ inside ROLE_CEILING
                            ▼
                 app.authz.loader.compute_context ─► AuthzContext {permission → ScopeSet}
                            │
  router ─► permission_guard(action, resource, *permissions)
              1. disabled account → 403 account_disabled (audited)
              2. permission held? → else 403 forbidden (audited)
              3. national_only? → national scope required
              4. path resource → app.authz.resolver → Jurisdiction(district, community, area)
                 not covered → 403 outside_jurisdiction (audited); not found → handler 404
  service ─► body-addressed checks (parcel creation, survey assignment + surveyor eligibility)
  repository ─► lists/counts with scope_sql(...) inside the query
```

- The role alone grants nothing to staff. Citizen permissions are relationship-scoped
  (own records, PR1 ownership checks); surveyor field permissions are assignment-scoped.
- A grant, revocation, scope change or disablement applies to the caller's next request:
  nothing is cached in the token.
- Administration (`/api/v1/admin/*`) changes PostgreSQL and, for account status and realm
  roles, Keycloak through the confidential service-account client
  `sl-dlrbvp-admin-service` (no Keycloak credential outside the API).
- Clients: the web portal builds navigation and page guards from a live `/api/v1/me` and
  forwards same-origin form POSTs; the mobile app routes by role through a pure function
  (`apps/mobile/src/navigation/roleRouting.ts`), the sixth role going to the web-portal
  notice. Neither is a security boundary.
- Synthetic organizations come from `app.db.seed`; synthetic staff memberships from the
  compose one-shot `identity-seed` after `keycloak-init`.

## 11. Landholding groups and the rights register (PR2-M2)

> PROTOTYPE. ADR-0020 (Accepted within its PR2-M2 boundaries), ADR-0021 (Accepted,
> Option A), ADR-0029 PR2-M2 audit slice. Legal meaning of groups, rights and
> restrictions: LEGAL VALIDATION REQUIRED.

```
PR1 (unchanged)                       PR2 register (land_rights)
parcels ─ ownership_interests ──trigger──► OWNERSHIP right (1:1, same transaction)
          (registration, transfer)         FAMILY_COMMUNITY_OWNERSHIP / OCCUPANCY_USE / LEASEHOLD /
                                           EASEMENT ──► holder: person | institution | landholding group
                                           restriction types + restriction_details (RECORDED_ONLY)
landholding_groups ─ members / representatives (historised) ─ consent evidence (append-only)
parcel_landholding_classifications (historised)        land_right_events (append-only, by trigger)
```

- One modular-monolith slice: router `land_rights.py` → service `land_rights` →
  repository `land_rights`, same `permission_guard` and `scope_sql` as PR2-M1. New resolver
  kinds `LANDHOLDING_GROUP` (group district/community) and `LAND_RIGHT` (the right's parcel).
- PR1 registration, transfer, certificate and anchor code is not changed: the database
  keeps the OWNERSHIP right in step with `ownership_interests` and refuses divergence.
  Certificates still snapshot PR1 ownership; the ledger receives nothing new.
- Restrictions are recorded only; no service reads them to refuse a transaction until
  PR2-M5 (ADR-0024). Consent evidence is never counted.
- Web: `/register` (parcel lookup, reference data), `/register/groups`,
  `/register/groups/{id}`, `/register/parcels/{id}`, with same-origin form POST route
  handlers; a "Rights register" link on the PR1 parcel page. No mobile change.

## 12. Survey technical QA gate (PR2-M3 increment 1)

> PROTOTYPE. ADR-0022 (Accepted, Option A) clarifications C-4 and C-5. Who may QA or
> certify a survey and the QA tolerances: LEGAL VALIDATION REQUIRED. Implemented and
> awaiting approval; the rest of PR2-M3 (field evidence, parcel status history, GIS
> workspace, boundary-correction proposals) is not built yet.

```
Field capture (mobile, PR1)      Survey QA (PR2-M3)                     Registry review (PR1-M6)
ASSIGNED / IN_PROGRESS ──submit──► SUBMITTED_FOR_REVIEW ──start──► QA_IN_REVIEW
                                                                     │approve (checks pass)
                                                                     ▼
                                   successor revision ◄──return── QA_RETURNED (final)
                                                                QA_APPROVED ──accept (LO)──► ACCEPTED
                                                                     └── reject / request correction (LO)
ACCEPTED ──approve-registration──► REGISTERED parcel (needs QA approval or PR1_PRE_QA)
```

- One modular-monolith slice: router `survey_qa.py` → service `survey_qa` → repository
  `survey_qa`, the same `permission_guard` (resource type `SURVEY_QA`, resolved as the
  survey) and `scope_sql` as PR2-M1. The QA checks reuse `GisValidationService` (PostGIS
  authoritative); nothing is computed on the client.
- QA permissions are surveyor grants; the authorization loader now applies a surveyor
  membership's grants inside the surveyor ceiling and scope, while baseline field
  permissions stay relation-scoped (own assignments).
- SoD-2 is enforced twice: in the service and by the `survey_qa_reviews` insert trigger.
  The survey guard enforces the state machine; `registration_decisions_qa_basis` and the
  service refuse registration without a QA basis.
- Legacy data: an additive, append-only `PR1_PRE_QA` marker for surveys accepted before
  the cut-over that pass L-1..L-4; no PR1 row is rewritten.
- C-5: the parcel guard refuses any status change away from REGISTERED. Registered
  geometry, `parcel_geometry_versions`, anchors and certificates are untouched by QA.
- Web: the officer portal shows the QA states and offers ACCEPT only after QA approval;
  no QA pages yet in increment 1 (added by increment 2, §13). No mobile change.

## 13. Resurvey cases, boundary proposals, field evidence, GIS workspace (PR2-M3 increment 2)

> PROTOTYPE. ADR-0022 (Accepted, Option A) C-2, C-4, C-5 and OI-9 (resolved by a
> parcel-only resurvey case). Implemented and committed in `e3e9d83`; PR2-M3 closed by the
> owner on 2026-11-02. Who may order,
> QA, accept or review, and the legal effect of a proposal: LEGAL VALIDATION REQUIRED.

```
REGISTERED parcel ──(survey:assign)──► resurvey case OPEN ──assign──► RESURVEY survey (no application)
   field capture + evidence ──► technical QA (§12, SoD-2) ──► registry review (survey:review, parent = case)
   accepted ──► case SURVEY_ACCEPTED ──(correction:request)──► boundary PROPOSAL (REQUESTED)
   PROPOSAL ──start-review / note (correction:review, never requester or surveyor)──► UNDER_REVIEW
            ──reject──► REJECTED  |  ──withdraw (requester)──► WITHDRAWN        (no APPLIED state)
   Registered parcel: status, geometry, parcel_geometry_versions and anchor unchanged throughout.
```

- Same modular-monolith pattern: routers `resurvey.py`, `boundary_corrections.py`,
  `field_evidence.py`, `gis_workspace.py` (+ legacy routes in `survey_qa.py`) → services
  → repositories; shared `m3_common` (sanitised errors, fingerprints, 42501 → 403,
  refusal audit). Resource kinds `RESURVEY_CASE`, `BOUNDARY_CORRECTION`,
  `FIELD_EVIDENCE` resolve jurisdiction through the record's parcel.
- The database is the final authority: the case, link, parent, proposal, evidence,
  legacy-review and status-history guards in `0016`; `parcel_geometry_versions` rows
  only from the parcel trigger. A proposal's geometry is copied by the database from the
  accepted resurvey, hashed (SHA-256/EWKB-NDR/SRID4326) and pinned to the registered
  version it would replace. Applying a proposal needs PR2-M4 maker-checker and the
  PR2-M10 `BOUNDARY_VERSIONED` ledger event; no route exists.
- Field-evidence files reuse the private field-survey evidence bucket `SURVEY_PHOTOS`
  (key prefix `field_evidence/`) through the S3 API (ADR-0012 unchanged; no new bucket).
- GIS workspace: read-only PostGIS facts, neighbours filtered in SQL, restriction flag
  only for `restriction:view` holders ("not enforced"), disputes unavailable until
  PR2-M5, controlled audited GeoJSON export behind the `gis:export` grant.
- Web (presentation only, permission-built navigation group "Cadastral quality"):
  `/survey-qa` (queue + legacy exceptions), `/survey-qa/surveys/[id]` (checks,
  validation, map, evidence, QA history, start / approve / certify / return / legacy
  forms), `/officer/resurvey-cases` (+ `[id]`), `/officer/boundary-proposals`
  (+ `[id]`, registered vs proposed map labelled "not applied"),
  `/officer/parcels/[id]/gis` (+ `/export`), `/officer/field-evidence/[id]` (download).
  Every form is a same-origin POST to a route handler that makes one API call.
- Increment 2 made no mobile change. Mobile QA feedback (C-7) was added afterwards
  (2026-10-31; first version in `c4f733a`, structured-feedback follow-up committed
  separately, `PR2-M3-COMPLETION.md` §C12).
  The existing `GET /api/v1/surveys/assigned` returns an
  optional `qaFeedback` `{status: QA_RETURNED, revision, reason}` that the repository
  derives in SQL from the authoritative RETURNED `survey_qa_reviews` row of the listed
  revision's predecessor. In shared React Native code `src/features/surveys/qaFeedback.ts`
  maps only that field (fail closed); instruction text is never interpreted as a QA
  decision and stays ordinary instructions. `screens/surveyor/QaFeedbackPanel.tsx` shows
  the reason and the returned revision on the list, field-capture and submitted screens;
  the field is cached in the encrypted `sync_meta` table, and offline copies are
  labelled as possibly out of date. No new endpoint, migration, dependency, native
  module, local table or outbox operation; QA decisions stay on the web (ADR-0022 L-9).
## 14. Code-defined workflow registry (PR2-M4 increment M4-A)

> PROTOTYPE. ADR-0023 (Accepted 2026-11-02, A-1 … A-19, P-1 … P-9). The states are a
> prototype administrative workflow, not statutory process: LEGAL VALIDATION REQUIRED.

```
app/workflow/registry.py      Transition, WorkflowDefinition, freeze() (validated, read-only)
app/workflow/applications.py  REGISTRATION_APPLICATION  (PR1-M6 matrix, guard sl_application_guard)
app/workflow/transfers.py     OWNERSHIP_TRANSFER        (PR1-M9 matrix, guard sl_ownership_transfers_guard)
app/workflow/__init__.py      REGISTRY (read-only mapping by workflow key)
app/services/workflow.py      PR1 names (TRANSITIONS, EDITABLE_STATUSES, ...) derived from the registry
```

- A definition lists its states, terminal states and transitions (action, source states,
  target state, all required permissions, reason rule) and the officer-UI action names.
  It is validated when the module is imported (unknown states, transitions out of a
  terminal state, missing permissions and unknown UI actions fail at import) and is
  read-only afterwards. Nothing in `app/workflow/` reads settings or the database.
- Readers: `services/review.py` (review start, survey decisions, registration approval and
  rejection), `services/transfers.py` (cancel, review start, approval, rejection),
  `routers/officer.py` and `routers/transfers.py` (`allowedActions`, the approval
  permission set), `services/cadastre.py` and `services/applications.py` through the
  compatibility names.
- Unchanged by M4-A: every permission and jurisdiction guard on the routes; versions,
  idempotency keys and request hashes; separation of duties; the survey QA gate; the
  atomic approve-and-register and close-and-open transactions; error codes and messages;
  the PostgreSQL guards and the deferred history trigger. No state, permission, setting,
  table, migration, endpoint or effect was added; maker-checker, cases, tasks and SLA are
  later increments (ADR-0023 P-9).
- Parity: `tests/test_pr2m4a_workflow_registry.py` compares the registry with the PR1
  matrices (exhaustively over states and permission sets) and with the transition edges
  parsed from the newest migration that defines each database guard.
