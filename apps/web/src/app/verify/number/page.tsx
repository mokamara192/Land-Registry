import type { Metadata } from 'next';
import Link from 'next/link';

import { firstParam } from '@/components/officer/ui';
import { VerificationResult } from '@/components/verify/VerificationResult';
import { getPublicVerificationByNumber } from '@/lib/api';

export const dynamic = 'force-dynamic';

export const metadata: Metadata = {
  title: 'Certificate number check — SL-DLRBVP prototype',
  robots: { index: false, follow: false },
};

/**
 * Public verification by certificate number (PR1-M8). No login. The number is
 * format-checked here and then looked up by the API, which returns only the
 * minimised public projection (ADR-0010).
 */
export default async function VerifyByNumberPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  const raw = (firstParam(query, 'number') ?? '').slice(0, 64);

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/verify">Verify a certificate</Link> › Certificate number
      </p>
      <h1 className="page-title">Prototype certificate check</h1>
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> Results describe synthetic
        prototype records only and do not confirm legal ownership of land.
      </p>
      {raw.trim().length === 0 ? (
        <div className="notice notice--error" role="alert">
          Enter a certificate number to check. <Link href="/verify">Back to the verification form</Link>
        </div>
      ) : (
        <>
          <VerificationResult outcome={await getPublicVerificationByNumber(raw)} />
          <div className="card" aria-labelledby="file-check-heading">
            <h2 id="file-check-heading">Checking the PDF file itself</h2>
            <p>
              This check confirms the status of the certificate number only. An altered PDF could
              show a genuine number. Compare the details above with the document. To check that a
              PDF file is the issued original, scan its QR code (or open its verification address)
              and use the file check on that page.
            </p>
            <p>
              <Link href="/verify">Check another certificate</Link>
            </p>
          </div>
        </>
      )}
    </>
  );
}
