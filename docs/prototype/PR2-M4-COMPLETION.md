# PR2-M4 — Workflow, tasks and maker-checker: completion report (in progress)

**Status:** **PR2-M4 IN PROGRESS.** Authorized by the project owner on 2026-11-02 for
increments **M4-0** (documentation and architecture alignment, §2) and **M4-A**
(code-defined workflow registry, §3) only. Every later increment (M4-B … M4-I) needs the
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

Not started when M4-0 was committed. Recorded in the M4-A commit.

## 4. Verification

**M4-0 (documentation only; no code, test, migration, permission or configuration
file changed):** `git diff --check` exit 0 on the M4-0 tree; a scan of the current-status
documents for the stale phrases ("uncommitted", "not yet written", "No path creates a
parcel-only", "awaiting the owner", "PR2-M4 is not authorized") finds only historical
records (PR2-M3 completion parts written before their commits, ADR-0022 L-8 as logged)
and the finding table above; every relative link added (this report, the ADR index,
PLANNING §16b) resolves. Further documentation checks are in the M4-0 commit gates
(`C:\sl-dlrbvp-m5-results\m4a\m40-commit.log`). No test suite was run for M4-0; none
is affected.
