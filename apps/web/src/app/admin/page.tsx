import Link from 'next/link';

import { Icon } from '@/components/landing/Icon';
import { StatusBadge } from '@/components/officer/ui';
import { KeyValue, Panel, StatTile } from '@/components/workspace/Panel';
import { PageHeader } from '@/components/workspace/PageHeader';
import { authenticatedFetch } from '@/lib/auth/apiClient';
import { requirePage } from '@/lib/auth/guard';
import type { CertificateCounts } from '@/lib/certificates/types';
import type { BlockchainStatus } from '@/lib/officer/types';
import type { TransferQueue } from '@/lib/transfers/types';

export const dynamic = 'force-dynamic';

interface ScopeResponse {
  readonly area: string;
  readonly rolesPermitted: readonly string[];
  readonly availableFromMilestone: string;
  readonly note: string;
}

/**
 * National administrator overview. Every number is a count returned by the
 * API (ledger status, certificate counts, transfer queue total); nothing is
 * estimated here. The scope call is the real authorisation check.
 */
export default async function AdminPage() {
  const session = await requirePage('adminOverview', '/admin');
  const [scope, ledger, certificates, transfers] = await Promise.all([
    authenticatedFetch<ScopeResponse>('/api/v1/admin/scope'),
    authenticatedFetch<BlockchainStatus>('/api/v1/blockchain/status'),
    authenticatedFetch<CertificateCounts>('/api/v1/certificates'),
    authenticatedFetch<TransferQueue>(
      '/api/v1/officer/transfers?status=SUBMITTED&status=UNDER_REVIEW&page=1&pageSize=1',
    ),
  ]);
  const ledgerData = ledger.ok ? ledger.data : null;
  const certCounts =
    certificates.ok && certificates.data !== null ? certificates.data.counts : null;
  const count = (key: string): number | null =>
    ledgerData === null ? null : (ledgerData.counts[key] ?? 0);
  const failed =
    ledgerData === null
      ? null
      : (ledgerData.counts.FAILED_RETRYABLE ?? 0) + (ledgerData.counts.FAILED_PERMANENT ?? 0);
  const waiting =
    ledgerData === null
      ? null
      : (ledgerData.counts.NOT_ANCHORED ?? 0) +
        (ledgerData.counts.PENDING ?? 0) +
        (ledgerData.counts.SUBMITTED ?? 0);

  return (
    <>
      <PageHeader
        eyebrow="National administrator"
        title="National administration"
        intro={
          <>
            Signed in as <strong>{session.username}</strong> · national administrator. National
            oversight of ledger anchoring, prototype certificates and ownership transfers.
          </>
        }
        actions={
          <>
            <Link className="button" href="/admin/blockchain">
              <Icon name="ledger" size={18} />
              Ledger anchoring
            </Link>
            <Link className="button button--secondary" href="/officer/transfers">
              Transfer queue
            </Link>
          </>
        }
      />

      <div className="stat-grid">
        <StatTile
          label="Anchored parcels"
          value={count('ANCHORED')}
          hint="Integrity record confirmed on the ledger"
          tone="positive"
          icon="ledger"
          href="/admin/blockchain"
        />
        <StatTile
          label="Awaiting anchoring"
          value={waiting}
          hint="Not anchored, pending or submitted"
          tone="attention"
          icon="ledger"
          href="/admin/blockchain"
        />
        <StatTile
          label="Anchoring failures"
          value={failed}
          hint="Retryable or permanent"
          tone="negative"
          icon="shield"
          href="/admin/blockchain"
        />
        <StatTile
          label="Issued certificates"
          value={certCounts === null ? null : (certCounts.ISSUED ?? 0)}
          hint="Current prototype certificates"
          tone="positive"
          icon="certificate"
        />
        <StatTile
          label="Transfers awaiting decision"
          value={transfers.ok && transfers.data !== null ? transfers.data.total : null}
          hint="Submitted or under review"
          tone="neutral"
          icon="transfer"
          href="/officer/transfers"
        />
      </div>

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel
            title="Development ledger"
            headingId="ledger-overview-heading"
            actions={
              <Link className="panel__link" href="/admin/blockchain">
                Open the ledger anchoring overview
              </Link>
            }
          >
            {ledgerData === null ? (
              <p className="notice notice--error" role="alert">
                Ledger status could not be loaded (HTTP {ledger.status}).
              </p>
            ) : (
              <dl className="kv">
                <KeyValue label="Reachable">
                  <StatusBadge status={ledgerData.ledger.reachable ? 'UP' : 'DOWN'} />
                </KeyValue>
                <KeyValue label="Enabled">
                  {ledgerData.ledger.enabled ? 'Yes' : 'No (FABRIC_ENABLED=false)'}
                </KeyValue>
                <KeyValue label="Channel / chaincode">
                  <code>{ledgerData.ledger.channel}</code> /{' '}
                  <code>{ledgerData.ledger.chaincode}</code>
                  {ledgerData.ledger.contractVersion !== null
                    ? ` v${ledgerData.ledger.contractVersion}`
                    : ''}
                </KeyValue>
                <KeyValue label="Detail" wide>
                  {ledgerData.ledger.detail}
                </KeyValue>
              </dl>
            )}
          </Panel>

          <Panel
            title="Access administration"
            headingId="access-heading"
            description="Accounts, realm roles, organization memberships, jurisdiction scopes and permission grants. Every change is made by the API, server-side, and audited."
            actions={
              <Link className="panel__link" href="/access/users">
                Open users and memberships
              </Link>
            }
          >
            <ul className="plain-list">
              <li>
                <Link href="/access/users">Users and memberships</Link>: enable or disable accounts,
                assign roles, add or end memberships, scopes and grants.
              </li>
              <li>
                <Link href="/access/organizations">Organizations</Link>: the synthetic national
                registry and district land offices.
              </li>
              <li>
                <Link href="/compliance/audit">Audit trail</Link> and{' '}
                <Link href="/compliance/reports">registry summary</Link>, national scope.
              </li>
            </ul>
          </Panel>

          <Panel
            title="Not yet implemented"
            headingId="planned-heading"
            description="Not available in this release. Nothing on this list is simulated."
          >
            <ul className="plain-list">
              <li>Creating Keycloak accounts from the portal (accounts come from the provisioner or self-registration)</li>
              <li>District, chiefdom and community reference-data editing</li>
              <li>Audit export</li>
            </ul>
          </Panel>
        </div>

        <div className="detail-grid__aside">
          <Panel title="Server authorisation check" headingId="authz-heading">
            {scope.ok && scope.data !== null ? (
              <>
                <p className="authz-ok">
                  <span className="badge badge--up">Confirmed</span> Access to the{' '}
                  <strong>{scope.data.area}</strong> area.
                </p>
                <p className="muted">{scope.data.note}</p>
              </>
            ) : (
              <div className="notice notice--error" role="alert">
                <strong>The API refused or could not be reached.</strong> {scope.error}
              </div>
            )}
          </Panel>
          <Panel title="Your capabilities" headingId="capabilities-heading">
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
