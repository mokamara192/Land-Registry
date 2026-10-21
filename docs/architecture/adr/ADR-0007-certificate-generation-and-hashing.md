# ADR-0007 — Certificate rendering and canonical record hashing

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

Certificates must be generated server-side as PDFs with a prototype watermark, a QR code
and a mandatory disclaimer, and must be verifiable against a ledger anchor. Verification
requires that a hash computed at issue time can be recomputed identically later;
otherwise valid certificates would fail verification and tamper detection would be
meaningless.

## Decision

**Rendering:** HTML + CSS templates rendered to PDF by **WeasyPrint** inside the API
container, with fonts bundled in the image. The QR code is generated with `qrcode` and
embedded in the template. No headless browser.

Every certificate carries, as non-removable template content:
- the watermark, and prominently, the text
  **"PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"**
- the issuing-authority label **"SL-DLRBVP Prototype Registry Authority"**
- certificate number, parcel ID, owner name (subject to §Legal note), property location,
  area, registration date, QR code, verification reference.

**Issuing-authority rule (approved 2026-10-08).** The label is
`CERTIFICATE_ISSUING_AUTHORITY`, default `SL-DLRBVP Prototype Registry Authority`. The
name, seal, crest or branding of the National Land Commission, the Ministry of Lands,
Housing and Country Planning, the Government of Sierra Leone or any other real authority
must never be used in a way that could make a prototype certificate appear officially
issued. The label may be replaced only after institutional and legal validation.

**Owner-name rendering.** The certificate face shows the full owner name; the certificate
is issued to the owner. The *public verification page* masks it by default — see
ADR-0010. These are separate surfaces with separate rules.

**Hashing:** `hash = SHA256(canonical_json(projection))` where `canonical_json`:
1. includes an explicit `hash_version` field,
2. sorts keys lexicographically,
3. serialises numbers at fixed declared precision (areas to 2 dp, coordinates excluded),
4. serialises timestamps as UTC RFC 3339 with second precision,
5. uses UTF-8 with no insignificant whitespace.

Geometry never enters the JSON directly. It contributes as `SHA256(EWKB)` computed in
PostGIS, so re-reading the stored geometry always reproduces the same digest.

Two distinct hashes exist and are stored separately:
- `parcels.record_hash` — the parcel/ownership record projection.
- `certificates.content_hash` — the bytes of the generated PDF.

Both are anchored; verification compares both and reports a mismatch as `INVALID`.

**Certificate lifecycle statuses:** `ACTIVE`, `SUPERSEDED`, `REVOKED`, `SUSPENDED`. A
certificate record is never deleted or rewritten; supersession sets
`superseded_by_id` and emits a ledger event.

**Legal note — LEGAL VALIDATION REQUIRED:** the statutory certificate form and the
lawful issuing-authority wording are unconfirmed. The prototype label above is a
placeholder chosen precisely because it cannot be mistaken for a real authority. Public
disclosure of an owner's name is also unconfirmed and defaults to masked (ADR-0010).

## Consequences

- Hash reproducibility is a tested property (round-trip tests in M8), not an assumption.
- Template changes alter `content_hash` for newly issued certificates only; previously
  issued certificates keep their original stored hash and remain verifiable.
- `hash_version` makes any future change to the canonicalisation rules explicit and
  backward-compatible.
- WeasyPrint requires native libraries in the image, which must be pinned in the
  Dockerfile.

## Alternatives considered

- **Headless Chromium rendering:** rejected; heavy container and non-deterministic output.
- **ReportLab programmatic layout:** rejected; slower to iterate on a government-style
  document than HTML/CSS.
- **Client-side PDF generation:** rejected; the server must control certificate content
  and hashing.
- **Hashing the raw database row:** rejected; column order, types and nullability changes
  would silently break verification. A declared projection is stable.
