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
import { PageHeader } from '@/components/workspace/PageHeader';
import { KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { mayOpen } from '@/lib/auth/permissions';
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

function LedgerCard({
  ledger,
  parcelId,
}: {
  readonly ledger: ParcelLedger;
  readonly parcelId: string;
}) {
  const a = ledger.anchor;
  const problem = a?.lastErrorClass ?? null;
  return (
    <Panel
      title="Ledger integrity record"
      headingId="ledger-heading"
      description="A tamper-evidence record of this registration on the PROTOTYPE ledger (hashes only, no personal data). The registration itself is held in the registry database and does not depend on it."
      footer={ledger.notice}
    >
      <dl className="kv kv--stack">
        <KeyValue label="Status">
          <StatusBadge status={ledger.ledgerStatus} /> {ledger.ledgerStatusLabel}
        </KeyValue>
        {a !== null ? (
          <>
            <KeyValue label="Record reference">
              <code>{a.anchorKey}</code>
            </KeyValue>
            <KeyValue label="Ledger transaction">
              {a.fabricTxId !== null ? <code className="hash">{a.fabricTxId}</code> : '—'}
              {a.blockNumber !== null ? ` (block ${a.blockNumber})` : ''}
            </KeyValue>
            <KeyValue label="Confirmed">{formatDateTime(a.confirmedAt)}</KeyValue>
            <KeyValue label="Record fingerprint">
              <code className="hash">{a.payloadSha256}</code>
            </KeyValue>
            <KeyValue label="Attempts">
              {a.attemptCount}
              {a.nextAttemptAt !== null ? ` · next try ${formatDateTime(a.nextAttemptAt)}` : ''}
            </KeyValue>
            {problem !== null && ledger.ledgerStatus !== 'ANCHORED' ? (
              <KeyValue label="Last problem">
                {PROBLEM_TEXT[problem] ?? 'the ledger reported an error'}
              </KeyValue>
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
    </Panel>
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
    <Panel
      title="Prototype certificate"
      headingId="certificate-heading"
      description="A certificate can be issued only for an anchored registration that verifies against the ledger. The server decides eligibility; this page only shows its answer."
      footer={data.notice}
    >
      <dl className="kv kv--stack">
        <KeyValue label="Eligible for a new certificate">
          {eligibility.eligible ? 'Yes' : 'No'}
        </KeyValue>
        <KeyValue label="Registration ledger status">
          <StatusBadge status={eligibility.registrationLedgerStatus} />
          {eligibility.registrationVerification !== null
            ? ` · verification ${eligibility.registrationVerification.replaceAll('_', ' ')}`
            : ''}
        </KeyValue>
        <KeyValue label="Current certificate">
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
        </KeyValue>
        {current !== null ? (
          <KeyValue label="Issue ledger transaction">
            {current.issueTxId !== null ? <code className="hash">{current.issueTxId}</code> : '—'}
          </KeyValue>
        ) : null}
      </dl>
      {!eligibility.eligible && eligibility.problems.length > 0 ? (
        <>
          <p className="subhead">Why a certificate cannot be issued now:</p>
          <ul className="plain-list">
            {eligibility.problems.map((code) => (
              <li key={code}>{eligibilityProblemText(code)}</li>
            ))}
          </ul>
        </>
      ) : null}
      {previous.length > 0 ? (
        <div className="table-wrap">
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
                    <Link href={`/officer/certificates/${c.id}` as Route}>
                      {c.certificateNumber}
                    </Link>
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
        </div>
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
    </Panel>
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
  const session = await requirePage('officerParcel', `/officer/parcels/${id}`);
  const mayOpenRights = mayOpen(session.capabilities, 'registerParcelRights');
  // PR2-M3 GIS QA workspace (same parcel-read permissions as GET /parcels/{id}/gis-workspace).
  const mayOpenGis = mayOpen(session.capabilities, 'parcelGis');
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
        <PageHeader
          crumbs={[{ label: 'Workspace', href: '/portal' }, { label: 'Parcel' }]}
          title="Parcel"
        />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const { parcel, interests, history, notice } = result.data;

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Workspace', href: '/portal' },
          ...(parcel.registrationApplicationId !== null
            ? [
                {
                  label: 'Application',
                  href: `/officer/applications/${parcel.registrationApplicationId}`,
                },
              ]
            : []),
          { label: parcel.parcelRef },
        ]}
        eyebrow="Registered parcel (prototype)"
        title={parcel.parcelRef}
        badge={<StatusBadge status={parcel.status} />}
        meta={[
          `${formatNumber(parcel.areaSqm)} m²`,
          `Registered ${formatDateTime(parcel.registeredAt)}`,
          `Ledger ${parcel.ledgerStatus.replaceAll('_', ' ').toLowerCase()}`,
        ]}
        actions={
          mayOpenRights || mayOpenGis ? (
            <>
              {mayOpenRights ? (
                <Link
                  className="button button--secondary"
                  href={`/register/parcels/${parcel.id}` as Route}
                >
                  Rights register
                </Link>
              ) : null}
              {mayOpenGis ? (
                <Link
                  className="button button--secondary"
                  href={`/officer/parcels/${parcel.id}/gis` as Route}
                >
                  GIS workspace
                </Link>
              ) : null}
            </>
          ) : undefined
        }
      />
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> {notice}
      </p>
      <OutcomeNotice params={query} />

      <Panel title="Parcel" headingId="parcel-heading">
        <dl className="kv">
          <KeyValue label="Area / perimeter">
            {formatNumber(parcel.areaSqm)} m² / {formatNumber(parcel.perimeterM)} m (EPSG:
            {parcel.measurementSrid})
          </KeyValue>
          <KeyValue label="Registered">{formatDateTime(parcel.registeredAt)}</KeyValue>
          <KeyValue label="Ledger status">{parcel.ledgerStatus}</KeyValue>
          <KeyValue label="Source survey">
            {parcel.sourceSurveyId !== null ? (
              <Link href={`/officer/surveys/${parcel.sourceSurveyId}` as Route}>
                accepted survey
              </Link>
            ) : (
              '—'
            )}
          </KeyValue>
        </dl>
      </Panel>

      <div className="split">
        {ledger.ok && ledger.data !== null ? (
          <LedgerCard ledger={ledger.data} parcelId={id} />
        ) : (
          <Panel title="Ledger integrity record" headingId="ledger-heading">
            <ApiRefusal status={ledger.status} message={ledger.error} />
          </Panel>
        )}

        {certificates.ok && certificates.data !== null ? (
          <CertificateCard data={certificates.data} parcelId={id} />
        ) : (
          <Panel title="Prototype certificate" headingId="certificate-heading">
            <ApiRefusal status={certificates.status} message={certificates.error} />
          </Panel>
        )}
      </div>

      <Panel title="Ownership interests" headingId="interests-heading" flush>
        <div className="table-wrap">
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
      </Panel>

      <Panel title="Ownership transfers (PR1-M9)" headingId="transfers-heading">
        {!transfers.ok || transfers.data === null ? (
          <ApiRefusal status={transfers.status} message={transfers.error} />
        ) : transfers.data.transfers.length === 0 ? (
          <p className="muted">No ownership transfer has been requested for this parcel.</p>
        ) : (
          <div className="table-wrap">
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
          </div>
        )}
        {transfers.ok && transfers.data !== null ? (
          <div className="table-wrap">
            <OwnershipTable
              caption="Ownership chronology (oldest first; closed interests are kept)"
              rows={transfers.data.ownershipHistory}
            />
          </div>
        ) : null}
      </Panel>

      <Panel title="Ownership history (append-only)" headingId="history-heading" flush>
        <div className="table-wrap">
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
      </Panel>
    </>
  );
}
