# Canonical anchor payload — specification v1

**Schema:** `sl-dlrbvp/registration-anchor/v1` (registration payload) and
`sl-dlrbvp/ownership-state/v1` (ownership commitment) · **Since:** PR1-M7
**Implementation:** `apps/api/app/blockchain/canonical.py` · **Golden tests:**
`apps/api/tests/test_m7_canonical.py`

> PROTOTYPE. The commitments make a registration tamper-evident; they do not make it
> legally binding. **LEGAL VALIDATION REQUIRED** before the hashes are relied on as
> evidence.

Any change to a rule below is a **new schema version**. v1 is never edited, because
anchors already on the ledger must stay verifiable.

---

## 1. Canonical JSON rules

| Concern | Rule |
|---|---|
| Encoding | UTF-8. Non-ASCII characters are emitted literally (no `\uXXXX` escapes). |
| Unicode | Every string must already be NFC; a non-NFC string is **refused**, not normalised. |
| Objects | Keys sorted by Unicode code point (Python `sort_keys=True`). |
| Whitespace | None. Separators are `,` and `:`. |
| Value types | Only string, `null`, array and object. Numbers and booleans are **refused**. |
| Integers | Base-10 strings, no sign for positives, no leading zeros (`"32628"`). |
| Decimals | Fixed scale strings, 2 places, rounding half away from zero (`"1234.50"`). |
| Nulls | Optional values are written as explicit `null`; keys are never omitted. |
| Timestamps | UTC, microsecond precision, `YYYY-MM-DDTHH:MM:SS.ffffffZ`. Naive datetimes refused. |
| Dates | `YYYY-MM-DD`. |
| Identifiers | Lowercase canonical UUID text (`xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx`). |
| Arrays | Order is significant; where a set is meant, the document defines the sort key. |
| Hash | `SHA-256` over the UTF-8 bytes of the canonical JSON, lowercase hex (64 chars). |

Strings are serialised by Python's `json.dumps` escaping rules for `"`, `\` and control
characters (`\n`, `\u0000`…), which match RFC 8259.

## 2. Geometry commitment

```
geometryHash = lower(hex(SHA-256( ST_AsEWKB(parcels.geometry, 'NDR') )))
geometryHashAlgorithm = "SHA-256/EWKB-NDR/SRID4326"
```

Computed **in PostGIS** from the authoritative registered parcel geometry
(`MultiPolygon`, SRID 4326, embedded in the EWKB). A registered parcel's geometry is
immutable (M3/M6 guards), so re-reading it reproduces the digest exactly. No client or
Python geometry library is involved.

## 3. Ownership-state document (`sl-dlrbvp/ownership-state/v1`)

The ownership interests opened by the registration decision
(`ownership_interests.registration_decision_id = decision`), sorted by `interestId`.

```json
{
  "interests": [
    {
      "interestId": "<uuid>",
      "interestType": "FREEHOLD_SOLE",
      "partyId": "<uuid of persons/institutions row>",
      "partyType": "PERSON | INSTITUTION",
      "shareDenominator": "1",
      "shareNumerator": "1",
      "sourceEvent": "INITIAL_REGISTRATION",
      "startDate": "2026-10-24"
    }
  ],
  "ownershipSchema": "sl-dlrbvp/ownership-state/v1",
  "ownershipStateRef": "osr:v1:<registration_decision_id>",
  "parcelId": "<uuid>"
}
```

Excluded on purpose: names, contact details, `is_current`, `end_date`, `closed_*`
(they change later without changing *what was registered*). `partyId` is an opaque
random database identifier; it appears only inside this document, never on the ledger.
`ownershipStateHash` is the SHA-256 of this document.

## 4. Registration payload (`sl-dlrbvp/registration-anchor/v1`)

| Field | Source | Form |
|---|---|---|
| `anchorId` | `"reg:v1:" + registration_decisions.id` | string |
| `anchorSchema` | constant | `"sl-dlrbvp/registration-anchor/v1"` |
| `areaSqm` | `parcels.area_sqm` | decimal, 2 dp |
| `districtCode` | `districts.code` | string |
| `eventType` | constant | `"INITIAL_REGISTRATION"` |
| `geometryHash` | §2 | hex |
| `geometryHashAlgorithm` | constant | `"SHA-256/EWKB-NDR/SRID4326"` |
| `landUse` | `parcels.land_use` | string or `null` |
| `measurementSrid` | `parcels.measurement_srid` | integer string |
| `ownershipStateHash` | §3 | hex |
| `ownershipStateRef` | `"osr:v1:" + decision id` | string |
| `parcelId` | `parcels.id` | uuid |
| `parcelRef` | `parcels.parcel_ref` | string |
| `perimeterM` | `parcels.perimeter_m` | decimal, 2 dp |
| `registeredAt` | `parcels.registered_at` | timestamp |
| `registrationApplicationId` | `registration_decisions.application_id` | uuid |
| `registrationRef` | `registration_decisions.id` | uuid |
| `sourceSurveyId` | `parcels.source_survey_id` | uuid |
| `surveyReviewId` | `registration_decisions.survey_review_id` | uuid |
| `tenureType` | `parcels.tenure_type` | string or `null` |

`payloadHash` is the SHA-256 of this document. It covers the geometry and ownership
commitments, so any change to geometry, ownership, measurements, classification or
provenance changes `payloadHash`.

## 5. Ledger argument

The `AnchorRegistration` argument is the canonical JSON of exactly these eleven fields
(the chaincode rejects unknown or missing fields):

`anchorSchema`, `anchorId`, `eventType`, `parcelId`, `parcelRef`, `registrationRef`,
`ownershipStateRef`, `payloadHash`, `geometryHash`, `ownershipStateHash`, `registeredAt`.

No attribute values (land use, areas, interest types) and no party identifiers are sent.

## 6. Golden vector

`tests/test_m7_canonical.py::TestGoldenVectors` pins the byte-exact output for a fixed
synthetic input (parcel `11111111-…`, decision `22222222-…`, `areaSqm "1234.50"`,
`registeredAt "2026-10-24T08:30:15.123456Z"`, `tenureType null`). Any implementation —
for example an independent verifier — must reproduce those bytes and hashes.

## 7. Snapshot integrity

`registration_anchors` stores `canonical_payload`, `ownership_state_canonical`, the three
hashes and `ledger_input`. CHECK constraints recompute
`encode(sha256(convert_to(doc, 'UTF8')), 'hex')` for both documents, and a trigger makes
the snapshot immutable. Verification recomputes the payload from live data and compares
it with the snapshot and the ledger ([BLOCKCHAIN.md](BLOCKCHAIN.md) §6).
