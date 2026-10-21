import { redirect } from 'next/navigation';

import { getSessionClaims, type SessionClaims } from './session';

/**
 * Server-side route guards for the portal.
 *
 * These are a **user-experience** control, not the security boundary. The API
 * re-checks the role on every request, so bypassing these would only produce a
 * page whose data calls all return 403. They exist so a signed-out or
 * wrong-role user gets a sensible redirect instead of a broken screen.
 */

export async function requireSession(redirectTo: string): Promise<SessionClaims> {
  const claims = await getSessionClaims();
  if (claims === null) {
    redirect(`/sign-in?redirectTo=${encodeURIComponent(redirectTo)}`);
  }
  return claims;
}

export async function requireAnyRole(
  roles: readonly string[],
  redirectTo: string,
): Promise<SessionClaims> {
  const claims = await requireSession(redirectTo);
  if (!roles.some((role) => claims.roles.includes(role))) {
    redirect('/not-authorised');
  }
  return claims;
}

export async function optionalSession(): Promise<SessionClaims | null> {
  return getSessionClaims();
}
