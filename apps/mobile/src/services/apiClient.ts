import {
  readinessResponseSchema,
  type ReadinessResponseInput,
} from '@sl-dlrbvp/validation';

import { env } from '../config/env';

/**
 * API client.
 *
 * Platform-independent on purpose: this is shared TypeScript, unit-testable
 * without a device, which is how iOS correctness is argued at PR1-M1 while
 * Android is the hands-on validation platform (ADR-0011 constraint 6).
 *
 * From PR1-M2 this is where the bearer token is attached and refreshed.
 */

export type ApiResult<T> =
  | { readonly ok: true; readonly data: T }
  | { readonly ok: false; readonly error: string };

const DEFAULT_TIMEOUT_MS = 10_000;

export async function fetchJson(
  path: string,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
  fetchImpl: typeof fetch = fetch,
): Promise<ApiResult<unknown>> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetchImpl(`${env.apiBaseUrl}${path}`, {
      signal: controller.signal,
      headers: { Accept: 'application/json' },
    });

    // 503 from /health/ready is a meaningful answer: the body names the
    // dependency that is down. Treat it as data, not as a transport failure.
    const payload: unknown = await response.json();
    if (!response.ok && response.status !== 503) {
      return { ok: false, error: `API responded ${response.status}.` };
    }
    return { ok: true, data: payload };
  } catch (error) {
    const aborted = error instanceof Error && error.name === 'AbortError';
    return {
      ok: false,
      error: aborted ? `No response within ${timeoutMs} ms.` : 'API unreachable.',
    };
  } finally {
    clearTimeout(timer);
  }
}

export async function getReadiness(
  fetchImpl: typeof fetch = fetch,
): Promise<ApiResult<ReadinessResponseInput>> {
  const outcome = await fetchJson('/health/ready', 15_000, fetchImpl);
  if (!outcome.ok) {
    return outcome;
  }
  const parsed = readinessResponseSchema.safeParse(outcome.data);
  if (!parsed.success) {
    return { ok: false, error: 'API returned an unexpected readiness payload.' };
  }
  return { ok: true, data: parsed.data };
}

// ---------------------------------------------------------------------------
// Authenticated requests
// ---------------------------------------------------------------------------

/** The authenticated identity, as decided by the API (never by the device). */
export interface Principal {
  readonly subject: string;
  readonly username: string;
  readonly email: string | null;
  readonly fullName: string | null;
  readonly roles: readonly string[];
  readonly primaryRole: string | null;
  readonly capabilities: readonly string[];
  /** PR2-M1 registry account status (ACTIVE or DISABLED). */
  readonly accountStatus?: string;
  /** PR2-M1 active memberships with jurisdiction labels (staff only). */
  readonly memberships?: readonly {
    readonly organizationCode: string;
    readonly organizationType: string;
    readonly role: string;
    readonly scopes: readonly string[];
  }[];
}

/** Result that preserves the HTTP status, so 401 and 403 can be told apart. */
export type AuthedResult<T> =
  | { readonly ok: true; readonly status: number; readonly data: T }
  | { readonly ok: false; readonly status: number; readonly error: string };

export async function authenticatedFetch<T>(
  path: string,
  accessToken: string,
  init?: RequestInit,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<T>> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);
  try {
    const response = await fetchImpl(`${env.apiBaseUrl}${path}`, {
      ...init,
      signal: controller.signal,
      headers: {
        ...(init?.headers ?? {}),
        Accept: 'application/json',
        Authorization: `Bearer ${accessToken}`,
      },
    });

    const payload: unknown = await response.json().catch(() => null);

    if (!response.ok) {
      const message =
        typeof payload === 'object' &&
        payload !== null &&
        'error' in payload &&
        typeof (payload as { error?: { message?: string } }).error?.message === 'string'
          ? (payload as { error: { message: string } }).error.message
          : `Request failed (${response.status}).`;
      return { ok: false, status: response.status, error: message };
    }

    return { ok: true, status: response.status, data: payload as T };
  } catch (error) {
    const aborted = error instanceof Error && error.name === 'AbortError';
    return {
      ok: false,
      status: 0,
      error: aborted ? `No response within ${DEFAULT_TIMEOUT_MS} ms.` : 'API unreachable.',
    };
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchPrincipal(
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<Principal>> {
  return authenticatedFetch<Principal>('/api/v1/me', accessToken, undefined, fetchImpl);
}
