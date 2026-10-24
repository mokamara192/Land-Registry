# ADR-0014 — Review workflow history in `application_events`, domain audit in `audit_events`

**Status:** Accepted (approved 2026-10-24 with the PR1-M6 closure, subject to the
registration boundaries in Decision 3)
**Date:** 2026-10-24 · **Milestone:** PR1-M6

## Context

PR1-M6 adds officer decisions (start review, survey accept / correct / reject,
registration approve / reject). Each decision needs:

1. **Workflow history**: an append-only record of every application state change
   (from, to, who, which capability, why), which cannot be skipped.
2. **Audit**: a record of every officer request, including refused ones (403, stale
   version, conflict), with enough context to investigate misuse. Refusals often name
   resources the caller cannot see or that do not exist.

M4 already has an append-only `application_events` table (citizen lifecycle events).
Before M6 the API logged authorisation denials to the structured log only (M2 note in
`security.py`: "becomes an audit_logs row"). M6 spec §11 asked that existing history and
audit structures be extended rather than duplicated.

## Decision

**1. Workflow history extends `application_events` (no new history table).** Migration
0009 adds `from_status`, `to_status`, `actor_capability`, `reason`, `survey_id`,
`parcel_id` and `txid` (default `txid_current()`). Pre-0009 rows keep NULL; no historical
row is rewritten. A transition row uses the action itself as `event_type`, so one row is
both the lifecycle event and the history record.

A `DEFERRABLE INITIALLY DEFERRED` constraint trigger
(`registration_applications_history_required`, reported constraint name
`application_status_history_required`) refuses to commit any post-submission status
change that has no transition row with matching from/to in the same transaction. The
history cannot be skipped by any writer, including future code and the seed.

**2. Domain audit is a new append-only `audit_events` table** with no foreign keys. It
records actor subject and roles, action, outcome (`SUCCESS`, `DENIED`, `CONFLICT`,
`REPLAYED`, `PRECONDITION_FAILED`, `FAILED`), resource type and id, the related
application, and bounded JSON details (≤ 4000 chars, never personal data or tokens).
Successful decisions write their audit row inside the decision transaction. Refusals are
written in a separate short transaction, so the refusal is recorded even though the
decision rolled back.

No foreign keys is deliberate: a denied request for a guessed or non-existent id must
still be recorded. The trade-off is that `resource_id` is not referentially checked.

**3. Registration boundaries this ADR is accepted with.** History and audit record a
registration that must keep these properties (design detail in `PR1-M6-WORKFLOW.md`):

- The accepted survey geometry (`survey_reviews.accepted_geometry`, copied in SQL from the
  submitted survey) is the only source of authoritative parcel geometry; no client
  supplies geometry, area, parcel reference, owner or status.
- The PostGIS conflict check is mandatory again at registration time, under the parcel
  spatial advisory lock.
- Registration is one transaction across the decision, the `REGISTERED` parcel, the
  initial ownership interest, ownership history, the application link, the workflow
  transition/history events and the success audit row. Any failure rolls all of them
  back; the refusal itself is then audited in its own transaction.
- Retries and concurrent requests are idempotent (expected versions, `Idempotency-Key`
  plus request SHA-256 on the decision row, one decision and one parcel per application)
  and cannot duplicate authoritative records.
- PR1 initial ownership is single-applicant only, a documented prototype limitation.
  **LEGAL VALIDATION REQUIRED.**
- A successful M6 registration leaves `ledger_status = NOT_ANCHORED`. M6 performs no
  Fabric transaction, certificate or QR generation, or ownership transfer.
- Survey decisions, registration decisions, workflow history and audit records are
  immutable (append-only) and auditable.
- District scoping is **not yet enforced** in PR1 and stays explicitly documented as such.

## Consequences

- One history source for citizen and officer events; the officer UI and citizen API read
  the same table.
- The deferred trigger makes "status changed without history" impossible to commit,
  tested in `tests/db/test_m6_review_constraints.py::TestWorkflowHistoryRequired`.
- `audit_events` scope in PR1-M6 is the officer review surface. Extending it to every
  M2–M5 denial path (citizen, surveyor, GIS) is not done in M6 and stays a later item
  (M0 plan D-14, "M3→M9").
- Seeded fixtures (`app.db.seed`) write transition rows but no audit rows, because they
  are not API actions.
- Both tables are append-only (`sl_forbid_mutation`). Retention and archival are not
  designed in PR1. **LEGAL VALIDATION REQUIRED** for any statutory retention period.

## Alternatives considered

- **A separate `application_status_history` table.** Drafted first, then dropped: it
  duplicated `application_events` and would have split one case history across two
  tables.
- **Audit rows with foreign keys.** Rejected: would make denials of non-existent ids
  unrecordable, which are exactly the probes worth seeing.
- **Structured logs only.** Rejected for decisions: logs are not queryable per case by
  the officer UI and are not transactionally tied to the decision.
