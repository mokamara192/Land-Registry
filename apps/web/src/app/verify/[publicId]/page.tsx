import type { Metadata } from 'next';
import Link from 'next/link';

import { firstParam } from '@/components/officer/ui';
import { VerificationResult } from '@/components/verify/VerificationResult';
import { PUBLIC_ID_PATTERN, getPublicVerification } from '@/lib/api';
import { publicOutcomeText } from '@/lib/certificates/outcomes';

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: 'Prototype certificate verification — SL-DLRBVP',
  robots: { index: false, follow: false },
  // The reference in the URL must not leak to other sites through the Referer header.
  referrer: 'no-referrer',
};

type SearchParams = Record<string, string | string[] | undefined>;

const PDF_RESULTS = ['match', 'mismatch', 'invalid', 'unavailable'] as const;
type PdfResult = (typeof PDF_RESULTS)[number];

function pdfResult(value: string | null): PdfResult | null {
  return PDF_RESULTS.find((r) => r === value) ?? null;
}

/** Outcome of the last file check, from a fixed vocabulary (never text from the URL). */
function PdfCheckNotice({ query }: { readonly query: SearchParams }) {
  const error = firstParam(query, 'error');
  if (error !== null) {
    return (
      <div className="notice notice--error" role="alert">
        <strong>File not checked.</strong>{' '}
        {publicOutcomeText(/^[a-z_]{1,64}$/.test(error) ? error : 'unexpected_response')}
      </div>
    );
  }
  const result = pdfResult(firstParam(query, 'pdf'));
  if (result === null) {
    return null;
  }
  const status = firstParam(query, 'status');
  let code: string = `pdf_${result}`;
  if (result === 'match' && (status === 'revoked' || status === 'superseded')) {
    code = `pdf_match_${status}`;
  }
  const good = code === 'pdf_match';
  return (
    <div
      className={`notice ${good ? 'notice--success' : 'notice--error'}`}
      role={good ? 'status' : 'alert'}
    >
      <strong>File check: {good ? 'MATCH' : result.toUpperCase()}.</strong>{' '}
      {publicOutcomeText(code)}
      {good ? ' Make sure the certificate status above is VALID before relying on it.' : ''}
    </div>
  );
}

/**
 * Public verification by the opaque QR reference (PR1-M8). No login, no
 * session. Shows only the minimised public projection returned by the API
 * (ADR-0010), plus a byte-for-byte PDF integrity check whose upload is relayed
 * in memory and never stored by the portal.
 */
export default async function VerifyByReferencePage({
  params,
  searchParams,
}: {
  readonly params: Promise<{ publicId: string }>;
  readonly searchParams: Promise<SearchParams>;
}) {
  const { publicId } = await params;
  const query = await searchParams;
  const wellFormed = PUBLIC_ID_PATTERN.test(publicId);
  const outcome = await getPublicVerification(publicId);

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/verify">Verify a certificate</Link> › Verification result
      </p>
      <h1 className="page-title">Prototype certificate verification</h1>
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> Results describe synthetic
        prototype records only and do not confirm legal ownership of land.
      </p>

      <VerificationResult outcome={outcome} />

      {wellFormed ? (
        <div className="card" aria-labelledby="file-check-heading">
          <h2 id="file-check-heading">Check the PDF file</h2>
          <p>
            The result above confirms the status of this reference only. An altered PDF can carry
            a genuine QR code. To confirm that the file you hold is the issued original, check it
            here: it is compared byte-for-byte with the issued certificate. The file is checked in
            memory and is not stored.
          </p>
          <PdfCheckNotice query={query} />
          <form
            method="post"
            action={`/verify/${publicId}/check`}
            encType="multipart/form-data"
          >
            <div className="form-row">
              <label htmlFor="certificate-file">Certificate PDF file (up to 2 MiB)</label>
              <input
                id="certificate-file"
                name="file"
                type="file"
                accept="application/pdf"
                required
              />
            </div>
            <button type="submit" className="button">
              Check this PDF file
            </button>
          </form>
        </div>
      ) : (
        <PdfCheckNotice query={query} />
      )}

      <p>
        <Link href="/verify">Check another certificate</Link>
      </p>
    </>
  );
}
