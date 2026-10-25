# Transfer Fabric contract — `landregistry` 1.2.0 (PR1-M9)

The existing `landregistry` chaincode is **extended, not replaced**: version 1.2.0,
lifecycle sequence 3, approved by both orgs (NLAMSP, DLAMSP), ledger volumes kept. All
M7 registration and M8 certificate functions are unchanged. Source:
`blockchain/chaincode/landregistry/src/{landRegistryContract.ts,transfer.ts}`; adapter
0.3.0 (`blockchain/gateway`) allow-lists the new functions.

> A transfer record is an **integrity witness** for a prototype transfer approved off-chain
> in PostgreSQL (the system of record). It is not a conveyance and has no legal effect.

## Functions

| Function | Kind | Who | Purpose |
|---|---|---|---|
| `AnchorOwnershipTransfer(transferJson)` | submit | NLAMSP only | Record one transfer (write-once) |
| `GetOwnershipTransfer(transferKey)` | evaluate | NLAMSP, DLAMSP | `{found, transfer, keyHistory}` |
| `VerifyOwnershipTransfer(transferKey, expectedPayloadHash)` | evaluate | both | `{found, match, anchoredPayloadHash, txId}` |
| `GetParcelOwnershipChain(parcelId)` | evaluate | both | registration state → transfers in order → current state |
| `GetCertificate` / `VerifyCertificate` | evaluate | both | now also report `supersession` / `superseded` and status `SUPERSEDED` |

## `AnchorOwnershipTransfer` rules

1. Input validated strictly (exact field set and formats, ≤ 4096 chars; see
   [TRANSFER-CANONICAL-PAYLOAD.md](TRANSFER-CANONICAL-PAYLOAD.md) §4); unknown fields refused.
2. Same `transferKey`, identical fields → `ALREADY_ANCHORED`, nothing written.
   Same key, different fields → `SL_TRANSFER_CONFLICT`; never overwritten.
3. The registration anchor must exist and agree on parcel, reference and payload hash.
4. `previousOwnershipStateRef` must be the registration state or a state created by an
   earlier transfer **and** still current (no successor) — otherwise `SL_TRANSFER_STALE`.
   A state has at most one successor, so two transfers of one state can never both land.
5. `newOwnershipStateRef` must not exist yet (`SL_TRANSFER_CONFLICT`).
6. `previousCertificateKey` (if not `""`) must be an issued, unrevoked, unsuperseded
   certificate of the parcel (`SL_TRANSFER_CERTIFICATE_INVALID`); a supersession record
   is written for it.
7. Writes (all write-once): the transfer record, the parcel→transfer index, the new-state
   index, the previous-state successor pointer, the certificate supersession record.
   Emits `OwnershipTransferred` (opaque references and hashes only).

## `IssueCertificate` (1.2.0 additions)

- Context `TRANSFER` requires the ownership state to be one a transfer created.
- Any ownership state that already has a successor is refused
  (`SL_CERTIFICATE_STATE_NOT_CURRENT`).
- A superseded certificate is inactive, so it does not block the replacement.

## Error classification (adapter 0.3.0)

| Chaincode code | Backend class | Retryable |
|---|---|---|
| `SL_TRANSFER_CONFLICT`, `SL_TRANSFER_STALE` | `ANCHOR_CONFLICT` | no |
| `SL_TRANSFER_CERTIFICATE_INVALID`, `SL_CERTIFICATE_STATE_NOT_CURRENT` | `CHAINCODE_VALIDATION` | no |
| peer/orderer unreachable, timeout | `LEDGER_UNAVAILABLE` / `TIMEOUT` | yes |
| commit status unknown | `UNKNOWN_OUTCOME` (reconcile) | yes |

No mutable "current owner" record exists on-chain; the current state is derived by
following successor pointers. No personal data is on-chain.
