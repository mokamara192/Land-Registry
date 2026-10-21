import { NextResponse } from 'next/server';

import { buildLogoutUrl, publicBaseUrl, resolveEndpoints } from '@/lib/auth/oidc';
import { destroySession } from '@/lib/auth/session';

/**
 * Sign out.
 *
 * Clears the local session and then performs RP-initiated logout at Keycloak,
 * so the identity provider session ends too. Clearing only the local cookie
 * would leave the user silently signed in at Keycloak, and the next login would
 * complete without a password prompt.
 */
export async function GET() {
  const tokens = await destroySession();
  try {
    const endpoints = await resolveEndpoints();
    return NextResponse.redirect(buildLogoutUrl(endpoints, tokens?.idToken ?? null));
  } catch {
    return NextResponse.redirect(publicBaseUrl());
  }
}

export async function POST() {
  return GET();
}
