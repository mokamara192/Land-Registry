/**
 * Registration anchor model and validation (PR1-M7).
 *
 * PROTOTYPE. An anchor is an INTEGRITY WITNESS for an off-chain registration held
 * in PostgreSQL/PostGIS. It carries only opaque identifiers, the public parcel
 * reference, SHA-256 commitments and timestamps. It never carries a name, ID
 * number, contact detail, address, document, photo, note or geometry.
 *
 * The validator does not trust its caller, including the backend: every field is
 * checked for presence, type and exact format, and unknown fields are refused so
 * personal data cannot be smuggled in under a new key.
 */

export const SUPPORTED_ANCHOR_SCHEMAS = ['sl-dlrbvp/registration-anchor/v1'] as const;
export type AnchorSchema = (typeof SUPPORTED_ANCHOR_SCHEMAS)[number];

/** M7 records initial registration only. M9 adds transfer event types. */
export const SUPPORTED_EVENT_TYPES = ['INITIAL_REGISTRATION'] as const;
export type AnchorEventType = (typeof SUPPORTED_EVENT_TYPES)[number];

/** Exactly the fields a caller supplies. Order is the documented field order. */
export const ANCHOR_INPUT_FIELDS = [
  'anchorSchema',
  'anchorId',
  'eventType',
  'parcelId',
  'parcelRef',
  'registrationRef',
  'ownershipStateRef',
  'payloadHash',
  'geometryHash',
  'ownershipStateHash',
  'registeredAt',
] as const;
export type AnchorInputField = (typeof ANCHOR_INPUT_FIELDS)[number];

export type AnchorInput = { readonly [K in AnchorInputField]: string };

/** Ledger record: the input plus facts the chaincode takes from the transaction. */
export interface AnchorRecord extends AnchorInput {
  readonly docType: 'registrationAnchor';
  readonly txId: string;
  readonly txTimestamp: string;
  readonly submitterMspId: string;
}

export const MAX_ANCHOR_JSON_LENGTH = 4096;

/** Lowercase canonical UUID (regex source, unanchored). Shared with certificate.ts. */
export const UUID = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
/** 64 lowercase hex characters (SHA-256). */
export const SHA256_HEX = /^[0-9a-f]{64}$/;
/** Public parcel reference, e.g. SL-WAU-996005. */
export const PARCEL_REF = /^SL-[A-Z]{2,6}-[0-9]{6}$/;
/** UTC instant with exactly six fractional digits, as produced by the backend. */
export const UTC_MICROS_TIMESTAMP = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/;

const PATTERNS: Record<Exclude<AnchorInputField, 'anchorSchema' | 'eventType'>, RegExp> = {
  anchorId: new RegExp(`^reg:v1:${UUID}$`),
  parcelId: new RegExp(`^${UUID}$`),
  parcelRef: PARCEL_REF,
  registrationRef: new RegExp(`^${UUID}$`),
  ownershipStateRef: new RegExp(`^osr:v1:${UUID}$`),
  payloadHash: SHA256_HEX,
  geometryHash: SHA256_HEX,
  ownershipStateHash: SHA256_HEX,
  registeredAt: UTC_MICROS_TIMESTAMP,
};

/** Error codes are stable prefixes; the backend classifies on them. */
export type ChaincodeErrorCode =
  | 'SL_VALIDATION'
  | 'SL_SCHEMA_UNSUPPORTED'
  | 'SL_ANCHOR_CONFLICT'
  | 'SL_PARCEL_ALREADY_ANCHORED'
  | 'SL_ACCESS_DENIED'
  // PR1-M8 certificate anchoring (certificate.ts).
  | 'SL_CERTIFICATE_CONFLICT'
  | 'SL_CERTIFICATE_NOT_FOUND'
  | 'SL_PARCEL_CERTIFICATE_ACTIVE'
  | 'SL_REGISTRATION_ANCHOR_MISSING'
  | 'SL_REGISTRATION_ANCHOR_MISMATCH'
  // PR1-M9 ownership transfers (transfer.ts, landregistry 1.2.0).
  | 'SL_TRANSFER_CONFLICT'
  | 'SL_TRANSFER_STALE'
  | 'SL_TRANSFER_CERTIFICATE_INVALID'
  | 'SL_CERTIFICATE_STATE_NOT_CURRENT';

export class ChaincodeError extends Error {
  constructor(
    readonly code: ChaincodeErrorCode,
    detail: string,
  ) {
    super(`${code}: ${detail}`);
    this.name = 'ChaincodeError';
  }
}

function fail(detail: string): never {
  throw new ChaincodeError('SL_VALIDATION', detail);
}

/** Parse and validate an anchor submitted to `AnchorRegistration`. */
export function parseAnchorInput(json: string): AnchorInput {
  if (typeof json !== 'string' || json.length === 0) {
    fail('anchor argument is required');
  }
  if (json.length > MAX_ANCHOR_JSON_LENGTH) {
    fail(`anchor exceeds ${MAX_ANCHOR_JSON_LENGTH} characters`);
  }
  let value: unknown;
  try {
    value = JSON.parse(json);
  } catch {
    fail('anchor is not valid JSON');
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    fail('anchor must be a JSON object');
  }
  const record = value as Record<string, unknown>;

  const unknown = Object.keys(record).filter(
    (key) => !(ANCHOR_INPUT_FIELDS as readonly string[]).includes(key),
  );
  if (unknown.length > 0) {
    fail(`unknown field(s): ${unknown.sort().join(', ')}`);
  }
  for (const field of ANCHOR_INPUT_FIELDS) {
    if (!(field in record)) {
      fail(`missing field: ${field}`);
    }
    if (typeof record[field] !== 'string') {
      fail(`field must be a string: ${field}`);
    }
  }
  const input = record as AnchorInput;

  if (!(SUPPORTED_ANCHOR_SCHEMAS as readonly string[]).includes(input.anchorSchema)) {
    throw new ChaincodeError('SL_SCHEMA_UNSUPPORTED', `anchorSchema ${input.anchorSchema}`);
  }
  if (!(SUPPORTED_EVENT_TYPES as readonly string[]).includes(input.eventType)) {
    fail(`unsupported eventType: ${input.eventType}`);
  }
  for (const [field, pattern] of Object.entries(PATTERNS)) {
    if (!pattern.test(input[field as AnchorInputField])) {
      fail(`invalid format: ${field}`);
    }
  }
  if (input.anchorId !== `reg:v1:${input.registrationRef}`) {
    fail('anchorId must be derived from registrationRef');
  }
  if (Number.isNaN(Date.parse(input.registeredAt))) {
    fail('registeredAt is not a real instant');
  }
  return input;
}

export function validateAnchorId(anchorId: string): string {
  if (typeof anchorId !== 'string' || !PATTERNS.anchorId.test(anchorId)) {
    fail('invalid format: anchorId');
  }
  return anchorId;
}

export function validateParcelId(parcelId: string): string {
  if (typeof parcelId !== 'string' || !PATTERNS.parcelId.test(parcelId)) {
    fail('invalid format: parcelId');
  }
  return parcelId;
}

export function validateHash(hash: string, field: string): string {
  if (typeof hash !== 'string' || !/^[0-9a-f]{64}$/.test(hash)) {
    fail(`invalid format: ${field}`);
  }
  return hash;
}

/** True when two anchors describe the same logical registration exactly. */
export function sameAnchor(a: AnchorInput, b: AnchorInput): boolean {
  return ANCHOR_INPUT_FIELDS.every((field) => a[field] === b[field]);
}

/**
 * Deterministic JSON: keys sorted, no whitespace. Every endorsing peer must
 * produce byte-identical write sets, so the record is never serialised with
 * insertion-ordered keys.
 */
export function stableStringify(value: unknown): string {
  if (Array.isArray(value)) {
    return `[${value.map((item) => stableStringify(item)).join(',')}]`;
  }
  if (value !== null && typeof value === 'object') {
    const entries = Object.keys(value as Record<string, unknown>)
      .sort()
      .map(
        (key) =>
          `${JSON.stringify(key)}:${stableStringify((value as Record<string, unknown>)[key])}`,
      );
    return `{${entries.join(',')}}`;
  }
  return JSON.stringify(value);
}

/** RFC 3339 UTC with millisecond precision, from the transaction timestamp. */
export function isoTimestamp(date: Date): string {
  return date.toISOString();
}
