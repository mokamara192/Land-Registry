import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { OwnershipTable } from '@/components/officer/OwnershipTable';
import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  formatDateTime,
  formatNumber,
} from '@/components/officer/ui';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import { eligibilityProblemText } from '@/lib/certificates/outcomes';
import type { ParcelCertificates } from '@/lib/certificates/types';
import { isUuid, newIdempotencyKey } from '@/lib/officer/actions';
import type { ParcelLedger, ParcelOwnership } from '@/lib/officer/types';
import type { ParcelTransfers } from '@/lib/transfers/types';

export const dynamic = 'force-dynamic';

/** Plain-language reasons for the last anchoring problem (no ledger jargon). */
const PROBLEM_TEXT: Record<string, string> = {
  NETWORK_UNAVAILABLE: 'the prototype ledger could not be reached',
  PEER_UNAVAILABLE: 'the prototype ledger could not be reached',
  ORDERER_UNAVAILABLE: 'the prototype ledger could not be reached',
  CHAINCODE_UNAVAILABLE: 'the ledger service was not ready',
  ENDORSEMENT_FAILURE: 'the two prototype authorities did not both confirm',
  TIMEOUT_NOT_SUBMITTED: 'the ledger did not answer in time',
  UNKNOWN_OUTCOME: 'the ledger reply was lost; it will be checked before any resend',
  MVCC_CONFLICT: 'a simultaneous update; it will be checked and retried',
  ANCHOR_CONFLICT: 'the ledger already holds a different record under this reference',
  RETRY_EXHAUSTED: 'repeated attempts did not succeed',
  LEDGER_DISABLED: 'the prototype ledger is switched off in this environment',
};

function LedgerCard({ ledger, parcelId }: { readonly ledger: ParcelLedger; readonly parcelId: string }) {
  const a = ledger.anchor;
  const problem = a?.lastErrorClass ?? null;
  return (
    <div className="card" aria-labelledby="ledger-heading">
      <h2 id="ledger-heading">Ledger integrity record</h2>
      <p className="muted">
        A tamper-evidence record of this registration on the PROTOTYPE ledger (hashes only, no
        personal data). The registration itself is held in the registry database and does not
        depend on it.
      </p>
      <dl className="definition-list">
        <dt>Status</dt>
        <dd>
          <StatusBadge status={ledger.ledgerStatus} /> {ledger.ledgerStatusLabel}
        </dd>
        {a !== null ? (
          <>
            <dt>Record reference</dt>
            <dd>
              <code>{a.anchorKey}</code>
            </dd>
            <dt>Ledger transaction</dt>
            <dd>
              {a.fabricTxId !== null ? <code className="hash">{a.fabricTxId}</code> : '—'}
              {a.blockNumber !== null ? ` (block ${a.blockNumber})` : ''}
            </dd>
            <dt>Confirmed</dt>
            <dd>{formatDateTime(a.confirmedAt)}</dd>
            <dt>Record fingerprint</dt>
            <dd>
              <code className="hash">{a.payloadSha256}</code>
            </dd>
            <dt>Attempts</dt>
            <dd>
              {a.attemptCount}
              {a.nextAttemptAt !== null ? ` · next try ${formatDateTime(a.nextAttemptAt)}` : ''}
            </dd>
            {problem !== null && ledger.ledgerStatus !== 'ANCHORED' ? (
              <>
                <dt>Last problem</dt>
                <dd>{PROBLEM_TEXT[problem] ?? 'the ledger reported an error'}</dd>
              </>
            ) : null}
          </>
        ) : null}
      </dl>
      {ledger.allowedActions.length > 0 ? (
        <form method="post" action={`/officer/parcels/${parcelId}/ledger`} className="actions">
          {ledger.allowedActions.includes('REQUEST_ANCHOR') ? (
            <button type="submit" name="action" value="REQUEST_ANCHOR" className="button">
              Create integrity record now
            </button>
          ) : null}
          {ledger.allowedActions.includes('RETRY_ANCHOR') ? (
            <button type="submit" name="action" value="RETRY_ANCHOR" className="button">
              Retry integrity record
            </button>
          ) : null}
          {ledger.allowedActions.includes('VERIFY') ? (
            <button type="submit" name="action" value="VERIFY" className="button">
              Verify against the ledger
            </button>
          ) : null}
        </form>
      ) : null}
      <p className="notice">{ledger.notice}</p>
    </div>
  );
}

function CertificateCard({
  data,
  parcelId,
}: {
  readonly data: ParcelCertificates;
  readonly parcelId: string;
}) {
  const { eligibility, current } = data;
  const previous = data.certificates.filter((c) => c.id !== current?.id);
  return (
    <div className="card" aria-labelledby="certificate-heading">
      <h2 id="certificate-heading">Prototype certificate</h2>
      <p className="muted">
        A certificate can be issued only for an anchored registration that verifies against the
        ledger. The server decides eligibility; this page only shows its answer.
      </p>
      <dl className="definition-list">
        <dt>Eligible for a new certificate</dt>
        <dd>{eligibility.eligible ? 'Yes' : 'No'}</dd>
        <dt>Registration ledger status</dt>
        <dd>
          <StatusBadge status={eligibility.registrationLedgerStatus} />
          {eligibility.registrationVerification !== null
            ? ` · verification ${eligibility.registrationVerification.replaceAll('_', ' ')}`
            : ''}
        </dd>
        <dt>Current certificate</dt>
        <dd>
          {current !== null ? (
            <>
              <Link href={`/officer/certificates/${current.id}` as Route}>
                {current.certificateNumber}
              </Link>{' '}
              <StatusBadge status={current.status} />
            </>
          ) : (
            'None'
          )}
        </dd>
        {current !== null ? (
          <>
            <dt>Issue ledger transaction</dt>
            <dd>
              {current.issueTxId !== null ? <code className="hash">{current.issueTxId}</code> : '—'}
            </dd>
          </>
        ) : null}
      </dl>
      {!eligibility.eligible && eligibility.problems.length > 0 ? (
        <>
          <p>Why a certificate cannot be issued now:</p>
          <ul>
            {eligibility.problems.map((code) => (
              <li key={code}>{eligibilityProblemText(code)}</li>
            ))}
          </ul>
        </>
      ) : null}
      {previous.length > 0 ? (
        <table className="table">
          <caption>Previous certificates for this parcel</caption>
          <thead>
            <tr>
              <th scope="col">Certificate</th>
              <th scope="col">Status</th>
              <th scope="col">Generated</th>
              <th scope="col">Revoked</th>
            </tr>
          </thead>
          <tbody>
            {previous.map((c) => (
              <tr key={c.id}>
                <td>
                  <Link href={`/officer/certificates/${c.id}` as Route}>{c.certificateNumber}</Link>
                </td>
                <td>
                  <StatusBadge status={c.status} />
                </td>
                <td className="numeric">{formatDateTime(c.generatedAt)}</td>
                <td className="numeric">{formatDateTime(c.revokedAt)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {data.allowedActions.includes('ISSUE_CERTIFICATE') ? (
        <form method="post" action={`/officer/parcels/${parcelId}/certificate`} className="actions">
          <input type="hidden" name="action" value="ISSUE_CERTIFICATE" />
          <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
          <button type="submit" className="button">
            Issue prototype certificate
          </button>
        </form>
      ) : null}
      <p className="notice">{data.notice}</p>
    </div>
  );
}

/**
 * A registered parcel's ownership (PR1-M6), its ledger integrity record
 * (PR1-M7) and its prototype certificates (PR1-M8). PROTOTYPE record: a
 * certificate is not a legally binding title, and no transfer exists yet (M9).
 */
export default async function ParcelOwnershipPage({
  params,
  searchParams,
}: {
  readonly params: Promise<{ id: string }>;
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  if (!isUuid(id)) {
    notFound();
  }
  await requireAnyRole(['land_officer', 'district_admin', 'national_admin'], `/officer/parcels/${id}`);
  const query = await searchParams;
  const [result, ledger, certificates, transfers] = await Promise.all([
    authenticatedFetch<ParcelOwnership>(`/api/v1/parcels/${id}/ownership`),
    authenticatedFetch<ParcelLedger>(`/api/v1/parcels/${id}/ledger`),
    authenticatedFetch<ParcelCertificates>(`/api/v1/parcels/${id}/certificates`),
    authenticatedFetch<ParcelTransfers>(`/api/v1/parcels/${id}/transfers`),
  ]);
  if (!result.ok || result.data === null) {
    return (
      <>
        <p className="breadcrumbs">
          <Link href="/officer/queue">Review queue</Link> › Parcel
        </p>
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const { parcel, interests, history, notice } = result.data;

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/officer/queue">Review queue</Link>
        {parcel.registrationApplicationId !== null ? (
          <>
            {' '}
            ›{' '}
            <Link href={`/officer/applications/${parcel.registrationApplicationId}` as Route}>
              Application
            </Link>
          </>
        ) : null}{' '}
        › {parcel.parcelRef}
      </p>
      <h1 className="page-title">
        {parcel.parcelRef} <StatusBadge status={parcel.status} />
      </h1>
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> {notice}
      </p>
      <OutcomeNotice params={query} />

      <div className="card">
        <h2>Parcel</h2>
        <dl className="definition-list">
          <dt>Area / perimeter</dt>
          <dd>
            {formatNumber(parcel.areaSqm)} m² / {formatNumber(parcel.perimeterM)} m (EPSG:
            {parcel.measurementSrid})
          </dd>
          <dt>Registered</dt>
          <dd>{formatDateTime(parcel.registeredAt)}</dd>
          <dt>Ledger status</dt>
          <dd>{parcel.ledgerStatus}</dd>
          <dt>Source survey</dt>
          <dd>
            {parcel.sourceSurveyId !== null ? (
              <Link href={`/officer/surveys/${parcel.sourceSurveyId}` as Route}>accepted survey</Link>
            ) : (
              '—'
            )}
          </dd>
        </dl>
      </div>

      {ledger.ok && ledger.data !== null ? (
        <LedgerCard ledger={ledger.data} parcelId={id} />
      ) : (
        <div className="card">
          <h2>Ledger integrity record</h2>
          <ApiRefusal status={ledger.status} message={ledger.error} />
        </div>
      )}

      {certificates.ok && certificates.data !== null ? (
        <CertificateCard data={certificates.data} parcelId={id} />
      ) : (
        <div className="card" aria-labelledby="certificate-heading">
          <h2 id="certificate-heading">Prototype certificate</h2>
          <ApiRefusal status={certificates.status} message={certificates.error} />
        </div>
      )}

      <div className="card" aria-labelledby="transfers-heading">
        <h2 id="transfers-heading">Ownership transfers (PR1-M9)</h2>
        {!transfers.ok || transfers.data === null ? (
          <ApiRefusal status={transfers.status} message={transfers.error} />
        ) : transfers.data.transfers.length === 0 ? (
          <p className="muted">No ownership transfer has been requested for this parcel.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Transfer</th>
                <th scope="col">Status</th>
                <th scope="col">From</th>
                <th scope="col">To</th>
                <th scope="col">Effective</th>
                <th scope="col">Ledger</th>
              </tr>
            </thead>
            <tbody>
              {transfers.data.transfers.map((tr) => (
                <tr key={tr.id}>
                  <td>
                    <Link href={`/officer/transfers/${tr.id}` as Route}>{tr.transferRef}</Link>
                  </td>
                  <td>
                    <StatusBadge status={tr.status} />
                  </td>
                  <td>{tr.transferorName}</td>
                  <td>{tr.transfereeName}</td>
                  <td className="numeric">{tr.effectiveDate ?? '—'}</td>
                  <td>
                    <StatusBadge status={tr.ledgerStatus} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {transfers.ok && transfers.data !== null ? (
          <OwnershipTable
            caption="Ownership chronology (oldest first; closed interests are kept)"
            rows={transfers.data.ownershipHistory}
          />
        ) : null}
      </div>

      <div className="card">
        <h2>Ownership interests</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Party</th>
              <th scope="col">Interest</th>
              <th scope="col">Share</th>
              <th scope="col">From</th>
              <th scope="col">Current</th>
              <th scope="col">Source</th>
            </tr>
          </thead>
          <tbody>
            {interests.map((i) => (
              <tr key={i.id}>
                <td>
                  {i.partyName} <span className="muted">({i.partyType.toLowerCase()})</span>
                </td>
                <td>{i.interestType}</td>
                <td className="numeric">{`${i.shareNumerator}/${i.shareDenominator}`}</td>
                <td className="numeric">{i.startDate}</td>
                <td>{i.isCurrent ? 'Yes' : `No (ended ${i.endDate ?? '—'})`}</td>
                <td>{i.sourceEvent}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2>Ownership history (append-only)</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">Recorded</th>
              <th scope="col">Event</th>
              <th scope="col">Effective</th>
              <th scope="col">By</th>
            </tr>
          </thead>
          <tbody>
            {history.map((h, index) => (
              <tr key={`${h.ownershipInterestId}-${index}`}>
                <td className="numeric">{formatDateTime(h.recordedAt)}</td>
                <td>{h.eventType}</td>
                <td className="numeric">{h.effectiveOn}</td>
                <td>
                  <code>{h.recordedBySubject}</code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
