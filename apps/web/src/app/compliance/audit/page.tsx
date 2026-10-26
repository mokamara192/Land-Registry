import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import type { AuditSearch } from '@/lib/access/types';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';

export const dynamic = 'force-dynamic';

const PAGE_SIZE = 25;
const OUTCOMES = ['SUCCESS', 'DENIED', 'CONFLICT', 'REPLAYED', 'PRECONDITION_FAILED', 'FAILED'];

function compact(value: Record<string, unknown> | null): string | null {
  if (value === null || Object.keys(value).length === 0) {
    return null;
  }
  return JSON.stringify(value);
}

/**
 * Audit trail search (PR2-M1, ADR-0029 accepted portion). The API returns only
 * events in the caller's jurisdiction (an event with no district is national-only)
 * and records the search itself. Read-only; export is not implemented.
 */
export default async function AuditPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  await requirePage('complianceAudit', '/compliance/audit');
  const params = await searchParams;
  const action = firstParam(params, 'action');
  const outcome = firstParam(params, 'outcome');
  const resourceType = firstParam(params, 'resourceType');
  const district = firstParam(params, 'districtCode');
  const pageRaw = Number.parseInt(firstParam(params, 'page') ?? '1', 10);
  const page = Number.isInteger(pageRaw) && pageRaw >= 1 && pageRaw <= 10_000 ? pageRaw : 1;

  const query = new URLSearchParams({ page: String(page), pageSize: String(PAGE_SIZE) });
  if (action !== null && /^[A-Z][A-Z_]{2,63}$/.test(action)) {
    query.set('action', action);
  }
  if (outcome !== null && OUTCOMES.includes(outcome)) {
    query.set('outcome', outcome);
  }
  if (resourceType !== null && /^[A-Z][A-Z_]{2,40}$/.test(resourceType)) {
    query.set('resourceType', resourceType);
  }
  if (district !== null && /^[A-Z]{2,6}$/.test(district)) {
    query.set('districtCode', district);
  }
  const result = await authenticatedFetch<AuditSearch>(`/api/v1/compliance/audit-events?${query}`);
  const pageLink = (target: number) => {
    const next = new URLSearchParams(query);
    next.delete('pageSize');
    next.set('page', String(target));
    return `/compliance/audit?${next}` as Route;
  };

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Compliance', href: '/compliance' }, { label: 'Audit trail' }]}
        eyebrow="Compliance"
        title="Audit trail"
        intro="Append-only record of synthetic registry activity in your jurisdiction, newest first. Searching it is itself audited."
      />

      <form
        className="toolbar filter-bar"
        method="get"
        action="/compliance/audit"
        aria-label="Filter the audit trail"
      >
        <div className="form-row">
          <label htmlFor="action">Action</label>
          <input
            id="action"
            name="action"
            maxLength={64}
            pattern="[A-Z][A-Z_]{2,63}"
            placeholder="e.g. PERMISSION_GRANTED"
            defaultValue={query.get('action') ?? ''}
          />
        </div>
        <div className="form-row">
          <label htmlFor="outcome">Outcome</label>
          <select id="outcome" name="outcome" defaultValue={query.get('outcome') ?? ''}>
            <option value="">Any outcome</option>
            {OUTCOMES.map((o) => (
              <option key={o} value={o}>
                {o.replaceAll('_', ' ')}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row">
          <label htmlFor="resourceType">Resource type</label>
          <input
            id="resourceType"
            name="resourceType"
            maxLength={41}
            pattern="[A-Z][A-Z_]{2,40}"
            placeholder="e.g. USER_MEMBERSHIP"
            defaultValue={query.get('resourceType') ?? ''}
          />
        </div>
        <div className="form-row">
          <label htmlFor="districtCode">District</label>
          <select id="districtCode" name="districtCode" defaultValue={query.get('districtCode') ?? ''}>
            <option value="">All in my jurisdiction</option>
            <option value="WAU">WAU — Western Area Urban</option>
            <option value="WAR">WAR — Western Area Rural</option>
          </select>
        </div>
        <div className="form-row filter-bar__submit">
          <button className="button" type="submit">
            Search
          </button>
          <Link className="button button--secondary" href="/compliance/audit">
            Reset
          </Link>
        </div>
      </form>

      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <Panel title="Events" headingId="events-heading" flush footer={result.data.notice}>
          <div className="table-wrap">
            <table className="table">
              <caption>
                {result.data.total} event{result.data.total === 1 ? '' : 's'} · page{' '}
                {result.data.page}
              </caption>
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Action</th>
                  <th scope="col">Outcome</th>
                  <th scope="col">Resource</th>
                  <th scope="col">District</th>
                  <th scope="col">Actor</th>
                  <th scope="col">Change</th>
                </tr>
              </thead>
              <tbody>
                {result.data.items.length === 0 ? (
                  <tr>
                    <td colSpan={7}>No events match these filters in your jurisdiction.</td>
                  </tr>
                ) : (
                  result.data.items.map((e) => {
                    const before = compact(e.previousState);
                    const after = compact(e.newState);
                    return (
                      <tr key={e.id}>
                        <td className="numeric">{formatDateTime(e.occurredAt)}</td>
                        <td>
                          <code>{e.action}</code>
                        </td>
                        <td>
                          <StatusBadge status={e.outcome} />
                        </td>
                        <td>
                          {e.resourceType.replaceAll('_', ' ').toLowerCase()}
                          {e.resourceId !== null ? (
                            <>
                              <br />
                              <code className="hash">{e.resourceId}</code>
                            </>
                          ) : null}
                        </td>
                        <td>{e.districtCode ?? '—'}</td>
                        <td>
                          <code>{e.actorSubject}</code>
                          {e.actorPermission !== null ? (
                            <>
                              <br />
                              <span className="muted">{e.actorPermission}</span>
                            </>
                          ) : null}
                        </td>
                        <td>
                          {before === null && after === null ? (
                            <span className="muted">—</span>
                          ) : (
                            <pre className="audit-json">
                              {before !== null ? `before ${before}` : ''}
                              {before !== null && after !== null ? '\n' : ''}
                              {after !== null ? `after ${after}` : ''}
                            </pre>
                          )}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
          <nav className="pagination" aria-label="Audit pages">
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
