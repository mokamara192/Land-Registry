# PR1-M9 — Ownership transfer workflow

> **PROTOTYPE.** A transfer here is a prototype workflow record on synthetic data. It is
> **not** a legally binding Sierra Leone conveyance and does not transfer land.
> **LEGAL VALIDATION REQUIRED** for every real transfer formality. Decision record:
> [ADR-0017](../architecture/adr/ADR-0017-ownership-transfer.md) (Accepted). Scope is the
> approved S-11 narrowing ([PR1-SCOPE.md](PR1-SCOPE.md) §3c).

## Scope

One sole current owner → one transferee, whole `FREEHOLD_SOLE` interest (share 1/1), on a
REGISTERED parcel whose registration is anchored. Out of scope (refused or absent):
multiple buyers, partial shares, co-ownership, subdivision, inheritance, mortgage, lease,
easement, trust, corporate parties, transferee consent capture, taxes and fees.

## End-to-end flow

| # | Actor | Step | Where it is enforced |
|---|---|---|---|
| 1 | Recipient (citizen) | Reads their opaque recipient code `RCP-XXXX-XXXX-XXXX` and gives it to the owner | `GET /me/transfer-recipient-code` |
| 2 | Owner (citizen) | Picks a holding, enters the code, sees only a **masked** name, reviews, submits | `POST /me/transfer-recipients/resolve` (10/min), `POST /me/transfers` (Idempotency-Key) |
| 3 | API | Eligibility: REGISTERED; caller is the sole current owner; FREEHOLD_SOLE 1/1; registration anchored and locally consistent; previous transfer (if any) anchored and consistent; no certificate in progress; no active transfer; recipient valid and not the owner; `expectedOwnershipStateRef` = current state | Service + DB insert guard + partial unique index |
| 4 | Owner | May cancel while `SUBMITTED` | `POST /me/transfers/{id}/cancel` |
| 5 | Land officer | Opens the queue, starts review (not the requester or recipient) | `/officer/transfers`, `POST …/start-review` |
| 6 | Land officer | Approves or rejects (reason required). Rejection changes nothing else | `POST …/approve`, `POST …/reject` |
| 7 | API | Approval: ledger checks first (no transaction waits for Fabric), then ONE transaction: close old interest, open new interest, decision, `APPROVED`, previous certificate `SUPERSEDED`, PENDING transfer anchor, events, audit | `transfers.approve_transfer`; DB guards |
| 8 | Worker / inline | `AnchorOwnershipTransfer` on Fabric (reconcile-first, idempotent key `xfer:v1:<id>`) | `process_claimed_anchor` |
| 9 | Worker / officer | Replacement certificate via the M8 pipeline after transfer and registration verify `MATCH`; issued when its own ledger record is confirmed | `complete_transfer`, key `xfer-cert-<id>` |
| 10 | Public | Old certificate `SUPERSEDED` (shows successor number), new certificate `VALID` with masked owner | `/verify/<publicId>` |

The temporary gap after step 7 (old SUPERSEDED, new not yet ISSUED) is visible to the
officer as `replacement_certificate_pending`, and on public verification as SUPERSEDED with
no successor yet.

## Failure behaviour

| Situation | Behaviour |
|---|---|
| Fabric down at approval | Approval proceeds; registration check recorded `LEDGER_UNAVAILABLE` |
| Known ledger MISMATCH / ANCHOR_NOT_FOUND / NOT_ANCHORED | Approval refused `transfer_integrity_mismatch`; nothing changes |
| Ownership changed since request | `transfer_stale` (request and approval); nothing changes |
| Fabric down after approval | Anchor `FAILED_RETRYABLE`; new owner stays; no tx id invented; replacement waits |
| Lost reply / worker crash after a real commit | Next attempt reconciles from the ledger (`FOUND_ON_LEDGER`); never a second write |
| Different content already on the ledger | `FAILED_PERMANENT`, `ANCHOR_CONFLICT`; nothing overwritten or "repaired" |
| Concurrent approvals | Exactly one succeeds; the winner's retry is a replay |

Details: [TRANSFER-STATE-MACHINE.md](TRANSFER-STATE-MACHINE.md),
[CERTIFICATE-SUPERSESSION.md](CERTIFICATE-SUPERSESSION.md),
[OWNERSHIP-HISTORY.md](../database/OWNERSHIP-HISTORY.md),
[TRANSFER-CANONICAL-PAYLOAD.md](../blockchain/TRANSFER-CANONICAL-PAYLOAD.md),
[TRANSFER-FABRIC-CONTRACT.md](../blockchain/TRANSFER-FABRIC-CONTRACT.md),
[TRANSFER-RECONCILIATION.md](../blockchain/TRANSFER-RECONCILIATION.md).

## User interfaces

- **Officer portal (web):** `/officer/transfers` queue; `/officer/transfers/{id}` workspace
  (request, parties, full ownership history, decision, ledger record and attempts,
  certificates, server-allowed actions); parcel page lists transfers and the chronology;
  certificate page links predecessor/successor.
- **Citizen (mobile, shared Android/iOS code):** "My parcels and transfers": holdings,
  own recipient code, request with a review step (Idempotency-Key reused on retry),
  status/history (outgoing; incoming once approved), cancel while SUBMITTED.
  `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`.
- The previous owner keeps seeing the superseded certificate of their former interest; the
  new owner sees only the replacement certificate.
