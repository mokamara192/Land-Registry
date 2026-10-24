# BLOCKCHAIN — SL-DLRBVP PR1

**Status:** Implemented in PR1-M7 (registration anchoring). Certificate anchoring is
PR1-M8; transfer anchoring is PR1-M9.
**Platform:** Hyperledger Fabric 2.5 LTS (permissioned) · **Decisions:** ADR-0003,
ADR-0007, ADR-0015 (gateway adapter — Accepted)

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
Chaincode:  landregistry 1.0.0        chaincode-as-a-service (fabric-chaincode container)
Endorsement: AND('NLAMSP.peer','DLAMSP.peer')
Client:     internal adapter (fabric-gateway, official @hyperledger/fabric-gateway)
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
never "repaired". Public certificate verification is PR1-M8.

---

## 7. Changes from the PR1-M0 design (recorded, not silent)

| M0 design | M7 implementation | Why |
|---|---|---|
| Fabric CA per org | cryptogen development identities | ADR-0003 allows dev material; fewer moving parts. Fabric CA 1.5.20 is pinned in research notes but not used |
| FastAPI calls Fabric Gateway directly | Internal Node adapter (ADR-0015) | No official Python Gateway SDK |
| `registerParcel` + `registerOwnership` | One `AnchorRegistration` with geometry + ownership commitments | One registration decision is one atomic fact; avoids partial anchoring |
| Idempotency on `correlationId` | Idempotency on the business key `anchorId` | Survives retries with new correlation IDs |
| `hash_version` | `anchorSchema` (`sl-dlrbvp/registration-anchor/v1`) | Same purpose; versioned per document |
| Certificate / transfer functions | Not implemented | PR1-M8 / PR1-M9 scope |
