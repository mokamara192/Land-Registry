# ADR-0017 — Prototype ownership transfer, history preservation and certificate supersession

**Status:** Accepted (approved at PR1-M9 closure, 2026-10-24, together with the S-11
narrowing in `PR1-SCOPE.md` §3c)
**Deciders:** PR1 project team.
**Relates to:** ADR-0002, ADR-0003, ADR-0005, ADR-0006, ADR-0010, ADR-0011, ADR-0014, ADR-0015, ADR-0016.

> **PROTOTYPE.** A transfer recorded by this system is a prototype workflow record on
> synthetic data. It is **not** a legally binding Sierra Leone conveyance and does not
> transfer land. **LEGAL VALIDATION REQUIRED** for every real transfer formality
> (instruments, signatures, consents, witnesses, taxes, stamp duty, approvals, waiting
> periods). None is invented here.

## Context

PR1-M9 adds one narrow transfer: the sole current owner of a REGISTERED parcel transfers
the whole (1/1) `FREEHOLD_SOLE` interest to one other person, an officer approves it,
the ownership history is preserved, the transfer is anchored on Fabric (hash only), the
previous certificate is superseded and a replacement certificate is issued. PostgreSQL is
the system of record; Fabric is integrity evidence (ADR-0003).

## Approved architectural boundaries

Approved with this ADR. A change to any of them needs a new ADR first.

- The authoritative ownership transfer commits atomically in PostgreSQL.
- The previous ownership is closed historically, never overwritten.
- The new ownership receives a new immutable ownership identity and becomes current.
- The previous active certificate becomes `SUPERSEDED`.
- Transfer Fabric anchoring is asynchronous.
- A Fabric failure does not roll back the approved ownership transfer.
- Transfer anchoring is idempotent and supports unknown-outcome reconciliation.
- Replacement certificate issuance is gated on successful transfer anchoring and `MATCH`
  verification.
- The replacement certificate uses the existing M8 certificate pipeline.
- No PII is placed on Fabric.
- Fabric remains an integrity/audit layer, not the legal ownership authority.

**Approved S-11 narrowing:** PR1 supports only one sole current owner transferring the
whole ownership share to one transferee. Partial-share transfers, multiple sellers or
buyers, subdivision, inheritance/succession, mortgages, leases, easements, trusts,
corporate ownership workflows and other complex conveyancing structures are out of PR1;
where they depend on legal requirements, **LEGAL VALIDATION REQUIRED**.

## Decision

### 1. Data model (migration `0012_m9_ownership_transfers`)

| Object | Decision |
|---|---|
| `ownership_transfers` | One row per request. Immutable request snapshot (`request_canonical` + SHA-256), expected ownership state ref, recipient, whole share. States `SUBMITTED → UNDER_REVIEW → APPROVED/REJECTED`, `SUBMITTED → CANCELLED/REJECTED`; terminal states frozen; optimistic `version`. No `DRAFT` row: "review before submit" is a client step. |
| One active transfer | Partial unique index `ownership_transfers_one_active_per_parcel` (SUBMITTED, UNDER_REVIEW). |
| `ownership_transfer_decisions` | Append-only, one per transfer. Records the registration and previous-transfer ledger checks at decision time. |
| `ownership_transfer_events` | Append-only workflow history (SUBMITTED … REPLACEMENT_ISSUED). |
| `ownership_interests` | Gains `transfer_id`, `closed_by_transfer_id`, `end_reason`. The verified M3/M6 guard (close only, never edit or reopen) is unchanged; a separate trigger ties a transfer-created or transfer-closed interest to a transfer UNDER_REVIEW that names it. |
| `transfer_anchors` | Separate from `registration_anchors` (whose verified constraints are not widened). Key `xfer:v1:<transfer_id>`, schema `sl-dlrbvp/transfer-anchor/v1`, same delivery state machine as M7/M8. |
| `certificates` | `issuance_context` gains `TRANSFER`; `transfer_id`, `supersedes_certificate_id`; `ISSUED → SUPERSEDED` only for an APPROVED transfer that names the certificate; one successor link per superseded certificate. |
| `citizen_profiles.transfer_recipient_ref` | Opaque `RCP-XXXX-XXXX-XXXX` (60 random bits, Crockford), DB-generated, unique, immutable. |

Downgrade is refused (as 0009–0011).

### 2. Ownership state references

`osr:v1:<registration_decision_id>` for the registration state; `osr:v1:<transfer_id>` for
the state a transfer creates. A request names the state it expects; approval refuses
(`transfer_stale`) if the current state differs. Previous interests are closed with
`end_reason = TRANSFER`, never overwritten; the new interest is a new row.

### 3. Approval is one database transaction; the ledger is not inside it

Before the transaction: ledger checks of the registration (`verify_parcel`) and of the
previous transfer, if any. A known `MISMATCH`, `ANCHOR_NOT_FOUND` or `NOT_ANCHORED` blocks
(`transfer_integrity_mismatch`); `LEDGER_UNAVAILABLE` does not block and is recorded in
the decision ("unavailable is not invalid"). Inside one transaction: lock, stale check,
local integrity, close old interest, open new interest, decision, transfer `APPROVED`,
previous certificate `SUPERSEDED`, PENDING transfer anchor, events and audit. A Fabric
failure afterwards never restores the old owner, deletes the transfer, invents a
transaction id, or makes the replacement valid.

### 4. Chaincode `landregistry` 1.2.0 (sequence 3), extended not replaced

`AnchorOwnershipTransfer`, `GetOwnershipTransfer`, `VerifyOwnershipTransfer`,
`GetParcelOwnershipChain`. Write-once records; a state has at most one successor
(`SL_TRANSFER_STALE`); same key with different content is `SL_TRANSFER_CONFLICT`, never
overwritten. A superseded certificate is inactive for `IssueCertificate`; a `TRANSFER`
certificate needs the transfer-created state. Writer NLAMSP only. No mutable
"current owner" record. Adapter 0.3.0 classifies the new refusals as non-retryable.

### 5. Replacement certificate

Through the M8 pipeline (snapshot v2 + template `pr1-certificate-v2`), only after the
transfer anchor is `ANCHORED` and both the transfer and the registration verify `MATCH`.
Automatic idempotency key `xfer-cert-<transfer_id>` so the worker and an officer
converge. The gap (old SUPERSEDED, new not yet ISSUED) is visible, not hidden.

### 6. Public disclosure

Unchanged ADR-0010 projection. A SUPERSEDED certificate shows the successor certificate
number only (already approved in ADR-0010). No public transfer, owner or parcel search.

### 7. Authorisation (existing capabilities)

`transfer:request` (citizen, own sole interest only), `transfer:review` and
`transfer:approve` (land officer; separation of duties: not the requester or the
recipient), `record:view_national` (national admin, read-only), `blockchain:verify`,
`blockchain:anchor_request`, `certificate:issue`. Recipient lookups are rate-limited
(10/min/subject, single instance) and return a masked name only.

## Consequences

- History is complete and append-only; every state is reproducible from PostgreSQL.
- The worker needs S3 access (it now prepares replacement certificates).
- `registration_anchors` stays registration-only; transfer verification is separate.
- Citizen certificate visibility is by the interest a certificate represents, so a
  previous owner keeps seeing their (superseded) certificate and never the new one.

## Not decided here (LEGAL VALIDATION REQUIRED)

Transferee consent or acceptance, partial shares, co-ownership, inheritance, mortgages,
leases, easements, trusts, corporate parties, subdivision, taxes and fees. A transferee
acknowledgement step, if added later, is a prototype workflow control, not legal consent.

## Alternatives considered

- Widening `registration_anchors` to hold transfers — rejected (verified constraints).
- A mutable on-chain "current owner" pointer — rejected (records are write-once).
- Officer-only replacement issuance — rejected (the worker completes it idempotently).
- An application-generated recipient code or a separate code table — rejected.
