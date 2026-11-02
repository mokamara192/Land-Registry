# PR2-M4 — Workflow, tasks and maker-checker: completion report (in progress)

**Status:** **PR2-M4 IN PROGRESS.** Authorized by the project owner on 2026-11-02 for
increments **M4-0** (documentation and architecture alignment, §2; committed as
`afa1612`) and **M4-A** (code-defined workflow registry, §3; implemented and validated,
§4, committed separately) only. M4-A awaits the owner's review. Every later increment (M4-B … M4-I) needs the
owner's review of the previous increment's report. PR2-M3 was closed by the owner on the
same day (`PR2-M3-COMPLETION.md` §C13).

> PROTOTYPE on synthetic data. Not a legally binding land title. Approval levels, who may
> approve, correct, release or revoke, durations and required documents:
> **LEGAL VALIDATION REQUIRED**.

Evidence files are outside Git in `C:\sl-dlrbvp-m5-results\` (`m3close\`, `m4a\`).

## 1. Accepted decision package (2026-11-02)

The owner accepted the PR2-M4 readiness report and ADR-0023 decision package of
2026-11-02 and restated the binding decisions in the authorization. They are recorded in
ADR-0023 "Acceptance clarifications" as A-1 … A-19 (restated decisions) and P-1 … P-9
(further package decisions), and summarised in PR2-M0-PLANNING §16b.

| Topic | Where recorded |
|---|---|
| Code-defined transitions; only values configurable; no administrator-defined graphs | ADR-0023 A-1 … A-3 |
| `boundary.correction` and `config.change` mandatory | ADR-0023 A-4, A-6; ADR-0022 OI-3 resolved |
| Source-survey QA reviewer is neither maker nor checker of a boundary correction | ADR-0023 A-5; ADR-0022 OI-7 resolved |
| SoD-1 / SoD-3 at the database boundary; checker eligibility re-read at decision time; expiry on target-version change | ADR-0023 A-7 … A-9 |
| Corrections: CLERICAL and RIGHTS_HOLDER only; no BOUNDARY execution; clerical never touches certificate snapshots or anchor payloads; rights-holder excludes OWNERSHIP | ADR-0023 A-10 … A-13; ADR-0022 OI-2 kept as a hard deferral |
| Documents in the DOCUMENTS bucket under `case_documents/` | ADR-0023 A-14; ADR-0026 acceptance |
| In-app notifications only | ADR-0023 A-15; ADR-0027 partial acceptance |
| Staff timeline as a redacted read-only SQL read model; `case_id` | ADR-0023 A-16; ADR-0029 PR2-M4 acceptance |
| Jobs worker from the existing API image; migrations from `0017_pr2m4_*`, downgrade refused | ADR-0023 A-17, A-18 |
| M5 eligibility and notices, M6 fees out of scope | ADR-0023 A-19 |
| Transfer maker-checker (`APPROVAL_PENDING`, `transfer.sensitive`) for new transfers | ADR-0023 P-8; ADR-0030 partial acceptance |
| D-05 demo settings, fixture-only PR1-compatibility profile, synthetic checkers, request expiry, policy keys, `correction:approve` scope, registration state scope, increment order | ADR-0023 P-2 … P-9 |

**Recording note.** The restated decisions A-1 … A-19 are quoted from the authorization.
P-1 … P-9 are the remaining recommendations of the accepted package, recorded as accepted
because the owner accepted the package as a whole; their wording follows the readiness
report.

## 2. M4-0 — documentation and architecture alignment

**Starting point (verified 2026-11-02 12:07 UTC, read-only):** branch `main`; HEAD
`9837876d3c7505532d8edc9993cfe7e8def90cac`; `origin/main`
`c4f733af2ab54abcb09d2fa8c7767d424de2045f`; 3 ahead, 0 behind; clean tree, nothing staged,
no stash; `.env` untracked, ignored (`.gitignore:5`), 7,213 bytes, last modified
2026-10-28T22:50:42Z; no stray root file.

**ADR acceptance records (additive; no accepted text rewritten):**

| ADR | Change |
|---|---|
| ADR-0023 | Status Accepted; section "Acceptance clarifications" (A-1 … A-19, P-1 … P-9, mandatory policies, QA gate not a setting) |
| ADR-0022 | OI-3 and OI-7 marked resolved with references; log header states the commit; section "PR2-M3 closure and PR2-M4 decisions" (L-1 … L-8 accepted with the closure; OI-2 hard deferral restated) |
| ADR-0026 | Status Accepted for PR2-M4; storage narrowed to the DOCUMENTS bucket, prefix `case_documents/` |
| ADR-0027 | Status partially accepted: in-app outbox only |
| ADR-0029 | Status updated for the PR2-M3 slices and the PR2-M4 staff timeline and `case_id`; increment-2 slice marked committed and accepted |
| ADR-0030 | Status partially accepted: maker-checker part; verified PR1 fact on reviewer ≠ approver |
| ADR index | Rows 0022, 0023, 0026, 0027, 0029 (now lists the accepted M3 slices), 0030 and the summary paragraph |

**Stale findings resolved (each re-checked in the repository first):**

| # | Finding | Resolution |
|---|---|---|
| 1 | `PR2-LIMITATIONS.md` §5a said "Implemented, uncommitted, awaiting approval" | States the commit `e3e9d83` and the closure; new §5c (carried M3 limitations) and §6 (PR2-M4) |
| 2 | `ARCHITECTURE.md` PR2-M3 increment-2 note said "uncommitted" | States the commit and the closure |
| 3 | ADR-0022 log header said "uncommitted, awaiting the owner's acceptance" | Header states the commit; acceptance recorded in a dated section |
| 4 | ADR-0029 increment-2 slice said "uncommitted, awaiting the owner's acceptance" | Marked committed (`e3e9d83`) and accepted with the closure |
| 5 | Role-permission matrix header and §9a-2 said "uncommitted" | Both state the commit; new §10 (PR2-M4 decisions) |
| 6 | ADR index row 0029 omitted the accepted M3 slices | Lists the M3 increment-1 and increment-2 slices and the M4 part |
| 7 | PLANNING §7 said `0015` was "not yet written" and planned `0016` for M4 | `0015` row names the implemented `0015` and `0016`; the M4 row is renumbered to `0017_pr2m4_*` and narrowed by A-14, P-7, P-8 |
| 8 | Workflow catalogue W-07 said no parcel-only RESURVEY path exists and OI-3 was open | States the implemented resurvey-case path (L-1) and the OI-3 / OI-7 resolutions |
| — | `DATABASE.md` status line said increment 2 was "uncommitted" (found during the same check) | States the commit and that M4-0 and M4-A add no migration |

**Previously UNVERIFIED findings, now verified** (code read and live dev-database
definitions queried read-only on 2026-11-02, `m4a\dbfacts.txt`; head
`0016_pr2m3_resurvey_boundary`):

1. **Transfer reviewer ≠ approver: absent.** `services/transfers.py` refuses only a party
   to the transfer (`_separation_of_duties`, rule `party_cannot_decide`) in
   `start_review`, `approve_transfer` and `reject_transfer`. The live
   `sl_ownership_transfers_guard` mentions `review_started_by_subject` only to keep the
   review facts immutable and never compares it with a decider; it does not reference
   `decided_by` at all. `ownership_transfer_decisions` has no SoD constraint (its
   constraints are the decision, reason, text-length, check-result, version, key and
   hash-shape CHECKs and `UNIQUE (transfer_id)`) and only the append-only trigger. No
   migration after `0012` redefines the guard.
2. **Land-rights history table: `land_right_events`** (migration `0014`). Columns `id`,
   `land_right_id`, `parcel_id`, `event_type`, `effective_on`, `occurred_at`,
   `recorded_at`, `recorded_by_subject`, `origin` (all NOT NULL) and `reason` (nullable).
   Constraints: `land_right_events_type` (`CREATED`, `ENDED`, `RELEASED`),
   `land_right_events_origin` (`PR1_BACKFILL`, `PR1_SYNC`, `RIGHTS_REGISTER`),
   `land_right_events_right_fk` (`(land_right_id, parcel_id)` → `land_rights (id,
   parcel_id)`, `ON DELETE RESTRICT`), primary key. Trigger
   `land_right_events_append_only` (`sl_forbid_mutation`). Rows are written only by the
   trigger `land_rights_record_event` on `land_rights` (`sl_land_rights_record_event`).

**Consistency checks:** `git diff --check` and a scan for the stale phrases (results in
§4).

## 3. M4-A — code-defined workflow registry

**Objective:** put the PR1 registration-application and ownership-transfer workflow
matrices behind a typed, code-defined registry without changing their observable
behaviour (ADR-0023 A-1 … A-3, P-1).

**Starting point:** M4-0 commit `afa1612ec78071b6f52bcfd84a9428c07f221e69` (parent
`9837876`), clean tree.

### 3.1 Inventory of the PR1 matrices (before M4-A)

**Registration application** (`services/workflow.py` TRANSITIONS, `services/review.py`,
`services/cadastre.py`, `routers/officer.py`; guard `sl_application_guard`, migration
`0009`):

| Action | From | To | Permissions (all) | Reason | Service side effects (unchanged) |
|---|---|---|---|---|---|
| `REVIEW_STARTED` | SUBMITTED | UNDER_REVIEW | `application:review` | no | status history `REVIEW_STARTED`; audit |
| `SURVEY_CORRECTION_REQUESTED` | UNDER_REVIEW, SURVEY_CORRECTION_REQUESTED | SURVEY_CORRECTION_REQUESTED | `survey:review` | yes | successor survey revision; `survey_reviews` row; survey decision; history; citizen notification `SURVEY_CORRECTION_REQUESTED`; audit |
| `SURVEY_ACCEPTED` | same | SURVEY_ACCEPTED | `survey:review` | no | survey QA gate (`QA_APPROVED` review of the current capture, never configurable); geometry validation and conflict check; `survey_reviews`; history; audit |
| `SURVEY_REJECTED` | same | UNDER_REVIEW | `survey:review` | yes | `survey_reviews`; history; audit |
| `REGISTRATION_APPROVED` | SURVEY_ACCEPTED | REGISTERED | `application:approve` + `parcel:register` + `ownership:register` | no | ONE transaction: QA basis, preconditions, revalidation under the parcel-register lock, registered parcel, registration decision, initial interest, history, `PARCEL_REGISTERED` / `OWNERSHIP_REGISTERED` events, notification `REGISTRATION_COMPLETED`, three audit rows |
| `REGISTRATION_REJECTED` | SUBMITTED, UNDER_REVIEW, SURVEY_CORRECTION_REQUESTED, SURVEY_ACCEPTED | REJECTED | `application:reject` | yes | registration decision; history; notification `APPLICATION_REJECTED`; audit |
| survey assignment (no status change) | SUBMITTED, UNDER_REVIEW, SURVEY_CORRECTION_REQUESTED | — | `survey:assign` | no | survey row (jurisdiction check in the service) |

Pre-submission (citizen, `services/applications.py`, unchanged and not moved): DRAFT ⇄
READY_FOR_SUBMISSION by readiness, READY_FOR_SUBMISSION → SUBMITTED on submit
(`application:submit`); the guard refuses DRAFT → SUBMITTED. Terminal: REGISTERED,
REJECTED. Every step re-checks the application `version`, keeps its idempotency key and
request SHA-256, applies `applicant_cannot_decide` / `surveyor_cannot_decide`, and writes
the `application_events` row the deferred trigger
`registration_applications_history_required` demands.

**Ownership transfer** (`services/transfers.py`, `routers/transfers.py`; guard
`sl_ownership_transfers_guard`, migration `0012`):

| Action | From | To | Permission | Reason | Service side effects (unchanged) |
|---|---|---|---|---|---|
| request | — | SUBMITTED | `transfer:request` | no | sole current interest check, stale-state check, one active per parcel; event; audit |
| cancel | SUBMITTED | CANCELLED | `transfer:request` (requester only; an already CANCELLED transfer is returned as is) | no | event; audit |
| start review | SUBMITTED | UNDER_REVIEW | `transfer:review` | no | `party_cannot_decide`; an already UNDER_REVIEW transfer is returned as is; review facts written once; event; audit |
| approve | UNDER_REVIEW | APPROVED | `transfer:approve` | no | `party_cannot_decide`; ledger checks before the transaction; ONE transaction: stale-owner check, eligibility, close previous interest, open the transferee's, decision row, supersede the ISSUED certificate, transfer anchor; events; audit |
| reject | SUBMITTED, UNDER_REVIEW | REJECTED | `transfer:approve` | yes | `party_cannot_decide`; decision row; event; audit |

Terminal: APPROVED, REJECTED, CANCELLED. No reviewer/approver separation exists (§2).
Certificate guards (ISSUED only after a confirmed ISSUE anchor; SUPERSEDED only through
an approved transfer, migrations `0011` / `0012`) are not touched by M4-A.

### 3.2 What was built

| File | Change |
|---|---|
| `app/workflow/registry.py` (new) | `Transition` (action, sources, target, permissions, reason rule, note, `status_change`) and `WorkflowDefinition` (states, terminal and pre-submission states, transitions, database guard name, officer-UI action names). `freeze()` validates a definition at import (unknown states, transitions out of a terminal state, missing permissions, unknown UI actions) and makes its table read-only. No settings or database access |
| `app/workflow/applications.py` (new) | `REGISTRATION_APPLICATION`: the six PR1 transitions with their PR1 action names, plus the existing survey-assignment gate (`SURVEY_ASSIGNED`, `status_change=False`) |
| `app/workflow/transfers.py` (new) | `OWNERSHIP_TRANSFER`: request, cancel, start review, approve, reject |
| `app/workflow/__init__.py` (new) | Read-only `REGISTRY` of the two definitions |
| `app/services/workflow.py` | Now a compatibility view: `TRANSITIONS`, `EDITABLE_STATUSES`, `REVIEW_QUEUE_STATUSES`, `TERMINAL_STATUSES`, `SURVEY_DECISION_STATUSES`, `REGISTRATION_REJECTABLE_STATUSES`, `SURVEY_ASSIGNABLE_STATUSES` derived from the registry; citizen labels unchanged |
| `app/services/review.py` | State checks and target states of review start, survey decisions, registration approval and rejection read the registry; error codes, messages and `allowedStatuses` are the same values |
| `app/services/transfers.py` | State checks and target states of cancel, start review, approval (both checks) and rejection read the registry |
| `app/api/v1/routers/officer.py` | `allowedActions` and the approval permission set come from the registry |
| `app/api/v1/routers/transfers.py` | The three workflow `allowedActions` come from the registry; anchor and replacement actions unchanged |
| `tests/test_pr2m4a_workflow_registry.py` (new) | 23 parity and registry tests (§3.3) |

Not changed: every router guard (`permission_guard`, jurisdiction), repositories, SQL,
schemas, migrations, the citizen application service, surveys and QA, certificates,
anchoring, web and mobile.

### 3.3 Parity evidence

`tests/test_pr2m4a_workflow_registry.py` keeps verbatim copies of the pre-M4-A matrices
and predicates and compares:

- the compatibility constants and all six status transitions field by field (action,
  sources, target, permissions, reason rule, note), and that the only extra registry
  entry is the existing assignment gate;
- `permits(action, status)` for every action × every state plus an unknown state, for
  both workflows (no transition newly available or unavailable);
- `routers/officer.py::_application_actions` against the PR1 function for all 64
  combinations of the six relevant permissions × 9 states, and
  `routers/transfers.py::_actions` against the PR1 logic for all 4 permission
  combinations × 6 states;
- `review.SURVEY_DECISIONS` and `officer.APPROVAL_CAPABILITIES` against the PR1 values;
- the transition edges parsed from the newest migration defining `sl_application_guard`
  (`0009`) and `sl_ownership_transfers_guard` (`0012`): exactly equal to the registry's
  status edges, with the same terminal and pre-submission states; the test fails if a
  later migration redefines either guard;
- that the registry is read-only, refuses unknown actions and inconsistent definitions,
  and that `app/workflow/` reads no settings or database.

Behaviour of the real services against PostgreSQL is covered by the unchanged PR1 and
PR2 DB suites (for example `test_m6_review_constraints`, `test_m9_transfers`,
`test_pr2m3_survey_qa`) and by the full integration suite (§4).

### 3.4 Migration, API and permission changes

None. No migration (head stays `0016_pr2m3_resurvey_boundary`), no endpoint, request or
response change, no permission, no state, no setting, no table.

## 4. Verification

**M4-0 (documentation only; no code, test, migration, permission or configuration
file changed):** `git diff --check` exit 0 on the M4-0 tree; a scan of the current-status
documents for the stale phrases ("uncommitted", "not yet written", "No path creates a
parcel-only", "awaiting the owner", "PR2-M4 is not authorized") finds only historical
records (PR2-M3 completion parts written before their commits, ADR-0022 L-8 as logged)
and the finding table above; every relative link added (this report, the ADR index,
PLANNING §16b) resolves. Further documentation checks are in the M4-0 commit gates
(`C:\sl-dlrbvp-m5-results\m4a\m40-commit2.log`; the first run, `m40-commit.log`, stopped
before committing on a false-positive credential match: the public `KEYCLOAK_REALM` name,
equal to its `.env.example` placeholder, appears in bucket names; the re-run counts such
placeholder matches separately, as the PR2-M3 commit scripts do). No test suite was run
for M4-0; none is affected. M4-0 commit: `afa1612ec78071b6f52bcfd84a9428c07f221e69`,
parent `9837876`, 18 files (17 modified, 1 added), 449 insertions, 59 deletions; secret
audit 53/53, git-ignore audit 41/41.

**M4-A** (evidence in `C:\sl-dlrbvp-m5-results\`):

| Gate | Result |
|---|---|
| `ruff format` of the ten M4-A Python files, then `ruff format --check` / `ruff check` on the whole API tree | 1 file reformatted; then exit 0 / exit 0 (201 files) (`m4a\fmt-q1.out`, `m4a-q1-ruff.out`) |
| Targeted unit tests: the new registry tests, `test_review_rules`, `test_m9_transfer_unit`, `test_pr2m1_authz_unit` | 86 passed, 0 failed, 0 skipped (`m4a-q1-unit.xml`) |
| Full API unit + DB suite (`tests --ignore=tests/integration`, scratch databases only) | exit 0: **646 tests, 0 failed, 0 errors, 0 skipped** (623 before M4-A + 23 new); `test_pr2m4a_workflow_registry` 23/23, `test_review_rules` 9/9, `test_m6_review_constraints` 23/23, `test_m9_transfers` 34/34, `test_pr2m1_identity` 20/20 (`m3f-m4a1-unitdb.xml`, `m3f-m4a1-permodule.txt`) |
| Full API integration suite in a disposable isolated stack (project `sl-dlrbvp-m4iso`, the C-7 method of `PR2-M3-COMPLETION.md` §C11a with its own names, network 172.25.0.0/16, eight volumes, own API image `sl-dlrbvp-m4iso/api:test` built from the M4-A tree, no host ports) | Static isolation check passed; 13 containers provisioned; Fabric gateway self-test 4/4; runtime isolation check 23/23 plus API `fabricEnabled=true` and readiness 200. JUnit: **579 tests, 560 passed, 0 failures, 0 errors, 19 skipped**, exit 0, 745.5 s (suite 15:25:59–15:38:28 UTC). Skips: the 18 phase-gated Fabric scenarios (M7 ×5, M8 ×5, M9 ×5, M10 ×3) and the wrong-audience test. `test_m6_officer_workflow` 50/50, `test_m9_transfer_api` 25/25, `test_m9_fabric_transfers` 8/8, `test_m10_release_vertical` 7/7, `test_authorization_matrix` 86/86, `test_pr2m1_jurisdiction` 51/51 (`m4a-isolated\`) |
| Isolated teardown | 13 containers and the network removed; image removed; all eight volumes removed by the JSON label check (the Go-template step again read empty labels and removed nothing); 0 containers, volumes, networks and images left; secret files deleted |
| Tree under test | Tracked diff SHA-256 `82DDF240…1273D` identical before the run and after teardown; no code or test file modified after 13:28 UTC (the run started 15:17) |
| `git diff --check` | exit 0 |

**Isolated run, attempt 1 (not counted):** it stopped at `keycloak-db-init` ("connection
refused"): the PostGIS image reported healthy on its socket while its first-boot init
server was restarting. It was torn down completely (0 left). Harness fix: wait for three
consecutive TCP-ready probes before Keycloak; attempt 2 above ran from a fresh stack.

**Shared development stack during attempt 2:** the snapshot comparison reported one
difference: four `audit_events` rows (11,616 → 11,620). They are `TRANSFER_VIEWED`
`DENIED` rows written 15:25:25–15:25:38 UTC by the development API for the synthetic
user `saidu.district` (`district_admin`, client `sl-dlrbvp-web`) opening the officer
transfer list in the development portal (the dev API log shows the browser session's
requests). They are a person using the dev portal at that moment, not the isolated run:
the isolated runner could not resolve any dev container, used only its own endpoints, and
its Keycloak issues different subjects. Every other compared item (containers and start
times, databases, volumes, Fabric ledger files, Keycloak users and credentials,
object-store files, the other 59 table counts) was unchanged.

**Not verified:** the 18 phase-gated Fabric scenarios; the wrong-audience test; the
isolated adapter's contract version (`contract None` again); web gates (no web file
changed); Android and iOS native (`ANDROID NATIVE FIELD VALIDATION PENDING`,
`IOS DEVICE VALIDATION PENDING`; no mobile file changed).
