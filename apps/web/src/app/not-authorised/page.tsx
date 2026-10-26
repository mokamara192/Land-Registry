import Link from 'next/link';

import { Icon } from '@/components/landing/Icon';
import { optionalSession } from '@/lib/auth/guard';
import { roleLabel, workspaceForRoles } from '@/lib/auth/roles';

export const dynamic = 'force-dynamic';

export default async function NotAuthorisedPage() {
  const session = await optionalSession();
  const workspace = session === null ? null : workspaceForRoles(session.roles);

  return (
    <div className="narrow refusal">
      <span className="refusal__icon" aria-hidden="true">
        <Icon name="shield" size={30} />
      </span>
      <h1 className="page-title">Not authorised</h1>
      <p className="page-intro">Your account does not have permission to use this area.</p>

      <div className="card">
        <h2>What this means</h2>
        {session === null ? (
          <p>You are not signed in.</p>
        ) : (
          <>
            <p>
              You are signed in as <strong>{session.username}</strong> with{' '}
              {session.roles.length === 0 ? (
                <>no application role</>
              ) : (
                <>
                  the role{session.roles.length > 1 ? 's' : ''}{' '}
                  <strong>{session.roles.map((r) => roleLabel(r)).join(', ')}</strong>
                </>
              )}
              .
            </p>
            {workspace === null ? (
              <p>
                The registry portal is for land officers, district administrators and national
                administrators. Citizens and surveyors use the SL-DLRBVP mobile application.
              </p>
            ) : (
              <p>This page belongs to a different role. Your own workspace is still available.</p>
            )}
            <p className="muted">
              Access is decided by the server, not by this page. A national administrator can change
              your role assignment.
            </p>
          </>
        )}
      </div>

      <p className="link-row">
        {workspace !== null && (
          <a className="button" href={workspace}>
            Go to my workspace
          </a>
        )}
        <Link className="button button--secondary" href="/">
          Return to the start page
        </Link>
        {session !== null && (
          <a className="button button--secondary" href="/api/auth/logout">
            Sign out
          </a>
        )}
      </p>
    </div>
  );
}
