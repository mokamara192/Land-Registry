import { redirect } from 'next/navigation';

import { getLiveSession, type LiveSession } from './access';
import { PAGE_PERMISSIONS, holdsAny, type PageKey } from './permissions';
import { getSessionClaims, type SessionClaims } from './session';

/**
 * Server-side route guards for the portal.
 *
 * These are a **user-experience** control, not the security boundary. The API
 * re-checks the permission and the jurisdiction on every request, so bypassing
 * these would only produce a page whose data calls all return 403. They exist so
 * a signed-out, disabled or unpermitted user gets a sensible redirect instead of
 * a broken screen.
 *
 * PR2-M1: guards are permission-based, never role-based, and use the caller's
 * CURRENT permissions from the API (`getLiveSession`), so they agree with the API.
 */

export async function requireSession(redirectTo: string): Promise<SessionClaims> {
  const claims = await getSessionClaims();
  if (claims === null) {
    redirect(`/sign-in?redirectTo=${encodeURIComponent(redirectTo)}`);
  }
  return claims;
}

/** A live session (current permissions), redirecting when there is none usable. */
export async function requireLiveSession(redirectTo: string): Promise<LiveSession> {
  const live = await getLiveSession();
  if (live === null || live.state === 'signed_out') {
    redirect(`/sign-in?redirectTo=${encodeURIComponent(redirectTo)}`);
  }
  if (live.state === 'disabled') {
    redirect('/not-authorised?reason=account_disabled');
  }
  if (live.state === 'unavailable') {
    redirect('/not-authorised?reason=identity_unavailable');
  }
  return live;
}

/** Admit the page only if the caller currently holds one of the permissions. */
export async function requireAnyPermission(
  permissions: readonly string[],
  redirectTo: string,
): Promise<LiveSession> {
  const live = await requireLiveSession(redirectTo);
  if (!holdsAny(live.capabilities, permissions)) {
    redirect('/not-authorised?reason=permission_missing');
  }
  return live;
}

/** `requireAnyPermission` with the page's registered permission list. */
export async function requirePage(page: PageKey, redirectTo: string): Promise<LiveSession> {
  return requireAnyPermission(PAGE_PERMISSIONS[page], redirectTo);
}

export async function optionalSession(): Promise<SessionClaims | null> {
  return getSessionClaims();
}
