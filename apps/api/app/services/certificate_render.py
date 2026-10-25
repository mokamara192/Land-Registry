"""Prototype certificate rendering: QR code and PDF (PR1-M8, ADR-0007).

The PDF is rendered server-side with WeasyPrint (HTML/CSS -> PDF) from the
immutable certificate snapshot only, never from live tables. The QR code is
generated with ``qrcode`` as SVG and embedded in the HTML. The QR encodes only
the public verification URL (an opaque reference), never personal data, a
status, a storage location or a credential.

Design rule: the certificate must look like prototype demonstration material.
It carries no government name, crest, seal or signature, and states
"PROTOTYPE - NOT A LEGALLY BINDING LAND TITLE" at the top and bottom, plus a
diagonal watermark on the page. LEGAL VALIDATION REQUIRED: the format,
issuing authority, signatures, stamps and evidential effect of any real title.

Template versions ``pr1-certificate-v1`` (M8, unchanged) and
``pr1-certificate-v2`` (PR1-M9 replacement certificates: adds the transfer
reference, its effective date and the superseded certificate number). Changing
the layout is a new template version; old certificates keep their stored bytes
and are never re-rendered.
"""

from __future__ import annotations

import base64
import html
import threading
from typing import Any

import qrcode
import qrcode.constants
import qrcode.image.svg

from app.blockchain.certificate_canonical import (
    PROTOTYPE_NOTICE,
    TEMPLATE_VERSION,
    TEMPLATE_VERSION_V2,
)

#: Template versions this renderer can produce. v1 is the M8 layout, unchanged;
#: v2 (PR1-M9) adds the ownership-transfer block of a replacement certificate.
SUPPORTED_TEMPLATES = (TEMPLATE_VERSION, TEMPLATE_VERSION_V2)

#: A rendered certificate larger than this is refused (it would also exceed the
#: public PDF-check upload cap). Real renders are well under 200 KB.
MAX_RENDERED_PDF_BYTES = 2_097_152


class RenderError(Exception):
    """The certificate could not be rendered. Never carries personal data."""


def _qr(url: str) -> qrcode.QRCode[Any]:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
        image_factory=qrcode.image.svg.SvgPathImage,
    )
    qr.add_data(url)
    qr.make(fit=True)
    return qr


def qr_svg(url: str) -> str:
    """The QR code for `url` as a standalone SVG document."""
    image = _qr(url).make_image()
    rendered = image.to_string()
    return rendered.decode("utf-8") if isinstance(rendered, bytes) else str(rendered)


def qr_matrix(url: str) -> list[list[bool]]:
    """Module matrix (True = dark), including the quiet zone. Used by tests."""
    return [list(row) for row in _qr(url).get_matrix()]


def qr_data_uri(url: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(qr_svg(url).encode()).decode()


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def _share(owner: dict[str, Any]) -> str:
    return f"{owner['shareNumerator']}/{owner['shareDenominator']}"


def _readable(code: str | None) -> str:
    return "—" if not code else code.replace("_", " ").title()


CSS = """
@page {
  size: A4;
  margin: 16mm 16mm 18mm 16mm;
  @bottom-center {
    content: "PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE · Template __TEMPLATE__";
    font-size: 7.5pt; color: #8a1c1c;
  }
}
* { box-sizing: border-box; }
body { font-family: "DejaVu Sans", sans-serif; font-size: 9.5pt; color: #1d2733; margin: 0; }
.watermark {
  position: fixed; top: 105mm; left: -10mm; width: 220mm; text-align: center;
  transform: rotate(-35deg); font-size: 64pt; font-weight: bold;
  color: rgba(160, 30, 30, 0.10); letter-spacing: 4pt; z-index: -1;
}
.frame { border: 2.5pt double #3c4a5a; padding: 9mm 10mm; min-height: 255mm; }
.notice {
  border: 1.5pt solid #8a1c1c; background: #fbeaea; color: #6d1212;
  text-align: center; font-weight: bold; padding: 2.5mm; font-size: 11pt; letter-spacing: 0.5pt;
}
.brand { margin-top: 6mm; color: #3c4a5a; font-size: 9pt; letter-spacing: 1pt; }
h1 { font-size: 18pt; margin: 1mm 0 1mm 0; }
.subtitle { color: #4d5b6b; margin-bottom: 5mm; }
.number { font-size: 12pt; font-weight: bold; margin: 3mm 0 5mm 0; }
table.facts { width: 100%; border-collapse: collapse; margin-bottom: 4mm; }
table.facts th { text-align: left; width: 38%; color: #4d5b6b; font-weight: normal;
  padding: 1.6mm 2mm; border-bottom: 0.5pt solid #d5dbe2; vertical-align: top; }
table.facts td { padding: 1.6mm 2mm; border-bottom: 0.5pt solid #d5dbe2; font-weight: bold; }
h2 { font-size: 11pt; margin: 4mm 0 1.5mm 0; color: #3c4a5a; }
.verify { margin-top: 5mm; border: 0.75pt solid #9aa7b4; padding: 4mm; }
.verify table { width: 100%; }
.verify td { vertical-align: top; }
.qr { width: 38mm; height: 38mm; }
.mono { font-family: "DejaVu Sans Mono", monospace; font-size: 8pt; word-break: break-all; }
.small { font-size: 8pt; color: #4d5b6b; }
.legal { margin-top: 5mm; font-size: 8pt; color: #4d5b6b; border-top: 0.5pt solid #d5dbe2;
  padding-top: 2mm; }
"""


def _transfer_rows(snapshot: dict[str, Any]) -> str:
    """Template v2 only: the ownership transfer this replacement certificate follows."""
    transfer = snapshot.get("transfer")
    if not isinstance(transfer, dict):
        return ""
    previous = transfer.get("previousCertificateNumber")
    previous_row = (
        f"<tr><th scope='row'>Replaces certificate</th><td>{_e(previous)} "
        f"<span class='small'>(now superseded)</span></td></tr>"
        if previous
        else ""
    )
    return (
        f"<tr><th scope='row'>Ownership transfer</th><td>{_e(transfer['transferRef'])} "
        f"<span class='small'>(prototype transfer record)</span></td></tr>"
        f"<tr><th scope='row'>Transfer effective date</th>"
        f"<td>{_e(transfer['effectiveDate'])}</td></tr>"
        f"{previous_row}"
    )


def render_html(snapshot: dict[str, Any]) -> str:
    """HTML for the certificate, from the frozen snapshot only."""
    template = snapshot.get("templateVersion")
    if template not in SUPPORTED_TEMPLATES:
        raise RenderError("snapshot was prepared for a different template version")
    if (template == TEMPLATE_VERSION_V2) != isinstance(snapshot.get("transfer"), dict):
        raise RenderError("snapshot transfer block does not match its template version")
    owners = snapshot.get("owners") or []
    owner_rows = "".join(
        f"<tr><th scope='row'>Owner of record</th><td>{_e(o['displayName'])} "
        f"<span class='small'>({_e(_readable(o['interestType']))}, share {_e(_share(o))})</span>"
        f"</td></tr>"
        for o in owners
    )
    location = snapshot["districtName"]
    if snapshot.get("communityName"):
        location = f"{snapshot['communityName']}, {snapshot['districtName']}"
    url = snapshot["verificationUrl"]
    generated = snapshot["generatedAt"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Prototype certificate {_e(snapshot["certificateNumber"])}</title>
<meta name="author" content="{_e(snapshot["issuingAuthority"])}">
<meta name="description" content="{_e(PROTOTYPE_NOTICE)}">
<meta name="generator" content="SL-DLRBVP PR1 {template}">
<style>{CSS.replace("__TEMPLATE__", str(template))}</style>
</head>
<body>
<div class="watermark">PROTOTYPE · NOT A TITLE</div>
<div class="frame">
  <div class="notice">{_e(PROTOTYPE_NOTICE)}</div>
  <div class="brand">SL-DLRBVP · SIERRA LEONE DIGITAL LAND REGISTRY PROTOTYPE (PR1)</div>
  <h1>Prototype Land Registration Certificate</h1>
  <div class="subtitle">Demonstration document generated from synthetic data.
    It does not register land and does not create or prove any legal title.</div>
  <div class="number">Certificate number: {_e(snapshot["certificateNumber"])}</div>
  <table class="facts">
    <tr><th scope="row">Parcel reference</th><td>{_e(snapshot["parcelRef"])}</td></tr>
    {owner_rows}
    <tr><th scope="row">Location</th><td>{_e(location)}</td></tr>
    <tr><th scope="row">Authoritative area</th>
        <td>{_e(snapshot["areaSqm"])} m²
          <span class="small">(measured in EPSG:{_e(snapshot["measurementSrid"])})</span></td></tr>
    <tr><th scope="row">Land use / tenure</th>
        <td>{_e(_readable(snapshot.get("landUse")))} / {_e(_readable(snapshot.get("tenureType")))}</td></tr>
    <tr><th scope="row">Registration date</th><td>{_e(snapshot["registrationDate"])}</td></tr>{_transfer_rows(snapshot)}
    <tr><th scope="row">Certificate date (UTC)</th><td>{_e(generated[:10])}
        <span class="small">generated {_e(generated)}</span></td></tr>
    <tr><th scope="row">Issuing authority</th><td>{_e(snapshot["issuingAuthority"])}</td></tr>
    <tr><th scope="row">Registration record</th>
        <td class="mono">{_e(snapshot["registrationApplicationRef"])}
          · {_e(snapshot["registrationAnchorKey"])}</td></tr>
  </table>
  <div class="verify">
    <table><tr>
      <td style="width:42mm"><img class="qr" src="{qr_data_uri(url)}"
           alt="QR code linking to the public verification page for this prototype certificate"></td>
      <td>
        <h2>Verify this certificate</h2>
        <p>Scan the QR code or open the address below. The page shows the CURRENT status
          of this certificate in the prototype registry (valid, revoked or superseded).
          The QR code itself does not state that the certificate is valid.</p>
        <p class="mono">{_e(url)}</p>
        <p class="small">Verification reference: <span class="mono">{_e(snapshot["publicVerificationId"])}</span></p>
        <p class="small">To check that this exact file has not been altered, upload it on the
          verification page: its SHA-256 fingerprint is compared with the fingerprint recorded
          when the certificate was issued.</p>
      </td>
    </tr></table>
  </div>
  <div class="legal">
    Issued by the {_e(snapshot["issuingAuthority"])}, a fictional authority used only for this
    prototype. No official Sierra Leone authority issued, signed or sealed this document.
    LEGAL VALIDATION REQUIRED: certificate format, issuing authority, signature and stamp
    requirements, and the evidential effect of a registry or ledger record.
  </div>
  <div class="notice" style="margin-top:5mm">{_e(PROTOTYPE_NOTICE)}</div>
</div>
</body>
</html>"""


#: WeasyPrint drives Pango/HarfBuzz/cairo-like native code through cffi and is not
#: safe to run in several threads at once: concurrent issuances (two requests, or a
#: request and the worker in one process) crashed the interpreter with a segmentation
#: fault during PR1-M10 regression. Rendering is therefore serialised per process.
#: It only affects ordering; each render is still off the event loop.
_RENDER_LOCK = threading.Lock()


def render_pdf(snapshot: dict[str, Any]) -> bytes:
    """Render the final PDF bytes. CPU-bound: call through ``asyncio.to_thread``."""
    from weasyprint import HTML  # imported lazily: heavy native dependency

    try:
        with _RENDER_LOCK:
            pdf = HTML(string=render_html(snapshot)).write_pdf()
    except RenderError:
        raise
    except Exception as exc:  # pragma: no cover - native renderer failure
        raise RenderError(f"PDF rendering failed ({type(exc).__name__})") from exc
    if not isinstance(pdf, bytes | bytearray) or not bytes(pdf).startswith(b"%PDF-"):
        raise RenderError("renderer did not return a PDF")
    data = bytes(pdf)
    if len(data) > MAX_RENDERED_PDF_BYTES:
        raise RenderError("rendered PDF exceeds the size limit")
    return data
