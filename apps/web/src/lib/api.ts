import {
  livenessResponseSchema,
  readinessResponseSchema,
  type ReadinessResponseInput,
} from '@sl-dlrbvp/validation';

/**
 * Server-side API access.
 *
 * From PR1-M2 this module is also where the bearer token is attached, on the
 * server, so the browser never holds a raw access token (ADR-0005). Keeping all
 * API calls behind this boundary now means that change lands in one place.
 */

const INTERNAL_BASE_URL = process.env.API_INTERNAL_URL ?? 'http://localhost:8000';

export { authenticatedFetch } from './auth/apiClient';

export interface PrototypeInfo {
  readonly service: string;
  readonly version: string;
  readonly environment: string;
  readonly prototype: boolean;
  readonly disclaimer: string;
  readonly issuingAuthority: string;
  readonly gisStorageSrid: number;
  readonly gisMeasurementSrid: number;
  readonly gisMeasurementNote: string;
  readonly publicOwnerNameDisclosure: string;
  readonly fabricEnabled: boolean;
  readonly milestone: string;
}

export type FetchOutcome<T> =
  | { readonly ok: true; readonly data: T }
  | { readonly ok: false; readonly error: string };

async function fetchJson(path: string, timeoutMs = 8000): Promise<FetchOutcome<unknown>> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${INTERNAL_BASE_URL}${path}`, {
      signal: controller.signal,
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    });

    // A 503 from /health/ready is a meaningful answer, not a transport failure:
    // the body describes which dependency is down.
    const payload: unknown = await response.json();
    if (!response.ok && response.status !== 503) {
      return { ok: false, error: `API responded ${response.status}.` };
    }
    return { ok: true, data: payload };
  } catch (error) {
    const reason =
      error instanceof Error && error.name === 'AbortError'
        ? `No response within ${timeoutMs}ms.`
        : 'API unreachable.';
    return { ok: false, error: reason };
  } finally {
    clearTimeout(timer);
  }
}

export async function getLiveness(): Promise<FetchOutcome<{ status: string; version: string }>> {
  const outcome = await fetchJson('/health');
  if (!outcome.ok) {
    return outcome;
  }
  const parsed = livenessResponseSchema.safeParse(outcome.data);
  if (!parsed.success) {
    return { ok: false, error: 'API returned an unexpected liveness payload.' };
  }
  return { ok: true, data: { status: parsed.data.status, version: parsed.data.version } };
}

export async function getReadiness(): Promise<FetchOutcome<ReadinessResponseInput>> {
  const outcome = await fetchJson('/health/ready', 15000);
  if (!outcome.ok) {
    return outcome;
  }
  const parsed = readinessResponseSchema.safeParse(outcome.data);
  if (!parsed.success) {
    return { ok: false, error: 'API returned an unexpected readiness payload.' };
  }
  return { ok: true, data: parsed.data };
}

export async function getPrototypeInfo(): Promise<FetchOutcome<PrototypeInfo>> {
  const outcome = await fetchJson('/api/v1/prototype-info');
  if (!outcome.ok) {
    return outcome;
  }
  // Shape-checked loosely here; the API's Pydantic model is authoritative.
  const data = outcome.data as PrototypeInfo;
  if (typeof data?.service !== 'string') {
    return { ok: false, error: 'API returned an unexpected prototype-info payload.' };
  }
  return { ok: true, data };
}
