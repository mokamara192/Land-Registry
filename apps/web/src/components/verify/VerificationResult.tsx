import { formatDateTime } from '@/components/officer/ui';
import type { PublicLookupOutcome } from '@/lib/api';
import { publicOutcomeText } from '@/lib/certificates/outcomes';
import type { PublicStatus, PublicVerification } from '@/lib/certificates/types';

/**
 * Public verification result (PR1-M8, ADR-0010).
 *
 * Renders ONLY the permitted public fields the API returned. The owner name
 * arrives already masked from the server; nothing is unmasked, derived or
 * looked up here. The status is always spelled out in words; colour is a
 * secondary cue.
 */

const BANNER: Record<PublicStatus, { readonly label: string; readonly tone: string }> = {
  VALID: { label: 'VALID prototype certificate', tone: 'verify-banner--valid' },
  REVOKED: { label: 'REVOKED — do not rely on this certificate', tone: 'verify-banner--revoked' },
  SUPERSEDED: {
    label: 'SUPERSEDED — do not rely on this certificate',
    tone: 'verify-banner--revoked',
  },
  UNAVAILABLE: { label: 'Cannot be confirmed right now', tone: 'verify-banner--unavailable' },
  INVALID: { label: 'Not a valid prototype certificate', tone: 'verify-banner--invalid' },
};

const INTEGRITY_TEXT: Record<'MATCH' | 'UNAVAILABLE', string> = {
  MATCH: 'Matches the prototype ledger integrity record',
  UNAVAILABLE: 'Cannot be confirmed right now',
};

function Banner({ status, children }: { readonly status: PublicStatus; readonly children?: string }) {
  const banner = BANNER[status];
  const valid = status === 'VALID';
  return (
    <div
      className={`verify-banner ${banner.tone}`}
      role={valid ? 'status' : 'alert'}
      aria-live={valid ? 'polite' : 'assertive'}
    >
      <p className="verify-banner__label">
        <span className="verify-banner__status">Result:</span> {banner.label}
      </p>
      {children !== undefined ? <p className="verify-banner__message">{children}</p> : null}
    </div>
  );
}

function present(value: string | number | null | undefined): value is string | number {
  return value !== null && value !== undefined && String(value).length > 0;
}

function Fields({ data }: { readonly data: PublicVerification }) {
  const location = [data.community, data.district]
    .filter((part): part is string => typeof part === 'string' && part.length > 0)
    .join(', ');
  return (
    <dl className="definition-list">
      {present(data.certificateNumber) ? (
        <>
          <dt>Certificate number</dt>
          <dd>{data.certificateNumber}</dd>
        </>
      ) : null}
      {present(data.parcelRef) ? (
        <>
          <dt>Parcel reference</dt>
          <dd>{data.parcelRef}</dd>
        </>
      ) : null}
      {present(data.ownerName) ? (
        <>
          <dt>Owner of record</dt>
          <dd>
            {data.ownerName} <span className="muted">(masked for privacy)</span>
          </dd>
        </>
      ) : null}
      {location.length > 0 ? (
        <>
          <dt>Location</dt>
          <dd>{location}</dd>
        </>
      ) : null}
      {present(data.areaSqm) ? (
        <>
          <dt>Area</dt>
          <dd>{String(data.areaSqm)} m²</dd>
        </>
      ) : null}
      {present(data.registrationDate) ? (
        <>
          <dt>Registration date</dt>
          <dd>{data.registrationDate}</dd>
        </>
      ) : null}
      {present(data.certificateDate) ? (
        <>
          <dt>Certificate date</dt>
          <dd>{data.certificateDate}</dd>
        </>
      ) : null}
      {present(data.validFrom) ? (
        <>
          <dt>Valid from</dt>
          <dd>{data.validFrom}</dd>
        </>
      ) : null}
      {present(data.revokedOn) ? (
        <>
          <dt>Revoked on</dt>
          <dd>{data.revokedOn}</dd>
        </>
      ) : null}
      {data.result === 'SUPERSEDED' ? (
        <>
          <dt>Replaced by</dt>
          <dd>
            {present(data.supersededBy) ? (
              <>
                Certificate {data.supersededBy}{' '}
                <span className="muted">(verify it by its certificate number)</span>
              </>
            ) : (
              'A replacement certificate has not been issued yet.'
            )}
          </dd>
        </>
      ) : null}
      {present(data.issuingAuthority) ? (
        <>
          <dt>Issuing authority</dt>
          <dd>{data.issuingAuthority} (fictional prototype authority)</dd>
        </>
      ) : null}
      {data.integrity !== null && data.integrity !== undefined ? (
        <>
          <dt>Ledger integrity</dt>
          <dd>{INTEGRITY_TEXT[data.integrity]}</dd>
        </>
      ) : null}
    </dl>
  );
}

export function VerificationResult({ outcome }: { readonly outcome: PublicLookupOutcome }) {
  if (outcome.kind === 'error') {
    return (
      <div className="card" aria-labelledby="result-heading">
        <h2 id="result-heading">Verification result</h2>
        <Banner status="UNAVAILABLE">{publicOutcomeText(outcome.code)}</Banner>
        <p className="muted">
          The prototype registry could not answer, so nothing is confirmed. Do not treat the
          certificate as valid until it is confirmed.
        </p>
      </div>
    );
  }
  const { data, checkedLocally } = outcome;
  return (
    <div className="card" aria-labelledby="result-heading">
      <h2 id="result-heading">Verification result</h2>
      <Banner status={data.result}>{data.message}</Banner>
      {data.result !== 'INVALID' ? <Fields data={data} /> : null}
      <p className="notice">{data.disclaimer}</p>
      <p className="muted">
        {checkedLocally
          ? 'The format was checked on this page; the registry was not queried.'
          : `Checked ${formatDateTime(data.checkedAt)}.`}
      </p>
    </div>
  );
}
