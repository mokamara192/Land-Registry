/**
 * Prototype certificate anchor model and validation (PR1-M8).
 *
 * PROTOTYPE. A certificate anchor is an INTEGRITY WITNESS for a prototype
 * certificate PDF generated off-chain ("PROTOTYPE - NOT A LEGALLY BINDING LAND
 * TITLE"). It binds the certificate's opaque identifiers and SHA-256 commitments
 * to an existing registration anchor. It never carries a name, ID number,
 * contact detail, address, storage key, document or geometry.
 *
 * As with anchor.ts, the validator does not trust its caller: every field is
 * checked for presence, type and exact format, and unknown fields are refused.
 */
import { ChaincodeError, SHA256_HEX, PARCEL_REF, UTC_MICROS_TIMESTAMP, UUID } from './anchor';

export const CERTIFICATE_SCHEMA = 'sl-dlrbvp/certificate-anchor/v1';
export const MAX_CERTIFICATE_JSON_LENGTH = 4096;

export const CERTIFICATE_ISSUED = 'CERTIFICATE_ISSUED';
export const CERTIFICATE_REVOKED = 'CERTIFICATE_REVOKED';
export const CERTIFICATE_EVENT_TYPES = [CERTIFICATE_ISSUED, CERTIFICATE_REVOKED] as const;

/**
 * 1.1.0 issued certificates for initial registrations only. 1.2.0 (PR1-M9) adds
 * TRANSFER: a replacement certificate for the ownership state an anchored
 * transfer created; the contract checks that state is current.
 */
export const SUPPORTED_ISSUANCE_CONTEXTS = ['INITIAL_REGISTRATION', 'TRANSFER'] as const;

export const REVOCATION_REASON_CODES = [
  'ISSUED_IN_ERROR',
  'DATA_CORRECTION_REQUIRED',
  'FRAUD_SUSPECTED',
  'SYNTHETIC_TEST',
] as const;

/** Exactly the fields a caller supplies to `IssueCertificate`. */
export const ISSUE_INPUT_FIELDS = [
  'certificateSchema',
  'certificateKey',
  'eventType',
  'certificateId',
  'certificateNumber',
  'parcelId',
  'parcelRef',
  'registrationRef',
  'registrationAnchorKey',
  'registrationPayloadHash',
  'ownershipStateRef',
  'pdfSha256',
  'snapshotSha256',
  'templateVersion',
  'issuanceContext',
  'generatedAt',
] as const;
export type IssueInputField = (typeof ISSUE_INPUT_FIELDS)[number];
export type CertificateIssueInput = { readonly [K in IssueInputField]: string };

/** Exactly the fields a caller supplies to `RevokeCertificate`. */
export const REVOKE_INPUT_FIELDS = [
  'certificateSchema',
  'certificateKey',
  'eventType',
  'certificateId',
  'revocationRef',
  'reasonCode',
  'reasonSha256',
  'revokedAt',
] as const;
export type RevokeInputField = (typeof REVOKE_INPUT_FIELDS)[number];
export type CertificateRevokeInput = { readonly [K in RevokeInputField]: string };

/** Facts the chaincode takes from the transaction, never from the caller. */
interface TransactionFacts {
  readonly txId: string;
  readonly txTimestamp: string;
  readonly submitterMspId: string;
}

export interface CertificateIssuanceRecord extends CertificateIssueInput, TransactionFacts {
  readonly docType: 'certificateIssuance';
}

export interface CertificateRevocationRecord extends CertificateRevokeInput, TransactionFacts {
  readonly docType: 'certificateRevocation';
}

const UUID_ONLY = new RegExp(`^${UUID}$`);
const CERTIFICATE_KEY = new RegExp(`^cert:v1:${UUID}$`);

const ISSUE_PATTERNS: Partial<Record<IssueInputField, RegExp>> = {
  certificateKey: CERTIFICATE_KEY,
  certificateId: UUID_ONLY,
  // Crockford base32 groups (no I, L, O, U).
  certificateNumber: /^SLP-[0-9]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/,
  parcelId: UUID_ONLY,
  parcelRef: PARCEL_REF,
  registrationRef: UUID_ONLY,
  registrationAnchorKey: new RegExp(`^reg:v1:${UUID}$`),
  registrationPayloadHash: SHA256_HEX,
  ownershipStateRef: new RegExp(`^osr:v1:${UUID}$`),
  pdfSha256: SHA256_HEX,
  snapshotSha256: SHA256_HEX,
  templateVersion: /^[a-z0-9][a-z0-9./-]{2,63}$/,
  generatedAt: UTC_MICROS_TIMESTAMP,
};

const REVOKE_PATTERNS: Partial<Record<RevokeInputField, RegExp>> = {
  certificateKey: CERTIFICATE_KEY,
  certificateId: UUID_ONLY,
  revocationRef: UUID_ONLY,
  reasonSha256: SHA256_HEX,
  revokedAt: UTC_MICROS_TIMESTAMP,
};

function fail(detail: string): never {
  throw new ChaincodeError('SL_VALIDATION', detail);
}

/**
 * Parse `json` as an object holding exactly `fields`, all strings. Same rules
 * and messages as `parseAnchorInput`.
 */
function parseExactStringObject<F extends string>(
  json: string,
  fields: readonly F[],
  label: string,
): { readonly [K in F]: string } {
  if (typeof json !== 'string' || json.length === 0) {
    fail(`${label} argument is required`);
  }
  if (json.length > MAX_CERTIFICATE_JSON_LENGTH) {
    fail(`${label} exceeds ${MAX_CERTIFICATE_JSON_LENGTH} characters`);
  }
  let value: unknown;
  try {
    value = JSON.parse(json);
  } catch {
    fail(`${label} is not valid JSON`);
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    fail(`${label} must be a JSON object`);
  }
  const record = value as Record<string, unknown>;
  const unknown = Object.keys(record).filter(
    (key) => !(fields as readonly string[]).includes(key),
  );
  if (unknown.length > 0) {
    fail(`unknown field(s): ${unknown.sort().join(', ')}`);
  }
  for (const field of fields) {
    if (!(field in record)) {
      fail(`missing field: ${field}`);
    }
    if (typeof record[field] !== 'string') {
      fail(`field must be a string: ${field}`);
    }
  }
  return record as unknown as { readonly [K in F]: string };
}

function checkPatterns<T>(input: T, patterns: Partial<Record<keyof T & string, RegExp>>): void {
  for (const field of Object.keys(patterns) as Array<keyof T & string>) {
    const pattern = patterns[field];
    if (pattern && !pattern.test(String(input[field]))) {
      fail(`invalid format: ${field}`);
    }
  }
}

function checkSchema(schema: string): void {
  if (schema !== CERTIFICATE_SCHEMA) {
    throw new ChaincodeError('SL_SCHEMA_UNSUPPORTED', `certificateSchema ${schema}`);
  }
}

function checkInstant(value: string, field: string): void {
  if (Number.isNaN(Date.parse(value))) {
    fail(`${field} is not a real instant`);
  }
}

/** Parse and validate a certificate submitted to `IssueCertificate`. */
export function parseIssueInput(json: string): CertificateIssueInput {
  const input = parseExactStringObject(json, ISSUE_INPUT_FIELDS, 'certificate');
  checkSchema(input.certificateSchema);
  if (input.eventType !== CERTIFICATE_ISSUED) {
    fail(`unsupported eventType: ${input.eventType}`);
  }
  checkPatterns<CertificateIssueInput>(input, ISSUE_PATTERNS);
  if (input.certificateKey !== `cert:v1:${input.certificateId}`) {
    fail('certificateKey must be derived from certificateId');
  }
  if (input.registrationAnchorKey !== `reg:v1:${input.registrationRef}`) {
    fail('registrationAnchorKey must be derived from registrationRef');
  }
  if (!(SUPPORTED_ISSUANCE_CONTEXTS as readonly string[]).includes(input.issuanceContext)) {
    fail(`unsupported issuanceContext: ${input.issuanceContext}`);
  }
  checkInstant(input.generatedAt, 'generatedAt');
  return input;
}

/** Parse and validate a revocation submitted to `RevokeCertificate`. */
export function parseRevokeInput(json: string): CertificateRevokeInput {
  const input = parseExactStringObject(json, REVOKE_INPUT_FIELDS, 'revocation');
  checkSchema(input.certificateSchema);
  if (input.eventType !== CERTIFICATE_REVOKED) {
    fail(`unsupported eventType: ${input.eventType}`);
  }
  checkPatterns<CertificateRevokeInput>(input, REVOKE_PATTERNS);
  if (input.certificateKey !== `cert:v1:${input.certificateId}`) {
    fail('certificateKey must be derived from certificateId');
  }
  if (!(REVOCATION_REASON_CODES as readonly string[]).includes(input.reasonCode)) {
    fail(`unsupported reasonCode: ${input.reasonCode}`);
  }
  checkInstant(input.revokedAt, 'revokedAt');
  return input;
}

export function validateCertificateKey(certificateKey: string): string {
  if (typeof certificateKey !== 'string' || !CERTIFICATE_KEY.test(certificateKey)) {
    fail('invalid format: certificateKey');
  }
  return certificateKey;
}

/** True when `a` and `b` agree exactly on every listed field. */
export function sameFields<T>(a: T, b: T, fields: readonly (keyof T)[]): boolean {
  return fields.every((field) => a[field] === b[field]);
}

/** Copy exactly `fields` from `source`, so no stray property reaches the ledger. */
export function pickFields<T, F extends keyof T>(source: T, fields: readonly F[]): Pick<T, F> {
  const entries = fields.map((field): [PropertyKey, unknown] => [field, source[field]]);
  return Object.fromEntries(entries) as unknown as Pick<T, F>;
}
