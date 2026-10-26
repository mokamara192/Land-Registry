import type { ReactNode } from 'react';

import type { SessionClaims } from '@/lib/auth/session';
import { roleLabel, workspaceForRoles } from '@/lib/auth/roles';

import { WorkspaceNav, type WorkspaceNavGroup } from './WorkspaceNav';

const PUBLIC_GROUP: WorkspaceNavGroup = {
  label: 'Public services',
  items: [
    { href: '/verify', label: 'Verify a certificate', icon: 'certificate' },
    { href: '/status', label: 'System status', icon: 'database' },
  ],
};

const OFFICER_GROUPS: readonly WorkspaceNavGroup[] = [
  {
    label: 'Registry work',
    items: [
      { href: '/officer', label: 'Overview', icon: 'officer' },
      {
        href: '/officer/queue',
        label: 'Review queue',
        icon: 'review',
        matches: [
          '/officer/applications/',
          '/officer/surveys/',
          '/officer/parcels/',
          '/officer/certificates/',
        ],
      },
      {
        href: '/officer/transfers',
        label: 'Ownership transfers',
        icon: 'transfer',
        matches: ['/officer/transfers/'],
      },
    ],
  },
  PUBLIC_GROUP,
];

const NATIONAL_GROUPS: readonly WorkspaceNavGroup[] = [
  {
    label: 'National administration',
    items: [
      { href: '/admin', label: 'Overview', icon: 'national' },
      {
        href: '/admin/blockchain',
        label: 'Ledger anchoring',
        icon: 'ledger',
        matches: ['/officer/parcels/', '/officer/certificates/'],
      },
      {
        href: '/officer/transfers',
        label: 'Ownership transfers',
        icon: 'transfer',
        matches: ['/officer/transfers/'],
      },
    ],
  },
  PUBLIC_GROUP,
];

function initials(session: SessionClaims): string {
  const source = session.fullName ?? session.username;
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase() || '?';
}

/**
 * Two-column staff workspace: role-aware side navigation and the page content.
 * Navigation only; it grants nothing. Renders the bare page for a session with
 * no staff workspace, whose page guard then redirects it to /not-authorised.
 */
export function WorkspaceShell({
  session,
  children,
}: {
  readonly session: SessionClaims | null;
  readonly children: ReactNode;
}) {
  const workspace = session === null ? null : workspaceForRoles(session.roles);
  if (session === null || workspace === null) {
    return <>{children}</>;
  }
  const groups = workspace === '/admin' ? NATIONAL_GROUPS : OFFICER_GROUPS;

  return (
    <div className="workspace">
      <aside className="ws-sidebar" aria-label="Workspace navigation and account">
        <div className="ws-identity">
          <span className="ws-identity__avatar" aria-hidden="true">
            {initials(session)}
          </span>
          <span className="ws-identity__text">
            <span className="ws-identity__name">{session.fullName ?? session.username}</span>
            <span className="ws-identity__role">{roleLabel(session.primaryRole)}</span>
          </span>
        </div>
        <WorkspaceNav groups={groups} />
        <p className="ws-sidebar__note">
          PROTOTYPE workspace · synthetic data only. Every action is re-authorised by the API.
        </p>
      </aside>
      <div className="ws-content">{children}</div>
    </div>
  );
}
