/**
 * Shared auth-logic tests (ADR-0011 constraint 6).
 *
 * These run without a device or simulator, which is how iOS correctness is
 * argued while Android is the hands-on validation platform. They are not a
 * substitute for the iOS device smoke test.
 *
 * The native modules are mocked because they are OS adapters with no business
 * logic. What is under test is the logic that sits above them: token storage
 * shape, expiry handling and single-flight refresh.
 */

// Jest forbids a mock factory from closing over outer variables, so each mock
// owns its own state and exposes it for the test to reach.
jest.mock('react-native-keychain', () => {
  const store = new Map<string, string>();
  return {
    __store: store,
    ACCESSIBLE: { WHEN_UNLOCKED_THIS_DEVICE_ONLY: 'WhenUnlockedThisDeviceOnly' },
    setGenericPassword: async (_key: string, value: string, options: { service: string }) => {
      store.set(options.service, value);
      return true;
    },
    getGenericPassword: async (options: { service: string }) => {
      const value = store.get(options.service);
      return value === undefined
        ? false
        : { username: 'k', password: value, service: options.service };
    },
    resetGenericPassword: async (options: { service: string }) => {
      store.delete(options.service);
      return true;
    },
  };
});

jest.mock('react-native-app-auth', () => ({
  authorize: jest.fn(),
  refresh: jest.fn(),
  logout: jest.fn(),
}));

import { authorize, logout, refresh } from 'react-native-app-auth';
import type { AuthorizeResult, RefreshResult } from 'react-native-app-auth';

import { secureStore } from '../src/native/secureStore';
import {
  buildAuthConfiguration,
  clearTokens,
  discoverConfig,
  getValidAccessToken,
  loadTokens,
  signIn,
  signOut,
  storeTokens,
  toAuthTokens,
  type AuthTokens,
} from '../src/features/auth/authService';

/** Shape of the keychain mock above, so the test can reach its backing store. */
interface KeychainMock {
  readonly __store: Map<string, string>;
}

// Typed accessors rather than casts: `requireMock` returns the mock factory's
// module, and `jest.mocked` re-types an auto-mocked function as a jest.Mock
// while keeping the library's real parameter and return types.
const keychainStore = jest.requireMock<KeychainMock>('react-native-keychain').__store;
const mockAuthorize = jest.mocked(authorize);
const mockRefresh = jest.mocked(refresh);
const mockLogout = jest.mocked(logout);

const DISCOVERED = {
  issuer: 'http://localhost:8080/realms/sl-dlrbvp',
  realm: 'sl-dlrbvp',
  mobileClientId: 'sl-dlrbvp-mobile',
};

/** A genuine fetch `Response` (Node global), so no partial-object cast is needed. */
function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function discoveryResponse(): Response {
  return jsonResponse(200, DISCOVERED);
}

/** A typed fetch double; assignable to `typeof fetch` without a cast. */
type FetchMock = jest.Mock<Promise<Response>, Parameters<typeof fetch>>;

/** Factory for a fetch double that always answers with `respond()`. */
function fetchReturning(respond: () => Response): FetchMock {
  return jest.fn<Promise<Response>, Parameters<typeof fetch>>(async () => respond());
}

/**
 * Builders for the identity provider's result shapes.
 *
 * react-native-app-auth declares every field as required, so a partial literal
 * does not type-check. Building from a complete default and overriding keeps
 * each test focused on the one field it is actually about.
 */
function refreshResult(overrides: Partial<RefreshResult> = {}): RefreshResult {
  return {
    accessToken: 'fresh',
    refreshToken: 'rotated',
    idToken: 'id',
    tokenType: 'Bearer',
    accessTokenExpirationDate: new Date(Date.now() + 900_000).toISOString(),
    ...overrides,
  };
}

function authorizeResult(overrides: Partial<AuthorizeResult> = {}): AuthorizeResult {
  return {
    accessToken: 'new-access',
    refreshToken: 'new-refresh',
    idToken: 'new-id',
    tokenType: 'Bearer',
    scopes: ['openid', 'profile', 'email'],
    authorizationCode: 'authorization-code',
    accessTokenExpirationDate: new Date(Date.now() + 900_000).toISOString(),
    ...overrides,
  };
}

/** A stored session in the shape `AuthTokens` promises. */
function storedSession(overrides: Partial<AuthTokens> = {}): AuthTokens {
  return {
    accessToken: 'stale',
    refreshToken: 'old',
    idToken: null,
    accessTokenExpiresAt: Date.now() + 1_000,
    ...overrides,
  };
}

beforeEach(() => {
  keychainStore.clear();
  mockAuthorize.mockReset();
  mockRefresh.mockReset();
  mockLogout.mockReset();
  globalThis.fetch = fetchReturning(discoveryResponse);
});

describe('toAuthTokens (provider response normalisation)', () => {
  // These cover the absence cases react-native-app-auth's declarations cannot
  // express, without casting: `toAuthTokens` accepts the wider provider shape
  // at the boundary, while `AuthTokens` stays strict.
  const expiry = new Date(Date.now() + 900_000).toISOString();

  it('keeps the existing refresh token when the provider returns none', () => {
    const next = toAuthTokens(
      { accessToken: 'fresh', accessTokenExpirationDate: expiry, refreshToken: null },
      { refreshToken: 'keep-me', idToken: 'old-id' },
    );
    expect(next.refreshToken).toBe('keep-me');
  });

  it('keeps the existing ID token when a refresh response omits it', () => {
    const next = toAuthTokens(
      { accessToken: 'fresh', accessTokenExpirationDate: expiry, refreshToken: 'r2' },
      { refreshToken: 'r1', idToken: 'old-id' },
    );
    expect(next.idToken).toBe('old-id');
  });

  it('records a null ID token as null, never undefined', () => {
    const next = toAuthTokens(
      { accessToken: 'a', accessTokenExpirationDate: expiry, refreshToken: 'r', idToken: null },
      null,
    );
    expect(next.idToken).toBeNull();
  });

  it('prefers a rotated refresh token over the existing one', () => {
    const next = toAuthTokens(
      { accessToken: 'a', accessTokenExpirationDate: expiry, refreshToken: 'rotated' },
      { refreshToken: 'old', idToken: null },
    );
    expect(next.refreshToken).toBe('rotated');
  });

  it('refuses a fresh sign-in that returned no refresh token', () => {
    expect(() =>
      toAuthTokens(
        { accessToken: 'a', accessTokenExpirationDate: expiry, refreshToken: null },
        null,
      ),
    ).toThrow(/no refresh token/i);
  });

  it('converts the expiry to epoch milliseconds', () => {
    const next = toAuthTokens(
      { accessToken: 'a', accessTokenExpirationDate: expiry, refreshToken: 'r' },
      null,
    );
    expect(next.accessTokenExpiresAt).toBe(new Date(expiry).getTime());
  });
});

describe('discoverConfig', () => {
  it('reads OIDC parameters from the API rather than hard-coding them', async () => {
    const config = await discoverConfig();
    expect(config.mobileClientId).toBe('sl-dlrbvp-mobile');
    expect(config.issuer).toContain('/realms/sl-dlrbvp');
  });

  it('fails clearly when the API cannot supply configuration', async () => {
    const failing = fetchReturning(() => jsonResponse(503, { error: {} }));
    await expect(discoverConfig(failing)).rejects.toThrow(/authentication configuration/i);
  });
});

describe('buildAuthConfiguration', () => {
  it('requires PKCE', () => {
    expect(buildAuthConfiguration(DISCOVERED).usePKCE).toBe(true);
  });

  it('uses the registered custom redirect scheme', () => {
    // Must match the Android intent filter and the iOS CFBundleURLTypes entry.
    expect(buildAuthConfiguration(DISCOVERED).redirectUrl).toBe('sldlrbvp://oauth2redirect');
  });

  it('requests the scopes the API needs for role claims', () => {
    expect(buildAuthConfiguration(DISCOVERED).scopes).toEqual(['openid', 'profile', 'email']);
  });

  it('carries no client secret', () => {
    // A public client must never embed a secret in a shipped binary.
    expect(JSON.stringify(buildAuthConfiguration(DISCOVERED))).not.toMatch(/secret/i);
  });
});

describe('token storage', () => {
  it('round-trips tokens through the secure store', async () => {
    await storeTokens({
      accessToken: 'access-1',
      refreshToken: 'refresh-1',
      idToken: 'id-1',
      accessTokenExpiresAt: 1_800_000_000_000,
    });
    const loaded = await loadTokens();
    expect(loaded).toEqual({
      accessToken: 'access-1',
      refreshToken: 'refresh-1',
      idToken: 'id-1',
      accessTokenExpiresAt: 1_800_000_000_000,
    });
  });

  it('returns null when nothing is stored', async () => {
    expect(await loadTokens()).toBeNull();
  });

  it('clears every stored token', async () => {
    await storeTokens({
      accessToken: 'a',
      refreshToken: 'r',
      idToken: 'i',
      accessTokenExpiresAt: Date.now() + 60_000,
    });
    await clearTokens();
    expect(await loadTokens()).toBeNull();
  });

  it('treats a missing refresh token as no session', async () => {
    // A half-written session must not look usable.
    await secureStore.set('oidc.accessToken', 'orphan');
    expect(await loadTokens()).toBeNull();
  });
});

describe('getValidAccessToken', () => {
  it('returns null when there is no session', async () => {
    expect(await getValidAccessToken()).toBeNull();
  });

  it('returns the stored token while it is still valid', async () => {
    await storeTokens({
      accessToken: 'still-good',
      refreshToken: 'r',
      idToken: null,
      accessTokenExpiresAt: Date.now() + 10 * 60_000,
    });
    expect(await getValidAccessToken()).toBe('still-good');
    expect(mockRefresh).not.toHaveBeenCalled();
  });

  it('refreshes a token that is at or near expiry', async () => {
    mockRefresh.mockResolvedValue(refreshResult());
    await storeTokens({
      accessToken: 'stale',
      refreshToken: 'old',
      idToken: null,
      // Inside the refresh skew window.
      accessTokenExpiresAt: Date.now() + 5_000,
    });

    expect(await getValidAccessToken()).toBe('fresh');
    expect(mockRefresh).toHaveBeenCalledTimes(1);
  });

  it('persists the rotated refresh token', async () => {
    // Keycloak rotates refresh tokens with no reuse allowed, so failing to
    // store the new one would end the session on the next refresh.
    mockRefresh.mockResolvedValue(refreshResult({ refreshToken: 'rotated' }));
    await storeTokens(storedSession());

    await getValidAccessToken();
    expect((await loadTokens())?.refreshToken).toBe('rotated');
  });

  it('keeps the existing refresh token when the provider returns none', async () => {
    // RefreshResult itself declares `refreshToken: string | null`, so this is
    // expressible without any cast.
    mockRefresh.mockResolvedValue(refreshResult({ refreshToken: null }));
    await storeTokens(storedSession({ refreshToken: 'keep-me' }));

    await getValidAccessToken();
    expect((await loadTokens())?.refreshToken).toBe('keep-me');
  });

  it('refreshes once for concurrent callers (single flight)', async () => {
    // Two concurrent refreshes would race, and with rotation enabled the loser
    // invalidates the whole session.
    //
    // The mock resolves itself after a delay rather than being resolved from
    // the test body: `getValidAccessToken` awaits config discovery before it
    // calls refresh, so resolving from outside would fire before the
    // implementation had even run and the promise would hang.
    mockRefresh.mockImplementation(
      () =>
        new Promise<RefreshResult>((resolve) => {
          setTimeout(() => resolve(refreshResult({ refreshToken: 'rotated' })), 25);
        }),
    );
    await storeTokens(storedSession());

    const results: (string | null)[] = await Promise.all([
      getValidAccessToken(),
      getValidAccessToken(),
      getValidAccessToken(),
    ]);

    expect(results).toEqual(['fresh', 'fresh', 'fresh']);
    expect(mockRefresh).toHaveBeenCalledTimes(1);
    // The one refresh's rotated token is what got persisted.
    expect((await loadTokens())?.refreshToken).toBe('rotated');
  });

  it('clears the session when refresh fails, rather than retrying forever', async () => {
    mockRefresh.mockRejectedValue(new Error('invalid_grant'));
    await storeTokens({
      accessToken: 'stale',
      refreshToken: 'revoked',
      idToken: null,
      accessTokenExpiresAt: Date.now() + 1_000,
    });

    expect(await getValidAccessToken()).toBeNull();
    expect(await loadTokens()).toBeNull();
  });
});

describe('signIn', () => {
  it('stores the tokens returned by the authorization flow', async () => {
    const expiry = new Date(Date.now() + 900_000).toISOString();
    mockAuthorize.mockResolvedValue(authorizeResult({ accessTokenExpirationDate: expiry }));

    const tokens = await signIn();
    expect(tokens).toEqual({
      accessToken: 'new-access',
      refreshToken: 'new-refresh',
      idToken: 'new-id',
      accessTokenExpiresAt: new Date(expiry).getTime(),
    });
    expect(await loadTokens()).toEqual(tokens);
  });

  it('starts the authorization flow with the PKCE configuration', async () => {
    mockAuthorize.mockResolvedValue(authorizeResult());
    await signIn();
    expect(mockAuthorize).toHaveBeenCalledTimes(1);
    expect(mockAuthorize.mock.calls[0]?.[0]).toEqual(buildAuthConfiguration(DISCOVERED));
  });

  it('stores nothing when the authorization flow fails', async () => {
    mockAuthorize.mockRejectedValue(new Error('user_cancelled'));
    await expect(signIn()).rejects.toThrow('user_cancelled');
    expect(await loadTokens()).toBeNull();
  });
});

describe('signOut', () => {
  it('clears local tokens even when the provider logout fails', async () => {
    // The device must not be left holding credentials because a network call
    // to the identity provider failed.
    mockLogout.mockRejectedValue(new Error('network down'));
    await storeTokens({
      accessToken: 'a',
      refreshToken: 'r',
      idToken: 'i',
      accessTokenExpiresAt: Date.now() + 60_000,
    });

    await signOut();
    expect(await loadTokens()).toBeNull();
  });

  it('does not call provider logout when there is no id token', async () => {
    await storeTokens({
      accessToken: 'a',
      refreshToken: 'r',
      idToken: null,
      accessTokenExpiresAt: Date.now() + 60_000,
    });
    await signOut();
    expect(mockLogout).not.toHaveBeenCalled();
    expect(await loadTokens()).toBeNull();
  });
});
