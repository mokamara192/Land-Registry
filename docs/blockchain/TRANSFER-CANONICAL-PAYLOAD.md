# Transfer canonical payload — `sl-dlrbvp/transfer-anchor/v1` (PR1-M9)

Implementation: `apps/api/app/blockchain/transfer_canonical.py`. Encoding rules are those
of the M7 registration anchor ([CANONICAL-PAYLOAD.md](CANONICAL-PAYLOAD.md)):

- UTF-8; keys sorted by code point; separators `,` and `:`; no whitespace;
  `ensure_ascii=False`; NFC strings.
- Only strings, `null`, arrays and objects. Integers and shares are base-10 strings.
- Timestamps UTC with exactly six fractional digits `YYYY-MM-DDTHH:MM:SS.ffffffZ`;
  dates `YYYY-MM-DD`.
- Every hash is lowercase hex SHA-256 over the UTF-8 bytes.
- `null` is written for an absent optional value; keys are never omitted.

Changing any rule or field is a new schema version, never an edit of v1.

## 1. Request snapshot `sl-dlrbvp/transfer-request/v1` (PostgreSQL only)

`requestSchema, transferId, transferRef, parcelId, parcelRef, fromInterestId, fromPartyId,
expectedOwnershipStateRef, newOwnershipStateRef, toPartyId, toRecipientRef, interestType,
shareNumerator, shareDenominator, notes (string|null), requestedAt`.
Stored as `ownership_transfers.request_canonical` with `request_sha256`; immutable.

## 2. New ownership state `sl-dlrbvp/ownership-state/v1`

The M7 ownership document shape for the state the transfer creates:
`{ownershipSchema, ownershipStateRef = "osr:v1:<transfer_id>", parcelId, interests: [
{interestId, interestType, partyId, partyType, shareDenominator, shareNumerator,
sourceEvent: "TRANSFER", startDate}]}`. Only its SHA-256 (`ownershipStateHash`) leaves
PostgreSQL.

## 3. Transfer payload `sl-dlrbvp/transfer-anchor/v1`

| Field | Value |
|---|---|
| `transferSchema` | `sl-dlrbvp/transfer-anchor/v1` |
| `transferKey` | `xfer:v1:<transfer_id>` |
| `eventType` | `OWNERSHIP_TRANSFER` |
| `transferId`, `transferRef` | the transfer |
| `parcelId`, `parcelRef` | the parcel |
| `registrationAnchorKey`, `registrationPayloadHash` | the M7 registration anchor it rests on |
| `previousOwnershipStateRef`, `previousInterestId` | the state and interest it closes |
| `newOwnershipStateRef`, `newInterestId` | the state and interest it opens |
| `interestType`, `shareNumerator`, `shareDenominator` | `FREEHOLD_SOLE`, `"1"`, `"1"` |
| `previousCertificateKey` | `cert:v1:<id>` of the superseded certificate, or `null` |
| `decisionRef` | the decision id |
| `requestSha256` | the request snapshot hash |
| `approvedAt`, `effectiveDate` | approval timestamp and date |
| `ownershipStateHash` | SHA-256 of §2 |

`payloadHash` = SHA-256 of the canonical payload (stored as `transfer_anchors.payload_sha256`).

## 4. Ledger input (exact `AnchorOwnershipTransfer` argument, strings only, this order)

`transferSchema, transferKey, eventType, transferId, parcelId, parcelRef,
registrationAnchorKey, registrationPayloadHash, previousOwnershipStateRef,
newOwnershipStateRef, previousCertificateKey ("" when none), decisionRef,
ownershipStateHash, payloadHash, approvedAt`.

No name, recipient code, contact detail, identity number, address, note text, document or
storage key is ever in the ledger input. Personal identifiers (party ids) appear only
inside the hashed ownership state.

## Verification

`verify_transfer` rebuilds §2–§4 from the live tables and checks: snapshot self-consistent;
live documents equal the stored snapshot; the ledger record equals the stored ledger input
(and the recorded tx id); the previous certificate (if any) is superseded on the ledger by
this transfer key. All true → `MATCH`; any false → `MISMATCH` (recorded, never repaired);
no ledger row → `ANCHOR_NOT_FOUND`; unreadable ledger → `LEDGER_UNAVAILABLE`.
