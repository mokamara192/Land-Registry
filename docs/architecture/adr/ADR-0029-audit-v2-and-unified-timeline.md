# ADR-0029 — Audit v2 context and the unified parcel / case timeline

**Status:** Proposed (PR2-M0, 2026-10-26). Audit columns due before PR2-M1; timeline due
before PR2-M4.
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

## Consequences

- Audit completeness becomes a security gate at each milestone (prompt §60); the
  integrity check gains "state change without audit" invariants for new tables.
