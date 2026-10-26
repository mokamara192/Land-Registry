import { ApiRefusal } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, Panel } from '@/components/workspace/Panel';
import type { CountItem, RegistrySummary } from '@/lib/access/types';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';

export const dynamic = 'force-dynamic';

function CountTable({
  title,
  id,
  rows,
}: {
  readonly title: string;
  readonly id: string;
  readonly rows: readonly CountItem[];
}) {
  const total = rows.reduce((sum, r) => sum + r.count, 0);
  return (
    <Panel title={title} headingId={id} flush>
      {rows.length === 0 ? (
        <EmptyState>No records in your jurisdiction.</EmptyState>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <caption>
              {total.toLocaleString('en-GB')} record{total === 1 ? '' : 's'}
            </caption>
            <thead>
              <tr>
                <th scope="col">District</th>
                <th scope="col">Status</th>
                <th scope="col" className="numeric">
                  Count
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={`${r.districtCode ?? 'none'}-${r.status}`}>
                  <td>{r.districtCode ?? 'No district'}</td>
                  <td>{r.status.replaceAll('_', ' ')}</td>
                  <td className="numeric">{r.count.toLocaleString('en-GB')}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}

/**
 * Registry summary (PR2-M1 lightweight reporting). Counts only, computed by the API
 * inside the caller's jurisdiction; a district outside it is never counted or named.
 */
export default async function ReportsPage() {
  await requirePage('complianceReports', '/compliance/reports');
  const result = await authenticatedFetch<RegistrySummary>('/api/v1/compliance/registry-summary');

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Compliance', href: '/compliance' }, { label: 'Registry summary' }]}
        eyebrow="Compliance"
        title="Registry summary"
        intro="Counts of synthetic records by district and status, inside your jurisdiction. Not official statistics."
      />
      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <>
          <p className="notice">{result.data.notice}</p>
          <div className="split">
            <CountTable title="Applications" id="apps-heading" rows={result.data.applications} />
            <CountTable title="Parcels" id="parcels-heading" rows={result.data.parcels} />
            <CountTable title="Ownership transfers" id="transfers-heading" rows={result.data.transfers} />
            <CountTable title="Certificates" id="certs-heading" rows={result.data.certificates} />
          </div>
        </>
      )}
    </>
  );
}
