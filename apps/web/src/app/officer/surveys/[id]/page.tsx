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
        <PageHeader
          crumbs={[{ label: 'Review queue', href: '/officer/queue' }, { label: 'Survey' }]}
          title="Survey"
        />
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
  const verdictTone = validation.geometryValid && !validation.hasConflicts ? 'ok' : 'problem';

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Review queue', href: '/officer/queue' },
          {
            label: survey.application.referenceNo,
            href: `/officer/applications/${survey.application.id}`,
          },
          { label: `Survey revision ${survey.revision}` },
        ]}
        eyebrow="Field survey"
        title={`Survey revision ${survey.revision}`}
        badge={<StatusBadge status={survey.status} />}
        meta={[
          <>
            Application{' '}
            <Link href={`/officer/applications/${survey.application.id}` as Route}>
              {survey.application.referenceNo}
            </Link>{' '}
            <StatusBadge status={survey.application.status} />
          </>,
          `Capture version ${survey.captureVersion}`,
          `${survey.points.length} points · ${survey.photos.length} photos`,
        ]}
      />
      <OutcomeNotice params={query} />

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel
            title="Server validation (PostGIS, authoritative)"
            headingId="validation-heading"
            description="Computed by the database on the submitted geometry. The portal never decides validity."
          >
            <div className={`verdict verdict--${verdictTone}`}>
              <span className="verdict__title">
                {validation.geometryValid ? 'Geometry valid' : 'Geometry invalid'}
              </span>
              <StatusBadge status={validation.spatialStatus} />
              <span>
                {validation.hasConflicts ? 'Conflicts with an active parcel' : 'No parcel conflict'}
              </span>
            </div>
            {validation.failure !== null ? (
              <p className="notice notice--error" role="note">
                {validation.failure.code}: {validation.failure.message}
              </p>
            ) : null}
            {validation.measurement !== null ? (
              <dl className="kv">
                <KeyValue label="Area">{formatNumber(validation.measurement.areaSqm)} m²</KeyValue>
                <KeyValue label="Perimeter">
                  {formatNumber(validation.measurement.perimeterM)} m
                </KeyValue>
                <KeyValue label="Measurement CRS">
                  EPSG:{validation.measurement.measurementSrid}
                </KeyValue>
              </dl>
            ) : null}
            {validation.relationships.length > 0 ? (
              <div className="table-wrap">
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
              </div>
            ) : null}
          </Panel>

          <Panel title="Map comparison" headingId="map-heading" footer={survey.notice}>
            <BoundaryMap
              layers={layers}
              caption="Submitted boundary against nearby active parcels"
            />
          </Panel>

          <Panel title="Captured points" headingId="points-heading" flush>
            <div className="table-wrap">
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
          </Panel>

          <Panel title="Photos" headingId="photos-heading">
            {survey.photos.length === 0 ? (
              <EmptyState>No photos were captured.</EmptyState>
            ) : (
              <ul className="file-list">
                {survey.photos.map((photo) => (
                  <li key={photo.id}>
                    <a href={`/officer/surveys/${survey.id}/photos/${photo.id}`}>
                      {photo.contentType} · {photo.sizeBytes} B
                    </a>
                    <span className="muted">
                      {photo.status} · sha256 {photo.sha256.slice(0, 16)}…
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Assignment" headingId="assignment-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Purpose / method">
                {survey.surveyPurpose} / {survey.captureMethod}
              </KeyValue>
              <KeyValue label="Surveyor">
                <code>{survey.assignedSurveyorSubject}</code>
              </KeyValue>
              <KeyValue label="Assigned by">
                <code>{survey.assignedBySubject}</code>
              </KeyValue>
              <KeyValue label="Accuracy target">
                {formatNumber(survey.horizontalAccuracyTargetM, 1)} m
              </KeyValue>
              <KeyValue label="Instructions">{survey.assignmentInstructions ?? '—'}</KeyValue>
              <KeyValue label="Supersedes">
                {survey.supersedesSurveyId !== null ? (
                  <Link href={`/officer/surveys/${survey.supersedesSurveyId}` as Route}>
                    previous revision
                  </Link>
                ) : (
                  '—'
                )}
              </KeyValue>
              <KeyValue label="Submitted">{formatDateTime(survey.submittedAt)}</KeyValue>
            </dl>
          </Panel>

          {survey.review !== null ? (
            <Panel title="Recorded decision" headingId="recorded-decision-heading">
              <dl className="kv kv--stack">
                <KeyValue label="Decision">
                  <StatusBadge status={survey.review.decision} />
                </KeyValue>
                <KeyValue label="Reason">{survey.review.reason ?? '—'}</KeyValue>
                <KeyValue label="Internal note">{survey.review.internalNote ?? '—'}</KeyValue>
                <KeyValue label="Decided">
                  {formatDateTime(survey.review.decidedAt)} ·{' '}
                  <code>{survey.review.decidedBySubject}</code>
                </KeyValue>
                <KeyValue label="Next revision">
                  {survey.review.successorSurveyId !== null ? (
                    <Link href={`/officer/surveys/${survey.review.successorSurveyId}` as Route}>
                      open the correction revision
                    </Link>
                  ) : (
                    '—'
                  )}
                </KeyValue>
              </dl>
            </Panel>
          ) : null}

          <Panel title="Survey decision" headingId="survey-decision-heading" tone="accent" flush>
            {actions.size === 0 ? (
              <EmptyState>
                No survey decision is available to you. Decisions are possible only on a submitted
                survey of a case under review, and never by the surveyor who captured it.
              </EmptyState>
            ) : (
              <div className="action-list">
                {actions.has('ACCEPT_SURVEY') ? (
                  <form className="action" method="post" action={actionUrl}>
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
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Request correction</h3>
                    <p className="muted">
                      This revision stays immutable; a new revision is assigned to the same
                      surveyor.
                    </p>
                    <input type="hidden" name="action" value="REQUEST_CORRECTION" />
                    {hidden}
                    <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
                    <div className="form-row">
                      <label htmlFor="correctionReason">
                        Reason (shared with the surveyor, required)
                      </label>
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
                  <form className="action action--danger" method="post" action={actionUrl}>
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
          </Panel>
        </div>
      </div>
    </>
  );
}
