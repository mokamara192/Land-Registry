import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'Verify a prototype certificate — SL-DLRBVP',
  robots: { index: false, follow: false },
};

/**
 * Public certificate verification entry point (PR1-M8). No login. A plain GET
 * form; no client JavaScript. QR codes open `/verify/<reference>` directly.
 */
export default function VerifyPage() {
  return (
    <>
      <h1 className="page-title">Verify a prototype certificate</h1>
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> This service checks
        certificates produced by a demonstration system using synthetic data. A positive result
        does not confirm legal ownership of land. LEGAL VALIDATION REQUIRED.
      </p>

      <div className="card" aria-labelledby="by-number-heading">
        <h2 id="by-number-heading">Check by certificate number</h2>
        <form method="get" action="/verify/number">
          <div className="form-row">
            <label htmlFor="certificate-number">Certificate number</label>
            <input
              id="certificate-number"
              name="number"
              type="text"
              required
              maxLength={32}
              autoComplete="off"
              spellCheck={false}
              aria-describedby="certificate-number-hint"
            />
            <span id="certificate-number-hint" className="muted">
              As printed on the certificate, in the form SLP-YYYY-XXXX-XXXX (for example
              SLP-2026-7K3M-Q9TB). Letters may be typed in lower case.
            </span>
          </div>
          <button type="submit" className="button">
            Check certificate
          </button>
        </form>
      </div>

      <div className="card" aria-labelledby="qr-heading">
        <h2 id="qr-heading">Check by QR code</h2>
        <p>
          Scanning the QR code on a prototype certificate opens its verification page directly, at
          an address of the form <code>/verify/&lt;reference&gt;</code>. The reference is a random
          code; it contains no personal data.
        </p>
      </div>

      <div className="card" aria-labelledby="checks-heading">
        <h2 id="checks-heading">Two different checks</h2>
        <ul>
          <li>
            <strong>QR or number verification</strong> checks the current status of that
            reference in the prototype registry and its ledger integrity record: valid, revoked,
            superseded, or not valid.
          </li>
          <li>
            <strong>PDF file check</strong> (on the verification page) checks whether the actual
            file you hold is byte-for-byte identical to the certificate file that was issued.
          </li>
        </ul>
        <p>
          An altered PDF can still carry a genuine QR code. Always compare the details shown on
          the verification page with the document, and use the file check when you have the PDF.
        </p>
      </div>
    </>
  );
}
