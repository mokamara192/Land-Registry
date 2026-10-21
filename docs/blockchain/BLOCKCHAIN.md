# BLOCKCHAIN — SL-DLRBVP PR1

**Status:** Design set at PR1-M0. Network, chaincode and gateway are implemented in PR1-M7.
**Platform:** Hyperledger Fabric (permissioned) · **Decisions:** ADR-0003, ADR-0007

> PROTOTYPE. Development network, test identities, synthetic data.
> The ledger is an integrity witness. It is **not** a legal register of ownership.
> **LEGAL VALIDATION REQUIRED** on the evidentiary status of a ledger anchor under
> Sierra Leone law.

---

## 1. Role of the ledger

| | Relational database (PostGIS) | Hyperledger Fabric |
|---|---|---|
| Holds | Authoritative business records | Hashes, references, events, timestamps |
| Mutable | Yes, with append-only history where required | No |
| Contains personal data | Yes (synthetic in PR1) | **Never** |
| Authority | System of record | Integrity and audit witness |

Prohibited: Ethereum, Solidity, NFTs, tokens, cryptocurrency, any public chain.

---

## 2. Development topology

```
Org NLA (NationalLandAuthority)      Org DLA (DistrictLandAuthority)
  peer0.nla.sl-dlrbvp.local            peer0.dla.sl-dlrbvp.local
  ca.nla.sl-dlrbvp.local               ca.dla.sl-dlrbvp.local
  CouchDB state DB                     CouchDB state DB

OrdererOrg: orderer.sl-dlrbvp.local  (Raft, single node — dev only)
Channel:    landchannel              (members: NLA, DLA)
Endorsement: AND('NLAMSP.peer','DLAMSP.peer')
Client:     FastAPI BlockchainService via Fabric Gateway (gRPC, mTLS), NLA app identity
```

Dev-only simplifications that must not reach production: single orderer node, cryptogen
test material, locally generated TLS certificates, both peers on one host, no HSM.

Fabric runs under a separate Docker Compose profile so it can be started only when
needed.

---

## 3. Chaincode `landregistry`

TypeScript, `fabric-contract-api`. All arguments are references, hashes, enums or
timestamps.

| Function | Type | Arguments | Effect |
|---|---|---|---|
| `registerParcel` | submit | `parcelId`, `recordHash`, `districtCode`, `approvalRef`, `timestamp`, `correlationId` | Create parcel anchor |
| `registerOwnership` | submit | `parcelId`, `ownershipRef`, `ownershipHash`, `effectiveAt`, `approvalRef`, `correlationId` | Create current ownership anchor |
| `transferOwnership` | submit | `parcelId`, `previousOwnershipRef`, `newOwnershipRef`, `newOwnershipHash`, `transferRef`, `effectiveAt`, `correlationId` | Close previous anchor, open new, preserve history |
| `issueCertificate` | submit | `certificateNo`, `parcelId`, `ownershipRef`, `certificateHash`, `issuedAt`, `correlationId` | Record certificate anchor as ACTIVE |
| `revokeCertificate` | submit | `certificateNo`, `reasonCode`, `revokedAt`, `correlationId` | Mark anchor REVOKED |
| `supersedeCertificate` | submit | `certificateNo`, `successorCertificateNo`, `supersededAt`, `correlationId` | Mark anchor SUPERSEDED |
| `verifyRecord` | evaluate | `recordType`, `recordId`, `expectedHash` | Return match result and anchor status |
| `getParcelHistory` | evaluate | `parcelId` | Return ordered key history |

Guards inside the chaincode:
- Hash arguments must be 64-character lowercase hex, which blocks accidental PII anchoring.
- Submits are idempotent on `correlationId`; a replay returns the original result.
- `transferOwnership` refuses to run if the parcel anchor has no current ownership anchor.
- `supersedeCertificate` refuses to point a certificate at itself.

---

## 4. On-chain / off-chain rule

**On-chain:** parcel reference, record hash, ownership state reference and hash,
certificate number and hash, registration/transfer/approval event types, timestamps,
transaction reference.

**Off-chain only:** full personal records, national ID references, contact details,
addresses, survey photos, documents, detailed ownership records, application content,
dispute data, private officer notes, full parcel geometry.

Rationale: an immutable ledger and personal-data erasure rights are fundamentally in
tension. Anchoring hashes preserves verifiability without placing personal data beyond
correction or deletion. **LEGAL VALIDATION REQUIRED** on applicable data-protection
obligations.

---

## 5. Hashing

`hash = SHA256(canonical_json(projection))` with a declared `hash_version`, sorted keys,
fixed numeric precision, RFC 3339 UTC timestamps and UTF-8 without insignificant
whitespace. Geometry contributes as `SHA256(EWKB)` computed in PostGIS so re-reading the
stored geometry reproduces the digest exactly. Per-entity projections are defined
alongside the implementation in M7 and must not change without a `hash_version` bump.

Two hashes are anchored and verified independently: `parcels.record_hash` (record
projection) and `certificates.content_hash` (PDF bytes).

---

## 6. Submission lifecycle and failure handling

```
database commit (parcel + ownership + audit)
   └─► blockchain_transactions row: status = PENDING
        └─► async submit via Fabric Gateway (retry with backoff)
             ├─ success → status = CONFIRMED, tx_id + confirmed_at stored
             │             └─► certificate issuance proceeds
             └─ failure → status = FAILED, error recorded
                           └─► certificate is NOT issued
                           └─► officer sees "awaiting ledger confirmation"
```

Anchoring never runs inside the approval database transaction, so a ledger timeout cannot
roll back a valid registration. Pending work is re-driven at API startup.

**Absolute rule:** no milestone may ship a fabricated transaction ID or a simulated ledger
response. If Fabric is unavailable, the system reports an honest pending state.

---

## 7. Verification path

`verifyRecord` is evaluated (not submitted) during public certificate verification. A
`VALID` result requires: certificate found, status `ACTIVE`, recomputed record hash
matches, recomputed certificate content hash matches, and the ledger anchor confirms both.
Any mismatch returns `INVALID`; non-active statuses return `REVOKED`, `SUSPENDED` or
`SUPERSEDED` with a pointer to the successor certificate.
