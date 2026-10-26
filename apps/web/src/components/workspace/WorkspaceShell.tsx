import type { ReactNode } from 'react';

import type { LiveSession } from '@/lib/auth/access';
import { navGroupsFor } from '@/lib/auth/permissions';
import { roleLabel } from '@/lib/auth/roles';

import { WorkspaceNav, type WorkspaceNavGroup } from './WorkspaceNav';

const PUBLIC_GROUP: WorkspaceNavGroup = {
  label: 'Public services',
  items: [
    { href: '/verify', label: 'Verify a certificate', icon: 'certificate' },
    { href: '/status', label: 'System status', icon: 'database' },
  ],
};

function initials(session: LiveSession): string {
  const source = session.fullName ?? session.username;
  const parts = source.split(/[\s._-]+/).filter(Boolean);
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase() || '?';
}

/** "WAU land office" style summary of the caller's active memberships. */
function membershipLine(session: LiveSession): string | null {
  if (session.memberships.length === 0) {
    return null;
  }
  const scopes = new Set<string>();
  for (const membership of session.memberships) {
    for (const scope of membership.scopes) {
      scopes.add(scope.replace(/^DISTRICT:/, ''));
    }
  }
  return scopes.size === 0 ? null : `Jurisdiction: ${[...scopes].sort().join(', ')}`;
}

/**
 * Two-column staff workspace: permission-built side navigation and the page content.
 * Navigation only; it grants nothing. The groups come from the caller's CURRENT
 * permissions (PR2-M1), the same list every page guard uses. A session with no
 * staff permission gets the bare page, whose guard then redirects to /not-authorised.
 */
export function WorkspaceShell({
  session,
  children,
}: {
  readonly session: LiveSession | null;
  readonly children: ReactNode;
}) {
  const groups = session === null ? [] : navGroupsFor(session.capabilities);
  if (session === null || groups.length === 0) {
    return <>{children}</>;
  }
  const jurisdiction = membershipLine(session);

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
            {jurisdiction !== null ? (
              <span className="ws-identity__role">{jurisdiction}</span>
            ) : null}
          </span>
        </div>
        <WorkspaceNav groups={[...groups, PUBLIC_GROUP]} />
        <p className="ws-sidebar__note">
          PROTOTYPE workspace · synthetic data only. Every action is re-authorised by the API
          against your permissions and jurisdiction.
        </p>
      </aside>
      <div className="ws-content">{children}</div>
    </div>
  );
}
