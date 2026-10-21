import Link from 'next/link';

import { optionalSession } from '@/lib/auth/guard';

export const dynamic = 'force-dynamic';

export default async function NotAuthorisedPage() {
  const session = await optionalSession();

  return (
    <>
      <h1 className="page-title">Not authorised</h1>
      <p className="page-intro">
        Your account does not have permission to use this area.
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
                  <strong>{session.roles.join(', ')}</strong>
                </>
              )}
              .
            </p>
            <p>
              Access is decided by the server, not by this page. A national administrator can
              change your role assignment.
            </p>
          </>
        )}
      </div>

      <p>
        <Link href="/">Return to the start page</Link>
        {session !== null && (
          <>
            {' · '}
            <a href="/api/auth/logout">Sign out</a>
          </>
        )}
      </p>
    </>
  );
}
