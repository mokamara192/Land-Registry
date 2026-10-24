import {
  livenessResponseSchema,
  readinessResponseSchema,
  type ReadinessResponseInput,
} from '@sl-dlrbvp/validation';

import type {
  PdfCheckResultCode,
  PublicPdfCheck,
  PublicStatus,
  PublicVerification,
} from './certificates/types';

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

// ---------------------------------------------------------------------------
// PR1-M8 public certificate verification (no login, no bearer token).
//
// These calls carry nothing but the reference the visitor typed or scanned
// (and, for the file check, the file itself). No session cookie, token or
// client identifier is forwarded. The API applies the minimised public
// projection and the owner-name masking (ADR-0010); this module only relays it.
// ---------------------------------------------------------------------------

/** Opaque QR / URL reference: 32 URL-safe characters (mirrors the API pattern). */
export const PUBLIC_ID_PATTERN = /^[A-Za-z0-9_-]{32}$/;
/** `SLP-YYYY-XXXX-XXXX`, Crockford base32 without I, L, O, U (mirrors the API pattern). */
export const CERTIFICATE_NUMBER_PATTERN = /^SLP-[0-9]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/;
/** Same cap as the API default (`PUBLIC_PDF_CHECK_MAX_BYTES`, 2 MiB). */
export const PUBLIC_PDF_MAX_BYTES = 2 * 1024 * 1024;

const PUBLIC_RESULTS: readonly PublicStatus[] = [
  'VALID',
  'INVALID',
  'REVOKED',
  'SUPERSEDED',
  'UNAVAILABLE',
];
const PDF_RESULTS: readonly PdfCheckResultCode[] = ['MATCH', 'MISMATCH', 'INVALID', 'UNAVAILABLE'];

/** Shown only when the input was refused on this page and the registry was NOT queried. */
const LOCAL_DISCLAIMER =
  'PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE. This page reports the status of a synthetic ' +
  'prototype record. It does not confirm legal ownership of land. LEGAL VALIDATION REQUIRED.';

export type PublicLookupOutcome =
  | {
      readonly kind: 'result';
      readonly data: PublicVerification;
      /** True when the input format was refused here and the API was not called. */
      readonly checkedLocally: boolean;
    }
  | { readonly kind: 'error'; readonly code: string };

export type PublicPdfCheckOutcome =
  | { readonly kind: 'result'; readonly data: PublicPdfCheck }
  | { readonly kind: 'error'; readonly code: string };

type PublicResponse =
  | { readonly ok: true; readonly data: unknown }
  | { readonly ok: false; readonly code: string };

function envelopeCode(payload: unknown): string | null {
  if (typeof payload !== 'object' || payload === null || !('error' in payload)) {
    return null;
  }
  const code = (payload as { error: { code?: unknown } }).error?.code;
  return typeof code === 'string' && /^[a-z_]{1,64}$/.test(code) ? code : null;
}

async function publicRequest(
  path: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<PublicResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`${INTERNAL_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
      cache: 'no-store',
      headers: { Accept: 'application/json' },
    });
    const payload: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      return { ok: false, code: envelopeCode(payload) ?? `http_${response.status}` };
    }
    return { ok: true, data: payload };
  } catch (error) {
    const timedOut = error instanceof Error && error.name === 'AbortError';
    return { ok: false, code: timedOut ? 'api_timeout' : 'api_unreachable' };
  } finally {
    clearTimeout(timer);
  }
}

function localInvalid(): PublicLookupOutcome {
  return {
    kind: 'result',
    checkedLocally: true,
    data: {
      result: 'INVALID',
      checkedAt: new Date().toISOString(),
      message:
        'This is not a correctly formatted certificate number or verification reference, so ' +
        'no prototype certificate can match it. The registry was not queried.',
      disclaimer: LOCAL_DISCLAIMER,
    },
  };
}

function asPublicVerification(data: unknown): PublicVerification | null {
  if (typeof data !== 'object' || data === null) {
    return null;
  }
  const candidate = data as Partial<PublicVerification>;
  if (
    typeof candidate.result !== 'string' ||
    !PUBLIC_RESULTS.includes(candidate.result) ||
    typeof candidate.message !== 'string' ||
    typeof candidate.disclaimer !== 'string' ||
    typeof candidate.checkedAt !== 'string'
  ) {
    return null;
  }
  return candidate as PublicVerification;
}

async function lookup(path: string): Promise<PublicLookupOutcome> {
  const outcome = await publicRequest(path, { method: 'GET' }, 10_000);
  if (!outcome.ok) {
    return { kind: 'error', code: outcome.code };
  }
  const data = asPublicVerification(outcome.data);
  return data === null
    ? { kind: 'error', code: 'unexpected_response' }
    : { kind: 'result', data, checkedLocally: false };
}

/** Verify by the opaque reference encoded in the certificate's QR code. */
export async function getPublicVerification(publicId: string): Promise<PublicLookupOutcome> {
  const value = publicId.trim();
  if (!PUBLIC_ID_PATTERN.test(value)) {
    return localInvalid();
  }
  return lookup(`/api/v1/public/certificates/${encodeURIComponent(value)}`);
}

/** Normalise a typed certificate number (trim, upper-case) or return null if malformed. */
export function normaliseCertificateNumber(raw: string): string | null {
  const value = raw.trim().toUpperCase();
  return CERTIFICATE_NUMBER_PATTERN.test(value) ? value : null;
}

/** Verify by the certificate number printed on the certificate. */
export async function getPublicVerificationByNumber(number: string): Promise<PublicLookupOutcome> {
  const value = normaliseCertificateNumber(number);
  if (value === null) {
    return localInvalid();
  }
  return lookup(`/api/v1/public/certificate-numbers/${encodeURIComponent(value)}`);
}

/**
 * Byte-for-byte integrity check of a PDF file against the issued certificate.
 * The file is relayed to the API in memory and never stored by the portal.
 */
export async function postPublicPdfCheck(
  publicId: string,
  file: Blob,
): Promise<PublicPdfCheckOutcome> {
  if (!PUBLIC_ID_PATTERN.test(publicId)) {
    return { kind: 'error', code: 'pdf_invalid' };
  }
  const form = new FormData();
  form.append('file', file, 'certificate.pdf');
  // No Content-Type header: fetch sets the multipart boundary itself.
  const outcome = await publicRequest(
    `/api/v1/public/certificates/${encodeURIComponent(publicId)}/pdf-check`,
    { method: 'POST', body: form },
    20_000,
  );
  if (!outcome.ok) {
    return { kind: 'error', code: outcome.code };
  }
  const data = outcome.data as Partial<PublicPdfCheck> | null;
  if (
    data === null ||
    typeof data !== 'object' ||
    typeof data.result !== 'string' ||
    !PDF_RESULTS.includes(data.result)
  ) {
    return { kind: 'error', code: 'unexpected_response' };
  }
  return { kind: 'result', data: data as PublicPdfCheck };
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
