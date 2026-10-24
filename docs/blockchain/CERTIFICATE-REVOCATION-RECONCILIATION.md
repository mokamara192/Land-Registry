# Certificate revocation, retry and reconciliation (PR1-M8)

**Status: PR1-M8 — COMPLETE.** Decision record:
ADR-0016 (Accepted). Builds on [RETRY-RECONCILIATION.md](RETRY-RECONCILIATION.md) (M7),
whose principles, leases and failure classes apply unchanged.
**Code:** `apps/api/app/services/certificates.py`, `apps/api/app/repositories/certificates.py`,
`apps/api/app/workers/anchor_worker.py` (`drain_certificates`),
`blockchain/gateway/src/classify.ts`.

> PROTOTYPE. Revoking a prototype certificate changes no ownership and has no legal
> effect. **LEGAL VALIDATION REQUIRED** for any real revocation procedure.

## 1. Revocation

| Rule | Behaviour |
|---|---|
| Who | `certificate:revoke`, held by `national_admin` only. The land officer who issues cannot revoke |
| Precondition | Certificate `ISSUED` (else `certificate_not_revocable`) |
| Input | `reasonCode` (`ISSUED_IN_ERROR`, `DATA_CORRECTION_REQUIRED`, `FRAUD_SUSPECTED`, `SYNTHETIC_TEST`), `reason` 1–2000 characters after trimming, `Idempotency-Key` |
| Off-chain, immediate | One transaction: `ISSUED → REVOKED` with `revoked_at`, actor, code and text; REVOKE commitment `PENDING`; history `REVOKED`; audit `CERTIFICATE_REVOKED` |
| Public effect | `REVOKED` from that moment, before the ledger record exists (fail closed) |
| On-chain, appended | `RevokeCertificate` writes a **separate** write-once record: `reasonCode`, `reasonSha256`, `revokedAt`, `revocationRef`. The reason text stays off-chain; only its SHA-256 is committed |
| Never modified | The ledger issuance record, the snapshot and the stored PDF. The PDF stays downloadable and its file check still gives `MATCH` (with the revoked warning) |
| Replay | Same code and text on a revoked certificate → `replayed: true`; different → `certificate_already_revoked` |
| Ledger idempotency | Identical revocation → `ALREADY_REVOKED`; different revocation under the key → `SL_CERTIFICATE_CONFLICT` |

**Revocation-pending rule.** While any REVOKE commitment of a parcel's certificates is not
`ANCHORED`, eligibility reports `revocation_pending_on_ledger` and a new certificate is
refused. Without it, `IssueCertificate` would meet an unrevoked certificate on the ledger
and fail with `SL_PARCEL_CERTIFICATE_ACTIVE`, permanently failing the new certificate.

## 2. Delivery of ISSUE and REVOKE commitments

Both kinds live in `certificate_ledger_events` (`UNIQUE (certificate_id, event_kind)`) and
are claimed by the same worker pass as registration anchors (step 3 of
`anchor_worker.run_once`), or inline when the request sets `processNow` and no worker
holds the lease. Per attempt:

1. Verify the stored commitment (SHA-256 and exact field set); a mismatch fails as
   `SNAPSHOT_INVALID` without contacting the ledger.
2. Close unfinished attempt rows as `ABANDONED`; increment `attempt_count`; record a
   `RECONCILE` attempt.
3. `GetCertificate(cert:v1:<id>)`. Issuance record (for ISSUE) or revocation record (for
   REVOKE) found and identical → `FOUND_ON_LEDGER` → `ANCHORED`. Found and different →
   `CONFLICT` → `ANCHOR_CONFLICT`.
4. Not found → commitment `SUBMITTED` with a fresh lease and a `SUBMIT` attempt recorded,
   then `IssueCertificate` / `RevokeCertificate`.
5. Committed (`ISSUED` / `REVOKED`) or replay (`ALREADY_ISSUED` / `ALREADY_REVOKED`) →
   `ANCHORED` with the tx ID, block (looked up if not returned) and ledger timestamp. For
   ISSUE the certificate becomes `ISSUED` (history `ISSUED`); for REVOKE history adds
   `REVOCATION_ANCHORED`.

Every state write is conditional on holding the lease. A committed transaction whose
result cannot be read is `UNKNOWN_OUTCOME`: the next attempt reconciles, so a lost reply
never causes a second logical write. `python blockchain/scripts/fabric_scenarios.py
certificate-restart` exercises a worker crash after a real `IssueCertificate` commit:
after the lease expires, the next worker finds the record on the ledger and marks the
certificate `ISSUED` without resubmitting.

## 3. Failures

Retryable classes (M7 table) → `FAILED_RETRYABLE` with exponential backoff
(`ANCHOR_RETRY_BASE_SECONDS` 5, cap `ANCHOR_RETRY_CAP_SECONDS` 300). Non-retryable, or
`ANCHOR_MAX_ATTEMPTS` (20) reached (`RETRY_EXHAUSTED`) → `FAILED_PERMANENT`.

| Outcome for an ISSUE commitment | Certificate |
|---|---|
| `FAILED_PERMANENT` with `ANCHOR_CONFLICT`, `SNAPSHOT_INVALID` or `CHAINCODE_VALIDATION` | `FAILED` (final, history `ISSUE_FAILED`, `failure_class` recorded). Never valid. A new certificate may be issued for the parcel |
| `FAILED_PERMANENT` with any other class (e.g. `RETRY_EXHAUSTED`, `AUTHORIZATION_FAILURE`) | Stays `PENDING_ANCHOR`; retry possible |
| `FAILED_RETRYABLE` | Stays `PENDING_ANCHOR`; the worker retries |

Chaincode codes behind these classes: `SL_CERTIFICATE_CONFLICT`,
`SL_PARCEL_CERTIFICATE_ACTIVE` → `ANCHOR_CONFLICT`; `SL_CERTIFICATE_NOT_FOUND`,
`SL_REGISTRATION_ANCHOR_MISSING`, `SL_REGISTRATION_ANCHOR_MISMATCH`, `SL_VALIDATION`,
`SL_SCHEMA_UNSUPPORTED` → `CHAINCODE_VALIDATION`.

A REVOKE commitment never changes the certificate state: the certificate is already
`REVOKED`, and a failed REVOKE leaves it so (fail closed) until an operator retries.

## 4. Operator actions

Offered on `/officer/certificates/<id>` only when the server lists them in
`allowedActions`; API `POST /api/v1/certificates/{id}/ledger/retry` with
`{kind, processNow?}`.

| Action | Capability | Allowed when | Effect |
|---|---|---|---|
| `RETRY_ISSUE` | `certificate:issue` (land officer) | ISSUE commitment `FAILED_RETRYABLE` / `FAILED_PERMANENT` and certificate `PENDING_ANCHOR` | Commitment → `PENDING`, due now; history `ANCHOR_RETRY_REQUESTED`; audit |
| `RETRY_REVOKE` | `certificate:revoke` (national admin) | REVOKE commitment `FAILED_RETRYABLE` / `FAILED_PERMANENT` | Same, for the revocation |

A `FAILED` certificate is not retryable (`commitment_not_retryable`); issue a new
certificate instead. Retry re-sends the **same** stored commitment; it never rebuilds the
snapshot, re-renders the PDF or changes a hash. Diagnostics (attempt log, error classes,
exact ledger input) are on the officer certificate page.

## 5. Ledger reset

After `fabric_network.py reset --destroy-ledger`, the database still holds `ISSUED`
certificates whose ledger records are gone: verification reports `ANCHOR_NOT_FOUND`
(public `INVALID`). Nothing is repaired automatically.
