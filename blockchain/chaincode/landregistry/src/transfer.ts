/**
 * Prototype ownership-transfer anchor model and validation (PR1-M9, landregistry 1.2.0).
 *
 * PROTOTYPE. A transfer anchor is an INTEGRITY WITNESS for a prototype ownership
 * transfer approved off-chain in PostgreSQL (the system of record). It is not a
 * conveyance and has no legal effect. It carries opaque identifiers and SHA-256
 * commitments only: never a name, ID number, contact detail, address, note,
 * document, signature or storage key.
 *
 * As with anchor.ts and certificate.ts, the validator does not trust its caller:
 * every field is checked for presence, type and exact format, and unknown fields
 * are refused.
 */
import { ChaincodeError, PARCEL_REF, SHA256_HEX, UTC_MICROS_TIMESTAMP, UUID } from './anchor';

export const TRANSFER_SCHEMA = 'sl-dlrbvp/transfer-anchor/v1';
export const OWNERSHIP_TRANSFER = 'OWNERSHIP_TRANSFER';
export const TRANSFER_EVENT_TYPES = [OWNERSHIP_TRANSFER] as const;
export const MAX_TRANSFER_JSON_LENGTH = 4096;

/** Exactly the fields a caller supplies to `AnchorOwnershipTransfer`, in documented order. */
export const TRANSFER_INPUT_FIELDS = [
  'transferSchema',
  'transferKey',
  'eventType',
  'transferId',
  'parcelId',
  'parcelRef',
  'registrationAnchorKey',
  'registrationPayloadHash',
  'previousOwnershipStateRef',
  'newOwnershipStateRef',
  'previousCertificateKey',
  'decisionRef',
  'ownershipStateHash',
  'payloadHash',
  'approvedAt',
] as const;
export type TransferInputField = (typeof TRANSFER_INPUT_FIELDS)[number];
export type TransferInput = { readonly [K in TransferInputField]: string };

export interface TransferRecord extends TransferInput {
  readonly docType: 'ownershipTransfer';
  readonly txId: string;
  readonly txTimestamp: string;
  readonly submitterMspId: string;
}

const UUID_ONLY = new RegExp(`^${UUID}$`);
export const TRANSFER_KEY = new RegExp(`^xfer:v1:${UUID}$`);
export const OWNERSHIP_STATE_REF = new RegExp(`^osr:v1:${UUID}$`);

const PATTERNS: Partial<Record<TransferInputField, RegExp>> = {
  transferKey: TRANSFER_KEY,
  transferId: UUID_ONLY,
  parcelId: UUID_ONLY,
  parcelRef: PARCEL_REF,
  registrationAnchorKey: new RegExp(`^reg:v1:${UUID}$`),
  registrationPayloadHash: SHA256_HEX,
  previousOwnershipStateRef: OWNERSHIP_STATE_REF,
  newOwnershipStateRef: OWNERSHIP_STATE_REF,
  // "" when the transfer superseded no certificate.
  previousCertificateKey: new RegExp(`^(cert:v1:${UUID})?$`),
  decisionRef: UUID_ONLY,
  ownershipStateHash: SHA256_HEX,
  payloadHash: SHA256_HEX,
  approvedAt: UTC_MICROS_TIMESTAMP,
};

function fail(detail: string): never {
  throw new ChaincodeError('SL_VALIDATION', detail);
}

/** Parse and validate a transfer submitted to `AnchorOwnershipTransfer`. */
export function parseTransferInput(json: string): TransferInput {
  if (typeof json !== 'string' || json.length === 0) {
    fail('transfer argument is required');
  }
  if (json.length > MAX_TRANSFER_JSON_LENGTH) {
    fail(`transfer exceeds ${MAX_TRANSFER_JSON_LENGTH} characters`);
  }
  let value: unknown;
  try {
    value = JSON.parse(json);
  } catch {
    fail('transfer is not valid JSON');
  }
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    fail('transfer must be a JSON object');
  }
  const record = value as Record<string, unknown>;
  const unknown = Object.keys(record).filter(
    (key) => !(TRANSFER_INPUT_FIELDS as readonly string[]).includes(key),
  );
  if (unknown.length > 0) {
    fail(`unknown field(s): ${unknown.sort().join(', ')}`);
  }
  for (const field of TRANSFER_INPUT_FIELDS) {
    if (!(field in record)) {
      fail(`missing field: ${field}`);
    }
    if (typeof record[field] !== 'string') {
      fail(`field must be a string: ${field}`);
    }
  }
  const input = record as TransferInput;
  if (input.transferSchema !== TRANSFER_SCHEMA) {
    throw new ChaincodeError('SL_SCHEMA_UNSUPPORTED', `transferSchema ${input.transferSchema}`);
  }
  if (input.eventType !== OWNERSHIP_TRANSFER) {
    fail(`unsupported eventType: ${input.eventType}`);
  }
  for (const field of Object.keys(PATTERNS) as TransferInputField[]) {
    const pattern = PATTERNS[field];
    if (pattern && !pattern.test(input[field])) {
      fail(`invalid format: ${field}`);
    }
  }
  if (input.transferKey !== `xfer:v1:${input.transferId}`) {
    fail('transferKey must be derived from transferId');
  }
  if (input.newOwnershipStateRef !== `osr:v1:${input.transferId}`) {
    fail('newOwnershipStateRef must be derived from transferId');
  }
  if (input.previousOwnershipStateRef === input.newOwnershipStateRef) {
    fail('a transfer cannot start from the state it creates');
  }
  if (Number.isNaN(Date.parse(input.approvedAt))) {
    fail('approvedAt is not a real instant');
  }
  return input;
}

export function validateTransferKey(transferKey: string): string {
  if (typeof transferKey !== 'string' || !TRANSFER_KEY.test(transferKey)) {
    fail('invalid format: transferKey');
  }
  return transferKey;
}
