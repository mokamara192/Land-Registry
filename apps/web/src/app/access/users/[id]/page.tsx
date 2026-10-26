import { notFound } from 'next/navigation';

import { PlaceSelect, ReasonField } from '@/components/access/PlaceSelect';
import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  formatDateTime,
} from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import {
  MEMBERSHIP_ROLES,
  ROLE_NAMES,
  type AccountDetail,
  type Membership,
  type OrganizationList,
  type ReferenceGeography,
} from '@/lib/access/types';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { roleLabel } from '@/lib/auth/roles';
import { isUuid } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

function scopeLabel(s: Membership['scopes'][number]): string {
  if (s.level === 'NATIONAL') {
    return 'National';
  }
  if (s.level === 'DISTRICT') {
    return `District ${s.districtCode ?? '?'}`;
  }
  if (s.level === 'ADMIN_AREA') {
    return `Area ${s.administrativeAreaCode ?? '?'} (${s.districtCode ?? '?'})`;
  }
  return `Community ${s.communityCode ?? '?'} (${s.districtCode ?? '?'})`;
}

/**
 * One registry account with its realm roles, memberships, jurisdiction scopes and
 * permission grants (PR2-M1).
 *
 * Which forms appear follows the API's `allowedActions` hint for this caller and
 * account (empty for your own account: no self-administration). The hint grants
 * nothing; every POST is re-authorised by the API, which also writes the audit row.
 */
export default async function AccessUserPage({
  params,
  searchParams,
}: {
  readonly params: Promise<{ id: string }>;
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { id } = await params;
  if (!isUuid(id)) {
    notFound();
  }
  const session = await requirePage('accessUsers', `/access/users/${id}`);
  const query = await searchParams;
  const [result, organizations, geography] = await Promise.all([
    authenticatedFetch<AccountDetail>(`/api/v1/admin/users/${id}`),
    authenticatedFetch<OrganizationList>('/api/v1/admin/organizations'),
    authenticatedFetch<ReferenceGeography>('/api/v1/admin/reference/geography'),
  ]);

  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[
            { label: 'Access administration' },
            { label: 'Users and memberships', href: '/access/users' },
            { label: 'Account' },
          ]}
          title="Account"
        />
        <OutcomeNotice params={query} />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }

  const a = result.data;
  const allowed = new Set(a.allowedActions);
  const action = `/access/users/${a.id}/actions`;
  const callerNational = session.memberships.some((m) => m.scopes.includes('NATIONAL'));
  const callerDistricts = [
    ...new Set(
      session.memberships.flatMap((m) =>
        m.scopes.filter((s) => s.startsWith('DISTRICT:')).map((s) => s.slice('DISTRICT:'.length)),
      ),
    ),
  ];
  const geo = geography.ok ? geography.data : null;
  const orgs = (organizations.ok && organizations.data !== null ? organizations.data.items : [])
    .filter((o) => o.isActive)
    .filter((o) => callerNational || (o.districtCode !== null && callerDistricts.includes(o.districtCode)));
  const membershipRoles = callerNational ? MEMBERSHIP_ROLES : (['surveyor', 'land_officer'] as const);
  const isSelf = a.keycloakSubject === session.subject;
  const active = a.memberships.filter((m) => m.status === 'ACTIVE');
  const ended = a.memberships.filter((m) => m.status !== 'ACTIVE');

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Access administration' },
          { label: 'Users and memberships', href: '/access/users' },
          { label: a.username },
        ]}
        eyebrow="Registry account"
        title={a.username}
        badge={<StatusBadge status={a.accountStatus} />}
        meta={[
          a.displayName ?? 'No display name',
          `${active.length} active membership${active.length === 1 ? '' : 's'}`,
          `Version ${a.version}`,
        ]}
        intro="Synthetic prototype account. Credentials stay in Keycloak; the registry records its status, memberships, jurisdiction and grants."
      />
      <OutcomeNotice params={query} />
      <p className="notice">{a.notice}</p>
      {isSelf ? (
        <p className="notice" role="note">
          <strong>This is your own account.</strong> Separation of duties: you cannot change your
          own status, roles, memberships, scopes or grants. Another administrator must do it.
        </p>
      ) : null}

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Account" headingId="account-heading">
            <dl className="kv">
              <KeyValue label="Registry status">
                <StatusBadge status={a.accountStatus} />
              </KeyValue>
              <KeyValue label="Keycloak">
                {!a.keycloakAvailable
                  ? 'Not reachable from the API'
                  : a.keycloakEnabled === null
                    ? 'No such Keycloak user'
                    : a.keycloakEnabled
                      ? 'Enabled'
                      : 'Disabled'}
              </KeyValue>
              <KeyValue label="Realm roles">
                {a.realmRoles.length === 0 ? '—' : a.realmRoles.map((r) => roleLabel(r)).join(', ')}
              </KeyValue>
              <KeyValue label="Status changed">{formatDateTime(a.statusChangedAt)}</KeyValue>
              <KeyValue label="Status reason" wide>
                {a.statusReason ?? '—'}
              </KeyValue>
              <KeyValue label="First seen">{formatDateTime(a.firstSeenAt)}</KeyValue>
              <KeyValue label="Last seen">{formatDateTime(a.lastSeenAt)}</KeyValue>
              <KeyValue label="Keycloak subject" wide>
                <code className="hash">{a.keycloakSubject}</code>
              </KeyValue>
            </dl>
          </Panel>

          {active.length === 0 ? (
            <Panel title="Memberships" headingId="memberships-heading">
              <EmptyState>
                No active membership. A staff role grants nothing until a membership with a
                jurisdiction is added.
              </EmptyState>
            </Panel>
          ) : (
            active.map((m) => {
              const officeDistrict = m.organizationType === 'DISTRICT_LAND_OFFICE' ? m.districtCode : null;
              const activeGrants = m.grants.filter((g) => g.status === 'ACTIVE');
              const grantable = m.grantablePermissions.filter(
                (p) => !activeGrants.some((g) => g.permission === p),
              );
              return (
                <Panel
                  key={m.id}
                  title={`${roleLabel(m.role)} · ${m.organizationCode}`}
                  headingId={`membership-${m.id}`}
                  description={`${m.organizationName}. Added ${formatDateTime(m.createdAt)} by ${m.createdBySubject}. Reason: ${m.reason}`}
                >
                  <h3 className="subheading">Jurisdiction scopes</h3>
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr>
                          <th scope="col">Scope</th>
                          <th scope="col">Status</th>
                          <th scope="col">Added</th>
                          <th scope="col">Revoke</th>
                        </tr>
                      </thead>
                      <tbody>
                        {m.scopes.map((s) => (
                          <tr key={s.id}>
                            <td className="nowrap">{scopeLabel(s)}</td>
                            <td>
                              <StatusBadge status={s.status} />
                            </td>
                            <td className="numeric">{formatDateTime(s.createdAt)}</td>
                            <td>
                              {s.status === 'ACTIVE' && allowed.has('REVOKE_SCOPE') ? (
                                <form className="inline-form" method="post" action={action}>
                                  <input type="hidden" name="action" value="REVOKE_SCOPE" />
                                  <input type="hidden" name="scopeId" value={s.id} />
                                  <label className="visually-hidden" htmlFor={`rs-${s.id}`}>
                                    Reason for revoking {scopeLabel(s)}
                                  </label>
                                  <input
                                    id={`rs-${s.id}`}
                                    name="reason"
                                    required
                                    minLength={3}
                                    maxLength={500}
                                    placeholder="Reason"
                                  />
                                  <button type="submit" className="button button--secondary">
                                    Revoke
                                  </button>
                                </form>
                              ) : (
                                <span className="muted">{s.revokeReason ?? '—'}</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <h3 className="subheading">Permissions</h3>
                  <p className="muted">Baseline of the role, applied inside the scopes above:</p>
                  <ul className="chip-list">
                    {m.baselinePermissions.map((p) => (
                      <li key={p}>
                        <code>{p}</code>
                      </li>
                    ))}
                  </ul>
                  {m.grants.length === 0 ? (
                    <p className="muted">No additional grants.</p>
                  ) : (
                    <div className="table-wrap">
                      <table className="table">
                        <caption>Additional grants</caption>
                        <thead>
                          <tr>
                            <th scope="col">Permission</th>
                            <th scope="col">Status</th>
                            <th scope="col">Granted</th>
                            <th scope="col">Revoke</th>
                          </tr>
                        </thead>
                        <tbody>
                          {m.grants.map((g) => (
                            <tr key={g.id}>
                              <td>
                                <code>{g.permission}</code>
                                {!g.effective && g.status === 'ACTIVE' ? (
                                  <span className="muted"> (outside the role ceiling: inert)</span>
                                ) : null}
                              </td>
                              <td>
                                <StatusBadge status={g.status} />
                              </td>
                              <td className="numeric">{formatDateTime(g.grantedAt)}</td>
                              <td>
                                {g.status === 'ACTIVE' && allowed.has('REVOKE_GRANT') ? (
                                  <form className="inline-form" method="post" action={action}>
                                    <input type="hidden" name="action" value="REVOKE_GRANT" />
                                    <input type="hidden" name="grantId" value={g.id} />
                                    <label className="visually-hidden" htmlFor={`rg-${g.id}`}>
                                      Reason for revoking {g.permission}
                                    </label>
                                    <input
                                      id={`rg-${g.id}`}
                                      name="reason"
                                      required
                                      minLength={3}
                                      maxLength={500}
                                      placeholder="Reason"
                                    />
                                    <button type="submit" className="button button--secondary">
                                      Revoke
                                    </button>
                                  </form>
                                ) : (
                                  <span className="muted">{g.revokeReason ?? '—'}</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}

                  <div className="action-grid action-grid--membership">
                    {allowed.has('ADD_SCOPE') && geo !== null ? (
                      <form className="action" method="post" action={action}>
                        <h3>Add a jurisdiction scope</h3>
                        <input type="hidden" name="action" value="ADD_SCOPE" />
                        <input type="hidden" name="membershipId" value={m.id} />
                        <div className="form-row">
                          <label htmlFor={`place-${m.id}`}>Jurisdiction</label>
                          <PlaceSelect
                            id={`place-${m.id}`}
                            geography={geo}
                            districtCodes={
                              officeDistrict !== null
                                ? [officeDistrict]
                                : callerNational
                                  ? null
                                  : callerDistricts
                            }
                            allowNational={m.organizationType === 'NATIONAL_REGISTRY'}
                          />
                        </div>
                        <ReasonField id={`scope-reason-${m.id}`} />
                        <button type="submit" className="button">
                          Add scope
                        </button>
                      </form>
                    ) : null}
                    {allowed.has('GRANT_PERMISSION') && grantable.length > 0 ? (
                      <form className="action" method="post" action={action}>
                        <h3>Grant a permission</h3>
                        <input type="hidden" name="action" value="GRANT" />
                        <input type="hidden" name="membershipId" value={m.id} />
                        <div className="form-row">
                          <label htmlFor={`perm-${m.id}`}>Permission (within the role ceiling)</label>
                          <select id={`perm-${m.id}`} name="permission" required defaultValue="">
                            <option value="" disabled>
                              Choose a permission
                            </option>
                            {grantable.map((p) => (
                              <option key={p} value={p}>
                                {p}
                              </option>
                            ))}
                          </select>
                        </div>
                        <ReasonField id={`grant-reason-${m.id}`} />
                        <button type="submit" className="button">
                          Grant permission
                        </button>
                      </form>
                    ) : null}
                    {allowed.has('END_MEMBERSHIP') ? (
                      <form className="action action--danger" method="post" action={action}>
                        <h3>End this membership</h3>
                        <p className="muted">
                          Its scopes and grants are revoked with it. The history is kept.
                        </p>
                        <input type="hidden" name="action" value="END_MEMBERSHIP" />
                        <input type="hidden" name="membershipId" value={m.id} />
                        <ReasonField id={`end-reason-${m.id}`} />
                        <button type="submit" className="button button--danger">
                          End membership
                        </button>
                      </form>
                    ) : null}
                  </div>
                </Panel>
              );
            })
          )}

          {ended.length > 0 ? (
            <Panel title="Ended memberships" headingId="ended-heading" flush>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Role</th>
                      <th scope="col">Organization</th>
                      <th scope="col">Ended</th>
                      <th scope="col">Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ended.map((m) => (
                      <tr key={m.id}>
                        <td>{roleLabel(m.role)}</td>
                        <td>{m.organizationCode}</td>
                        <td className="numeric">{formatDateTime(m.endedAt)}</td>
                        <td>{m.endReason ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ) : null}
        </div>

        <div className="detail-grid__aside">
          <Panel title="Actions" headingId="actions-heading" flush>
            {allowed.size === 0 ? (
              <EmptyState>
                {isSelf
                  ? 'No action: you cannot administer your own account.'
                  : 'Your permissions allow viewing this account only.'}
              </EmptyState>
            ) : (
              <div className="action-list">
                {allowed.has('DISABLE_ACCOUNT') || allowed.has('ENABLE_ACCOUNT') ? (
                  <form
                    className={allowed.has('DISABLE_ACCOUNT') ? 'action action--danger' : 'action'}
                    method="post"
                    action={action}
                  >
                    <h3>{allowed.has('DISABLE_ACCOUNT') ? 'Disable account' : 'Enable account'}</h3>
                    <p className="muted">
                      {allowed.has('DISABLE_ACCOUNT')
                        ? 'Disables the user in Keycloak and the registry and ends their sessions. Every permission stops at once.'
                        : 'Enables the user in Keycloak and the registry. Memberships, scopes and grants apply again.'}
                    </p>
                    <input type="hidden" name="action" value="SET_STATUS" />
                    <input
                      type="hidden"
                      name="status"
                      value={allowed.has('DISABLE_ACCOUNT') ? 'DISABLED' : 'ACTIVE'}
                    />
                    <input type="hidden" name="expectedVersion" value={a.version} />
                    <ReasonField id="status-reason" />
                    <button
                      type="submit"
                      className={allowed.has('DISABLE_ACCOUNT') ? 'button button--danger' : 'button'}
                    >
                      {allowed.has('DISABLE_ACCOUNT') ? 'Disable account' : 'Enable account'}
                    </button>
                  </form>
                ) : null}
                {allowed.has('ASSIGN_ROLE') ? (
                  <form className="action" method="post" action={action}>
                    <h3>Realm role</h3>
                    <p className="muted">
                      Assigns or removes one of the six roles in Keycloak. Removing a role also ends
                      the memberships held for it.
                    </p>
                    <input type="hidden" name="action" value="ROLE" />
                    <div className="form-row">
                      <label htmlFor="role-name">Role</label>
                      <select id="role-name" name="role" required defaultValue="">
                        <option value="" disabled>
                          Choose a role
                        </option>
                        {ROLE_NAMES.map((r) => (
                          <option key={r} value={r}>
                            {roleLabel(r)}
                            {a.realmRoles.includes(r) ? ' (held)' : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="role-operation">Change</label>
                      <select id="role-operation" name="operation" required defaultValue="ASSIGN">
                        <option value="ASSIGN">Assign</option>
                        <option value="REMOVE">Remove</option>
                      </select>
                    </div>
                    <ReasonField id="role-reason" />
                    <button type="submit" className="button">
                      Apply role change
                    </button>
                  </form>
                ) : null}
                {allowed.has('ADD_MEMBERSHIP') && geo !== null && orgs.length > 0 ? (
                  <form className="action" method="post" action={action}>
                    <h3>Add a membership</h3>
                    <p className="muted">
                      The user must already hold the realm role. A district office can only hold
                      jurisdiction inside its own district.
                    </p>
                    <input type="hidden" name="action" value="ADD_MEMBERSHIP" />
                    <div className="form-row">
                      <label htmlFor="membership-org">Organization</label>
                      <select id="membership-org" name="organizationId" required defaultValue="">
                        <option value="" disabled>
                          Choose an organization
                        </option>
                        {orgs.map((o) => (
                          <option key={o.id} value={o.id}>
                            {o.code} — {o.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="membership-role">Role in the organization</label>
                      <select id="membership-role" name="role" required defaultValue="">
                        <option value="" disabled>
                          Choose a role
                        </option>
                        {membershipRoles.map((r) => (
                          <option key={r} value={r}>
                            {roleLabel(r)}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="membership-place">First jurisdiction scope</label>
                      <PlaceSelect
                        id="membership-place"
                        geography={geo}
                        districtCodes={callerNational ? null : callerDistricts}
                        allowNational={callerNational}
                      />
                    </div>
                    <ReasonField id="membership-reason" />
                    <button type="submit" className="button">
                      Add membership
                    </button>
                  </form>
                ) : null}
              </div>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
