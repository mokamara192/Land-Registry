import type { Route } from 'next';
import Link from 'next/link';
import { notFound } from 'next/navigation';

import { EvidenceList } from '@/components/cadastre/EvidenceList';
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
import { requirePage } from '@/lib/auth/guard';
import type { QaDetail } from '@/lib/cadastre/types';
import { isUuid, newIdempotencyKey } from '@/lib/officer/actions';

export const dynamic = 'force-dynamic';

/**
 * Technical QA of one survey revision (PR2-M3): the live PostGIS validation, the
 * deterministic QA checks, the capture evidence, the QA history and — only when the server
 * lists them — the QA decision forms (start, approve, approve and certify, return) or the
 * legacy QA forms for an ACCEPTED survey failing L-1..L-4. QA approval is never registry
 * acceptance; the API and the database refuse the capturing surveyor.
 */
export default async function SurveyQaDetailPage({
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
  const page = `/survey-qa/surveys/${id}`;
  await requirePage('surveyQaDetail', page);
  const query = await searchParams;
  const result = await authenticatedFetch<QaDetail>(`/api/v1/survey-qa/surveys/${id}`);

  if (!result.ok || result.data === null) {
    return (
      <>
        <PageHeader
          crumbs={[{ label: 'Survey QA', href: '/survey-qa' }, { label: 'Survey' }]}
          title="Survey QA"
        />
        <ApiRefusal status={result.status} message={result.error} />
      </>
    );
  }
  const qa = result.data;
  const actions = new Set(qa.allowedActions);
  const actionUrl = `${page}/actions`;
  const validation = qa.validation;
  const blocking = qa.checks.filter((c) => c.blocking && c.status === 'FAIL');
  const layers: MapLayer[] = [];
  if (qa.submittedGeometry !== null) {
    layers.push({
      kind: 'survey',
      label: `Captured boundary (revision ${qa.revision}, capture ${qa.captureVersion})`,
      geometry: qa.submittedGeometry,
    });
  }
  const hidden = (
    <>
      <input type="hidden" name="expectedSurveyVersion" value={qa.captureVersion} />
      <input type="hidden" name="idempotencyKey" value={newIdempotencyKey()} />
    </>
  );

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Survey QA', href: '/survey-qa' },
          { label: `Survey revision ${qa.revision}` },
        ]}
        eyebrow="Technical survey QA"
        title={`Survey revision ${qa.revision}`}
        badge={<StatusBadge status={qa.status} />}
        meta={[
          `Capture version ${qa.captureVersion}`,
          qa.surveyPurpose.replaceAll('_', ' '),
          qa.applicationReference !== null ? (
            <>
              Application {qa.applicationReference}{' '}
              {qa.applicationStatus !== null ? <StatusBadge status={qa.applicationStatus} /> : null}
            </>
          ) : qa.resurveyCaseId !== null ? (
            <>
              Resurvey case{' '}
              <Link href={`/officer/resurvey-cases/${qa.resurveyCaseId}` as Route}>
                {qa.resurveyCaseRef}
              </Link>
            </>
          ) : (
            'No application'
          ),
          `QA basis: ${qa.qaBasis?.replaceAll('_', ' ') ?? 'none'}`,
        ]}
        intro="Technical QA approval is not registry acceptance. The registry review decides acceptance afterwards."
      />
      <OutcomeNotice params={query} />
      <p className="notice">{qa.notice}</p>
      {qa.qaBasisLabel !== null ? <p className="notice">{qa.qaBasisLabel}</p> : null}

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel
            title="QA checks (server-computed)"
            headingId="qa-checks-heading"
            description="Deterministic checks over the live PostGIS validation and the stored capture evidence. A FAIL marked blocking prevents approval."
            flush
          >
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">Check</th>
                    <th scope="col">Result</th>
                    <th scope="col">Blocking</th>
                    <th scope="col">Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {qa.checks.map((c) => (
                    <tr key={c.code}>
                      <td>{c.code.replaceAll('_', ' ')}</td>
                      <td>
                        <StatusBadge status={c.status} />
                      </td>
                      <td>{c.blocking ? 'Yes' : 'No'}</td>
                      <td>{c.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>

          <Panel title="Server validation (PostGIS, authoritative)" headingId="qa-validation-heading">
            <div
              className={`verdict verdict--${validation.geometryValid && !validation.hasConflicts ? 'ok' : 'problem'}`}
            >
              <span className="verdict__title">
                {validation.geometryValid ? 'Geometry valid' : 'Geometry invalid'}
              </span>
              <StatusBadge status={validation.spatialStatus} />
              <span>
                {validation.hasConflicts ? 'Conflicts with an active parcel' : 'No parcel conflict'}
              </span>
            </div>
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
          </Panel>

          <Panel title="Captured boundary" headingId="qa-map-heading">
            <BoundaryMap layers={layers} caption="Captured survey boundary under QA" />
          </Panel>

          <Panel
            title="Field evidence"
            headingId="qa-field-evidence-heading"
            description="Evidence of this survey and its earlier revisions. Stale items are labelled, never hidden."
          >
            <EvidenceList items={qa.fieldEvidence} returnTo={page} />
          </Panel>

          <Panel title="QA history" headingId="qa-history-heading" flush>
            {qa.reviews.length === 0 && qa.legacyReviews.length === 0 ? (
              <EmptyState>No QA decision is recorded for this survey.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Decision</th>
                      <th scope="col">Capture</th>
                      <th scope="col">Reviewer</th>
                      <th scope="col">When</th>
                      <th scope="col">Reason / failed criteria</th>
                      <th scope="col">Geometry SHA-256</th>
                    </tr>
                  </thead>
                  <tbody>
                    {qa.reviews.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <StatusBadge status={r.decision} />
                          {r.certified ? ' certified' : ''}
                        </td>
                        <td className="numeric">{r.surveyCaptureVersion}</td>
                        <td>
                          <code>{r.reviewedBySubject}</code>
                        </td>
                        <td className="numeric">{formatDateTime(r.reviewedAt)}</td>
                        <td>{r.reason ?? r.reviewerComment ?? '—'}</td>
                        <td>
                          <code>{r.reviewedGeometrySha256.slice(0, 16)}…</code>
                        </td>
                      </tr>
                    ))}
                    {qa.legacyReviews.map((r) => (
                      <tr key={r.id}>
                        <td>
                          Legacy QA <StatusBadge status={r.decision} />
                        </td>
                        <td className="numeric">{r.surveyCaptureVersion}</td>
                        <td>
                          <code>{r.reviewedBySubject}</code>
                        </td>
                        <td className="numeric">{formatDateTime(r.reviewedAt)}</td>
                        <td>
                          Failed {r.failedCriteria.join(', ')}
                          {r.reason !== null ? ` · ${r.reason}` : ''}
                        </td>
                        <td>
                          <code>{r.reviewedGeometrySha256.slice(0, 16)}…</code>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Capture" headingId="qa-capture-heading">
            <dl className="kv kv--stack">
              <KeyValue label="Surveyor">
                <code>{qa.assignedSurveyorSubject}</code>
              </KeyValue>
              <KeyValue label="Submitted">{formatDateTime(qa.submittedAt)}</KeyValue>
              <KeyValue label="Points">
                {qa.evidence.pointCount} ({qa.evidence.pointsWithoutAccuracy} without accuracy)
              </KeyValue>
              <KeyValue label="Worst horizontal accuracy">
                {formatNumber(qa.evidence.maxHorizontalAccuracyM, 1)} m (tolerance{' '}
                {formatNumber(qa.evidence.toleranceM, 1)} m)
              </KeyValue>
              <KeyValue label="Photos">{qa.evidence.activePhotos}</KeyValue>
              {qa.failedLegacyCriteria.length > 0 ? (
                <KeyValue label="Fails PR1_PRE_QA test">
                  {qa.failedLegacyCriteria.join(', ')}
                </KeyValue>
              ) : null}
            </dl>
          </Panel>

          <Panel title="QA decision" headingId="qa-decision-heading" tone="accent" flush>
            {actions.size === 0 ? (
              <EmptyState>
                No QA action is available to you. QA needs a QA grant in this jurisdiction, a
                survey in the right state, and you must not be its surveyor or applicant.
              </EmptyState>
            ) : (
              <div className="action-list">
                {actions.has('START_QA') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Start technical QA</h3>
                    <input type="hidden" name="action" value="START_QA" />
                    {hidden}
                    <button className="button" type="submit">
                      Start QA
                    </button>
                  </form>
                ) : null}
                {actions.has('APPROVE_QA') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Approve technical QA</h3>
                    <p className="muted">Not registry acceptance.</p>
                    <input type="hidden" name="action" value="APPROVE_QA" />
                    {hidden}
                    <div className="form-row">
                      <label htmlFor="approveComment">Comment (optional)</label>
                      <textarea id="approveComment" name="comment" maxLength={2000} />
                    </div>
                    <button className="button" type="submit">
                      Approve QA
                    </button>
                  </form>
                ) : null}
                {actions.has('APPROVE_AND_CERTIFY') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Approve and certify</h3>
                    <p className="muted">
                      Needs the survey:certify grant. Certification wording: LEGAL VALIDATION
                      REQUIRED.
                    </p>
                    <input type="hidden" name="action" value="APPROVE_AND_CERTIFY" />
                    {hidden}
                    <div className="form-row">
                      <label htmlFor="certifyComment">Comment (optional)</label>
                      <textarea id="certifyComment" name="comment" maxLength={2000} />
                    </div>
                    <button className="button" type="submit">
                      Approve and certify
                    </button>
                  </form>
                ) : null}
                {actions.has('RETURN_QA') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Return to the surveyor</h3>
                    <p className="muted">
                      This revision becomes final; a new revision is assigned to the same surveyor.
                    </p>
                    <input type="hidden" name="action" value="RETURN_QA" />
                    {hidden}
                    <div className="form-row">
                      <label htmlFor="returnReason">Reason (shared with the surveyor, required)</label>
                      <textarea id="returnReason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Return survey
                    </button>
                  </form>
                ) : null}
                {actions.has('LEGACY_APPROVE') ? (
                  <form className="action" method="post" action={actionUrl}>
                    <h3>Legacy QA: approve</h3>
                    <p className="muted">
                      A separate, append-only QA decision of the current capture version. The
                      historical acceptance is not changed or backdated.
                    </p>
                    <input type="hidden" name="action" value="LEGACY_APPROVE" />
                    {hidden}
                    <div className="form-row">
                      <label htmlFor="legacyComment">Comment (optional)</label>
                      <textarea id="legacyComment" name="comment" maxLength={2000} />
                    </div>
                    <button className="button" type="submit">
                      Record legacy QA approval
                    </button>
                  </form>
                ) : null}
                {actions.has('LEGACY_NOT_APPROVE') ? (
                  <form className="action action--danger" method="post" action={actionUrl}>
                    <h3>Legacy QA: do not approve</h3>
                    <input type="hidden" name="action" value="LEGACY_NOT_APPROVE" />
                    {hidden}
                    <div className="form-row">
                      <label htmlFor="legacyReason">Reason (required)</label>
                      <textarea id="legacyReason" name="reason" required maxLength={2000} />
                    </div>
                    <button className="button button--danger" type="submit">
                      Record legacy QA refusal
                    </button>
                  </form>
                ) : null}
              </div>
            )}
            {blocking.length > 0 ? (
              <p className="notice notice--error" role="note">
                Blocking checks failed: {blocking.map((c) => c.code).join(', ')}.
              </p>
            ) : null}
          </Panel>
        </div>
      </div>
    </>
  );
}
