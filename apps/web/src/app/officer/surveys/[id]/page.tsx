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
import type { SurveyReviewDetail } from '@/lib/officer/types';

export const dynamic = 'force-dynamic';

/**
 * Survey review (PR1-M6): points, accuracy, photos, the live PostGIS validation
 * result, a comparison map and — only when the server lists them — the three
 * decision forms.
 */
export default async function SurveyReviewPage({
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
  await requireAnyRole(['land_officer', 'district_admin'], `/officer/surveys/${id}`);
  const query = await searchParams;
  const result = await authenticatedFetch<SurveyReviewDetail>(`/api/v1/officer/surveys/${id}`);

  if (!result.ok || result.data === null) {
    return (
      <>
        <p className="breadcrumbs">
          <Link href="/officer/queue">Review queue</Link> › Survey
        </p>
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const survey = result.data;
  const validation = survey.validation;
  const actions = new Set(survey.allowedActions);
  const actionUrl = `/officer/surveys/${survey.id}/actions`;

  const layers: MapLayer[] = [];
  for (const parcel of survey.nearbyParcels) {
    layers.push({
      kind: parcel.status === 'REGISTERED' ? 'registered' : 'parcel',
      label: `${parcel.parcelRef} (${parcel.status.toLowerCase()} parcel)`,
      geometry: parcel.geometry,
    });
  }
  if (survey.application.provisionalGeometry) {
    layers.push({
      kind: 'provisional',
      label: 'Citizen provisional sketch',
      geometry: survey.application.provisionalGeometry,
    });
  }
  if (survey.submittedGeometry) {
    layers.push({
      kind: 'survey',
      label: `Submitted survey boundary (revision ${survey.revision})`,
      geometry: survey.submittedGeometry,
    });
  }

  const hidden = (
    <>
      <input type="hidden" name="expectedApplicationVersion" value={survey.application.version} />
      <input type="hidden" name="expectedSurveyVersion" value={survey.captureVersion} />
    </>
  );

  return (
    <>
      <p className="breadcrumbs">
        <Link href="/officer/queue">Review queue</Link> ›{' '}
        <Link href={`/officer/applications/${survey.application.id}` as Route}>
          {survey.application.referenceNo}
        </Link>{' '}
        › Survey revision {survey.revision}
      </p>
      <h1 className="page-title">
        Survey revision {survey.revision} <StatusBadge status={survey.status} />
      </h1>
      <p className="page-intro">
        Application {survey.application.referenceNo} is{' '}
        <StatusBadge status={survey.application.status} /> · capture version {survey.captureVersion}
      </p>
      <OutcomeNotice params={query} />

      <div className="card">
        <h2>Assignment</h2>
        <dl className="definition-list">
          <dt>Purpose / method</dt>
          <dd>
            {survey.surveyPurpose} / {survey.captureMethod}
          </dd>
          <dt>Surveyor</dt>
          <dd>{survey.assignedSurveyorSubject}</dd>
          <dt>Assigned by</dt>
          <dd>{survey.assignedBySubject}</dd>
          <dt>Accuracy target</dt>
          <dd>{formatNumber(survey.horizontalAccuracyTargetM, 1)} m</dd>
          <dt>Instructions</dt>
          <dd>{survey.assignmentInstructions ?? '—'}</dd>
          <dt>Supersedes</dt>
          <dd>
            {survey.supersedesSurveyId !== null ? (
              <Link href={`/officer/surveys/${survey.supersedesSurveyId}` as Route}>
                previous revision
              </Link>
            ) : (
              '—'
            )}
          </dd>
          <dt>Submitted</dt>
          <dd>{formatDateTime(survey.submittedAt)}</dd>
        </dl>
      </div>

      <div className="card">
        <h2>Server validation (PostGIS, authoritative)</h2>
        <div className="summary">
          <span className="summary__verdict">
            {validation.geometryValid ? 'Geometry valid' : 'Geometry invalid'}
          </span>
          <StatusBadge status={validation.spatialStatus} />
          <span>{validation.hasConflicts ? 'Conflicts with an active parcel' : 'No parcel conflict'}</span>
        </div>
        {validation.failure !== null ? (
          <p className="notice notice--error" role="note">
            {validation.failure.code}: {validation.failure.message}
          </p>
        ) : null}
        {validation.measurement !== null ? (
          <p>
            Area {formatNumber(validation.measurement.areaSqm)} m² · perimeter{' '}
            {formatNumber(validation.measurement.perimeterM)} m (EPSG:
            {validation.measurement.measurementSrid})
          </p>
        ) : null}
        {validation.relationships.length > 0 ? (
          <table className="table">
            <caption>Relationships to existing parcels</caption>
            <thead>
              <tr>
                <th scope="col">Parcel</th>
                <th scope="col">Relationship</th>
                <th scope="col">Overlap m²</th>
                <th scope="col">Shared boundary m</th>
              </tr>
            </thead>
            <tbody>
              {validation.relationships.map((r) => (
                <tr key={r.parcelId}>
                  <td>{r.parcelRef}</td>
                  <td>
                    <StatusBadge status={r.relationship} />
                  </td>
                  <td className="numeric">{formatNumber(r.overlapAreaSqm)}</td>
                  <td className="numeric">{formatNumber(r.sharedBoundaryM)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </div>

      <div className="card">
        <h2>Map comparison</h2>
        <BoundaryMap layers={layers} caption="Submitted boundary against nearby active parcels" />
        <p className="muted">{survey.notice}</p>
      </div>

      <div className="card">
        <h2>Captured points</h2>
        <table className="table">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">Latitude</th>
              <th scope="col">Longitude</th>
              <th scope="col">Horizontal accuracy</th>
              <th scope="col">Captured</th>
            </tr>
          </thead>
          <tbody>
            {survey.points.map((p) => (
              <tr key={p.sequence}>
                <td className="numeric">{p.sequence}</td>
                <td className="numeric">{p.latitude.toFixed(7)}</td>
                <td className="numeric">{p.longitude.toFixed(7)}</td>
                <td className="numeric">{formatNumber(p.horizontalAccuracyM, 1)} m</td>
                <td className="numeric">{formatDateTime(p.capturedAt)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2>Photos</h2>
        {survey.photos.length === 0 ? (
          <p>No photos were captured.</p>
        ) : (
          <ul>
            {survey.photos.map((photo) => (
              <li key={photo.id}>
                <a href={`/officer/surveys/${survey.id}/photos/${photo.id}`}>
                  {photo.contentType} · {photo.sizeBytes} B
                </a>{' '}
                <span className="muted">
                  {photo.status} · sha256 {photo.sha256.slice(0, 16)}…
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {survey.review !== null ? (
        <div className="card">
          <h2>Recorded decision</h2>
          <dl className="definition-list">
            <dt>Decision</dt>
            <dd>{survey.review.decision}</dd>
            <dt>Reason</dt>
            <dd>{survey.review.reason ?? '—'}</dd>
            <dt>Internal note</dt>
            <dd>{survey.review.internalNote ?? '—'}</dd>
            <dt>Decided</dt>
            <dd>
              {formatDateTime(survey.review.decidedAt)} · {survey.review.decidedBySubject}
            </dd>
            <dt>Next revision</dt>
            <dd>
              {survey.review.successorSurveyId !== null ? (
                <Link href={`/officer/surveys/${survey.review.successorSurveyId}` as Route}>
                  open the correction revision
                </Link>
              ) : (
                '—'
              )}
            </dd>
          </dl>
        </div>
      ) : null}

      <div className="card">
        <h2>Survey decision</h2>
        {actions.size === 0 ? (
          <p>
            No survey decision is available to you. Decisions are possible only on a submitted
            survey of a case under review, and never by the surveyor who captured it.
          </p>
        ) : (
          <div className="action-grid">
            {actions.has('ACCEPT_SURVEY') ? (
              <form method="post" action={actionUrl}>
                <h3>Accept survey evidence</h3>
                <p className="muted">
                  Records the decision only. Registration is a separate, later decision.
                </p>
                <input type="hidden" name="action" value="ACCEPT_SURVEY" />
                {hidden}
                <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                <div className="form-row">
                  <label htmlFor="acceptNote">Internal note (optional)</label>
                  <textarea id="acceptNote" name="internalNote" maxLength={2000} />
                </div>
                <button className="button" type="submit">
                  Accept survey
                </button>
              </form>
            ) : null}
            {actions.has('REQUEST_CORRECTION') ? (
              <form method="post" action={actionUrl}>
                <h3>Request correction</h3>
                <p className="muted">
                  This revision stays immutable; a new revision is assigned to the same surveyor.
                </p>
                <input type="hidden" name="action" value="REQUEST_CORRECTION" />
                {hidden}
                <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                <div className="form-row">
                  <label htmlFor="correctionReason">Reason (shared with the surveyor, required)</label>
                  <textarea id="correctionReason" name="reason" required maxLength={2000} />
                </div>
                <div className="form-row">
                  <label htmlFor="correctionNote">Internal note (optional)</label>
                  <textarea id="correctionNote" name="internalNote" maxLength={2000} />
                </div>
                <button className="button button--secondary" type="submit">
                  Request correction
                </button>
              </form>
            ) : null}
            {actions.has('REJECT_SURVEY') ? (
              <form method="post" action={actionUrl}>
                <h3>Reject survey evidence</h3>
                <p className="muted">The evidence is retained; the case stays under review.</p>
                <input type="hidden" name="action" value="REJECT_SURVEY" />
                {hidden}
                <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                <div className="form-row">
                  <label htmlFor="surveyRejectReason">Reason (required)</label>
                  <textarea id="surveyRejectReason" name="reason" required maxLength={2000} />
                </div>
                <div className="form-row">
                  <label htmlFor="surveyRejectNote">Internal note (optional)</label>
                  <textarea id="surveyRejectNote" name="internalNote" maxLength={2000} />
                </div>
                <button className="button button--danger" type="submit">
                  Reject survey
                </button>
              </form>
            ) : null}
          </div>
        )}
      </div>
    </>
  );
}
