import type { Route } from 'next';
import Link from 'next/link';

import { ApiRefusal, OutcomeNotice, StatusBadge, formatDateTime } from '@/components/officer/ui';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, Panel } from '@/components/workspace/Panel';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import type { LegacyExceptionList, QaQueue } from '@/lib/cadastre/types';

export const dynamic = 'force-dynamic';

/**
 * Technical survey QA queue (PR2-M3, ADR-0022 C-3/C-4). The API lists only surveys inside
 * the caller's QA jurisdiction (filtered in SQL). Surveys the caller captured are marked
 * and cannot be opened for QA decisions (separation of duties, enforced by the API and
 * the database). The second table lists ACCEPTED surveys that fail the PR1_PRE_QA test
 * L-1..L-4 and so need the separate legacy QA route.
 */
export default async function SurveyQaPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  await requirePage('surveyQa', '/survey-qa');
  const params = await searchParams;
  const [queue, legacy] = await Promise.all([
    authenticatedFetch<QaQueue>('/api/v1/survey-qa/queue?pageSize=50'),
    authenticatedFetch<LegacyExceptionList>('/api/v1/survey-qa/legacy-exceptions?pageSize=50'),
  ]);

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Cadastral quality' }, { label: 'Survey QA' }]}
        eyebrow="Cadastral quality"
        title="Technical survey QA"
        intro="Field capture → technical QA → registry review → authoritative parcel. Technical QA approval is not registry acceptance, and the surveyor who captured a survey never QAs it."
      />
      <OutcomeNotice params={params} />
      {queue.ok && queue.data !== null ? <p className="notice">{queue.data.notice}</p> : null}

      {!queue.ok || queue.data === null ? (
        <ApiRefusal status={queue.status} message={queue.error} />
      ) : (
        <Panel title="QA queue" headingId="qa-queue-heading" flush>
          <div className="table-wrap">
            <table className="table">
              <caption>
                {queue.data.total} survey{queue.data.total === 1 ? '' : 's'} awaiting or under QA in
                your jurisdiction
              </caption>
              <thead>
                <tr>
                  <th scope="col">Survey</th>
                  <th scope="col">Application or parcel</th>
                  <th scope="col">Status</th>
                  <th scope="col">Submitted</th>
                </tr>
              </thead>
              <tbody>
                {queue.data.items.length === 0 ? (
                  <tr>
                    <td colSpan={4}>No survey is waiting for technical QA in your jurisdiction.</td>
                  </tr>
                ) : (
                  queue.data.items.map((item) => (
                    <tr key={item.surveyId}>
                      <td>
                        <Link
                          className="table__primary"
                          href={`/survey-qa/surveys/${item.surveyId}` as Route}
                        >
                          Revision {item.revision} · capture {item.captureVersion}
                        </Link>
                        <br />
                        <span className="muted">
                          {item.surveyPurpose.replaceAll('_', ' ').toLowerCase()}
                          {item.ownAssignment ? ' · you captured it: no QA decision' : ''}
                        </span>
                      </td>
                      <td>
                        {item.applicationReference ?? (item.parcelId !== null ? 'Parcel survey' : '—')}
                        <br />
                        <span className="muted">{item.districtCode ?? '—'}</span>
                      </td>
                      <td>
                        <StatusBadge status={item.status} />
                      </td>
                      <td className="numeric">{formatDateTime(item.submittedAt)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Panel>
      )}

      <Panel
        title="Legacy QA exceptions"
        headingId="legacy-heading"
        description="ACCEPTED surveys without a QA basis that fail the PR1_PRE_QA test (L-1 accepted review, L-2 same capture version, L-3 accepted geometry, L-4 accepted before the QA cut-over). A separate, append-only legacy QA decision is recorded; the historical acceptance is never changed or backdated."
        flush
      >
        {!legacy.ok || legacy.data === null ? (
          <ApiRefusal status={legacy.status} message={legacy.error} />
        ) : legacy.data.items.length === 0 ? (
          <EmptyState>No ACCEPTED survey in your jurisdiction needs the legacy QA route.</EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <caption>{legacy.data.total} legacy exception{legacy.data.total === 1 ? '' : 's'}</caption>
              <thead>
                <tr>
                  <th scope="col">Survey</th>
                  <th scope="col">Application</th>
                  <th scope="col">Failed criteria</th>
                  <th scope="col">Legacy QA decision</th>
                  <th scope="col">Handling</th>
                </tr>
              </thead>
              <tbody>
                {legacy.data.items.map((item) => (
                  <tr key={item.surveyId}>
                    <td>
                      <Link
                        className="table__primary"
                        href={`/survey-qa/surveys/${item.surveyId}` as Route}
                      >
                        Revision {item.revision} · capture {item.captureVersion}
                      </Link>
                    </td>
                    <td>
                      {item.applicationReference ?? '—'}{' '}
                      {item.applicationStatus !== null ? (
                        <StatusBadge status={item.applicationStatus} />
                      ) : null}
                    </td>
                    <td>{item.failedCriteria.join(', ')}</td>
                    <td>
                      {item.legacyDecision !== null ? (
                        <StatusBadge status={item.legacyDecision} />
                      ) : (
                        'None yet'
                      )}
                    </td>
                    <td>{item.handling}</td>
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
