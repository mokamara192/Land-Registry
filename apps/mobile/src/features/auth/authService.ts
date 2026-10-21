import {
  authorize,
  logout as endSession,
  refresh,
  type AuthConfiguration,
} from 'react-native-app-auth';

import { secureStore } from '../../native/secureStore';
import { env } from '../../config/env';

/**
 * OIDC Authorization Code + PKCE for the mobile app (ADR-0005).
 *
 * Public client, no secret. Access and refresh tokens live in the OS
 * keystore/keychain, never in AsyncStorage.
 *
 * Refresh is single-flight: Keycloak has refresh-token rotation enabled with
 * `refreshTokenMaxReuse: 0`, so two concurrent refreshes would race and the
 * loser's token would invalidate the whole session. Every caller therefore
 * awaits the same in-flight promise.
 *
 * Platform-independent: this is shared TypeScript with no `Platform.OS`
 * branching, so its logic is unit-testable without a device (ADR-0011).
 */

const ACCESS_TOKEN_KEY = 'oidc.accessToken';
const REFRESH_TOKEN_KEY = 'oidc.refreshToken';
const ID_TOKEN_KEY = 'oidc.idToken';
const EXPIRY_KEY = 'oidc.accessTokenExpiresAt';

/** Refresh this far ahead of expiry rather than waiting for a 401. */
const REFRESH_SKEW_MS = 30_000;

export interface AuthTokens {
  readonly accessToken: string;
  readonly refreshToken: string;
  readonly idToken: string | null;
  readonly accessTokenExpiresAt: number;
}

export interface DiscoveredConfig {
  readonly issuer: string;
  readonly realm: string;
  readonly mobileClientId: string;
}

/**
 * Fetch OIDC parameters from our API rather than hard-coding them.
 *
 * The API is the single source of truth for realm and client configuration, so
 * changing the realm does not require shipping a new app build.
 */
export async function discoverConfig(fetchImpl: typeof fetch = fetch): Promise<DiscoveredConfig> {
  const response = await fetchImpl(`${env.apiBaseUrl}/api/v1/auth/config`, {
    headers: { Accept: 'application/json' },
  });
  if (!response.ok) {
    throw new Error(`Could not load authentication configuration (${response.status}).`);
  }
  const body = (await response.json()) as {
    issuer: string;
    realm: string;
    mobileClientId: string;
  };
  return { issuer: body.issuer, realm: body.realm, mobileClientId: body.mobileClientId };
}

export function buildAuthConfiguration(discovered: DiscoveredConfig): AuthConfiguration {
  return {
    issuer: discovered.issuer,
    clientId: discovered.mobileClientId,
    // Must match a redirect URI registered on the Keycloak client.
    redirectUrl: 'sldlrbvp://oauth2redirect',
    scopes: ['openid', 'profile', 'email'],
    // PKCE is on by default in react-native-app-auth; stated explicitly because
    // the Keycloak client requires S256 and silence here would hide that.
    usePKCE: true,
    // The library uses the system browser (SFSafariViewController on iOS,
    // Chrome Custom Tabs on Android) rather than a WebView, so the user never
    // types credentials into a surface this app controls.
  };
}

// ---------------------------------------------------------------------------
// Token storage
// ---------------------------------------------------------------------------
export async function storeTokens(tokens: AuthTokens): Promise<void> {
  await secureStore.set(ACCESS_TOKEN_KEY, tokens.accessToken);
  await secureStore.set(REFRESH_TOKEN_KEY, tokens.refreshToken);
  await secureStore.set(EXPIRY_KEY, String(tokens.accessTokenExpiresAt));
  if (tokens.idToken !== null) {
    await secureStore.set(ID_TOKEN_KEY, tokens.idToken);
  }
}

export async function loadTokens(): Promise<AuthTokens | null> {
  const [accessToken, refreshToken, expiry, idToken] = await Promise.all([
    secureStore.get(ACCESS_TOKEN_KEY),
    secureStore.get(REFRESH_TOKEN_KEY),
    secureStore.get(EXPIRY_KEY),
    secureStore.get(ID_TOKEN_KEY),
  ]);
  if (accessToken === null || refreshToken === null) {
    return null;
  }
  return {
    accessToken,
    refreshToken,
    idToken,
    accessTokenExpiresAt: Number(expiry ?? 0),
  };
}

export async function clearTokens(): Promise<void> {
  await Promise.all([
    secureStore.remove(ACCESS_TOKEN_KEY),
    secureStore.remove(REFRESH_TOKEN_KEY),
    secureStore.remove(EXPIRY_KEY),
    secureStore.remove(ID_TOKEN_KEY),
  ]);
}

// ---------------------------------------------------------------------------
// Provider response normalisation
// ---------------------------------------------------------------------------

/**
 * The token fields the native AppAuth layer can actually hand back.
 *
 * `react-native-app-auth` declares `idToken` as an always-present `string`, but
 * the native SDKs pass through whatever the token endpoint returned, and OIDC
 * does not require an ID token in a refresh response (OIDC Core §12.2) nor a
 * new refresh token when rotation is off. The library's own `RefreshResult`
 * already admits `refreshToken: string | null`.
 *
 * This is the single boundary where provider output is treated as untrusted
 * and normalised. Both `AuthorizeResult` and `RefreshResult` are assignable to
 * it without a cast. `AuthTokens`, the type the rest of the app relies on, is
 * NOT widened: it still promises a `string` refresh token and a
 * `string | null` ID token.
 */
export interface ProviderTokenResponse {
  readonly accessToken: string;
  readonly accessTokenExpirationDate: string;
  readonly refreshToken?: string | null | undefined;
  readonly idToken?: string | null | undefined;
}

/** What survives from the current session when the provider omits a field. */
export type RetainedTokens = Pick<AuthTokens, 'refreshToken' | 'idToken'>;

/**
 * Convert a provider response into stored tokens.
 *
 * With `previous` (a refresh), an omitted refresh or ID token keeps the
 * existing one rather than storing `undefined`. Without it (a fresh sign-in),
 * an omitted refresh token is an error: a session that cannot be refreshed
 * would silently end at first expiry, so it is refused up front.
 */
export function toAuthTokens(
  result: ProviderTokenResponse,
  previous: RetainedTokens | null,
): AuthTokens {
  const refreshToken = result.refreshToken ?? previous?.refreshToken ?? null;
  if (refreshToken === null || refreshToken === '') {
    throw new Error('The identity provider returned no refresh token.');
  }
  return {
    accessToken: result.accessToken,
    refreshToken,
    idToken: result.idToken ?? previous?.idToken ?? null,
    accessTokenExpiresAt: new Date(result.accessTokenExpirationDate).getTime(),
  };
}

// ---------------------------------------------------------------------------
// Flows
// ---------------------------------------------------------------------------
export async function signIn(): Promise<AuthTokens> {
  const discovered = await discoverConfig();
  const result = await authorize(buildAuthConfiguration(discovered));
  const tokens = toAuthTokens(result, null);
  await storeTokens(tokens);
  return tokens;
}

let inFlightRefresh: Promise<AuthTokens | null> | null = null;

/**
 * Return a usable access token, refreshing if it is at or near expiry.
 * Returns null when there is no session or the refresh failed.
 */
export async function getValidAccessToken(): Promise<string | null> {
  const tokens = await loadTokens();
  if (tokens === null) {
    return null;
  }

  if (Date.now() < tokens.accessTokenExpiresAt - REFRESH_SKEW_MS) {
    return tokens.accessToken;
  }

  if (inFlightRefresh === null) {
    inFlightRefresh = (async () => {
      try {
        const discovered = await discoverConfig();
        const result = await refresh(buildAuthConfiguration(discovered), {
          refreshToken: tokens.refreshToken,
        });
        // Rotation is enabled, so a new refresh token usually comes back. If
        // it does not, toAuthTokens keeps the existing one.
        const next = toAuthTokens(result, tokens);
        await storeTokens(next);
        return next;
      } catch {
        // The session is over. Clear it so the UI returns to sign-in rather
        // than retrying with a token that will never work again.
        await clearTokens();
        return null;
      } finally {
        inFlightRefresh = null;
      }
    })();
  }

  const refreshed = await inFlightRefresh;
  return refreshed?.accessToken ?? null;
}

export async function signOut(): Promise<void> {
  const tokens = await loadTokens();
  await clearTokens();
  if (tokens === null || tokens.idToken === null) {
    // Nothing to tell the provider about, and local tokens are already gone.
    return;
  }
  try {
    const discovered = await discoverConfig();
    await endSession(buildAuthConfiguration(discovered), {
      idToken: tokens.idToken,
      postLogoutRedirectUrl: 'sldlrbvp://oauth2redirect',
    });
  } catch {
    // Local tokens are already cleared, which is the part that matters for this
    // device. A failed provider logout must not strand the user signed in here.
  }
}
