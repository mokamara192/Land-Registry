# SECURITY — SL-DLRBVP PR1

**Status:** Baseline set at PR1-M0. Updated at every milestone (latest: PR1-M10 release validation, release candidate PR1-RC1; controls in "Release hardening (PR1-M10)" at the end; limitations in `docs/prototype/PR1-LIMITATIONS.md`).
**Planning source:** `docs/prototype/PR1-M0-PLANNING.md` §17 · **Decisions:** ADR-0005, ADR-0004

> PROTOTYPE. Synthetic data only. This baseline is prototype-grade. A formal threat model,
> penetration test and security review are required before any pilot with real data.

---

## 1. Controls implemented in PR1

### Identity and access
- Keycloak OIDC as the sole identity authority; the API stores no passwords.
- RS256 JWT verification against cached JWKS with rotation handling; `iss`, `aud`, `exp`,
  `nbf`, `azp` all checked. RS256 is the only accepted algorithm, which blocks `alg: none`
  and HMAC-confusion attacks.
- `azp` must name a known client, so a token minted through an unrecognised client is
  refused even if it is otherwise valid.
- **Roles come from `realm_access.roles` and from nowhere else.** The API never infers,
  defaults or synthesises a role. A token without roles authorises nothing. This is why
  the PR1-M2 scope defect was visible rather than silently permissive (ADR-0013).
- Least privilege at the client level: `fullScopeAllowed` is disabled on every Keycloak
  client, and each interactive client has an explicit realm-role scope mapping for exactly
  the five authenticated PR1 roles (ADR-0013).
- There is no Keycloak role named `public`. Public access is the absence of
  authentication, and provisioning fails if such a role appears.
- Web: confidential client, server-side token exchange, httpOnly + Secure + SameSite
  cookie session. The browser never holds a raw access token.
- Mobile: public client with PKCE; tokens in Keychain/Keystore, never AsyncStorage.
- Refresh-token rotation with single-flight refresh; reuse of a rotated token kills the
  session.
- Access token 15 min, refresh 8 h. RP-initiated logout on sign-out.

### Authorisation
- Explicit permission guard on every non-public endpoint; a missing guard is a defect.
- Ownership checks on all citizen-scoped resources.
- PR2-M1 (ADR-0018, ADR-0019): User → Role → Permissions → Organization → Jurisdiction →
  Resource. Access is never decided by role alone. A staff role grants nothing without an
  ACTIVE membership of a registry organization and an ACTIVE jurisdiction scope; optional
  powers (registration approval, transfer approval, every legal/finance/compliance
  permission) are individual grants inside a fixed role ceiling. Citizens are
  relationship-scoped (own records); surveyor field work is assignment-scoped. All of it
  is read from PostgreSQL on every request, never from a token claim or client input, so
  a revocation or disablement applies to the next request. Details in §Identity,
  permissions and jurisdiction (PR2-M1) below.
- No actor may approve its own submission; no administrator may change their own
  account, roles, memberships, scopes or grants (SoD-4).
- Client-side route and screen guards are UX only and are never the security boundary.

### Public disclosure and data minimisation (ADR-0010)
- Public verification returns a minimised projection: parcel ID, certificate number,
  registration status, certificate status, parcel area, general location
  (district/chiefdom/community only), blockchain integrity status, encumbrance/restriction
  flag, successor certificate number when superseded, registration date and issuing
  authority.
- **The owner's name is masked server-side by default** (`M****** O**** K*****`),
  controlled by `PUBLIC_OWNER_NAME_DISCLOSURE` (default `MASKED`; `FIXED`, `HIDDEN` and
  `FULL` available). The full name is never transmitted to a public client.
- Public and authenticated responses use **separate schemas**, so a public endpoint cannot
  serialise an authenticated projection.
- Never public: national ID references, contact details, street addresses, precise
  geometry or coordinates, documents, survey photos, officer notes, applicant or
  transferee details, audit records, encumbrance holders.
- Full owner names are visible only to the owner of record, to `land_officer` and
  `district_admin` in district scope (enforced from PR2-M1), and to `national_admin`.

### Identity, permissions and jurisdiction (PR2-M1)

> PROTOTYPE. Organizations, memberships and jurisdictions are synthetic. Which real office
> may exercise which power: LEGAL VALIDATION REQUIRED.

| Threat / requirement | Control | Evidence |
|---|---|---|
| Access by role alone | `app.authz.loader.compute_context`: staff permissions need the realm role AND an active membership of that role AND an active scope; grants apply only inside the role ceiling; unknown roles ignored | `tests/test_pr2m1_authz_unit.py` |
| Cross-district BOLA (officer, admin) | `permission_guard` resolves the addressed record's district/community/area (`app.authz.resolver`) before the handler and refuses 403 `outside_jurisdiction` with a `DENIED` audit row; nonexistent records stay 404; queues, counts, directory, audit search and reports apply the scope inside SQL | `test_pr2m1_jurisdiction.py` §3, §6, §7 |
| Cross-citizen BOLA | Unchanged PR1 ownership checks (404 for another citizen's application, document, transfer) | `test_pr2m1_jurisdiction.py` §2, PR1 suites |
| Missing or malformed jurisdiction | A record without a district is national-only; a malformed scope row contributes nothing; a district office cannot hold national or other-district scope (trigger) | unit §3, `tests/db/test_pr2m1_identity.py` |
| Privilege escalation through administration | National-only `user:manage`, `role:manage`, `grant:manage`; district administrators manage only surveyor and land-officer memberships of their own district office; role allowlist (six roles); grants outside the ceiling refused (`permission_not_grantable`); self-administration refused | `test_pr2m1_jurisdiction.py` §6–§8 |
| Disabled account keeps working | Registry `DISABLED` removes every permission on the next request whatever the token says; the API also disables the Keycloak user and ends its sessions | `TestAccountLifecycle` |
| Keycloak admin credentials in clients | Only the API holds `KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET` (confidential service-account client `sl-dlrbvp-admin-service`, realm-management `view-users`/`query-users`/`manage-users` only; the provisioner verifies it can read users but not clients). The portal forwards same-origin form POSTs to the API and never holds a Keycloak credential; the Keycloak master admin is never used by the API | provisioner `verify_service_account`, `web_m1_access_checks.py` |
| Portal guard bypass | Page guards use the live `/api/v1/me`; a direct form POST by an unpermitted user is refused by the API; cross-site POSTs are refused before any API call | `web_m1_access_checks.py` |
| Audit of authorization-sensitive actions | Every grant, revocation, membership, scope, status and role change and every staff-route denial is written to append-only `audit_events` with actor account, organization, permission and district (ADR-0029 PR2-M1 part) | `test_pr2m1_jurisdiction.py`, DB triggers |

Spatial side channel (closed in PR2-M1): the adjacent-parcel query originally returned
every touching parcel once the anchor parcel passed the guard, so a district-scoped user
could learn the identifiers and references of neighbours across a district line. The
query now joins the caller's scope (`scope_sql`) into the PostGIS adjacency predicate; an
empty, inactive or malformed scope returns nothing (`test_pr2m1_adjacency.py`,
`TestAdjacencyJurisdiction`).

Known PR2-M1 limitations: user creation in Keycloak is not offered by the API or the
portal (accounts come from the provisioner or self-registration); the web portal's
sign-in snapshot stays in the session, but guards and navigation use the live `/me`.

### Landholding groups and the rights register (PR2-M2)

| Threat / requirement | Control | Evidence |
|---|---|---|
| Register access by role alone | New permissions `group:view`, `group:manage`, `right:view`, `right:register`, `right:end`, `restriction:view`, `restriction:apply` (+ existing `restriction:manage`) apply only through an active membership and scope; writes to the register are grants (registrar / LFC) | `tests/test_pr2m2_unit.py` |
| Cross-district BOLA on groups, members, representatives, consent, rights, restrictions | `permission_guard` resolves the group (`LANDHOLDING_GROUP`) or the right's parcel (`LAND_RIGHT`, `PARCEL`) before the handler: 403 `outside_jurisdiction` + DENIED audit; unknown ids 404. Member / representative / consent routes are addressed through their group and the child is looked up inside it. Body-addressed records (district of a new group, a group named as holder, a right or parcel named in consent evidence) are checked again with `covers()` | `test_pr2m2_register.py` `TestDistrictIsolation` |
| Enumeration through lists, counts, search and related records | Group list and count, person search, parcel lookup and the rights a group holds are filtered **in SQL** by the caller's scope; a parcel lookup outside scope is the same 404 as an unknown reference; person search returns only persons linked to an in-scope parcel interest, submitted application or group | `TestDistrictIsolation` |
| Citizen / surveyor / public access to group or right data | None of the permissions exists for them: 403 (`forbidden`) on every register route, 401 without a token; the portal's `/register` pages redirect them to `/not-authorised`. No public projection of groups, members, representatives, consent evidence or rights history exists (ADR-0010 unchanged) | `TestPrivacy`, `web_m1_access_checks.py` |
| Silent rewrite of history | Members, representatives, rights and classifications only end (triggers); events, restriction details and consent records are append-only (`sl_forbid_mutation`); no route edits or deletes | `tests/db/test_pr2m2_land_rights.py` |
| Divergence between PR1 ownership and the register | The OWNERSHIP right is written by the database in the PR1 transaction; the guard refuses a mismatched or prematurely ended link; 14 integrity invariants report divergence (never repair it) | DB tests, `integrity_check` |
| Restriction mistaken for an enforced block | `enforcement = 'RECORDED_ONLY'` (CHECK) and notices in API and UI; no code path reads a restriction to refuse a transaction | `test_m9_fabric_transfers.py` (transfer approved and anchored with a recorded restriction) |
| PII in audit and logs | Audit details carry references, codes and ids; never member names | `services/land_rights.py` |

Known PR2-M2 limitations: no maker-checker on register writes (PR2-M4); evidence is a
reference, not a verified document; see `PR2-LIMITATIONS.md` §4.

### Survey technical QA gate (PR2-M3 increment 1)

| Threat / requirement | Control | Evidence |
|---|---|---|
| A surveyor approving their own work (SoD-2) | The service refuses a reviewer equal to `surveys.assigned_surveyor_subject` (403 `qa_forbidden`), and the `survey_qa_reviews` insert guard refuses it again (SQLSTATE 42501), so the rule does not depend on the UI or the service. The applicant is refused too (SoD-3) | `test_pr2m3_unit.py`, `tests/db/test_pr2m3_survey_qa.py`, `tests/integration/test_pr2m3_survey_qa.py` |
| QA by role alone / cross-district QA | `survey:qa_review`, `survey:qa_return`, `survey:certify` exist only as surveyor **grants** through an active surveyor membership and its scope; `permission_guard` resolves the survey's jurisdiction (`SURVEY_QA`) first: 403 `outside_jurisdiction` + DENIED audit; queue filtered in SQL. The PR1 capturer `musa.surveyor` holds no QA grant | unit `TestScoping`, integration `test_other_district_qa_surveyor_is_refused` |
| Registry acceptance or registration bypassing QA | Survey guard: ACCEPTED only from `QA_APPROVED` with an APPROVED QA review of the current capture version; `registration_decisions_qa_basis` trigger: an APPROVED registration needs a QA approval or a `PR1_PRE_QA` marker; the service checks both first | DB `TestQaGate`, `TestRegistrationAndParcelGuards` |
| A QA approval of a geometry that later changed | The review names the capture version (unique per survey and version) and stores the SHA-256 of the reviewed geometry; QA states keep the submitted survey and its evidence immutable | DB `test_qa_review_hashes_the_reviewed_geometry`, `test_evidence_is_frozen_during_qa` |
| A legacy survey presented as QA-approved | `PR1_PRE_QA` is a separate append-only marker ("Accepted under PR1 (pre-QA)"), inserted only when L-1..L-4 pass (trigger), never a QA review; the survey row is never updated | DB `TestLegacyMarker`, `TestUpgrade` |
| A registered parcel silently losing its status | `sl_parcels_guard` refuses any stored-status change away from REGISTERED (ADR-0022 C-5); reshape refusal unchanged; no bypass | DB `test_registered_parcel_cannot_change_status` |
| Silent rewrite of QA history | `survey_qa_reviews`, `survey_legacy_qa_classifications`, `survey_qa_gate_cutovers` are append-only (`sl_forbid_mutation`); downgrade refused | DB tests |

Known limitations of increment 1: QA is not maker-checker (PR2-M4); QA tolerances and
the authority to certify are synthetic (LEGAL VALIDATION REQUIRED); no QA route exists
for an already ACCEPTED survey that fails L-1..L-4 (added by increment 2, below); see
`PR2-LIMITATIONS.md` §5.

### Legacy QA, resurvey cases, field evidence, GIS workspace, boundary proposals (PR2-M3 increment 2)

| Threat / requirement | Control | Evidence |
|---|---|---|
| A legacy QA decision backdated or overwriting history | `survey_legacy_qa_reviews` is a separate append-only table bound to the current capture version; the guard computes the failed criteria and stamps `reviewed_at`; the survey row and `survey_reviews` are never touched | DB `TestLegacyQa` |
| Legacy QA by the capturer or applicant; legacy QA as a shortcut | Service SoD check (403 `qa_forbidden`) and guard 42501; the guard refuses PR1_PRE_QA, QA-approved, non-ACCEPTED and L-1..L-4-passing surveys | DB `TestLegacyQa`, integration `TestLegacyRoute` |
| A resurvey registering or reshaping a parcel | A case survey is never a registration basis (`registration_decisions_qa_basis`); acceptance records evidence only; integrity check `resurvey_registered_a_parcel` | DB `test_resurvey_never_registers_and_never_moves_the_parcel`, integration lifecycle |
| A fabricated application for a resurvey | Parcel-only case; `survey_reviews_one_parent` CHECK + parent guard (the parent must be the survey's own application or case) | DB `TestReviewParent` |
| A boundary correction applied in PR2-M3 | No approved / applied state in the CHECK; no `correction:approve` capability; no apply route; the proposal guard copies the accepted geometry and freezes geometry, sources and hashes; `parcels.geometry` of a REGISTERED parcel is immutable and `parcel_geometry_versions` accepts rows only from the parcel trigger (42501) | DB `TestBoundaryProposal`, `TestParcelProtection`; integration (`/apply` and `/approve` are 404/405; parcel status, geometry, hash and version count unchanged) |
| A requester or the resurvey surveyor reviewing a proposal | Service check (403 `separation_of_duties`) and the proposal guard (42501) on review start and rejection | DB `test_review_separation_reject_and_events`, integration lifecycle |
| Cross-district access to cases, proposals, evidence, GIS | `permission_guard` resolves the jurisdiction of the case / proposal / evidence parent / parcel; lists and neighbours filtered in SQL | integration `TestRefusals`, `web_m1_access_checks.py` |
| Malicious or mislabelled evidence files | Magic-byte allow-list (PDF / JPEG / PNG), document size cap, declared type must match, private bucket, opaque key, SHA-256 + ETag verified after write, orphan deleted on failure; downloads only as short-lived audited presigned URLs | integration (`unsupported_file_type`), unit `TestEvidence` |
| Personal data in evidence | Parties are a role, never a name; synthetic data only; nothing on-chain | schema CHECK, UI wording |
| Restriction or dispute information disclosed or implied | The workspace shows a restriction flag only to `restriction:view` holders and labels it "not enforced"; the dispute overlay is always unavailable until PR2-M5; the export carries no owner, contact or document data | integration `test_export_needs_the_grant`, lifecycle |
| Bulk geometry export | `gis:export` is grant-only (seeded only for `registrar.wau`); every export audited `GIS_EXPORTED` | unit `TestCatalogue`, integration |

Known limitations of increment 2: proposals are never applied (PR2-M4 maker-checker and
PR2-M10 `BOUNDARY_VERSIONED`); "return" of a proposal is a note plus withdrawal; see
`PR2-LIMITATIONS.md` §5.

**PR2-M3 C-7 mobile QA feedback (2026-10-31; first version in `c4f733a`, structured-feedback
follow-up committed separately, `PR2-M3-COMPLETION.md` §C12).** The surveyor app reads QA
feedback only from `GET /api/v1/surveys/assigned` (capability `survey:view_assigned`,
own assignments only, filtered in SQL by `assigned_surveyor_subject`; no new endpoint or
permission). Each item's optional `qaFeedback` `{status, revision, reason}` is derived in
SQL from the authoritative RETURNED `survey_qa_reviews` row of the listed revision's
predecessor (predecessor `QA_RETURNED`, same surveyor); free-text instructions, which
staff can write, are never treated as a QA decision (false-positive risk closed). The
response carries no reviewer subject, reviewer comment, review time or QA checks
(asserted by `tests/integration/test_pr2m3_survey_qa.py` and the DB test
`TestAssignedQaFeedback`, which pins the selected columns); another surveyor, a citizen
and the public cannot read it. The `/api/v1/survey-qa` routes stay reviewer-only and the
app never calls them; no QA decision can be made on the device, nothing new is queued in
the outbox, and SoD-2 stays enforced by the service and the database. The cached field is
stored only in the SQLCipher-encrypted `sync_meta` table and is never logged. No
migration or schema change.

### Cadastral and GIS integrity (PR1-M3)
- Every M3 GIS endpoint has a backend capability guard. `require_capability` derives the
  capability from the verified Keycloak token's roles; `X-Roles`, query parameters and
  request-body claims cannot grant it. Citizens and authenticated no-role users hold no
  unrestricted cadastral-management capability.
- Request models set `extra="forbid"`. Client-supplied `areaSqm`, `perimeterM`, lifecycle
  status, creator, measurement SRID and role/capability fields are rejected. PostGIS and
  the database trigger compute the authoritative measurements.
- Bound SQLAlchemy parameters are used for every SQL/PostGIS value. Fixed SQL fragments
  are source-controlled; no geometry, identifier or CRS is string-concatenated into SQL.
- Parcel geometry is typed `geometry(Polygon,4326)`, with database SRID/type validity
  constraints. `GisValidationService` is the only measurement CRS-resolution boundary;
  it transforms to configured `GIS_MEASUREMENT_SRID` and explicitly rejects out-of-zone
  centroids. It never silently switches to EPSG:32629.
- `ST_MakeValid` is never persisted or automatically accepted. It is used only to classify
  a malformed zero-area ring for an error report.
- The API reports duplicates/overlaps before inserting. The database remains the final
  authority through `parcels_no_interior_overlap`: an advisory lock plus GiST `&&` filter
  and exact interior relation prevent concurrent active overlapping parcels. Boundary
  touching remains allowed and is not an ownership conclusion.
- `parcel_geometry_versions`, survey points, ownership interests and ownership history
  preserve evidence/history. Database triggers refuse destructive edits/deletes. A
  current ownership interest may only close; it cannot be changed or reopened.
- The seed command first verifies `prototype_marker.is_prototype`; persons and
  institutions themselves carry `CHECK (is_synthetic)`. M3 cannot store a real-person
  row by accident.

### Citizen applications and documents (PR1-M4)
- The citizen identity key is the verified Keycloak `sub`, mapped once to a local synthetic
  person through `citizen_profiles`. Username, email, phone and display name are never
  identity keys. Applications additionally store `applicant_subject`, which is compared to
  the verified principal on every application/document route (BOLA control).
- M4 application status is limited to `DRAFT`, `READY_FOR_SUBMISSION` and `SUBMITTED`.
  Draft saves use expected-version optimistic concurrency; a stale save is refused with a
  409, not silently applied. Submission requires `Idempotency-Key` and is idempotent for
  the same key.
- Submitted applicant name, contact email and contact phone are snapshotted at submission.
  A later profile change cannot rewrite submitted application information.
- Application documents are private `StorageBucket.DOCUMENTS` objects only. API-mediated
  upload reads bounded bytes, validates PDF/JPEG/PNG magic bytes and declared MIME, computes
  SHA-256 itself, HEAD-verifies stored metadata and persists no binary in PostgreSQL.
- The client never supplies bucket, object key, digest, ETag, owner, reference number or
  lifecycle status. Object keys are opaque random UUID/date paths and are omitted from API
  responses. Download requires parent-application BOLA and a short-lived `AccessGrant`.
- Object/database writes are not cross-system transactions. Upload attempts a compensating
  object delete on metadata-transaction failure. Draft removal is retryable
  `ACTIVE -> REMOVE_PENDING -> REMOVED`; submitted document mutation is blocked in both
  service and database triggers.
- A citizen provisional location remains an application-only rough Polygon. M3 validates it
  when supplied, but it never creates/updates an authoritative parcel geometry.
- M4 currently accepts local file URIs in the mobile upload boundary. No native document
  picker is installed or claimed; adding one requires an approved/pinned Android+iOS
  dependency and native validation.

### Input and data handling
- Pydantic v2 validation on every request; unknown fields rejected.
- Zod mirrors on web and mobile for fast feedback, with the server remaining authoritative.
- SQLAlchemy parameter binding throughout; no string-concatenated SQL, including PostGIS
  calls.
- Upload allowlist (PDF, JPEG, PNG) verified by magic bytes, not extension; 10 MB
  document / 8 MB photo caps; per-application count cap; filename sanitisation.
- Opaque randomised object keys (secure object references); no enumerable paths.
- Object storage buckets are private; downloads use presigned URLs valid ≤5 minutes, issued only
  after an authorisation check.
- SHA-256 recorded for every stored object.

### Transport and configuration
- TLS-ready configuration; HSTS, secure cookies and TLS termination documented for
  deployment. Plain HTTP only on local loopback during development.
- Configuration exclusively through environment variables, validated at startup.
- `.env.example` contains placeholders only; `.env` is git-ignored. No secret value is
  ever committed.

### Application hardening
- Rate limiting on public verification, authentication proxy routes and uploads, per IP
  and per subject.
- Sanitised error responses carrying a stable error code and correlation ID; no stack
  traces, SQL text or internal paths returned.
- Structured JSON logging with PII and token redaction filters.
- Idempotency keys on submission, sync and transfer endpoints to prevent duplicate
  state-changing effects.

### Mobile
- SQLCipher AES-256 encryption for the local survey database.
- Database key generated on device, stored in Keystore/Keychain with device-only,
  unlocked-access protection; never in JS storage, bundles or logs.
- Screenshot suppression on certificate and document screens: **NOT IMPLEMENTED.** Listed
  here since PR1-M0, but no screen sets `FLAG_SECURE` (Android) or an iOS capture guard.
  Corrected at PR1-M8, which adds the citizen certificate section; the certificate is a
  public-verifiable prototype document, so this is recorded as a gap rather than added
  silently (`IOS DEVICE VALIDATION PENDING` would apply to any fix).
- No sensitive values in device logs.

### Ledger privacy and access (PR1-M7)
- Hash-and-reference payloads only. The chaincode accepts **exactly** eleven fields and
  refuses unknown ones, so personal data cannot be added under a new key; hashes must be
  64-char lowercase hex, references must match fixed patterns.
- Names, contact details, documents, photos, notes, application content, full geometry
  and party identifiers remain off-chain (party ids only inside the ownership hash).
  `tests/integration/test_m7_fabric_ledger.py` scans **every** anchor on the real ledger
  for personal data and unexpected keys.
- Only the NLAMSP client identity may write anchors (contract check, proven on the real
  network by `self-test.sh`); endorsement requires both synthetic organisations.
- The Python services hold **no** Fabric identity. The internal adapter is the only holder
  of `User1@nla` (read-only volume), has **no host port**, requires
  `FABRIC_ADAPTER_TOKEN` (≥ 24 chars, constant-time compare), allow-lists chaincode
  functions and returns bounded, PEM-stripped diagnostics. Organisation **admin**
  identities never leave the `fabric-tools` container.
- Fabric peers run with `FABRIC_LOGGING_SPEC=nodeCmd=warning:info`: at INFO the peer
  prints its merged configuration, including the CouchDB password, on every start.
  `secret-audit.ps1` checks the Fabric containers' logs for every `.env` secret.
- Development identities (cryptogen) live in the `sl-dlrbvp-fabric-crypto` volume; no key,
  certificate, wallet or genesis block is committed (`.gitignore`, repository secret audit).
- Ledger endpoints are officer/admin only with audited denials; citizens see a
  plain-language label; diagnostics (`blockchain:tx_view`) are national-admin only.
- **LEGAL VALIDATION REQUIRED:** whether hash commitments of personal data are personal
  data under applicable law, and the evidentiary weight of a ledger anchor.

- **Resolved at PR1-M10 (2026-10-25):** `FABRIC_COUCHDB_PASSWORD` was rotated. The new
  value is environment-supplied (`.env` only, not committed); after recreating both CouchDB
  containers and both peers (ledger volumes kept, height unchanged) the previous value is
  refused (HTTP 401) and the new one accepted (HTTP 200) on both state databases, and
  neither value appears in any Fabric container log. History: the CouchDB password was
  visible in local Docker logs of the development peers before the M7 logging fix; it was
  to be rotated before this environment is shared or promoted
  (`PR1-M7-COMPLETION.md` §6–7). Rotation changes `.env` only.

### Prototype certificates and public verification (PR1-M8)

**PR1-M8 — COMPLETE** (ADR-0016, Accepted). No
security control below is claimed as verified beyond the evidence recorded in
`PR1-M8-COMPLETION.md`.

| Threat | Control |
|---|---|
| Altered PDF presented as genuine | The SHA-256 of the exact stored PDF bytes is committed on the ledger before the certificate is `ISSUED`. The public PDF check compares an uploaded file's SHA-256 with both the database and the ledger. Changing one byte gives `MISMATCH` |
| Altered PDF carrying a genuine QR | The QR proves only which reference to look up. The public page tells the reader to compare the displayed (masked) details with the document and to use the file check (`PUBLIC-VERIFICATION.md`) |
| Personal data or status in the QR | The QR encodes only `<PUBLIC_VERIFICATION_BASE_URL>/verify/<opaque id>`; no status, name, storage location or credential (`QR-DESIGN.md`) |
| Enumeration | Certificate numbers carry 40 random bits (not sequential); public ids 192 random bits. No public lookup by parcel reference (sequential) |
| Existence oracle | Unknown, malformed, pending and failed references return the identical generic `INVALID` body, with no certificate fields |
| Disclosure | Separate public schema; owner name masked server-side (`PUBLIC_OWNER_NAME_DISCLOSURE`, `FULL` refused at startup in PR1); no database id, tx ID, storage key or ledger diagnostic in public responses |
| Flooding / brute force | In-process sliding-window limits per minute: 120 per client and 30 per lookup value for lookups, 20 per client for PDF checks; 429 `rate_limited`. **PR1 limitation:** per-process (single API instance), and behind the web BFF all public traffic shares one client bucket (the API sees the portal's address) |
| Verification log as a tracking record | `certificate_verifications` stores keyed HMAC-SHA-256 of the client address and of the lookup value only. The key is random per API process and never stored, so hashes cannot be linked across restarts or reversed offline |
| Storage exposure | No raw or presigned S3 URL reaches a browser, the mobile app or the public. Officers and owners download through the API, which re-checks SHA-256 and size before serving (`certificate_artefact_mismatch` otherwise) |
| Mobile PDF hand-off | `POST /me/certificates/{id}/download-link` returns a 2-minute HMAC-signed, single-certificate path with a hashed subject; the key is per process (restart revokes every link). The app accepts only the exact download path prefix and opens it via the OS (`ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`) |
| Unauthorised revocation | `certificate:revoke` is held by `national_admin` only, separate from `certificate:issue` (land officer). Revocation needs a reason code, a reason text and an `Idempotency-Key`; denials are audited. The issuing officer cannot revoke |
| Revocation hidden by a ledger outage | Revocation is effective off-chain at once; public verification fails closed to `REVOKED` before the REVOKE record reaches the ledger |
| Public PDF upload as an attack vector | Read bounded to `PUBLIC_PDF_CHECK_MAX_BYTES` (2 MiB) + 1, `%PDF-` magic bytes required, hashed in memory and discarded: never stored, parsed, rendered or executed. The portal relays it in memory; same-origin POST only |
| Officer/citizen access | Every certificate route has a capability guard; citizen access is an object-level ownership check, another owner's id gives 404 (audited). Citizens never see ledger diagnostics |
| Ledger privacy | Chaincode 1.1.0 accepts exactly the listed fields; the reason text stays off-chain (SHA-256 only) |

LEGAL VALIDATION REQUIRED: the public disclosure level, the evidential meaning of a public
verification result, and certificate format, authority, signature and stamp requirements.

### Session handling in the web portal (PR1-M2)
- The browser holds **only** a signed session identifier in an httpOnly cookie. Access and
  refresh tokens never leave the server, so an XSS flaw in the portal cannot exfiltrate a
  usable token.
- The cookie is HMAC-SHA256 signed, verified with a constant-time comparison. It is signed
  rather than encrypted, which is sufficient precisely because it carries no secret —
  tokens live in the server-side store.
- `SameSite=Lax`, deliberately not `Strict`: the OIDC flow returns the user by a top-level
  cross-site redirect, and `Strict` would withhold the cookie on that navigation so every
  sign-in would fail. CSRF on the callback is handled explicitly by the `state` parameter
  instead.
- `Secure` is set when `NODE_ENV=production`. Local development runs over plain HTTP on
  loopback, where a Secure cookie would never be sent at all. Any network-reachable
  deployment must run in production mode with TLS termination — listed as a known
  weakness below.
- The username and password form is Keycloak's own login page, never a portal page.
  "Staff sign in" links point at `/api/auth/login`, which redirects straight to it. The
  `sl-dlrbvp` login theme (`infrastructure/docker/keycloak/themes/sl-dlrbvp`, mounted
  read-only) is presentation only. It overrides the page shell (`template.ftl`), the card
  footer, one stylesheet and messages, and inherits every form template from
  `keycloak.v2` unchanged, including `login.ftl`. Flows, the password policy, brute-force
  protection and token settings are untouched, direct access grants stay disabled on the
  portal client, and the theme loads no external resource. It carries the prototype
  banner and the placeholder authority label, and no real authority's name or emblem.
  The provisioner sets `loginTheme` and refuses to report ready if Keycloak has not
  loaded the theme. The theme hides the self-registration link for the portal client
  only. That is a presentation choice, not a control: realm registration stays enabled
  (for mobile citizens) and still produces a `citizen` with no portal workspace.
- PKCE S256 and the `state` parameter are both generated server-side and stored in an
  httpOnly cookie with a ten-minute lifetime. A mismatched or absent state is refused.
- Logout clears the server-side session and performs RP-initiated logout at Keycloak, so
  the identity-provider session ends too. Replaying a logged-out session cookie is
  refused, verified by `infrastructure/scripts/web-auth-e2e.ps1`. That test is
  non-vacuous: it fails if no cookie was captured, and first proves the same replayed
  value IS accepted while the session is live (positive control).
- The E2E harness keeps its own cookie jar instead of .NET `CookieContainer`, because
  `CookieContainer` will not return a `Secure` cookie for an `http://localhost` request.
  The manual jar is what lets the harness assert the literal `HttpOnly`, `Secure` and
  `SameSite=Lax` attributes of the production-mode image over the local HTTP prototype.
  Do not replace it (rationale in the script header).

### Verification artefacts
- Captured verification output (E2E transcripts, debug logs) can contain JWTs, cookies,
  authorization codes or passwords. Such captures are written **outside** the repository,
  and `.gitignore` excludes `*.out`, `*.err`, `*.log`, `tmp-*`, `e2e-*.txt`,
  `*-run.txt`, `test-results/` and `playwright-report/`.
- PR1-M2 incident (synthetic data): an E2E transcript `e2e-run.out` in the working tree
  contained an ID token for the synthetic user `fatmata.officer`. It was never committed
  (the repository had no commits). The token is treated as compromised: the file was
  deleted, the token had already expired, and every Keycloak session for that user was
  terminated through the Admin API (`POST /users/{id}/logout`, 204; 0 sessions
  remaining).

### Identity-provider readiness (PR1-M2)
- `identity_usable` is a **required** readiness dependency. A Keycloak container answering
  its own health endpoint is explicitly not sufficient: PR1-M2 was blocked by a realm that
  was structurally healthy and functionally unusable.
- Readiness mints a real token for a synthetic user and asserts the claims authorisation
  depends on. That single act functionally proves the realm, clients, client-scope links,
  roles and test users.
- The probe holds **no Keycloak administrative credentials**. Granting the API admin rights
  to introspect configuration would be a worse security position than the problem it
  solves.
- No token, claim value or secret is written to logs or to the readiness response. Failures
  report an HTTP status and an OAuth error code only.

### Audit
- **As built (PR1-M6, ADR-0014):** the table is `audit_events`, append-only by trigger
  (`sl_forbid_mutation`). It covers the M6 officer surface: every officer decision (success
  inside the decision transaction) and every refusal on officer routes (DENIED, CONFLICT,
  PRECONDITION_FAILED, written in a separate transaction so the refusal survives the
  rollback). No foreign keys, so denials naming guessed ids are kept. Details are bounded
  and carry no personal data or tokens. M2–M5 citizen/surveyor/GIS denials are still
  structured-log events only; extending `audit_events` to them is outstanding. The
  "no UPDATE or DELETE grant" role separation below is planned, not yet configured: the
  prototype uses one database role and relies on the append-only triggers.
- Application workflow history is `application_events` (append-only); a deferred
  constraint trigger refuses any post-submission status change without a transition row.
- Planned: append-only `audit_logs`; the application database role has no UPDATE or DELETE grant.
- Authorisation denials are logged as security events with the subject, the path, the roles
  held and the roles required, ready to become `audit_logs` rows in PR1-M3.
- Logged events: login, application submitted, survey assigned, survey submitted,
  application approved, application rejected, correction requested, parcel registered,
  ownership registered, certificate issued, certificate revoked/suspended/superseded,
  transfer requested, transfer approved/rejected, blockchain transaction submitted,
  verification attempted, authorisation denied, admin user/role change.
- Every record carries actor, role, event type, target type and ID, previous state, new
  state, correlation ID, hashed client IP and timestamp.

### Dependencies
- Pinned versions with committed lockfiles.
- No deprecated packages. Realm is specifically excluded on these grounds (ADR-0004).

---

## 2. Deliberately deferred (documented, not silently skipped)

MFA, formal threat model sign-off, third-party penetration test, WAF, field-level database
encryption, KMS/HSM-backed key management, SIEM integration, automated dependency and
container scanning in CI, secret rotation automation, production certificate management.

All are prerequisites for handling real data; none are PR1 acceptance criteria.

---

## 3. Prototype data rule

PR1 must never contain real personal data. `persons.is_synthetic` defaults to true, the
seed loader refuses to run against a database not flagged as prototype, and every client
surface carries a prototype banner.

Certificates prominently carry **"PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"** and are
issued under the placeholder label **"SL-DLRBVP Prototype Registry Authority"**. The name
or branding of any real authority must never be used in a way that could imply official
issuance.

Seed geography is confined to Western Area Urban and Western Area Rural with synthetic
boundaries, which are not authoritative administrative geometry.

---

## 4. Known prototype weaknesses (accepted for PR1)

| Weakness | Accepted because | Must change before production |
|---|---|---|
| Fabric test crypto material (cryptogen), single orderer, keys in a Docker volume, no HSM | Development network only | Yes |
| Adapter authenticated by a shared bearer token over plain HTTP on the private Docker network | Internal-only service, no host port | Yes — mTLS or workload identity |
| Chaincode-as-a-service connection without TLS | Private Docker network only | Yes |
| Self-service citizen registration with no identity proofing | Synthetic identities only | Yes — civil registration integration (**LEGAL VALIDATION REQUIRED**) |
| No MFA for officer and admin accounts | Prototype scope | Yes |
| Local secrets in developer `.env` files | Developer convenience, nothing real | Yes — managed secret store |
| Hashed-IP-only attribution in audit records | Privacy-preserving default | Revisit with legal guidance |
| M8 public rate limits, verification-log hash key and download-link key are per API process; behind the web BFF all public traffic shares one rate-limit bucket | Single API instance in PR1 | Yes — shared limiter keyed on the real client address, managed keys |
| ~~`FABRIC_COUCHDB_PASSWORD` was exposed in local development peer logs (M7, fixed in logging)~~ **Rotated at PR1-M10** (old value refused) | — | Rotate on a schedule in any shared environment |
| On the PR1-M10 validation machine 7 of 9 `.env` secrets still equal the public `.env.example` placeholders (all except `FABRIC_ADAPTER_TOKEN` and the rotated `FABRIC_COUCHDB_PASSWORD`; found by the M10 secret audit, PR1-M10-COMPLETION F11) | Local, loopback-only, synthetic-data demo | Yes — generate every secret before the environment is shared, exposed or promoted |
| Web CSP allows `script-src 'unsafe-inline'` (Next.js inline bootstrap scripts) | All pages are server-rendered, no third-party origins; CSP still blocks framing, plugins, foreign form targets and base-URI changes | Yes — nonce-based CSP via middleware |
| No TLS locally, so no HSTS (the API sends HSTS only on HTTPS requests) | Loopback-only development | Yes — TLS termination with HSTS |
| `sl-dlrbvp-test-harness` Keycloak client with Direct Access Grants | The authentication tests need real tokens without driving a browser. It is deliberately separate from every application client, so the deprecated password grant is never enabled on a client a user-facing app can use | **Yes — delete this client.** It must not exist in any non-prototype deployment |
| **PR1 LIMITATION: the web session store is process-local memory and is valid only for the single-process prototype deployment.** Pinned to `globalThis` so the separate Next.js server bundles share one store per process; it does nothing across processes. See [`SESSION-STORE.md`](SESSION-STORE.md) | One `web` container, one Node.js process; sessions are lost on restart | **Yes — not production-ready.** Multi-instance deployment must use a shared server-side session store (Redis or the database). The browser must still never receive an access or refresh token |
| Private M4 document storage uses bounded whole-file buffering (max configured 10 MiB), not arbitrary-size streaming | Existing provider-neutral abstraction accepts bytes; cap is enforced before buffering beyond it | Yes — streaming multipart/scan pipeline before larger production uploads |
| M4 native document picker | No Android/iOS picker dependency is installed or device-validated; citizen UI accepts a readable local URI only | Yes — choose pinned two-platform dependency and complete native validation before production |
| M3 GIS endpoints are prototype-wide for officer/admin roles until local user-to-district assignment is delivered | The users/role administration workflow has not been built; trusting a district claim would be worse | Yes — mandatory server-side user-record district filter before any real/multi-district deployment |
| `Secure` cookie flag is conditional on `NODE_ENV=production` | Local development is HTTP on loopback, where a Secure cookie is never sent | Yes — always run network-reachable deployments in production mode with TLS |
| Readiness probe credentials (`KEYCLOAK_TEST_CLIENT_SECRET`, synthetic user password) are available to the API | Needed to mint a real token and prove the realm is usable; far preferable to giving the API Keycloak admin rights. Absent outside prototype mode, where the probe reports `skipped` | Yes — remove with the test-harness client |
| Keycloak `sslRequired: none` and `start-dev` | Local HTTP development | Yes — `sslRequired: all` and `start` with a real hostname |
| Synthetic user passwords shared across all test accounts | Synthetic accounts in a prototype realm | Yes — no shared credentials with real users |


### Surveyor field workflow and evidence (PR1-M5)
- Assignment list, sync, evidence upload and submission compare `assigned_surveyor_subject` with the verified token `sub` in the service; neither a path, body nor query value can select another surveyor's work.
- Every M5 mutation requires an expected capture version, locks the survey, and refuses `SUBMITTED_FOR_REVIEW` in both service/database controls. Point sync, evidence upload and submit require bounded `Idempotency-Key` values; a reused key with different input is refused. The server persists the result version and, for evidence, photo id so an identical photo retry replays the original response without another object write or capture-version increment.
- Survey photos are API-mediated, bounded, JPEG/PNG magic-byte and declared-MIME checked, SHA-256 recorded, stored only in private `StorageBucket.SURVEY_PHOTOS`, HEAD-verified, and compensating-deleted after possible object/metadata failure. Keys are opaque and never returned.
- Server-side PostGIS validation is required before submission. An overlap report remains a spatial fact for later review and does not itself reject submission. M5 creates no officer decision, parcel, ownership, certificate or Fabric state.

### Officer review and registration (PR1-M6)
- Every officer route declares a capability guard derived from the verified token roles;
  a denial writes an `audit_events` DENIED row before the 403. Approval requires all of
  `application:approve`, `parcel:register` and `ownership:register`. `district_admin` can
  read but holds no decision capability. Citizens, surveyors and role-less users are
  refused every M6 endpoint (tested per endpoint × role).
- Separation of duties: an officer cannot decide an application they submitted or a
  survey they captured (403 `officer_forbidden`). Officers cannot see citizen drafts
  (404, indistinguishable from an unknown id).
- Request bodies forbid unknown fields; geometry, area, parcel reference, owner and status
  are never accepted from a client. Accepted and registered geometry is copied in SQL.
- Every decision requires expected version(s) and an `Idempotency-Key`; key + request
  SHA-256 are stored on the decision row, so retries replay and conflicting reuse is
  refused. Registration takes the parcel spatial advisory lock and re-runs the PostGIS
  conflict check inside the transaction.
- Officer responses are separate schemas. Internal notes, actor subjects and audit
  details never appear in citizen responses; the citizen sees only a status label, the
  registered parcel reference and a registration-rejection reason.
- Evidence downloads are short-lived private grants issued after the capability check;
  object keys are not exposed.
- Web portal decisions are same-origin form POSTs: route handlers refuse a mismatched
  `Origin` (or, without `Origin`, anything but `Sec-Fetch-Site: same-origin`) with 403
  before any API call, forward only contract fields, and redirect back with an outcome
  code from a fixed vocabulary, so a crafted link cannot inject displayed text. Tokens
  stay server-side.
- PR1: district scoping was not enforced. **Closed in PR2-M1**: officer access is limited
  to the jurisdiction of the caller's memberships (§Identity, permissions and
  jurisdiction).

### Ownership transfer controls (PR1-M9)

> A transfer is a prototype workflow record, not a legal conveyance. LEGAL VALIDATION
> REQUIRED. ADR-0017 (Accepted).

| Threat / requirement | Control | Evidence |
|---|---|---|
| BOLA: transferring someone else's parcel | Server derives the owner from the token's citizen profile; only the sole current owner may request (`transfer_not_current_owner`, 403, audited `DENIED`). Citizen transfer reads/cancels are scoped to the caller; others get 404 | `TestRequest`, `TestReviewDecisions`, `test_m9_transfer_api.py` |
| Wrong roles | `transfer:request` citizen only; `transfer:review`/`transfer:approve` land officer only; district admin and surveyor refused; national admin read-only (`record:view_national`) | authorisation matrix + `TestTransferRoutesAuthorisation` |
| Self-dealing | The deciding officer may not be the requester or the recipient (`officer_forbidden`) | `test_parties_cannot_decide` |
| Stale / concurrent decisions | `expectedOwnershipStateRef` and `expectedVersion`; row locks; partial unique index (one active per parcel); exactly one of concurrent approvals wins; replays by Idempotency-Key | `TestApproval` |
| Client-supplied ownership facts | Request bodies forbid extra fields (owner, share, status, ledger result, certificate) | `test_request_bodies_forbid_extra_fields` |
| Bypassing the service layer | DB triggers: immutable request snapshot, state machine, APPROVED preconditions, interest close/open bound to the transfer, certificate supersession bound to the transfer, append-only decisions/events, no deletes | `TestDatabaseGuards` |
| Recipient enumeration | Opaque 60-bit recipient code; lookups rate-limited (10/min/subject, in-process — **single-instance limitation**) and audited; answer is a masked name only; unknown and malformed codes give the same `recipient_not_found` | `test_recipient_lookups_are_rate_limited` |
| Personal data on the ledger | Ledger input: opaque references and hashes only; party ids appear only inside the hashed ownership state | `test_ledger_input_holds_no_personal_data`, `test_ledger_privacy` (real Fabric) |
| Disclosure to the other party | Citizen views show the counterpart as a masked name; an incoming transfer is visible to the recipient only once APPROVED; no ledger ids, hashes or officer notes | `transferApi.test.ts`, HTTP flow test |
| Faked ledger outcomes | Transaction ids recorded only from the ledger; lost replies reconciled by key; conflicts never overwritten; MISMATCH recorded, never repaired | `TestAnchoring`, real-Fabric slice and scenarios |
| Certificate after transfer | Previous certificate SUPERSEDED atomically; replacement only after transfer + registration verify MATCH; citizen sees only certificates of their own interest | `TestReplacementCertificate` |
| CSRF on officer forms | Same-origin check on `/officer/transfers/{id}/actions`; outcome codes only | officer e2e §2c |

Carried-forward limitations (unchanged by M9): screenshot suppression on mobile NOT
IMPLEMENTED; rate limiters single-instance; production Fabric (HA orderer, CA, HSM) out of
scope; native Android/iOS validation pending (`ANDROID NATIVE FIELD VALIDATION PENDING`,
`IOS DEVICE VALIDATION PENDING`). (`FABRIC_COUCHDB_PASSWORD` was rotated at PR1-M10.)

### Release hardening (PR1-M10)

| Area | Control | Evidence |
|---|---|---|
| API response headers | `SecurityHeadersMiddleware` on every routed response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`, `Permissions-Policy` (camera, microphone, geolocation, payment, usb off), `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'…` (the `/docs` and `/redoc` pages get a CSP that lets them render); `Cache-Control: no-store` on authenticated requests unless the route set its own; `Strict-Transport-Security` **only** on HTTPS requests | `tests/test_m10_security_headers.py`, `health_check.py` §7, `web_release_checks.py headers` |
| Web response headers | CSP `default-src 'self'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'`, plus `Permissions-Policy`, `Cross-Origin-Opener-Policy`, nosniff, DENY, `strict-origin-when-cross-origin`; no `unsafe-eval` in production; no HSTS over HTTP | `web_release_checks.py headers` |
| Error sanitisation | Unhandled exceptions return only `{code, message, correlationId}`; no SQL, paths, connection strings or stack traces | `TestErrorSanitisation` |
| Process stability | Certificate PDF rendering serialised per process: concurrent WeasyPrint renders crashed the interpreter (segmentation fault) — a denial-of-service defect found in M10 regression | `TestConcurrentCertificateRendering` |
| Reproducible images | `python:3.13-slim` and `node:24-slim` pinned by digest in the API and web Dockerfiles and the Keycloak provisioner; every other image was already digest-pinned | `docker-compose.yml`, Dockerfiles |
| Accessibility error messaging | Error notices shown after an action carry `role="alert"`; static record notices `role="note"` | `web_release_checks.py a11y` |

Unchanged and still accepted for PR1: screenshot suppression NOT IMPLEMENTED (not
required for a synthetic-data demonstration; a production gap); in-process,
single-instance rate limiting (production: a shared store such as Redis, or limiting at
the gateway); district scoping not enforced (closed in PR2-M1).
