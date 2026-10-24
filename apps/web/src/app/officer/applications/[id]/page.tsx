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
        <p className="breadcrumbs">
          <Link href="/officer/queue">Review queue</Link> › Application
        </p>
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
    layers.push({ kind: 'accepted', label: 'Accepted survey boundary', geometry: accepted.acceptedGeometry });
  }
  if (app.provisionalGeometry) {
    layers.push({
      kind: 'provisional',
      label: 'Citizen provisional sketch (not survey evidence)',
      geometry: app.provisionalGeometry,
    });
  }

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/officer">Officer portal</Link> › <Link href="/officer/queue">Review queue</Link> ›{' '}
        {app.referenceNo}
      </p>
      <h1 className="page-title">
        {app.referenceNo} <StatusBadge status={app.status} />
      </h1>
      <p className="page-intro">
        Version {app.version} · {app.districtCode ?? 'no district'}
        {app.communityCode ? ` · ${app.communityCode}` : ''}
      </p>
      <OutcomeNotice params={query} />
      <p className="notice">{app.notice}</p>

      <div className="card">
        <h2>Submitted application (frozen snapshot)</h2>
        <dl className="definition-list">
          <dt>Applicant</dt>
          <dd>{app.applicant.name ?? '—'}</dd>
          <dt>Contact</dt>
          <dd>
            {app.applicant.contactEmail ?? '—'} · {app.applicant.contactPhone ?? '—'}
          </dd>
          <dt>Submitted</dt>
          <dd>{formatDateTime(app.applicant.submittedAt)}</dd>
          <dt>Property description</dt>
          <dd>{app.propertyDescription ?? '—'}</dd>
          <dt>Approximate location</dt>
          <dd>{app.approximateLocation ?? '—'}</dd>
          <dt>Proposed land use / tenure</dt>
          <dd>
            {app.proposedLandUse ?? '—'} / {app.proposedTenureType ?? '—'}
          </dd>
          <dt>Acquisition basis</dt>
          <dd>{app.acquisitionBasis ?? '—'}</dd>
          <dt>Neighbours</dt>
          <dd>{app.neighbourDescriptions ?? '—'}</dd>
          <dt>Supporting notes</dt>
          <dd>{app.supportingNotes ?? '—'}</dd>
          <dt>Registered parcel</dt>
          <dd>
            {app.registeredParcelId !== null ? (
              <Link href={`/officer/parcels/${app.registeredParcelId}` as Route}>
                {app.registeredParcelRef ?? app.registeredParcelId}
              </Link>
            ) : (
              'None'
            )}
          </dd>
        </dl>
      </div>

      <div className="card">
        <h2>Documents</h2>
        {app.documents.length === 0 ? (
          <p>No documents.</p>
        ) : (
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
        )}
        <p className="muted">
          Downloads use short-lived private links issued by the API after an authorisation check.
        </p>
      </div>

      <div className="card">
        <h2>Surveys</h2>
        {app.surveys.length === 0 ? (
          <p>No survey has been assigned.</p>
        ) : (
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
                    <Link href={`/officer/surveys/${s.id}` as Route}>Revision {s.revision}</Link>
                    {s.supersedesSurveyId !== null ? <span className="muted"> (correction)</span> : null}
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
        )}
      </div>

      {layers.length > 0 ? (
        <div className="card">
          <h2>Boundary</h2>
          <BoundaryMap layers={layers} caption={`Boundaries recorded for ${app.referenceNo}`} />
          {accepted !== null ? (
            <p>
              Accepted measurement: {formatNumber(accepted.areaSqm)} m² · perimeter{' '}
              {formatNumber(accepted.perimeterM)} m (EPSG:{accepted.measurementSrid ?? '—'})
            </p>
          ) : null}
        </div>
      ) : null}

      {app.surveyReviews.length > 0 ? (
        <div className="card">
          <h2>Survey decisions</h2>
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
      ) : null}

      {app.registrationDecision !== null ? (
        <div className="card">
          <h2>Registration decision</h2>
          <dl className="definition-list">
            <dt>Decision</dt>
            <dd>{app.registrationDecision.decision}</dd>
            <dt>Interest type</dt>
            <dd>{app.registrationDecision.interestType ?? '—'}</dd>
            <dt>Reason / note</dt>
            <dd>{app.registrationDecision.reason ?? '—'}</dd>
            <dt>Internal note</dt>
            <dd>{app.registrationDecision.internalNote ?? '—'}</dd>
            <dt>Decided</dt>
            <dd>
              {formatDateTime(app.registrationDecision.decidedAt)} ·{' '}
              {app.registrationDecision.decidedBySubject}
            </dd>
          </dl>
        </div>
      ) : null}

      <div className="card">
        <h2>Actions</h2>
        {actions.size === 0 ? (
          <p>No actions are available to you for this case in its current state.</p>
        ) : (
          <div className="action-grid">
            {actions.has('START_REVIEW') ? (
              <form method="post" action={actionUrl}>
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
              <form method="post" action={actionUrl}>
                <h3>Assign a survey</h3>
                <input type="hidden" name="action" value="ASSIGN_SURVEY" />
                <input type="hidden" name="expectedVersion" value={app.version} />
                {/* The survey API de-duplicates on a client UUID rather than a header key. */}
                <input type="hidden" name="clientSurveyUuid" value={randomUUID()} />
                <div className="form-row">
                  <label htmlFor="assignedSurveyorSubject">Surveyor subject (Keycloak id)</label>
                  <input id="assignedSurveyorSubject" name="assignedSurveyorSubject" required maxLength={64} />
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
              <form method="post" action={actionUrl}>
                <h3>Approve and register</h3>
                <p className="muted">
                  Re-runs the PostGIS conflict check, then records the decision, the PROTOTYPE
                  registered parcel, the initial ownership and history in one transaction. No
                  blockchain transaction is created (NOT_ANCHORED until PR1-M7).
                </p>
                <input type="hidden" name="action" value="APPROVE_REGISTRATION" />
                <input type="hidden" name="expectedVersion" value={app.version} />
                <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                <div className="form-row">
                  <label htmlFor="interestType">Initial interest (LEGAL VALIDATION REQUIRED)</label>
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
                  <label htmlFor="approveInternal">Internal note (officers only, optional)</label>
                  <textarea id="approveInternal" name="internalNote" maxLength={2000} />
                </div>
                <button className="button" type="submit">
                  Approve registration
                </button>
              </form>
            ) : null}

            {actions.has('REJECT_REGISTRATION') ? (
              <form method="post" action={actionUrl}>
                <h3>Reject registration</h3>
                <input type="hidden" name="action" value="REJECT_REGISTRATION" />
                <input type="hidden" name="expectedVersion" value={app.version} />
                <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                <div className="form-row">
                  <label htmlFor="rejectReason">Reason (shown to the citizen, required)</label>
                  <textarea id="rejectReason" name="reason" required maxLength={2000} />
                </div>
                <div className="form-row">
                  <label htmlFor="rejectInternal">Internal note (officers only, optional)</label>
                  <textarea id="rejectInternal" name="internalNote" maxLength={2000} />
                </div>
                <button className="button button--danger" type="submit">
                  Reject registration
                </button>
              </form>
            ) : null}
          </div>
        )}
      </div>

      <div className="card">
        <h2>Workflow history</h2>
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
                  <code>{h.actorSubject}</code> <span className="muted">({h.actorCapability})</span>
                </td>
                <td>{h.reason ?? '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2>Audit trail</h2>
        {app.auditTrail.length === 0 ? (
          <p>No audit events recorded for this case (seeded fixtures have none).</p>
        ) : (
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
        )}
      </div>
    </>
  );
}
