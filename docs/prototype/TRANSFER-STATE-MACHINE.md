# Ownership transfer state machine (PR1-M9)

Two separate state machines. The workflow state belongs to `ownership_transfers.status`;
the ledger delivery state belongs to `transfer_anchors.status`. Neither is derived from the
other, and neither is ever edited to "agree" with the other.

## Workflow (`ownership_transfers.status`)

```
            cancel (owner)
SUBMITTED ───────────────▶ CANCELLED
    │  │
    │  └──── reject (officer) ─────────────▶ REJECTED
    │ start-review (officer)
    ▼
UNDER_REVIEW ── reject (officer) ──────────▶ REJECTED
    │
    └── approve (officer) ─────────────────▶ APPROVED
```

| Rule | Enforced by |
|---|---|
| Insert only as `SUBMITTED`, from the current sole interest of a REGISTERED parcel | `sl_ownership_transfers_insert_guard` |
| One SUBMITTED/UNDER_REVIEW transfer per parcel | `ownership_transfers_one_active_per_parcel` |
| Request snapshot, parties, share and notes immutable | `sl_ownership_transfers_guard` |
| Only the transitions above; terminal states frozen; `version` + 1 on every change | `sl_ownership_transfers_guard` + optimistic `expected_version` |
| `APPROVED` requires: the old interest closed by this transfer, the new interest current with `transfer_id`, an APPROVED decision | `sl_ownership_transfers_guard` |
| `REJECTED` requires a decision with a reason | guard + service |
| Cancel only by the requester, only while SUBMITTED | service (`transfer_not_cancellable`, BOLA → 404) |
| Officer is neither requester nor recipient | service (`officer_forbidden`) |

There is no `DRAFT` row: the "review before submit" step is client-side and nothing is
stored until the owner submits.

## Ledger delivery (`transfer_anchors.status`)

`NOT_ANCHORED` (no row) → `PENDING` → `SUBMITTED` → `ANCHORED`, with `FAILED_RETRYABLE`
(re-claimed after back-off) and `FAILED_PERMANENT` (conflict, invalid snapshot, exhausted
retries; only an explicit officer/administrator retry re-queues it). A row can be created
only for an APPROVED transfer.

## Verification results

`MATCH`, `MISMATCH`, `NOT_ANCHORED`, `ANCHOR_NOT_FOUND`, `LEDGER_UNAVAILABLE`.
`LEDGER_UNAVAILABLE` is not `MISMATCH`: it is never a finding of invalidity.

## Events (`ownership_transfer_events`, append-only)

`SUBMITTED`, `REVIEW_STARTED`, `CANCELLED`, `REJECTED`, `APPROVED`,
`PREVIOUS_OWNERSHIP_CLOSED`, `NEW_OWNERSHIP_CREATED`, `CERTIFICATE_SUPERSEDED`,
`ANCHOR_REQUESTED`, `ANCHOR_RETRY_REQUESTED`, `ANCHORED`, `ANCHOR_FAILED`,
`ANCHOR_CONFLICT`, `VERIFICATION_MISMATCH`, `REPLACEMENT_REQUESTED`, `REPLACEMENT_ISSUED`.

Audit (`audit_events`, resource type `OWNERSHIP_TRANSFER`/`OWNERSHIP`/`CERTIFICATE`):
`TRANSFER_REQUESTED`, `TRANSFER_REVIEW_STARTED`, `TRANSFER_CANCELLED`, `TRANSFER_REJECTED`,
`TRANSFER_APPROVED`, `OWNERSHIP_CLOSED`, `OWNERSHIP_CREATED`, `CERTIFICATE_SUPERSEDED`,
`TRANSFER_ANCHOR_REQUESTED`, `TRANSFER_ANCHORED`, `TRANSFER_ANCHOR_ATTEMPT_FAILED`,
`TRANSFER_ANCHOR_RETRY_REQUESTED`, `TRANSFER_VERIFICATION_PERFORMED`,
`TRANSFER_REPLACEMENT_CERTIFICATE_REQUESTED`, `TRANSFER_REPLACEMENT_CERTIFICATE_ISSUED`,
`TRANSFER_RECIPIENT_RESOLVED`, `TRANSFER_ACCESS_DENIED`. Refusals (unauthorised, stale,
not eligible, rate-limited) are recorded under the attempted action with outcome
`DENIED`/`FAILED`; replays with outcome `REPLAYED`.
