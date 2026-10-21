import { NextResponse } from 'next/server';
import type { NextRequest } from 'next/server';

import { exchangeCode, publicBaseUrl } from '@/lib/auth/oidc';
import { consumeLoginState, createSession } from '@/lib/auth/session';

interface MeResponse {
  readonly subject: string;
  readonly username: string;
  readonly fullName: string | null;
  readonly email: string | null;
  readonly roles: readonly string[];
  readonly primaryRole: string | null;
  readonly capabilities: readonly string[];
}

/**
 * OIDC callback.
 *
 * Exchanges the authorization code for tokens server-side, then asks the API
 * who the user is. The API's answer is authoritative: the portal does not
 * decode the token itself, so there is exactly one place where roles and
 * capabilities are decided.
 */
export async function GET(request: NextRequest) {
  const base = publicBaseUrl();
  const code = request.nextUrl.searchParams.get('code');
  const state = request.nextUrl.searchParams.get('state');
  const error = request.nextUrl.searchParams.get('error');

  if (error) {
    return NextResponse.redirect(`${base}/sign-in?error=provider`);
  }

  const loginState = await consumeLoginState();
  if (loginState === null || !code || !state) {
    return NextResponse.redirect(`${base}/sign-in?error=state_missing`);
  }

  // CSRF: the state returned by Keycloak must match the one we issued.
  if (state !== loginState.state) {
    return NextResponse.redirect(`${base}/sign-in?error=state_mismatch`);
  }

  try {
    const tokens = await exchangeCode(code, loginState.codeVerifier);

    const apiBase = process.env.API_INTERNAL_URL ?? 'http://localhost:8000';
    const meResponse = await fetch(`${apiBase}/api/v1/me`, {
      headers: { Authorization: `Bearer ${tokens.access_token}` },
      cache: 'no-store',
    });

    if (!meResponse.ok) {
      return NextResponse.redirect(`${base}/sign-in?error=identity_unavailable`);
    }

    const me = (await meResponse.json()) as MeResponse;

    await createSession(
      {
        subject: me.subject,
        username: me.username,
        fullName: me.fullName,
        email: me.email,
        roles: me.roles,
        primaryRole: me.primaryRole,
        capabilities: me.capabilities,
      },
      {
        accessToken: tokens.access_token,
        refreshToken: tokens.refresh_token,
        accessTokenExpiresAt: Date.now() + tokens.expires_in * 1000,
        idToken: tokens.id_token ?? null,
      },
    );

    return NextResponse.redirect(`${base}${loginState.redirectTo}`);
  } catch {
    // Never surface the upstream error text to the browser.
    return NextResponse.redirect(`${base}/sign-in?error=exchange_failed`);
  }
}
