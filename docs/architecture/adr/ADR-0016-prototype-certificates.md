# ADR-0016 — Prototype certificates: lifecycle, numbering, QR reference, ledger commitment and public verification

**Status:** Accepted (approved at PR1-M8 closure, 2026-10-24, together with the S-10 scope
amendment in `PR1-SCOPE.md` §3b)
**Date:** 2026-10-24
**Milestone:** PR1-M8
**Builds on:** ADR-0003 (Fabric, hash-only), ADR-0007 (WeasyPrint, prototype authority), ADR-0010
(public disclosure), ADR-0012 (S3 API only), ADR-0014 (audit), ADR-0015 (gateway adapter)

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** LEGAL VALIDATION REQUIRED for the
> certificate format, the issuing authority, signature and stamp requirements, and the
> evidential effect of a registry or ledger record.

## Context

ADR-0007 fixed the renderer (WeasyPrint), the mandatory prototype content and the authority
label, but left open the certificate numbering, the lifecycle, what "issued" means, the QR
payload, what is committed to Fabric and how public verification maps internal states.
ADR-0007 also anticipated a `parcels.record_hash`; M7 instead anchors the registration
snapshot (`registration_anchors`), which M8 reuses.

## Decisions

1. **Issued means ledger-confirmed.** A certificate is publicly valid only after the SHA-256
   of its exact PDF bytes is committed to Fabric and the commit is confirmed. Lifecycle:
   `PREPARING → PENDING_ANCHOR → ISSUED → REVOKED | SUPERSEDED`, plus `FAILED` for an
   unrecoverable ledger refusal (conflict, invalid commitment). Database triggers enforce the
   transitions, and `ISSUED` requires an `ANCHORED` ISSUE commitment.
2. **Issuance prerequisite.** The parcel must be REGISTERED, have an APPROVED decision and
   current initial ownership, have its M7 registration anchor `ANCHORED`, and verify `MATCH`
   against the live ledger at the moment of issuance. A database insert guard independently
   requires the ANCHORED anchor.
3. **Immutable snapshot, exact bytes.** A canonical snapshot
   (`sl-dlrbvp/certificate-snapshot/v1`) is frozen at preparation. The PDF is rendered from
   it once (`pr1-certificate-v1`), stored privately, HEAD-verified, and its SHA-256 recorded
   write-once. Old certificates are never re-rendered; a new layout is a new template version.
4. **One live certificate per parcel.** At most one PREPARING / PENDING_ANCHOR / ISSUED
   certificate per parcel (partial unique index; the chaincode refuses a second unrevoked
   certificate). A REVOKED, FAILED or (M9) SUPERSEDED certificate does not block a new one.
   Requests are idempotent per `Idempotency-Key`, and any concurrent request converges on the
   live certificate.
5. **Certificate number** `SLP-YYYY-XXXX-XXXX`: 40 random bits, Crockford base32, generated
   server-side, unique by constraint. It is not sequential, so it does not reveal registry
   size and cannot be enumerated cheaply.
6. **QR / public reference.** A separate opaque `public_verification_id` (192 random bits).
   The QR encodes only `<PUBLIC_VERIFICATION_BASE_URL>/verify/<id>`: no status, personal
   data, storage location or credential.
7. **Ledger commitment.** Schema `sl-dlrbvp/certificate-anchor/v1`, chaincode `landregistry`
   1.1.0 (lifecycle sequence 2; the M7 functions are unchanged).
   - The ISSUE record holds references and hashes only: `pdfSha256`, `snapshotSha256`,
     registration anchor key and payload hash, ownership-state reference and template
     version. No name, contact, document, storage key or reason text is on-chain.
   - Revocation is a separate write-once record with a reason code and the SHA-256 of the
     reason. The issuance record is never modified.
   - The chaincode cross-checks the registration anchor.
8. **Delivery reuses M7.** Certificate commitments are delivered by the same worker with
   `FOR UPDATE SKIP LOCKED` leases, reconcile-first attempts and the shared
   `blockchain_transactions` attempt log, which is generalised rather than duplicated.
9. **Revocation** is a separate, administrator-only capability (`certificate:revoke`,
   national administrator). Issuance is `certificate:issue` (land officer). It takes effect
   off-chain immediately, so public verification fails closed to REVOKED, and a REVOKE
   commitment is appended to the ledger.
10. **Public verification** (no login), by QR reference or certificate number. There is no
    public lookup by parcel reference: parcel references are sequential and ADR-0010 does not
    approve a parcel-indexed lookup.
    - Public status mapping: `MATCH→VALID`, `REVOKED→REVOKED`, `SUPERSEDED→SUPERSEDED`,
      `LEDGER_UNAVAILABLE / ARTEFACT_UNAVAILABLE→UNAVAILABLE`, and everything else
      (`MISMATCH`, `NOT_ANCHORED`, `ANCHOR_NOT_FOUND`, unknown or pending) `→INVALID` with an
      identical generic body.
    - **`UNAVAILABLE` is never `INVALID`.** It means the ledger or the stored file could not
      be read, so verification could not be completed right now. It is not a finding that
      the certificate is invalid or fraudulent, and no code path, response or UI maps it to
      `INVALID`.
    - **`SUSPENDED` is deferred.** PR1 has no suspension lifecycle, so the status cannot
      arise and is not part of the public result set.
    - Public verification is by certificate number or opaque QR reference only. Parcel-
      reference search is intentionally excluded from PR1 (approved S-10 amendment).
    - Owner names are masked per ADR-0010.
    - Attempts are logged with keyed hashes only (per-process key).
    - In-process rate limits apply.
    - PDF integrity check: transient upload, magic-byte and size checks, SHA-256 compared with
      the DB and the ledger, never stored.
11. **PDF access.** Officers and owners download through the API, which re-checks the SHA-256
    before serving. The mobile app opens a 2-minute HMAC-signed API link via the OS handler.
    No raw S3 URL is ever given to a browser or the public.

## Consequences

- An outage of Fabric delays issuance but never invalidates a registration. A certificate
  stays PENDING_ANCHOR and is not VALID until reconciliation confirms it.
- PR1 limitations:
  - The rate limiter, the verification-log hash key and the download-link key are
    per-process (single API instance).
  - Behind the web BFF, all public traffic shares one client bucket.
- M9 must add a TRANSFER issuance context, set SUPERSEDED with a successor, and widen the
  chaincode (a new version and sequence).

## Alternatives rejected

- **Sequential certificate numbers:** enumerable.
- **Encoding the number or status in the QR:** a QR is static and the status is not.
- **Hashing the HTML or template instead of the PDF bytes:** this does not detect file
  tampering.
- **Presigned S3 URLs for downloads:** these expose storage hosts and keys, and the internal
  endpoint is not browser-reachable.
- **Re-rendering on demand:** the bytes would no longer match the anchored hash.
