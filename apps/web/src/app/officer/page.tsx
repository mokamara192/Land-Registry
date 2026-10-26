import type { Route } from 'next';
import Link from 'next/link';

import { Icon } from '@/components/landing/Icon';
import { StatusBadge, formatDateTime } from '@/components/officer/ui';
import { EmptyState, KeyValue, Panel, StatTile } from '@/components/workspace/Panel';
import { PageHeader } from '@/components/workspace/PageHeader';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import { roleLabel } from '@/lib/auth/roles';
import type { QueueResponse, ReviewStatus } from '@/lib/officer/types';
import type { TransferQueue } from '@/lib/transfers/types';

export const dynamic = 'force-dynamic';

interface ScopeResponse {
  readonly area: string;
  readonly granted: boolean;
  readonly rolesPermitted: readonly string[];
  readonly capabilities: readonly string[];
  readonly availableFromMilestone: string;
  readonly note: string;
}

/** The queue states shown as headline counts, in workflow order. */
const TILE_STATES: readonly {
  readonly status: ReviewStatus;
  readonly label: string;
  readonly hint: string;
  readonly tone: 'neutral' | 'attention' | 'positive';
}[] = [
  {
    status: 'SUBMITTED',
    label: 'New submissions',
    hint: 'Waiting for a review to start',
    tone: 'attention',
  },
  {
    status: 'UNDER_REVIEW',
    label: 'Under review',
    hint: 'Review or survey in progress',
    tone: 'neutral',
  },
  {
    status: 'SURVEY_ACCEPTED',
    label: 'Ready for decision',
    hint: 'Survey evidence accepted',
    tone: 'attention',
  },
  {
    status: 'REGISTERED',
    label: 'Registered',
    hint: 'Prototype parcels recorded',
    tone: 'positive',
  },
];

/**
 * Officer and district administrator overview.
 *
 * Guarded twice, deliberately. `requirePage` gives a signed-out or
 * unpermitted visitor a sensible redirect; the scope call below is the actual
 * authorisation check, and it would return 403 even if the guard were bypassed.
 * Every number on this page is a total returned by the API; none is computed or
 * estimated here.
 */
export default async function OfficerPage() {
  const session = await requirePage('officerOverview', '/officer');
  const jurisdiction = [
    ...new Set(session.memberships.flatMap((m) => m.scopes.map((s) => s.replace(/^DISTRICT:/, '')))),
  ].sort();
  const countFor = (status: ReviewStatus) =>
    authenticatedFetch<QueueResponse>(
      `/api/v1/officer/review-queue?status=${status}&page=1&pageSize=1`,
    );
  const [scope, recent, transfers, ...counts] = await Promise.all([
    authenticatedFetch<ScopeResponse>('/api/v1/officer/scope'),
    authenticatedFetch<QueueResponse>(
      '/api/v1/officer/review-queue?sort=updatedAt&order=desc&page=1&pageSize=6',
    ),
    authenticatedFetch<TransferQueue>(
      '/api/v1/officer/transfers?status=SUBMITTED&status=UNDER_REVIEW&page=1&pageSize=1',
    ),
    ...TILE_STATES.map((t) => countFor(t.status)),
  ]);

  const canDecide = session.capabilities.includes('application:approve');
  const firstName = (session.fullName ?? session.username).split(' ')[0];

  return (
    <>
      <PageHeader
        eyebrow={roleLabel(session.primaryRole)}
        title={`Welcome, ${firstName}`}
        intro={
          <>
            Signed in as <strong>{session.username}</strong> ·{' '}
            {session.roles.map((r) => r.replaceAll('_', ' ')).join(', ')}
            {jurisdiction.length > 0 ? <> · jurisdiction {jurisdiction.join(', ')}</> : null}.
            Officer portal for application review, survey decisions, registration and ownership
            transfers. Lists and counts show only cases inside your jurisdiction.
          </>
        }
        actions={
          <>
            <Link className="button" href="/officer/queue">
              <Icon name="review" size={18} />
              Open the review queue
            </Link>
            <Link className="button button--secondary" href="/officer/transfers">
              Transfer queue
            </Link>
          </>
        }
      />

      {!canDecide ? (
        <p className="notice" role="note">
          <strong>Read-mostly access.</strong> Your role can review cases and assign surveys.
          Approval, rejection, certificate issue and transfer decisions are taken by a land officer;
          the API enforces this on every request.
        </p>
      ) : null}

      <div className="stat-grid">
        {TILE_STATES.map((tile, index) => {
          const r = counts[index];
          return (
            <StatTile
              key={tile.status}
              label={tile.label}
              value={r !== undefined && r.ok && r.data !== null ? r.data.total : null}
              hint={tile.hint}
              tone={tile.tone}
              icon={tile.status === 'REGISTERED' ? 'certificate' : 'application'}
              href={`/officer/queue?status=${tile.status}`}
            />
          );
        })}
        {/* Shown only when the API returns the queue to this role. */}
        {transfers.ok && transfers.data !== null ? (
          <StatTile
            label="Transfers awaiting decision"
            value={transfers.data.total}
            hint="Submitted or under review"
            tone="attention"
            icon="transfer"
            href="/officer/transfers"
          />
        ) : null}
      </div>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel
            title="Recently updated cases"
            headingId="recent-heading"
            description="The six most recently changed applications in the review queue."
            actions={
              <Link className="panel__link" href="/officer/queue">
                View all
              </Link>
            }
            flush
          >
            {!recent.ok || recent.data === null ? (
              <div className="panel__pad">
                <p className="notice notice--error" role="alert">
                  The review queue could not be loaded (HTTP {recent.status}).
                </p>
              </div>
            ) : recent.data.items.length === 0 ? (
              <EmptyState>No submitted applications yet.</EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th scope="col">Reference</th>
                      <th scope="col">Status</th>
                      <th scope="col">District</th>
                      <th scope="col">Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {recent.data.items.map((item) => (
                      <tr key={item.id}>
                        <td>
                          <Link
                            className="table__primary"
                            href={`/officer/applications/${item.id}` as Route}
                          >
                            {item.referenceNo}
                          </Link>
                        </td>
                        <td>
                          <StatusBadge status={item.status} />
                        </td>
                        <td className="nowrap">
                          {item.districtCode ?? '—'}
                          {item.communityCode ? ` · ${item.communityCode}` : ''}
                        </td>
                        <td className="numeric">{formatDateTime(item.updatedAt)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <div className="link-cards">
            <Link className="link-card" href="/officer/queue">
              <span className="link-card__icon">
                <Icon name="review" />
              </span>
              <span>
                <span className="link-card__title">Review work</span>
                <span className="link-card__text">
                  Review submitted applications, decide on survey evidence and take registration
                  decisions. Registered parcels are PROTOTYPE records with no legal effect; each
                  gets a hash-only ledger integrity record.
                </span>
              </span>
            </Link>
            <Link className="link-card" href="/officer/transfers">
              <span className="link-card__icon">
                <Icon name="transfer" />
              </span>
              <span>
                <span className="link-card__title">Ownership transfers</span>
                <span className="link-card__text">
                  Approve or reject prototype transfer requests from current owners, then follow the
                  ledger record and replacement certificate. Not a legally binding conveyance (LEGAL
                  VALIDATION REQUIRED).
                </span>
              </span>
            </Link>
          </div>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Server authorisation check" headingId="authz-heading">
            {scope.ok && scope.data !== null ? (
              <>
                <p className="authz-ok">
                  <span className="badge badge--up">Confirmed</span> The API confirmed access to the{' '}
                  <strong>{scope.data.area}</strong> area for roles{' '}
                  {scope.data.rolesPermitted.join(', ')}.
                </p>
                <p className="muted">{scope.data.note}</p>
              </>
            ) : (
              <div className="notice notice--error" role="alert">
                <strong>The API refused or could not be reached.</strong> {scope.error}
              </div>
            )}
          </Panel>

          <Panel
            title="Your capabilities"
            headingId="capabilities-heading"
            description="Granted by the server from your role. Every request is re-checked server-side."
          >
            <dl className="kv kv--stack">
              <KeyValue label="Role">{roleLabel(session.primaryRole)}</KeyValue>
            </dl>
            <ul className="chip-list">
              {session.capabilities.map((capability) => (
                <li key={capability}>
                  <code>{capability}</code>
                </li>
              ))}
            </ul>
          </Panel>
        </div>
      </div>
    </>
  );
}
