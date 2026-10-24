# PR1-M6 completion report — Officer Review, Survey Acceptance & Prototype Registration

**Status: PR1-M6 COMPLETE.** Approved for closure 2026-10-24.

| Dimension | Status |
|---|---|
| Implementation | **COMPLETE**, verified below |
| ADR-0014 (history in `application_events`, `audit_events`, registration boundaries) | **Accepted** |
| Android native field validation | **PENDING** — `ANDROID NATIVE FIELD VALIDATION PENDING` |
| iOS native validation | **PENDING** — `IOS DEVICE VALIDATION PENDING` |

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** A `REGISTERED` parcel is a synthetic
> prototype record under the label "SL-DLRBVP Prototype Registry Authority". It is
> `NOT_ANCHORED`: no Hyperledger Fabric transaction, hash, certificate, QR code or transfer
> exists in M6. Review states, interest types and the initial-ownership rule are prototype
> placeholders. **LEGAL VALIDATION REQUIRED.**

## Baseline commit

The verified M6 baseline commit SHA is **`d685531f5515bac4a32fb959ccb33fa65bfc833d`**
(`feat: complete PR1 M6 officer review and registration workflow`, on `main`, parent
`42355c7fc701f81f7e13b09f67868755747f80d1`). This completion record is committed
immediately after the baseline because a Git commit cannot contain its own SHA. It does
not begin PR1-M7.

## Delivered

Design and limitations: [`PR1-M6-WORKFLOW.md`](PR1-M6-WORKFLOW.md). Decision record:
[ADR-0014](../architecture/adr/ADR-0014-review-workflow-history-and-audit.md). Repository
history note: [`REPOSITORY-HISTORY.md`](../development/REPOSITORY-HISTORY.md).

- **Migration `0009_m6_officer_registration`** (forward-only): review states and matrix
  guard, frozen post-submission snapshot and documents, survey decision guard,
  `survey_reviews`, `registration_decisions`, registration provenance on `parcels`
  (`ledger_status = NOT_ANCHORED` only), decision link on `ownership_interests`,
  transition columns on the existing `application_events` with a deferred
  history-required trigger, and append-only `audit_events`.
- **API** (`routers → services → repositories`): review queue, application and survey
  review, start review, accept / request correction / reject survey, approve and reject
  registration, evidence download grants, parcel ownership. Server-side survey-assignment
  guard on `POST /api/v1/surveys`. Citizen responses gain `statusLabel`,
  `registeredParcelRef`, `decisionReason`.
- **Atomic registration:** application → survey row locks, parcel spatial advisory lock,
  re-validation and registration-time PostGIS conflict check, `REGISTERED` parcel copied
  in SQL from the accepted geometry, decision, one whole-share applicant interest,
  ownership history, transition and artefact events, notification and audit — one
  transaction.
- **Idempotency and concurrency:** expected versions on every decision; key + request
  SHA-256 stored on decision rows; replay / reuse / already-decided semantics.
- **Officer web portal** (Next.js, web only): `/officer/queue`, `/officer/applications/[id]`,
  `/officer/surveys/[id]`, `/officer/parcels/[id]`; same-origin form POST route handlers
  with CSRF check; server-rendered SVG boundary map with text legend; evidence download
  redirects. `/officer` keeps its server authorisation check.
- **Mobile (citizen):** review-state union, labels and the explicit `isCitizenEditable`
  allow-list; registered parcel reference shown with the prototype disclaimer.
- **Seed:** six synthetic review cases `APP-2026-996001..996006` reached through the
  guarded transitions (see `DATABASE.md`).
- **E2E:** new `infrastructure/scripts/web-officer-e2e.ps1`.

## Ordered stabilisation steps (as directed)

| Step | Result |
|---|---|
| 1. WIP state confirmed | HEAD `42355c7` on `main`, tree identical to `08dd5a5`; kept per decision; no history rewrite, no merge or cherry-pick of `origin/main`, backup branches untouched |
| 2. Ruff findings | S608 fixed with fully static queue SQL (bound sort keys, CASE ordering, allow-list), no suppression; two UP047 via PEP 695 generics; RUF005 via unpacking |
| 3. Migration validation | fresh → head, `0008` → `0009` and a populated M4/M5 dataset upgrade test, all on scratch databases (below) |
| 4. Live dev DB upgrade | performed only after step 3; record below |
| 5. Officer router | registered after the boundary tests passed |
| 6. Tests before UI | DB, unit and integration suites written and green before the portal |
| 7. Officer web UI | built in Next.js only; not duplicated into mobile |

## Live development database upgrade record (2026-10-24 UTC)

| Item | Value |
|---|---|
| Pre-upgrade revision | `0008_m5_photo_idempotency` |
| Backup | `pg_dump -Fc` inside the `postgis` container, copied to the results directory outside the repository: `sl_dlrbvp-pre-0009.dump`, 209,183 bytes, SHA-256 `9B1DA0D1A6C7A3A7C9CEF5213E3B2EB04DE2ADECCA8BEDA7B7E43CAABC49C3BE` |
| Pre-check | 0 rows would violate the new unique indexes |
| Upgrade | API image rebuilt; `db-migrate` exit 0; `alembic current` = `alembic heads` = `0009_m6_officer_registration (head)` |
| Seed | first run: M6 `applications+6`, `surveys+7`, `registered_parcels+1` (and the M4 draft `APP-2026-990001`, `applications+1`, which was absent before); second run: no changes |
| Existing data preserved | before: applications DRAFT 103 / READY 1 / SUBMITTED 16; surveys ASSIGNED 37 / IN_PROGRESS 38 / SUBMITTED_FOR_REVIEW 34; parcels PROVISIONAL 113. After: the same rows plus exactly the seeded cases (DRAFT 104, SUBMITTED 16, UNDER_REVIEW 2, SURVEY_CORRECTION_REQUESTED 1, SURVEY_ACCEPTED 2, REGISTERED 1; surveys +1 ASSIGNED, +1 SUBMITTED_FOR_REVIEW, ACCEPTED 3, REJECTED 1, CORRECTION_REQUESTED 1; parcels REGISTERED 1) |

Later test and e2e runs added further synthetic cases to this development database, as
designed.

## Verification evidence

API gates ran against the rebuilt image. An image/source parity check (`diff -rq` of
`app`, `migrations`, `tests`, `alembic.ini`, `pyproject.toml`) found **zero differences over
90 Python files**.

| Area | Check | Result |
|---|---|---|
| API format | `docker compose --profile core exec api python -m ruff format --check .` | exit 0; **90 files already formatted** |
| API lint | `docker compose --profile core exec api python -m ruff check .` | exit 0; all checks passed |
| Real-PostGIS DB suite + review rules | `pytest tests/db tests/test_review_rules.py` (scratch databases) | exit 0; **161 passed, 0 failed, 0 skipped** |
| Full API suite | `pytest` with live API, Keycloak, PostGIS, S3 | exit 0; **591 tests: 590 passed, 0 failed, 0 errors, 1 skipped** (the documented audience-mapper skip) |
| M6 officer workflow (integration) | `test_m6_officer_workflow.py` | **50 passed**: full registration, approval replay and second-key refusal, concurrent approvals → one registration, accept/reject race → one decision, stale versions and missing keys, correction lineage, survey rejection, registration rejection, registration-time conflict (duplicate, overlap, containment) and touching allowed (ran, not skipped), assignment guard (valid, already assigned, draft/locked, rejected, registered, stale version, unknown id, unauthorised), citizen edit lock across states, token required and role refusals for every M6 endpoint, district_admin read-only, guessed ids and drafts not reviewable, evidence grants |
| M6 database integrity | `test_m6_review_constraints.py` | **23 passed** (matrix guard, frozen snapshot/documents, decision guard, one accepted survey, registration links, `NOT_ANCHORED` only, provenance immutability, history-required trigger, downgrade refused) |
| M6 upgrade | `test_m6_upgrade.py` | **1 passed** (populated M4/M5 data upgraded to `0009` and still guarded) |
| M6 seed | `test_m6_seed.py` | **6 passed** (every state reached, history present, atomic registered case, F overlaps E, no claimed validation, idempotent) |
| Migrations | `test_migrations.py` | **26 passed** (clean upgrade to head, round trip, downgrade refusal, deterministic offline SQL) |
| Live schema | `alembic heads` / `alembic current` | both `0009_m6_officer_registration (head)` |
| Health | `pnpm health` | exit 0; **34/34**; schema `0009`, real token verified, Fabric skipped before M7 |
| Keycloak reconciliation | `keycloak-init` twice | both exit 0, `changes applied: 0`, real tokens verified for all 7 synthetic users |
| Browser OIDC E2E | `web-auth-e2e.ps1` | exit 0; **48/48**; transcript scrubbed (0 JWT-shaped strings kept) |
| Officer portal E2E | `web-officer-e2e.ps1`, two consecutive runs | both exit 0; **39/39** each |
| Web | typecheck, lint, production build | all exit 0 |
| Mobile static checks | TypeScript and ESLint | both exit 0 |
| Mobile unit tests | Jest `--ci` | **75 passed in 9 suites** (was 74; +1 edit allow-list test) |
| Mobile bundles | Metro release bundle Android and iOS, `--reset-cache` | both exit 0; the known `ReactNativeFeatureFlags` exports-resolution warning only |
| Secret audit | `secret-audit.ps1` | exit 0; **30/30** |
| Git ignore audit | `git-ignore-audit.ps1` | exit 0; **37/37** |

## Not verified

- **Android native / iOS device:** no Gradle or Xcode build, emulator, simulator or device
  run (no Android SDK, no macOS host). The M6 mobile change is shared TypeScript only.
  **ANDROID NATIVE FIELD VALIDATION PENDING**, **IOS DEVICE VALIDATION PENDING**. The M5
  carry-forward pre-pilot Android validation list still applies.
- **Visual and assistive-technology review of the portal:** pages were exercised by HTTP
  e2e and server rendering only, not in a real browser with a screen reader. Full WCAG
  validation needs manual testing with assistive technologies and an expert review.
- **Out-of-zone at registration time:** no integration case exists, because an
  out-of-zone boundary cannot pass survey validation to be accepted in the first place.
  The registration path re-runs the same validation (zone step included), and the
  database zone guard on `parcels` is tested in the M3 constraint suite
  (`test_out_of_zone_parcel_is_refused_by_the_database`).
- **Seeded-document download:** the seed stores document metadata only, so the 503
  `evidence_unavailable` path is the expected result there; real-object downloads are
  covered by the integration suite on API-created cases.
- **Legal, institutional and production validation:** none. The workflow is a prototype.

## Known limitations

Listed in full in `PR1-M6-WORKFLOW.md`: district scope not enforced; single-applicant
initial ownership; open surveys left as-is on registration rejection; surveyor chosen by
Keycloak subject; seeded validation reports `NOT_EVALUATED` and no audit rows for seeded
decisions; `audit_events` covers the officer surface only (M2–M5 denials remain log
events); process-local web session store unchanged.

## Findings resolved during M6

- **Repository incident:** external branch rename, WIP commits and an `ours` merge of an
  unrelated history (`42355c7`) were found mid-milestone. Work stopped, a verified rescue
  copy was taken, the owner decided to keep `42355c7`, and M6 resumed. Recorded in
  `REPOSITORY-HISTORY.md`.
- **Duplicate history structure:** the first draft of `0009` added an
  `application_status_history` table duplicating `application_events`; replaced by
  extending `application_events` (spec §11). Duplicate transition events in the services
  were removed at the same time.
- **Ruff S608 / UP047 / RUF005** in the M6 code, fixed without suppression.
- **History-required test** asserted the constraint name inside the message; the trigger
  was correct, and the test now asserts the reported constraint name.
- **Seed honesty:** seeded review reports state `NOT_EVALUATED` rather than imitating a
  validation result.
- **Officer e2e parser defects (test-only):** the form regex assumed `method` before
  `action` (React renders `action` first), and the share check missed React's text-node
  markers in `1/1`. The pages were correct; the regex was fixed, and the share now renders
  as one text node, which also reads more cleanly.

## Next action

PR1-M7 (Hyperledger Fabric anchoring) starts only after explicit approval.
