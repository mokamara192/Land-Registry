# BLOCKCHAIN — SL-DLRBVP PR1

**Status:** Implemented in PR1-M7 (registration anchoring). Certificate anchoring and
revocation (PR1-M8, §8): **PR1-M8 — COMPLETE**.
Transfer anchoring and certificate supersession (PR1-M9, §9): **PR1-M9 — COMPLETE**
(ADR-0017, Accepted).
**Platform:** Hyperledger Fabric 2.5 LTS (permissioned) · **Decisions:** ADR-0003,
ADR-0007, ADR-0015 (gateway adapter — Accepted), ADR-0016 (certificates — Accepted)

> PROTOTYPE. Development network, development identities (cryptogen), synthetic data.
> The ledger is an integrity witness. It is **not** a legal register of ownership and
> anchoring does not register land.
> **LEGAL VALIDATION REQUIRED** on the evidentiary status of a ledger anchor under
> Sierra Leone law, and on data-protection obligations for hash commitments.

Detailed documents:

| Document | Content |
|---|---|
| [M7-WORKFLOW.md](M7-WORKFLOW.md) | End-to-end anchoring workflow, states, who does what |
| [CHAINCODE.md](CHAINCODE.md) | `landregistry` contract: functions, validation, errors, events |
| [CANONICAL-PAYLOAD.md](CANONICAL-PAYLOAD.md) | Byte-exact canonical payload and hash specification (v1) |
| [FABRIC-NETWORK.md](FABRIC-NETWORK.md) | Network topology, pinned images, lifecycle commands, identities |
| [RETRY-RECONCILIATION.md](RETRY-RECONCILIATION.md) | Failure classes, backoff, unknown outcomes, recovery |
| [CERTIFICATE-REVOCATION-RECONCILIATION.md](CERTIFICATE-REVOCATION-RECONCILIATION.md) | M8 certificate revocation, ISSUE/REVOKE retry and reconciliation, operator actions |

---

## 1. Role of the ledger

| | Relational database (PostGIS) | Hyperledger Fabric |
|---|---|---|
| Holds | Authoritative business records | Hash commitments, opaque references, timestamps |
| Mutable | Yes, with append-only history where required | No |
| Contains personal data | Yes (synthetic in PR1) | **Never** |
| Authority | **System of record** | Integrity and audit evidence |

A parcel is `REGISTERED` in PostgreSQL whether or not anchoring has succeeded. Anchoring
runs after, and outside, the registration transaction; a ledger failure never rolls a
registration back, and nothing read from the ledger is ever written back into a
registration.

Prohibited: Ethereum, Solidity, NFTs, tokens, cryptocurrency, any public chain,
simulated ledger responses.

---

## 2. Topology (development)

```
Prototype National Land Authority (NLAMSP)     Prototype District Land Authority (DLAMSP)
  peer0.nla.sl-dlrbvp.local  + CouchDB            peer0.dla.sl-dlrbvp.local  + CouchDB

OrdererMSP: orderer.sl-dlrbvp.local   single Raft node, channel participation API
Channel:    landchannel               members NLAMSP, DLAMSP
Chaincode:  landregistry 1.2.0        chaincode-as-a-service (fabric-chaincode container);
                                      M7 ran 1.0.0 at sequence 1, M8 1.1.0 at sequence 2,
                                      M9 upgrades to 1.2.0 at sequence 3
Endorsement: AND('NLAMSP.peer','DLAMSP.peer')
Client:     internal adapter 0.3.0 (fabric-gateway, official @hyperledger/fabric-gateway)
            identity User1@nla (NLAMSP client), used only by the adapter
```

Both organisations are **synthetic** prototype organisations. They are not the National
Land Commission, the Ministry of Lands or any real authority. Details, pinned image
digests and lifecycle commands: [FABRIC-NETWORK.md](FABRIC-NETWORK.md).

Dev-only simplifications that must not reach production: one orderer node, cryptogen
identities instead of a CA, both peers on one host, no HSM, keys in a Docker volume,
chaincode server without TLS on the private network.

---

## 3. Integration boundary (ADR-0015)

```
API / anchor-worker (Python)
   └─ app.blockchain.gateway.BlockchainGateway      the ONLY ledger interface
        └─ FabricAdapterGateway  ──HTTP + bearer──►  fabric-gateway (Node, internal only)
                                                       └─ @hyperledger/fabric-gateway ─gRPC/TLS─► peer0.nla
```

* The Python services never hold a Fabric identity. The adapter has no business logic:
  allow-listed function names, opaque string arguments, classified errors.
* The adapter has no host port. Every request needs `FABRIC_ADAPTER_TOKEN`
  (≥ 24 characters, constant-time compare).
* With `FABRIC_ENABLED=false` a `DisabledGateway` reports the ledger as unavailable;
  snapshots are still created and wait as `PENDING`. Nothing is simulated.

ADR-0015 (Option A: thin Node adapter) is **Accepted**, because no official Fabric Gateway
client exists for Python. Its approved boundaries are binding: the adapter does Fabric
connectivity, signing, submit, evaluate and result translation only; it holds no business
logic or PostgreSQL state, performs no application authorisation, never builds payloads
itself, has no public interface, and its dependencies stay pinned and lockfile-controlled.

---

## 4. What is anchored

One anchor per registration decision. Business key `reg:v1:<registration_decision_id>`.

**On-chain (exactly these fields; the chaincode rejects any other):**
`anchorSchema`, `anchorId`, `eventType`, `parcelId`, `parcelRef`, `registrationRef`,
`ownershipStateRef`, `payloadHash`, `geometryHash`, `ownershipStateHash`, `registeredAt`.
The chaincode adds `docType`, `txId`, `txTimestamp`, `submitterMspId`.

**Off-chain only:** names, contact details, national IDs, addresses, documents, photos,
notes, application content, full geometry, ownership details, party identifiers (they
enter only the ownership hash).

The commitments are defined byte-exactly in [CANONICAL-PAYLOAD.md](CANONICAL-PAYLOAD.md):

* `payloadHash` — SHA-256 of the canonical registration payload (parcel, measurements,
  provenance, `geometryHash`, `ownershipStateHash`);
* `geometryHash` — SHA-256 of `ST_AsEWKB(geometry, 'NDR')` of the authoritative registered
  geometry, computed in PostGIS;
* `ownershipStateHash` — SHA-256 of the canonical ownership-state document (interest
  ids, types, shares, opaque party ids, dates).

The snapshot (both canonical documents, the three hashes and the exact ledger argument)
is stored immutably in `registration_anchors`; CHECK constraints prove each stored hash
is the hash of its document.

---

## 5. Ledger states

`NOT_ANCHORED` → `PENDING` → `SUBMITTED` → `ANCHORED`, with `FAILED_RETRYABLE` and
`FAILED_PERMANENT`. `parcels.ledger_status` mirrors `registration_anchors.status`; both
are guarded by triggers (migration `0010_m7_fabric_anchoring`). `ANCHORED` is terminal.
Full matrix: [M7-WORKFLOW.md](M7-WORKFLOW.md) §3. Retry and reconciliation:
[RETRY-RECONCILIATION.md](RETRY-RECONCILIATION.md).

`ANCHORED` is written only from a real ledger fact: a VALID commit status returned by the
peer, or the anchor record read back from the ledger.

---

## 6. Verification

`POST /api/v1/parcels/{id}/ledger/verify` recomputes the canonical payload from the live
PostgreSQL record and compares it with the stored snapshot and the ledger anchor.

| Result | Meaning |
|---|---|
| `MATCH` | Live record = snapshot = ledger anchor (and the ledger tx ID is the recorded one) |
| `MISMATCH` | Something differs; `checks` names which comparison failed |
| `NOT_ANCHORED` | No confirmed anchor yet |
| `LEDGER_UNAVAILABLE` | The ledger could not be read; nothing changed |
| `ANCHOR_NOT_FOUND` | The database records an anchor but the ledger has none (e.g. after a ledger reset) |

Verification is read-only towards both stores and is audited. A mismatch is reported,
never "repaired". Certificate verification (PR1-M8) is in §8.

---

## 7. Changes from the PR1-M0 design (recorded, not silent)

| M0 design | M7 implementation | Why |
|---|---|---|
| Fabric CA per org | cryptogen development identities | ADR-0003 allows dev material; fewer moving parts. Fabric CA 1.5.20 is pinned in research notes but not used |
| FastAPI calls Fabric Gateway directly | Internal Node adapter (ADR-0015) | No official Python Gateway SDK |
| `registerParcel` + `registerOwnership` | One `AnchorRegistration` with geometry + ownership commitments | One registration decision is one atomic fact; avoids partial anchoring |
| Idempotency on `correlationId` | Idempotency on the business key `anchorId` | Survives retries with new correlation IDs |
| `hash_version` | `anchorSchema` (`sl-dlrbvp/registration-anchor/v1`) | Same purpose; versioned per document |
| Certificate / transfer functions | Certificates in 1.1.0 (PR1-M8, §8); transfers and supersession in 1.2.0 (PR1-M9, §9) | ADR-0016, ADR-0017 (both Accepted) |
| `parcels.record_hash` anchored by the certificate (ADR-0007) | Certificate commitment references the M7 registration anchor and commits the SHA-256 of the exact PDF bytes | ADR-0016 |

---

## 8. PR1-M8 certificate anchoring

**PR1-M8 — COMPLETE** (ADR-0016, Accepted).
Specification: `docs/prototype/CERTIFICATE-SPECIFICATION.md`; contract detail:
[CHAINCODE.md](CHAINCODE.md) §8; recovery:
[CERTIFICATE-REVOCATION-RECONCILIATION.md](CERTIFICATE-REVOCATION-RECONCILIATION.md).

| Item | M8 behaviour |
|---|---|
| Chaincode | `landregistry` **1.1.0**: adds `IssueCertificate`, `RevokeCertificate`, `GetCertificate`, `VerifyCertificate`, `GetCertificateHistory`, `ListCertificates`. M7 functions unchanged |
| Business key | `cert:v1:<certificate_id>`; schema `sl-dlrbvp/certificate-anchor/v1` |
| ISSUE record | References and SHA-256 commitments only, incl. `pdfSha256` (exact PDF bytes) and `snapshotSha256`; chaincode adds `docType`, `txId`, `txTimestamp`, `submitterMspId` |
| REVOKE record | Separate write-once record: reason code and `reasonSha256`, never the reason text. The issuance record is never modified |
| Cross-checks | Registration anchor `reg:v1:<registrationRef>` must exist on the ledger and agree on parcel id, parcel ref, registration ref and payload hash; at most one unrevoked certificate per parcel |
| Never on-chain | Names, contact details, IDs, addresses, the PDF, the snapshot, storage keys, revocation reason text |
| Writers / readers | Writes: `NLAMSP` only. Reads: `NLAMSP`, `DLAMSP` |
| Delivery | Same worker, lease and reconcile-first model as M7; attempts in the shared `blockchain_transactions` log |
| Certificate state | `ISSUED` is written only after a VALID commit or a ledger read-back of the identical ISSUE record |

### 8.1 Lifecycle upgrade (1.0.0 / seq 1 → 1.1.0 / seq 2)

Non-destructive: no `down`, no volume removal, no channel change; existing M7 anchors stay
readable and verify under 1.1.0 (`TestM7RegressionAfterUpgrade` in
`tests/integration/test_m8_fabric_certificates.py`).

```bash
python blockchain/scripts/fabric_network.py upgrade
```

The script builds and runs the new chaincode image first (1.1.0 code is a superset of
1.0.0, so it can serve the still-committed definition), then `deploy-chaincode.sh` has
both organisations approve and commits 1.1.0 at the committed sequence + 1, restarts the
chaincode container for the new package ID, starts adapter 0.2.0 and waits for its health.
If 1.1.0 is already committed it changes nothing. A fresh `bootstrap` commits 1.1.0 at
sequence 1.

### 8.2 Adapter 0.2.0

Allow-lists `IssueCertificate` and `RevokeCertificate` (submit, 1 argument each) and
`GetCertificate` (1), `VerifyCertificate` (2), `GetCertificateHistory` (1),
`ListCertificates` (2) (evaluate). Chaincode codes are classified:
`SL_CERTIFICATE_CONFLICT`, `SL_PARCEL_CERTIFICATE_ACTIVE` → `ANCHOR_CONFLICT`;
`SL_CERTIFICATE_NOT_FOUND`, `SL_REGISTRATION_ANCHOR_MISSING`,
`SL_REGISTRATION_ANCHOR_MISMATCH` → `CHAINCODE_VALIDATION`; all non-retryable. No business
logic is added (ADR-0015 boundaries hold).

Development topology only: single orderer, cryptogen identities, no production CA or HSM.
LEGAL VALIDATION REQUIRED: the evidential effect of a certificate ledger record.

## 9. Ownership transfer anchoring (PR1-M9)

> A transfer record is integrity evidence for a prototype transfer approved in PostgreSQL.
> It is not a conveyance. LEGAL VALIDATION REQUIRED. ADR-0017 (Accepted).

| Item | M9 behaviour |
|---|---|
| Chaincode | `landregistry` **1.2.0**, sequence 3, both orgs approved, ledger kept. Adds `AnchorOwnershipTransfer`, `GetOwnershipTransfer`, `VerifyOwnershipTransfer`, `GetParcelOwnershipChain`; `GetCertificate`/`VerifyCertificate` report supersession. M7 and M8 functions unchanged |
| Business key | `xfer:v1:<transfer_id>`; schema `sl-dlrbvp/transfer-anchor/v1` ([TRANSFER-CANONICAL-PAYLOAD.md](TRANSFER-CANONICAL-PAYLOAD.md)) |
| Record | Opaque references and SHA-256 commitments only (registration anchor, previous/new ownership state refs, previous certificate key, decision ref, ownership-state hash, payload hash, approval time) |
| Guards | Write-once; conflict never overwritten; a state has at most one successor (`SL_TRANSFER_STALE`); previous certificate must be active; replacement `IssueCertificate` needs the transfer-created, still-current state ([TRANSFER-FABRIC-CONTRACT.md](TRANSFER-FABRIC-CONTRACT.md)) |
| Adapter | 0.3.0: allow-lists and argument counts for the new functions; `SL_TRANSFER_CONFLICT`/`SL_TRANSFER_STALE` → `ANCHOR_CONFLICT`, `SL_TRANSFER_CERTIFICATE_INVALID`/`SL_CERTIFICATE_STATE_NOT_CURRENT` → `CHAINCODE_VALIDATION` (non-retryable) |
| Delivery | Same worker, leases and reconcile-first model; attempts in `blockchain_transactions.transfer_anchor_id` ([TRANSFER-RECONCILIATION.md](TRANSFER-RECONCILIATION.md)) |
| Verification | `MATCH` / `MISMATCH` / `NOT_ANCHORED` / `ANCHOR_NOT_FOUND` / `LEDGER_UNAVAILABLE` |

### 9.1 Lifecycle upgrade (1.1.0 / seq 2 → 1.2.0 / seq 3)

`python blockchain/scripts/fabric_network.py upgrade` — non-destructive, as §8.1. The
1.2.0 code is a superset of 1.1.0. Existing registration anchors and certificates verify
under 1.2.0 (`TestM7M8RegressionAfterUpgrade` in
`tests/integration/test_m9_fabric_transfers.py`). Real-network scenarios:
`fabric_scenarios.py m9`.

## 10. Release validation (PR1-M10, PR1-RC1)

No chaincode change: `landregistry` stays 1.2.0, sequence 3. The gateway adapter is
rebuilt as **0.3.1** for a patch-level dependency fix only (`@grpc/grpc-js` 1.14.0 →
1.14.6; no code change, its unit tests run in the image build).

| Proof | How |
|---|---|
| Every anchored record verifies | `python -m app.ops.ledger_scan`: each registration (`verify_parcel`), certificate (`verify_certificate`, including the stored PDF bytes) and approved transfer (`verify_transfer`) against the live ledger, `record_audit=False`. Totals per type; any `MISMATCH`, `ANCHOR_NOT_FOUND`, unreadable ledger or file fails |
| Persistence | the scan before and after restarting orderer, peers, adapter, worker and API, and after the CouchDB credential rotation: identical totals, ledger height kept |
| Bootstrap idempotency | `fabric_network.py bootstrap` re-run on the live network: channel kept, nothing re-approved or re-committed, same package id, height not reset. M10 found that a re-run immediately after Compose re-created the peers failed: the membership check met a peer that was still starting (connection refused), the script then tried to join, and the peer answered "ledger already exists". `create-channel.sh` now waits until each peer answers before deciding and treats an existing channel ledger as joined |
| Public `UNAVAILABLE` | `fabric_scenarios.py m10`: a genuine ISSUED certificate reads `UNAVAILABLE` (never `INVALID`) while the ledger is down, `VALID` after |
| Credential rotation | `FABRIC_COUCHDB_PASSWORD` rotated; old value refused by both state databases |

`fabric_network.py` now resolves container ids through Compose instead of fixed names, so
it also works under another project name or a compose override.

**Not proven, and not claimed:** production Fabric disaster recovery, multi-orderer high
availability, HSM-backed identity recovery, ledger backup and restore. PR1 runs one
development network with a single orderer and cryptogen identities.
