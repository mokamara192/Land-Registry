import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, StatusBadge, firstParam, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { Panel } from '@/components/workspace/Panel';
import { MEMBERSHIP_ROLES, type Directory } from '@/lib/access/types';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { roleLabel } from '@/lib/auth/roles';

export const dynamic = 'force-dynamic';

const PAGE_SIZE = 25;

/**
 * Users and memberships directory (PR2-M1, closes PR1 S-12).
 *
 * The API decides who appears: a national administrator sees every registry
 * account; a district administrator sees only accounts with an active membership
 * in an organization of their own district. This page only builds a query string
 * from validated inputs.
 */
export default async function AccessUsersPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const session = await requirePage('accessUsers', '/access/users');
  const params = await searchParams;

  const q = firstParam(params, 'q');
  const status = firstParam(params, 'status');
  const role = firstParam(params, 'role');
  const pageRaw = Number.parseInt(firstParam(params, 'page') ?? '1', 10);
  const page = Number.isInteger(pageRaw) && pageRaw >= 1 && pageRaw <= 10_000 ? pageRaw : 1;

  const query = new URLSearchParams({ page: String(page), pageSize: String(PAGE_SIZE) });
  if (q !== null && /^[A-Za-z0-9 ._@-]{1,64}$/.test(q)) {
    query.set('q', q);
  }
  if (status === 'ACTIVE' || status === 'DISABLED') {
    query.set('status', status);
  }
  if (role !== null && (MEMBERSHIP_ROLES as readonly string[]).includes(role)) {
    query.set('role', role);
  }

  const result = await authenticatedFetch<Directory>(`/api/v1/admin/users?${query}`);
  const pageLink = (target: number) => {
    const next = new URLSearchParams(query);
    next.delete('pageSize');
    next.set('page', String(target));
    return `/access/users?${next}` as Route;
  };
  const national = session.memberships.some((m) => m.scopes.includes('NATIONAL'));

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Access administration' }, { label: 'Users and memberships' }]}
        eyebrow="Access administration"
        title="Users and memberships"
        intro={
          national
            ? 'Every registry account. Open an account to manage its status, realm roles, memberships, jurisdiction scopes and permission grants.'
            : 'Accounts with an active membership in your district. You can manage surveyor and land officer memberships of your own district office.'
        }
        actions={
          session.capabilities.includes('organization:view') ? (
            <Link className="button button--secondary" href="/access/organizations">
              Organizations
            </Link>
          ) : undefined
        }
      />

      <form
        className="toolbar filter-bar"
        method="get"
        action="/access/users"
        aria-label="Filter the directory"
      >
        <div className="form-row">
          <label htmlFor="q">Username or name contains</label>
          <input
            id="q"
            name="q"
            maxLength={64}
            pattern="[A-Za-z0-9 ._@\-]{1,64}"
            defaultValue={query.get('q') ?? ''}
          />
        </div>
        <div className="form-row">
          <label htmlFor="status">Account status</label>
          <select id="status" name="status" defaultValue={query.get('status') ?? ''}>
            <option value="">Any status</option>
            <option value="ACTIVE">Active</option>
            <option value="DISABLED">Disabled</option>
          </select>
        </div>
        <div className="form-row">
          <label htmlFor="role">Membership role</label>
          <select id="role" name="role" defaultValue={query.get('role') ?? ''}>
            <option value="">Any role</option>
            {MEMBERSHIP_ROLES.map((r) => (
              <option key={r} value={r}>
                {roleLabel(r)}
              </option>
            ))}
          </select>
        </div>
        <div className="form-row filter-bar__submit">
          <button className="button" type="submit">
            Apply filters
          </button>
          <Link className="button button--secondary" href="/access/users">
            Reset
          </Link>
        </div>
      </form>

      {!result.ok || result.data === null ? (
        <ApiRefusal status={result.status} message={result.error} />
      ) : (
        <Panel
          title="Accounts"
          headingId="accounts-heading"
          description="Registry accounts are created when a user first signs in, or by the identity seed. Keycloak remains the authority for credentials."
          flush
          footer={result.data.notice}
        >
          <div className="table-wrap">
            <table className="table">
              <caption>
                {result.data.total} account{result.data.total === 1 ? '' : 's'} · page{' '}
                {result.data.page}
              </caption>
              <thead>
                <tr>
                  <th scope="col">Username</th>
                  <th scope="col">Name</th>
                  <th scope="col">Status</th>
                  <th scope="col">Active memberships</th>
                  <th scope="col">Organizations</th>
                  <th scope="col">Last seen</th>
                </tr>
              </thead>
              <tbody>
                {result.data.items.length === 0 ? (
                  <tr>
                    <td colSpan={6}>No accounts match these filters.</td>
                  </tr>
                ) : (
                  result.data.items.map((item) => (
                    <tr key={item.id}>
                      <td>
                        <Link className="table__primary" href={`/access/users/${item.id}` as Route}>
                          {item.username}
                        </Link>
                      </td>
                      <td>{item.displayName ?? '—'}</td>
                      <td>
                        <StatusBadge status={item.accountStatus} />
                      </td>
                      <td>
                        {item.membershipRoles.length === 0 ? (
                          <span className="muted">None</span>
                        ) : (
                          item.membershipRoles.map((r) => roleLabel(r)).join(', ')
                        )}
                      </td>
                      <td className="nowrap">
                        {item.organizations.length === 0 ? '—' : item.organizations.join(', ')}
                      </td>
                      <td className="numeric">{formatDateTime(item.lastSeenAt)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
          <nav className="pagination" aria-label="Directory pages">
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
