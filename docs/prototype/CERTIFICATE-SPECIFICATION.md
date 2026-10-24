# Prototype certificate specification — v1

**Status: PR1-M8 — COMPLETE.** Decision record:
ADR-0016 (Accepted), building on ADR-0007.
**Schemas:** `sl-dlrbvp/certificate-snapshot/v1` (snapshot), `sl-dlrbvp/certificate-anchor/v1`
(ledger commitments) · **Template:** `pr1-certificate-v1`
**Implementation:** `apps/api/app/blockchain/certificate_canonical.py`,
`apps/api/app/services/certificate_render.py`

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** Issued under the label
> "SL-DLRBVP Prototype Registry Authority", a fictional authority. No real authority's name,
> crest, seal or signature is used. **LEGAL VALIDATION REQUIRED** for the certificate
> format, issuing authority, signature and stamp requirements, and evidential effect.

Any change to a rule below is a **new schema or template version**; v1 is never edited,
because issued certificates must stay verifiable.

---

## 1. Snapshot (`sl-dlrbvp/certificate-snapshot/v1`)

Every value printed on the certificate, frozen at preparation and stored in
`certificates.snapshot_canonical` (≤ 16 000 characters). It stays in PostgreSQL and is
never sent to the ledger. Exactly these keys:

| Key | Source / form |
|---|---|
| `snapshotSchema` | `sl-dlrbvp/certificate-snapshot/v1` |
| `templateVersion` | `pr1-certificate-v1` |
| `prototypeNotice` | `PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE` |
| `issuingAuthority` | `CERTIFICATE_ISSUING_AUTHORITY` (default `SL-DLRBVP Prototype Registry Authority`) |
| `certificateId` | certificate UUID |
| `certificateNumber` | §3 |
| `publicVerificationId` | §4 |
| `verificationUrl` | `<PUBLIC_VERIFICATION_BASE_URL>/verify/<publicVerificationId>` |
| `issuanceContext` | `INITIAL_REGISTRATION` |
| `parcelId`, `parcelRef` | `parcels.id`, `parcels.parcel_ref` |
| `districtCode`, `districtName` | `districts.code`, `districts.name` |
| `communityName` | `communities.name` or `null` |
| `areaSqm` | `parcels.area_sqm`, decimal string, 2 places |
| `measurementSrid` | `parcels.measurement_srid`, integer string (PR1: `"32628"`) |
| `landUse`, `tenureType` | `parcels.land_use`, `parcels.tenure_type` or `null` |
| `registeredAt` | `parcels.registered_at`, UTC microsecond timestamp |
| `registrationDate` | UTC date of `registered_at` |
| `registrationRef` | `registration_decisions.id` |
| `registrationApplicationRef` | `registration_applications.reference_no` |
| `registrationAnchorKey` | M7 `reg:v1:<decision>` |
| `registrationPayloadHash` | M7 anchor `payload_sha256` |
| `registrationAnchorTxId` | M7 anchor `fabric_tx_id` |
| `ownershipStateRef` | M7 `osr:v1:<decision>` |
| `owners` | array ordered by ownership-interest id, each `{displayName, partyType (PERSON \| INSTITUTION), interestType, shareNumerator, shareDenominator}` (shares as integer strings); at least one |
| `generatedAt` | server UTC time of preparation, microsecond timestamp |

The snapshot may contain the owner display name because the certificate face shows it
(ADR-0007). It never contains contact details, identity numbers, documents, geometry or
storage keys. A CHECK constraint recomputes `snapshot_sha256` from the stored text.

## 2. Template version policy and PDF content

- The PDF is rendered **once**, from the snapshot only (never from live tables), by
  WeasyPrint 70.0 in the API. Old certificates are **never re-rendered**: re-rendering
  would change the bytes and break the anchored hash. A new layout is a new
  `templateVersion`; the renderer refuses a snapshot prepared for another version.
- Fonts: DejaVu Sans / DejaVu Sans Mono (installed in the API image). A4.
- Rendered size cap 2 MiB (`MAX_RENDERED_PDF_BYTES`); the database allows up to 5 MiB.
- Required content (template `pr1-certificate-v1`):
  - "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE" at the top and the bottom of the
    page, and in the page footer together with the template version;
  - a diagonal watermark "PROTOTYPE · NOT A TITLE";
  - the title "Prototype Land Registration Certificate" and a statement that the
    document is generated from synthetic data and does not register land or prove title;
  - certificate number, parcel reference, owner(s) of record with interest type and
    share, location (community, district), authoritative area with its EPSG code, land
    use / tenure, registration date, certificate date (UTC) with the full `generatedAt`,
    issuing authority, registration application reference and anchor key;
  - the QR code (`QR-DESIGN.md`) with alt text, the verification URL and reference, an
    explanation that the QR shows the **current** status and does not itself state
    validity, and how to use the file check;
  - a statement that the issuing authority is fictional and that no official Sierra
    Leone authority issued, signed or sealed the document, plus the LEGAL VALIDATION
    REQUIRED text.
- HTML metadata, carried into the PDF document information by WeasyPrint: title
  `Prototype certificate <number>`, author = issuing authority, description = prototype
  notice, generator `SL-DLRBVP PR1 pr1-certificate-v1`.
- No government name, crest, seal or signature.

## 3. Certificate number

`SLP-YYYY-XXXX-XXXX`: `YYYY` is the UTC year of `generatedAt`; the eight `X` are 40
random bits in Crockford base32 (`0-9 A-H J K M N P-T V-Z`, no I, L, O, U), from
`secrets`. Not sequential, so it reveals nothing about registry size and is costly to
enumerate. Unique by constraint; a collision retries. The public lookup upper-cases input.

## 4. Public verification id

`secrets.token_urlsafe(24)`: 192 random bits, 32 URL-safe characters
(`^[A-Za-z0-9_-]{32}$`), unique by constraint. Opaque; it is the only value in the QR.

## 5. Time semantics

| Value | Meaning | Where shown |
|---|---|---|
| `registeredAt` / `registrationDate` | When the M6 registration was recorded (UTC) | PDF, officer page, public `registrationDate` |
| `generatedAt` | Server UTC time the snapshot and PDF were generated; printed as the **certificate date** | PDF, officer page, citizen and public `certificateDate` (date part) |
| Ledger `txTimestamp` | Fabric transaction header time of `IssueCertificate` / `RevokeCertificate` (ISO, ms), stored as `ledger_tx_timestamp` | Officer commitments |
| `issued_at` | Database time at which the backend recorded the confirmed ISSUE commitment (`ISSUED`) | Officer page *Issued (ledger confirmed)*, citizen `issuedAt`, public `validFrom` (date) |
| `revoked_at` | Server time of revocation (off-chain, immediate); also committed as `revokedAt` | Officer page, citizen `revokedAt`, public `revokedOn` (date) |

The PDF cannot carry `issued_at`: it is rendered before the ledger confirms it.

## 6. Ledger commitments (`sl-dlrbvp/certificate-anchor/v1`)

Business key `cert:v1:<certificateId>`. The argument is the canonical JSON of exactly
these fields, stored verbatim in `certificate_ledger_events.ledger_input`; the chaincode
refuses missing or extra fields.

**ISSUE** (`IssueCertificate`, `eventType` `CERTIFICATE_ISSUED`), 16 fields:
`certificateSchema`, `certificateKey`, `eventType`, `certificateId`, `certificateNumber`,
`parcelId`, `parcelRef`, `registrationRef`, `registrationAnchorKey`,
`registrationPayloadHash`, `ownershipStateRef`, `pdfSha256`, `snapshotSha256`,
`templateVersion`, `issuanceContext`, `generatedAt`.

**REVOKE** (`RevokeCertificate`, `eventType` `CERTIFICATE_REVOKED`), 8 fields:
`certificateSchema`, `certificateKey`, `eventType`, `certificateId`, `revocationRef`
(random UUID per revocation), `reasonCode`, `reasonSha256`, `revokedAt`.

The chaincode adds `docType`, `txId`, `txTimestamp`, `submitterMspId`.

## 7. Hashing

| Hash | Input |
|---|---|
| `pdfSha256` | SHA-256 of the **exact final PDF bytes** as stored (also object metadata `sha256`, and the `X-Certificate-Sha256` download header) |
| `snapshotSha256` | SHA-256 of the canonical snapshot JSON |
| `ledger_input_sha256` | SHA-256 of the canonical ledger argument (CHECK-recomputed in SQL) |
| `reasonSha256` | SHA-256 of the UTF-8 revocation reason text, trimmed |

Canonical JSON rules are shared with M7 (`docs/blockchain/CANONICAL-PAYLOAD.md` §1):
UTF-8 with literal non-ASCII, NFC required, keys sorted, no whitespace, strings / `null` /
arrays / objects only (integers and decimals as strings), UTC microsecond timestamps,
explicit `null`, lowercase hex SHA-256. Hashing the HTML or the template instead of the
PDF would not detect file tampering (ADR-0016).

## 8. Never on-chain

Owner names, contact details, identity numbers, addresses, geometry, documents, photos,
the PDF itself, the snapshot, object-storage keys or URLs, the public verification id,
and the revocation reason text. The PDF is stored only in the private `certificates`
bucket under an opaque key `certificates/YYYY/MM/DD/<uuid>.pdf`.
