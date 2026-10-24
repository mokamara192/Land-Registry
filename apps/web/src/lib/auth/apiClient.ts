import { refreshTokens } from './oidc';
import { getSessionTokens, updateSessionTokens } from './session';

/**
 * Server-side authenticated API access.
 *
 * The bearer token is attached here, on the Next.js server, and is never sent
 * to the browser (ADR-0005). Every portal data call goes through this function,
 * so there is one place that knows how to authenticate and refresh.
 *
 * Refresh is single-flight per process: concurrent server components rendering
 * the same page must not each burn a refresh token, because rotation is enabled
 * and a reused refresh token invalidates the session.
 */

/** Refresh this long before expiry rather than waiting for a 401. */
const REFRESH_SKEW_MS = 30_000;

let inFlightRefresh: Promise<string | null> | null = null;

async function currentAccessToken(): Promise<string | null> {
  const tokens = await getSessionTokens();
  if (tokens === null) {
    return null;
  }

  if (Date.now() < tokens.accessTokenExpiresAt - REFRESH_SKEW_MS) {
    return tokens.accessToken;
  }

  if (inFlightRefresh !== null) {
    return inFlightRefresh;
  }

  inFlightRefresh = (async () => {
    try {
      const refreshed = await refreshTokens(tokens.refreshToken);
      await updateSessionTokens({
        accessToken: refreshed.access_token,
        refreshToken: refreshed.refresh_token,
        accessTokenExpiresAt: Date.now() + refreshed.expires_in * 1000,
        idToken: refreshed.id_token ?? tokens.idToken,
      });
      return refreshed.access_token;
    } catch {
      // A failed refresh means the session is over; the caller redirects.
      return null;
    } finally {
      inFlightRefresh = null;
    }
  })();

  return inFlightRefresh;
}

export interface AuthenticatedResult<T> {
  readonly ok: boolean;
  readonly status: number;
  readonly data: T | null;
  readonly error: string | null;
  /** The API's machine-readable error code (envelope `error.code`), when present. */
  readonly code?: string | null;
}

function errorCode(payload: unknown): string | null {
  if (typeof payload !== 'object' || payload === null || !('error' in payload)) {
    return null;
  }
  const code = (payload as { error: { code?: unknown } }).error?.code;
  return typeof code === 'string' ? code : null;
}

function apiBaseUrl(): string {
  return process.env.API_INTERNAL_URL ?? 'http://localhost:8000';
}

/**
 * Authenticated request returning the raw upstream `Response` (PR1-M8), for
 * binary payloads such as the certificate PDF that `authenticatedFetch` cannot
 * carry. Uses the same token and single-flight refresh. Does NOT force an
 * Accept header; the caller decides what to accept and must inspect status and
 * content type itself. Returns null when not signed in or the API is unreachable.
 */
export async function authenticatedRawFetch(
  path: string,
  init?: RequestInit,
): Promise<Response | null> {
  const token = await currentAccessToken();
  if (token === null) {
    return null;
  }
  try {
    return await fetch(`${apiBaseUrl()}${path}`, {
      ...init,
      cache: 'no-store',
      headers: {
        ...(init?.headers ?? {}),
        Authorization: `Bearer ${token}`,
      },
    });
  } catch {
    return null;
  }
}

export async function authenticatedFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<AuthenticatedResult<T>> {
  const base = apiBaseUrl();
  const token = await currentAccessToken();

  if (token === null) {
    return { ok: false, status: 401, data: null, error: 'Not signed in.' };
  }

  try {
    const response = await fetch(`${base}${path}`, {
      ...init,
      cache: 'no-store',
      headers: {
        ...(init?.headers ?? {}),
        Accept: 'application/json',
        Authorization: `Bearer ${token}`,
      },
    });

    const payload: unknown = await response.json().catch(() => null);

    if (!response.ok) {
      const message =
        typeof payload === 'object' &&
        payload !== null &&
        'error' in payload &&
        typeof (payload as { error: { message?: string } }).error?.message === 'string'
          ? (payload as { error: { message: string } }).error.message
          : `Request failed with status ${response.status}.`;
      return {
        ok: false,
        status: response.status,
        data: null,
        error: message,
        code: errorCode(payload),
      };
    }

    return { ok: true, status: response.status, data: payload as T, error: null };
  } catch {
    return { ok: false, status: 0, data: null, error: 'API unreachable.' };
  }
}
