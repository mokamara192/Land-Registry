# PR1-M7 anchoring workflow

> PROTOTYPE. Anchoring creates integrity evidence for a synthetic registration on a
> development ledger. It does not register land, create a title or issue a certificate.

## 1. End to end

```
M6 officer approves registration  ──►  PostgreSQL commit: parcel REGISTERED,
(unchanged by M7)                        ownership, history, audit; ledger NOT_ANCHORED
                                                   │
          anchor-worker discovery (every ANCHOR_WORKER_POLL_SECONDS) or
          officer "Create integrity record now" (POST …/ledger/anchor)
                                                   ▼
                    immutable snapshot in registration_anchors   ledger PENDING
                    (canonical payload + 3 SHA-256 + ledger argument)
                                                   ▼
                    claim (FOR UPDATE SKIP LOCKED + lease)
                    RECONCILE: GetRegistrationAnchor(anchorId)
                       ├─ found, identical  ─────────────────────────► ANCHORED
                       ├─ found, different  ─────────────────────────► FAILED_PERMANENT
                       └─ not found
                            ▼
                    commit SUBMITTED + open attempt                    SUBMITTED
                    SUBMIT: AnchorRegistration via adapter (endorse NLA+DLA,
                            order, wait for commit status)
                       ├─ VALID commit  ── tx ID + block from the peer ─► ANCHORED
                       ├─ retryable     ── backoff ──────────────────► FAILED_RETRYABLE
                       └─ permanent     ─────────────────────────────► FAILED_PERMANENT
```

The M6 approval code is **not modified**: anchoring is decoupled through discovery, so a
ledger outage cannot delay or roll back a registration.

## 2. Actors and capabilities

| Capability | Roles | Grants |
|---|---|---|
| `blockchain:status_view` | land_officer, district_admin, national_admin | `GET /parcels/{id}/ledger` |
| `blockchain:anchor_request` | land_officer, national_admin | `POST /parcels/{id}/ledger/anchor` (request / retry) |
| `blockchain:verify` | land_officer, district_admin, national_admin | `POST /parcels/{id}/ledger/verify` |
| `blockchain:tx_view` (existing) | national_admin | `GET /blockchain/status`, `GET /blockchain/parcels/{id}/anchor` |

Citizens and surveyors hold none of these. A citizen sees only `integrityRecordLabel`
on their own application (for example "Integrity record created"). The worker acts as
`system:anchor-worker`.

## 3. State matrix

| From \ To | PENDING | SUBMITTED | ANCHORED | FAILED_RETRYABLE | FAILED_PERMANENT |
|---|---|---|---|---|---|
| NOT_ANCHORED (parcel only) | snapshot created | — | — | — | — |
| PENDING | — | submit | reconcile found | failure | failure |
| SUBMITTED | — | — | commit / reconcile | failure | failure |
| FAILED_RETRYABLE | officer retry | submit | reconcile found | failure | budget / permanent |
| FAILED_PERMANENT | officer retry | — | — | — | — |
| ANCHORED | — | — | — | — | — |

Enforced by `sl_registration_anchors_guard` (anchor) and `sl_parcels_ledger_guard`
(parcel mirror) in migration `0010`, and tested in `tests/db/test_m7_anchoring.py`.

## 4. Audit events (`audit_events`)

| Action | Resource | When |
|---|---|---|
| `ANCHOR_SNAPSHOT_CREATED` | REGISTRATION_ANCHOR | snapshot created (worker or officer) |
| `ANCHOR_REQUESTED` (REPLAYED) | REGISTRATION_ANCHOR | request for an already queued/anchored parcel |
| `ANCHOR_RETRY_REQUESTED` | REGISTRATION_ANCHOR | FAILED_* re-queued by a person |
| `ANCHOR_ATTEMPT_FAILED` | REGISTRATION_ANCHOR | each failed attempt, with class and next state |
| `ANCHOR_CONFIRMED` | REGISTRATION_ANCHOR | ANCHORED, with tx ID, block, channel, chaincode |
| `LEDGER_VERIFICATION_PERFORMED` | REGISTRATION_ANCHOR / PARCEL | every verification, with result |
| `LEDGER_STATUS_VIEWED`, `ANCHOR_REQUESTED`, `LEDGER_VERIFICATION_PERFORMED`, `BLOCKCHAIN_DIAGNOSTICS_VIEWED` (DENIED) | PARCEL / BLOCKCHAIN | capability refused |

Each attempt is also recorded in the append-only `blockchain_transactions` log.

## 5. Discovery of existing registrations

Parcels registered before M7 (or while Fabric was off) are found by the worker:
`status = 'REGISTERED' AND ledger_status = 'NOT_ANCHORED'` with an approved decision and
no snapshot. On first deployment against the development database the worker found and
anchored 9 such parcels (verified 2026-10-24).

## 6. M8 dependency

**No PR1-M8 certificate may be issued until the parcel's anchor is `ANCHORED`.** M8 must
check `registration_anchors.status = 'ANCHORED'` (and `verify` = `MATCH`) before issuing.
M7 creates no certificate, QR code or transfer.

## 7. Demo data

A seed cannot honestly fabricate an `ANCHORED` case: the anchored demo state is produced
by real anchoring on the development network (worker discovery of the seeded
`SL-WAU-996005` registration). Pending, retryable-failure and mismatch states are
reproduced with the demo steps in `docs/prototype/DEMO-GUIDE.md` (stopping the ledger,
editing a disposable scratch copy), never by writing fake ledger facts.
