import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { ReasonField } from '@/components/access/PlaceSelect';
import { ApiRefusal, OutcomeNotice, StatusBadge, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { P, mayOpen } from '@/lib/auth/permissions';
import { isUuid } from '@/lib/officer/actions';
import {
  RESTRICTION_BASES,
  shareText,
  type GroupList,
  type LandRight,
  type ParcelRights,
  type RegisterReference,
  type RightEvent,
} from '@/lib/register/types';

export const dynamic = 'force-dynamic';

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function RightsTable({
  rows,
  events,
  action,
  closeAction,
  closeLabel,
  canClose,
}: {
  readonly rows: readonly LandRight[];
  readonly events: readonly RightEvent[];
  readonly action: string;
  readonly closeAction: 'END_RIGHT' | 'RELEASE_RESTRICTION';
  readonly closeLabel: string;
  readonly canClose: boolean;
}) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">Right</th>
            <th scope="col">Type</th>
            <th scope="col">Holder</th>
            <th scope="col">Share</th>
            <th scope="col">Status</th>
            <th scope="col">From / to</th>
            <th scope="col">Source</th>
            <th scope="col">History</th>
            <th scope="col">{closeLabel}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const own = events.filter((e) => e.landRightId === r.id);
            const linked = r.pr1OwnershipInterestId !== null;
            return (
              <tr key={r.id}>
                <td>
                  <code>{r.rightRef}</code>
                </td>
                <td>
                  {r.rightTypeLabel}
                  {r.restriction !== null ? (
                    <>
                      <br />
                      <span className="muted">
                        {r.restriction.basis} · {r.restriction.sourceAuthority} ·{' '}
                        {r.restriction.sourceReference}
                        {r.restriction.affectedRightRef !== null
                          ? ` · affects ${r.restriction.affectedRightRef}`
                          : ''}{' '}
                        · {r.restriction.enforcement.replaceAll('_', ' ').toLowerCase()}
                      </span>
                    </>
                  ) : null}
                </td>
                <td>
                  {r.holderName ?? <span className="muted">No holder</span>}
                  {r.holderType !== null ? (
                    <span className="muted"> ({r.holderType.toLowerCase().replaceAll('_', ' ')})</span>
                  ) : null}
                </td>
                <td>{shareText(r)}</td>
                <td>
                  <StatusBadge status={r.status} />
                </td>
                <td className="numeric">
                  {r.effectiveFrom} – {r.effectiveTo ?? 'current'}
                </td>
                <td>
                  {linked ? (
                    <span>PR1 ownership ({r.pr1InterestType})</span>
                  ) : (
                    (r.sourceInstrumentReference ?? '—')
                  )}
                </td>
                <td>
                  <ul className="plain-list">
                    {own.map((e) => (
                      <li key={e.id}>
                        {e.eventType} {e.effectiveOn}
                        <span className="muted"> · {e.origin.replaceAll('_', ' ').toLowerCase()}</span>
                      </li>
                    ))}
                  </ul>
                </td>
                <td>
                  {r.status === 'ACTIVE' && canClose && !linked ? (
                    <form className="inline-form" method="post" action={action}>
                      <input type="hidden" name="action" value={closeAction} />
                      <input type="hidden" name="rightId" value={r.id} />
                      <label className="visually-hidden" htmlFor={`close-date-${r.id}`}>
                        {closeLabel} date for {r.rightRef}
                      </label>
                      <input id={`close-date-${r.id}`} name="effectiveTo" type="date" required max={today()} defaultValue={today()} />
                      <label className="visually-hidden" htmlFor={`close-reason-${r.id}`}>
                        Reason for {r.rightRef}
                      </label>
                      <input id={`close-reason-${r.id}`} name="reason" required minLength={3} maxLength={500} placeholder="Reason" />
                      <button type="submit" className="button button--secondary">
                        {closeLabel}
                      </button>
                    </form>
                  ) : linked && r.status === 'ACTIVE' ? (
                    <span className="muted">Ends only through a PR1 transfer</span>
                  ) : (
                    <span className="muted">{r.endReason ?? '—'}</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/**
 * A parcel's rights register (PR2-M2): rights (PR1 OWNERSHIP mirrors and registered
 * rights), restrictions (RECORDED ONLY), the landholding classification and every
 * right's history. Which sections appear follows what the API returns for the caller.
 */
export default async function RegisterParcelPage({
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
  const session = await requirePage('registerParcelRights', `/register/parcels/${id}`);
  const query = await searchParams;
  const held = session.capabilities;
  const canRegister = held.includes(P.rightRegister);
  const canEnd = held.includes(P.rightEnd);
  const canRecordRestriction = held.includes(P.restrictionApply) || held.includes(P.restrictionManage);
  const canRelease = held.includes(P.restrictionManage);
  const [result, reference, groups] = await Promise.all([
    authenticatedFetch<ParcelRights>(`/api/v1/parcels/${id}/land-rights`),
    authenticatedFetch<RegisterReference>('/api/v1/land-register/reference'),
    canRegister && mayOpen(held, 'registerGroups')
      ? authenticatedFetch<GroupList>('/api/v1/landholding-groups?status=ACTIVE&page=1&pageSize=100')
      : Promise.resolve(null),
  ]);
  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[{ label: 'Groups and rights' }, { label: 'Rights register', href: '/register' }, { label: 'Parcel' }]}
          title="Parcel rights register"
        />
        <OutcomeNotice params={query} />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const d = result.data;
  const action = `/register/parcels/${d.parcelId}/actions`;
  const types = reference.ok && reference.data !== null ? reference.data.rightTypes : [];
  const registrable = types.filter((t) => t.registrable && !t.isRestriction);
  const restrictionTypes = types.filter((t) => t.registrable && t.isRestriction);
  const parcelClasses = (reference.ok && reference.data !== null ? reference.data.classifications : []).filter(
    (c) => c.appliesToParcels && c.isActive,
  );
  const activeGroups = groups !== null && groups.ok && groups.data !== null ? groups.data.items : [];
  const activeRights = (d.rights ?? []).filter((r) => r.status === 'ACTIVE');
  const currentClass = (d.classifications ?? []).find((c) => c.status === 'ACTIVE') ?? null;
  const registered = d.parcelStatus === 'REGISTERED';

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Groups and rights' },
          { label: 'Rights register', href: '/register' },
          { label: d.parcelRef },
        ]}
        eyebrow="Parcel rights register (prototype)"
        title={d.parcelRef}
        badge={<StatusBadge status={d.parcelStatus} />}
        meta={[
          d.districtCode ?? 'No district',
          `${activeRights.length} active right${activeRights.length === 1 ? '' : 's'}`,
          currentClass !== null ? `Classified ${currentClass.classificationCode}` : 'Not classified',
        ]}
        actions={
          mayOpen(held, 'officerParcel') ? (
            <Link className="button button--secondary" href={`/officer/parcels/${d.parcelId}` as Route}>
              PR1 parcel record
            </Link>
          ) : undefined
        }
      />
      <OutcomeNotice params={query} />
      <p className="notice">
        <strong>PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.</strong> {d.notice}
      </p>

      {d.rights !== null ? (
        <Panel
          title="Rights"
          headingId="rights-heading"
          description="OWNERSHIP rows mirror PR1 ownership interests and change only with them (registration, transfer). Other rights are recorded in the PR2 register. Priority between rights: LEGAL VALIDATION REQUIRED."
          flush
        >
          {d.rights.length === 0 ? (
            <EmptyState>No rights recorded on this parcel.</EmptyState>
          ) : (
            <RightsTable rows={d.rights} events={d.events} action={action} closeAction="END_RIGHT" closeLabel="End" canClose={canEnd} />
          )}
        </Panel>
      ) : null}

      {d.restrictions !== null ? (
        <Panel title="Restrictions" headingId="restrictions-heading" footer={d.restrictionNotice} flush>
          <p className="notice" role="note">
            <strong>Recorded only.</strong> A restriction listed here does not block a transfer or
            any other transaction in this release.
          </p>
          {d.restrictions.length === 0 ? (
            <EmptyState>No restrictions recorded on this parcel.</EmptyState>
          ) : (
            <RightsTable
              rows={d.restrictions}
              events={d.events}
              action={action}
              closeAction="RELEASE_RESTRICTION"
              closeLabel="Release"
              canClose={canRelease}
            />
          )}
        </Panel>
      ) : null}

      {d.classifications !== null ? (
        <Panel title="Landholding classification" headingId="classification-heading" flush>
          {d.classifications.length === 0 ? (
            <EmptyState>Not classified.</EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Classification</th>
                    <th scope="col">Status</th>
                    <th scope="col">Basis</th>
                    <th scope="col">Recorded</th>
                    <th scope="col">Ended</th>
                  </tr>
                </thead>
                <tbody>
                  {d.classifications.map((c) => (
                    <tr key={c.id}>
                      <td>{c.label}</td>
                      <td>
                        <StatusBadge status={c.status} />
                      </td>
                      <td>{c.basisNote}</td>
                      <td className="numeric">
                        {formatDateTime(c.createdAt)} · {c.createdBy}
                      </td>
                      <td className="numeric">{formatDateTime(c.endedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="muted">Descriptive only; no rule follows from it. LEGAL VALIDATION REQUIRED.</p>
        </Panel>
      ) : null}

      {registered && (canRegister || canRecordRestriction) ? (
        <div className="action-grid">
          {canRegister && registrable.length > 0 ? (
            <form className="action" method="post" action={action}>
              <h3>Register a right</h3>
              <p className="muted">OWNERSHIP is not offered: it comes only from PR1 registration and transfer.</p>
              <input type="hidden" name="action" value="REGISTER_RIGHT" />
              <div className="form-row">
                <label htmlFor="right-type">Right type</label>
                <select id="right-type" name="rightTypeCode" required defaultValue="">
                  <option value="" disabled>
                    Choose a right type
                  </option>
                  {registrable.map((t) => (
                    <option key={t.code} value={t.code}>
                      {t.label} ({t.holderRule.toLowerCase()} holder)
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-row">
                <label htmlFor="right-holder">Holder</label>
                <select id="right-holder" name="holder" required defaultValue="">
                  <option value="" disabled>
                    Choose a holder
                  </option>
                  {activeGroups.length > 0 ? (
                    <optgroup label="Landholding groups">
                      {activeGroups.map((g) => (
                        <option key={g.id} value={`LANDHOLDING_GROUP:${g.id}`}>
                          {g.groupRef} — {g.name}
                        </option>
                      ))}
                    </optgroup>
                  ) : null}
                  <optgroup label="Current PR1 owners of this parcel">
                    {activeRights
                      .filter((r) => r.holderId !== null && r.holderType !== null && r.holderType !== 'LANDHOLDING_GROUP')
                      .map((r) => (
                        <option key={r.id} value={`${r.holderType}:${r.holderId}`}>
                          {r.holderName}
                        </option>
                      ))}
                  </optgroup>
                </select>
              </div>
              <div className="form-row">
                <label htmlFor="right-from">Effective from</label>
                <input id="right-from" name="effectiveFrom" type="date" required max={today()} defaultValue={today()} />
              </div>
              <div className="form-row">
                <label htmlFor="right-num">Share numerator (ownership types only; blank = whole)</label>
                <input id="right-num" name="shareNumerator" type="number" min={1} max={1000000} />
              </div>
              <div className="form-row">
                <label htmlFor="right-den">Share denominator</label>
                <input id="right-den" name="shareDenominator" type="number" min={1} max={1000000} />
              </div>
              <div className="form-row">
                <label htmlFor="right-instrument">Source instrument reference (optional)</label>
                <input id="right-instrument" name="sourceInstrumentReference" minLength={3} maxLength={200} />
              </div>
              <button type="submit" className="button">
                Register right
              </button>
            </form>
          ) : null}
          {canRecordRestriction && restrictionTypes.length > 0 ? (
            <form className="action" method="post" action={action}>
              <h3>Record a restriction</h3>
              <p className="muted">Recorded only: it will not block a transfer or any other transaction.</p>
              <input type="hidden" name="action" value="RECORD_RESTRICTION" />
              <div className="form-row">
                <label htmlFor="restriction-type">Restriction type</label>
                <select id="restriction-type" name="rightTypeCode" required defaultValue="">
                  <option value="" disabled>
                    Choose a restriction type
                  </option>
                  {restrictionTypes.map((t) => (
                    <option key={t.code} value={t.code}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-row">
                <label htmlFor="restriction-basis">Basis</label>
                <select id="restriction-basis" name="basis" required defaultValue="ADMINISTRATIVE">
                  {RESTRICTION_BASES.map((b) => (
                    <option key={b} value={b}>
                      {b}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-row">
                <label htmlFor="restriction-authority">Source authority (synthetic)</label>
                <input id="restriction-authority" name="sourceAuthority" required minLength={3} maxLength={200} />
              </div>
              <div className="form-row">
                <label htmlFor="restriction-reference">Source reference</label>
                <input id="restriction-reference" name="sourceReference" required minLength={3} maxLength={200} />
              </div>
              <div className="form-row">
                <label htmlFor="restriction-affected">Affected right (optional)</label>
                <select id="restriction-affected" name="affectedRightId" defaultValue="">
                  <option value="">The whole parcel</option>
                  {activeRights.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.rightRef} — {r.rightTypeLabel}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-row">
                <label htmlFor="restriction-from">Effective from</label>
                <input id="restriction-from" name="effectiveFrom" type="date" required max={today()} defaultValue={today()} />
              </div>
              <div className="form-row">
                <label htmlFor="restriction-expires">Expires on (optional)</label>
                <input id="restriction-expires" name="expiresOn" type="date" />
              </div>
              <button type="submit" className="button">
                Record restriction
              </button>
            </form>
          ) : null}
          {canRegister && parcelClasses.length > 0 ? (
            <form className="action" method="post" action={action}>
              <h3>Set the landholding classification</h3>
              <input type="hidden" name="action" value="SET_CLASSIFICATION" />
              <div className="form-row">
                <label htmlFor="class-code">Classification</label>
                <select id="class-code" name="classificationCode" required defaultValue="">
                  <option value="" disabled>
                    Choose a classification
                  </option>
                  {parcelClasses.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </div>
              <ReasonField id="class-basis" label="Basis note (recorded in the audit trail)" />
              <button type="submit" className="button">
                Record classification
              </button>
            </form>
          ) : null}
        </div>
      ) : null}
    </>
  );
}
