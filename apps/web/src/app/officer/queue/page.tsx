import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import { REVIEW_STATUSES, type QueueResponse } from '@/lib/officer/types';

export const dynamic = 'force-dynamic';

const PAGE_SIZE = 25;

/**
 * Officer review queue (PR1-M6). Filtering, sorting and paging are done by the
 * API; this page only builds the query string from validated inputs.
 */
export default async function ReviewQueuePage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  await requireAnyRole(['land_officer', 'district_admin'], '/officer/queue');
  const params = await searchParams;

  const status = firstParam(params, 'status');
  const district = firstParam(params, 'districtCode');
  const reference = firstParam(params, 'reference');
  const sort = firstParam(params, 'sort') === 'updatedAt' ? 'updatedAt' : 'submittedAt';
  const order = firstParam(params, 'order') === 'asc' ? 'asc' : 'desc';
  const pageRaw = Number.parseInt(firstParam(params, 'page') ?? '1', 10);
  const page = Number.isInteger(pageRaw) && pageRaw >= 1 && pageRaw <= 10_000 ? pageRaw : 1;

  const query = new URLSearchParams({ sort, order, page: String(page), pageSize: String(PAGE_SIZE) });
  if (status !== null && (REVIEW_STATUSES as readonly string[]).includes(status)) {
    query.set('status', status);
  }
  if (district !== null && /^[A-Z]{2,6}$/.test(district)) {
    query.set('districtCode', district);
  }
  if (reference !== null && /^[A-Z0-9-]{1,15}$/.test(reference.toUpperCase())) {
    query.set('reference', reference.toUpperCase());
  }

  const result = await authenticatedFetch<QueueResponse>(`/api/v1/officer/review-queue?${query}`);
  const pageLink = (target: number) => {
    const next = new URLSearchParams(query);
    next.delete('pageSize');
    next.set('page', String(target));
    return `/officer/queue?${next}` as Route;
  };

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/officer">Officer portal</Link> › Review queue
      </p>
      <h1 className="page-title">Review queue</h1>
      <p className="page-intro">
        Submitted applications in every review state. Citizen drafts are never shown here.
        Every row and action is re-authorised by the API.
      </p>

      <form className="toolbar" method="get" action="/officer/queue" aria-label="Filter the queue">
        <div className="form-row">
          <label htmlFor="status">Status</label>
          <select id="status" name="status" defaultValue={query.get('status') ?? ''}>
            <option value="">All review states</option>
            {REVIEW_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row">
          <label htmlFor="districtCode">District</label>
          <select id="districtCode" name="districtCode" defaultValue={query.get('districtCode') ?? ''}>
            <option value="">All districts</option>
            <option value="WAU">WAU — Western Area Urban</option>
            <option value="WAR">WAR — Western Area Rural</option>
          </select>
        </div>
        <div className="form-row">
          <label htmlFor="reference">Reference starts with</label>
          <input
            id="reference"
            name="reference"
            maxLength={15}
            pattern="[A-Za-z0-9-]{1,15}"
            defaultValue={query.get('reference') ?? ''}
          />
        </div>
        <div className="form-row">
          <label htmlFor="sort">Sort by</label>
          <select id="sort" name="sort" defaultValue={sort}>
            <option value="submittedAt">Submitted</option>
            <option value="updatedAt">Last updated</option>
          </select>
        </div>
        <div className="form-row">
          <label htmlFor="order">Order</label>
          <select id="order" name="order" defaultValue={order}>
            <option value="desc">Newest first</option>
            <option value="asc">Oldest first</option>
          </select>
        </div>
        <div className="form-row">
          <button className="button" type="submit">
            Apply
          </button>
        </div>
      </form>

      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <div className="card">
          <table className="table">
            <caption>
              {result.data.total} case{result.data.total === 1 ? '' : 's'} · page {result.data.page}
            </caption>
            <thead>
              <tr>
                <th scope="col">Reference</th>
                <th scope="col">Status</th>
                <th scope="col">District</th>
                <th scope="col">Submitted</th>
                <th scope="col">Updated</th>
                <th scope="col">Latest survey</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.length === 0 ? (
                <tr>
                  <td colSpan={6}>No cases match these filters.</td>
                </tr>
              ) : (
                result.data.items.map((item) => (
                  <tr key={item.id}>
                    <td>
                      <Link href={`/officer/applications/${item.id}` as Route}>{item.referenceNo}</Link>
                    </td>
                    <td>
                      <StatusBadge status={item.status} />
                    </td>
                    <td>
                      {item.districtCode ?? '—'}
                      {item.communityCode ? ` · ${item.communityCode}` : ''}
                    </td>
                    <td className="numeric">{formatDateTime(item.submittedAt)}</td>
                    <td className="numeric">{formatDateTime(item.updatedAt)}</td>
                    <td>
                      {item.latestSurveyId !== null && item.latestSurveyStatus !== null ? (
                        <Link href={`/officer/surveys/${item.latestSurveyId}` as Route}>
                          {item.latestSurveyStatus.replaceAll('_', ' ')}
                        </Link>
                      ) : (
                        'None assigned'
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          <nav className="pagination" aria-label="Queue pages">
            {page > 1 ? <Link href={pageLink(page - 1)}>Previous page</Link> : null}
            {page * PAGE_SIZE < result.data.total ? (
              <Link href={pageLink(page + 1)}>Next page</Link>
            ) : null}
          </nav>
          <p className="notice">{result.data.notice}</p>
        </div>
      )}
    </>
  );
}
