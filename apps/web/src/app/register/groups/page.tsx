import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, OutcomeNotice, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import type { ReferenceGeography } from '@/lib/access/types';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { P } from '@/lib/auth/permissions';
import type { GroupList, RegisterReference } from '@/lib/register/types';

export const dynamic = 'force-dynamic';

const PAGE_SIZE = 25;
const CODE = /^[A-Z][A-Z_]{2,39}$/;

/**
 * Landholding groups in the caller's jurisdiction (PR2-M2). The API decides which
 * groups appear (filtered in SQL by the caller's group:view scope); this page only
 * builds a query string from validated inputs. The create form appears for holders of
 * group:manage; the API re-checks the permission and the chosen district.
 */
export default async function RegisterGroupsPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const session = await requirePage('registerGroups', '/register/groups');
  const params = await searchParams;
  const q = firstParam(params, 'q');
  const classification = firstParam(params, 'classification');
  const pageRaw = Number.parseInt(firstParam(params, 'page') ?? '1', 10);
  const page = Number.isInteger(pageRaw) && pageRaw >= 1 && pageRaw <= 10_000 ? pageRaw : 1;
  const query = new URLSearchParams({ page: String(page), pageSize: String(PAGE_SIZE) });
  if (q !== null && /^[A-Za-z0-9 .'-]{1,64}$/.test(q)) {
    query.set('q', q);
  }
  if (classification !== null && CODE.test(classification)) {
    query.set('classification', classification);
  }
  const mayManage = session.capabilities.includes(P.groupManage);
  const [result, reference, geography] = await Promise.all([
    authenticatedFetch<GroupList>(`/api/v1/landholding-groups?${query}`),
    authenticatedFetch<RegisterReference>('/api/v1/land-register/reference'),
    mayManage
      ? authenticatedFetch<ReferenceGeography>('/api/v1/admin/reference/geography')
      : Promise.resolve(null),
  ]);
  const groupClasses = (reference.ok && reference.data !== null ? reference.data.classifications : [])
    .filter((c) => c.appliesToGroups && c.isActive);
  const callerNational = session.memberships.some((m) => m.scopes.includes('NATIONAL'));
  const callerDistricts = new Set(
    session.memberships.flatMap((m) =>
      m.scopes.filter((s) => s.startsWith('DISTRICT:')).map((s) => s.slice('DISTRICT:'.length)),
    ),
  );
  const geo = geography !== null && geography.ok ? geography.data : null;
  const districts = (geo?.districts ?? []).filter((d) => callerNational || callerDistricts.has(d.code));
  const communities = (geo?.communities ?? []).filter(
    (c) => callerNational || callerDistricts.has(c.district_code),
  );
  const pageLink = (target: number) => {
    const next = new URLSearchParams(query);
    next.delete('pageSize');
    next.set('page', String(target));
    return `/register/groups?${next}` as Route;
  };

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Groups and rights' }, { label: 'Landholding groups' }]}
        eyebrow="Groups and rights"
        title="Landholding groups"
        intro="Synthetic family, community and other configured groups in your jurisdiction, with their members, representatives and consent evidence."
      />
      <OutcomeNotice params={params} />
      {result.ok && result.data !== null ? <p className="notice">{result.data.notice}</p> : null}

      <form className="toolbar filter-bar" method="get" action="/register/groups" aria-label="Filter groups">
        <div className="form-row">
          <label htmlFor="q">Name or reference contains</label>
          <input id="q" name="q" maxLength={64} pattern="[A-Za-z0-9 .'\-]{1,64}" defaultValue={query.get('q') ?? ''} />
        </div>
        <div className="form-row">
          <label htmlFor="classification">Classification</label>
          <select id="classification" name="classification" defaultValue={query.get('classification') ?? ''}>
            <option value="">Any classification</option>
            {groupClasses.map((c) => (
              <option key={c.code} value={c.code}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row filter-bar__submit">
          <button className="button" type="submit">
            Apply filters
          </button>
          <Link className="button button--secondary" href="/register/groups">
            Reset
          </Link>
        </div>
      </form>

      <div className="detail-grid">
        <div className="detail-grid__main">
          {!result.ok || result.data === null ? (
            <ApiRefusal status={result.status} message={result.error} />
          ) : (
            <Panel title="Groups" headingId="groups-heading" flush>
              <div className="table-wrap">
                <table className="table">
                  <caption>
                    {result.data.total} group{result.data.total === 1 ? '' : 's'} · page {result.data.page}
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Reference</th>
                      <th scope="col">Name</th>
                      <th scope="col">Classification</th>
                      <th scope="col">Jurisdiction</th>
                      <th scope="col">Status</th>
                      <th scope="col">Active members</th>
                      <th scope="col">Registered</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.data.items.length === 0 ? (
                      <tr>
                        <td colSpan={7}>No groups in your jurisdiction match these filters.</td>
                      </tr>
                    ) : (
                      result.data.items.map((g) => (
                        <tr key={g.id}>
                          <td>
                            <Link className="table__primary" href={`/register/groups/${g.id}` as Route}>
                              {g.groupRef}
                            </Link>
                          </td>
                          <td>{g.name}</td>
                          <td>{g.classificationCode}</td>
                          <td className="nowrap">
                            {g.districtCode}
                            {g.communityCode !== null ? ` · ${g.communityCode}` : ''}
                          </td>
                          <td>
                            <StatusBadge status={g.status} />
                          </td>
                          <td className="numeric">{g.activeMembers}</td>
                          <td className="numeric">{formatDateTime(g.createdAt)}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
              <nav className="pagination" aria-label="Group pages">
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
        </div>
        <div className="detail-grid__aside">
          {mayManage && districts.length > 0 && groupClasses.length > 0 ? (
            <Panel title="Register a group" headingId="create-heading">
              <form className="action" method="post" action="/register/groups/create">
                <div className="form-row">
                  <label htmlFor="group-name">Group name (synthetic)</label>
                  <input id="group-name" name="name" required minLength={3} maxLength={200} />
                </div>
                <div className="form-row">
                  <label htmlFor="group-class">Classification</label>
                  <select id="group-class" name="classificationCode" required defaultValue="">
                    <option value="" disabled>
                      Choose a classification
                    </option>
                    {groupClasses.map((c) => (
                      <option key={c.code} value={c.code}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-row">
                  <label htmlFor="group-district">District</label>
                  <select id="group-district" name="districtId" required defaultValue="">
                    <option value="" disabled>
                      Choose a district
                    </option>
                    {districts.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.code} — {d.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-row">
                  <label htmlFor="group-community">Community (optional)</label>
                  <select id="group-community" name="communityId" defaultValue="">
                    <option value="">No community</option>
                    {communities.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.district_code} · {c.code} — {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-row">
                  <label htmlFor="group-evidence">Supporting evidence reference (optional)</label>
                  <input id="group-evidence" name="evidenceReference" minLength={3} maxLength={200} />
                </div>
                <div className="form-row">
                  <label htmlFor="group-evidence-note">Evidence note (optional)</label>
                  <textarea id="group-evidence-note" name="evidenceNote" maxLength={1000} rows={3} />
                </div>
                <p className="muted">
                  Classification is descriptive. Legal standing of the group: LEGAL VALIDATION
                  REQUIRED.
                </p>
                <button type="submit" className="button">
                  Register group
                </button>
              </form>
            </Panel>
          ) : null}
        </div>
      </div>
    </>
  );
}
