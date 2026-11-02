# ADR-0022 — Parcel lifecycle, survey QA gate and parcel boundary versions

**Status:** **Accepted — Option A** for PR2-M3 (2026-10-28), with the clarifications in
"Acceptance clarifications (PR2-M3 decision package)" below. Proposed at PR2-M0
(2026-10-26). **Not accepted for PR2-M3:** applying a boundary correction to a registered
parcel (item 5, last part) and writing stored post-registration states to a registered
parcel, whether anchored or awaiting an anchor (item 2). Both wait for later capabilities
(C-2, C-5). Open issues OI-5 and OI-6 are resolved in this initial accepted text (C-4,
C-5); the original questions stay in the open-issue table for traceability.
**Approval:** the project owner approved the six-decision PR2-M3 package on 2026-10-28
for documentation and architecture clarification. The OI-6 resolution (C-5) is an
additional clarification recorded during the pre-commit review of that package. It is
not a seventh package decision (PR2-M0-PLANNING §16a, row M3-4a). Accepting this ADR does **not**
authorize PR2-M3 implementation; that needs a separate, explicit authorization
(AGENTS.md §5, prompt §58).
**Deciders:** PR2 project team; approver (project owner).
**Relates to:** ADR-0002, ADR-0009, ADR-0011, ADR-0014, ADR-0021, ADR-0023, ADR-0024,
ADR-0028.

> **PROTOTYPE.** Parcel state names, survey certification and the legal standing of a
> boundary: **LEGAL VALIDATION REQUIRED**. CRS policy is unchanged (EPSG:4326 storage,
> EPSG:32628 measurement, existing zone guard; ADR-0002/0009).

## Context

PR1 `parcels.status` is `PROVISIONAL`, `REGISTERED`, `SUPERSEDED`, `RETIRED`; no workflow
writes SUPERSEDED or RETIRED. An authoritative parcel row is created only at registration
(atomic with approval, PR1-M6). Pre-registration progress lives on the application and the
survey. Triggers: registered parcels cannot be reshaped (`parcels_05_guard`), active
interior overlap is forbidden (`parcels_20_no_interior_overlap` for PROVISIONAL and
REGISTERED), and every geometry change appends to `parcel_geometry_versions`.

PR2 asks for explicit lifecycle states (PROPOSED, UNDER_SURVEY, TECHNICAL_REVIEW,
REGISTRY_REVIEW, REGISTERED, DISPUTED, RESTRICTED, INACTIVE, ARCHIVED), versioned
boundaries with reason, survey, approver, hashes and audit, and a QA gate:
**Field Capture → Survey QA → Registry Review → Authoritative Parcel**.

### Repository facts verified at acceptance (2026-10-28, read-only)

| Fact | Source |
|---|---|
| `parcel_geometry_versions` already has `version_no` (NOT NULL, unique per parcel) and `source_survey_id`; it is append-only (`sl_forbid_mutation`) and filled only by the `parcels_90_record_geometry_version` trigger | migration `0001_m3_core_schema.py` |
| A survey decision (`ACCEPTED`, `REJECTED`, `CORRECTION_REQUESTED`) is final: `sl_surveys_m5_guard` refuses any later UPDATE of the row. A `SUBMITTED_FOR_REVIEW` survey may change only its status, and only with a matching `survey_reviews` record | migration `0009_m6_officer_registration.py` |
| The registration anchor commits `SHA-256(ST_AsEWKB(parcels.geometry, 'NDR'))`, together with area, perimeter, measurement SRID and source survey | `app/blockchain/canonical.py` |
| Verification recomputes that payload from live PostgreSQL and compares it with the anchor (`geometryHashMatches`, `liveMatchesSnapshot`). The live query selects the parcel only while `status = 'REGISTERED'` | `app/services/anchoring.py` (`verify_parcel`), `app/repositories/anchoring.py` |

Two consequences follow. Any change to a registered parcel's geometry turns its
registration anchor into MISMATCH. Moving an anchored parcel out of `REGISTERED` makes
the live recomputation fail too.

## Proposed decision (PR2-M0 text, kept for history)

Items 2, 4 and 5 are accepted only as clarified in C-4, C-5 and C-2/C-8 below.

1. **Pre-registration stages are derived, not stored on `parcels`** (Option A,
   recommended): PROPOSED / UNDER_SURVEY / TECHNICAL_REVIEW / REGISTRY_REVIEW are computed
   from the application and survey state and exposed as `lifecycleStage`. The PR1
   invariant "a `parcels` row with `REGISTERED` is authoritative" and the overlap trigger
   semantics stay intact.
2. **Stored post-registration states**: `REGISTERED`, `INACTIVE` (replaces the unused
   `RETIRED` in new writes; PR1 value stays valid), `ARCHIVED`, and PR1 `SUPERSEDED`
   (reserved for future subdivision lineage). Every change appends to a new
   `parcel_status_history` table and audit. *(Clarified by C-5.)*
3. **DISPUTED and RESTRICTED are overlays**, computed from active disputes and
   restrictions (ADR-0021/0024) and shown as badges. A disputed registered parcel stays
   REGISTERED; it is the eligibility check that blocks transactions. This avoids a state
   that must be "undone" and keeps one source of truth. *(Clarified by C-6.)*
4. **Survey QA**: survey states gain `QA_IN_REVIEW`, `QA_RETURNED`, `QA_APPROVED`;
   `survey_qa_reviews` (append-only, checks JSON, decision, reviewer, certification flag);
   the existing survey guard refuses `ACCEPTED` without a `QA_APPROVED` review. PR1
   accepted surveys are marked `qa_basis = 'PR1_PRE_QA'`, never back-dated. Field evidence
   tables: `survey_boundary_markers`, `survey_witnesses`, `survey_neighbour_acknowledgements`;
   point accuracy metadata where PR1 lacks it. *(The marking mechanism is replaced by
   C-4.)*
5. **Boundary versions**: `parcel_geometry_versions` remains the technical history and gains
   `version_no`, `change_kind` (INITIAL, BOUNDARY_CORRECTION), `source_survey_id`,
   `boundary_correction_id`, `approved_by_subject`, `geometry_sha256`. A registered
   parcel's geometry may change only inside an approved boundary-correction transaction
   (W-07) that sets a transaction-local flag the reshape guard checks; any other reshape is
   still refused. The previous geometry is never lost. *(Replaced by C-2 and C-8. The
   columns `version_no` and `source_survey_id` already exist; no row is updated. The
   transaction-local flag and the apply step are not part of PR2-M3.)*

## Alternatives considered

| Option | Why not |
|---|---|
| B: create the `parcels` row at application time as PROPOSED | Requires geometry before survey (NOT NULL), changes overlap-reservation semantics, and breaks the PR1 "row = authoritative" invariant used by integrity checks |
| Store DISPUTED/RESTRICTED as exclusive statuses | A parcel can be both; leaving the state requires remembering the previous one; duplicates dispute/restriction truth |
| Apply boundary corrections in PR2-M3 with a reshape-guard bypass and no ledger event | Breaks every affected registration anchor (`geometryHashMatches` false). No maker-checker exists before PR2-M4. Rejected by the owner decision package (C-2) |
| Back-fill `qa_basis` or geometry-version metadata with UPDATE | The rows are final or append-only. An UPDATE is refused by the guards, and disabling a guard to write history defeats it. Rejected (C-4, C-8) |

## Acceptance clarifications (PR2-M3 decision package)

The project owner approved these on 2026-10-28. They bind PR2-M3 design and
implementation once implementation is authorized.

### C-1 Controls and what each one decides

Option A (D-04) is accepted: pre-registration stages are derived, and DISPUTED and
RESTRICTED are overlays. Four separate controls apply. None stands in for another.

| Control | Who | What it decides | Changes registered geometry? | Milestone |
|---|---|---|---|---|
| Survey QA (`QA_APPROVED`, optional certification) | Surveyor holding `survey:qa_review` (and `survey:certify`), never the survey's `assigned_surveyor_subject` (SoD-2) | The capture revision is technically fit for registry review | No | PR2-M3 |
| Registry review (`ACCEPTED`) | Land officer, PR1 `survey:review` | The QA-approved survey is accepted as the basis for registration | No | PR1, gated in PR2-M3 |
| First registration | Land officer holding `application:approve`, `parcel:register`, `ownership:register` | Creates the authoritative `REGISTERED` parcel and its registration anchor (PR1 path, unchanged) | Creates it | PR1 |
| Boundary-correction application | Maker and a distinct checker (SoD-1) under the `boundary.correction` policy | Replaces a registered parcel's geometry with an approved proposal | **Yes, and therefore not in PR2-M3** | Not before PR2-M4 **and** PR2-M10 (C-2) |

Ledger verification keeps comparing the live geometry hash with the anchored hash. PR2-M3
changes neither side of that comparison.

### C-2 Proposed boundary changes are not authoritative geometry

- PR2-M3 may create, inspect, QA, review and track **proposed boundary versions** for a
  registered parcel. Each proposal comes from a `RESURVEY` survey that passed QA. The
  path that creates such a survey does not exist yet (OI-9).
- A proposal is a separate record (planned table `boundary_corrections`; schema fixed in
  the PR2-M3 design). It references the parcel, the authoritative
  `parcel_geometry_versions` row it would replace, the source survey, the reason and its
  own geometry hash. The hash uses the anchor algorithm `SHA-256/EWKB-NDR/SRID4326`. It
  is never written to `parcels.geometry` or `parcel_geometry_versions`.
- In PR2-M3 no proposal can reach an applied state. The API, web and mobile label a
  proposal as **"Proposed — not applied; the registered boundary is unchanged"**. A
  proposal is never called an approved, applied or authoritative correction.
- QA approval of the source survey, and any review of the proposal, record evidence only.
  Neither authorizes a change to registered geometry.
- `parcels_05_guard` (`sl_parcels_guard`) is never relaxed in PR2-M3. Its reshape
  refusal is unchanged, and no transaction-local bypass flag is added. Its only PR2-M3
  change is stricter: it also refuses status changes away from `REGISTERED` (C-5).
- Registered parcel geometry, every registration anchor and its geometry hash stay
  unchanged through every PR2-M3 workflow. Acceptance check: ledger scan registrations
  stay MATCH, and no `parcel_geometry_versions` row is added for an already-registered
  parcel (AC2-41).
- Applying a proposal to a registered parcel needs all of these:
  1. maker-checker (ADR-0023, PR2-M4), implemented and verified, with checker ≠ maker;
  2. the `BOUNDARY_VERSIONED` ledger event (ADR-0028, PR2-M10), together with a
     verification rule that keeps the original registration anchor verifiable once the
     live geometry has changed. Both must be implemented and verified on the real
     development Fabric;
  3. an authorized milestone that implements the apply step. It is not scheduled yet
     (open issue OI-2).

### C-3 Separation of duties and maker-checker

- **SoD-2:** the surveyor who captured a survey cannot QA-review or certify it. The schema
  holds no capturer identity per `capture_version`. Capture is assignment-scoped
  (`survey:capture` is B·A), so the capturer is the survey's immutable
  `surveys.assigned_surveyor_subject`. The rule is therefore
  **reviewer subject ≠ `surveys.assigned_surveyor_subject`**. It is enforced in the service
  layer (`authorize()`) **and** at the persistence boundary: the QA-review insert and the
  survey transition guard refuse a reviewer whose subject equals that value. Hiding a
  control in the UI is presentation only.
- SoD-3 (no decision on a case the officer is a party to) also applies to QA and registry
  review.
- QA approval and maker-checker approval are distinct controls. A QA approval is never
  counted as a maker or checker step, and a maker-checker approval never replaces QA.
- PR2-M3 has no maker-checker engine. It therefore has no route that applies a boundary
  correction, and `parcel:boundary_correct` has no executing route in PR2-M3.

### C-4 QA gate, PR1 compatibility and migration

- **Gate:** a survey reaches `ACCEPTED` only if a `QA_APPROVED` review exists for its
  current `capture_version`, or it carries the PR1 legacy classification below. This is
  enforced in the service layer and by the widened survey guard.
- **`PR1_PRE_QA`** means "Accepted under PR1 (pre-QA)", that is, accepted before the QA
  gate existed. It never means "passed QA". It is shown as
  **"Accepted under PR1 (pre-QA)"** and never displayed as `QA_APPROVED`.
- **QA-review rows for legacy surveys:**
  - No QA-review row is created for a survey classified as `PR1_PRE_QA`.
  - A legacy survey that fails any of L-1 to L-4 is not `PR1_PRE_QA`. Before registration
    relies on it, it needs its own separate, append-only QA-review row (below).
  - Nothing is back-dated, and `survey_reviews` stays append-only.
- **Legacy acceptance test (resolves OI-5).** A survey qualifies for `PR1_PRE_QA` only if
  **all four** criteria hold:
  - **L-1:** a `survey_reviews` row exists for the survey with `decision = 'ACCEPTED'`;
  - **L-2:** that row's `survey_capture_version` equals the survey's `capture_version`;
  - **L-3:** that row's `accepted_geometry` is not null;
  - **L-4:** that row's `decided_at` is earlier than the `0015` cut-over.
- **The cut-over** is the instant that the migration process records when `0015`
  actually runs. No fixed date is assumed in this ADR. How that instant is recorded is
  part of the OI-4 design. The L-4 comparison uses the recorded value, never a constant
  written into the documentation or code.
- **Surveys that fail any criterion:**
  - They get no `PR1_PRE_QA`.
  - Before registry acceptance or registration relies on them, they need an explicit,
    authorized QA review by a reviewer whose subject is not
    `surveys.assigned_surveyor_subject` (SoD-2).
  - A PR1 survey decision is final (`sl_surveys_m5_guard`). That QA review is therefore
    recorded as its own append-only row, and the survey's stored status is never
    remapped or rewritten.
  - `survey_reviews` stays append-only, and no row is added to it or changed to make a
    survey qualify.
- **Expected exceptions.** Since `0009`, a survey reaches `ACCEPTED` only with a matching
  `survey_reviews` row (guard), and `accepted_geometry` is set exactly when the decision
  is `ACCEPTED` (CHECK). Surveys accepted under that guard therefore meet L-1 to L-3 by
  construction. Exceptions are possible for surveys whose status was `ACCEPTED` before
  `0009`, or for damaged data. The migration report must find them rather than assume
  there are none.
- **Migration report (required for `0015`).** The report must show:
  - the number of surveys that pass L-1 to L-4;
  - the number that fail, with each failing survey id and the criterion it fails;
  - the number of `SUBMITTED_FOR_REVIEW` surveys (below);
  - how each exception is handled:
    - unregistered work needs explicit QA before registration;
    - a failing survey behind an already `REGISTERED` parcel is listed for review only.
      Its parcel, geometry and anchor are not touched (C-2, C-5).
- **Representation must be additive.** PR1 survey decisions are final, because the guard
  refuses every UPDATE. The planned UPDATE back-fill of `surveys.qa_basis` is therefore
  not used, and the guard is not disabled to write it. The PR2-M3 design chooses an
  additive form and records it in DATABASE.md before `0015` is written. One candidate is
  a separate legacy-classification table keyed by survey. It would follow the PR2-M2
  precedent of a new table, `parcel_landholding_classifications` (historised), instead of
  a column update on a PR1 row. Another candidate is a rule derived from the `0015`
  cut-over (open issue OI-4). No status mapping is invented.
- PR1 `REJECTED`, `CORRECTION_REQUESTED` and `SUPERSEDED` surveys get no marker. They
  are not authoritative, and any new revision follows the QA process.
- **Surveys in `SUBMITTED_FOR_REVIEW` when `0015` runs:**
  - They keep their status and their pending, unapproved meaning.
  - They are neither approved nor grandfathered, and they get no `PR1_PRE_QA`.
  - Each must pass an explicit, authorized QA review (`QA_IN_REVIEW` → `QA_APPROVED`) by
    a reviewer whose subject is not `surveys.assigned_surveyor_subject`, before registry
    acceptance.
  - The current data model can represent this without a status mapping, because the gate
    is keyed to QA review records. The guard must be widened to allow
    `SUBMITTED_FOR_REVIEW → QA_IN_REVIEW`.
  - The migration report lists how many such surveys there are.
- **PR1 surveys that are `ACCEPTED` but whose application is not yet `REGISTERED` at
  migration (resolves OI-5):**
  - If the survey passes L-1 to L-4, it carries `PR1_PRE_QA` and may complete
    registration on the PR1 path.
  - If it fails any criterion, it needs the explicit QA review above before
    registration.
  - The migration report lists both groups.
- **Regression:**
  - PR1 survey-to-registration behaviour is preserved for legacy records that pass L-1 to
    L-4.
  - The PR1 master demo stays a PR2-M3 acceptance requirement (AC2-29). Its survey is
    captured after migration, so it is not legacy. The demo runs its 36 PR1 steps plus
    one inserted, mandatory QA step, by a synthetic QA surveyor who is not the assigned
    surveyor, before registry acceptance (PR1 step 14).
  - No configuration switches the QA gate off. The PR1-compat configuration (D-05) covers
    maker-checker switches only.
  - PR1 tests that accept a survey directly are updated to perform QA first. Their
    assertions are kept.

### C-5 Parcel lifecycle and ledger integrity (resolves OI-6)

- Derived stages (item 1) and `parcel_status_history` may be introduced in PR2-M3.
- Verification selects the live parcel only while `status = 'REGISTERED'`. Anchoring
  builds its snapshot from the same query (`registration_facts`, `build_documents`).
  Moving a `REGISTERED` parcel to any other stored status would therefore break it in
  every anchor state:
  - an anchored parcel: verification and the ledger scan fail;
  - a parcel with no anchoring snapshot yet: it can no longer get one
    (`parcel_not_registered`);
  - a parcel whose snapshot is pending: it is still submitted, but it can never verify
    afterwards.
- **Boundary:** PR2-M3 must not change the stored status of a `REGISTERED` parcel,
  whether its registration anchor is confirmed or still awaiting confirmation. This
  covers the M3 vocabulary (`INACTIVE`, `ARCHIVED`) and the PR1 values that no workflow
  writes (`SUPERSEDED`, `RETIRED`).
- **Enforcement** is not left to the UI. PR2-M3 has no service route that changes a
  `REGISTERED` parcel's status. The parcel guard (`sl_parcels_guard`, migration `0015`)
  refuses any status change away from `REGISTERED`.
  - Today the guard blocks only `REGISTERED → PROVISIONAL`. The wider refusal therefore
    has to be added in `0015`.
  - No PR1 or PR2 workflow moves a `REGISTERED` parcel today. PR1 database tests change
    only non-registered fixture parcels to `RETIRED` (`tests/db/test_constraints.py`,
    `tests/db/test_gis_validation.py`). The M3 design must confirm those fixtures still
    hold under the widened guard.
- **Future lifecycle transitions** out of `REGISTERED` need all of the following:
  - a separately authorized design;
  - an ADR-0028 verification rule for the target state;
  - verification tests proving that every existing registration still verifies (ledger
    scan registrations MATCH, and anchors that are still pending can be anchored).
- Nothing in this ADR authorizes such a transition.
- AC2-41 is the matching acceptance criterion.
- Applied geometry versions stay out of scope here as well. A boundary *proposal* never
  changes `parcels.status`, `parcels.geometry` or `parcel_geometry_versions` (C-2).

### C-6 GIS overlays

- **RESTRICTED:**
  - Computed from `ACTIVE` restriction rights recorded in PR2-M2
    (`restriction_details.enforcement = 'RECORDED_ONLY'`).
  - Labelled **"Restriction recorded — not enforced by this prototype"**.
  - Returned only to callers that hold `restriction:view` within jurisdiction. PR2-M3
    does not widen who can see restrictions.
  - It blocks nothing. Enforcement and eligibility arrive in PR2-M5 (ADR-0024).
- **DISPUTED:**
  - No authoritative dispute source exists until PR2-M5 (ADR-0024).
  - PR2-M3 either omits the overlay or shows it as **"Dispute information not available
    (planned for PR2-M5)"**.
  - No synthetic dispute data and no dispute state inferred from other records.
- Neither overlay changes `parcels.status` (item 3).

### C-7 Mobile QA feedback

- Surveyor QA feedback is shared React Native code (ADR-0001). It uses the same API
  contracts and states as the web QA workflow: `QA_RETURNED` reasons and the revision the
  feedback applies to.
- Any new mobile dependency is checked for Android and iOS first (ADR-0011).
- Android toolchain preparation (D-10) is approved as planning only (PR2-M0-PLANNING §16a).
- Nothing is reported as built or run on a device without evidence. Native status stays
  `ANDROID NATIVE FIELD VALIDATION PENDING` and `IOS DEVICE VALIDATION PENDING` until
  real validation exists.

### C-8 Geometry version metadata (append-only)

- `parcel_geometry_versions` stays append-only, and none of its existing rows is updated.
- `version_no` and `source_survey_id` already exist, so no back-fill is needed.
- PR2-M3 adds no column to the table, because PR2-M3 writes no new authoritative version
  for a registered parcel. The hash of an existing version can be computed on read with
  the anchor algorithm.
- Metadata for applied corrections (change kind, correction reference, approver) is
  designed when the apply step is scheduled. It uses new append-only records, not updates
  of existing rows.

### Open issues

OI-5 and OI-6 were raised at the 2026-10-28 pre-commit review. They are resolved in this
initial accepted text, and their original questions are kept below for traceability. The
other issues are not settled by this acceptance.

| # | Issue (as raised) | Needs | Status |
|---|---|---|---|
| OI-1 | ADR-0028 decides "per type, where justified" whether to anchor each new event. Applying boundary corrections requires `BOUNDARY_VERSIONED`, plus a verification rule for a parcel whose live geometry differs from its registration anchor | Owner and technical decision at ADR-0028 acceptance (PR2-M10) | Open |
| OI-2 | No milestone is assigned to the boundary-correction apply step. The earliest possible point is after PR2-M10 | Owner | Open |
| OI-3 | Whether the `boundary.correction` maker-checker policy may ever be configured off. D-05 makes policies configurable, while C-2 requires maker-checker for applying a correction | Owner, at ADR-0023 acceptance (PR2-M4) | **Resolved 2026-11-02:** mandatory and cannot be disabled (ADR-0023 A-4) |
| OI-4 | Additive representation of `PR1_PRE_QA`, including how the `0015` cut-over instant used by L-4 is recorded | Technical, PR2-M3 design gate before `0015` | Open |
| OI-5 | Whether PR1 surveys that are `ACCEPTED` but unregistered at migration may still register on `PR1_PRE_QA`. Rationale: a pre-gate acceptance is not QA approval, and its evidence must be reliable before it is relied on | Owner decision | **Resolved in C-4:** only surveys passing L-1 to L-4 qualify; all others need explicit QA by a reviewer ≠ `surveys.assigned_surveyor_subject`; migration report required |
| OI-6 | Verification semantics for `INACTIVE` / `ARCHIVED` anchored parcels. Rationale: verification and anchoring read the parcel only while `REGISTERED` | Owner and technical (ADR-0028) | **Resolved for PR2-M3 in C-5:** no stored-status change away from `REGISTERED` (anchored or awaiting an anchor), refused by the service and the parcel guard; any future transition needs a separately authorized design, an ADR-0028 rule and verification tests (AC2-41). The semantics of the future states stay with ADR-0028 |
| OI-7 | Whether a QA reviewer may also be the maker or checker of the same boundary correction | Owner, at ADR-0023 acceptance | **Resolved 2026-11-02:** no; the source survey's QA reviewer can be neither maker nor checker (ADR-0023 A-5) |
| OI-8 | Survey QA tolerances (accuracy, area and perimeter differences). PR2 uses configurable synthetic values | Survey and institutional validation | Open |
| OI-9 | A boundary proposal needs a QA-approved `RESURVEY` of a registered parcel. No PR1 route creates a parcel-only `RESURVEY` (PR1 assignment is application-based), and `survey_reviews.application_id` is NOT NULL, so a parcel-only survey cannot take a PR1 registry review. M3 design must define a valid path. This ADR does not authorize building it | Technical, PR2-M3 design gate | Open (design dependency) |

### Legal and institutional validation still required

Each of these stays **LEGAL VALIDATION REQUIRED** before any production use:

- authority to QA, certify or attest a survey;
- legal effect and terminology of parcel states and lifecycle stages;
- legal effect of a boundary change or correction, and who may approve one;
- survey QA tolerances;
- witness and neighbouring-landholder acknowledgement requirements.

Nothing in this ADR is legal authorization or a claim of legal compliance.

## Consequences

- PR2-M3 delivers the QA gate, field evidence, mobile QA feedback, derived lifecycle
  stages, the cadastral workspace with the C-6 overlays, and boundary-correction
  *proposals*. It does not change any registered geometry or ledger anchor.
- The ledger event `BOUNDARY_VERSIONED` (ADR-0028) is a hard prerequisite for applying
  boundary corrections, not an optional addition (OI-1).
- The officer GIS workspace reads authoritative boundary history from
  `parcel_geometry_versions`. It shows proposals separately and labels them as proposals.
- Decision D-04 confirms Option A.

## Implementation decision log (additive; the accepted text above is unchanged)

Recorded 2026-10-29 at PR2-M3 increment 2 (migration `0016_pr2m3_resurvey_boundary`,
committed in `e3e9d83`). The owner's PR2-M3 master execution instruction of 2026-10-29
asked for each item; none of them widens C-1 … C-8. Acceptance status: see "PR2-M3
closure and PR2-M4 decisions" below.

| # | Entry | Relates to |
|---|---|---|
| L-1 | **OI-9 resolution (proposed):** a first-class parcel-only `resurvey_cases` record for a REGISTERED parcel. Its surveys are linked through the append-only `resurvey_case_surveys` table (no column added to `surveys`); `survey_reviews` gains a nullable `resurvey_case_id`, `application_id` becomes nullable, and CHECK `survey_reviews_one_parent` plus a parent guard require exactly one valid parent. No application is fabricated; a case survey is never a registration basis. OI-9 stays formally Open until the owner accepts this entry | OI-9, C-2 |
| L-2 | **Legacy QA route (C-4):** an ACCEPTED survey failing L-1..L-4 gets a separate append-only `survey_legacy_qa_reviews` decision (APPROVED / NOT_APPROVED) of its current capture version, by a reviewer ≠ `surveys.assigned_surveyor_subject` (service and database). The survey row and its `survey_reviews` history are never changed and nothing is backdated. An APPROVED legacy review is a registration QA basis | C-4, OI-5 |
| L-3 | **Proposal states:** `REQUESTED`, `UNDER_REVIEW`, `REJECTED`, `WITHDRAWN` (the accepted W-07 vocabulary). There is no approved or applied value, no `correction:approve` capability and no apply route. "Return to requester" is not a W-07 state: it is a review note followed by withdrawal | C-2, C-3 |
| L-4 | **Proposal source and geometry:** the database copies `ST_Multi(accepted_geometry)` from the case's registry-ACCEPTED resurvey review, requires an APPROVED QA review of that capture version, hashes it (SHA-256/EWKB-NDR/SRID4326) and pins the latest `parcel_geometry_versions` row and its hash. The table is `boundary_correction_proposals` (the planned name `boundary_corrections` is kept free for the PR2-M4/M10 apply step) | C-2, C-8 |
| L-5 | **AC2-41 hardening:** `parcel_geometry_versions` accepts rows only from the parcel trigger (`pg_trigger_depth() < 2` is refused, SQLSTATE 42501) | C-5, C-8 |
| L-6 | **C-5 status history:** append-only `parcel_status_history`, written by the parcel trigger, with one back-fill row per parcel (`BACKFILL_0016`; earlier transitions are not invented) | C-5 |
| L-7 | **Field-evidence storage:** files reuse the existing private field-survey evidence bucket `SURVEY_PHOTOS` under the key prefix `field_evidence/` (ADR-0012 unchanged; a new bucket was rejected because it changes the locked three-bucket configuration) | C-7 (evidence part) |
| L-8 | **Not built in increment 2:** mobile QA feedback (C-7). PR2-M3 is therefore not complete | C-7 |
| L-9 | **C-7 mobile QA feedback (added 2026-10-31 and committed by the operator in `c4f733a`; revised the same day by the owner's follow-up, committed separately on 2026-11-02 (`PR2-M3-COMPLETION.md` §C12); ACCEPTED by the project owner on 2026-10-31; supersedes the "not built" status of L-8):** the existing surveyor endpoint `GET /api/v1/surveys/assigned` gains an optional structured `qaFeedback` `{status: "QA_RETURNED", revision, reason}` derived in SQL from the authoritative RETURNED `survey_qa_reviews` row that opened the listed revision (predecessor `QA_RETURNED`, same surveyor). Shared React Native code uses only that field to identify a QA return; free-text instructions (including the server-written `QA RETURNED (revision N): …`) are shown as ordinary instructions and never interpreted. The cached field is kept in the existing encrypted `sync_meta` table and shown as possibly out of date offline. The `/api/v1/survey-qa` routes stay reviewer-only. No new endpoint, capability, migration, local table or outbox operation; reviewer identity, comment, review time and checks are never sent; nothing is approved or returned on the device. Registry correction requests are not QA returns and carry no structured feedback. A surveyor-readable QA review record (review time, capture version, checks, `QA_IN_REVIEW` / `QA_APPROVED`) is not built and would need an owner decision. `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` | C-3, C-7 |

## PR2-M3 closure and PR2-M4 decisions (additive, 2026-11-02)

- **PR2-M3 closed.** The project owner formally closed PR2-M3 on 2026-11-02. The closure
  conditions recorded in `PR2-M3-COMPLETION.md` §C12 were the owner's acceptance of
  L-1 … L-8, the ADR-0029 increment-2 audit slice and the scope narrowings; the log
  entries L-1 … L-8 are therefore recorded as accepted with that closure (L-9 was
  accepted on 2026-10-31). OI-9 is resolved by L-1.
- **OI-3 resolved:** the `boundary.correction` maker-checker policy is mandatory and can
  never be configured off (ADR-0023 A-4).
- **OI-7 resolved:** the QA reviewer of the source survey can be neither the maker nor
  the checker of the same boundary correction (ADR-0023 A-5).
- **OI-2 stays open as a hard deferral.** PR2-M4 builds the generic maker-checker engine
  only. It adds no executing `parcel:boundary_correct` route, no `boundary.correction`
  executor, no write to `parcels.geometry` and no applied `parcel_geometry_versions` row,
  and it relaxes neither `sl_parcels_guard` nor the geometry-version writer guard.
  Registration anchors and their verification are unchanged. Applying a correction still
  needs `BOUNDARY_VERSIONED` verified on the real development Fabric (PR2-M10, OI-1) and a
  separately authorized milestone (ADR-0023 A-11).
- Nothing in C-1 … C-8 is changed.
