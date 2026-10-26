import Link from 'next/link';

import { Icon } from '@/components/landing/Icon';
import { firstParam } from '@/components/officer/ui';
import { getLiveSession } from '@/lib/auth/access';
import { workspaceForPermissions } from '@/lib/auth/permissions';
import { hasPortalRole, roleLabel } from '@/lib/auth/roles';

export const dynamic = 'force-dynamic';

/** Fixed wording per reason code; an unknown code shows the generic line. */
const REASON_TEXT: Record<string, string> = {
  permission_missing: 'Your current permissions do not include this area.',
  account_disabled:
    'Your registry account is disabled. No permission applies while it is disabled.',
  identity_unavailable:
    'The registry could not confirm your current permissions, so access was refused. Try again shortly.',
  no_workspace: 'None of your current permissions opens a portal workspace.',
};

export default async function NotAuthorisedPage({
  searchParams,
}: {
  readonly searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const reason = firstParam(params, 'reason');
  const session = await getLiveSession();
  const workspace = session === null ? null : workspaceForPermissions(session.capabilities);
  const staffWithoutMembership =
    session !== null &&
    session.state === 'ok' &&
    hasPortalRole(session.roles) &&
    session.memberships.length === 0;

  return (
    <div className="narrow refusal">
      <span className="refusal__icon" aria-hidden="true">
        <Icon name="shield" size={30} />
      </span>
      <h1 className="page-title">Not authorised</h1>
      <p className="page-intro">
        {(reason !== null ? REASON_TEXT[reason] : undefined) ??
          'Your account does not have permission to use this area.'}
      </p>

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
            {staffWithoutMembership ? (
              <p>
                A staff role grants nothing on its own. Access needs an active membership of a
                registry organization with a jurisdiction, which an administrator assigns.
              </p>
            ) : workspace === null ? (
              <p>
                The registry portal is for staff with an active membership. Citizens and surveyors
                use the SL-DLRBVP mobile application.
              </p>
            ) : (
              <p>This page needs a permission you do not hold. Your own workspace is still available.</p>
            )}
            <p className="muted">
              Access is decided by the server from your permissions and jurisdiction, not by this
              page. An administrator can change your memberships and grants.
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
