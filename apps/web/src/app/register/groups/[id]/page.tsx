import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  firstParam,
  formatDateTime,
} from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { P } from '@/lib/auth/permissions';
import { isUuid } from '@/lib/officer/actions';
import {
  CONSENT_RESPONSES,
  MEMBER_CATEGORIES,
  REPRESENTATIVE_CATEGORIES,
  shareText,
  type GroupDetail,
  type Party,
  type PersonSearch,
} from '@/lib/register/types';

export const dynamic = 'force-dynamic';

const PERSON_QUERY = /^[A-Za-z0-9 .'-]{2,64}$/;

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function PartyTable({
  rows,
  kind,
  action,
  canManage,
}: {
  readonly rows: readonly Party[];
  readonly kind: 'member' | 'representative';
  readonly action: string;
  readonly canManage: boolean;
}) {
  if (rows.length === 0) {
    return <EmptyState>No {kind}s recorded yet.</EmptyState>;
  }
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Person</th>
            <th scope="col">Category</th>
            <th scope="col">Status</th>
            <th scope="col">From</th>
            <th scope="col">To</th>
            <th scope="col">Evidence</th>
            <th scope="col">{canManage ? 'End' : 'End reason'}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.displayName}</td>
              <td>{r.category}</td>
              <td>
                <StatusBadge status={r.status} />
              </td>
              <td className="numeric">{r.startDate}</td>
              <td className="numeric">{r.endDate ?? '—'}</td>
              <td>{r.evidenceReference ?? '—'}</td>
              <td>
                {r.status === 'ACTIVE' && canManage ? (
                  <form className="inline-form" method="post" action={action}>
                    <input type="hidden" name="action" value={kind === 'member' ? 'END_MEMBER' : 'END_REPRESENTATIVE'} />
                    <input type="hidden" name="partyId" value={r.id} />
                    <label className="visually-hidden" htmlFor={`end-date-${r.id}`}>
                      End date for {r.displayName}
                    </label>
                    <input id={`end-date-${r.id}`} name="endDate" type="date" required max={today()} defaultValue={today()} />
                    <label className="visually-hidden" htmlFor={`end-reason-${r.id}`}>
                      Reason for ending {r.displayName}
                    </label>
                    <input id={`end-reason-${r.id}`} name="reason" required minLength={3} maxLength={500} placeholder="Reason" />
                    <button type="submit" className="button button--secondary">
                      End
                    </button>
                  </form>
                ) : (
                  <span className="muted">{r.endReason ?? '—'}</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/**
 * One landholding group (PR2-M2): members, representatives, consent evidence, rights
 * held on parcels inside the caller's jurisdiction, and the group history. Ended rows
 * stay visible: membership and representation are historised, never overwritten.
 */
export default async function RegisterGroupPage({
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
  const session = await requirePage('registerGroups', `/register/groups/${id}`);
  const query = await searchParams;
  const canManage = session.capabilities.includes(P.groupManage);
  const personQuery = firstParam(query, 'person');
  const [result, persons] = await Promise.all([
    authenticatedFetch<GroupDetail>(`/api/v1/landholding-groups/${id}`),
    canManage && personQuery !== null && PERSON_QUERY.test(personQuery)
      ? authenticatedFetch<PersonSearch>(
          `/api/v1/land-register/persons?q=${encodeURIComponent(personQuery)}`,
        )
      : Promise.resolve(null),
  ]);

  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[
            { label: 'Groups and rights' },
            { label: 'Landholding groups', href: '/register/groups' },
            { label: 'Group' },
          ]}
          title="Landholding group"
        />
        <OutcomeNotice params={query} />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const g = result.data;
  const action = `/register/groups/${g.id}/actions`;
  const manage = canManage && g.status === 'ACTIVE';
  const found = persons !== null && persons.ok && persons.data !== null ? persons.data.items : [];
  const activeMembers = g.members.filter((m) => m.status === 'ACTIVE');
  const activeReps = g.representatives.filter((r) => r.status === 'ACTIVE');
  const primary = activeReps.find((r) => r.category === 'PRIMARY') ?? null;

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Groups and rights' },
          { label: 'Landholding groups', href: '/register/groups' },
          { label: g.groupRef },
        ]}
        eyebrow="Landholding group (synthetic)"
        title={g.name}
        badge={<StatusBadge status={g.status} />}
        meta={[
          g.groupRef,
          g.classificationCode,
          `${g.districtCode}${g.communityCode !== null ? ` · ${g.communityCode}` : ''}`,
          `${activeMembers.length} active member${activeMembers.length === 1 ? '' : 's'}`,
        ]}
      />
      <OutcomeNotice params={query} />
      <p className="notice">{g.notice}</p>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Group" headingId="group-heading">
            <dl className="kv">
              <KeyValue label="Reference">
                <code>{g.groupRef}</code>
              </KeyValue>
              <KeyValue label="Classification">{g.classificationCode}</KeyValue>
              <KeyValue label="Jurisdiction">
                {g.districtCode}
                {g.communityCode !== null ? ` · ${g.communityCode}` : ''}
              </KeyValue>
              <KeyValue label="Registered">
                {formatDateTime(g.createdAt)} by {g.createdBy}
              </KeyValue>
              <KeyValue label="Supporting evidence" wide>
                {g.evidenceReference ?? '—'}
                {g.evidenceNote !== null ? ` — ${g.evidenceNote}` : ''}
              </KeyValue>
            </dl>
          </Panel>

          <Panel
            title="Members"
            headingId="members-heading"
            description="Historised: an ended membership stays here with its end date and reason."
            flush
          >
            <PartyTable rows={g.members} kind="member" action={action} canManage={manage} />
          </Panel>

          <Panel
            title="Representatives"
            headingId="representatives-heading"
            description="One active PRIMARY representative at a time (a data rule). Replacing ends the previous representative, which stays in history. Representative authority: LEGAL VALIDATION REQUIRED."
            flush
          >
            <PartyTable rows={g.representatives} kind="representative" action={action} canManage={manage} />
          </Panel>

          <Panel title="Consent and acknowledgment evidence" headingId="consent-heading" footer={g.consentNotice} flush>
            {g.consents.length === 0 ? (
              <EmptyState>No consent or acknowledgment evidence recorded.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Respondent</th>
                      <th scope="col">Response</th>
                      <th scope="col">Subject</th>
                      <th scope="col">On</th>
                      <th scope="col">Evidence</th>
                      <th scope="col">Recorded</th>
                    </tr>
                  </thead>
                  <tbody>
                    {g.consents.map((c) => (
                      <tr key={c.id}>
                        <td>
                          {c.respondentName} <span className="muted">({c.respondentKind.toLowerCase()})</span>
                        </td>
                        <td>{c.response}</td>
                        <td>{c.rightRef ?? c.parcelRef ?? c.subjectReference ?? c.subjectKind}</td>
                        <td className="numeric">{c.respondedOn}</td>
                        <td>{c.evidenceReference ?? '—'}</td>
                        <td className="numeric">{formatDateTime(c.recordedAt)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Rights held by the group" headingId="held-heading" flush>
            {g.heldRights === null ? (
              <EmptyState>Your permissions do not include reading the rights register.</EmptyState>
            ) : g.heldRights.length === 0 ? (
              <EmptyState>No rights held on parcels in your jurisdiction.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Right</th>
                      <th scope="col">Type</th>
                      <th scope="col">Parcel</th>
                      <th scope="col">Share</th>
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {g.heldRights.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <code>{r.rightRef}</code>
                        </td>
                        <td>{r.rightTypeLabel}</td>
                        <td>
                          <Link href={`/register/parcels/${r.parcelId}` as Route}>{r.parcelRef}</Link>
                        </td>
                        <td>{shareText(r)}</td>
                        <td>
                          <StatusBadge status={r.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Group history" headingId="history-heading" flush>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">When</th>
                    <th scope="col">Event</th>
                    <th scope="col">Subject</th>
                    <th scope="col">Effective</th>
                    <th scope="col">By</th>
                    <th scope="col">Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {g.history.map((h, i) => (
                    <tr key={`${h.at}-${i}`}>
                      <td className="numeric">{formatDateTime(h.at)}</td>
                      <td>{h.kind.replaceAll('_', ' ').toLowerCase()}</td>
                      <td>{h.subject}</td>
                      <td className="numeric">{h.effectiveOn ?? '—'}</td>
                      <td>{h.actor}</td>
                      <td>{h.reason ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>

        <div className="detail-grid__aside">
          {manage ? (
            <Panel title="Manage the group" headingId="manage-heading" flush>
              <div className="action-list">
                <form className="action" method="get" action={`/register/groups/${g.id}`}>
                  <h3>Find a person</h3>
                  <p className="muted">
                    Synthetic persons linked to a parcel, application or group in your
                    jurisdiction.
                  </p>
                  <div className="form-row">
                    <label htmlFor="person-q">Name contains</label>
                    <input
                      id="person-q"
                      name="person"
                      required
                      minLength={2}
                      maxLength={64}
                      pattern="[A-Za-z0-9 .'\-]{2,64}"
                      defaultValue={personQuery ?? ''}
                    />
                  </div>
                  <button type="submit" className="button button--secondary">
                    Search
                  </button>
                </form>
                {personQuery !== null && found.length === 0 ? (
                  <p className="muted">No person found for that search.</p>
                ) : null}
                {found.length > 0 ? (
                  <>
                    <form className="action" method="post" action={action}>
                      <h3>Add a member</h3>
                      <input type="hidden" name="action" value="ADD_MEMBER" />
                      <div className="form-row">
                        <label htmlFor="member-person">Person</label>
                        <select id="member-person" name="personId" required defaultValue="">
                          <option value="" disabled>
                            Choose a person
                          </option>
                          {found.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.displayName}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="form-row">
                        <label htmlFor="member-category">Category (descriptive)</label>
                        <select id="member-category" name="category" defaultValue="MEMBER">
                          {MEMBER_CATEGORIES.map((c) => (
                            <option key={c} value={c}>
                              {c}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="form-row">
                        <label htmlFor="member-start">Start date</label>
                        <input id="member-start" name="startDate" type="date" required max={today()} defaultValue={today()} />
                      </div>
                      <div className="form-row">
                        <label htmlFor="member-evidence">Evidence reference (optional)</label>
                        <input id="member-evidence" name="evidenceReference" minLength={3} maxLength={200} />
                      </div>
                      <button type="submit" className="button">
                        Add member
                      </button>
                    </form>
                    <form className="action" method="post" action={action}>
                      <h3>{primary !== null ? 'Replace or add a representative' : 'Appoint a representative'}</h3>
                      <input type="hidden" name="action" value="APPOINT_REPRESENTATIVE" />
                      <div className="form-row">
                        <label htmlFor="rep-person">Person</label>
                        <select id="rep-person" name="personId" required defaultValue="">
                          <option value="" disabled>
                            Choose a person
                          </option>
                          {found.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.displayName}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="form-row">
                        <label htmlFor="rep-category">Category</label>
                        <select id="rep-category" name="category" defaultValue="PRIMARY">
                          {REPRESENTATIVE_CATEGORIES.map((c) => (
                            <option key={c} value={c}>
                              {c}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="form-row">
                        <label htmlFor="rep-start">Start date</label>
                        <input id="rep-start" name="startDate" type="date" required max={today()} defaultValue={today()} />
                      </div>
                      {primary !== null ? (
                        <>
                          <div className="form-row">
                            <label htmlFor="rep-replaces">Replace the current PRIMARY representative</label>
                            <select id="rep-replaces" name="replacesRepresentativeId" defaultValue={primary.id}>
                              <option value="">Do not replace (ALTERNATE only)</option>
                              <option value={primary.id}>Replace {primary.displayName}</option>
                            </select>
                          </div>
                          <div className="form-row">
                            <label htmlFor="rep-replace-reason">Reason for the replacement</label>
                            <input id="rep-replace-reason" name="replacementReason" minLength={3} maxLength={500} />
                          </div>
                        </>
                      ) : null}
                      <div className="form-row">
                        <label htmlFor="rep-evidence">Evidence reference (optional)</label>
                        <input id="rep-evidence" name="evidenceReference" minLength={3} maxLength={200} />
                      </div>
                      <button type="submit" className="button">
                        Save representative
                      </button>
                    </form>
                  </>
                ) : null}
                {activeMembers.length + activeReps.length > 0 ? (
                  <form className="action" method="post" action={action}>
                    <h3>Record consent / acknowledgment evidence</h3>
                    <p className="muted">{g.consentNotice}</p>
                    <input type="hidden" name="action" value="RECORD_CONSENT" />
                    <div className="form-row">
                      <label htmlFor="consent-respondent">Respondent</label>
                      <select id="consent-respondent" name="respondent" required defaultValue="">
                        <option value="" disabled>
                          Choose a member or representative
                        </option>
                        {activeMembers.map((m) => (
                          <option key={m.id} value={`MEMBER:${m.id}`}>
                            {m.displayName} (member)
                          </option>
                        ))}
                        {activeReps.map((r) => (
                          <option key={r.id} value={`REPRESENTATIVE:${r.id}`}>
                            {r.displayName} (representative)
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="consent-response">Response</label>
                      <select id="consent-response" name="response" required defaultValue="ACKNOWLEDGED">
                        {CONSENT_RESPONSES.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="consent-reference">Case or transaction reference (optional)</label>
                      <input id="consent-reference" name="subjectReference" minLength={3} maxLength={120} />
                    </div>
                    <div className="form-row">
                      <label htmlFor="consent-on">Responded on</label>
                      <input id="consent-on" name="respondedOn" type="date" required max={today()} defaultValue={today()} />
                    </div>
                    <div className="form-row">
                      <label htmlFor="consent-evidence">Evidence reference (optional)</label>
                      <input id="consent-evidence" name="evidenceReference" minLength={3} maxLength={200} />
                    </div>
                    <button type="submit" className="button">
                      Record evidence
                    </button>
                  </form>
                ) : null}
              </div>
            </Panel>
          ) : (
            <Panel title="Actions" headingId="actions-heading">
              <EmptyState>
                {g.status !== 'ACTIVE'
                  ? 'This group is not active.'
                  : 'Your permissions allow viewing this group only.'}
              </EmptyState>
            </Panel>
          )}
          <p className="muted">
            Every change is recorded in the audit trail with your account and jurisdiction.
          </p>
        </div>
      </div>
    </>
  );
}
