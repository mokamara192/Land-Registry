# Public certificate verification (PR1-M8)

**Status: PR1-M8 — COMPLETE.** Decision records:
ADR-0010 (Accepted), ADR-0016 (Accepted).
**Implementation:** `apps/api/app/api/v1/routers/public.py`,
`apps/api/app/services/public_verification.py`, `apps/api/app/services/name_masking.py`,
`apps/web/src/app/verify/**`, `apps/web/src/components/verify/VerificationResult.tsx`

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** A result describes a synthetic
> prototype record. It does not confirm legal ownership of land. **LEGAL VALIDATION
> REQUIRED** for the evidential meaning of a verification result and for the public
> disclosure level.

## 1. Routes

No login, no session, no bearer token.

| Web page (portal) | API call (server-side from the portal) |
|---|---|
| `/verify` — entry page: number form, QR explanation, the two kinds of check | — |
| `/verify/<publicId>` — opened by the QR | `GET /api/v1/public/certificates/{publicId}` |
| `/verify/number?number=SLP-…` — number form target | `GET /api/v1/public/certificate-numbers/{number}` |
| `POST /verify/<publicId>/check` — PDF file form (same-origin, multipart) | `POST /api/v1/public/certificates/{publicId}/pdf-check` |

**Approved S-10 amendment (PR1-M8 closure; `PR1-SCOPE.md` §3b).**

- **Public parcel-reference search is intentionally excluded from PR1.** Parcel references
  are sequential and ADR-0010 does not approve a parcel-indexed public lookup.
- Public verification remains available through the certificate number and the opaque QR
  reference.
- **`SUSPENDED` is deferred.** PR1 has no suspension lifecycle, so it is not a public
  result.
- **`UNAVAILABLE`** means the verification could not be completed right now (ledger or
  stored file unreadable).
  - It is a temporary inability to verify, **never** `INVALID`.
  - It is not evidence that the certificate is fraudulent, and it is shown with its own
    wording ("Cannot be confirmed right now").

Verification pages are `noindex`; the
reference page sets `referrer: no-referrer` so the reference does not leak in a Referer
header. The portal redirects after a file check with a fixed outcome code only.

## 2. Public projection

A separate Pydantic schema (`PublicVerificationResponse`); no authenticated field can be
serialised by mistake.

| Field | Content |
|---|---|
| `result` | `VALID`, `INVALID`, `REVOKED`, `SUPERSEDED`, `UNAVAILABLE` |
| `checkedAt` | Server time of the check |
| `certificateNumber`, `parcelRef` | From the snapshot |
| `ownerName` | Masked per §3; several owners joined with `; `; `null` when `HIDDEN` |
| `district`, `community` | Names only; no address, no coordinates |
| `areaSqm` | Snapshot area |
| `registrationDate`, `certificateDate` | Registration date; date of `generatedAt` |
| `validFrom`, `revokedOn` | Dates of `issued_at`, `revoked_at` |
| `supersededBy` | Always `null` in M8 |
| `issuingAuthority` | `SL-DLRBVP Prototype Registry Authority` |
| `integrity` | `MATCH` for `VALID`, `UNAVAILABLE` for `UNAVAILABLE`, otherwise `null` |
| `message`, `disclaimer` | Fixed server text; the disclaimer carries the prototype notice and LEGAL VALIDATION REQUIRED |

Never public: database ids, transaction IDs, block numbers, hashes, storage keys or URLs,
contact details, identity numbers, geometry, documents, officer notes, actor subjects.
ADR-0010 fields not offered in M8: registration status, encumbrance flag, chiefdom, and a
successor number (no M8 path supersedes).

## 3. Owner-name masking (server-side)

`PUBLIC_OWNER_NAME_DISCLOSURE`:

| Mode | Behaviour |
|---|---|
| `MASKED` (default) | Each whitespace token is split on `-` and `'` (kept); every sub-token keeps its first grapheme, the rest become `*`; a one-grapheme sub-token is unchanged. `Mohamed Osman Kamara` → `M****** O**** K*****`; `Abu-Bakarr Sesay` → `A**-B***** S****` |
| `FIXED` | Each token → first grapheme + `***` (hides length) |
| `HIDDEN` | No name |
| `FULL` | **Refused at startup in PR1** (stricter than ADR-0010's "available, not used") |

Limitation: graphemes are approximated with the Python standard library (base character
plus following combining marks, variation selectors and zero-width-joiner sequences). This
covers the synthetic PR1 data and common Latin and Arabic-script names; full Unicode
UAX #29 segmentation is not implemented. Length-preserving masking leaks name length
(ADR-0010 tradeoff).

## 4. Status mapping

The API runs the full internal verification (snapshot hash, stored PDF bytes, ledger
ISSUE record, revocation consistency and, for `ISSUED`, a live M7 registration check),
then maps the result:

| Internal result | Public `result` | Body |
|---|---|---|
| `MATCH` | `VALID` | Projection, `integrity: MATCH` |
| `REVOKED` | `REVOKED` | Projection with `revokedOn` |
| `SUPERSEDED` | `SUPERSEDED` | Projection (not reachable in M8) |
| `LEDGER_UNAVAILABLE`, `ARTEFACT_UNAVAILABLE` | `UNAVAILABLE` | Projection, `integrity: UNAVAILABLE`; "do not treat it as valid until it is confirmed" |
| `MISMATCH`, `NOT_ANCHORED`, `ANCHOR_NOT_FOUND` | `INVALID` | Generic |
| Unknown or malformed reference / number | `INVALID` | Generic |

**Generic `INVALID`:** identical body for every cause (`result`, `checkedAt`, fixed
message, disclaimer; every other field `null`), HTTP 200. A `PREPARING`,
`PENDING_ANCHOR` or `FAILED` certificate is indistinguishable from a reference that never
existed, so the endpoint cannot be used to learn that an unissued certificate exists. A
revoked certificate answers `REVOKED` from the moment of revocation, before the ledger
revocation record exists (fail closed). A `MISMATCH` is recorded in the certificate
history for officers.

## 5. QR verification versus the PDF integrity check

- **QR or number verification** answers: what is the *current* status of this reference
  in the prototype registry, and does its ledger record agree? It says nothing about the
  file in your hand.
- **An altered PDF may carry a genuine QR** (or a genuine number). The page therefore tells
  the reader to compare the displayed details with the document and, if they hold the
  PDF, to use the file check.
- **PDF file check** answers: is this file byte-for-byte the issued certificate file?

PDF check rules:

| Rule | Behaviour |
|---|---|
| Size | Read at most `PUBLIC_PDF_CHECK_MAX_BYTES` (2 MiB) + 1 byte; empty → 422 `empty_file`; larger → 422 `file_too_large`. The portal refuses early on `Content-Length` above 2 MiB + 64 KiB |
| Type | `%PDF-` magic bytes required → otherwise 422 `unsupported_file_type` |
| Storage | Hashed in memory and discarded; never stored, parsed, rendered or executed. The portal relays it in memory |
| Comparison | SHA-256 of the upload must equal both `certificates.pdf_sha256` and the ledger record's `pdfSha256` → `MATCH`, else `MISMATCH` |
| Other results | Unknown / unissued reference or no ledger record → `INVALID`; ledger unreadable → `UNAVAILABLE` |
| Revoked | The original file of a revoked certificate gives `MATCH` with `certificateStatus: REVOKED` and "Do not rely on it" |

## 6. Logging

Every lookup, file check and rate-limit refusal writes one append-only
`certificate_verifications` row: `lookup_type` (`PUBLIC_REFERENCE`,
`CERTIFICATE_NUMBER`, `PDF_CHECK`), keyed HMAC-SHA-256 `lookup_hash` and `client_hash`,
the certificate id when known, `public_result` (incl. `MATCH`, `MISMATCH`,
`RATE_LIMITED`) and `internal_result`. The raw IP and the raw lookup value are never
stored. The HMAC key is random per API process and never persisted. Uploads refused with
422 before the check are not logged as verifications, but they do count against the PDF
check limits: the API applies the limit before it reads the upload (§7).

## 7. Rate limits

In-process sliding windows (per minute):

| Bucket | Default | Setting |
|---|---|---|
| Per client, lookups | 120 | `PUBLIC_VERIFY_RATE_PER_MINUTE` |
| Per client, PDF checks | 20 | `PUBLIC_PDF_CHECK_RATE_PER_MINUTE` |
| Per lookup value (any type) | 30 | `PUBLIC_VERIFY_LOOKUP_RATE_PER_MINUTE` |

A PDF-check request is counted once, before its upload is read. A request whose upload is
then refused (empty, too large, not a PDF) still counts.

Exceeded → 429 `rate_limited`. PR1 limitations:

- Per API process: limits are not shared between instances and reset on restart.
- Behind the web BFF the API sees the portal's address, so all public web traffic shares
  one per-client bucket; the per-value limit still applies per reference.
- The limiter clears all windows if it tracks more than 50 000 keys (memory bound), which
  resets limits under a key-spraying flood.

A production deployment needs a shared limiter keyed on the real client address.
