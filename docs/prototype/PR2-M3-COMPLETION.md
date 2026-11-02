# PR2-M3 — Survey QA & Advanced GIS: completion report (increments 1 and 2)

**Status:** **PR2-M3 — CLOSED by the project owner on 2026-11-02** for the prototype
development sequence (§C13). The paragraph below is the status as recorded before that
closure.

**Status before closure:** **PR2-M3 NOT COMPLETE.** Increment 1 (survey technical QA gate and
registered-parcel status protection, Part A below) was committed and pushed by the
operator as `14e4ebd` ("PR2 M3"). Increment 2 (legacy QA route, parcel-only resurvey
cases, field evidence, parcel status history, GIS QA workspace, boundary-correction
proposals, web QA pages; Part B) is committed as `e3e9d83`, with the operator's SHA-record
commit `cce3d2b`. Mobile QA feedback (ADR-0022 C-7; Part C) was implemented in shared
React Native code on 2026-10-31; the operator committed and pushed that first version as
`c4f733a` ("New"). The owner's follow-up replacing text-prefix identification with a
structured, database-derived `qaFeedback` field (§C10, §C11) passed the full API unit +
DB suite and a full API integration run in an isolated Docker stack (§C11a), and was
committed on 2026-11-02 in a separate C-7 follow-up implementation commit; that commit,
the separate cleanup commit of the stray root file and the SHA record are listed in
§C12. ADR-0022 L-9 was accepted by the owner on 2026-10-31. Still outstanding: the
owner's acceptance of L-1 … L-8, the ADR-0029 increment-2 audit slice and the scope
narrowings, and the owner's formal closure of PR2-M3. Native mobile validation stays
PENDING.

Part A (§1–§10) is the increment-1 report as recorded before `14e4ebd`; where it says
"not built" or "uncommitted", Part B supersedes it. Part B says "uncommitted" and "C-7
not built" as recorded before `e3e9d83`; Part C supersedes the C-7 parts. The Part C,
C10 and C11 headings say "uncommitted" as recorded before the C-7 commits (§C12).

> PROTOTYPE on synthetic data. Not a legally binding land title. Who may QA or certify a
> survey, the QA tolerances and minimums, the legal effect of survey acceptance and of a
> parcel state: **LEGAL VALIDATION REQUIRED**.

Evidence files are outside Git in `C:\sl-dlrbvp-m5-results\` (`pr2m3-*`, `m3f-*`).

## 1. Baseline

| Item | Value |
|---|---|
| Authorization | Owner authorized PR2-M3 implementation on 2026-10-28 from the planning commit |
| Starting commit | `8ebbb41714ca7bae882b3af0fd236614d3b0665d` (`docs: finalize PR2-M3 planning decisions`), parent `f23998e`; branch `main`; `origin/main` = `604aed51ff1157004839ff7d849358c9d97a8965` (local is 2 ahead, not pushed) |
| Working tree at start | Clean, nothing staged, no stash; `.env` untracked |
| Migration before | `0014_pr2m2_land_rights` |
| Migration after | `0015_pr2m3_survey_qa` (20 chars, within `varchar(32)`) |
| ADR gate | ADR-0022 Accepted, Option A (C-1 … C-8). No new ADR. See §8 for the audit resource type |

## 2. Readiness assessment

**Milestone-level blockers:** none. The owner decision package (ADR-0022 C-1 … C-8,
OI-1 … OI-9) is sufficient to start PR2-M3.

**Feature-level blockers:**

| Feature | Status | Reason |
|---|---|---|
| Survey QA gate (C-4, AC2-09, AC2-10, AC2-29) | Built (increment 1) | Not blocked |
| Registered-parcel status protection (C-5, AC2-41) | Built (increment 1) | Not blocked |
| Legacy marker `PR1_PRE_QA` (OI-4, OI-5) | Built: additive marker table, cut-over row | Not blocked |
| QA of an ACCEPTED survey that fails L-1..L-4 | **Not built** | Needs a route to QA an already ACCEPTED survey; not designed in the package. The dev database has none (§5) |
| Boundary-correction proposals (AC2-12 proposal part) | Not started | **Creation from a parcel-only RESURVEY is blocked by OI-9** (no RESURVEY assignment path exists for a registered parcel without an application) |
| Applying a boundary correction | Out of M3 | Needs PR2-M4 maker-checker and PR2-M10 `BOUNDARY_VERSIONED` (C-2, C-3) |
| DISPUTED overlay | Out of M3 | PR2-M5; never synthetic (C-6) |
| RESTRICTED overlay, GIS workspace, export (AC2-11) | Not started | Not blocked |
| Field-evidence tables, `parcel_status_history` | Not started | Not blocked |
| Web QA pages | Not started | Not blocked |
| Mobile QA feedback (C-7, AC2-40) | Not started | Code not blocked; native validation blocked by the missing Android toolchain (D-10 is preparation only) |

## 3. What increment 1 built

**Schema (`0015_pr2m3_survey_qa`):** tables `survey_qa_gate_cutovers`,
`survey_qa_reviews`, `survey_legacy_qa_classifications`; survey states `QA_IN_REVIEW`,
`QA_RETURNED`, `QA_APPROVED`; rewritten survey guard (ACCEPTED only from `QA_APPROVED`
with an APPROVED QA review of the current capture version; `QA_RETURNED` final); QA
review insert guard (SoD-2 at SQLSTATE 42501, current version, geometry SHA-256);
evidence frozen in QA states; `registration_decisions_qa_basis` trigger; parcel guard
refusing any status change away from REGISTERED; audit resource type `SURVEY_QA`. No
existing row is updated or deleted. Detail: `DATABASE.md` §PR2-M3.

**API:** `/api/v1/survey-qa` queue, detail, start, approve (optionally certified), return
(`API.md` §PR2-M3). Registry acceptance and registration now require a QA basis
(`survey_qa_required`). Server-side QA checks reuse PostGIS validation.

**Permissions:** `survey:qa_review`, `survey:qa_return`, `survey:certify` as surveyor
grants; the loader applies a surveyor membership's grants within the ceiling and scope.
Seeded holders `surveyor.wau`, `surveyor.war`; `musa.surveyor` (the PR1 capturer) holds
none.

**Operations:** `python -m app.ops.survey_qa_report` (read-only migration report);
`integrity_check` gains 7 QA invariants (44 → 51).

**Web:** badge tones for the QA states only. The officer portal offers ACCEPT only after
QA approval because it follows the server's `allowedActions`. No QA pages.

**Mobile:** no change.

**Tests changed to include the QA step (AC2-29), without removing assertions:** the M6
DB helpers and integration flow, the M6 officer workflow test, the M10 release vertical
(new step `13a`, plus an own-QA refusal), and the M10 overlap test (QA approval now
refused with `qa_checks_failed`, officer accept refused with `review_state_invalid`).
`infrastructure/scripts/web-officer-e2e.ps1` performs the QA as API setup and asserts that
the portal withholds ACCEPT before QA. Downgrade tests of earlier migrations kept their
assertions; the 0014 refusal test now upgrades to `0014` explicitly, like the 0013 test.

## 4. Acceptance criteria

| AC | Evidence | Result |
|---|---|---|
| AC2-09 QA gate | DB `TestQaGate` (no ACCEPTED without QA; no jump from QA_IN_REVIEW; matching review required), `TestLegacyMarker` (L-1, L-2, L-3, L-4 each failing on its own; append-only), `TestUpgrade` (seeded 0014 → 0015 marks every eligible acceptance, adds no QA row, leaves rows identical); integration `TestHappyPath` (API refusal before QA); `survey_qa_report` on the live DB | Met for increment 1, except the QA route for ACCEPTED surveys failing L-1..L-4 (none exist on the dev database) |
| AC2-10 SoD-2 | Unit `test_sod_refusals`; DB `test_assigned_surveyor_cannot_qa_their_own_survey` (42501); integration `test_assigned_surveyor_cannot_qa_their_own_survey` (403 `qa_forbidden`, audited DENIED) | Met |
| AC2-29 PR1 regression + QA step | Full unit/DB and integration suites green; M10 vertical 36 steps + `13a` by `surveyor.wau`; officer e2e | Met |
| AC2-30 anchors verify | Ledger scan before and after migration: registrations MATCH=138, certificates MATCH=49 REVOKED=24 SUPERSEDED=40, transfers MATCH=40, 0 failing; after the verification rounds: 0 failing | Met |
| AC2-31 migration upgrade | DB `TestUpgrade` (seeded 0014 copy) and live upgrade with fingerprints (§5); downgrade refused | Met for 0015 |
| AC2-41 registered parcels | Live upgrade: `parcels` and `parcel_geometry_versions` fingerprints identical, 138 REGISTERED before and after; DB `test_registered_parcel_cannot_change_status` (RETIRED, SUPERSEDED, PROVISIONAL refused; one geometry version); integration `test_qa_activity_changes_no_registered_parcel` | Met for increment 1 |
| AC2-11, AC2-12, AC2-21 (M3 part), AC2-40 (M3 part) | — | Not started (§7) |

## 5. Live development-database upgrade (2026-10-29)

Procedure (`pr2m3-deploy.ps1`): backup `pg_dump -Fc` with writers quiesced
(`pr2m3-backup\sl_dlrbvp-pre-pr2m3-20261029T141255Z.dump`, 2,118,324 bytes), stop api,
anchor-worker and web, evidence/integrity/ledger scan before, rebuild, migrate, the same
checks after, restart, identity seed twice.

| Check | Before (0014) | After (0015) |
|---|---|---|
| 31 tables fingerprinted (PR1 tables, surveys, survey points/photos/reviews, PR2-M1 membership tables, `land_rights`, `land_right_events`, `landholding_groups`) | — | 31/31 identical after migration; after the identity seed 30/31 (`membership_permission_grants` 46 → 52 rows: the 3 QA grants for each of 2 QA surveyors) |
| Survey states | ACCEPTED 235, ASSIGNED 87, CORRECTION_REQUESTED 15, IN_PROGRESS 65, REJECTED 19, SUBMITTED_FOR_REVIEW 112 | identical |
| Parcels | PROVISIONAL 263, REGISTERED 138 | identical |
| QA rows | — | cut-over 1, QA reviews 0, `PR1_PRE_QA` 235 |
| QA report | — | 235 ACCEPTED: 0 QA-approved, 235 `PR1_PRE_QA`, 0 failing L-1..L-4; 112 SUBMITTED_FOR_REVIEW need QA; 7/7 invariants |
| Integrity check | 44/44 | 51/51 |
| Ledger scan | 0 failing | 0 failing |
| Audit events | 6,849 | 6,849 after migration; 6,855 after the identity seed |

The first QA-report step of the deploy script failed on a harness argument error
(`--json` without a path); it was re-run on the live stack and passed (7/7).

## 6. Verification evidence

All gates are exit codes and counts from captured files.

| Gate | Result | File |
|---|---|---|
| `ruff format --check` / `ruff check` (one-off container on the final tree) | exit 0 / exit 0 (177 files); the preceding `ruff format` reformatted only the edited DB test file | `m3f-a5-ruff.out`, `m3f-a5-fix.out` |
| Unit + DB (scratch databases) | exit 0: 571 tests, 0 failed, 0 skipped; `tests.db.test_pr2m3_survey_qa` 23/23, `tests.test_pr2m3_unit` 20/20 | `m3f-a5-unitdb.*`, `m3f-a5-permodule.txt` |
| Integration (live stack, real Keycloak/PostGIS/S3/Fabric) | exit 0: 572 tests, 0 failed, 19 skipped (the expected 18 phase-only Fabric outage scenarios and 1 wrong-audience test); `test_pr2m3_survey_qa` 12/12, `test_m10_release_vertical` 7/7, `test_m6_officer_workflow` 50/50 | `pr2m3-int-v2.*`, `pr2m3-vv2-int-permodule.txt` |
| Web typecheck / lint / build / image | exit 0 each | `pr2m3-vv2-web-*.out` |
| Web release checks | 66/66 | `pr2m3-vv2-webchecks.out` |
| Portal access checks | 312/312 | `pr2m3-vv2-m1-access.out` |
| Web auth e2e | 48/48 | `pr2m3-vv2-auth-e2e.out` |
| Web officer e2e | 104/104 (re-run on the v2 stack), including "accept form is withheld until technical QA approves the survey" | `pr2m3-rerun-a4-officer-e2e.out` |
| Health (with Fabric) | 48/48 | `pr2m3-vv2-health.out` |
| Integrity / reconcile / ledger scan / QA report | 51/51 / 14/14 / 0 failing / 7/7 | `pr2m3-vv2-*.out` |
| Secret audit / git-ignore audit | 53/53 / 41/41 | `pr2m3-vv2-secret-audit.out`, `pr2m3-vv2-git-ignore-audit.out` |

**Defects found and fixed during verification:**

1. Downgrade tests of 0008–0014 failed because the 0015 refusal message did not follow
   the "intentionally refuses downgrade" convention; the message was aligned, and the 0014
   test now targets 0014 (it was pinned to `head`).
2. Two unit-test helpers used non-existent enum members (`TOUCHES`, `OVERLAPS`).
3. A QA refusal (for example SoD-2 on start) was audited without a district, so district-
   or jurisdiction-scoped auditors could not see it. Refusals now carry the survey's
   district (`_district_after_refusal`).
4. AC2-09 asks for each legacy criterion failing on its own; tests for L-2 and L-3 were
   added (L-3 is impossible while the `survey_reviews_accepted_geometry` CHECK holds, so
   the test drops that CHECK inside its rolled-back transaction). The first version of
   the L-3 test dropped the CHECK before building its case and failed on a deferred
   workflow-history check (run a4); it now drops it after the case exists (run a5).

The integration suite (v2) ran on an API image that already contained fix 3. The L-2 and
L-3 tests were added afterwards; they touch only `tests/db/test_pr2m3_survey_qa.py`,
which run a5 covers.

**Not caused by the code:** the first officer-e2e run of round v2 stalled for about 84
minutes (host suspension) and then failed with 401 on expired cached tokens; the same
script passed 104/104 in round v1 and was re-run (row above).

## 7. Not built yet in PR2-M3

Field-evidence tables; `parcel_status_history`; GIS workspace with layers, RESTRICTED
overlay (DISPUTED unavailable until M5), neighbours, overlaps, boundary history and
audited export; boundary-correction proposals (blocked by OI-9 for parcel-only
RESURVEY); web QA queue and detail pages; mobile QA feedback; QA route for ACCEPTED
surveys failing L-1..L-4. Mobile native validation: `ANDROID NATIVE FIELD VALIDATION
PENDING`, `IOS DEVICE VALIDATION PENDING` (no mobile change in increment 1).

## 8. Decisions needed from the owner

1. The `SURVEY_QA` audit resource type (and actions `SURVEY_QA_*`) extend the audit
   trail beyond the accepted PR2-M1 and PR2-M2 slices of ADR-0029. Accept it as the
   PR2-M3 audit slice, or name another home.
2. Design for QA of an already ACCEPTED survey that fails L-1..L-4 (none on the dev
   database today).
3. OI-9: the parcel-only RESURVEY path, before boundary-correction proposals can be
   created.

## 9. Changed files (uncommitted)

New (10): `apps/api/migrations/versions/0015_pr2m3_survey_qa.py`,
`apps/api/app/api/v1/routers/survey_qa.py`, `apps/api/app/services/survey_qa.py`,
`apps/api/app/repositories/survey_qa.py`, `apps/api/app/schemas/survey_qa.py`,
`apps/api/app/ops/survey_qa_report.py`, `apps/api/tests/test_pr2m3_unit.py`,
`apps/api/tests/db/test_pr2m3_survey_qa.py`,
`apps/api/tests/integration/test_pr2m3_survey_qa.py`, this report.

Modified (31): API `main.py`, `api/v1/routers/officer.py`, `authz/guards.py`,
`authz/loader.py`, `db/identity_fixtures.py`, `db/schema.py`, `db/seed.py`,
`ops/integrity_check.py`, `repositories/review.py`, `schemas/review.py`,
`services/authorization.py`, `services/review.py`; tests `db/m6_helpers.py`,
`db/test_m6_review_constraints.py`, `db/test_pr2m2_land_rights.py`,
`integration/m6_flow.py`, `integration/test_m10_release_vertical.py`,
`integration/test_m6_officer_workflow.py`; web `components/officer/ui.tsx`;
`infrastructure/scripts/web-officer-e2e.ps1`; docs `AGENTS.md`, `README.md`,
`docs/api/API.md`, `docs/architecture/ARCHITECTURE.md`, `docs/architecture/adr/README.md`,
`docs/database/DATABASE.md`, `docs/prototype/DEMO-GUIDE.md`,
`docs/prototype/PR2-LIMITATIONS.md`, `docs/prototype/PR2-ROLE-PERMISSION-MATRIX.md`,
`docs/prototype/PR2-SCOPE.md`, `docs/security/SECURITY.md`.

## 10. Proposed checkpoint

One local implementation commit for increment 1 after the owner's review (proposed
subject `api: add PR2-M3 survey QA gate and registered-parcel status guard`), staged by
explicit file name from §9, with the secret and git-ignore audits run on the staged
state. No push. Later increments continue from that commit, each with its own report
section and review.

---

# Part B — Increment 2 (implemented 2026-10-29 … 2026-10-31, uncommitted)

## B1. Baseline

| Item | Value |
|---|---|
| Authorization | Owner's PR2-M3 master execution instruction (increments A–G), no commit or push authorized |
| Starting commit | `14e4ebdef06a5b3147aaa9c36e76aade5b770daa` ("PR2 M3", author mokamara192), parent `8ebbb41`; HEAD = `origin/main`; the commit's 41 files equal the reviewed increment-1 set |
| Working tree at start | Clean, nothing staged, no stash; `.env` untracked |
| Migration | `0015_pr2m3_survey_qa` → `0016_pr2m3_resurvey_boundary` (28 chars, within `varchar(32)`) |
| ADR gate | ADR-0022 Accepted (Option A); additive implementation decision log L-1 … L-8 (OI-9 resolution, legacy QA, proposal states, storage reuse) and the ADR-0029 PR2-M3 audit slice are recorded and **await the owner's acceptance**. No accepted ADR text was rewritten |

## B2. Increments A–G

| Increment | Status | What was built |
|---|---|---|
| A. QA hardening | Done | `parcel_geometry_versions` accepts rows only from the parcel trigger (42501); QA detail shows field evidence, case reference and legacy state; QA integrity checks widened; `survey_qa_report` counts legacy approvals |
| B. Legacy QA exception route | Done | `survey_legacy_qa_reviews` (append-only, failed criteria computed by the database, bound to the current capture version, SoD-2 at 42501); `GET /survey-qa/legacy-exceptions`, `POST /survey-qa/surveys/{id}/legacy-review`; registration accepts an APPROVED legacy review; nothing backdated, no survey or `survey_reviews` row changed |
| C. OI-9 resurvey cases | Done | `resurvey_cases`, `resurvey_case_surveys`, `resurvey_case_events`; `survey_reviews.resurvey_case_id` + `survey_reviews_one_parent` (exactly one parent: application or case) + parent guard; no application fabricated; a case survey is never a registration basis; `/api/v1/resurvey-cases` routes |
| D. Field evidence + GIS workspace | Done | `field_evidence_records` (survey / case / proposal parent, role not name, optional point, private PDF/JPEG/PNG in `SURVEY_PHOTOS` under `field_evidence/`, SHA-256 + ETag verified, supersede only, audited download); `/parcels/{id}/gis-workspace`, `/status-history`, `/gis-export` (grant-only, audited; restriction flag only for `restriction:view`, "not enforced"; dispute unavailable until PR2-M5) |
| E. Parcel status history | Done | `parcel_status_history` append-only; trigger `parcels_80_record_status`; back-fill one `BACKFILL_0016` row per parcel |
| F. Boundary-correction proposals | Done | `boundary_correction_proposals` + events; geometry copied and hashed by the database from the registry-accepted, QA-approved resurvey; pinned current version and hash; states REQUESTED / UNDER_REVIEW / REJECTED / WITHDRAWN only; reviewer ≠ requester ≠ resurvey surveyor (service + 42501); no apply path anywhere |
| G. Web QA and cadastral pages | Done | `/survey-qa`, `/survey-qa/surveys/[id]` (+ actions), `/officer/resurvey-cases` (+ create, `[id]`, actions), `/officer/boundary-proposals` (+ `[id]`, actions), `/officer/parcels/[id]/gis` (+ export), `/officer/field-evidence/[id]`; nav group "Cadastral quality"; `web-officer-e2e.ps1` now performs QA through the portal forms as `surveyor.wau` |
| C-7 mobile QA feedback | **Not built** | See §B9 |

## B3. Database changes

Detail: `DATABASE.md` §PR2-M3 increment 2. No existing row is updated or deleted; one
nullable column added (`survey_reviews.resurvey_case_id`); `application_id` relaxed
under the one-parent CHECK; 8 new tables; trigger functions
`sl_registration_decisions_qa_basis` replaced and `sl_parcel_geometry_versions_writer`
added; audit resource types `RESURVEY_CASE`, `BOUNDARY_CORRECTION`, `FIELD_EVIDENCE`.
Integrity checks 51 → 64 (`M3_RESURVEY_CHECKS`, 13). Downgrade refused.

## B4. API and UI

API: `API.md` §PR2-M3 increment 2. New capabilities `correction:request` (land_officer,
district_admin baseline), `correction:review` (land_officer baseline), `gis:export`
(grant-only; seeded for `registrar.wau`). No `correction:approve`, no apply route.
UI: `ARCHITECTURE.md` §13. Real-browser screenshots (headless Edge, 1440 px and 600 px)
of every new page and of outcome, error and refusal states are in
`C:\sl-dlrbvp-m5-results\pr2m3-shots\` (`s1-*` before, `s2-*` and `s3-*` after the
layout fixes in §B7).

## B5. Live development-database upgrade (2026-10-29, `pr2m3b-deploy.ps1`)

| Check | Before (0015) | After (0016) |
|---|---|---|
| Backup | `pr2m3b-backup\sl_dlrbvp-pre-0016-20261029T233102Z.dump`, 2,527,516 bytes, writers quiesced | — |
| 34 tables fingerprinted (PR1 tables, surveys/points/photos/reviews, PR2-M1 membership tables, rights register, QA tables; `survey_reviews` without the new column) | — | 34/34 identical after migration; 33/34 after the identity seed (`membership_permission_grants` 54 → 55: the `gis:export` grant for `registrar.wau`) |
| Survey states | ACCEPTED 280, ASSIGNED 95, CORRECTION_REQUESTED 17, IN_PROGRESS 69, QA_APPROVED 10, QA_IN_REVIEW 2, QA_RETURNED 2, REJECTED 21, SUBMITTED_FOR_REVIEW 122 | identical |
| Parcels | PROVISIONAL 289, REGISTERED 167 | identical |
| Status history | — | 456 back-fill rows, 456 matching the current status, 0 other rows |
| New tables | — | all 0 rows |
| QA report | — | 280 ACCEPTED: 45 QA-approved, 235 `PR1_PRE_QA`, 0 failing L-1..L-4 (0 legacy-approved); 7/7 |
| Integrity check | 51/51 | 64/64 |
| Ledger scan | 0 failing | 0 failing (registrations MATCH 167; certificates MATCH 59, REVOKED 29, SUPERSEDED 48; transfers MATCH 48) |
| Audit events | 8,621 | 8,621 after migration; 8,622 after the identity seed |

## B6. Test evidence

All counts come from JUnit XML (`.m7-results/pr2m1-permodule.py`) and captured exit codes.

**New tests (increment 2):**

| Suite | Result |
|---|---|
| `tests/test_pr2m3b_unit.py` (catalogue, proposal / case / legacy hints, evidence staleness and input validation, labels, common helpers) | 23/23 |
| `tests/db/test_pr2m3_resurvey.py` (legacy guard L-1..L-4 single and combined, SoD 42501, refusals, append-only, legacy registration basis; parent XOR; case and link guards, successor link, close rules, never registers; proposal sources, copied geometry, pinned version, no applied state, immutability, reviewer separation, events, close blocked; direct `parcels.geometry` update and direct `parcel_geometry_versions` insert refused; status history; evidence freezing, supersede-only, parent and file shape; seeded 0015 → 0016 upgrade; downgrade refused; invariants) | 27/27 |
| `tests/integration/test_pr2m3_resurvey.py` (full lifecycle through the real API; requester withdrawal; WAR / citizen / surveyor / public refusals; export grant; capturer refusal and reason rules; legacy route refusal) | 6/6 |
| `infrastructure/scripts/web-officer-e2e.ps1` §2a (QA through portal forms, CSRF, replay, capturer refused) | part of 119/119 |
| `web_m1_access_checks.py` (3 new pages × 10 users, `surveyor.wau`, cadastral bypass section) | part of 441/441 |
| `web_release_checks.py` (a11y of 8 new page kinds) | part of 73/73 |

**Full suites on the final increment-2 code (round b2 / b1):**

| Gate | Result | File |
|---|---|---|
| `ruff format --check` / `ruff check` | exit 0 / exit 0 (196 files) | `m3f-b2-ruff.out`, `pr2m3-vb1-ruff-*.out` |
| Unit + DB (scratch DBs) | exit 0: 621 tests, 0 failed, 0 skipped (571 previous + 50 new) | `m3f-b2-permodule.txt` |
| Integration (live stack: Keycloak, PostGIS, S3, Fabric) | exit 0: 578 tests, 0 failed, 19 skipped (the expected 18 phase-only Fabric outage scenarios + 1 wrong-audience test); previous 572 + 6 new | `pr2m3-vb1-int-permodule.txt` |
| Web typecheck / lint / build / image | exit 0 each | `pr2m3-vb1-web-*.out` |
| Web release checks | 73/73 (was 66) | `pr2m3-vb1-webchecks.out` |
| Portal access checks | 441/441 (was 312) | `pr2m3-vb1-m1-access.out` |
| Web auth e2e | 48/48 | `pr2m3-vb1-auth-e2e.out` |
| Web officer e2e | 119/119 (was 104) | `pr2m3-vb1-officer-e2e.out` |
| Health (with Fabric) | 48/48 | `pr2m3-vb1-health.out` |
| Integrity / reconcile / ledger / QA report | 64/64 / 14/14 / 0 failing / 7/7 | `pr2m3-vb1-*.out` |
| Secret audit / git-ignore audit | 53/53 / 41/41 | `pr2m3-vb1-*-audit.out` |

The web layout fixes of §B7 were re-gated afterwards on the rebuilt web image
(`m3wi-s2.log`, `m3wi-s3.log`: typecheck, lint, build, image exit 0; release checks 73/73,
access checks 441/441, officer e2e 119/119; 16 pages screenshotted at 1440 and 600 px).
The API image was not changed by those fixes.

## B7. Defects found and fixed during increment 2

1. Ruff S608 on three count queries and SIM102 in `resurvey.allowed_actions`.
2. The increment-1 DB tests pinned the head revision literal and fingerprinted
   `survey_reviews` with its full row text; they now expect `0016` and exclude the new
   nullable column.
3. Test-harness defects: a DB test re-enabled `SET CONSTRAINTS ALL IMMEDIATE` before a
   deferred workflow-history check; a direct `parcel_geometry_versions` insert named a
   non-existent column; the audit invariant was asserted as zero on rows written straight
   to SQL (it now must flag exactly those rows); an integration helper read the case as
   the surveyor.
4. Web: two `exactOptionalPropertyTypes` errors; screenshots showed full 64-hex hashes and
   subject ids overflowing the GIS and history tables at 1440 px and a crowded QA queue
   at 600 px. Hashes and subjects are shortened (full value on hover) and the QA queue
   uses four columns; "Parcel resurvey" was a wrong label for parcel VERIFICATION
   surveys ("Parcel survey" now).

## B8. Security invariants (increment 2)

`SECURITY.md` §PR2-M3 increment 2. Proven: no route, state or capability applies a
proposal; registered parcel status, geometry, hash and version count unchanged after
case, acceptance, proposal, review and rejection (integration and DB); direct DB writes to
`parcels.geometry` (55000) and `parcel_geometry_versions` (42501) refused; requester and
resurvey surveyor cannot review (service 403, DB 42501); capturer cannot QA or legacy-QA;
WAR officer refused WAU case, proposal and workspace (403 `outside_jurisdiction`, lists
filtered); citizens, surveyors, no-role users refused (403), public 401; export only with
`gis:export`, no owner or contact data; evidence files validated by magic bytes, stored
privately, downloaded only through audited short-lived URLs.

## B9. Limitations and not done

- **Mobile QA feedback (C-7) is not built**, so PR2-M3 is not complete. The surveyor app
  shows no QA return reason or resurvey context, and parcel-only RESURVEY assignments
  were captured through the API in tests, not through the app.
  `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` (no Android
  SDK or macOS on this machine).
- Proposals are never applied (PR2-M4 maker-checker, PR2-M10 `BOUNDARY_VERSIONED`); no
  "return" state (note + withdraw).
- Scope narrowings recorded in `PR2-SCOPE.md` §6 (2026-10-29 row) and
  `PR2-LIMITATIONS.md` §5a: per-parcel GIS workspace only, no citizen correction route,
  no separate `gis:map_view`, `gis:export` not grantable to national_admin.
- Everything legal (authority, evidential weight, effect of a proposal or parcel state):
  **LEGAL VALIDATION REQUIRED**.

## B10. Decisions needed from the owner

1. Accept ADR-0022 implementation log L-1 … L-8 (in particular L-1, the OI-9 resolution)
   and the ADR-0029 PR2-M3 increment-2 audit slice.
2. Accept the scope narrowings in `PR2-SCOPE.md` §6 (2026-10-29).
3. Mobile QA feedback (C-7): build the shared React Native screens now (unverifiable on a
   device here), or defer, which leaves PR2-M3 incomplete.
4. Authorize a commit of increment 2.

## B11. Changed files (uncommitted, relative to `14e4ebd`)

New (API 19): migration `0016_pr2m3_resurvey_boundary.py`; routers `boundary_corrections.py`,
`field_evidence.py`, `gis_workspace.py`, `m3_views.py`, `resurvey.py`; repositories
`boundary.py`, `field_evidence.py`, `gis_workspace.py`, `resurvey.py`; schema `m3.py`;
services `boundary_corrections.py`, `field_evidence.py`, `gis_workspace.py`,
`m3_common.py`, `resurvey.py`; tests `test_pr2m3b_unit.py`, `db/test_pr2m3_resurvey.py`,
`integration/test_pr2m3_resurvey.py`. New (web): `app/survey-qa/**` (layout, page,
`surveys/[id]/page.tsx`, `surveys/[id]/actions/route.ts`),
`app/officer/resurvey-cases/**` (page, `create/route.ts`, `[id]/page.tsx`,
`[id]/actions/route.ts`), `app/officer/boundary-proposals/**` (page, `[id]/page.tsx`,
`[id]/actions/route.ts`), `app/officer/parcels/[id]/gis/**` (page, `export/route.ts`),
`app/officer/field-evidence/[id]/route.ts`, `components/cadastre/EvidenceForm.tsx`,
`components/cadastre/EvidenceList.tsx`, `lib/cadastre/evidence.ts`, `outcomes.ts`,
`types.ts`.

Modified (35, from `git diff --stat`): API `routers/survey_qa.py`, `authz/guards.py`,
`authz/resolver.py`, `db/identity_fixtures.py`, `db/schema.py`, `main.py`,
`ops/integrity_check.py`, `ops/survey_qa_report.py`, `repositories/review.py`,
`repositories/survey_qa.py`, `schemas/review.py`, `schemas/survey_qa.py`,
`services/authorization.py`, `services/survey_qa.py`, `tests/db/test_pr2m3_survey_qa.py`;
web `officer/parcels/[id]/page.tsx`, `BoundaryMap.tsx`, `ui.tsx`,
`lib/auth/permissions.ts`, `lib/officer/outcomes.ts`; scripts `web-officer-e2e.ps1`,
`web_m1_access_checks.py`, `web_release_checks.py`; docs `AGENTS.md`, `README.md`,
`API.md`, `ARCHITECTURE.md`, ADR-0022, ADR-0029, `DATABASE.md`, `DEMO-GUIDE.md`,
`PR2-LIMITATIONS.md`, `PR2-ROLE-PERMISSION-MATRIX.md`, `PR2-SCOPE.md`, `SECURITY.md`;
plus this report.

## PR2-M3 Increment 2 — Git Baseline Record

- **Commit:** `e3e9d8349b52dba82b698edbcce6c9ab69853e30`
- **Parent:** `14e4ebdef06a5b3147aaa9c36e76aade5b770daa`
- **Commit message:** `feat: implement PR2-M3 GIS and survey QA workflows`
- **Branch:** `main`
- **Remote:** `origin/main`
- **Push verification:** Successful.
- **Repository verification:** Local HEAD and origin/main matched the full commit SHA.
- **Working tree:** Clean after the push.

---

# Part C — C-7 mobile QA feedback (implemented 2026-10-31, uncommitted)

> **Historical implementation record:** Sections C1–C9 describe the initial C-7
> implementation, including the superseded text-prefix identification approach. C10
> records the subsequent structured-feedback implementation and its current acceptance
> status.

## C1. Baseline and scope

| Item | Value |
|---|---|
| Authorization | Owner's "PR2-M3 C-7 — Mobile QA Feedback Implementation" instruction (2026-10-31). C-7 is the only application scope; no commit or push of C-7; PR2-M4 not authorized |
| Starting commit | `cce3d2b3c3ede88562c538e0d0af4627e2492928` (`docs: record PR2-M3 increment 2 baseline SHA`, author mokamara192), parent `e3e9d8349b52dba82b698edbcce6c9ab69853e30` = `origin/main`; branch `main`, 1 ahead, 0 behind; nothing staged, no stash; `.env` untracked and ignored |
| SHA record | Already present (the section above, committed in `cce3d2b`), so no second record was written. Its heading held one cp1252 byte (`0x97`, invalid UTF-8) and its last line a CRLF; both were repaired to UTF-8 `—` and LF in this change (no wording change) |
| Untracked file at start | One stray file in the repository root named like `: record PR2-M3 increment 2 baseline SHA"` (1,276 bytes of coloured `git diff` output, apparently a mis-quoted command). Left untouched and not part of C-7 |
| Objective | ADR-0022 C-7 / AC2-40: surveyor QA feedback in shared React Native code using the same API contracts and states as the web QA workflow: the `QA_RETURNED` reason and the revision it applies to; no device claim without evidence |

## C2. Governing requirements

- **ADR-0022 C-7:** "Surveyor QA feedback is shared React Native code (ADR-0001). It uses
  the same API contracts and states as the web QA workflow: `QA_RETURNED` reasons and the
  revision the feedback applies to." New dependencies checked for both platforms
  (ADR-0011); D-10 is planning only; native status stays PENDING without evidence.
- **AC2-40:** one app with role-aware navigation; typecheck, lint, Jest and Android/iOS
  release bundles pass; native status reported with the PENDING labels; M3 QA feedback
  uses the same API contracts and states as the web QA workflow.
- **AC2-10 / C-3 (SoD-2):** the capturing surveyor cannot QA their own survey; enforced by
  the service and the database, not by hiding UI.
- **Master prompt §48:** surveyor mode includes "QA feedback"; server-side authorization
  remains mandatory.
- **ADR-0004:** SQLCipher store and the purpose-built outbox; ADR-0011: shared code,
  Android-first validation, iOS parity, PENDING labels.

## C3. Existing implementation findings

1. A QA return (`POST /api/v1/survey-qa/surveys/{id}/return`) makes the revision
   `QA_RETURNED` (final) and opens the next revision for the same surveyor, whose
   `assignment_instructions` the service writes as `QA RETURNED (revision N): <reason>`;
   registry corrections use `CORRECTION REQUESTED (revision N): <reason>` (PR1-M6).
2. `GET /api/v1/surveys/assigned` (capability `survey:view_assigned`, own assignments
   only, `ASSIGNED`/`IN_PROGRESS`) is the only surveyor read endpoint; it returns that
   instructions text. Submitted and QA-state revisions leave the list.
3. The `/api/v1/survey-qa` routes require `survey:qa_review` or `survey:qa_return`, which
   are grant-only; a baseline surveyor cannot call them. The reason is labelled "shared
   with the surveyor" in the API and the web form; the reviewer comment is not.
4. Before C-7 the app printed the instructions raw on the list card, never in the field
   screen; offline the list said "Showing downloaded surveys only" but showed nothing.

## C4. Traceability matrix

| C-7 requirement | Governing source | Existing implementation | Change | Test evidence |
|---|---|---|---|---|
| Shared React Native code, no Android-only logic | ADR-0022 C-7, ADR-0001, ADR-0011 | One RN app | New shared module and panel; no `Platform` branch | Typecheck, lint, both release bundles |
| `QA_RETURNED` reason shown to the surveyor | C-7, AC2-40, §48 | Server writes the reason into the successor's instructions; app showed raw text on the list only | `parseRevisionFeedback` + `QaFeedbackPanel` on list, field-capture and submitted screens | `qaFeedback.test.ts`; integration asserts the exact server text |
| The revision the feedback applies to | C-7 | Encoded as `(revision N)` | Shown as "Revision N: QA_RETURNED (final)" and "This assignment is the next revision" | `qaFeedback.test.ts` |
| Same API contract and states as the web QA workflow | C-7, AC2-40 | QA return service writes the surveyor's successor | Reads that contract; no new endpoint (ADR-0022 L-9) | Integration `test_return_opens_a_new_revision_and_is_final` |
| Registry correction distinguished from QA | Correct association | Same mechanism, different prefix | "Correction requested by the registry" | `qaFeedback.test.ts` |
| Only the shared reason reaches the surveyor | ADR-0010 minimisation, API schema | Reason only in instructions | View model carries no comment, identity or checks | Unit key-set test; integration (`comment`, `reviewedBySubject` absent) |
| No self-QA, no QA on mobile | AC2-10, C-3 | Server and DB enforce SoD-2 | No QA action added; outbox unchanged | Diff review; existing SoD tests unchanged |
| Offline display, stale marking | ADR-0004, task D | Instructions stored in SQLCipher `survey_tasks`; offline list empty | Offline list shows device copies, labelled possibly out of date; server copies show retrieval time | `fieldWorkflow.test.ts` retention test; unit staleness text |
| Native status not over-claimed | C-7, AC2-40 | PENDING labels | Unchanged | `PLATFORM-VALIDATION.md` |
| QA record, review time, capture version, `QA_IN_REVIEW` / `QA_APPROVED` on mobile | Owner's task (where the specification requires it) | No surveyor endpoint | **Not built**: C-7 does not require it and it would be a new disclosure and endpoint (decision C9-1) | — |

## C5. What was built

| File | Change |
|---|---|
| `apps/mobile/src/features/surveys/qaFeedback.ts` (new) | Pure parser for the two server prefixes; display model (title, final state, revision, reason, source and staleness); submitted-screen notice |
| `apps/mobile/src/screens/surveyor/QaFeedbackPanel.tsx` (new) | Read-only panel; text labels (not colour alone); one accessibility element when standalone |
| `apps/mobile/src/screens/surveyor/SurveyorHomeScreen.tsx` | List cards show the panel (server source with time); "Assignment list from the server at …"; offline section "Saved on this device" opening device copies without fetching; panel on the field-capture and submitted screens; submitted screen says QA outcomes are not sent to the device and an approval is not shown |
| `apps/mobile/__tests__/qaFeedback.test.ts` (new) | 9 tests |
| `apps/mobile/__tests__/fieldWorkflow.test.ts` | +1 test: a returned revision's reason survives download into the store and nothing is queued |
| `apps/api/tests/integration/test_pr2m3_survey_qa.py` | The return test now pins the exact successor text, and asserts the reviewer comment, reviewer subject and the returned revision are absent from the surveyor's list (test only; no API code change) |
| Docs | ADR-0022 L-9; `API.md` surveyor feedback contract; `ARCHITECTURE.md`; `SECURITY.md`; `PR2-LIMITATIONS.md` §5b; `PR2-SCOPE.md` S2-04, §5a, §6; `README.md`; `AGENTS.md`; `apps/mobile/docs/PLATFORM-VALIDATION.md`; this Part C |

No API code, migration, permission, chaincode, web or infrastructure file changed. No new
dependency (ADR-0011 check not triggered). No local table, column or outbox operation.

## C6. Offline, synchronisation and security

- Feedback is read-only text already stored in the SQLCipher `survey_tasks` table; reading
  it fetches, queues and changes nothing, so idempotency and the outbox are untouched.
- Server copies show their retrieval time; device copies say they may be out of date.
- The surveyor sees only their own assignments (SQL filter by `assigned_surveyor_subject`
  on the server); the app adds no request and logs nothing.
- No QA decision on the device; `/api/v1/survey-qa` is not called; SoD-2 unchanged.
- Known weakness: feedback is recognised by its prefix. Staff-typed instructions starting
  with the same prefix would also render as feedback (PR2-LIMITATIONS §5b).

## C7. Tests actually executed (2026-10-31)

| Gate | Result | Evidence (`C:\sl-dlrbvp-m5-results\`) |
|---|---|---|
| Mobile typecheck (`pnpm --filter @sl-dlrbvp/mobile typecheck`) | exit 0 | `c7-g2\mobile-typecheck.out` |
| Mobile lint | exit 0 | `c7-g2\mobile-lint.out` |
| Mobile Jest | exit 0: 131 passed, 0 failed, 13 suites (previous 121 in 12 + 10 new) | `c7-g2\mobile-test.out` |
| Prettier, new C-7 files | exit 0 | `c7-g2\prettier-new.out` |
| Prettier, the two pre-existing files | exit 1, **pre-existing**: their `HEAD` versions fail the same check (`c7-fmt2-x1-baseline.out`); not reformatted to keep the diff reviewable | `c7-g2\prettier-changed.out` |
| Metro release bundles Android / iOS (`--reset-cache`) | exit 0 / exit 0, both contain the C-7 strings | `c7-g2\gates.log` |
| API `ruff format --check` / `ruff check` | exit 0 / exit 0 (196 files) | `c7-g1-ruff.out` |
| API integration (live stack): `test_pr2m3_survey_qa.py` + `test_m6_officer_workflow.py` | exit 0, see C8 | `c7-g1-int.out`, `c7-g1-int.xml` |
| `git diff --check` | exit 0 | `c7-final-*` |

**Not run:** the full unit/DB and integration suites (no API code changed; only one test
file), web gates (no web change), Android Gradle build or device run, iOS Xcode build or
device run. `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`.

## C8. Findings

1. The operator's SHA-record section held an invalid UTF-8 byte and a CRLF (C1); repaired.
2. The first Jest gate run passed `--ci` as a test pattern (harness defect, "No tests
   found"); rerun without it.
3. The first Prettier baseline check matched no files because Prettier honours
   `.gitignore` and the baseline copies live in the ignored `.m7-results`; rerun with the
   ignore file disabled.
4. Before C-7 the offline list showed "Showing downloaded surveys only" with no surveys;
   it now lists the device copies.

## C9. Decisions needed from the owner

1. **C9-1:** accept ADR-0022 L-9 (C-7 through the existing surveyor contract), or ask for a
   surveyor-readable QA review endpoint (review time, capture version, checks,
   `QA_IN_REVIEW` / `QA_APPROVED`), which is a new disclosure and API change.
2. Accept L-1 … L-8, the ADR-0029 increment-2 slice and the scope narrowings (§B10).
3. Authorize a commit of C-7.

## C10. Follow-up: structured QA feedback replaces text-prefix identification (2026-10-31, uncommitted)

**Acceptance status.** ADR-0022 L-9 was accepted by the project owner on 2026-10-31 and
the structured implementation was accepted in principle after the read-only audit. The
follow-up stays uncommitted until the final regression report (§C11) is reviewed and a
commit is authorized.

**Repository note.** While this follow-up was in progress the operator committed and
pushed the first C-7 version as `c4f733af2ab54abcb09d2fa8c7767d424de2045f` ("New",
parent `cce3d2b`, = `origin/main`). That commit also contains the stray root file named
like `: record PR2-M3 increment 2 baseline SHA"` (a mis-quoted command artefact); an
untracked twin with a slightly different name is still in the working tree. Neither was
touched. Sections C1 … C9 describe the first version; where they say the app parses the
instruction prefix, this section supersedes them.

**Weakness closed.** The first version identified QA feedback by the instruction prefix
`QA RETURNED (revision N):`, which staff can also type (for example in resurvey-case
assignment instructions), so a false positive was possible.

**Contract findings.**

- `GET /api/v1/surveys/assigned` (`survey:view_assigned`) lists only the caller's own
  `ASSIGNED`/`IN_PROGRESS` surveys (`assigned_surveyor_subject = principal.subject`); it
  has no district scope beyond assignment (unchanged).
- The authoritative record is `survey_qa_reviews` (append-only): `decision = 'RETURNED'`
  needs a non-blank `reason` (≤ 2,000) and a `successor_survey_id` (UNIQUE), and
  `survey_revision` is the returned revision. The successor's `supersedes_survey_id` is
  the returned survey, which is `QA_RETURNED` and assigned to the same surveyor.
- So the field can be derived safely from existing data, without a new endpoint,
  permission, migration or disclosure beyond the reason already shared with the surveyor.

**Built.**

| Area | Change |
|---|---|
| `apps/api/app/repositories/cadastre.py` | `list_assigned_surveys` LEFT JOIN LATERAL to the RETURNED `survey_qa_reviews` row whose successor is the listed revision (predecessor `QA_RETURNED`, same surveyor); selects only `survey_revision` and `reason` |
| `apps/api/app/schemas/surveys.py`, `routers/surveys.py` | Optional `qaFeedback: {status: "QA_RETURNED", revision, reason}` on each item, otherwise `null` |
| `apps/mobile/src/features/surveys/qaFeedback.ts` | Prefix parser removed; `toQaFeedback` maps the structured field field by field (fail closed); cache serialisation |
| `offlineStore.ts`, `fieldWorkflow.ts`, `surveyApi.ts` | `downloadForFieldwork` caches (or clears) the structured feedback in the existing encrypted `sync_meta` table; `getQaFeedback` / `listQaFeedback` read it |
| `SurveyorHomeScreen.tsx`, `QaFeedbackPanel.tsx` | Panel only from the structured field; instructions always shown as ordinary "Instructions: …"; offline copies labelled as possibly out of date |
| Tests | DB `TestAssignedQaFeedback` (2); integration `TestReturnAndCertification` extended, new `TestStructuredQaFeedback`, M6 correction asserts `qaFeedback is None`; Jest `qaFeedback` (10), `qaFeedbackPanel` (2, new), `fieldWorkflow` (+3), `offlineStore` (+1) |

Registry correction requests are not QA returns: they carry no `qaFeedback` and appear
as ordinary instructions, as in PR1.

**Required tests and results (2026-10-31, run `c7b-r1`, evidence in
`C:\sl-dlrbvp-m5-results\`).**

| # | Requirement | Test | Result |
|---|---|---|---|
| 1 | Genuine return → status, reason, revision | integration `test_return_opens_a_new_revision_and_is_final`; DB `test_genuine_return_is_structured_and_minimised`; Jest `toQaFeedback` | pass |
| 2 | Staff text with the QA prefix is not feedback | integration `test_staff_text_imitating_a_qa_return_is_not_qa_feedback` (resurvey-case instructions); DB `test_text_imitating_a_return_is_not_feedback`; Jest (string input, cache) | pass |
| 3 | Missing feedback handled safely | Jest malformed / absent inputs; `fieldWorkflow` clear-on-null; M6 correction `qaFeedback is None` | pass |
| 4 | Another surveyor cannot retrieve it | integration (`surveyor_war`, the QA reviewer `surveyor.wau`); DB (`another-surveyor`) | pass |
| 5 | District and assignment restrictions | integration (WAR surveyor blind, citizen 403, public 401; list still own-assignment only) | pass |
| 6 | No reviewer identity or comment | integration (comment, reviewer subject and review time absent; exact item key set); DB (exact column set); Jest (key sets) | pass |
| 7 | Cached feedback offline with stale indication | Jest `offlineStore` cache round trip across a reopen; `fieldWorkflow` caching; `qaFeedback` / `qaFeedbackPanel` stale labels | pass |
| 8 | Existing C-7 screens still render | Typecheck, lint, both release bundles; panel element-tree test. The full screen (hooks) has no render test: the app has no render dependency and none was added | partly verified |

| Gate | Result |
|---|---|
| API `ruff format --check` / `ruff check` | exit 0 / exit 0 (196 files) |
| DB + unit: `tests/db/test_pr2m3_survey_qa.py`, `tests/db/test_m5_survey_constraints.py`, `tests/test_pr2m3_unit.py` | 48 passed, 0 failed, 0 skipped |
| Integration (live stack): `test_pr2m3_survey_qa.py`, `test_m5_surveyor_workflow.py`, `test_m6_officer_workflow.py`, `test_pr2m3_resurvey.py` | 73 passed, 0 failed, 0 skipped |
| Mobile typecheck / lint | exit 0 / exit 0 |
| Mobile Jest | 137 passed, 0 failed, 14 suites |
| Metro release bundles Android / iOS | exit 0 (1,552,572 B) / exit 0 (1,546,357 B) |
| Prettier, the four new C-7 files | exit 0 |
| Prettier, six pre-existing mobile files touched | exit 1 (pre-existing formatting; not reformatted) |
| `git diff --check` | exit 0 |

**Not run:** the full API unit/DB and integration suites, web gates (no web change), any
Android or iOS native build or device run (`ANDROID NATIVE FIELD VALIDATION PENDING`,
`IOS DEVICE VALIDATION PENDING`).

`ruff-fix` changed no tracked content outside this change: the tracked diff of `apps/api`
was identical before and after it, and a byte check after the run found the seven
pre-existing CRLF working copies in `apps/api` (for example `repositories/review.py`)
unchanged, with their earlier modification times. Untracked and ignored files were not
checked.

## C11. Final minor corrections and regression validation (2026-10-31, uncommitted)

Corrections from the read-only audit (no scope change):

- D-1: the `ruff-fix` statement in C10 now says "no tracked content" and states that
  untracked and ignored files were not checked.
- D-2: the `PR2-SCOPE.md` §6 C-7 row records L-9 as accepted, the initial implementation
  as committed in `c4f733a`, and the follow-up as not yet committed.
- D-4: the panel's revision line depends on where it is shown (`feedbackView(…, context)`,
  `'OPEN'` by default). Open revisions (list cards, field-capture screen): "This
  assignment is the next revision. Revision N stays as it was reviewed. Address the reason
  above before submitting a new revision." Submitted screen, and device copies already
  `SUBMITTED_FOR_REVIEW`: "This feedback relates to the revision you previously submitted
  (revision N)." Tests: `qaFeedback` +2, `qaFeedbackPanel` +1.
- D-6: a historical-record notice now precedes C1.
- D-5 (eight long lines in pre-existing files) and D-3 (the stray root file) are left
  unchanged, as instructed.

| Gate (run `c7c-f1`, evidence in `C:\sl-dlrbvp-m5-results\`) | Result |
|---|---|
| Full API unit + DB suite (`tests --ignore=tests/integration`, scratch databases only) | exit 0: 623 tests, 0 failed, 0 skipped (`m3f-c7c-f1-permodule.txt`) |
| `ruff format --check` / `ruff check` | exit 0 / exit 0 (196 files) |
| Mobile typecheck / lint | exit 0 / exit 0 |
| Mobile Jest | 140 passed, 0 failed, 14 suites |
| Metro release bundles Android / iOS (`--reset-cache`) | exit 0 (1,552,766 B) / exit 0 (1,546,551 B) |
| Prettier, the four new C-7 files / the six pre-existing files | exit 0 / exit 1 (pre-existing, D-5) |
| `git diff --check` | exit 0 |

**Full API integration suite, as recorded with these corrections: not run.** At that
point it could not run in isolation. It drives the API against the live development
database, writes synthetic records that stay, anchors on the single shared development
Fabric ledger (append-only; records cannot be removed) and stores objects in the shared
SeaweedFS buckets; no disposable copy of the Fabric network, object store and anchor
worker existed. The C-7 integration evidence at that time was the focused live run
`c7b-r1` (73/73: QA, M5, M6, resurvey suites) from before these corrections, which
changed no API code. The owner then chose an isolated stack; that later run is §C11a.

Native status is unchanged: `ANDROID NATIVE FIELD VALIDATION PENDING`,
`IOS DEVICE VALIDATION PENDING`.

### C11a. Isolated full API integration validation (2026-10-31, after the corrections)

Run on the owner's instruction "PR2-M3 C-7 — Isolated Full API Integration Validation",
on the C-7 follow-up tree (tracked diff SHA-256
`398A6678FF5C7E817438629AAD73A84FD785C40D27DFF12A4FE333111864395F`, identical before the
run, after it and after teardown). After the run only documentation wording changed
(this section and C-7 status lines); no code or test file. It is separate from, and later
than, the evidence in C7, C10 and C11. Evidence outside Git:
`C:\sl-dlrbvp-m5-results\c7r-isolated\`.

**Isolation.**

| Item | Value |
|---|---|
| Compose project | `sl-dlrbvp-c7iso`: the repository `docker-compose.yml` unmodified, plus an override file outside the repository (`override.yml`) and a separate environment file of freshly generated synthetic secrets (`iso.env`, deleted after the run). The 51 variables the compose file reads were removed from the launching process environment, which carried the development values |
| Separate resources | Network `sl-dlrbvp-c7iso-network` (subnet 172.25.0.0/16); containers `sl-dlrbvp-c7iso-*`; eight volumes `sl-dlrbvp-c7iso-*`; own API image tag `sl-dlrbvp-c7iso/api:test` (api, migration, seed, identity seed, anchor worker). The shared chaincode 1.2.0 and gateway adapter 0.3.1 images were used unchanged, not rebuilt |
| Provisioned | 13 containers: PostGIS, SeaweedFS, Keycloak and its database init, Fabric orderer, two peers, two CouchDB, crypto init, chaincode, gateway adapter, anchor worker. No host ports published (`ports: !reset []`, checked in the resolved configuration). Fresh database migrated, seeded and identity-seeded; new channel; `landregistry` 1.2.0, sequence 1, approved by NLAMSP and DLAMSP |
| Fabric gateway self-test | 4/4 PASS: `GetContractInfo` answers on peer0.nla and on peer0.dla; `AnchorRegistration` by a DLA identity refused (`SL_ACCESS_DENIED`); the refused anchor was not written |
| Static isolation check | Passed (resolved configuration: project, container, network and volume names, no ports, no external networks or volumes, read-only repository binds, API image tag, service endpoints, secrets only from `iso.env`) |
| Runtime isolation check | 23/23 PASS inside the test container: service endpoints and the runner address inside 172.25.0.0/16; eight development container names not resolvable; isolation marker database present; the isolated Keycloak, object store and Fabric adapter accept the isolated credentials; no `.env` visible. Then the API under test reported `fabricEnabled=true` and readiness HTTP 200 |

**Result.** Command, in a one-off `api` container of the isolated project with the API
source mounted read-only: `python -m pytest tests/integration -q -rfEs -p no:cacheprovider
--color=no --junitxml=/test-results/integration.xml`.

| Measure | Value (from the JUnit XML `run/integration.xml`) |
|---|---|
| Totals | **579 tests: 560 passed, 0 failures, 0 errors, 19 skipped**; exit code 0; 338.8 s |
| Skips | 18 phase-gated Fabric scenario tests (M7 ×5, M8 ×5, M9 ×5, M10 ×3) and the wrong-audience authentication test |
| C-7 and neighbouring modules | `test_pr2m3_survey_qa` 13/13, `test_pr2m3_resurvey` 6/6, `test_m6_officer_workflow` 50/50, `test_m5_surveyor_workflow` 4/4 |

The 18 phase-gated scenarios were not run because their host script
(`blockchain/scripts/fabric_scenarios.py`) stops and starts Fabric containers by calling
Compose without the isolated project name; run here, it could affect the shared
development Fabric services. Every earlier full run skipped them as well (578 tests,
19 skipped, at increment 2).

**Unresolved diagnostic.** The isolated Fabric adapter accepted the isolated token
(HTTP 200), but the check's contract-version lookup logged `contract None`: the field it
read was absent from the response. The contract version reported by the adapter was
therefore **not verified** by this run.

**Teardown.** `docker compose down` removed the 13 containers and the network (exit 0);
the image `sl-dlrbvp-c7iso/api:test` was removed. The first volume step failed closed:
PowerShell mangled the label-format template of `docker volume inspect`, the project
label read back empty, and no volume was deleted. A second step read the label from the
`docker volume inspect` JSON and removed each volume only if its name was one of the
eight expected names, it carried `com.docker.compose.project=sl-dlrbvp-c7iso`, it was
in the label-filtered list and no container used it: all eight were removed (exit 0
each). Left afterwards: 0 containers, 0 volumes, 0 networks, 0 images of the isolated
project. The secret-bearing files were deleted.

**Shared development stack.** Snapshots before the run, after it, after teardown and
after the volume cleanup; all three comparisons reported `DEV STACK UNCHANGED`:
containers and their start times (29), databases (8), development volumes (14), Fabric
orderer and both peers' ledger data, Keycloak users and credentials, object-store files
(56) and registry-table row counts (60 tables). `.env` was not modified (7,213 bytes,
last modified 2026-10-28T22:50:42Z, still ignored).

**Still not verified.** The 18 phase-gated scenarios; the wrong-audience test; the
adapter-reported contract version; any Android or iOS native build or device run. Metro
release bundles are not native device validation: `ANDROID NATIVE FIELD VALIDATION
PENDING`, `IOS DEVICE VALIDATION PENDING`.

## C12. C-7 commits and SHA record (2026-11-02)

| Item | Value |
|---|---|
| C-7 follow-up implementation commit (C-7 baseline) | `128fe9fd7b26d2d6edfd73bf9c15867abb980fc8` |
| Subject | `feat: derive PR2-M3 C-7 QA feedback from survey QA reviews` |
| Parent | `c4f733af2ab54abcb09d2fa8c7767d424de2045f` ("New", the operator's first C-7 version; `origin/main` at the time) |
| Date | 2026-11-02 11:33:09 +0000 (author and committer `SL-DLRBVP PR2 Baseline`) |
| Content | 26 files (25 modified, 1 added: `apps/mobile/__tests__/qaFeedbackPanel.test.ts`), 834 insertions, 174 deletions. Code and test diff byte-identical to the tree validated in §C11 and §C11a. Staged-state checks: `git diff --cached --check` exit 0; no migration, dependency manifest, route or guard added; credential scan 0 hits; secret audit and git-ignore audit exit 0 |
| Separate cleanup-only commit (not part of the C-7 baseline) | `500374247eb79bf683a3983be53c61372c54612c`, `chore: remove stray command-output file from the repository root`, parent `128fe9fd7b26d2d6edfd73bf9c15867abb980fc8` |
| Cleanup content | One deletion: the root file committed by mistake in `c4f733a`, path U+F03A " record PR2-M3 increment 2 baseline SHA" U+F022 (1,276 bytes of coloured `git diff` output, blob `1cc9f7943c6f3fd7311d4ee2ab2d35242478b525`, no credentials). Before removal, the exact tracked path bytes (index and `HEAD` tree), the tracked blob and the single physical file (1,276 bytes, equal git blob SHA-1, modification time 2026-10-31T17:26:05.4907534Z as recorded) were proven identical. The untracked alias seen by the Git container was the same physical file and disappeared with it. Removed by exact path; no wildcard, no `git clean` |
| SHA record | This section, in a separate documentation-only commit that changes only this file. Its own SHA is reported to the owner, not written here |
| Branch | `main`; none of these commits was pushed when this record was written |

The C-7 baseline is `128fe9f`. `c4f733a` holds the first C-7 version, and `5003742` is
cleanup only: it changes no source, test or documentation file.

PR2-M3 status after these commits: every PR2-M3 increment, C-7 included, is committed.
**PR2-M3 NOT COMPLETE** until the owner accepts ADR-0022 L-1 … L-8, the ADR-0029
increment-2 audit slice and the scope narrowings, and formally closes the milestone.
Native status: `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`.

## C13. Closure (2026-11-02)

The project owner formally closed PR2-M3 for the prototype development sequence on
2026-11-02, in the instruction that authorized PR2-M4 increments M4-0 and M4-A. The
closure covers the conditions listed in §C12: ADR-0022 L-1 … L-8 (L-9 was accepted on
2026-10-31), the ADR-0029 increment-2 audit slice and the scope narrowings. Recorded in
the ADRs on 2026-11-02 (ADR-0022 "PR2-M3 closure and PR2-M4 decisions", ADR-0029 Status).

State at closure:

- Commits `128fe9f` (C-7 baseline), `5003742` (cleanup only) and `9837876` (SHA record)
  are local; `origin/main` was `c4f733a` (3 behind). None of them is claimed to be on
  `origin`.
- Not verified and carried forward (`PR2-LIMITATIONS.md` §5c): the 18 phase-gated Fabric
  scenario tests of the C-7 isolated run; the isolated adapter's contract version
  (`contract None`); `ANDROID NATIVE FIELD VALIDATION PENDING`,
  `IOS DEVICE VALIDATION PENDING`.
- Applying a boundary correction stays outside every milestone so far (ADR-0022 OI-2).

Closure is a prototype milestone decision, not legal validation or production approval.
