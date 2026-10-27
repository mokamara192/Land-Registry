# ADR-0021 — Rights, interests and restrictions register

**Status:** **Accepted — Option A** for PR2-M2 (2026-10-26), with the clarifications in
"Acceptance clarifications (PR2-M2)" below. Proposed at PR2-M0.
**Deciders:** PR2 project team; approver.
**Relates to:** ADR-0003, ADR-0007, ADR-0016, ADR-0017, ADR-0020, ADR-0024, ADR-0028.

> **PROTOTYPE.** Right types, their legal effect, priority between rights, mortgage and
> easement rules: **LEGAL VALIDATION REQUIRED**. Mortgage/lien, easement and government
> acquisition notice are **placeholder frameworks** only.

## Context

PR1's register is ownership-centric: `ownership_interests` (six interest types, shares,
insert-or-close only, append-only `ownership_history`, deferred share-limit trigger) is
referenced by registration anchors (ownership state hash), transfers
(`from_interest_id`, `to_ownership_state_ref`), certificate snapshots and
`ops/integrity_check.py`. Ledger scan currently verifies 70 registrations, 46 certificates
and 16 transfers against those rows. Any change that rewrites or re-identifies them would
break verification of existing anchors.

PR2 needs ownership, family/community ownership, occupancy/use, leasehold, restriction,
encumbrance, mortgage/lien and easement placeholders, court restriction and government
notice placeholder — each with immutable id, parcel, holder, type, status, dates, source
document, creator, approval reference and history (prompt §15).

## Proposed decision (Option A, recommended)

1. **New supertype table `land_rights`** for every right in PR2: `right_ref`, parcel,
   holder (ADR-0020 kinds), `right_type_code`, status (`PENDING`, `ACTIVE`, `ENDED`,
   `CANCELLED`), effective/end dates, share (nullable), source document, approval reference
   (maker-checker request or decision row), created by, end reason.
2. **`right_types` reference table**, configurable: code, category (`OWNERSHIP`,
   `OCCUPANCY_USE`, `LEASEHOLD`, `RESTRICTION`, `ENCUMBRANCE`, `MORTGAGE_LIEN`, `EASEMENT`,
   `STATE_NOTICE`), `is_placeholder`, `blocks_transactions` default set, legal-effect note.
3. **`land_right_events`** append-only history (OPENED, ACTIVATED, ENDED, CANCELLED,
   CORRECTED_BY, SUPERSEDED_BY), plus the existing `sl_forbid_mutation` protection.
4. **PR1 ownership stays authoritative for ownership interests.** Every PR1
   `ownership_interests` row gets a linked `land_rights` row (category OWNERSHIP,
   `ownership_interest_id` unique FK) by backfill; PR1 rows are not modified. New
   person/institution ownership writes both rows in one transaction; a constraint trigger
   keeps the pair consistent; `integrity_check` gains invariants for it. Group ownership
   exists only in `land_rights`.
5. **Restrictions** are rights of category `RESTRICTION`/`ENCUMBRANCE` with a
   `restriction_details` row (basis: COURT, ADMINISTRATIVE, DISPUTE, MORTGAGE_LIEN,
   GOVERNMENT_NOTICE; blocked transaction kinds; expiry). Lifecycle W-05.
6. **No deletion, no edit**: rights are opened, ended or cancelled; corrections end one
   right and open another (W-07).

## Alternatives considered

| Option | Why not |
|---|---|
| B: widen `ownership_interests` into the general register | Its CHECKs, share trigger and unique indexes encode freehold ownership semantics; widening them risks the invariants PR1 anchors and certificates depend on |
| C: new `land_rights` replaces `ownership_interests` (copy with same UUIDs, old table frozen) | Two sources of truth during migration; transfer and certificate code paths rewritten; high regression risk for no PR2 benefit |

## Consequences

- PR1 anchors, certificates and transfers remain byte-for-byte verifiable (AC2-30).
- Two tables for ownership-type rights until a future consolidation (recorded limitation).
- Certificates (ADR-0016) keep their snapshot schemas; a PR2 certificate snapshot that lists
  restrictions or group holders needs a new snapshot schema version (decided in PR2-M10).
- New ledger events RIGHT_REGISTERED / RIGHT_ENDED / RESTRICTION_* (ADR-0028).

## Acceptance clarifications (PR2-M2)

- **Option A is accepted.** `ownership_interests` remains the PR1-compatible ownership model
  and the source for PR1 registration, transfer, certificate and anchor logic. It is not
  deleted, replaced, widened or rewritten. `land_rights` is the extensible PR2 rights
  abstraction.
- **Link, not copy-and-switch.** Every `ownership_interests` row has exactly one
  `land_rights` row of right type `OWNERSHIP` with `source_ownership_interest_id` set
  (unique). Migration 0014 backfills the existing rows; afterwards a trigger on
  `ownership_interests` (AFTER INSERT, and AFTER UPDATE when an interest closes) opens or
  ends the linked right in the same transaction as the PR1 write. PR1 service code is not
  changed. The `land_rights` guard refuses a linked row that disagrees with its PR1 source,
  and refuses to end a linked right while its PR1 interest is still current.
- `OWNERSHIP` is reserved for PR1-linked rows. Group-held ownership uses
  `FAMILY_COMMUNITY_OWNERSHIP` and exists only in `land_rights`.
- **Holder:** exactly one of person, institution or landholding group, or none for a right
  type whose holder rule is `OPTIONAL` (restrictions). Enforced by CHECK and trigger.
- **Status:** `ACTIVE`, `ENDED` (non-restriction) or `RELEASED` (restriction). Only
  `ACTIVE` → `ENDED`/`RELEASED`; no edit, reopen or delete. History is written by the
  database into `land_right_events`.
- **Restrictions are recorded only.** Each restriction carries `restriction_details` with
  `enforcement = 'RECORDED_ONLY'`. Nothing in PR2-M2 blocks a transaction because of a
  restriction; that is PR2-M5 (ADR-0024).
- **Not in PR2-M2:** maker-checker on `right:register` and `restriction:release` (PR2-M4),
  certificate v2 (PR2-M10), ledger events for rights (PR2-M10), transfer of non-PR1 rights.
- Right types, their legal effect, priority between rights and between encumbrances,
  mortgage / lien, easement and customary-right effects, and the legal force of a
  restriction: **LEGAL VALIDATION REQUIRED**.
