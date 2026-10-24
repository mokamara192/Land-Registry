# PR1-M8 completion report — prototype certificates, QR and public verification

**Status: PR1-M8 — COMPLETE.** Approved for closure 2026-10-24.

| Dimension | Status |
|---|---|
| Implementation | **COMPLETE**, verified below against the real **development** Fabric network |
| ADR-0016 (certificate lifecycle, numbering, QR reference, ledger commitment, public verification) | **Accepted** |
| S-10 scope amendment | **Approved** (PR1-SCOPE §3b, §4; see "Approved S-10 amendment" below) |
| Certificate legal effect, format, authority, signature/stamp | **LEGAL VALIDATION REQUIRED** |
| M9 ownership transfer / supersession | Not implemented. No M9 work started |
| Android native field validation | **PENDING** — `ANDROID NATIVE FIELD VALIDATION PENDING` |
| iOS native validation | **PENDING** — `IOS DEVICE VALIDATION PENDING` |

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** Every certificate is issued under the
> placeholder label **"SL-DLRBVP Prototype Registry Authority"** from synthetic data. No real
> authority's name or branding is used. A `VALID` public result means only that the file and
> its record match the prototype registry and its development ledger. It does not confirm
> legal ownership. **LEGAL VALIDATION REQUIRED.**

## Baseline commit

The verified M8 baseline commit SHA is **`955e4c412ca9dd78be37305fd784bd2ce545f3b3`**
(`feat: complete PR1 M8 certificate and QR verification`, on `main`). This completion
record is committed immediately after the baseline because a Git commit cannot contain
its own SHA. It does not begin PR1-M9.

## Final Fabric deployment

| Fact | Value |
|---|---|
| Chaincode | `landregistry` |
| Version / sequence | **1.1.0 / 2** (upgraded in place from 1.0.0 / 1; ledger volumes kept) |
| Approvals | `NLAMSP: true`, `DLAMSP: true` |
| Package ID | `landregistry_1.1.0:8afecb2817c7…d891618` (installed on both peers) |
| Gateway adapter | `sl-dlrbvp/fabric-gateway-adapter:0.2.0` |
| M7 regression | all **18** pre-upgrade registration anchors re-verify **`MATCH`** under 1.1.0 |
| Synthetic M8 evidence | certificate `SLP-2026-7FCW-Z72D`, tx `52ca3741ed11c69cdd404835242cfc2ca1e9c218cd8411b9ccbbf439fd984ac9`, block 57, `pdfSha256` `adf7ebd8b507fac26b4c3d8b532eb50dcba663b8d8c726f8a0cce1944e79a54a` (scratch database; synthetic data; no secret) |

## Approved S-10 amendment

- **Public parcel-reference search is intentionally excluded from PR1.** Parcel references
  are sequential; ADR-0010 does not approve a parcel-indexed lookup.
- Public verification remains available through the certificate number and the opaque QR
  reference.
- **`SUSPENDED` is deferred.** PR1 has no suspension lifecycle.
- **`UNAVAILABLE`** is a temporary inability to complete verification, because the ledger or
  the stored file could not be read.
  - It is **never** treated as `INVALID` and is not a finding of fraud.
  - In code, `LEDGER_UNAVAILABLE` and `ARTEFACT_UNAVAILABLE` map only to `UNAVAILABLE`.
  - The file check returns a distinct `UNAVAILABLE`.
  - The web shows "Cannot be confirmed right now".
- Traceability (AC-19/20/21, S-10): `PR1-SCOPE.md` §3b.

## Accepted limitations (none is complete)

| Limitation | Status |
|---|---|
| Android native field validation | `ANDROID NATIVE FIELD VALIDATION PENDING` |
| iOS device validation | `IOS DEVICE VALIDATION PENDING` |
| Accessibility | No manual screen-reader or accessibility-expert validation; no automated audit |
| Screenshot suppression on certificate/document screens | **NOT IMPLEMENTED** |
| Fabric topology | Development only; production-grade Fabric is out of PR1 scope |
| Certificate legal effect | **LEGAL VALIDATION REQUIRED** |
| Public rate limiter, log-hash key, download-link key | In-process, prototype/single-instance only |
| `FABRIC_COUCHDB_PASSWORD` | Must be rotated before the environment is shared or promoted |

## 1. Starting point

| Item | Value |
|---|---|
| M7 baseline | `899bb1e987e2098823b6e0ca426af74ab274a022` |
| M7 completion record (HEAD before M8) | `a846ed01240069dd44f4b7a249fbef122e7a8fbe`, branch `main` |
| Migration head before | `0010_m7_fabric_anchoring` (unchanged by M8) |
| Chaincode before | `landregistry` 1.0.0, lifecycle sequence 1 |

M2–M7 history is unchanged. Migration `0010` was not edited.

## 2. Delivered

Design and specs: [PR1-M8-WORKFLOW.md](PR1-M8-WORKFLOW.md),
[CERTIFICATE-SPECIFICATION.md](CERTIFICATE-SPECIFICATION.md),
[PUBLIC-VERIFICATION.md](PUBLIC-VERIFICATION.md), [QR-DESIGN.md](QR-DESIGN.md),
[CERTIFICATE-REVOCATION-RECONCILIATION.md](../blockchain/CERTIFICATE-REVOCATION-RECONCILIATION.md),
[CHAINCODE.md](../blockchain/CHAINCODE.md) §8,
[ADR-0016](../architecture/adr/ADR-0016-prototype-certificates.md).

- **Migration `0011_m8_certificates`** (forward-only; downgrade refused):
  - Tables `certificates`, `certificate_ledger_events`, `certificate_events` and
    `certificate_verifications`.
  - Insert guard: the parcel must have an `ANCHORED` registration anchor.
  - Lifecycle/immutability triggers: the snapshot, number, PDF hash and key are write-once,
    `ISSUED` requires an `ANCHORED` ISSUE commitment, and nothing is deleted.
  - Partial unique index: one live certificate per parcel.
  - The `blockchain_transactions` attempt log is generalised (`anchor_id` nullable plus
    `certificate_event_id`, exactly one non-null).
  - Audit resource type `CERTIFICATE`.
- **API:**
  - `app/blockchain/certificate_canonical.py`: snapshot `sl-dlrbvp/certificate-snapshot/v1`,
    ledger input `sl-dlrbvp/certificate-anchor/v1`, template `pr1-certificate-v1`.
  - Gateway certificate calls.
  - Certificates repository and service: eligibility (M7 anchor `ANCHORED` **and** a live
    `MATCH`), idempotent and concurrency-safe preparation, render once, private storage with
    HEAD check, reconcile-first delivery, verification, revocation and signed download links.
  - WeasyPrint renderer with a vector QR.
  - Public verification service with masking, a generic `INVALID`, hashed logging, rate
    limits and a transient PDF check.
  - Routers for officers, citizens, public verification and download links.
  - Capabilities `certificate:view` and `certificate:revoke` (national admin only).
  - The anchor worker also drains certificate commitments.
- **Chaincode `landregistry` 1.1.0:**
  - `IssueCertificate`, `RevokeCertificate`, `GetCertificate`, `VerifyCertificate`,
    `GetCertificateHistory` and `ListCertificates`.
  - Cross-check against the registration anchor and one unrevoked certificate per parcel.
  - Revocation is a separate write-once record; the issuance record is never modified.
  - The M7 functions are unchanged.
- **Gateway adapter** 0.2.0: certificate allow-list, exact argument counts and certificate
  error codes.
- **Upgrade tooling:** `fabric_network.py upgrade` (in-place lifecycle upgrade, ledger
  volumes kept) and idempotent approve in `deploy-chaincode.sh`.
- **Web:**
  - Officer certificate card on `/officer/parcels/[id]`, with issue and verify.
  - `/officer/certificates/[id]` with history, verify, administrator revoke and PDF download
    (CSRF-checked route handlers).
  - Admin counts on `/admin/blockchain`.
  - Public `/verify`, `/verify/number` and `/verify/[publicId]`, plus the PDF check.
- **Mobile (shared code):** citizen certificate section, a 2-minute signed download link
  opened by the OS, and a `certificateApi` Jest suite.
- **Docs:**
  - Updated: README, PR1-SCOPE, ARCHITECTURE, DATABASE, API, BLOCKCHAIN, CHAINCODE,
    FABRIC-NETWORK, SECURITY, SETUP, DEMO-GUIDE (Demo 0f), PLATFORM-VALIDATION and the ADR
    index.
  - Added: the five M8 specs, ADR-0016 and this report.
- **Dependencies (pinned):**
  - Runtime: `weasyprint==70.0`, `pillow==13.0.0`, `qrcode==8.2`.
  - Dev: `pypdf==6.21.2`, `zxing-cpp==3.1.1`.
  - Debian packages in the API image: Pango/HarfBuzz/DejaVu.

## 3. Verification evidence (2026-10-24, this machine)

### 3.1 Deployment to the live development stack

| Step | Evidence | Result |
|---|---|---|
| API and web images rebuilt | `docker compose --profile core build api web` | exit 0 / 0 |
| Backup before migration | `pg_dump -Fc` → `sl_dlrbvp-pre-0011.dump` (results dir, outside the repo) | exit 0 |
| Live migration | `db-migrate`: `Running upgrade 0010_m7_fabric_anchoring -> 0011_m8_certificates` | exit 0; `alembic_version` before `0010_m7_fabric_anchoring`, after `0011_m8_certificates` |
| Data preserved | counts before = after: parcels 151, registered 18, anchors 18, anchored 18, ownership_interests 24, ownership_history 25, blockchain_transactions 36, audit_events 591 | identical |
| Chaincode lifecycle upgrade | `fabric_network.py upgrade`: package `landregistry_1.1.0:8afecb2817c7…d891618` installed on both peers; approved `NLAMSP: true`, `DLAMSP: true`; committed | **`Version: 1.1.0, Sequence: 2`**, approvals both true; ledger volumes kept (height 56 before the first M8 write) |
| Contract info (evaluate) | `GetContractInfo` | `version 1.1.0`, event types `INITIAL_REGISTRATION`, `CERTIFICATE_ISSUED`, `CERTIFICATE_REVOKED`; both schemas |
| Services recreated | api, web, anchor-worker on the new images; gateway adapter 0.2.0 healthy | running, 0 restarts |

### 3.2 Gates

| Gate | Command / evidence | Result |
|---|---|---|
| Chaincode unit tests | inside the `landregistry-chaincode:1.1.0` image build | **95/95** (11 suites) |
| Adapter unit tests | inside the `fabric-gateway-adapter:0.2.0` image build | **12/12** (3 suites) |
| M8 unit + DB suites with M7 regression | `test_m8_certificate_unit.py`, `db/test_m8_certificates.py`, `db/test_m7_anchoring.py`, `test_m7_anchoring_unit.py` | **101/101** |
| Migration `0010 → 0011` on a populated M7 database | `TestUpgradeFromM7::test_populated_m7_database_upgrades_preserving_anchors` (scratch DB) | pass; counts and registration anchors unchanged |
| Migration fresh → head, downgrade refused | `tests/db/test_migrations.py` and the M8 guard tests in the full suite | pass |
| Real-Fabric integration | `test_m8_fabric_certificates.py` (8) + `test_m7_fabric_ledger.py` (9) | **17/17** |
| Certificate scenarios | `fabric_scenarios.py m8` | `certificate-outage` **PASSED**, `certificate-restart` **PASSED** |
| M7 scenarios on 1.1.0 | `fabric_scenarios.py all` | `outage` **PASSED**, `restart` **PASSED** |
| Full API suite, first run | `pytest tests` with a live in-container API | 765: 752 passed, 11 skipped, **2 failed** (stale M6 assertions, §5) |
| Fixed M6 files | `db/test_m6_review_constraints.py`, `integration/test_m6_officer_workflow.py` | **73/73** |
| **Full API suite, clean re-run** | `pytest tests`, live in-container API | **765: 754 passed, 11 skipped, 0 failed**, exit 0. Skips: 1 documented audience case, 10 scenario phases (run by `fabric_scenarios.py`, above) |
| Targeted re-run after the last code change (PDF-check limiter, §5) | M8 unit + DB, authorisation matrix, real-Fabric M8 integration, live API | **156/156**, including the new downgrade-refusal and limiter tests |
| `ruff format --check .` / `ruff check .` (current tree, mounted) | after the last edit | exit 0 (121 files) / exit 0 |
| API image rebuilt; image/source parity | `up -d --build api`; `diff -rq` of `app`, `migrations`, `tests` | exit 0; identical (121 `.py`); api healthy, worker recreated |
| `ruff format --check .` (rebuilt image) | `docker compose --profile core exec -T api python -m ruff format --no-cache --check .` | exit 0 |
| `ruff check .` (rebuilt image) | `… python -m ruff check --no-cache .` | exit 0 |
| Live schema | `alembic heads` / `alembic current` | both `0011_m8_certificates (head)` |
| Keycloak reconcile ×2 | `keycloak-init` twice | exit 0 / 0 |
| Fabric status, ports, compose | `fabric_network.py status`; `ps`; `config --quiet` | exit 0; committed 1.1.0 seq 2; no Fabric host ports |
| Browser OIDC E2E | `web-auth-e2e.ps1` | **48/48**; transcript scrubbed (1 JWT-shaped string removed) |
| Officer + ledger + certificate E2E | `web-officer-e2e.ps1`, two consecutive runs | **82/82** both runs (M6/M7 checks plus section 2b: issue, CSRF refusal, replay, ISSUED tx, PDF download hash, public `VALID` with masked owner, PDF `MATCH`/`MISMATCH`, citizen list/PDF/link, other citizen 404, officer revoke refused, admin revoke → `REVOKED`, REVOKE anchored, history kept) |
| Stack health | `pnpm health` | **36/36** (Fabric `up`, optional; two new M8 checks) |
| Secret audit | `secret-audit.ps1` | **52/52** |
| Git-ignore audit | `git-ignore-audit.ps1` | **40/40** |
| Web typecheck / lint / build | `pnpm --filter @sl-dlrbvp/web …` | exit 0 / 0 / 0 |
| Mobile typecheck / lint / Jest | `pnpm --filter @sl-dlrbvp/mobile …` | exit 0 / 0 / **105/105** (10 suites) |
| Android / iOS Metro release bundles | `react-native bundle --dev false --reset-cache` | exit 0 / 0 (1,527,135 B / 1,520,920 B) |
| Working tree | `git status` | source, tests and docs only; no PDF, upload, `.env`, key or build output |

### 3.3 Certificate, ledger and public evidence

| Evidence | Value |
|---|---|
| Real-Fabric vertical slice (`test_vertical_slice_to_public_valid`) | certificate **`SLP-2026-7FCW-Z72D`**, Fabric tx **`52ca3741ed11c69cdd404835242cfc2ca1e9c218cd8411b9ccbbf439fd984ac9`**, block **57**, `pdfSha256` **`adf7ebd8b507fac26b4c3d8b532eb50dcba663b8d8c726f8a0cce1944e79a54a`** |
| Same test (scratch database, real SeaweedFS, real ledger) | issue → `PENDING_ANCHOR`; the private object is `application/pdf`, its HEAD metadata, the stored bytes and the DB row share one SHA-256, and the text carries the disclaimer; real `IssueCertificate` commit → `ISSUED` with tx ID and block; the ledger record holds exactly the specified fields and the same `pdfSha256`; qscc lookup `VALID` in the same block; public lookup by QR reference `VALID`, integrity `MATCH`, owner name masked; PDF check of the stored bytes `MATCH`, the same file with its last two bytes changed `MISMATCH` |
| QR content | `test_qr_decodes_to_exactly_the_verification_url` (unit): zxing-cpp decodes the rendered QR to exactly `PUBLIC_VERIFICATION_BASE_URL/verify/<publicId>`; the SVG carries no plain-text payload. Renderer smoke on the built image: 30,890-byte PDF, QR decoded to the URL |
| Template version | `pr1-certificate-v1`, snapshot schema `sl-dlrbvp/certificate-snapshot/v1`, ledger schema `sl-dlrbvp/certificate-anchor/v1` |
| M7 regression after the upgrade | **18 pre-upgrade registration anchors re-verified against the upgraded ledger: all `MATCH`**; M7 reads and listing unchanged; full M7 real-ledger suite 9/9 |
| Unknown outcome (real commit, reply discarded) | reconciled `FOUND_ON_LEDGER`; one ledger write, no second submit |
| Concurrent issuance (real ledger) | three simultaneous issue requests with different keys → one certificate created, one commit, `ISSUED` |
| Revocation (real ledger) | REVOKE record committed separately with only the specified fields and no reason text; issuance record byte-identical before and after; ledger history `ISSUANCE, REVOCATION`; public lookup by number `REVOKED`; original PDF retained and still hashes to the anchored value. Fail-closed `REVOKED` *before* the REVOKE commitment confirms is proven in the DB suite (`TestRevocation::test_revocation_flow`, test-double ledger) |
| Ledger privacy (`ListCertificates`) | each record has only the specified keys: identifiers, hashes, codes and timestamps; no name, contact, storage key or reason text |
| Certificate outage (`fabric_scenarios.py m8`, orderer + both peers stopped) | prepared certificate stays `PENDING_ANCHOR` (`TIMEOUT_NOT_SUBMITTED`, then `ENDORSEMENT_FAILURE` while peers rejoin, all retryable, `submitted=NO`); public result not `VALID`; registration untouched; after restart → ISSUED and `VALID` — **PASSED** |
| Certificate worker crash after a real commit | the next worker reconciles from the ledger; no second write — **PASSED** |
| M7 scenarios re-run on 1.1.0 (`fabric_scenarios.py all`) | outage **PASSED**, restart **PASSED** |
| Public unknown reference (health check, live API) | `200`, `INVALID`, no number/parcel/owner, disclaimer present |

### 3.4 No M9 side effects

`TestNoM9SideEffects::test_issuance_and_revocation_change_no_ownership` checks that issuing and
revoking leave `ownership_interests` (ids, person, `is_current`, shares, `closed_at`, source)
and `ownership_history` unchanged. No transfer table, transfer endpoint or `TRANSFER`
issuance context exists. The chaincode refuses a `TRANSFER` issuance context. `SUPERSEDED`
is modelled (schema, triggers, public mapping), but no M8 code path sets it.

## 4. Not verified

- **Native mobile.** `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`.
  - The citizen certificate section is bundled for both platforms and its client is unit
    tested.
  - No device has opened a certificate PDF or the verification page.
- **Accessibility.** The web pages use semantic headings, labelled form controls, text status
  labels (not colour alone) and focusable controls. No screen-reader or automated audit (for
  example axe) was run. Full WCAG validation needs manual testing with assistive technologies
  and expert review.
- **Production Fabric** (multi-orderer, CA/HSM, chaincode TLS) is out of PR1 scope.
- **Legal and evidential effect** of the certificate and its ledger record: **LEGAL VALIDATION
  REQUIRED.**
- **Distributed deployment.** Rate limits, the verification-log key and the download-link key
  are per process. Behind the web BFF, public traffic shares one client bucket (ADR-0016,
  Consequences). Not tested with more than one API instance.
- **Rendering.** The PDF layout was checked by text extraction (pypdf) and QR decoding, not by
  visual review on printed paper.

## 5. Findings

Defects found during M8, including in my own M8 work. All are fixed unless marked open.

- **Commitment field check (M8 code).** Canonical JSON sorts keys, so comparing the ledger
  input's field *order* with the declared field list always failed. It now compares field
  *sets*, in the service and in the test double. Found by the first DB run.
- **Chaincode test defect.** An all-digit UUID upper-cases to itself, so the "upper-case
  UUID is rejected" case could not fail. A hex UUID is now used. Found by the image build's
  test step.
- **Broken M7 test edit (mine).** Updating `test_m7_fabric_ledger.py` to contract 1.1.0
  de-indented an `assert` out of its method (F821/F841). Found by `ruff check` and fixed
  before any real-ledger run.
- **Ruff on M8 test files.**
  - `ruff format`: 7 files needed formatting.
  - `ruff check`: 14 findings (E501, I001, SIM117, S608), all in tests. Formatted, safe fixes
    applied, long SQL strings split. The S608 is a fixed tuple of table names, so it carries
    a commented `noqa`.
- **Stale M6 assertions.** Two M6 tests asserted that certificate tables and
  `/api/v1/certificates` do not exist (the same class of defect M7 found).
  - Updated to the M8 contract: registration alone creates no certificate, and transfer (M9)
    tables and endpoints still do not exist.
  - Found by the first full-suite run.
- **Missing migration test.** Nothing proved that `0011` refuses downgrade.
  `TestM8MigrationPolicy::test_m8_downgrade_is_refused` was added and passes.
- **Health check had no M8 coverage.** Two checks were added: a generic `INVALID` for an
  unknown public reference, and the public `/verify` page rendering. The check count is now
  36.
- **SECURITY.md overstated a mobile control (pre-M8 doc defect).** "Screenshot suppression
  on certificate and document screens" was listed under "Controls implemented in PR1", but
  no screen implements it. It is now marked **NOT IMPLEMENTED** (open; not added in M8).
- **Demo 0e username.** DEMO-GUIDE said `national.admin`; the provisioned user is
  `admin.national`.
- **Public PDF-check rate limiting (M8 code; fixed).** An upload refused before hashing
  (empty, too large, not a PDF; HTTP 422) was not rate-limited, because the limiter ran
  inside `check_pdf`, after the router's checks. The router now calls `limit_pdf_check`
  *before* reading the upload and passes `rate_limited_by_caller=True`, so each request is
  counted exactly once.
  - Test: `test_pdf_check_limit_counts_before_upload_read`.
  - Refused uploads are still not written to the verification log (by design; the log
    records verification results).
- **Open — limiter memory bound.** The in-process limiter clears its whole table at 50,000
  keys. That bounds memory, but a key flood resets every counter. Acceptable for a
  single-instance prototype (ADR-0016, Consequences); not acceptable for shared use.
- **Defence-in-depth paths that are unreachable through the API.**
  - `reason_code_invalid` is pre-empted by schema validation, which returns a 422.
  - `idempotency_key_reused` is practically unreachable.
  - Both service checks are kept.
- **Bearer token in a test transcript.** pytest assertion introspection printed one bearer
  token for a synthetic test user into a results file outside the repository. It was
  scrubbed. Tokens are short-lived and the user is synthetic; nothing was committed.

## 6. Follow-ups carried forward

- **Rotate `FABRIC_COUCHDB_PASSWORD`** before this environment is shared or promoted (carried
  from M7 §7; value not printed).
- Native mobile validation remains `ANDROID NATIVE FIELD VALIDATION PENDING` and
  `IOS DEVICE VALIDATION PENDING`.
- Screenshot suppression remains NOT IMPLEMENTED; accessibility has no manual validation.
- Shared/distributed rate limiting and managed keys before any multi-instance deployment.
- M9 must add the `TRANSFER` issuance context, set `SUPERSEDED` with a successor, and ship
  chaincode 1.2.0 (sequence 3). PR1-M9 has not been started.
