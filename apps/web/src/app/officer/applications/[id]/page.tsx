import { randomUUID } from 'node:crypto';

import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { BoundaryMap, type MapLayer } from '@/components/officer/BoundaryMap';
import {
  ApiRefusal,
  OutcomeNotice,
  StatusBadge,
  formatDateTime,
  formatNumber,
} from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, KeyValue, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requireAnyRole } from '@/lib/auth/guard';
import { isUuid, newIdempotencyKey } from '@/lib/officer/actions';
import { INITIAL_INTEREST_TYPES, type ApplicationReview } from '@/lib/officer/types';

export const dynamic = 'force-dynamic';

/**
 * One submitted application under officer review (PR1-M6).
 *
 * Which decision forms appear is driven ONLY by the server's `allowedActions`.
 * Every form carries the version the officer reviewed and a server-generated
 * idempotency key; the API re-checks capability, state and version.
 */
export default async function ApplicationReviewPage({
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
  await requireAnyRole(['land_officer', 'district_admin'], `/officer/applications/${id}`);
  const query = await searchParams;
  const result = await authenticatedFetch<ApplicationReview>(`/api/v1/officer/applications/${id}`);

  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[{ label: 'Review queue', href: '/officer/queue' }, { label: 'Application' }]}
          title="Application"
        />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const app = result.data;
  const actions = new Set(app.allowedActions);
  const actionUrl = `/officer/applications/${app.id}/actions`;
  const accepted = app.surveyReviews.find((r) => r.decision === 'ACCEPTED') ?? null;

  const layers: MapLayer[] = [];
  if (accepted?.acceptedGeometry) {
    layers.push({
      kind: 'accepted',
      label: 'Accepted survey boundary',
      geometry: accepted.acceptedGeometry,
    });
  }
  if (app.provisionalGeometry) {
    layers.push({
      kind: 'provisional',
      label: 'Citizen provisional sketch (not survey evidence)',
      geometry: app.provisionalGeometry,
    });
  }

  const registeredParcel =
    app.registeredParcelId !== null ? (
      <Link href={`/officer/parcels/${app.registeredParcelId}` as Route}>
        {app.registeredParcelRef ?? app.registeredParcelId}
      </Link>
    ) : (
      'None'
    );

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Officer portal', href: '/officer' },
          { label: 'Review queue', href: '/officer/queue' },
          { label: app.referenceNo },
        ]}
        eyebrow="Land registration application"
        title={app.referenceNo}
        badge={<StatusBadge status={app.status} />}
        meta={[
          `Version ${app.version}`,
          app.districtCode ?? 'No district',
          ...(app.communityCode ? [app.communityCode] : []),
          `Submitted ${formatDateTime(app.applicant.submittedAt)}`,
        ]}
      />
      <OutcomeNotice params={query} />
      <p className="notice">{app.notice}</p>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel title="Submitted application (frozen snapshot)" headingId="snapshot-heading">
            <dl className="kv">
              <KeyValue label="Applicant">{app.applicant.name ?? '—'}</KeyValue>
              <KeyValue label="Contact">
                {app.applicant.contactEmail ?? '—'} · {app.applicant.contactPhone ?? '—'}
              </KeyValue>
              <KeyValue label="Submitted">{formatDateTime(app.applicant.submittedAt)}</KeyValue>
              <KeyValue label="Proposed land use / tenure">
                {app.proposedLandUse ?? '—'} / {app.proposedTenureType ?? '—'}
              </KeyValue>
              <KeyValue label="Registered parcel">{registeredParcel}</KeyValue>
              <KeyValue label="Property description" wide>
                {app.propertyDescription ?? '—'}
              </KeyValue>
              <KeyValue label="Approximate location" wide>
                {app.approximateLocation ?? '—'}
              </KeyValue>
              <KeyValue label="Acquisition basis" wide>
                {app.acquisitionBasis ?? '—'}
              </KeyValue>
              <KeyValue label="Neighbours">{app.neighbourDescriptions ?? '—'}</KeyValue>
              <KeyValue label="Supporting notes">{app.supportingNotes ?? '—'}</KeyValue>
            </dl>
          </Panel>

          <Panel
            title="Documents"
            headingId="documents-heading"
            flush
            footer="Downloads use short-lived private links issued by the API after an authorisation check."
          >
            {app.documents.length === 0 ? (
              <EmptyState>No documents.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Type</th>
                      <th scope="col">File</th>
                      <th scope="col">Size</th>
                      <th scope="col">SHA-256</th>
                      <th scope="col">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {app.documents.map((doc) => (
                      <tr key={doc.id}>
                        <td>
                          {doc.documentType} v{doc.versionNo}
                        </td>
                        <td>
                          <a href={`/officer/applications/${app.id}/documents/${doc.id}`}>
                            {doc.originalFilename}
                          </a>
                          <span className="muted"> ({doc.contentType})</span>
                        </td>
                        <td className="numeric">{doc.sizeBytes} B</td>
                        <td className="numeric">{doc.sha256.slice(0, 16)}…</td>
                        <td>{doc.status}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Surveys" headingId="surveys-heading" flush>
            {app.surveys.length === 0 ? (
              <EmptyState>No survey has been assigned.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Revision</th>
                      <th scope="col">Status</th>
                      <th scope="col">Surveyor</th>
                      <th scope="col">Points / photos</th>
                      <th scope="col">Submitted</th>
                    </tr>
                  </thead>
                  <tbody>
                    {app.surveys.map((s) => (
                      <tr key={s.id}>
                        <td>
                          <Link href={`/officer/surveys/${s.id}` as Route}>
                            Revision {s.revision}
                          </Link>
                          {s.supersedesSurveyId !== null ? (
                            <span className="muted"> (correction)</span>
                          ) : null}
                        </td>
                        <td>
                          <StatusBadge status={s.status} />
                        </td>
                        <td>
                          <code>{s.assignedSurveyorSubject}</code>
                        </td>
                        <td className="numeric">
                          {s.pointCount} / {s.photoCount}
                        </td>
                        <td className="numeric">{formatDateTime(s.submittedAt)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          {layers.length > 0 ? (
            <Panel title="Boundary" headingId="boundary-heading">
              <BoundaryMap layers={layers} caption={`Boundaries recorded for ${app.referenceNo}`} />
              {accepted !== null ? (
                <p className="measure">
                  Accepted measurement: <strong>{formatNumber(accepted.areaSqm)} m²</strong> ·
                  perimeter {formatNumber(accepted.perimeterM)} m (EPSG:
                  {accepted.measurementSrid ?? '—'})
                </p>
              ) : null}
            </Panel>
          ) : null}

          {app.surveyReviews.length > 0 ? (
            <Panel title="Survey decisions" headingId="survey-decisions-heading" flush>
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Decision</th>
                      <th scope="col">Revision</th>
                      <th scope="col">Reason</th>
                      <th scope="col">Internal note</th>
                      <th scope="col">Decided</th>
                    </tr>
                  </thead>
                  <tbody>
                    {app.surveyReviews.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <StatusBadge status={r.decision} />
                        </td>
                        <td className="numeric">{r.surveyRevision}</td>
                        <td>{r.reason ?? '—'}</td>
                        <td>{r.internalNote ?? '—'}</td>
                        <td className="numeric">
                          {formatDateTime(r.decidedAt)} · <code>{r.decidedBySubject}</code>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          ) : null}

          {app.registrationDecision !== null ? (
            <Panel title="Registration decision" headingId="registration-decision-heading">
              <dl className="kv">
                <KeyValue label="Decision">
                  <StatusBadge status={app.registrationDecision.decision} />
                </KeyValue>
                <KeyValue label="Interest type">
                  {app.registrationDecision.interestType ?? '—'}
                </KeyValue>
                <KeyValue label="Decided">
                  {formatDateTime(app.registrationDecision.decidedAt)}
                </KeyValue>
                <KeyValue label="Decided by">
                  <code>{app.registrationDecision.decidedBySubject}</code>
                </KeyValue>
                <KeyValue label="Reason / note" wide>
                  {app.registrationDecision.reason ?? '—'}
                </KeyValue>
                <KeyValue label="Internal note" wide>
                  {app.registrationDecision.internalNote ?? '—'}
                </KeyValue>
              </dl>
            </Panel>
          ) : null}
        </div>
        <div className="detail-grid__aside">
          <Panel title="Case summary" headingId="summary-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Status">
                <StatusBadge status={app.status} />
              </KeyValue>
              <KeyValue label="Applicant">{app.applicant.name ?? '—'}</KeyValue>
              <KeyValue label="District / community">
                {app.districtCode ?? '—'}
                {app.communityCode ? ` · ${app.communityCode}` : ''}
              </KeyValue>
              <KeyValue label="Surveys">{app.surveys.length}</KeyValue>
              <KeyValue label="Registered parcel">{registeredParcel}</KeyValue>
            </dl>
          </Panel>

          <Panel
            title="Actions"
            headingId="actions-heading"
            tone="accent"
            description="Only the decisions the server allows for your role and this case's state are shown."
            flush
          >
            {actions.size === 0 ? (
              <EmptyState>
                No actions are available to you for this case in its current state.
              </EmptyState>
            ) : (
              <div className="action-list">
                {actions.has('START_REVIEW') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Start review</h3>
                    <input type="hidden" name="action" value="START_REVIEW" />
                    <input type="hidden" name="expectedVersion" value={app.version} />
                    <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                    <button className="button" type="submit">
                      Start review
                    </button>
                  </form>
                ) : null}

                {actions.has('ASSIGN_SURVEY') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Assign a survey</h3>
                    <input type="hidden" name="action" value="ASSIGN_SURVEY" />
                    <input type="hidden" name="expectedVersion" value={app.version} />
                    {/* The survey API de-duplicates on a client UUID rather than a header key. */}
                    <input type="hidden" name="clientSurveyUuid" value={randomUUID()} />
                    <div className="form-row">
                      <label htmlFor="assignedSurveyorSubject">
                        Surveyor subject (Keycloak id)
                      </label>
                      <input
                        id="assignedSurveyorSubject"
                        name="assignedSurveyorSubject"
                        required
                        maxLength={64}
                      />
                    </div>
                    <div className="form-row">
                      <label htmlFor="captureMethod">Capture method</label>
                      <select id="captureMethod" name="captureMethod" defaultValue="GNSS_HANDHELD">
                        <option value="GNSS_HANDHELD">GNSS handheld</option>
                        <option value="GNSS_RTK">GNSS RTK</option>
                        <option value="TOTAL_STATION">Total station</option>
                        <option value="DIGITISED">Digitised</option>
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="assignNotes">Instructions (optional)</label>
                      <textarea id="assignNotes" name="notes" maxLength={2000} />
                    </div>
                    <button className="button button--secondary" type="submit">
                      Assign survey
                    </button>
                  </form>
                ) : null}

                {actions.has('APPROVE_REGISTRATION') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Approve and register</h3>
                    <p className="muted">
                      Re-runs the PostGIS conflict check, then records the decision, the PROTOTYPE
                      registered parcel, the initial ownership and history in one transaction. The
                      hash-only ledger integrity record follows separately; registration never waits
                      for the ledger.
                    </p>
                    <input type="hidden" name="action" value="APPROVE_REGISTRATION" />
                    <input type="hidden" name="expectedVersion" value={app.version} />
                    <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                    <div className="form-row">
                      <label htmlFor="interestType">
                        Initial interest (LEGAL VALIDATION REQUIRED)
                      </label>
                      <select id="interestType" name="interestType" defaultValue="FREEHOLD_SOLE">
                        {INITIAL_INTEREST_TYPES.map((t) => (
                          <option key={t} value={t}>
                            {t.replaceAll('_', ' ')}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="form-row">
                      <label htmlFor="approvalNote">Approval note (optional)</label>
                      <textarea id="approvalNote" name="approvalNote" maxLength={2000} />
                    </div>
                    <div className="form-row">
                      <label htmlFor="approveInternal">
                        Internal note (officers only, optional)
                      </label>
                      <textarea id="approveInternal" name="internalNote" maxLength={2000} />
                    </div>
                    <button className="button" type="submit">
                      Approve registration
                    </button>
                  </form>
                ) : null}

                {actions.has('REJECT_REGISTRATION') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Reject registration</h3>
                    <input type="hidden" name="action" value="REJECT_REGISTRATION" />
                    <input type="hidden" name="expectedVersion" value={app.version} />
                    <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                    <div className="form-row">
                      <label htmlFor="rejectReason">Reason (shown to the citizen, required)</label>
                      <textarea id="rejectReason" name="reason" required maxLength={2000} />
                    </div>
                    <div className="form-row">
                      <label htmlFor="rejectInternal">
                        Internal note (officers only, optional)
                      </label>
                      <textarea id="rejectInternal" name="internalNote" maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Reject registration
                    </button>
                  </form>
                ) : null}
              </div>
            )}
          </Panel>
        </div>
      </div>

      <Panel title="Workflow history" headingId="workflow-heading" flush>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th scope="col">When</th>
                <th scope="col">Action</th>
                <th scope="col">From → to</th>
                <th scope="col">Actor</th>
                <th scope="col">Reason</th>
              </tr>
            </thead>
            <tbody>
              {app.history.map((h, index) => (
                <tr key={`${h.occurredAt}-${index}`}>
                  <td className="numeric">{formatDateTime(h.occurredAt)}</td>
                  <td>{h.action}</td>
                  <td>
                    {h.fromStatus} → {h.toStatus}
                  </td>
                  <td>
                    <code>{h.actorSubject}</code>{' '}
                    <span className="muted">({h.actorCapability})</span>
                  </td>
                  <td>{h.reason ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title="Audit trail" headingId="audit-heading" flush>
        {app.auditTrail.length === 0 ? (
          <EmptyState>
            No audit events recorded for this case (seeded fixtures have none).
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th scope="col">When</th>
                  <th scope="col">Action</th>
                  <th scope="col">Outcome</th>
                  <th scope="col">Actor</th>
                  <th scope="col">Resource</th>
                </tr>
              </thead>
              <tbody>
                {app.auditTrail.map((a, index) => (
                  <tr key={`${a.occurredAt}-${index}`}>
                    <td className="numeric">{formatDateTime(a.occurredAt)}</td>
                    <td>{a.action}</td>
                    <td>{a.outcome}</td>
                    <td>
                      <code>{a.actorSubject}</code>
                    </td>
                    <td>{a.resourceType}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
