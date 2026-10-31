import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { EvidenceList } from '@/components/cadastre/EvidenceList';
import { EvidenceForm } from '@/components/cadastre/EvidenceForm';
import { BoundaryMap, type MapLayer } from '@/components/officer/BoundaryMap';
import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  Subject,
  formatDateTime,
} from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { mayOpen } from '@/lib/auth/permissions';
import { CAPTURE_METHODS, type CaseDetail, type GisWorkspace } from '@/lib/cadastre/types';
import { isUuid, newIdempotencyKey } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

/**
 * One parcel-only resurvey case (PR2-M3, ADR-0022 OI-9): its surveys with their QA basis
 * and registry decisions, the live validation of the current survey, the event history,
 * case evidence and boundary-correction proposals. Forms appear only for actions the
 * server lists; the API re-checks every rule. Nothing here changes the registered parcel.
 */
export default async function ResurveyCasePage({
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
  const page = `/officer/resurvey-cases/${id}`;
  const session = await requirePage('resurveyCases', page);
  const query = await searchParams;
  const result = await authenticatedFetch<CaseDetail>(`/api/v1/resurvey-cases/${id}`);
  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[{ label: 'Resurvey cases', href: '/officer/resurvey-cases' }, { label: 'Case' }]}
          title="Resurvey case"
        />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const d = result.data;
  const c = d.case;
  const actions = new Set(d.allowedActions);
  const actionUrl = `${page}/actions`;
  const current = d.surveys.length > 0 ? d.surveys[d.surveys.length - 1] : undefined;
  const mayQa = mayOpen(session.capabilities, 'surveyQaDetail');
  const mayGis = mayOpen(session.capabilities, 'parcelGis');
  const workspace = mayGis
    ? await authenticatedFetch<GisWorkspace>(`/api/v1/parcels/${c.parcelId}/gis-workspace`)
    : null;

  const layers: MapLayer[] = [];
  if (workspace !== null && workspace.ok && workspace.data !== null) {
    layers.push({
      kind: 'registered',
      label: `${c.parcelRef} registered boundary (unchanged)`,
      geometry: workspace.data.geometry,
    });
  }
  if (current?.submittedGeometry) {
    layers.push({
      kind: 'survey',
      label: `Resurvey boundary (revision ${current.revision})`,
      geometry: current.submittedGeometry,
    });
  }
  // One fresh idempotency key per decision form.
  const decisionHidden = () =>
    current !== undefined ? (
      <>
        <input type="hidden" name="surveyId" value={current.id} />
        <input type="hidden" name="expectedCaseVersion" value={c.version} />
        <input type="hidden" name="expectedSurveyVersion" value={current.captureVersion} />
        <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
      </>
    ) : null;

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Resurvey cases', href: '/officer/resurvey-cases' },
          { label: c.caseRef },
        ]}
        eyebrow="Resurvey case"
        title={c.caseRef}
        badge={<StatusBadge status={c.status} />}
        meta={[
          <>
            Parcel{' '}
            {mayGis ? (
              <Link href={`/officer/parcels/${c.parcelId}/gis` as Route}>{c.parcelRef}</Link>
            ) : (
              c.parcelRef
            )}{' '}
            <StatusBadge status={d.parcelStatus} />
          </>,
          `District ${c.districtCode}`,
          `Version ${c.version}`,
        ]}
        intro={c.reason}
      />
      <OutcomeNotice params={query} />
      <p className="notice">{d.notice}</p>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Surveys of this case" headingId="case-surveys-heading" flush>
            {d.surveys.length === 0 ? (
              <EmptyState>No resurvey has been assigned yet.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Revision</th>
                      <th scope="col">Status</th>
                      <th scope="col">QA basis</th>
                      <th scope="col">Registry decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.surveys.map((s) => (
                      <tr key={s.id}>
                        <td>
                          {mayQa ? (
                            <Link href={`/survey-qa/surveys/${s.id}` as Route}>
                              Revision {s.revision} · capture {s.captureVersion}
                            </Link>
                          ) : (
                            `Revision ${s.revision} · capture ${s.captureVersion}`
                          )}
                          <br />
                          <span className="muted">
                            {s.pointCount} points · surveyor <Subject value={s.assignedSurveyorSubject} />
                          </span>
                        </td>
                        <td>
                          <StatusBadge status={s.status} />
                        </td>
                        <td>{s.qaBasis?.replaceAll('_', ' ') ?? '—'}</td>
                        <td>
                          {s.review !== null ? (
                            <>
                              <StatusBadge status={s.review.decision} />{' '}
                              {s.review.reason ?? ''}
                            </>
                          ) : (
                            '—'
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {d.validation !== null ? (
            <Panel title="Live validation of the current resurvey" headingId="case-validation-heading">
              <div
                className={`verdict verdict--${d.validation.geometryValid && !d.validation.hasConflicts ? 'ok' : 'problem'}`}
              >
                <span className="verdict__title">
                  {d.validation.geometryValid ? 'Geometry valid' : 'Geometry invalid'}
                </span>
                <StatusBadge status={d.validation.spatialStatus} />
                <span>
                  {d.validation.hasConflicts
                    ? 'Conflicts with another active parcel'
                    : 'No conflict with another parcel (the case parcel itself is excluded)'}
                </span>
              </div>
            </Panel>
          ) : null}

          {layers.length > 0 ? (
            <Panel title="Boundary comparison" headingId="case-map-heading">
              <BoundaryMap
                layers={layers}
                caption="Registered boundary against the resurvey boundary"
              />
            </Panel>
          ) : null}

          <Panel
            title="Boundary-correction proposals"
            headingId="case-proposals-heading"
            description="Proposed — not applied; the registered boundary is unchanged. Applying a correction needs PR2-M4 maker-checker and the PR2-M10 ledger event."
            flush
          >
            {d.proposals.length === 0 ? (
              <EmptyState>No proposal has been recorded for this case.</EmptyState>
            ) : (
              <ul className="file-list">
                {d.proposals.map((p) => (
                  <li key={p.id}>
                    <Link href={`/officer/boundary-proposals/${p.id}` as Route}>
                      {p.proposalRef}
                    </Link>{' '}
                    <StatusBadge status={p.status} /> <span className="muted">{p.label}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel
            title="Case evidence"
            headingId="case-evidence-heading"
            description={d.evidenceNotice}
          >
            <EvidenceList
              items={d.evidence}
              returnTo={page}
              supersedeAction={actions.has('ADD_EVIDENCE') ? actionUrl : undefined}
            />
          </Panel>

          <Panel title="Case history" headingId="case-history-heading" flush>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Event</th>
                    <th scope="col">Actor</th>
                    <th scope="col">Detail</th>
                    <th scope="col">When</th>
                  </tr>
                </thead>
                <tbody>
                  {d.events.map((e, index) => (
                    <tr key={`${e.eventType}-${index}`}>
                      <td>{e.eventType.replaceAll('_', ' ')}</td>
                      <td>
                        <Subject value={e.actorSubject} />
                      </td>
                      <td>{e.detail ?? '—'}</td>
                      <td className="numeric">{formatDateTime(e.recordedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Case" headingId="case-facts-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Opened">
                {formatDateTime(c.createdAt)} · <code>{c.createdBySubject}</code>
              </KeyValue>
              <KeyValue label="Open surveys">{c.openSurveys}</KeyValue>
              <KeyValue label="Closed">
                {c.closedAt !== null ? `${formatDateTime(c.closedAt)} · ${c.closeReason ?? ''}` : '—'}
              </KeyValue>
            </dl>
          </Panel>

          <Panel title="Case actions" headingId="case-actions-heading" tone="accent" flush>
            {actions.size === 0 ? (
              <EmptyState>
                No case action is available to you. Actions depend on your permissions in this
                jurisdiction, the case state, and separation of duties.
              </EmptyState>
            ) : (
              <div className="action-list">
                {actions.has('ASSIGN_SURVEY') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Assign a resurvey</h3>
                    <input type="hidden" name="action" value="ASSIGN_SURVEY" />
                    <input type="hidden" name="expectedCaseVersion" value={c.version} />
                    <div className="form-row">
                      <label htmlFor="case-surveyor">Surveyor subject (Keycloak id)</label>
                      <input id="case-surveyor" name="assignedSurveyorSubject" required maxLength={64} />
                    </div>
                    <div className="form-row">
                      <label htmlFor="case-method">Capture method</label>
                      <select id="case-method" name="captureMethod" defaultValue="GNSS_HANDHELD">
                        {CAPTURE_METHODS.map((m) => (
                          <option key={m} value={m}>
                            {m.replaceAll('_', ' ')}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="case-accuracy">Accuracy target in metres (optional)</label>
                      <input id="case-accuracy" name="horizontalAccuracyTargetM" inputMode="decimal" maxLength={8} />
                    </div>
                    <div className="form-row">
                      <label htmlFor="case-instructions">Instructions (optional)</label>
                      <textarea id="case-instructions" name="instructions" maxLength={2000} />
                    </div>
                    <button className="button" type="submit">
                      Assign resurvey
                    </button>
                  </form>
                ) : null}
                {actions.has('ACCEPT_SURVEY') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Accept the resurvey</h3>
                    <p className="muted">
                      Registry review after technical QA. Records evidence only; the registered
                      boundary is unchanged.
                    </p>
                    <input type="hidden" name="action" value="ACCEPT_SURVEY" />
                    {decisionHidden()}
                    <button className="button" type="submit">
                      Accept resurvey
                    </button>
                  </form>
                ) : null}
                {actions.has('REQUEST_CORRECTION') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Request a correction</h3>
                    <input type="hidden" name="action" value="REQUEST_CORRECTION" />
                    {decisionHidden()}
                    <div className="form-row">
                      <label htmlFor="case-correction-reason">Reason (required)</label>
                      <textarea id="case-correction-reason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--secondary" type="submit">
                      Request correction
                    </button>
                  </form>
                ) : null}
                {actions.has('REJECT_SURVEY') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Reject the resurvey</h3>
                    <input type="hidden" name="action" value="REJECT_SURVEY" />
                    {decisionHidden()}
                    <div className="form-row">
                      <label htmlFor="case-reject-reason">Reason (required)</label>
                      <textarea id="case-reject-reason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Reject resurvey
                    </button>
                  </form>
                ) : null}
                {actions.has('CREATE_PROPOSAL') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Propose a boundary correction</h3>
                    <p className="muted">
                      Records a PROPOSAL from the accepted resurvey. It is never applied in this
                      prototype milestone.
                    </p>
                    <input type="hidden" name="action" value="CREATE_PROPOSAL" />
                    <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                    <div className="form-row">
                      <label htmlFor="case-proposal-reason">Reason (required)</label>
                      <textarea id="case-proposal-reason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button" type="submit">
                      Record proposal
                    </button>
                  </form>
                ) : null}
                {actions.has('ADD_EVIDENCE') ? (
                  <EvidenceForm action={actionUrl} idPrefix="case-evidence" />
                ) : null}
                {actions.has('CLOSE_CASE') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Close the case</h3>
                    <input type="hidden" name="action" value="CLOSE_CASE" />
                    <input type="hidden" name="expectedVersion" value={c.version} />
                    <div className="form-row">
                      <label htmlFor="case-close-reason">Reason (required)</label>
                      <textarea id="case-close-reason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Close case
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
