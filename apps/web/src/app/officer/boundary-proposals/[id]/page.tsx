import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { EvidenceForm } from '@/components/cadastre/EvidenceForm';
import { EvidenceList } from '@/components/cadastre/EvidenceList';
import { BoundaryMap } from '@/components/officer/BoundaryMap';
import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  Subject,
  formatDateTime,
  formatNumber,
} from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { mayOpen } from '@/lib/auth/permissions';
import type { ProposalDetail } from '@/lib/cadastre/types';
import { isUuid } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

/**
 * One boundary-correction PROPOSAL (PR2-M3, ADR-0022 C-2): the registered boundary and the
 * proposed boundary side by side with their hashes and measurements, the source resurvey,
 * the review history and evidence. "Proposed — not applied; the registered boundary is
 * unchanged": no approve or apply form exists; applying needs PR2-M4 and PR2-M10.
 */
export default async function BoundaryProposalPage({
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
  const page = `/officer/boundary-proposals/${id}`;
  const session = await requirePage('boundaryProposals', page);
  const query = await searchParams;
  const result = await authenticatedFetch<ProposalDetail>(`/api/v1/boundary-corrections/${id}`);
  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[
            { label: 'Boundary proposals', href: '/officer/boundary-proposals' },
            { label: 'Proposal' },
          ]}
          title="Boundary proposal"
        />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const p = result.data;
  const actions = new Set(p.allowedActions);
  const actionUrl = `${page}/actions`;
  const mayCase = mayOpen(session.capabilities, 'resurveyCases');
  const mayGis = mayOpen(session.capabilities, 'parcelGis');

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Boundary proposals', href: '/officer/boundary-proposals' },
          { label: p.proposalRef },
        ]}
        eyebrow="Boundary-correction proposal"
        title={p.proposalRef}
        badge={<StatusBadge status={p.status} />}
        meta={[
          <>
            Parcel{' '}
            {mayGis ? (
              <Link href={`/officer/parcels/${p.parcelId}/gis` as Route}>{p.parcelRef}</Link>
            ) : (
              p.parcelRef
            )}{' '}
            <StatusBadge status={p.parcelStatus} />
          </>,
          <>
            Case{' '}
            {mayCase ? (
              <Link href={`/officer/resurvey-cases/${p.resurveyCaseId}` as Route}>{p.caseRef}</Link>
            ) : (
              p.caseRef
            )}
          </>,
          `Applied: no`,
        ]}
        intro={p.reason}
      />
      <OutcomeNotice params={query} />
      <p className="notice" role="note">
        <strong>{p.label}.</strong> {p.dependency}
      </p>
      <p className="notice">{p.notice}</p>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Registered and proposed boundaries" headingId="proposal-map-heading">
            <BoundaryMap
              layers={[
                {
                  kind: 'registered',
                  label: `Registered boundary (version ${p.currentVersionNo}, unchanged)`,
                  geometry: p.currentGeometry,
                },
                {
                  kind: 'proposed',
                  label: 'Proposed boundary (not applied)',
                  geometry: p.proposedGeometry,
                },
              ]}
              caption="The registered boundary stays authoritative; the proposal is shown for review only"
            />
          </Panel>

          <Panel title="Geometry facts (server-computed)" headingId="proposal-facts-heading">
            <dl className="kv">
              <KeyValue label="Registered boundary unchanged">
                {p.registeredBoundaryUnchanged ? 'Yes — live hash equals the pinned version hash' : 'NO — escalate'}
              </KeyValue>
              <KeyValue label="Hash algorithm">{p.geometryHashAlgorithm}</KeyValue>
              <KeyValue label="Registered version SHA-256" wide>
                <code>{p.currentGeometrySha256}</code>
              </KeyValue>
              <KeyValue label="Live parcel SHA-256" wide>
                <code>{p.liveGeometrySha256}</code>
              </KeyValue>
              <KeyValue label="Proposed SHA-256" wide>
                <code>{p.proposedGeometrySha256}</code>
              </KeyValue>
              <KeyValue label="Registered area / perimeter">
                {formatNumber(p.currentAreaSqm)} m² / {formatNumber(p.currentPerimeterM)} m
              </KeyValue>
              <KeyValue label="Proposed area / perimeter">
                {formatNumber(p.proposedAreaSqm)} m² / {formatNumber(p.proposedPerimeterM)} m
              </KeyValue>
              <KeyValue label="Measurement CRS">EPSG:{p.measurementSrid}</KeyValue>
              <KeyValue label="Source resurvey">
                revision {p.sourceSurveyRevision}, capture {p.sourceCaptureVersion}
              </KeyValue>
            </dl>
          </Panel>

          <Panel title="Review history" headingId="proposal-history-heading" flush>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Event</th>
                    <th scope="col">Actor</th>
                    <th scope="col">Note</th>
                    <th scope="col">When</th>
                  </tr>
                </thead>
                <tbody>
                  {p.events.map((e, index) => (
                    <tr key={`${e.eventType}-${index}`}>
                      <td className="nowrap">{e.eventType.replaceAll('_', ' ')}</td>
                      <td>
                        <Subject value={e.actorSubject} />
                      </td>
                      <td>{e.note ?? '—'}</td>
                      <td className="numeric">{formatDateTime(e.recordedAt)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title="Proposal evidence" headingId="proposal-evidence-heading">
            <EvidenceList
              items={p.evidence}
              returnTo={page}
              supersedeAction={actions.has('ADD_EVIDENCE') ? actionUrl : undefined}
            />
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Record" headingId="proposal-record-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Requested">
                {formatDateTime(p.requestedAt)} · <code>{p.requestedBySubject}</code>
              </KeyValue>
              <KeyValue label="Review started">
                {p.reviewStartedAt !== null
                  ? `${formatDateTime(p.reviewStartedAt)} · ${p.reviewStartedBySubject ?? ''}`
                  : '—'}
              </KeyValue>
              <KeyValue label="Rejected">
                {p.decidedAt !== null
                  ? `${formatDateTime(p.decidedAt)} · ${p.decisionReason ?? ''}`
                  : '—'}
              </KeyValue>
              <KeyValue label="Withdrawn">
                {p.withdrawnAt !== null
                  ? `${formatDateTime(p.withdrawnAt)} · ${p.withdrawReason ?? ''}`
                  : '—'}
              </KeyValue>
            </dl>
          </Panel>

          <Panel title="Proposal actions" headingId="proposal-actions-heading" tone="accent" flush>
            {actions.size === 0 ? (
              <EmptyState>
                No action is available to you. The requester and the resurvey surveyor never
                review a proposal, and a rejected or withdrawn proposal is final.
              </EmptyState>
            ) : (
              <div className="action-list">
                {actions.has('START_REVIEW') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Start review</h3>
                    <input type="hidden" name="action" value="START_REVIEW" />
                    <input type="hidden" name="expectedVersion" value={p.version} />
                    <button className="button" type="submit">
                      Start review
                    </button>
                  </form>
                ) : null}
                {actions.has('ADD_NOTE') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Add a review note</h3>
                    <input type="hidden" name="action" value="ADD_NOTE" />
                    <div className="form-row">
                      <label htmlFor="proposal-note">Note (required)</label>
                      <textarea id="proposal-note" name="note" required maxLength={2000} />
                    </div>
                    <button className="button button--secondary" type="submit">
                      Add note
                    </button>
                  </form>
                ) : null}
                {actions.has('REJECT') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Reject the proposal</h3>
                    <input type="hidden" name="action" value="REJECT" />
                    <input type="hidden" name="expectedVersion" value={p.version} />
                    <div className="form-row">
                      <label htmlFor="proposal-reject-reason">Reason (required)</label>
                      <textarea id="proposal-reject-reason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Reject proposal
                    </button>
                  </form>
                ) : null}
                {actions.has('WITHDRAW') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Withdraw the proposal</h3>
                    <input type="hidden" name="action" value="WITHDRAW" />
                    <input type="hidden" name="expectedVersion" value={p.version} />
                    <div className="form-row">
                      <label htmlFor="proposal-withdraw-reason">Reason (required)</label>
                      <textarea id="proposal-withdraw-reason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Withdraw proposal
                    </button>
                  </form>
                ) : null}
                {actions.has('ADD_EVIDENCE') ? (
                  <EvidenceForm action={actionUrl} idPrefix="proposal-evidence" />
                ) : null}
              </div>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
