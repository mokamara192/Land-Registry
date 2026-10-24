# PR1-M6 officer review, survey acceptance and prototype registration

**Status: PR1-M6 COMPLETE.** Evidence: `PR1-M6-COMPLETION.md`. Decision record: ADR-0014.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** Officer decisions are prototype
> workflow records. A `REGISTERED` parcel is a synthetic prototype record issued under the
> label "SL-DLRBVP Prototype Registry Authority", not a Sierra Leone land title. It is
> `NOT_ANCHORED` on any blockchain until PR1-M7. No certificate, QR code or transfer exists
> in M6. The states below are a prototype administrative workflow, not statutory
> registration stages. **LEGAL VALIDATION REQUIRED.**

## Scope boundary

M6 lets a land officer review submitted applications and their survey evidence, accept,
reject or request correction of a survey, and approve or reject registration. Approval
creates the registered parcel, the initial ownership interest and their history in one
database transaction. M6 does **not** implement Fabric anchoring (M7), certificates or
public verification (M8), or transfers (M9).

## Application states

```text
DRAFT ⇄ READY_FOR_SUBMISSION → SUBMITTED → UNDER_REVIEW ⇄ SURVEY_CORRECTION_REQUESTED
                                    │            │  ▲                 │
                                    │            │  └ survey rejected │
                                    │            └──→ SURVEY_ACCEPTED ←┘
                                    │                     │
                                    └──────→ REJECTED ←───┤ (also from UNDER_REVIEW,
                                                          │  SURVEY_CORRECTION_REQUESTED)
                                                          └──→ REGISTERED
```

| Action | From | To | Capabilities (all required) | Reason |
|---|---|---|---|---|
| `REVIEW_STARTED` | SUBMITTED | UNDER_REVIEW | `application:review` | — |
| `SURVEY_ACCEPTED` | UNDER_REVIEW, SURVEY_CORRECTION_REQUESTED | SURVEY_ACCEPTED | `survey:review` | — |
| `SURVEY_CORRECTION_REQUESTED` | same | SURVEY_CORRECTION_REQUESTED | `survey:review` | required |
| `SURVEY_REJECTED` | same | UNDER_REVIEW | `survey:review` | required |
| `REGISTRATION_APPROVED` | SURVEY_ACCEPTED | REGISTERED | `application:approve` + `parcel:register` + `ownership:register` | — |
| `REGISTRATION_REJECTED` | SUBMITTED, UNDER_REVIEW, SURVEY_CORRECTION_REQUESTED, SURVEY_ACCEPTED | REJECTED | `application:reject` | required, shown to the citizen |

`REGISTERED` and `REJECTED` are terminal. The matrix is defined once in
`app/services/workflow.py` and enforced independently by the database guard
`sl_application_guard` (migration 0009); `tests/test_review_rules.py` asserts they agree.

**Mapping of the requested state names.** "Registration under review" is
`SURVEY_ACCEPTED` (the case awaits the registration decision). "Approved for registration"
is deliberately not a resting state: approval and registration happen in the same
transaction, so a case can never be approved but unregistered.

**Citizen edit lock.** Citizen editing is an explicit allow-list: only `DRAFT` and
`READY_FOR_SUBMISSION` are editable (API service, database guard and the mobile
`isCitizenEditable` helper). Every later state freezes citizen fields, the submission
snapshot and documents. Corrections are survey corrections, not citizen edits. Citizens
see simple labels (`statusLabel`), the registered parcel reference and, for a rejection,
the officer's reason. Internal notes never reach the citizen.

## Survey states and the correction boundary

A survey takes exactly one decision, and only from `SUBMITTED_FOR_REVIEW`:
`ACCEPTED`, `REJECTED` or `CORRECTION_REQUESTED`. Decided surveys are final; their points,
photos and geometry are immutable (`sl_surveys_m5_guard`, `sl_survey_photo_guard`). A
decision requires a matching `survey_reviews` row recorded at the same capture version.

A correction never reopens the submitted revision. The API creates a successor survey
(`version + 1`, `supersedes_survey_id`, same surveyor, instructions
`CORRECTION REQUESTED (revision n): <reason>`) which goes through the normal M5 capture
path. At most one accepted survey exists per application, and lineage is linear (one
successor per survey).

**Survey assignment guard** (`POST /api/v1/surveys` with an application): the API locks
the application, then refuses a missing application (422 `reference_not_found`), a status
other than SUBMITTED / UNDER_REVIEW / SURVEY_CORRECTION_REQUESTED (409
`review_state_invalid`), a stale optional `expectedApplicationVersion` (409
`review_version_conflict`), and a second open survey (409 `survey_already_assigned`).

## Geometry promotion

The browser never supplies geometry, area, a parcel reference or an owner.

1. Survey acceptance copies `surveys.draft_geometry` into `survey_reviews.accepted_geometry`
   **in SQL**, after a live PostGIS validation (validity, zone, conflicts). Area and
   perimeter are measured in EPSG:32628.
2. Approval re-runs the full PostGIS conflict check at registration time (duplicate,
   overlap, containment refuse; touching is allowed; out-of-zone fails validation), then
   inserts the parcel by copying `accepted_geometry` **in SQL** (`ST_Multi`). The parcels
   overlap trigger is the final backstop.

## Registration transaction

`approve-registration` runs in one transaction:

1. lock the application row, then the accepted survey, then take
   `pg_advisory_xact_lock(hashtext('sl_dlrbvp.parcels.spatial'))`, the same key the
   parcel overlap trigger uses, so no concurrent parcel can slip in after the check;
2. re-check preconditions: survey `NEW_REGISTRATION`, no target parcel, linked to this
   application, an active `PROOF_OF_CLAIM` document, a district, separation of duties
   (officer is neither applicant nor surveyor);
3. re-run validation and the conflict check;
4. insert the `REGISTERED` parcel (`ledger_status = NOT_ANCHORED`, registration provenance
   immutable via `parcels_06_registration_guard`);
5. insert the `registration_decisions` row;
6. `SET CONSTRAINTS ownership_interests_share_total IMMEDIATE`, then insert one whole-share
   interest for the applicant person (`source_event = INITIAL_REGISTRATION`, linked to the
   decision); `ownership_history` is written by trigger;
7. move the application to `REGISTERED` with `registered_parcel_id`, write the transition
   event plus `PARCEL_REGISTERED` and `OWNERSHIP_REGISTERED`, a citizen notification
   record and the audit row.

Any failure rolls back everything. Rejection writes only the decision, the transition, the
notification and the audit row; it creates no parcel or ownership.

**Initial ownership.** One whole-share interest for the single M4 applicant.
`interestType` ∈ `FREEHOLD_SOLE`, `LEASEHOLD`, `CUSTOMARY` (placeholder vocabulary,
**LEGAL VALIDATION REQUIRED**). Multi-party initial ownership is not supported because M4
records one applicant; fractional-share rules stay enforced and tested at the database.

## Concurrency and idempotency

Every decision carries the version(s) the officer reviewed (`expectedVersion`, or
`expectedApplicationVersion` + `expectedSurveyVersion`) and an `Idempotency-Key`. The key
and a SHA-256 of the canonical request are stored on the decision row (`survey_reviews`
unique per survey, `registration_decisions` unique per application):

| Retry | Result |
|---|---|
| same key, same request | replay of the original result (even if versions are now stale) |
| same key, different request | 409 `idempotency_key_reused` |
| different key after a decision | 409 `survey_already_decided` / `registration_already_completed` |
| stale version, new key | 409 `review_version_conflict` / `survey_version_conflict` |

## History and audit (ADR-0014)

Every post-submission status change writes a transition row to `application_events`
(`from_status`, `to_status`, `actor_capability`, `reason`, related survey/parcel); a
deferred constraint trigger refuses to commit a status change without one. Officer
requests write `audit_events` rows: successes inside the decision transaction, refusals
(DENIED, CONFLICT, PRECONDITION_FAILED) in a separate transaction so they survive the
rollback.

## Officer web portal

Next.js server components under `/officer`: `queue`, `applications/[id]`, `surveys/[id]`,
`parcels/[id]`. Decisions are plain HTML form POSTs to route handlers that check
Origin / `Sec-Fetch-Site` (CSRF), require a portal session, forward only contract fields
plus a server-generated idempotency key, and redirect back with an outcome **code** from a
fixed vocabulary. Which forms appear is driven only by the API's `allowedActions`; the API
re-authorises every call. The boundary map is a server-rendered inline SVG with a text
legend; it is illustrative and the PostGIS result shown beside it is authoritative.
Evidence downloads redirect to short-lived private grants issued by the API; tokens never
reach the browser. The officer workflow is web-only; it is not duplicated in mobile.

## Known limitations

- **Seed documents are metadata only.** No object exists in storage for the seeded
  `PROOF_OF_CLAIM` documents, so an officer download of a seeded document returns 503
  `evidence_unavailable`. API-created cases have real objects.
- **Seeded validation reports** say `spatialStatus: NOT_EVALUATED`: the seed does not run
  the validation pipeline. Seeded decisions have no `audit_events` rows.
- **District scope is not enforced.** `district_admin` may view the queue and cases in
  every district and cannot decide. Officer-to-district assignment does not exist in PR1.
- **Open surveys on rejection.** Rejecting registration leaves any open survey assignment
  as it is; it is not cancelled automatically.
- **Survey assignment by Keycloak subject.** The portal asks for the surveyor's subject id
  because no local user directory exists in PR1.
- **No Fabric, certificate, QR or transfer.** `ledger_status` is constrained to
  `NOT_ANCHORED` until M7 widens it with its own migration.
- `ANDROID NATIVE FIELD VALIDATION PENDING` and `IOS DEVICE VALIDATION PENDING` still apply
  to the mobile citizen status changes in M6.
