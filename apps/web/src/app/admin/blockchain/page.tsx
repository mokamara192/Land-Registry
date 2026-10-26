import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, StatusBadge, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { KeyValue, Panel, StatTile } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import type { CertificateCounts, CertificateStatus } from '@/lib/certificates/types';
import type { BlockchainStatus } from '@/lib/officer/types';

export const dynamic = 'force-dynamic';

const STATE_ORDER = [
  'NOT_ANCHORED',
  'PENDING',
  'SUBMITTED',
  'FAILED_RETRYABLE',
  'FAILED_PERMANENT',
  'ANCHORED',
] as const;

const CERTIFICATE_STATE_ORDER: readonly CertificateStatus[] = [
  'PREPARING',
  'PENDING_ANCHOR',
  'ISSUED',
  'REVOKED',
  'SUPERSEDED',
  'FAILED',
];

/**
 * National administrator overview of PR1-M7 ledger anchoring: reachability of
 * the development Fabric network and the anchoring state of every registered
 * parcel, plus PR1-M8 prototype certificate counts by status (shown only when
 * that call succeeds). Diagnostics only; no personal data (the API returns none).
 */
export default async function BlockchainAdminPage() {
  await requireAnyRole(['national_admin'], '/admin/blockchain');
  const [result, certificates] = await Promise.all([
    authenticatedFetch<BlockchainStatus>('/api/v1/blockchain/status'),
    authenticatedFetch<CertificateCounts>('/api/v1/certificates'),
  ]);
  const certificateCounts =
    certificates.ok && certificates.data !== null ? certificates.data.counts : null;

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'National administration', href: '/admin' },
          { label: 'Ledger anchoring' },
        ]}
        eyebrow="National administration"
        title="Ledger anchoring (prototype)"
        intro="Reachability of the development Fabric network, the anchoring state of every registered parcel and prototype certificate counts. Diagnostics only; the ledger holds hashes, never personal data."
      />
      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <>
          <p className="notice">{result.data.notice}</p>
          <div className="stat-grid">
            <StatTile
              label="Development ledger"
              value={result.data.ledger.reachable ? 'Online' : 'Offline'}
              hint={`${result.data.ledger.channel} / ${result.data.ledger.chaincode}`}
              tone={result.data.ledger.reachable ? 'positive' : 'negative'}
              icon="database"
            />
            <StatTile
              label="Anchored parcels"
              value={result.data.counts.ANCHORED ?? 0}
              hint="Integrity record confirmed"
              tone="positive"
              icon="ledger"
            />
            <StatTile
              label="Pending or submitted"
              value={(result.data.counts.PENDING ?? 0) + (result.data.counts.SUBMITTED ?? 0)}
              hint="On the way to the ledger"
              tone="attention"
              icon="ledger"
            />
            <StatTile
              label="Failures"
              value={
                (result.data.counts.FAILED_RETRYABLE ?? 0) +
                (result.data.counts.FAILED_PERMANENT ?? 0)
              }
              hint="Retryable or permanent"
              tone="negative"
              icon="shield"
            />
          </div>

          <div className="split">
            <Panel title="Development ledger" headingId="dev-ledger-heading">
              <dl className="kv kv--stack">
                <KeyValue label="Enabled">
                  {result.data.ledger.enabled ? 'Yes' : 'No (FABRIC_ENABLED=false)'}
                </KeyValue>
                <KeyValue label="Reachable">
                  <StatusBadge status={result.data.ledger.reachable ? 'UP' : 'DOWN'} />{' '}
                  {result.data.ledger.detail}
                </KeyValue>
                <KeyValue label="Channel / chaincode">
                  <code>{result.data.ledger.channel}</code> /{' '}
                  <code>{result.data.ledger.chaincode}</code>{' '}
                  {result.data.ledger.contractVersion !== null
                    ? `v${result.data.ledger.contractVersion}`
                    : ''}
                </KeyValue>
              </dl>
            </Panel>

            <Panel
              title="Registered parcels by ledger state"
              headingId="parcel-states-heading"
              flush
            >
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">State</th>
                      <th scope="col">Parcels</th>
                    </tr>
                  </thead>
                  <tbody>
                    {STATE_ORDER.map((state) => (
                      <tr key={state}>
                        <td>
                          <StatusBadge status={state} />
                        </td>
                        <td className="numeric">{result.data?.counts[state] ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </div>

          {certificateCounts !== null ? (
            <Panel
              title="Prototype certificates by status"
              headingId="certificate-counts-heading"
              flush
            >
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Status</th>
                      <th scope="col">Certificates</th>
                    </tr>
                  </thead>
                  <tbody>
                    {CERTIFICATE_STATE_ORDER.map((state) => (
                      <tr key={state}>
                        <td>
                          <StatusBadge status={state} />
                        </td>
                        <td className="numeric">{certificateCounts[state] ?? 0}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ) : null}

          <Panel title="Recent anchoring activity" headingId="recent-anchoring-heading" flush>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Parcel</th>
                    <th scope="col">State</th>
                    <th scope="col">Attempts</th>
                    <th scope="col">Last error class</th>
                    <th scope="col">Transaction</th>
                    <th scope="col">Updated</th>
                  </tr>
                </thead>
                <tbody>
                  {result.data.recent.map((a) => (
                    <tr key={a.id}>
                      <td>
                        <Link
                          className="table__primary"
                          href={`/officer/parcels/${a.parcelId}` as Route}
                        >
                          {a.parcelRef}
                        </Link>
                      </td>
                      <td>
                        <StatusBadge status={a.status} />
                      </td>
                      <td className="numeric">{a.attemptCount}</td>
                      <td>{a.lastErrorClass ?? '—'}</td>
                      <td>
                        {a.fabricTxId !== null ? <code>{a.fabricTxId.slice(0, 16)}…</code> : '—'}
                      </td>
                      <td className="numeric">{formatDateTime(a.updatedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </>
      )}
    </>
  );
}
