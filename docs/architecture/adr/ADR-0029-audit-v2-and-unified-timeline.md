# ADR-0029 — Audit v2 context and the unified parcel / case timeline

**Status:** **Partially accepted** (PR2-M1 start, 2026-10-26): decision items 1 (M1 subset,
see below), 2 and 4 (without `investigation:export`) are Accepted. The PR2-M2 audit slice
(below) is Accepted at PR2-M2 start (2026-10-26). Item 3 (unified
timeline), the `case_id`, `session_ref_hash` and `client_ip_hash` columns and the export
package remain **Proposed** (due before PR2-M4 / PR2-M8). Proposed at PR2-M0.
The PR2-M3 slices (below) are Accepted: increment 1 per the owner's PR2-M3 instruction,
increment 2 with the owner's closure of PR2-M3 (2026-11-02). Item 3 for the **staff**
timeline and the `case_id` column are Accepted for PR2-M4 (decision package 2026-11-02,
below); the citizen timeline, `session_ref_hash`, `client_ip_hash` and the export package
remain **Proposed**.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0014, ADR-0018, ADR-0019, ADR-0023.

## Context

PR1 `audit_events` (append-only, `sl_forbid_mutation`) records actor subject, roles,
action, outcome, resource, application, correlation id and details (≤ 4000 chars), written
in-transaction (`record`) or after rollback (`record_outside`). Domain histories exist
separately (`application_events`, `ownership_history`, `ownership_transfer_events`,
`certificate_events`, `blockchain_transactions`, `certificate_verifications`). There is no
audit read API and no unified timeline.

## Proposed decision

1. **Additive audit columns** (nullable, so PR1 rows stay valid): `actor_user_id`,
   `actor_organization_id`, `actor_permission`, `jurisdiction_district_id`, `case_id`,
   `previous_state`, `new_state`, `session_ref_hash`, `client_ip_hash` (HMAC, as PR1 does
   for public verification lookups; no raw IP). New `resource_type` values per milestone.
2. **Append-only remains absolute**; no admin path edits or deletes audit rows.
3. **Unified timeline** is a read model, not a new source of truth: a SQL view/union over
   the domain histories plus new PR2 event tables, keyed by case and parcel, ordered by
   time, each entry typed and linked to its source row. Per-audience redaction: citizens
   see their own case events without staff notes or other parties' personal data; public
   sees none.
4. **Audit read API** with `audit:view_district` / `audit:view_national` / `audit:read`,
   jurisdiction-filtered in SQL, paginated; `investigation:export` produces a hashed export
   package and is itself audited (maker-checker optional).

## Accepted PR2-M1 audit boundaries

- **Columns added in PR2-M1** (all nullable, PR1 rows untouched): `actor_user_id`,
  `actor_organization_id`, `actor_permission`, `jurisdiction_district_id`,
  `previous_state`, `new_state` (bounded JSON). `case_id` waits for the `cases` table
  (PR2-M4); `session_ref_hash` and `client_ip_hash` wait for a reviewed source of session
  and client data (the API sits behind the web BFF, so its peer address is not the user's).
- **Append-only is unchanged:** the existing `sl_forbid_mutation` trigger covers the new
  columns. No endpoint edits or deletes an audit row.
- **What is audited in PR2-M1:** every jurisdiction or permission denial on a staff
  endpoint (`DENIED`, with the permission and the resolved district), every account,
  role, membership, scope and grant change with its previous and new state, and the
  identity seed (actor `system`).
- **Audit read API (M1 part of item 4):** read-only, paginated, newest first, filtered in
  SQL by the caller's scope for `audit:read`, `audit:view_district` or
  `audit:view_national`. A PR1 row without `jurisdiction_district_id` takes its district
  from its application, else it is visible to national scope only. Details are returned as
  stored (they never contain document contents or tokens). No export in PR2-M1.

## Accepted PR2-M2 audit slice

Only this slice is accepted at PR2-M2; nothing else in this ADR is widened.

- **New resource types:** `LANDHOLDING_GROUP`, `GROUP_MEMBER`, `GROUP_REPRESENTATIVE`,
  `GROUP_CONSENT`, `LAND_RIGHT`, `RESTRICTION`, `PARCEL_CLASSIFICATION`.
- **Audited changes**, each with the M1 v2 context (actor account, permission, resolved
  district, previous and new state, correlation id): `LANDHOLDING_GROUP_CREATED`,
  `GROUP_MEMBER_ADDED`, `GROUP_MEMBER_ENDED`, `GROUP_REPRESENTATIVE_APPOINTED`,
  `GROUP_REPRESENTATIVE_ENDED`, `GROUP_CONSENT_RECORDED`, `LAND_RIGHT_CREATED`,
  `LAND_RIGHT_ENDED`, `RESTRICTION_RECORDED`, `RESTRICTION_RELEASED`,
  `PARCEL_CLASSIFICATION_SET`. Refusals are audited as before (`DENIED`, `CONFLICT`,
  `PRECONDITION_FAILED`).
- PR1-linked `OWNERSHIP` rights are opened and ended by the database together with the
  PR1 interest; the PR1 action that caused the change (registration approval, transfer
  approval) keeps its own audit row, and `land_right_events` records the right's history.
- No personal data beyond what the M1 audit already stores: group and right references,
  codes and ids, never member names.

## PR2-M3 audit slice (additive decision log)

The text above is unchanged. Recorded at PR2-M3:

- **Increment 1 (accepted per the owner's PR2-M3 instruction):** resource type
  `SURVEY_QA`; actions `SURVEY_QA_QUEUE_VIEWED`, `SURVEY_QA_OPENED`, `SURVEY_QA_STARTED`,
  `SURVEY_QA_APPROVED`, `SURVEY_QA_RETURNED`, with the M1 v2 context.
- **Increment 2 (implemented 2026-10-29, committed in `e3e9d83`; accepted with the owner's
  closure of PR2-M3 on 2026-11-02):**
  resource types `RESURVEY_CASE`, `BOUNDARY_CORRECTION`, `FIELD_EVIDENCE` (legacy QA uses
  `SURVEY_QA`); actions `SURVEY_QA_LEGACY_APPROVED`, `SURVEY_QA_LEGACY_NOT_APPROVED`,
  `RESURVEY_CASE_CREATED`, `RESURVEY_CASE_VIEWED`, `RESURVEY_SURVEY_ASSIGNED`,
  `RESURVEY_SURVEY_ACCEPTED`, `RESURVEY_SURVEY_REJECTED`,
  `RESURVEY_SURVEY_CORRECTION_REQUESTED`, `RESURVEY_CASE_CLOSED`,
  `BOUNDARY_PROPOSAL_REQUESTED`, `BOUNDARY_PROPOSAL_VIEWED`,
  `BOUNDARY_PROPOSAL_START_REVIEW`, `BOUNDARY_PROPOSAL_REJECT`,
  `BOUNDARY_PROPOSAL_WITHDRAW`, `BOUNDARY_PROPOSAL_NOTE_ADDED`,
  `FIELD_EVIDENCE_RECORDED`, `FIELD_EVIDENCE_SUPERSEDED`,
  `FIELD_EVIDENCE_ACCESS_GRANTED`, `GIS_WORKSPACE_VIEWED`, `GIS_EXPORTED`; guard-level
  refusal actions `RESURVEY_SURVEY_DECIDED`, `BOUNDARY_PROPOSAL_REVIEWED`,
  `BOUNDARY_PROPOSAL_WITHDRAWN`. Refusals are audited as before. Details carry references, codes, hashes and ids only (never party
  names or file contents). Integrity check `m3_record_without_audit` proves every case,
  proposal and evidence item has its creation event.

## Consequences

- Audit completeness becomes a security gate at each milestone (prompt §60); the
  integrity check gains "state change without audit" invariants for new tables.

## PR2-M4 acceptance (decision package, 2026-11-02)

Only this part is accepted for PR2-M4; nothing else in this ADR is widened.

- **Staff timeline (item 3, staff audience):** a redacted, read-only SQL read model over
  the existing domain histories and the new PR2-M4 event tables (ADR-0023 A-16). It is
  not a source of truth and writes nothing. Staff notes are shown only to staff whose
  scope covers the record; personal data of other parties is not added. Implemented in
  increment M4-B.
- **`case_id`:** the nullable audit column arrives with the `cases` table (M4-B); PR1
  rows stay valid.
- Still **Proposed:** the citizen timeline (PR2-M7), `session_ref_hash`,
  `client_ip_hash` and the export package (PR2-M8).
