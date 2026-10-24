# Chaincode contract — `landregistry` 1.0.0

**Source:** `blockchain/chaincode/landregistry` (TypeScript, `fabric-contract-api`
2.5.8) · **Tests:** `test/landRegistry.test.ts` (29 tests, run during the image build)
· **Deployment:** chaincode-as-a-service, see [FABRIC-NETWORK.md](FABRIC-NETWORK.md)

> PROTOTYPE. Hash-only integrity anchors for synthetic registrations. No legal effect.

## 1. Functions

| Function | Kind | Caller MSP | Arguments | Returns |
|---|---|---|---|---|
| `GetContractInfo` | evaluate | NLAMSP, DLAMSP | — | `{contract, version, supportedSchemas, supportedEventTypes, prototype}` |
| `AnchorRegistration` | submit | **NLAMSP only** | anchor JSON ([CANONICAL-PAYLOAD.md](CANONICAL-PAYLOAD.md) §5) | `{status: "ANCHORED" \| "ALREADY_ANCHORED", anchor}` |
| `GetRegistrationAnchor` | evaluate | NLAMSP, DLAMSP | `anchorId` | `{found: true, anchor}` or `{found: false, anchorId}` |
| `VerifyRegistration` | evaluate | NLAMSP, DLAMSP | `anchorId`, `expectedPayloadHash` | `{anchorId, found, match, anchoredPayloadHash, txId, txTimestamp}` |
| `GetParcelHistory` | evaluate | NLAMSP, DLAMSP | `parcelId` | `{parcelId, events: [anchor + keyHistory]}` (`getHistoryForKey`) |
| `ListAnchors` | evaluate | NLAMSP, DLAMSP | `pageSize` (1–100), `bookmark` | `{anchors, fetched, bookmark}` |

Transfers (M9) and certificates (M8) are not implemented. `eventType` and the parcel
index are shaped so they can be added without a state-model redesign.

## 2. State

| Key | Value |
|---|---|
| composite `anchor` [`anchorId`] | the anchor record (stable, sorted-key JSON) |
| composite `parcelAnchor` [`parcelId`, `anchorId`] | `{anchorId}` index entry |

The record is the eleven input fields plus `docType: "registrationAnchor"`, `txId`
(`stub.getTxID()`), `txTimestamp` (transaction header time, ISO-8601 ms) and
`submitterMspId`. Serialisation is deterministic so both endorsers produce identical
write sets.

## 3. Semantics of `AnchorRegistration`

1. Caller MSP must be `NLAMSP` (`SL_ACCESS_DENIED` otherwise).
2. Input is parsed and validated (below).
3. Same `anchorId`, identical fields → **`ALREADY_ANCHORED`**, no write, no event.
4. Same `anchorId`, different content → **`SL_ANCHOR_CONFLICT`**; never overwritten.
5. Another `INITIAL_REGISTRATION` anchor for the same `parcelId` →
   **`SL_PARCEL_ALREADY_ANCHORED`**.
6. Otherwise both keys are written and the `RegistrationAnchored` event is emitted with
   `{anchorId, anchorSchema, eventType, parcelRef, payloadHash}` only.

Two concurrent submissions of a new anchor both endorse; the orderer commits one and
the other is invalidated by Fabric MVCC (`MVCC_READ_CONFLICT`), so the key is written
once. This is exercised against the real network in
`tests/integration/test_m7_fabric_ledger.py`.

## 4. Validation (the chaincode trusts no caller, including the backend)

* Argument ≤ 4096 characters, a JSON object.
* **Unknown fields are refused**, so personal data cannot be added under a new key.
* Every field present and a string; exact formats: UUIDs; `parcelRef`
  `^SL-[A-Z]{2,6}-[0-9]{6}$`; hashes `^[0-9a-f]{64}$`; `anchorId`
  `reg:v1:<uuid>` and equal to `reg:v1:` + `registrationRef`; `ownershipStateRef`
  `osr:v1:<uuid>`; `registeredAt` `YYYY-MM-DDTHH:MM:SS.ffffffZ` and a real instant.
* `anchorSchema` must be supported (`SL_SCHEMA_UNSUPPORTED`); `eventType` must be
  `INITIAL_REGISTRATION`.

## 5. Error codes

Errors are thrown as `<CODE>: <detail>`. The adapter classifies on the code.

| Code | Classification | Retryable |
|---|---|---|
| `SL_VALIDATION` | `CHAINCODE_VALIDATION` | no |
| `SL_SCHEMA_UNSUPPORTED` | `CHAINCODE_VALIDATION` | no |
| `SL_ANCHOR_CONFLICT` | `ANCHOR_CONFLICT` | no |
| `SL_PARCEL_ALREADY_ANCHORED` | `ANCHOR_CONFLICT` | no |
| `SL_ACCESS_DENIED` | `AUTHORIZATION_FAILURE` | no |

## 6. Endorsement and access

Endorsement policy `AND('NLAMSP.peer','DLAMSP.peer')`: both synthetic authorities'
peers must execute and sign every anchor. Write access is additionally restricted in
the contract to the NLAMSP client identity. `self-test.sh` proves on the real network
that a DLAMSP identity is refused and writes nothing.

## 7. Upgrades

A new contract version is a new chaincode definition (version + sequence) approved by
both organisations (`LifecycleEndorsement` = MAJORITY). A new payload schema version is
added to `SUPPORTED_ANCHOR_SCHEMAS`; v1 stays readable and verifiable.
