import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

import {
  buildAuthorizationUrl,
  createPkcePair,
  createState,
  resolveEndpoints,
} from '@/lib/auth/oidc';
import { storeLoginState } from '@/lib/auth/session';

/**
 * Begin an OIDC login.
 *
 * Generates the PKCE verifier and CSRF state server-side, stores them in an
 * httpOnly cookie, and redirects to Keycloak. The verifier never reaches
 * client-side JavaScript.
 */
export async function GET(request: NextRequest) {
  const endpoints = await resolveEndpoints();
  const { verifier, challenge } = createPkcePair();
  const state = createState();

  // Only same-origin relative paths are honoured, so the login endpoint cannot
  // be used as an open redirect.
  // Without an explicit target, /portal forwards the user to their role's
  // workspace after sign-in (land officer and district administrator to
  // /officer, national administrator to /admin).
  const requested = request.nextUrl.searchParams.get('redirectTo') ?? '/portal';
  const redirectTo = requested.startsWith('/') && !requested.startsWith('//')
    ? requested
    : '/portal';

  await storeLoginState({ state, codeVerifier: verifier, redirectTo });

  return NextResponse.redirect(
    buildAuthorizationUrl(endpoints, { state, codeChallenge: challenge }),
  );
}
