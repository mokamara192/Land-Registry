# QR code design (PR1-M8)

**Status: PR1-M8 — COMPLETE.** Decision record:
ADR-0016 (Accepted) §6. **Implementation:** `apps/api/app/services/certificate_render.py`

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** A QR code identifies which prototype
> record to look up; it does not state that the certificate is valid.

## Content

```
<PUBLIC_VERIFICATION_BASE_URL>/verify/<publicVerificationId>
```

- `publicVerificationId`: 32 URL-safe characters, 192 random bits, opaque
  (`CERTIFICATE-SPECIFICATION.md` §4).
- `PUBLIC_VERIFICATION_BASE_URL`: the public web portal base, validated at startup (http
  or https, no credentials, query or fragment; trailing `/` removed).
- **Nothing else is encoded:** no status, certificate number, name, parcel data, hash,
  storage location or credential. A QR is static and a status is not, so encoding a status
  would be wrong the moment the certificate is revoked.

The same URL is stored in the snapshot (`verificationUrl`), printed under the QR and shown
to officers and the owner.

## Encoding

| Property | Value |
|---|---|
| Library | `qrcode` 8.2 (Python), `SvgPathImage` factory |
| Error correction | `M` (~15 % recovery) |
| Version | Automatic (`fit=True`) |
| Module size / quiet zone | `box_size` 10, `border` 4 modules |
| Format | SVG, embedded in the certificate HTML as a `data:image/svg+xml;base64,…` URI, then rendered into the PDF by WeasyPrint |
| Alt text | "QR code linking to the public verification page for this prototype certificate" |

The officer certificate page shows the same SVG (`qrSvgDataUri`) generated from the
snapshot URL. No external QR service and no network fetch are involved.

## Device reachability

The URL is frozen into the PDF at issuance. With the default `http://localhost:3000`, a
phone that scans the QR opens **its own** localhost and fails. Before issuing certificates
that will be scanned from a device, set `PUBLIC_VERIFICATION_BASE_URL` to an address the
phone can reach (LAN IP or host name of the machine running the portal). Already issued
certificates keep their original URL; they are never re-rendered.

## Independent decoding test

`tests/test_m8_certificate_unit.py::TestQrCode` rasterises the QR module matrix
(`qr_matrix`) and decodes it with **zxing-cpp 3.1.1**, an independent decoder, rather than
re-running the encoder. The test asserts the decoded text is exactly the verification URL.
pypdf 6.21.2 is used separately to check the rendered PDF text. Both are dev-only
dependencies. Results will be recorded in `PR1-M8-COMPLETION.md`.

Not verified: scanning a printed or on-screen certificate with physical phones
(`ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` apply to the
mobile app, and no device scan has been recorded).
