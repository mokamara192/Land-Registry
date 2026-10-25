# Ownership history preservation (PR1-M9)

Ownership is never overwritten. Each interest is a row in `ownership_interests`; a
transfer closes one row and opens another in the same transaction.

| Rule | Enforced by |
|---|---|
| Interests are never deleted | `sl_ownership_interests_guard` (M3/M6, unchanged) |
| An interest may only be closed (`is_current` true → false, `end_date`, `closed_by_subject`); identity, party, type, share, start date, source and decision are immutable; no reopening | `sl_ownership_interests_guard` (unchanged) |
| A transfer-created interest (`transfer_id`) must match a transfer UNDER_REVIEW for this parcel, recipient, type and share | `sl_ownership_interests_transfer_guard` (M9) |
| A transfer-closed interest (`closed_by_transfer_id`, `end_reason = TRANSFER`) must be the `from_interest_id` of a transfer UNDER_REVIEW | same |
| `transfer_id` is immutable; at most one interest per transfer is created and one closed | trigger + unique indexes |
| Current freehold shares ≤ 1 per parcel | `ownership_interests_share_total` (deferred; set IMMEDIATE during approval) |
| Every open/close is logged | `ownership_history` (append-only, written by trigger: `INTEREST_OPENED`, `INTEREST_CLOSED`) |

`end_reason`: `TRANSFER` (M9), `CORRECTION`, `SEED`. `source_event` of a new interest is
`TRANSFER`; its `registration_decision_id` is NULL.

## Ownership state references

| State | Reference |
|---|---|
| After registration | `osr:v1:<registration_decision_id>` |
| After a transfer | `osr:v1:<transfer_id>` |

The current state is derived from the single current interest
(`ParcelOwnership.current_state_ref`). A transfer request stores the state it expects;
both the request and the approval refuse a different current state (`transfer_stale`).

## Reading the chronology

`GET /api/v1/parcels/{id}/transfers` (officer/administrator) returns every interest,
oldest first, with `transferRef`, `closedByTransferRef` and `endReason`. The M7
registration anchor still verifies after any number of transfers: it is rebuilt from the
interests linked to the registration decision, whose recorded facts never change.
