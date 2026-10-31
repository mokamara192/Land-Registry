import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, OutcomeNotice, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import type { ProposalList } from '@/lib/cadastre/types';

export const dynamic = 'force-dynamic';

const STATUSES = ['REQUESTED', 'UNDER_REVIEW', 'REJECTED', 'WITHDRAWN'] as const;

/**
 * Boundary-correction PROPOSALS in the caller's jurisdiction (PR2-M3, ADR-0022 C-2). The
 * API filters the list in SQL. There is no approved or applied state: every proposal is
 * "Proposed — not applied; the registered boundary is unchanged".
 */
export default async function BoundaryProposalsPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  await requirePage('boundaryProposals', '/officer/boundary-proposals');
  const params = await searchParams;
  const status = firstParam(params, 'status');
  const query = new URLSearchParams({ pageSize: '50' });
  if (status !== null && (STATUSES as readonly string[]).includes(status)) {
    query.set('status', status);
  }
  const result = await authenticatedFetch<ProposalList>(`/api/v1/boundary-corrections?${query}`);

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Cadastral quality' }, { label: 'Boundary proposals' }]}
        eyebrow="Cadastral quality"
        title="Boundary-correction proposals"
        intro="Proposals from accepted, QA-approved resurveys. None is ever applied in this prototype milestone; the registered boundary stays unchanged."
      />
      <OutcomeNotice params={params} />
      {result.ok && result.data !== null ? <p className="notice">{result.data.notice}</p> : null}

      <form className="toolbar filter-bar" method="get" action="/officer/boundary-proposals" aria-label="Filter proposals">
        <div className="form-row">
          <label htmlFor="status">Status</label>
          <select id="status" name="status" defaultValue={query.get('status') ?? ''}>
            <option value="">Any status</option>
            {STATUSES.map((s) => (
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
        <Panel title="Proposals" headingId="proposals-heading" flush>
          <div className="table-wrap">
            <table className="table">
              <caption>
                {result.data.total} proposal{result.data.total === 1 ? '' : 's'} in your jurisdiction
              </caption>
              <thead>
                <tr>
                  <th scope="col">Proposal</th>
                  <th scope="col">Parcel</th>
                  <th scope="col">Case</th>
                  <th scope="col">Status</th>
                  <th scope="col">Applied</th>
                  <th scope="col">Requested</th>
                </tr>
              </thead>
              <tbody>
                {result.data.items.length === 0 ? (
                  <tr>
                    <td colSpan={6}>No boundary proposal matches.</td>
                  </tr>
                ) : (
                  result.data.items.map((p) => (
                    <tr key={p.id}>
                      <td>
                        <Link
                          className="table__primary"
                          href={`/officer/boundary-proposals/${p.id}` as Route}
                        >
                          {p.proposalRef}
                        </Link>
                      </td>
                      <td>{p.parcelRef}</td>
                      <td>{p.caseRef}</td>
                      <td>
                        <StatusBadge status={p.status} />
                      </td>
                      <td>No — {p.label}</td>
                      <td className="numeric">{formatDateTime(p.requestedAt)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </>
  );
}
