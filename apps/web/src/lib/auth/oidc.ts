import { createHash, randomBytes } from 'node:crypto';

/**
 * OIDC Authorization Code + PKCE helpers for the confidential web client.
 *
 * The code exchange happens here, on the server, using the client secret. The
 * browser never sees the secret, the code verifier, or the resulting tokens
 * (ADR-0005).
 */

export interface OidcEndpoints {
  readonly issuer: string;
  /** Browser-facing: the user's browser is redirected here. */
  readonly authorizationEndpoint: string;
  /**
   * Browser-facing value as advertised by the API. NOT used for the code
   * exchange — see `backchannelTokenEndpoint()` for why.
   */
  readonly tokenEndpoint: string;
  /** Browser-facing: the user's browser is redirected here on logout. */
  readonly endSessionEndpoint: string;
}

export interface TokenResponse {
  readonly access_token: string;
  readonly refresh_token: string;
  readonly id_token?: string;
  readonly expires_in: number;
  readonly token_type: string;
}

function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} is not set. Copy .env.example to .env and fill it in.`);
  }
  return value;
}

export function webClientId(): string {
  return process.env.KEYCLOAK_WEB_CLIENT_ID ?? 'sl-dlrbvp-web';
}

export function webClientSecret(): string {
  return requiredEnv('KEYCLOAK_WEB_CLIENT_SECRET');
}

export function publicBaseUrl(): string {
  return process.env.WEB_PUBLIC_URL ?? 'http://localhost:3000';
}

export function callbackUrl(): string {
  return `${publicBaseUrl()}/api/auth/callback`;
}

/**
 * Resolve Keycloak's endpoints from the API, which is the single source of
 * truth for OIDC configuration. Falls back to deriving them from the public
 * Keycloak URL if the API is unavailable, so login is not blocked by an
 * unrelated outage.
 */
export async function resolveEndpoints(): Promise<OidcEndpoints> {
  const apiBase = process.env.API_INTERNAL_URL ?? 'http://localhost:8000';
  try {
    const response = await fetch(`${apiBase}/api/v1/auth/config`, { cache: 'no-store' });
    if (response.ok) {
      const config = (await response.json()) as {
        issuer: string;
        authorizationEndpoint: string;
        tokenEndpoint: string;
        endSessionEndpoint: string;
      };
      return {
        issuer: config.issuer,
        authorizationEndpoint: config.authorizationEndpoint,
        tokenEndpoint: config.tokenEndpoint,
        endSessionEndpoint: config.endSessionEndpoint,
      };
    }
  } catch {
    // Fall through to the derived values below.
  }

  const base = (process.env.KEYCLOAK_PUBLIC_URL ?? 'http://localhost:8080').replace(/\/$/, '');
  const realm = process.env.KEYCLOAK_REALM ?? 'sl-dlrbvp';
  return {
    issuer: `${base}/realms/${realm}`,
    authorizationEndpoint: `${base}/realms/${realm}/protocol/openid-connect/auth`,
    tokenEndpoint: `${base}/realms/${realm}/protocol/openid-connect/token`,
    endSessionEndpoint: `${base}/realms/${realm}/protocol/openid-connect/logout`,
  };
}

/**
 * The token endpoint as reached by THIS SERVER, which is not the same URL the
 * browser uses.
 *
 * The API advertises Keycloak's public endpoints, because those are the ones a
 * browser must be redirected to. The code exchange and token refresh, however,
 * are back-channel calls made from inside the container, where
 * `http://localhost:8080` is the container's own loopback interface and nothing
 * is listening on it. Using the advertised public URL therefore made every
 * exchange fail with a connection error, which surfaced as `exchange_failed`.
 *
 * Keycloak runs with KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true precisely so it can
 * be reached on the internal hostname while still minting tokens whose `iss` is
 * the public issuer, which is what the API validates against.
 *
 * Falls back to the public URL so that running the portal directly on the host
 * (where localhost:8080 does reach Keycloak) still works.
 */
export function backchannelTokenEndpoint(): string {
  const base = (
    process.env.KEYCLOAK_INTERNAL_URL ??
    process.env.KEYCLOAK_PUBLIC_URL ??
    'http://localhost:8080'
  ).replace(/\/$/, '');
  const realm = process.env.KEYCLOAK_REALM ?? 'sl-dlrbvp';
  return `${base}/realms/${realm}/protocol/openid-connect/token`;
}

/** PKCE: a high-entropy verifier and its S256 challenge. */
export function createPkcePair(): { verifier: string; challenge: string } {
  const verifier = randomBytes(48).toString('base64url');
  const challenge = createHash('sha256').update(verifier).digest('base64url');
  return { verifier, challenge };
}

export function createState(): string {
  return randomBytes(24).toString('base64url');
}

export function buildAuthorizationUrl(
  endpoints: OidcEndpoints,
  params: { state: string; codeChallenge: string },
): string {
  const url = new URL(endpoints.authorizationEndpoint);
  url.searchParams.set('client_id', webClientId());
  url.searchParams.set('redirect_uri', callbackUrl());
  url.searchParams.set('response_type', 'code');
  url.searchParams.set('scope', 'openid profile email');
  url.searchParams.set('state', params.state);
  url.searchParams.set('code_challenge', params.codeChallenge);
  url.searchParams.set('code_challenge_method', 'S256');
  return url.toString();
}

/** Exchange the authorization code for tokens, server-side. */
export async function exchangeCode(
  code: string,
  codeVerifier: string,
): Promise<TokenResponse> {
  const response = await fetch(backchannelTokenEndpoint(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    cache: 'no-store',
    body: new URLSearchParams({
      grant_type: 'authorization_code',
      client_id: webClientId(),
      client_secret: webClientSecret(),
      code,
      redirect_uri: callbackUrl(),
      code_verifier: codeVerifier,
    }),
  });

  if (!response.ok) {
    // The upstream body can contain detail we do not want to surface.
    throw new Error(`Token exchange failed with status ${response.status}.`);
  }
  return (await response.json()) as TokenResponse;
}

/** Refresh an access token. Rotation is enabled, so the refresh token changes. */
export async function refreshTokens(refreshToken: string): Promise<TokenResponse> {
  const response = await fetch(backchannelTokenEndpoint(), {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    cache: 'no-store',
    body: new URLSearchParams({
      grant_type: 'refresh_token',
      client_id: webClientId(),
      client_secret: webClientSecret(),
      refresh_token: refreshToken,
    }),
  });

  if (!response.ok) {
    throw new Error(`Token refresh failed with status ${response.status}.`);
  }
  return (await response.json()) as TokenResponse;
}

/** RP-initiated logout, so the Keycloak session ends too, not just ours. */
export function buildLogoutUrl(
  endpoints: OidcEndpoints,
  idToken: string | null,
): string {
  const url = new URL(endpoints.endSessionEndpoint);
  url.searchParams.set('client_id', webClientId());
  url.searchParams.set('post_logout_redirect_uri', publicBaseUrl());
  if (idToken !== null) {
    url.searchParams.set('id_token_hint', idToken);
  }
  return url.toString();
}
