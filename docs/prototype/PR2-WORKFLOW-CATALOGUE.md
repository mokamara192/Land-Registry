# PR2 workflow catalogue

**Status:** PROPOSED at PR2-M0 (2026-10-26). Each workflow becomes binding in the
milestone that implements it, after its ADR is accepted. Implemented so far: W-02 and the
W-07 boundary-proposal part (PR2-M3), W-05 recording (PR2-M2), W-08 (PR2-M2, as noted in
§10), W-18 (PR2-M1). ADR-0023 was accepted on 2026-11-02 (PR2-M4); increment M4-A places
the PR1 paths of W-01 and W-06 behind the code-defined registry without changing them
(§1a).
**Requirements:** `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md` §16–§35.
**Engine design:** ADR-0023. **Permissions:** [PR2-ROLE-PERMISSION-MATRIX.md](PR2-ROLE-PERMISSION-MATRIX.md).

> **PROTOTYPE.** State names, durations, consent rules and approval levels below are
> prototype workflow design. Statutory process, notice periods, approval thresholds and
> the legal effect of any state: **LEGAL VALIDATION REQUIRED**. Durations and thresholds
> are configurable values, never hard-coded statutory facts.

## 1. How workflows are defined

Every workflow is a versioned, code-defined state machine in one place, `app/workflow/`
(ADR-0023). The PR1 matrices move there; the PostgreSQL guard triggers stay as defence in
depth, so a bug in the service layer still cannot produce an illegal transition.

Each transition declares:

| Field | Meaning |
|---|---|
| `from` / `to` | States |
| `roles` / `permission` | Role ceiling and the permission the actor needs (matrix §3) |
| `scope` | Relationship, assignment or jurisdiction rule (matrix §1) |
| `requires_documents` | Document types that must be `VERIFIED` (configurable per service type) |
| `requires_checks` | Eligibility checks that must pass (§12) |
| `requires_payment` | Fee items that must be `PAID` or `WAIVED` (configurable) |
| `requires_survey` | Survey state, e.g. `QA_APPROVED` |
| `requires_clear_objections` | No open objection / dispute on the subject |
| `maker_checker` | Policy key; when enabled the transition creates an approval request instead of executing |
| `reason_required` | Free-text reason mandatory (stored off-chain, never on Fabric) |
| `notifications` | Event codes emitted to the notification outbox |
| `audit_action` | `audit_events.action` written in the same transaction |
| `task_effects` | Tasks opened, completed or cancelled |
| `sla_clock` | SLA clock started, paused or stopped |

Configurable values (`workflow_settings`, versioned, audited, administrator-managed with
maker-checker): maker-checker on/off per policy key, SLA durations, notice durations,
required documents and fee items per service type. Code defines **which** rules exist; data
sets **their values**.

**Accepted 2026-11-02 (ADR-0023 A-1 … A-6):** transitions, guards and effects are code;
administrators never define transition graphs; `boundary.correction` and `config.change`
are mandatory policies that no setting can switch off; the survey QA gate is not a
setting at all.

### 1a. As implemented in PR2-M4 increment M4-A (registry only)

`app/workflow/` holds typed, code-defined workflow definitions (ARCHITECTURE §14). M4-A
moves the PR1 registration-application matrix (W-01 PR1 path) and the PR1
ownership-transfer matrix (W-06 PR1 path) there with their existing action names, source
and target states, required permissions and reason rules, plus the existing
survey-assignment gate (no status change). The services and the officer UI's allowed
actions read the registry; the PostgreSQL guards (`sl_application_guard`,
`sl_ownership_transfers_guard`) are unchanged and still refuse any other path. No state,
permission, setting, table, endpoint or effect was added; the fields `requires_*`,
`maker_checker`, `notifications`, `task_effects` and `sla_clock` of §1 arrive with their
increments.

## 2. Catalogue

| # | Workflow | Milestone | PR1 basis | ADR |
|---|---|---|---|---|
| W-01 | First registration (application → registered parcel and right) | M3, M4, M5, M6 | PR1 application + survey + review | 0022, 0023, 0024 |
| W-02 | Survey field capture and QA | M3 | PR1 M5 survey | 0022 |
| W-03 | Public notice and objections | M5 | — | 0024 |
| W-04 | Dispute case | M5 | — | 0024 |
| W-05 | Restriction lifecycle | M2 (record), M5 (blocking) | — | 0021, 0024 |
| W-06 | Transfer v2 | M4 (maker-checker), M7 (recipient response) | PR1 M9 transfer | 0030 |
| W-07 | Correction / rectification | M3 (boundary proposal only), M4 (clerical, rights-holder); applying a boundary correction after M4 + M10 | vocabulary only | 0022, 0023, 0028 |
| W-08 | Landholding group registration and representation | M2 | — | 0020 |
| W-09 | Fee, payment, receipt, reconciliation | M6 | — | 0025 |
| W-10 | Valuation | M6 (P1) | — | 0025 |
| W-11 | Certificate issue, reissue, revoke, supersede | M4 (maker-checker), M10 | PR1 M8/M9 | 0016, 0023, 0028 |
| W-12 | Maker-checker approval request | M4 | — | 0023 |
| W-13 | Task and SLA | M4 | — | 0023 |
| W-14 | Document verification | M4 | — | 0026 |
| W-15 | Legacy record digitization | M9 (P1) | — | 0023, 0026 |
| W-16 | Duplicate person/entity review | M9 (P1) | — | 0020 |
| W-17 | Appointment | M7 (P1) | — | 0023 |
| W-18 | Membership, scope and grant administration | M1 | — | 0018, 0019 |

## 3. W-01 First registration

PR1 path (kept): `DRAFT ⇄ READY_FOR_SUBMISSION → SUBMITTED → UNDER_REVIEW →
SURVEY_CORRECTION_REQUESTED / SURVEY_ACCEPTED → REGISTERED | REJECTED`.

PR2 path (additive; new states in **bold**):

```
DRAFT ⇄ READY_FOR_SUBMISSION → SUBMITTED
  → **SCREENING** → **RETURNED_INCOMPLETE** → (citizen resubmits) → SUBMITTED
  → UNDER_REVIEW                        (survey assigned; W-02 runs)
  → SURVEY_CORRECTION_REQUESTED ⇄ …
  → SURVEY_ACCEPTED                     (registry review of a QA_APPROVED survey)
  → **COMMUNITY_REVIEW**                (when the landholding type or policy requires it)
  → **PUBLIC_NOTICE**                   (when the service type requires it; W-03)
  → **REGISTRY_DECISION_PENDING**       (maker recommended; checker pending, W-12)
  → REGISTERED | REJECTED
```

| Transition | Permission | Guards |
|---|---|---|
| SUBMITTED → SCREENING | `application:screen` | J |
| SCREENING → RETURNED_INCOMPLETE | `application:return` | reason; notifies citizen |
| SCREENING → UNDER_REVIEW | `application:screen` | required documents present; fee assessed (when configured) |
| SURVEY_ACCEPTED → COMMUNITY_REVIEW | system (policy) | landholding type FAMILY/COMMUNITY or policy flag |
| COMMUNITY_REVIEW → PUBLIC_NOTICE or REGISTRY_DECISION_PENDING | `community:verify` | DCO in scope; meeting evidence uploaded; outcome recorded |
| SURVEY_ACCEPTED or COMMUNITY_REVIEW → PUBLIC_NOTICE | `notice:initiate` | notice configured for the service type |
| SURVEY_ACCEPTED → REGISTRY_DECISION_PENDING | `application:recommend` | no community review or notice configured |
| PUBLIC_NOTICE → REGISTRY_DECISION_PENDING | system at notice end | no open objection, or every objection decided |
| → REGISTERED | `application:approve` + `parcel:register` + `ownership:register` | eligibility PASS; payment PAID/WAIVED when required; survey `QA_APPROVED` (legacy: `PR1_PRE_QA` only when the survey passes L-1 to L-4, ADR-0022 C-4) and registry-accepted; MC policy `registration.final` |
| any non-terminal → REJECTED | `application:reject` | reason |

Compatibility: every PR1 state keeps its meaning and its database guard. PR1 applications
that are already `REGISTERED` or `REJECTED` are untouched. Open PR1 applications continue on
the PR1 path unless an officer moves them; new states are only entered by new transitions.
Approval and registration remain one transaction (PR1 M6 decision); maker-checker adds a
pending request **before** that transaction, not a resting "approved" state.

## 4. W-02 Survey field capture and QA

```
ASSIGNED → IN_PROGRESS → SUBMITTED_FOR_REVIEW
  → **QA_IN_REVIEW** → **QA_RETURNED** → (new revision, PR1 successor rule) → …
                     → **QA_APPROVED** [→ certified flag when `survey:certify`]
  → ACCEPTED | REJECTED | CORRECTION_REQUESTED      (PR1 registry review, LO)
```

- **Field Capture → Survey QA → Registry Review → Authoritative Parcel** (prompt §6). A
  survey cannot reach `ACCEPTED` without a `QA_APPROVED` QA record (server and trigger).
- QA checks recorded per review: point count, self-intersection, area/perimeter
  recomputation in EPSG:32628, overlap, accuracy metadata vs configured tolerance, evidence
  completeness, adjacent-parcel analysis. Spatial checks reuse `app/gis/validation.py`.
- SoD-2: the capturing surveyor cannot QA or certify the survey. The rule is reviewer
  subject ≠ `surveys.assigned_surveyor_subject`, because the schema has no capturer per
  capture version. Enforced by `authorize()` and by the QA-review insert and survey
  guard, not only in the UI. A QA approval is not a maker-checker step.
- **Legacy acceptance test (ADR-0022 C-4, resolves OI-5).** A PR1 survey is grandfathered
  as `PR1_PRE_QA` ("Accepted under PR1 (pre-QA)") only if all four criteria hold:
  - **L-1:** a `survey_reviews` row exists with `decision = 'ACCEPTED'`;
  - **L-2:** its `survey_capture_version` equals the survey's `capture_version`;
  - **L-3:** its `accepted_geometry` is not null;
  - **L-4:** its `decided_at` is earlier than the `0015` cut-over recorded when the
    migration runs. No fixed date is assumed.
- How `PR1_PRE_QA` is treated:
  - It is never displayed as QA-approved.
  - Nothing is back-dated, and no QA review row is created for it.
  - The marker is recorded additively, because PR1 survey decisions are final rows
    (OI-4).
- A PR1 `ACCEPTED` survey that is not yet registered, and passes L-1 to L-4, may complete
  registration on the PR1 path.
- A survey that fails any criterion:
  - needs explicit QA by a reviewer ≠ `surveys.assigned_surveyor_subject` before
    registration relies on it;
  - keeps its stored status (no remapping);
  - has its QA recorded as a separate append-only row;
  - is listed as an exception in the migration report. A failing survey behind an
    already `REGISTERED` parcel is listed for review only, and its parcel is untouched.
- Surveys in `SUBMITTED_FOR_REVIEW` when `0015` runs:
  - they keep that state and are not grandfathered;
  - they go through `QA_IN_REVIEW` → `QA_APPROVED` with a reviewer ≠
    `surveys.assigned_surveyor_subject` before registry acceptance;
  - no status mapping is applied.
- **Migration report for `0015`:** it counts the surveys passing and failing L-1 to L-4
  (each failure with survey id and failed criterion), counts the `SUBMITTED_FOR_REVIEW`
  surveys, and states how each exception is handled.
- QA tolerances are configurable synthetic values. Who may certify, and the tolerances
  themselves: **LEGAL VALIDATION REQUIRED**.
- Mobile shows `QA_RETURNED` feedback from the same API contract as the web workflow
  (shared code). Device behaviour stays `ANDROID NATIVE FIELD VALIDATION PENDING` /
  `IOS DEVICE VALIDATION PENDING` until actually run.
- A `QA_APPROVED` `RESURVEY` of a registered parcel can be the source of a W-07 boundary
  *proposal*. QA approval never changes registered geometry (ADR-0022 C-1, C-2).

## 5. W-03 Public notice and objections

```
Notice:    DRAFT → PUBLISHED → CLOSED → (EXTENDED → CLOSED) | WITHDRAWN
Objection: SUBMITTED → UNDER_REVIEW → UPHELD | DISMISSED | REFERRED_TO_DISPUTE | WITHDRAWN
```

- Duration: `workflow_settings` value per service type. **LEGAL VALIDATION REQUIRED** — no
  statutory period is assumed.
- The published notice shows a generalised parcel description (community, approximate
  area, notice reference); no owner name, coordinates or documents (ADR-0010 rules).
- Effect: an open objection blocks `PUBLIC_NOTICE → REGISTRY_DECISION_PENDING`; an upheld
  objection returns the application to UNDER_REVIEW or rejects it (officer choice, reason
  required); `REFERRED_TO_DISPUTE` opens W-04.
- Who may object (authenticated citizen only, or also unauthenticated public): decision D-07.

## 6. W-04 Dispute case

```
OPENED → TRIAGED → (MEDIATION ⇄ HEARING_SCHEDULED) → DECISION_RECORDED
       → (REFERRED_EXTERNALLY) → CLOSED  ;  any → WITHDRAWN (by complainant, before decision)
```

- Parties: complainant(s), respondent(s), affected parcels, affected rights.
- Opening a dispute may apply a dispute restriction (W-05) that blocks selected
  transactions; the restriction is released only through W-05.
- Decisions are recorded prototype outcomes with uploaded decision documents; the system
  never adjudicates (prompt §21). Appeal reference is a placeholder field.
- Full history: append-only `dispute_events`.

## 7. W-05 Restriction lifecycle

```
PROPOSED → ACTIVE → RELEASE_PENDING (MC) → RELEASED   ;   ACTIVE → EXPIRED (by date, job)
```

Each restriction records type (COURT, ADMINISTRATIVE, DISPUTE, MORTGAGE_LIEN placeholder,
GOVERNMENT_NOTICE placeholder), basis document, the transaction kinds it blocks, effective
and end dates. Released and expired restrictions remain in history.

**As implemented in PR2-M2 (record part only):** `ACTIVE → RELEASED`, no PROPOSED,
RELEASE_PENDING or EXPIRED state, no maker-checker (PR2-M4) and no blocking. A restriction
is a `land_rights` row of a restriction type (`RESTRICTION`, `COURT_RESTRICTION`,
`ADMINISTRATIVE_RESTRICTION`, `ENCUMBRANCE`, `MORTGAGE_LIEN`) with `restriction_details`
(basis COURT / ADMINISTRATIVE / MORTGAGE_LIEN / GOVERNMENT_NOTICE / OTHER, source authority
and reference, optional affected right on the same parcel, optional expiry date that nothing
acts on yet) and `enforcement = 'RECORDED_ONLY'`. Recorded with `restriction:apply` or
`restriction:manage`, released with `restriction:manage`. A DISPUTE basis waits for W-04.

## 8. W-06 Transfer v2

PR1 (kept): `SUBMITTED → UNDER_REVIEW → APPROVED | REJECTED`, `SUBMITTED → CANCELLED`.

PR2 (additive):

```
SUBMITTED → **AWAITING_RECIPIENT** → **RECIPIENT_ACCEPTED** | **RECIPIENT_DECLINED**
RECIPIENT_ACCEPTED → UNDER_REVIEW → **APPROVAL_PENDING** (MC) → APPROVED | REJECTED
```

Approval still runs the PR1 atomic close-and-open, transfer anchor, certificate
supersession and replacement certificate (ADR-0017), and adds the eligibility evaluation
(§12) and payment check. Partial shares, inheritance and multiple parties remain
**OUT OF PR2 / LEGAL VALIDATION REQUIRED** unless separately approved. ADR-0030.

## 9. W-07 Correction / rectification

```
REQUESTED → UNDER_REVIEW → APPROVAL_PENDING (MC) → APPLIED | REJECTED  ;  REQUESTED → WITHDRAWN
```

| Kind | Effect when APPLIED | Never |
|---|---|---|
| CLERICAL | New version of the descriptive field; previous value kept in history | Changes a holder, share or boundary |
| BOUNDARY | New parcel boundary version from a QA-approved survey (ADR-0022) | Overwrites the previous geometry |
| RIGHTS_HOLDER | Ends the incorrect right (`end_reason = CORRECTION`) and opens a corrected one | Is used for a change of ownership by agreement (that is a transfer) |

A material ownership change requested as CLERICAL is refused by the service (prompt §31).
Certificates affected by an applied correction are superseded and reissued through the
PR1 pipeline.

**BOUNDARY in PR2-M3 (ADR-0022 C-2, C-3): proposal only.**

- M3 implements `REQUESTED → UNDER_REVIEW` and `REJECTED` / `WITHDRAWN` for a boundary
  proposal built from a `QA_APPROVED` survey. It has no `APPROVAL_PENDING` and no
  `APPLIED`.
- The proposal stores its own geometry and geometry hash (`SHA-256/EWKB-NDR/SRID4326`).
  It is labelled "Proposed — not applied; the registered boundary is unchanged".
- `parcels.geometry`, `parcels.status`, `parcel_geometry_versions` and the registration
  anchor are not touched, and `parcels_05_guard` is not relaxed.
- In PR2-M3 the stored status of a `REGISTERED` parcel never changes, whether its anchor
  is confirmed or awaiting confirmation. The service has no such route, and the parcel
  guard refuses the change. A future lifecycle transition needs a separately authorized
  design and verification tests proving that existing registrations still verify
  (ADR-0022 C-5, OI-6; AC2-41).
- The proposal's source must be a QA-approved, registry-accepted `RESURVEY` of the
  registered parcel. **As implemented (PR2-M3 increment 2, ADR-0022 L-1):** the survey is
  assigned through a parcel-only resurvey case (`resurvey_cases`,
  `/api/v1/resurvey-cases`), so no application is fabricated and a case survey is never
  a registration basis. This resolved OI-9.
- Survey QA and proposal review are evidence. They are not the maker-checker approval.
- `APPROVAL_PENDING (MC) → APPLIED` for BOUNDARY needs:
  - maker-checker (W-12, PR2-M4) with checker ≠ maker;
  - the `BOUNDARY_VERSIONED` ledger event with verification of the changed live
    geometry (ADR-0028, PR2-M10);
  - both implemented and verified, and a milestone that implements the apply step
    (ADR-0022 OI-2).
- `boundary.correction` is mandatory and can never be configured off (OI-3 resolved
  2026-11-02, ADR-0023 A-4). The QA reviewer of the source survey can be neither its
  maker nor its checker (OI-7 resolved, A-5).
- PR2-M4 executes no BOUNDARY correction (A-11). Its CLERICAL corrections never change a
  certificate snapshot or an anchor payload (A-12), and its RIGHTS_HOLDER corrections
  exclude OWNERSHIP rights (A-13).
- The legal effect of a boundary correction and who may approve it:
  **LEGAL VALIDATION REQUIRED**.

## 10. W-08 Landholding group

```
Group:          PROPOSED → COMMUNITY_VERIFIED → ACTIVE → INACTIVE
Member:         ACTIVE → ENDED
Representative: NOMINATED → ACKNOWLEDGED → ACTIVE → ENDED   (history kept)
```

Consent and acknowledgement records are evidence attachments with who/when/what; no
statutory threshold is hard-coded (prompt §14). A citizen acts for a group only while an
`ACTIVE` representative record exists.

**As implemented in PR2-M2:** group `ACTIVE` on registration (no PROPOSED /
COMMUNITY_VERIFIED step; `community:verify` is not implemented; INACTIVE exists in the
database with no route). Member `ACTIVE → ENDED`. Representative `ACTIVE → ENDED` (no
NOMINATED / ACKNOWLEDGED step); a replacement ends the current PRIMARY and appoints the new
one in one transaction. Consent records are append-only evidence with response
ACKNOWLEDGED / CONSENTED / DECLINED and are never counted. Every change needs
`group:manage` in the group's jurisdiction and is audited. Citizens do not act for groups
yet (PR2-M7).

## 11. W-09 Fees and payments

```
Assessment: DRAFT → ISSUED (invoice reference) → PAID | PARTIALLY_PAID | WAIVED | CANCELLED
Attempt:    INITIATED → PENDING → CONFIRMED | FAILED | EXPIRED
Receipt:    ISSUED (immutable; reversal is a separate record)
Reconciliation run: OPEN → MATCHED | EXCEPTIONS
```

Methods: mock mobile money (adapter mode MOCK, labelled), bank reference, cashier/manual,
waiver/exemption (MC policy `fee.waiver`). No card data is ever accepted. Amounts and fee
items are synthetic configuration. **LEGAL VALIDATION REQUIRED** for every real fee.

## 12. Transaction eligibility (used by W-01, W-05, W-06, W-07)

A single service evaluates and persists a result; the decision row references it:

| Check | Result values |
|---|---|
| CURRENT_OWNERSHIP | PASS / FAIL |
| ACTIVE_DISPUTE | PASS / FAIL |
| COURT_RESTRICTION / ADMINISTRATIVE_RESTRICTION | PASS / FAIL |
| MORTGAGE_LIEN (placeholder) | PASS / FAIL / NOT_APPLICABLE |
| UNRESOLVED_OBJECTION | PASS / FAIL |
| PENDING_CORRECTION | PASS / FAIL |
| COMPETING_TRANSACTION | PASS / FAIL |
| CERTIFICATE_STATUS | PASS / FAIL |
| BLOCKCHAIN_INTEGRITY | PASS / FAIL / **UNAVAILABLE** |
| PAYMENT | PASS / FAIL / NOT_REQUIRED |

Overall: `ELIGIBLE` only when no check is FAIL or UNAVAILABLE. UNAVAILABLE is reported as
"cannot verify now", never as FAIL (UNAVAILABLE ≠ INVALID); it blocks completion the way PR1
transfer approval already refuses `NOT_ANCHORED` / `LEDGER_UNAVAILABLE`.

## 13. W-12 Maker-checker

```
PENDING → APPROVED (executes the action atomically) | REJECTED | CANCELLED (by maker) | EXPIRED
```

- The request stores the action, target, a canonical payload and its SHA-256; the checker
  approves exactly that payload. A changed target state (version mismatch) refuses
  execution and expires the request.
- Candidate policy keys (prompt §23): `registration.final`, `correction.ownership`,
  `transfer.sensitive`, `certificate.revoke`, `override.manual`, `restriction.release`,
  `boundary.correction`, plus `fee.waiver`, `config.change`, `integration.mode_change`.
- Default values in the seeded configuration: decision D-05.
- Accepted 2026-11-02 (ADR-0023 A-4 … A-9, P-2 … P-5): `boundary.correction` and
  `config.change` are mandatory; checker ≠ maker and no party acting on its own case,
  enforced in the service and by the database; checker eligibility re-read from
  PostgreSQL at decision time; a changed target version expires the request; keys added
  for `right:register`, `right:end`, `restriction:apply` and `certificate:reissue`;
  `override.manual` not implemented in PR2-M4. Built in increment M4-C, not before.

## 14. W-13 Tasks and SLA

```
Task: OPEN → ASSIGNED → IN_PROGRESS → COMPLETED | CANCELLED ; any open → ESCALATED (flag)
```

SLA policies per stage (screening, survey assignment, survey completion, technical
review, public notice, registration review, transfer review, dispute handling). Clocks
start, pause (waiting on citizen) and stop on workflow transitions. Breach detection runs
in the jobs worker. Values are configurable and labelled **not statutory**.

## 15. W-14 Document verification

`PENDING → VERIFIED | REJECTED | EXPIRED | REPLACED`, recorded as separate verification
rows (verifier, date, reason, notes); the original object and its SHA-256 are never
changed. VERIFIED means "checked by a prototype officer", not externally authenticated
(prompt §30).
