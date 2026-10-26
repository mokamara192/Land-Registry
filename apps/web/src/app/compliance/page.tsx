import Link from 'next/link';

import { Icon } from '@/components/landing/Icon';
import { PageHeader } from '@/components/workspace/PageHeader';
import { EmptyState, Panel } from '@/components/workspace/Panel';
import { requirePage } from '@/lib/auth/guard';
import {
  AUDIT_PERMISSIONS,
  COMPLIANCE_MODULE_PERMISSIONS,
  REPORT_PERMISSIONS,
  holdsAny,
} from '@/lib/auth/permissions';
import { roleLabel } from '@/lib/auth/roles';

export const dynamic = 'force-dynamic';

/** Modular permissions whose workflows are planned for later PR2 milestones. */
const NOT_YET_IMPLEMENTED: Record<string, string> = {
  'investigation:export': 'Investigation export',
  'dispute:read': 'Dispute register (read)',
  'dispute:manage': 'Dispute management',
  'restriction:manage': 'Restrictions and cautions',
  'objection:review': 'Objection review',
  'valuation:manage': 'Valuation',
  'fee:assess': 'Fee assessment',
  'payment:verify': 'Payment verification',
  'receipt:manage': 'Receipts',
  'compliance:review': 'Compliance review cases',
};

/**
 * Legal, finance and compliance overview (PR2-M1).
 *
 * Shows which of the individually granted permissions the caller holds right now.
 * Only the audit trail and the registry summary exist in this milestone; every other
 * permission is listed as not implemented, never simulated.
 */
export default async function CompliancePage() {
  const session = await requirePage('complianceOverview', '/compliance');
  const held = COMPLIANCE_MODULE_PERMISSIONS.filter((p) => session.capabilities.includes(p));
  const canAudit = holdsAny(session.capabilities, AUDIT_PERMISSIONS);
  const canReport = holdsAny(session.capabilities, REPORT_PERMISSIONS);
  const scopes = [
    ...new Set(session.memberships.flatMap((m) => m.scopes.map((s) => s.replace(/^DISTRICT:/, '')))),
  ].sort();

  return (
    <>
      <PageHeader
        eyebrow={roleLabel(session.primaryRole)}
        title="Compliance workspace"
        intro={
          <>
            Signed in as <strong>{session.username}</strong>
            {scopes.length > 0 ? <> · jurisdiction {scopes.join(', ')}</> : null}. Each permission
            here is granted individually and applies only inside your jurisdiction.
          </>
        }
        actions={
          <>
            {canAudit ? (
              <Link className="button" href="/compliance/audit">
                <Icon name="eye" size={18} />
                Audit trail
              </Link>
            ) : null}
            {canReport ? (
              <Link className="button button--secondary" href="/compliance/reports">
                Registry summary
              </Link>
            ) : null}
          </>
        }
      />

      <div className="detail-grid">
        <div className="detail-grid__main">
          <Panel
            title="Available in this release"
            headingId="available-heading"
            description="Read-only views. Each search and report is itself written to the audit trail."
          >
            <ul className="plain-list">
              <li>
                {canAudit ? (
                  <Link href="/compliance/audit">Audit trail search</Link>
                ) : (
                  <span className="muted">Audit trail search</span>
                )}{' '}
                — needs <code>audit:read</code> (or a district or national audit permission).
                {canAudit ? '' : ' Not granted to you.'}
              </li>
              <li>
                {canReport ? (
                  <Link href="/compliance/reports">Registry summary</Link>
                ) : (
                  <span className="muted">Registry summary</span>
                )}{' '}
                — needs <code>report:read</code> (or a district or national report permission).
                {canReport ? '' : ' Not granted to you.'}
              </li>
            </ul>
          </Panel>
          <Panel
            title="Not yet implemented"
            headingId="planned-heading"
            description="These permissions can already be granted and are enforced by the API, but their workflows arrive in later PR2 milestones. Nothing here is simulated."
          >
            <ul className="plain-list">
              {Object.entries(NOT_YET_IMPLEMENTED).map(([permission, label]) => (
                <li key={permission}>
                  {label} (<code>{permission}</code>)
                  {session.capabilities.includes(permission) ? ' · granted to you' : ''}
                </li>
              ))}
            </ul>
          </Panel>
        </div>
        <div className="detail-grid__aside">
          <Panel title="Your modular permissions" headingId="held-heading">
            {held.length === 0 ? (
              <EmptyState>No modular permission is granted to you.</EmptyState>
            ) : (
              <ul className="chip-list">
                {held.map((p) => (
                  <li key={p}>
                    <code>{p}</code>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
