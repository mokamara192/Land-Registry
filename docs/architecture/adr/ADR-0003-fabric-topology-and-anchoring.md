# ADR-0003 — Hyperledger Fabric topology and hash-only anchoring

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

The prototype must use Hyperledger Fabric as a permissioned trust and audit layer, submit
real development transactions, and never place personal data on an immutable ledger.
Public chains, tokens and NFTs are prohibited.

## Decision

**Topology (development only):**

| Element | Choice |
|---|---|
| Organisations | `NationalLandAuthority` (NLA), `DistrictLandAuthority` (DLA) |
| Peers | one peer per org, CouchDB state database |
| Orderer | single Raft node (dev simplification) |
| Channel | `landchannel`, both orgs as members |
| Endorsement | `AND('NLAMSP.peer','DLAMSP.peer')` — both orgs must endorse |
| Identities | cryptogen-generated test material, mTLS with local test certificates |
| Client | Fabric Gateway (gRPC) from the FastAPI `BlockchainService`, NLA app identity |

**Chaincode `landregistry` (TypeScript, `fabric-contract-api`):**
`registerParcel`, `registerOwnership`, `transferOwnership`, `issueCertificate`,
`revokeCertificate`, `supersedeCertificate`, `verifyRecord`, `getParcelHistory`.

`supersedeCertificate` is added beyond the required list so supersession during transfer
is a distinct ledger event rather than an overloaded revocation.

**Anchoring rules:**
- Payloads carry only references, hashes, event types and timestamps. Hash fields must be
  64-character lowercase hex; the chaincode rejects anything else, which prevents
  accidental PII anchoring.
- Submissions are idempotent on a `correlationId`; retries cannot double-anchor.
- Anchoring is an asynchronous retried job after the database commit. On failure the
  record exists with `blockchain_status = PENDING`, **no certificate is issued**, and the
  officer sees an explicit awaiting-confirmation state.
- The ledger is an integrity witness. The relational database remains the system of
  record, and the ledger is never presented as legal ownership authority.

## Consequences

- Real transactions with real tx IDs; no simulated responses anywhere.
- Dual-org endorsement demonstrates the trust model but means both peers must be healthy
  for writes.
- Two peers plus two CouchDB instances plus an orderer add significant local resource
  cost; mitigated by a separate Compose profile so Fabric runs only when needed.
- Dev-only simplifications (single orderer, test crypto material) must be replaced in
  production and are listed as such.

## Alternatives considered

- **Ethereum/Solidity, tokens, NFTs:** prohibited.
- **Single-org Fabric network:** rejected; would not demonstrate multi-party endorsement,
  the point of using a permissioned ledger.
- **Storing full records on-chain:** prohibited by the on-chain/off-chain rule.
- **Synchronous anchoring inside the approval transaction:** rejected; a ledger timeout
  would roll back a valid registration.
