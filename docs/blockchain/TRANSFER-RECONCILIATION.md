# Transfer anchoring: retry, reconciliation and recovery (PR1-M9)

Same model as the M7 registration anchors ([RETRY-RECONCILIATION.md](RETRY-RECONCILIATION.md))
and M8 certificate commitments, applied to `transfer_anchors`.

## Rules

- **No database transaction ever waits for Fabric.** The approval transaction only inserts
  a `PENDING` anchor with the frozen canonical snapshot.
- **Reconcile first, every attempt.** A worker leases the row (`FOR UPDATE SKIP LOCKED`,
  `locked_until`), abandons open attempts, records a `RECONCILE` attempt and calls
  `GetOwnershipTransfer(xfer:v1:<id>)`:
  - found and identical → `ANCHORED` (`FOUND_ON_LEDGER`), no submit;
  - found and different → `FAILED_PERMANENT` / `ANCHOR_CONFLICT`, nothing overwritten;
  - not found → mark `SUBMITTED` durably, record a `SUBMIT` attempt, then submit.
- **Lost reply / crash after commit.** The next attempt finds the record by its
  deterministic key; it is never submitted as a second logical transfer
  (`ABANDONED` → `RECONCILE FOUND_ON_LEDGER`).
- **Failures.** Retryable errors → `FAILED_RETRYABLE` with back-off; non-retryable or
  exhausted → `FAILED_PERMANENT`. An officer/administrator may re-queue a FAILED anchor
  (`POST /officer/transfers/{id}/ledger/retry`); the ledger is still checked first.
- **Transaction ids are recorded only as returned by the ledger.** None is invented.
- **PostgreSQL stays authoritative.** A ledger failure never restores the old owner,
  deletes the transfer or makes the replacement certificate valid.

## Replacement certificate

`complete_transfer` (worker pass `complete_transfers`, or an officer) runs only when the
anchor is `ANCHORED` and `verify_transfer` and `verify_parcel` both return `MATCH`;
otherwise it returns `WAITING_FOR_TRANSFER_ANCHOR`, `TRANSFER_VERIFICATION_<R>` or
`REGISTRATION_VERIFICATION_<R>` and creates nothing. The certificate then follows the M8
ISSUE commitment pipeline (also reconcile-first). The worker order per pass is:
registration anchors → transfer anchors → replacement preparation → certificate commitments.

## Recovery runbook (development)

| Symptom | Action |
|---|---|
| Anchor `FAILED_RETRYABLE` | Wait; the worker retries. Check `docker compose --profile fabric ps`. |
| Anchor `FAILED_PERMANENT` / `ANCHOR_CONFLICT` | Investigate: compare `transfer_anchors.ledger_input` with `GetOwnershipTransfer`. Do not edit either. |
| Approved, anchored, no replacement | `POST /officer/transfers/{id}/replacement-certificate` or wait for the worker. |
| Verification `MISMATCH` | Escalate. The event `VERIFICATION_MISMATCH` and audit are recorded; nothing is repaired. |

Real-network proofs: `python blockchain/scripts/fabric_scenarios.py m9` (transfer outage,
approval during an outage, worker crash after a real commit).
