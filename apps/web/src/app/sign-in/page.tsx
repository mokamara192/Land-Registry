import Link from 'next/link';

import { optionalSession } from '@/lib/auth/guard';

const ERROR_MESSAGES: Record<string, string> = {
  provider: 'The identity provider refused the sign-in request.',
  state_missing: 'The sign-in attempt expired. Please try again.',
  state_mismatch: 'The sign-in request could not be verified. Please try again.',
  exchange_failed: 'Sign-in could not be completed. Please try again.',
  identity_unavailable: 'Signed in, but the service could not confirm your identity.',
};

export const dynamic = 'force-dynamic';

export default async function SignInPage({
  searchParams,
}: {
  readonly searchParams: Promise<{ readonly error?: string; readonly redirectTo?: string }>;
}) {
  const params = await searchParams;
  const session = await optionalSession();
  const target = params.redirectTo ?? '/officer';
  const errorMessage = params.error ? ERROR_MESSAGES[params.error] : null;

  return (
    <>
      <h1 className="page-title">Sign in</h1>
      <p className="page-intro">
        Officers and administrators sign in with their SL-DLRBVP account. Citizens and
        surveyors use the mobile application.
      </p>

      {errorMessage !== null && (
        <div className="notice notice--error" role="alert">
          <strong>Sign-in failed.</strong> {errorMessage}
        </div>
      )}

      {session !== null ? (
        <div className="card">
          <h2>Already signed in</h2>
          <p>
            You are signed in as <strong>{session.username}</strong>
            {session.primaryRole !== null && <> ({session.primaryRole.replace('_', ' ')})</>}.
          </p>
          <p>
            <Link href="/officer">Continue to the officer portal</Link> ·{' '}
            <a href="/api/auth/logout">Sign out</a>
          </p>
        </div>
      ) : (
        <div className="card">
          <h2>SL-DLRBVP account</h2>
          <p>
            You will be redirected to the identity provider. This prototype uses OpenID
            Connect with PKCE; the portal exchanges the authorisation code on the server, so
            your session token is never exposed to the browser.
          </p>
          <p>
            <a className="button" href={`/api/auth/login?redirectTo=${encodeURIComponent(target)}`}>
              Sign in
            </a>
          </p>
        </div>
      )}

      <div className="notice">
        <strong>Prototype accounts.</strong> All accounts in this system are synthetic. See{' '}
        <code>infrastructure/docker/keycloak/README.md</code> for the test users created for
        this milestone and <code>.env</code> for their shared password.
      </div>
    </>
  );
}
