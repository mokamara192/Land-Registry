# Chaincode contract — `landregistry` 1.1.0

**Source:** `blockchain/chaincode/landregistry` (TypeScript, `fabric-contract-api`
2.5.8) · **Tests:** `test/landRegistry.test.ts` (run during the image build; 29 tests at
1.0.0 / M7, the 1.1.0 count will be recorded in `PR1-M8-COMPLETION.md`)
· **Deployment:** chaincode-as-a-service, see [FABRIC-NETWORK.md](FABRIC-NETWORK.md)

> PROTOTYPE. Hash-only integrity anchors for synthetic registrations and, from 1.1.0
> (PR1-M8 — COMPLETE), for prototype certificates
> ("PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"). No legal effect.

Sections 1–6 describe the M7 registration functions, unchanged in 1.1.0. Section 8
describes the M8 certificate functions.

## 1. Functions

| Function | Kind | Caller MSP | Arguments | Returns |
|---|---|---|---|---|
| `GetContractInfo` | evaluate | NLAMSP, DLAMSP | — | `{contract, version, supportedSchemas, supportedEventTypes, prototype}` |
| `AnchorRegistration` | submit | **NLAMSP only** | anchor JSON ([CANONICAL-PAYLOAD.md](CANONICAL-PAYLOAD.md) §5) | `{status: "ANCHORED" \| "ALREADY_ANCHORED", anchor}` |
| `GetRegistrationAnchor` | evaluate | NLAMSP, DLAMSP | `anchorId` | `{found: true, anchor}` or `{found: false, anchorId}` |
| `VerifyRegistration` | evaluate | NLAMSP, DLAMSP | `anchorId`, `expectedPayloadHash` | `{anchorId, found, match, anchoredPayloadHash, txId, txTimestamp}` |
| `GetParcelHistory` | evaluate | NLAMSP, DLAMSP | `parcelId` | `{parcelId, events: [anchor + keyHistory]}` (`getHistoryForKey`) |
| `ListAnchors` | evaluate | NLAMSP, DLAMSP | `pageSize` (1–100), `bookmark` | `{anchors, fetched, bookmark}` |

Certificates are added in 1.1.0 (§8). Transfers (M9) are not implemented. `eventType`
and the parcel index are shaped so they can be added without a state-model redesign.
`GetContractInfo` in 1.1.0 reports `version: "1.1.0"` and both supported schemas
(`sl-dlrbvp/registration-anchor/v1`, `sl-dlrbvp/certificate-anchor/v1`).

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

M8 used this path: 1.0.0 at sequence 1 → 1.1.0 at sequence 2, both organisations
approve, committed by `python blockchain/scripts/fabric_network.py upgrade`
(`deploy-chaincode.sh`). Non-destructive; the M7 anchors are kept and remain verifiable.
See [BLOCKCHAIN.md](BLOCKCHAIN.md) §8.1.

## 8. Certificate functions (1.1.0, PR1-M8)

Source: `src/certificate.ts` (model and validation), `src/landRegistryContract.ts`.
Specification of the inputs: `docs/prototype/CERTIFICATE-SPECIFICATION.md` §6.

| Function | Kind | Caller MSP | Arguments | Returns |
|---|---|---|---|---|
| `IssueCertificate` | submit | **NLAMSP only** | issue JSON (16 fields) | `{status: "ISSUED" \| "ALREADY_ISSUED", certificate}` |
| `RevokeCertificate` | submit | **NLAMSP only** | revocation JSON (8 fields) | `{status: "REVOKED" \| "ALREADY_REVOKED", revocation, certificate}` |
| `GetCertificate` | evaluate | NLAMSP, DLAMSP | `certificateKey` | `{found: true, certificateKey, certificate, revocation, status: "ISSUED" \| "REVOKED"}` or `{found: false, certificateKey}` |
| `VerifyCertificate` | evaluate | NLAMSP, DLAMSP | `certificateKey`, `pdfSha256` | `{certificateKey, found, match, status, issuedTxId, revoked}` |
| `GetCertificateHistory` | evaluate | NLAMSP, DLAMSP | `certificateKey` | `{certificateKey, events: [{type: ISSUANCE \| REVOCATION, record, keyHistory}]}` ordered by `txTimestamp` |
| `ListCertificates` | evaluate | NLAMSP, DLAMSP | `pageSize` (1–100), `bookmark` | `{certificates, fetched, bookmark}` (issuance records) |

State (no record is ever updated or deleted):

| Key | Value |
|---|---|
| composite `certificate` [`certificateKey`] | issuance record: the 16 input fields + `docType: "certificateIssuance"`, `txId`, `txTimestamp`, `submitterMspId` |
| composite `certificateRevocation` [`certificateKey`] | revocation record: the 8 input fields + `docType: "certificateRevocation"`, `txId`, `txTimestamp`, `submitterMspId` |
| composite `parcelCertificate` [`parcelId`, `certificateKey`] | `{certificateKey}` index entry |

`IssueCertificate`:

1. Caller MSP must be `NLAMSP`. Input parsed with the same rules as §4: ≤ 4096
   characters, JSON object, unknown fields refused, every field a string with an exact
   format; `certificateSchema` supported (`SL_SCHEMA_UNSUPPORTED`); `eventType`
   `CERTIFICATE_ISSUED`; `certificateKey` = `cert:v1:` + `certificateId`;
   `registrationAnchorKey` = `reg:v1:` + `registrationRef`; `issuanceContext`
   `INITIAL_REGISTRATION` only; `certificateNumber` Crockford pattern; `generatedAt` a
   real UTC microsecond instant.
2. Same key, identical fields → `ALREADY_ISSUED`, no write; different fields →
   `SL_CERTIFICATE_CONFLICT`.
3. Registration anchor must exist (`SL_REGISTRATION_ANCHOR_MISSING`) and agree on
   `parcelId`, `registrationRef`, `payloadHash` and `parcelRef`
   (`SL_REGISTRATION_ANCHOR_MISMATCH`).
4. Any other certificate of the parcel without a revocation record →
   `SL_PARCEL_CERTIFICATE_ACTIVE` (one unrevoked certificate per parcel).
5. Writes the record and index; emits `CertificateIssued` with `certificateKey`,
   `certificateSchema`, `parcelRef`, `pdfSha256` only.

`RevokeCertificate`: caller `NLAMSP`; `eventType` `CERTIFICATE_REVOKED`; `reasonCode` ∈
`ISSUED_IN_ERROR`, `DATA_CORRECTION_REQUIRED`, `FRAUD_SUSPECTED`, `SYNTHETIC_TEST`;
`reasonSha256` 64-hex; certificate must be on the ledger (`SL_CERTIFICATE_NOT_FOUND`) with
the same `certificateId`; identical replay → `ALREADY_REVOKED`, different revocation →
`SL_CERTIFICATE_CONFLICT`. Writes a separate record; the issuance record is untouched.
Emits `CertificateRevoked` with `certificateKey` and `reasonCode` only.

Additional error codes (classified by adapter 0.2.0):

| Code | Classification | Retryable |
|---|---|---|
| `SL_CERTIFICATE_CONFLICT` | `ANCHOR_CONFLICT` | no |
| `SL_PARCEL_CERTIFICATE_ACTIVE` | `ANCHOR_CONFLICT` | no |
| `SL_CERTIFICATE_NOT_FOUND` | `CHAINCODE_VALIDATION` | no |
| `SL_REGISTRATION_ANCHOR_MISSING` | `CHAINCODE_VALIDATION` | no |
| `SL_REGISTRATION_ANCHOR_MISMATCH` | `CHAINCODE_VALIDATION` | no |

Privacy: no name, contact detail, ID number, address, storage key, document, geometry,
snapshot or reason text is accepted; the exact-field rule makes adding one a schema
change (`tests/integration/test_m8_fabric_certificates.py::test_ledger_privacy` inspects
the real ledger). SUPERSEDED is not a chaincode state in 1.1.0; M9 needs a new version and
sequence to add a TRANSFER context and supersession.
