# ADR-0021 — Rights, interests and restrictions register

**Status:** Proposed (PR2-M0, 2026-10-26). Decision due before PR2-M2 implementation.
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
