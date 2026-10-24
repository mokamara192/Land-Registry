import { env } from '../../config/env';
import { authenticatedFetch, type AuthedResult } from '../../services/apiClient';

/**
 * Citizen "My prototype certificate" client (PR1-M8).
 *
 * Shared, platform-independent TypeScript (ADR-0011): no Platform branching and
 * no native module. Opening a URL is the screen's job (React Native `Linking`);
 * this module only fetches, validates and maps, so it is unit-testable without
 * a device.
 *
 * Every response is mapped explicitly onto the typed fields below. Anything
 * else the server might send (ledger transaction identifiers, channel names,
 * block numbers, hashes) is dropped here and never reaches the citizen UI.
 *
 * A prototype certificate is NOT a legally binding land title.
 */

export type CertificateStatus =
  | 'PREPARING'
  | 'PENDING_ANCHOR'
  | 'ISSUED'
  | 'REVOKED'
  | 'SUPERSEDED'
  | 'FAILED';

const CERTIFICATE_STATUSES: readonly CertificateStatus[] = [
  'PREPARING',
  'PENDING_ANCHOR',
  'ISSUED',
  'REVOKED',
  'SUPERSEDED',
  'FAILED',
];

export interface CitizenCertificate {
  readonly id: string;
  readonly certificateNumber: string;
  readonly parcelRef: string;
  readonly status: CertificateStatus;
  /** Server wording for the status; the UI prefers `readableCertificateStatus`. */
  readonly statusLabel: string;
  /** Calendar date, YYYY-MM-DD. */
  readonly certificateDate: string;
  readonly issuedAt: string | null;
  readonly revokedAt: string | null;
  /** Absolute public web URL of the verification page. */
  readonly verificationUrl: string;
  /** Plain-language integrity record wording; never a transaction identifier. */
  readonly integrityRecordLabel: string;
  readonly notice: string;
}

export interface CitizenCertificateList {
  readonly items: readonly CitizenCertificate[];
}

export interface CertificateDownloadLink {
  /** Absolute URL: the API base URL followed by the validated signed path. */
  readonly url: string;
  readonly expiresInSeconds: number;
}

/** The only path prefix a download link may have. */
export const DOWNLOAD_PATH_PREFIX = '/api/v1/certificate-downloads/';

/** The API truncates tokens at 512 characters; anything longer is not ours. */
const MAX_DOWNLOAD_TOKEN_LENGTH = 512;

/**
 * Unreserved URL characters only (RFC 3986 §2.3). The token must not start
 * with '.', so '.' and '..' path segments are impossible, and '/', '?', '#',
 * '%', ':' and '@' are never allowed.
 */
const DOWNLOAD_TOKEN_PATTERN = /^[A-Za-z0-9_~-][A-Za-z0-9._~-]*$/;

const CERTIFICATE_DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;

const UNEXPECTED_LIST = 'The API returned an unexpected certificate list.';
const UNSAFE_LINK = 'The API returned an unexpected download link. It was not opened.';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isCertificateStatus(value: unknown): value is CertificateStatus {
  return typeof value === 'string' && (CERTIFICATE_STATUSES as readonly string[]).includes(value);
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.length > 0;
}

/** `undefined` means the value was present but not a string or null. */
function nullableString(value: unknown): string | null | undefined {
  if (value === null || value === undefined) return null;
  return typeof value === 'string' ? value : undefined;
}

/**
 * Map one raw item onto the typed shape, field by field. Returns null for a
 * malformed item. Unknown fields are never copied.
 */
export function toCitizenCertificate(raw: unknown): CitizenCertificate | null {
  if (!isRecord(raw)) return null;
  const {
    id,
    certificateNumber,
    parcelRef,
    status,
    statusLabel,
    certificateDate,
    issuedAt,
    revokedAt,
    verificationUrl,
    integrityRecordLabel,
    notice,
  } = raw;
  if (
    !isNonEmptyString(id) ||
    !isNonEmptyString(certificateNumber) ||
    !isNonEmptyString(parcelRef) ||
    !isCertificateStatus(status) ||
    typeof statusLabel !== 'string' ||
    typeof certificateDate !== 'string' ||
    !CERTIFICATE_DATE_PATTERN.test(certificateDate) ||
    typeof verificationUrl !== 'string' ||
    typeof integrityRecordLabel !== 'string' ||
    typeof notice !== 'string'
  ) {
    return null;
  }
  const issued = nullableString(issuedAt);
  const revoked = nullableString(revokedAt);
  if (issued === undefined || revoked === undefined) return null;
  return {
    id,
    certificateNumber,
    parcelRef,
    status,
    statusLabel,
    certificateDate,
    issuedAt: issued,
    revokedAt: revoked,
    verificationUrl,
    integrityRecordLabel,
    notice,
  };
}

/** Fails closed: one malformed item rejects the whole list rather than hiding it. */
function toCertificateList(raw: unknown): CitizenCertificateList | null {
  if (!isRecord(raw)) return null;
  const rawItems: unknown = raw['items'];
  if (!Array.isArray(rawItems)) return null;
  const items: CitizenCertificate[] = [];
  for (const item of rawItems as readonly unknown[]) {
    const mapped = toCitizenCertificate(item);
    if (mapped === null) return null;
    items.push(mapped);
  }
  return { items };
}

export async function listMyCertificates(
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenCertificateList>> {
  const result = await authenticatedFetch<unknown>(
    '/api/v1/me/certificates',
    accessToken,
    undefined,
    fetchImpl,
  );
  if (!result.ok) return result;
  const list = toCertificateList(result.data);
  if (list === null) {
    return { ok: false, status: result.status, error: UNEXPECTED_LIST };
  }
  return { ok: true, status: result.status, data: list };
}

/** True only for `/api/v1/certificate-downloads/<token>` with a URL-safe token. */
export function isSafeDownloadPath(path: string): boolean {
  if (!path.startsWith(DOWNLOAD_PATH_PREFIX)) return false;
  const token = path.slice(DOWNLOAD_PATH_PREFIX.length);
  return (
    token.length > 0 &&
    token.length <= MAX_DOWNLOAD_TOKEN_LENGTH &&
    DOWNLOAD_TOKEN_PATTERN.test(token)
  );
}

/** The public verification page may only be opened as an http(s) URL. */
export function isOpenableVerificationUrl(url: string): boolean {
  return url.startsWith('https://') || url.startsWith('http://');
}

/**
 * Ask the API for a 2-minute signed PDF link and return it as an absolute URL
 * on the configured API host. The link needs no bearer header, which is why
 * the system PDF handler can open it. A path that is not exactly the expected
 * download route is refused, never opened.
 */
export async function requestDownloadLink(
  certificateId: string,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CertificateDownloadLink>> {
  const result = await authenticatedFetch<unknown>(
    `/api/v1/me/certificates/${encodeURIComponent(certificateId)}/download-link`,
    accessToken,
    { method: 'POST' },
    fetchImpl,
  );
  if (!result.ok) return result;
  const payload: unknown = result.data;
  if (!isRecord(payload)) {
    return { ok: false, status: result.status, error: UNSAFE_LINK };
  }
  const { path, expiresInSeconds } = payload;
  if (
    typeof path !== 'string' ||
    !isSafeDownloadPath(path) ||
    typeof expiresInSeconds !== 'number' ||
    !Number.isFinite(expiresInSeconds) ||
    expiresInSeconds <= 0
  ) {
    return { ok: false, status: result.status, error: UNSAFE_LINK };
  }
  return {
    ok: true,
    status: result.status,
    data: { url: `${env.apiBaseUrl}${path}`, expiresInSeconds },
  };
}

function recency(certificate: CitizenCertificate): number {
  const value = Date.parse(certificate.issuedAt ?? certificate.certificateDate);
  return Number.isNaN(value) ? Number.NEGATIVE_INFINITY : value;
}

function mostRecent(items: readonly CitizenCertificate[]): CitizenCertificate | null {
  let best: CitizenCertificate | null = null;
  for (const item of items) {
    // Strictly greater keeps the server's order on ties.
    if (best === null || recency(item) > recency(best)) best = item;
  }
  return best;
}

/**
 * The certificate to show for a parcel: an ISSUED one first (the most recent
 * if several), otherwise the most recent of any status.
 */
export function certificateForParcel(
  items: readonly CitizenCertificate[],
  parcelRef: string,
): CitizenCertificate | null {
  const forParcel = items.filter((item) => item.parcelRef === parcelRef);
  return mostRecent(forParcel.filter((item) => item.status === 'ISSUED')) ?? mostRecent(forParcel);
}

export function readableCertificateStatus(status: CertificateStatus): string {
  switch (status) {
    case 'ISSUED':
      return 'Issued — verifiable';
    case 'REVOKED':
      return 'Revoked — no longer valid';
    case 'SUPERSEDED':
      return 'Superseded by a newer certificate';
    case 'PREPARING':
    case 'PENDING_ANCHOR':
    case 'FAILED':
      return 'Not yet issued';
  }
}
