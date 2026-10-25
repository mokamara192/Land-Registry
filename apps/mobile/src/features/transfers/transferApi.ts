import { authenticatedFetch, type AuthedResult } from '../../services/apiClient';

/**
 * Citizen ownership transfer client (PR1-M9).
 *
 * Shared, platform-independent TypeScript (ADR-0011): no Platform branching and
 * no native module, so it is unit-testable without a device. Android and iOS
 * use the same code path.
 *
 * The device decides nothing: eligibility, the current owner, staleness and
 * the recipient are all checked by the API. Every response is mapped field by
 * field onto the types below; anything else the server might send is dropped.
 * The other party is only ever a MASKED name.
 *
 * A transfer here is a prototype workflow record, NOT a legally binding
 * Sierra Leone conveyance (LEGAL VALIDATION REQUIRED).
 */

export type TransferStatus = 'SUBMITTED' | 'UNDER_REVIEW' | 'APPROVED' | 'REJECTED' | 'CANCELLED';
const TRANSFER_STATUSES: readonly TransferStatus[] = [
  'SUBMITTED',
  'UNDER_REVIEW',
  'APPROVED',
  'REJECTED',
  'CANCELLED',
];

export interface ActiveTransfer {
  readonly id: string;
  readonly transferRef: string;
  readonly status: TransferStatus;
  readonly statusLabel: string;
}

export interface Holding {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly district: string;
  readonly community: string | null;
  readonly share: string;
  readonly ownedSince: string;
  readonly ownershipStateRef: string | null;
  readonly integrityRecordLabel: string;
  readonly canRequestTransfer: boolean;
  readonly transferProblems: readonly string[];
  readonly activeTransfer: ActiveTransfer | null;
}

export interface CitizenTransfer {
  readonly id: string;
  readonly transferRef: string;
  readonly parcelRef: string;
  readonly direction: 'OUTGOING' | 'INCOMING';
  readonly status: TransferStatus;
  readonly statusLabel: string;
  readonly version: number;
  readonly counterpartMaskedName: string | null;
  readonly requestedAt: string;
  readonly effectiveDate: string | null;
  readonly rejectionReason: string | null;
  readonly integrityRecordLabel: string;
  readonly replacementCertificateLabel: string | null;
  readonly canCancel: boolean;
}

export interface RecipientPreview {
  readonly recipientCode: string;
  readonly maskedName: string | null;
}

export interface TransferDraft {
  readonly parcelId: string;
  readonly recipientCode: string;
  readonly expectedOwnershipStateRef: string;
  readonly notes: string | null;
}

/** Crockford base32, the API's recipient code shape. */
export const RECIPIENT_CODE_PATTERN =
  /^RCP-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/;
export const MAX_NOTES_LENGTH = 1000;

const UNEXPECTED = 'The API returned an unexpected answer.';

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function str(value: unknown): value is string {
  return typeof value === 'string';
}

function nonEmpty(value: unknown): value is string {
  return typeof value === 'string' && value.length > 0;
}

function nullableStr(value: unknown): value is string | null {
  return value === null || typeof value === 'string';
}

function isStatus(value: unknown): value is TransferStatus {
  return typeof value === 'string' && (TRANSFER_STATUSES as readonly string[]).includes(value);
}

/** Upper-case and trim what the person typed; the API is the validator. */
export function normaliseRecipientCode(input: string): string {
  return input.trim().toUpperCase();
}

export function isRecipientCode(input: string): boolean {
  return RECIPIENT_CODE_PATTERN.test(normaliseRecipientCode(input));
}

function toActive(raw: unknown): ActiveTransfer | null | undefined {
  if (raw === null || raw === undefined) return null;
  if (!isRecord(raw)) return undefined;
  const { id, transferRef, status, statusLabel } = raw;
  if (!nonEmpty(id) || !nonEmpty(transferRef) || !isStatus(status) || !str(statusLabel)) {
    return undefined;
  }
  return { id, transferRef, status, statusLabel };
}

export function toHolding(raw: unknown): Holding | null {
  if (!isRecord(raw)) return null;
  const {
    parcelId,
    parcelRef,
    district,
    community,
    share,
    ownedSince,
    ownershipStateRef,
    integrityRecordLabel,
    canRequestTransfer,
    transferProblems,
    activeTransfer,
  } = raw;
  const active = toActive(activeTransfer);
  if (
    !nonEmpty(parcelId) ||
    !nonEmpty(parcelRef) ||
    !str(district) ||
    !nullableStr(community) ||
    !str(share) ||
    !str(ownedSince) ||
    !nullableStr(ownershipStateRef) ||
    !str(integrityRecordLabel) ||
    typeof canRequestTransfer !== 'boolean' ||
    !Array.isArray(transferProblems) ||
    !(transferProblems as unknown[]).every(str) ||
    active === undefined
  ) {
    return null;
  }
  return {
    parcelId,
    parcelRef,
    district,
    community,
    share,
    ownedSince,
    ownershipStateRef,
    integrityRecordLabel,
    canRequestTransfer,
    transferProblems: transferProblems as string[],
    activeTransfer: active,
  };
}

export function toCitizenTransfer(raw: unknown): CitizenTransfer | null {
  if (!isRecord(raw)) return null;
  const {
    id,
    transferRef,
    parcelRef,
    direction,
    status,
    statusLabel,
    version,
    counterpartMaskedName,
    requestedAt,
    effectiveDate,
    rejectionReason,
    integrityRecordLabel,
    replacementCertificateLabel,
    canCancel,
  } = raw;
  if (
    !nonEmpty(id) ||
    !nonEmpty(transferRef) ||
    !nonEmpty(parcelRef) ||
    (direction !== 'OUTGOING' && direction !== 'INCOMING') ||
    !isStatus(status) ||
    !str(statusLabel) ||
    typeof version !== 'number' ||
    !Number.isInteger(version) ||
    !nullableStr(counterpartMaskedName) ||
    !str(requestedAt) ||
    !nullableStr(effectiveDate) ||
    !nullableStr(rejectionReason) ||
    !str(integrityRecordLabel) ||
    !nullableStr(replacementCertificateLabel) ||
    typeof canCancel !== 'boolean'
  ) {
    return null;
  }
  return {
    id,
    transferRef,
    parcelRef,
    direction,
    status,
    statusLabel,
    version,
    counterpartMaskedName,
    requestedAt,
    effectiveDate,
    rejectionReason,
    integrityRecordLabel,
    replacementCertificateLabel,
    canCancel,
  };
}

/** Fails closed: one malformed item rejects the whole list rather than hiding it. */
function toList<T>(raw: unknown, map: (item: unknown) => T | null): T[] | null {
  if (!isRecord(raw) || !Array.isArray(raw['items'])) return null;
  const out: T[] = [];
  for (const item of raw['items'] as unknown[]) {
    const mapped = map(item);
    if (mapped === null) return null;
    out.push(mapped);
  }
  return out;
}

function unexpected<T>(status: number): AuthedResult<T> {
  return { ok: false, status, error: UNEXPECTED };
}

const JSON_HEADERS = { 'Content-Type': 'application/json' };

export async function listMyHoldings(
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<readonly Holding[]>> {
  const result = await authenticatedFetch<unknown>('/api/v1/me/parcels', accessToken, undefined, fetchImpl);
  if (!result.ok) return result;
  const items = toList(result.data, toHolding);
  return items === null ? unexpected(result.status) : { ok: true, status: result.status, data: items };
}

export async function listMyTransfers(
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<readonly CitizenTransfer[]>> {
  const result = await authenticatedFetch<unknown>('/api/v1/me/transfers', accessToken, undefined, fetchImpl);
  if (!result.ok) return result;
  const items = toList(result.data, toCitizenTransfer);
  return items === null ? unexpected(result.status) : { ok: true, status: result.status, data: items };
}

/** The caller's own recipient code, to share with someone transferring to them. */
export async function getMyRecipientCode(
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<string>> {
  const result = await authenticatedFetch<unknown>(
    '/api/v1/me/transfer-recipient-code',
    accessToken,
    undefined,
    fetchImpl,
  );
  if (!result.ok) return result;
  const code = isRecord(result.data) ? result.data['recipientCode'] : undefined;
  return typeof code === 'string' && RECIPIENT_CODE_PATTERN.test(code)
    ? { ok: true, status: result.status, data: code }
    : unexpected(result.status);
}

/** Confirm a recipient code: the API returns only a masked name, nothing else. */
export async function resolveRecipient(
  recipientCode: string,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<RecipientPreview>> {
  const result = await authenticatedFetch<unknown>(
    '/api/v1/me/transfer-recipients/resolve',
    accessToken,
    {
      method: 'POST',
      headers: JSON_HEADERS,
      body: JSON.stringify({ recipientCode: normaliseRecipientCode(recipientCode) }),
    },
    fetchImpl,
  );
  if (!result.ok) return result;
  if (!isRecord(result.data)) return unexpected(result.status);
  const { recipientCode: code, maskedName } = result.data;
  if (!str(code) || !nullableStr(maskedName)) return unexpected(result.status);
  return { ok: true, status: result.status, data: { recipientCode: code, maskedName } };
}

/**
 * Submit a transfer request. `idempotencyKey` must be generated ONCE per
 * reviewed draft and reused on every retry, so a lost response can never
 * create a second request.
 */
export async function requestTransfer(
  draft: TransferDraft,
  idempotencyKey: string,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenTransfer>> {
  const result = await authenticatedFetch<unknown>(
    '/api/v1/me/transfers',
    accessToken,
    {
      method: 'POST',
      headers: { ...JSON_HEADERS, 'Idempotency-Key': idempotencyKey },
      body: JSON.stringify({
        parcelId: draft.parcelId,
        recipientCode: normaliseRecipientCode(draft.recipientCode),
        expectedOwnershipStateRef: draft.expectedOwnershipStateRef,
        notes: draft.notes,
      }),
    },
    fetchImpl,
  );
  if (!result.ok) return result;
  const mapped = toCitizenTransfer(result.data);
  return mapped === null ? unexpected(result.status) : { ok: true, status: result.status, data: mapped };
}

/** Cancel a request that is not yet under review. */
export async function cancelTransfer(
  transfer: Pick<CitizenTransfer, 'id' | 'version'>,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenTransfer>> {
  const result = await authenticatedFetch<unknown>(
    `/api/v1/me/transfers/${encodeURIComponent(transfer.id)}/cancel`,
    accessToken,
    { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify({ expectedVersion: transfer.version }) },
    fetchImpl,
  );
  if (!result.ok) return result;
  const mapped = toCitizenTransfer(result.data);
  return mapped === null ? unexpected(result.status) : { ok: true, status: result.status, data: mapped };
}

/** Plain sentences for the API's transfer problem codes (never shown as raw codes). */
const PROBLEM_TEXT: Readonly<Record<string, string>> = {
  parcel_not_registered: 'The parcel is not registered.',
  ownership_not_single_current_interest: 'The parcel does not have a single current owner.',
  not_current_owner: 'You are not the current owner of record.',
  interest_type_not_transferable: 'This kind of interest cannot be transferred in the prototype.',
  ownership_share_not_whole: 'Only a whole (1/1) share can be transferred in the prototype.',
  ownership_state_unknown: 'The current ownership could not be confirmed.',
  registration_not_anchored: 'The registration integrity record is not yet confirmed.',
  registration_integrity_mismatch: 'The registration is under investigation.',
  previous_transfer_not_anchored: 'The previous transfer is still being recorded.',
  previous_transfer_integrity_mismatch: 'The previous transfer is under investigation.',
  certificate_issuance_in_progress: 'A certificate for this parcel is still being issued.',
  transfer_already_pending: 'A transfer for this parcel is already pending.',
};

export function transferProblemText(code: string): string {
  return PROBLEM_TEXT[code] ?? 'A transfer precondition is not met.';
}

export function canCancel(transfer: CitizenTransfer): boolean {
  return transfer.canCancel && transfer.direction === 'OUTGOING' && transfer.status === 'SUBMITTED';
}
