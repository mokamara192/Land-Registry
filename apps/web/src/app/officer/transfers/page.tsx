import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import { TRANSFER_STATUSES, isTransferStatus, type TransferQueue } from '@/lib/transfers/types';

export const dynamic = 'force-dynamic';

const PAGE_SIZE = 25;
const DEFAULT_STATUSES = ['SUBMITTED', 'UNDER_REVIEW'] as const;

/**
 * Officer transfer queue (PR1-M9). Filtering and paging are done by the API;
 * this page only builds the query string from validated inputs. Every row and
 * action is re-authorised by the API. There is no public transfer list.
 */
export default async function TransferQueuePage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  await requireAnyRole(['land_officer', 'district_admin', 'national_admin'], '/officer/transfers');
  const params = await searchParams;

  const status = firstParam(params, 'status');
  const pageRaw = Number.parseInt(firstParam(params, 'page') ?? '1', 10);
  const page = Number.isInteger(pageRaw) && pageRaw >= 1 && pageRaw <= 10_000 ? pageRaw : 1;
  const statuses = status !== null && isTransferStatus(status) ? [status] : [...DEFAULT_STATUSES];

  const query = new URLSearchParams({ page: String(page), pageSize: String(PAGE_SIZE) });
  for (const s of statuses) {
    query.append('status', s);
  }
  const result = await authenticatedFetch<TransferQueue>(`/api/v1/officer/transfers?${query}`);
  const pageLink = (target: number) => {
    const next = new URLSearchParams({ page: String(target) });
    if (status !== null && isTransferStatus(status)) {
      next.set('status', status);
    }
    return `/officer/transfers?${next}` as Route;
  };

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Workspace', href: '/portal' }, { label: 'Ownership transfers' }]}
        eyebrow="Registry work"
        title="Ownership transfer queue"
        intro="Prototype ownership transfer requests from current owners. By default only requests awaiting a decision are listed. A transfer here is a prototype workflow record, not a legally binding conveyance (LEGAL VALIDATION REQUIRED)."
      />

      <form
        className="toolbar filter-bar"
        method="get"
        action="/officer/transfers"
        aria-label="Filter transfers"
      >
        <div className="form-row">
          <label htmlFor="status">Status</label>
          <select id="status" name="status" defaultValue={status ?? ''}>
            <option value="">Awaiting a decision</option>
            {TRANSFER_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row filter-bar__submit">
          <button className="button" type="submit">
            Apply filter
          </button>
        </div>
      </form>

      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <Panel
          title="Transfer requests"
          headingId="transfers-list-heading"
          description="Newest requests first."
          flush
          footer={result.data.notice}
        >
          <div className="table-wrap">
            <table className="table">
              <caption>
                {result.data.total} transfer{result.data.total === 1 ? '' : 's'} · page{' '}
                {result.data.page}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Transfer</th>
                  <th scope="col">Parcel</th>
                  <th scope="col">Status</th>
                  <th scope="col">From</th>
                  <th scope="col">To</th>
                  <th scope="col">Requested</th>
                  <th scope="col">Ledger</th>
                </tr>
              </thead>
              <tbody>
                {result.data.items.length === 0 ? (
                  <tr>
                    <td colSpan={7}>No transfers match this filter.</td>
                  </tr>
                ) : (
                  result.data.items.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <Link
                          className="table__primary"
                          href={`/officer/transfers/${item.id}` as Route}
                        >
                          {item.transferRef}
                        </Link>
                      </td>
                      <td>
                        <Link href={`/officer/parcels/${item.parcelId}` as Route}>
                          {item.parcelRef}
                        </Link>
                      </td>
                      <td>
                        <StatusBadge status={item.status} />
                      </td>
                      <td>{item.transferorName}</td>
                      <td>{item.transfereeName}</td>
                      <td className="numeric">{formatDateTime(item.requestedAt)}</td>
                      <td>
                        <StatusBadge status={item.ledgerStatus} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <nav className="pagination" aria-label="Transfer queue pages">
            <span className="muted">
              Page {result.data.page} of {Math.max(1, Math.ceil(result.data.total / PAGE_SIZE))}
            </span>
            {page > 1 ? (
              <Link className="button button--secondary" href={pageLink(page - 1)}>
                Previous page
              </Link>
            ) : null}
            {page * PAGE_SIZE < result.data.total ? (
              <Link className="button button--secondary" href={pageLink(page + 1)}>
                Next page
              </Link>
            ) : null}
          </nav>
        </Panel>
      )}
    </>
  );
}
