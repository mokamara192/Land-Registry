import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, StatusBadge, formatDateTime } from '@/components/officer/ui';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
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

/**
 * National administrator overview of PR1-M7 ledger anchoring: reachability of
 * the development Fabric network and the anchoring state of every registered
 * parcel. Diagnostics only; no personal data (the API returns none).
 */
export default async function BlockchainAdminPage() {
  await requireAnyRole(['national_admin'], '/admin/blockchain');
  const result = await authenticatedFetch<BlockchainStatus>('/api/v1/blockchain/status');

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/admin">National administration</Link> › Ledger anchoring
      </p>
      <h1 className="page-title">Ledger anchoring (prototype)</h1>
      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <>
          <p className="notice">{result.data.notice}</p>
          <div className="card">
            <h2>Development ledger</h2>
            <dl className="definition-list">
              <dt>Enabled</dt>
              <dd>{result.data.ledger.enabled ? 'Yes' : 'No (FABRIC_ENABLED=false)'}</dd>
              <dt>Reachable</dt>
              <dd>
                <StatusBadge status={result.data.ledger.reachable ? 'UP' : 'DOWN'} />{' '}
                {result.data.ledger.detail}
              </dd>
              <dt>Channel / chaincode</dt>
              <dd>
                <code>{result.data.ledger.channel}</code> /{' '}
                <code>{result.data.ledger.chaincode}</code>{' '}
                {result.data.ledger.contractVersion !== null
                  ? `v${result.data.ledger.contractVersion}`
                  : ''}
              </dd>
            </dl>
          </div>

          <div className="card">
            <h2>Registered parcels by ledger state</h2>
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

          <div className="card">
            <h2>Recent anchoring activity</h2>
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
                      <Link href={`/officer/parcels/${a.parcelId}` as Route}>{a.parcelRef}</Link>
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
        </>
      )}
    </>
  );
}
