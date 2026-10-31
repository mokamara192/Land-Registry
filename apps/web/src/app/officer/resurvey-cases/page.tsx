import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, OutcomeNotice, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { P } from '@/lib/auth/permissions';
import type { CaseList } from '@/lib/cadastre/types';
import { newIdempotencyKey } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

const STATUSES = ['OPEN', 'SURVEY_ACCEPTED', 'CLOSED'] as const;

/**
 * Parcel-only resurvey cases in the caller's jurisdiction (PR2-M3, resolves ADR-0022
 * OI-9). The API filters the list in SQL; the open-case form appears for holders of
 * survey:assign, and the API re-checks the permission, the parcel's jurisdiction and that
 * the parcel is REGISTERED. A case never changes the registered parcel.
 */
export default async function ResurveyCasesPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const session = await requirePage('resurveyCases', '/officer/resurvey-cases');
  const params = await searchParams;
  const status = firstParam(params, 'status');
  const query = new URLSearchParams({ pageSize: '50' });
  if (status !== null && (STATUSES as readonly string[]).includes(status)) {
    query.set('status', status);
  }
  const result = await authenticatedFetch<CaseList>(`/api/v1/resurvey-cases?${query}`);
  const mayCreate = session.capabilities.includes(P.surveyAssign);

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Cadastral quality' }, { label: 'Resurvey cases' }]}
        eyebrow="Cadastral quality"
        title="Resurvey cases"
        intro="A resurvey of a REGISTERED parcel without an application. It records evidence only: the registered boundary, status and ledger anchor never change."
      />
      <OutcomeNotice params={params} />
      {result.ok && result.data !== null ? <p className="notice">{result.data.notice}</p> : null}

      <form className="toolbar filter-bar" method="get" action="/officer/resurvey-cases" aria-label="Filter cases">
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

      <div className="detail-grid">
        <div className="detail-grid__main">
          {!result.ok || result.data === null ? (
            <ApiRefusal status={result.status} message={result.error} />
          ) : (
            <Panel title="Cases" headingId="cases-heading" flush>
              <div className="table-wrap">
                <table className="table">
                  <caption>
                    {result.data.total} case{result.data.total === 1 ? '' : 's'} in your jurisdiction
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Case</th>
                      <th scope="col">Parcel</th>
                      <th scope="col">District</th>
                      <th scope="col">Status</th>
                      <th scope="col">Open surveys</th>
                      <th scope="col">Opened</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.data.items.length === 0 ? (
                      <tr>
                        <td colSpan={6}>No resurvey case matches.</td>
                      </tr>
                    ) : (
                      result.data.items.map((c) => (
                        <tr key={c.id}>
                          <td>
                            <Link
                              className="table__primary"
                              href={`/officer/resurvey-cases/${c.id}` as Route}
                            >
                              {c.caseRef}
                            </Link>
                          </td>
                          <td>{c.parcelRef}</td>
                          <td>{c.districtCode}</td>
                          <td>
                            <StatusBadge status={c.status} />
                          </td>
                          <td className="numeric">{c.openSurveys}</td>
                          <td className="numeric">{formatDateTime(c.createdAt)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </Panel>
          )}
        </div>
        <div className="detail-grid__aside">
          {mayCreate ? (
            <Panel title="Open a resurvey case" headingId="open-case-heading">
              <form className="action" method="post" action="/officer/resurvey-cases/create">
                <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                <div className="form-row">
                  <label htmlFor="case-parcel">Registered parcel reference</label>
                  <input
                    id="case-parcel"
                    name="parcelRef"
                    required
                    pattern="SL-[A-Z]{2,6}-[0-9]{6}"
                    placeholder="SL-WAU-000123"
                    maxLength={20}
                  />
                </div>
                <div className="form-row">
                  <label htmlFor="case-reason">Reason (required)</label>
                  <textarea id="case-reason" name="reason" required maxLength={2000} rows={3} />
                </div>
                <p className="muted">
                  Who may order a resurvey and its legal effect: LEGAL VALIDATION REQUIRED.
                </p>
                <button type="submit" className="button">
                  Open case
                </button>
              </form>
            </Panel>
          ) : null}
        </div>
      </div>
    </>
  );
}
