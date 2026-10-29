# PR2-M3 — Survey QA & Advanced GIS: increment 1 report

**Status:** **PR2-M3 IN PROGRESS. Increment 1 (survey technical QA gate and
registered-parcel status protection) is implemented and verified on the development
stack, uncommitted, and awaiting the owner's review.** PR2-M3 as a milestone is not
complete: the later increments in §7 are not built. Nothing has been committed or pushed.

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
