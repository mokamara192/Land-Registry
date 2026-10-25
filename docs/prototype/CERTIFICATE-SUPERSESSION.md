# Certificate supersession and replacement (PR1-M9)

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** Supersession and replacement are
> prototype records. LEGAL VALIDATION REQUIRED.

## Lifecycle

1. **At approval** (same transaction as the ownership change): the parcel's `ISSUED`
   certificate becomes `SUPERSEDED` (`superseded_at` set, `superseded_by_certificate_id`
   NULL); history `SUPERSEDED`; transfer event `CERTIFICATE_SUPERSEDED`. Its PDF, snapshot,
   hashes and M8 ledger issuance record are untouched. The database refuses
   `ISSUED → SUPERSEDED` unless an APPROVED transfer names the certificate.
2. **On the ledger**: `AnchorOwnershipTransfer` writes a write-once supersession record
   for `previousCertificateKey`; `GetCertificate` then reports status `SUPERSEDED`.
3. **Replacement**: after the transfer is anchored and verifies `MATCH`, a new certificate
   (new id, new number, new public reference) is prepared with `issuance_context =
   TRANSFER`, `transfer_id`, `supersedes_certificate_id`, snapshot
   `sl-dlrbvp/certificate-snapshot/v2` and template `pr1-certificate-v2` (adds the
   transfer reference, effective date and replaced certificate number). It is `ISSUED`
   only when its own ledger commitment is confirmed.
4. **Successor link**: when the replacement becomes `ISSUED`, the superseded certificate
   gets `superseded_by_certificate_id` (exactly once; DB-enforced), history
   `SUCCESSOR_LINKED`, transfer event `REPLACEMENT_ISSUED`.

The window between 1 and 4 is real and visible: the parcel temporarily has no valid
certificate. It is never hidden or shortened by faking an anchor.

## Public verification (ADR-0010, unchanged projection)

| Certificate | Result | Shown |
|---|---|---|
| Superseded, replacement not yet issued | `SUPERSEDED` | minimised fields, no successor |
| Superseded, replacement issued | `SUPERSEDED` | successor certificate **number** only |
| Replacement | `VALID` | new owner, masked server-side |
| PDF check of the old file | `MATCH` with status `SUPERSEDED` | "original file, but superseded — do not rely on it" |

`UNAVAILABLE` (ledger unreadable) is never reported as `INVALID`.

## Who sees which certificate

A citizen sees the certificates that represent **their own** interest: the initial
certificate for the registration interest, a replacement for the interest its transfer
created. The previous owner keeps seeing their superseded certificate; the new owner sees
only the replacement.
