# PR1-M8 prototype certificates, QR, public verification and revocation

**Status: PR1-M8 — COMPLETE.** Evidence:
`PR1-M8-COMPLETION.md`. Decision record: ADR-0016 (Accepted).
Related: `CERTIFICATE-SPECIFICATION.md`, `PUBLIC-VERIFICATION.md`, `QR-DESIGN.md`,
`docs/blockchain/CERTIFICATE-REVOCATION-RECONCILIATION.md`.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** A certificate is a demonstration
> document generated from synthetic data under the label "SL-DLRBVP Prototype Registry
> Authority", a fictional authority. Issuing one registers nothing and transfers nothing.
> **LEGAL VALIDATION REQUIRED** for the certificate format, the issuing authority,
> signature and stamp requirements, and the evidential effect of a registry or ledger
> record.

## Scope boundary

M8 issues one prototype certificate for an initial registration whose M7 anchor is on
the ledger, commits the SHA-256 of its exact PDF bytes to Fabric, prints a QR to a public
verification page, offers a public PDF file check, and lets a national administrator
revoke it. M8 does **not** transfer ownership, issue a certificate for a transfer, or set
`SUPERSEDED` (PR1-M9).

Approved S-10 amendment (`PR1-SCOPE.md` §3b):
- Public verification is by certificate number or opaque QR reference. Public
  parcel-reference search is intentionally excluded from PR1.
- `SUSPENDED` is deferred, because PR1 has no suspension lifecycle.
- `UNAVAILABLE` is a temporary inability to verify. It is never treated as `INVALID`.

## End-to-end workflow

| # | Step | Where | Who |
|---|---|---|---|
| 1 | Eligibility, including a live registration `MATCH` against the ledger | `services/certificates.check_eligibility` | API (officer request) |
| 2 | Lock the parcel row, re-check, freeze the snapshot → `PREPARING` | `_prepare` (one transaction) | API |
| 3 | Render the PDF from the snapshot (WeasyPrint, `pr1-certificate-v1`) | `certificate_render.render_pdf` | API, no transaction open |
| 4 | Store privately, HEAD-verify size and `sha256` metadata | `storage` (S3 API, bucket `certificates`) | API |
| 5 | Record the artefact once → `PENDING_ANCHOR`; create the ISSUE commitment (`PENDING`) | `_store_artefact` (one transaction) | API |
| 6 | Deliver: reconcile with `GetCertificate`, then `IssueCertificate` if absent | `process_claimed_event` | anchor worker, or inline when `processNow` |
| 7 | Commit confirmed → commitment `ANCHORED` → certificate `ISSUED` | `_mark_delivered` | worker / inline |
| 8 | Public verification by QR reference or certificate number; PDF file check | `services/public_verification` | anyone, no login |
| 9 | Revocation → `REVOKED` at once; REVOKE commitment delivered as in 6–7 | `revoke_certificate` | national administrator |

Every step writes `certificate_events` history and, for actor requests, `audit_events`
(resource type `CERTIFICATE`). The worker never prepares a certificate or touches object
storage; it only delivers commitments already recorded in PostgreSQL.

## Lifecycle

```mermaid
stateDiagram-v2
    [*] --> PREPARING: snapshot frozen
    PREPARING --> PENDING_ANCHOR: PDF stored, hash recorded, ISSUE commitment created
    PREPARING --> FAILED: allowed by the trigger, no M8 code path
    PENDING_ANCHOR --> ISSUED: ISSUE commitment ANCHORED (real tx ID)
    PENDING_ANCHOR --> FAILED: ledger refusal (ANCHOR_CONFLICT, SNAPSHOT_INVALID, CHAINCODE_VALIDATION)
    ISSUED --> REVOKED: national administrator
    ISSUED --> SUPERSEDED: M9 only (modelled, not reachable in M8)
    REVOKED --> [*]
    SUPERSEDED --> [*]
    FAILED --> [*]
```

Database triggers (migration `0011`) enforce the transitions, the write-once artefact,
write-once lifecycle facts and that `ISSUED` needs an `ANCHORED` ISSUE commitment with a
`fabric_tx_id`. `REVOKED`, `SUPERSEDED` and `FAILED` are final. Only `ISSUED` is publicly
`VALID`.

## Eligibility

Checked in order; all problems are returned together in `certificate_not_eligible`
(409, `details.problems[]`). The registration verification runs only when no static
problem exists.

| Problem code | Condition |
|---|---|
| `parcel_not_registered` | Parcel status is not `REGISTERED`, or `registered_at` is missing |
| `registration_decision_missing` | No `APPROVED` registration decision |
| `ownership_missing` | No ownership interest from that decision |
| `ownership_changed` | An interest from that decision is no longer current |
| `registration_not_anchored` | Registration anchor or `parcels.ledger_status` not `ANCHORED` |
| `certificate_already_exists` | A `PREPARING` / `PENDING_ANCHOR` / `ISSUED` certificate exists |
| `revocation_pending_on_ledger` | A REVOKE commitment of one of the parcel's certificates is not yet `ANCHORED` |
| `registration_verification_<result>` | Live M7 verification is not `MATCH`: `_mismatch`, `_not_anchored`, `_ledger_unavailable`, `_anchor_not_found` |

The insert trigger independently refuses a certificate without an `ANCHORED` anchor of a
`REGISTERED` parcel and an `APPROVED` decision.

## Idempotency and concurrency

- **`Idempotency-Key` is required** (1–200 characters) on issue and revoke. Issue stores
  the key with a request SHA-256 (parcel + issuance context), unique per parcel. The same
  key replays the same certificate; the same key with a different request is
  `idempotency_key_reused`.
- **Parcel row lock** (`SELECT … FOR UPDATE`) serialises preparation per parcel. Under the
  lock the key and the live certificate are re-checked, so a second request with a new key
  converges on the live certificate (`replayed: true`, audited `REPLAYED`).
- **Partial unique index** `certificates_live_per_parcel` is the database backstop: at most
  one live certificate per parcel.
- **Chaincode rule:** `IssueCertificate` refuses a second unrevoked certificate for the
  parcel (`SL_PARCEL_CERTIFICATE_ACTIVE`).
- A request that finds a `PREPARING` certificate (for example after a crash between steps
  2 and 5) completes the artefact. If two requests render concurrently, only the first
  `record_artefact` succeeds; the loser deletes its orphan object.
- Certificate number and public id collisions retry inside the lock (up to 5 times).

## Delivery and reconciliation

Same model as M7 (`docs/blockchain/RETRY-RECONCILIATION.md`), applied to
`certificate_ledger_events`:

- **Lease:** due commitments are claimed with `FOR UPDATE SKIP LOCKED` and a lease
  (`ANCHOR_LEASE_SECONDS`, default 180 s). Inline `processNow` claims the same row as
  `user:<subject>` only if no worker holds it.
- **Abandoned attempts:** each attempt first closes any unfinished attempt rows of the
  commitment as `ABANDONED`, then increments `attempt_count`.
- **Reconcile first:** every attempt reads `GetCertificate`. An identical record →
  `FOUND_ON_LEDGER` → `ANCHORED` with no new submission. A different record →
  `ANCHOR_CONFLICT` (permanent).
- **Submit:** only when the ledger has no record; the commitment is set `SUBMITTED` and a
  `SUBMIT` attempt is recorded before the call. `ISSUED`/`REVOKED` or
  `ALREADY_ISSUED`/`ALREADY_REVOKED` → `ANCHORED`.
- **Unknown outcome:** a committed transaction with an unreadable or unexpected result is
  `UNKNOWN_OUTCOME` (retryable); the next attempt reconciles. A lost response is never
  resubmitted blind.
- No database transaction is held across a ledger call.

Failure classes, retry and operator actions: `CERTIFICATE-REVOCATION-RECONCILIATION.md`.

## Outage behaviour

- A certificate already prepared stays `PENDING_ANCHOR` with its commitment
  `FAILED_RETRYABLE`; public verification returns the generic `INVALID` (it is not
  issued). After the ledger returns, the worker reconciles and it becomes `ISSUED`.
- A **new** issue request during an outage is refused with
  `registration_verification_ledger_unavailable`: the registration `MATCH` cannot be
  confirmed, and nothing is written.
- An `ISSUED` certificate verified during an outage is publicly `UNAVAILABLE`, never
  `VALID` and **never `INVALID`**. `UNAVAILABLE` means verification could not be completed
  right now. It is not a finding that the certificate is invalid or fraudulent.
- Registrations are not affected (`REGISTERED`, `ANCHORED` unchanged).

Exercised by `python blockchain/scripts/fabric_scenarios.py certificate-outage`
(`tests/integration/test_m8_fabric_scenarios.py`).

## Revocation

National administrator only (`certificate:revoke`); issuance is a land-officer capability
(`certificate:issue`). Request: `reasonCode` (`ISSUED_IN_ERROR`,
`DATA_CORRECTION_REQUIRED`, `FRAUD_SUSPECTED`, `SYNTHETIC_TEST`), `reason` (1–2000
characters after trimming), `Idempotency-Key`.

1. In one transaction: `ISSUED → REVOKED` with time, actor, code and text; REVOKE
   commitment created (`reasonSha256`, never the text); history `REVOKED`; audit.
2. Public verification answers `REVOKED` from that moment (fail closed).
3. The commitment is delivered like an ISSUE; history adds `REVOCATION_ANCHORED`.
4. The snapshot, the PDF and the ledger issuance record are never modified. The PDF stays
   downloadable for officers and the owner.
5. An identical repeat is a replay; a different reason on a revoked certificate is
   `certificate_already_revoked`; any non-`ISSUED` state is `certificate_not_revocable`.

A new certificate for the parcel is refused (`revocation_pending_on_ledger`) until the
revocation is `ANCHORED`, because the chaincode would otherwise still see an unrevoked
certificate.

## M9 boundary

- `issuance_context` is fixed to `INITIAL_REGISTRATION` (CHECK constraint and chaincode).
- `SUPERSEDED` exists in the schema, the public mapping and the officer/citizen UIs, but no
  M8 code path sets it. `superseded_by_certificate_id` is never written.
- Issuance and revocation change no ownership interest
  (`TestNoM9SideEffects` in `tests/db/test_m8_certificates.py`).
- M9 must widen the context vocabulary, set `SUPERSEDED` with a successor, and ship a new
  chaincode version and sequence.

## Limitations

- Development Fabric topology only: single orderer, cryptogen identities, no production
  CA or HSM.
- Public rate limits, the verification-log hash key and the download-link key are per API
  process (single instance). Behind the web BFF all public traffic shares one rate-limit
  bucket.
- No officer certificate list or search page; certificates are reached from the parcel.
- Mobile citizen view: shared code only. `ANDROID NATIVE FIELD VALIDATION PENDING`,
  `IOS DEVICE VALIDATION PENDING`.
