# Retry and reconciliation guide (PR1-M7)

**Code:** `apps/api/app/services/anchoring.py` (state machine),
`apps/api/app/workers/anchor_worker.py` (durable worker),
`apps/api/app/repositories/anchoring.py` (claims, attempt log),
`blockchain/gateway/src/classify.ts` (classification).

## 1. Principles

1. **PostgreSQL is the queue.** Work is the set of due `registration_anchors` rows. The
   worker process holds no state that a restart could lose.
2. **Reconcile first, every attempt.** Before any submission the worker reads the anchor's
   business key from the ledger. Found and identical → `ANCHORED` without resubmitting;
   found and different → `FAILED_PERMANENT` (`ANCHOR_CONFLICT`).
3. **A timeout is not a failure.** A lost reply after submission is `UNKNOWN_OUTCOME`; the
   next attempt's reconcile step discovers whether the transaction committed.
4. **Intent is durable before the network call.** `SUBMITTED` and the open attempt row are
   committed before the submit, so a crash leaves evidence.
5. **No transaction spans a ledger call.** Database transactions are short; ledger calls
   happen between them.
6. **The ledger is idempotent too.** Even a duplicate submission cannot create a second
   anchor (business key, `ALREADY_ANCHORED`, MVCC).

## 2. Claims and leases

`claim()` selects one due row with `FOR UPDATE SKIP LOCKED` and sets
`locked_by`/`locked_until` (`ANCHOR_LEASE_SECONDS`, default 180). Due means:

* `PENDING` or `FAILED_RETRYABLE` with `next_attempt_at <= now`, or
* `SUBMITTED` (a worker died after submitting),

and no live lease. Every state write is conditional on `locked_by = <this worker>`, so a
worker whose lease expired cannot overwrite the work of its successor. When a new attempt
starts, attempts left open by a dead worker are closed as `ABANDONED` (their outcome was
never observed).

## 3. Failure classification

| Class | Typical cause | Retryable | Submitted |
|---|---|---|---|
| `NETWORK_UNAVAILABLE` | adapter or peer unreachable | yes | NO |
| `PEER_UNAVAILABLE` | gRPC UNAVAILABLE at endorsement | yes | NO |
| `ORDERER_UNAVAILABLE` | orderer down at submit | yes | UNKNOWN |
| `CHAINCODE_UNAVAILABLE` | chaincode server not connected | yes | NO |
| `ENDORSEMENT_FAILURE` | policy not satisfied / peers disagree | yes | NO |
| `TIMEOUT_NOT_SUBMITTED` | endorsement deadline | yes | NO |
| `UNKNOWN_OUTCOME` | commit-status deadline, lost reply | yes | UNKNOWN |
| `MVCC_CONFLICT` | lost a concurrent race (validation code 11/12) | yes | YES |
| `INVALID_PROPOSAL` | malformed request | no | NO |
| `AUTHORIZATION_FAILURE` | identity not permitted (`SL_ACCESS_DENIED`) | no | NO |
| `CHAINCODE_VALIDATION` | payload refused (`SL_VALIDATION`, schema) | no | NO |
| `ANCHOR_CONFLICT` | different content under the key / parcel already anchored | no | NO |
| `COMMIT_INVALID` | committed as invalid for another reason | no | YES |
| `ADAPTER_UNAUTHORIZED` | wrong `FABRIC_ADAPTER_TOKEN` | no | NO |
| `LEDGER_DISABLED` | `FABRIC_ENABLED=false` | yes | NO |
| `INTERNAL_ERROR` | anything unclassified | yes | NO |
| `RETRY_EXHAUSTED` | retry budget used up | (terminal) | — |
| `SNAPSHOT_INVALID` | stored snapshot hash mismatch (should be impossible) | no | NO |

Raw diagnostic text is truncated (≤ 500 chars, PEM blocks stripped) and visible only to
national administrators.

## 4. Backoff and budget

`delay = min(ANCHOR_RETRY_BASE_SECONDS × 2^(attempt−1), ANCHOR_RETRY_CAP_SECONDS)`,
default base 5 s, cap 300 s, **no jitter** (single worker in PR1). After
`ANCHOR_MAX_ATTEMPTS` (default 20, ≈ 1.3 h of backoff) a retryable failure becomes
`FAILED_PERMANENT` with class `RETRY_EXHAUSTED`. Non-retryable classes become
`FAILED_PERMANENT` immediately.

`FAILED_PERMANENT` is left only by an explicit officer or national administrator request
(`POST /api/v1/parcels/{id}/ledger/anchor`, audited `ANCHOR_RETRY_REQUESTED`), which
re-queues the **same** immutable snapshot as `PENDING`. A retry never rebuilds the payload.

## 5. Verified scenarios

| Scenario | Where | Evidence |
|---|---|---|
| Lost reply after a real commit | `test_m7_fabric_ledger.py::test_unknown_outcome_after_real_commit_is_reconciled` | first attempt `FAILED_RETRYABLE/UNKNOWN_OUTCOME`; second attempt `RECONCILE → FOUND_ON_LEDGER`; tx ID and block equal the real commit; key written once |
| Concurrent submissions | `test_m7_fabric_ledger.py::test_concurrent_submissions_write_the_ledger_once` | one commit, the other `MVCC_CONFLICT`/refused; key history length 1 |
| Ledger outage | `fabric_scenarios.py outage` | orderer + both peers stopped; anchoring `FAILED_RETRYABLE`, registration untouched, verify `LEDGER_UNAVAILABLE`, readiness still `ready`; after restart the same anchors complete and verify `MATCH` |
| Worker crash after submit | `fabric_scenarios.py restart` | victim records `SUBMITTED`, really commits, exits; a new `anchor_worker --once` process closes the attempt as `ABANDONED`, reconciles, anchors with the original tx ID; no second submit |
| Test-double state machine | `tests/db/test_m7_anchoring.py` | backoff, budget, permanent failure + officer retry, conflict, lease exclusivity, discovery, verification results |

## 6. Operations

* Worker logs: `docker logs sl-dlrbvp-anchor-worker` (one line per attempt with status).
* Overview: `/admin/blockchain` (web) or `GET /api/v1/blockchain/status`.
* Per-parcel diagnostics with the attempt log: `GET /api/v1/blockchain/parcels/{id}/anchor`.
* Stuck `SUBMITTED` rows are not stuck: once the lease expires the next pass reconciles.
