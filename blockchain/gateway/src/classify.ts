/**
 * Failure classification for Fabric Gateway calls (PR1-M7, ADR-0015).
 *
 * The vocabulary is shared with the Python BlockchainGateway, which decides
 * retries from `retryable` and `submitted`. Raw Fabric messages never leave the
 * internal network unbounded: `detail` is truncated and is shown only to
 * administrators, never to citizens.
 */

export type Phase = 'EVALUATE' | 'ENDORSE' | 'SUBMIT' | 'COMMIT_STATUS' | 'COMMIT' | 'CONNECT';

export type Classification =
  | 'NETWORK_UNAVAILABLE'
  | 'PEER_UNAVAILABLE'
  | 'ORDERER_UNAVAILABLE'
  | 'CHAINCODE_UNAVAILABLE'
  | 'ENDORSEMENT_FAILURE'
  | 'INVALID_PROPOSAL'
  | 'AUTHORIZATION_FAILURE'
  | 'CHAINCODE_VALIDATION'
  | 'ANCHOR_CONFLICT'
  | 'TIMEOUT_NOT_SUBMITTED'
  | 'UNKNOWN_OUTCOME'
  | 'MVCC_CONFLICT'
  | 'COMMIT_INVALID'
  | 'INTERNAL_ERROR';

/**
 * Whether the transaction may have reached the ordering service.
 * NO: safe to submit again. UNKNOWN: reconcile against the ledger first.
 * YES: it was ordered (and, for COMMIT failures, marked invalid by the peers).
 */
export type Submitted = 'NO' | 'UNKNOWN' | 'YES';

export interface ClassifiedError {
  readonly classification: Classification;
  readonly retryable: boolean;
  readonly submitted: Submitted;
  readonly phase: Phase;
  readonly grpcCode: number | null;
  readonly chaincodeCode: string | null;
  readonly transactionId: string | null;
  readonly detail: string;
}

/** gRPC status codes used below (subset of @grpc/grpc-js `status`). */
export const GRPC = {
  INVALID_ARGUMENT: 3,
  DEADLINE_EXCEEDED: 4,
  NOT_FOUND: 5,
  PERMISSION_DENIED: 7,
  FAILED_PRECONDITION: 9,
  ABORTED: 10,
  UNAVAILABLE: 14,
  UNAUTHENTICATED: 16,
} as const;

/** Fabric TxValidationCode values that mean "lost a race; safe to reconcile and retry". */
export const RETRYABLE_VALIDATION_CODES = new Set([11, 12]); // MVCC_READ_CONFLICT, PHANTOM_READ_CONFLICT

const CHAINCODE_CODES: Record<string, { classification: Classification; retryable: boolean }> = {
  SL_ANCHOR_CONFLICT: { classification: 'ANCHOR_CONFLICT', retryable: false },
  SL_PARCEL_ALREADY_ANCHORED: { classification: 'ANCHOR_CONFLICT', retryable: false },
  SL_VALIDATION: { classification: 'CHAINCODE_VALIDATION', retryable: false },
  SL_SCHEMA_UNSUPPORTED: { classification: 'CHAINCODE_VALIDATION', retryable: false },
  SL_ACCESS_DENIED: { classification: 'AUTHORIZATION_FAILURE', retryable: false },
  // PR1-M8 certificate anchoring (landregistry 1.1.0).
  SL_CERTIFICATE_CONFLICT: { classification: 'ANCHOR_CONFLICT', retryable: false },
  SL_PARCEL_CERTIFICATE_ACTIVE: { classification: 'ANCHOR_CONFLICT', retryable: false },
  SL_CERTIFICATE_NOT_FOUND: { classification: 'CHAINCODE_VALIDATION', retryable: false },
  SL_REGISTRATION_ANCHOR_MISSING: { classification: 'CHAINCODE_VALIDATION', retryable: false },
  SL_REGISTRATION_ANCHOR_MISMATCH: { classification: 'CHAINCODE_VALIDATION', retryable: false },
  // PR1-M9 ownership transfers (landregistry 1.2.0). A stale or conflicting
  // transfer needs investigation; it is never retried automatically.
  SL_TRANSFER_CONFLICT: { classification: 'ANCHOR_CONFLICT', retryable: false },
  SL_TRANSFER_STALE: { classification: 'ANCHOR_CONFLICT', retryable: false },
  SL_TRANSFER_CERTIFICATE_INVALID: { classification: 'CHAINCODE_VALIDATION', retryable: false },
  SL_CERTIFICATE_STATE_NOT_CURRENT: { classification: 'CHAINCODE_VALIDATION', retryable: false },
};

const MAX_DETAIL = 300;

export function sanitise(text: string): string {
  return text
    .replace(/-----BEGIN [^-]+-----[\s\S]*?-----END [^-]+-----/g, '[pem]')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, MAX_DETAIL);
}

export interface ErrorFacts {
  readonly phase: Phase;
  readonly grpcCode?: number | null;
  readonly validationCode?: number | null;
  readonly messages: readonly string[];
  readonly transactionId?: string | null;
}

export function classify(facts: ErrorFacts): ClassifiedError {
  const text = facts.messages.join(' | ');
  const grpcCode = facts.grpcCode ?? null;
  const base = {
    phase: facts.phase,
    grpcCode,
    transactionId: facts.transactionId ?? null,
    detail: sanitise(text),
  };

  const ccMatch = /\b(SL_[A-Z_]+):/.exec(text);
  if (ccMatch && CHAINCODE_CODES[ccMatch[1]]) {
    const known = CHAINCODE_CODES[ccMatch[1]];
    return { ...base, ...known, submitted: 'NO', chaincodeCode: ccMatch[1] };
  }

  const result = (
    classification: Classification,
    retryable: boolean,
    submitted: Submitted,
  ): ClassifiedError => ({ ...base, classification, retryable, submitted, chaincodeCode: null });

  switch (facts.phase) {
    case 'CONNECT':
      return result('NETWORK_UNAVAILABLE', true, 'NO');
    case 'COMMIT': {
      const code = facts.validationCode ?? -1;
      return RETRYABLE_VALIDATION_CODES.has(code)
        ? result('MVCC_CONFLICT', true, 'YES')
        : result('COMMIT_INVALID', false, 'YES');
    }
    case 'COMMIT_STATUS':
      return result('UNKNOWN_OUTCOME', true, 'UNKNOWN');
    case 'SUBMIT':
      return grpcCode === GRPC.UNAVAILABLE
        ? result('ORDERER_UNAVAILABLE', true, 'UNKNOWN')
        : result('UNKNOWN_OUTCOME', true, 'UNKNOWN');
    case 'ENDORSE':
    case 'EVALUATE':
    default:
      break;
  }

  if (
    grpcCode === GRPC.PERMISSION_DENIED ||
    grpcCode === GRPC.UNAUTHENTICATED ||
    /access denied|creator .* (is )?not valid|failed evaluating policy|signature set did not satisfy/i.test(
      text,
    )
  ) {
    return result('AUTHORIZATION_FAILURE', false, 'NO');
  }
  if (grpcCode === GRPC.DEADLINE_EXCEEDED) {
    return result('TIMEOUT_NOT_SUBMITTED', true, 'NO');
  }
  if (grpcCode === GRPC.INVALID_ARGUMENT) {
    return result('INVALID_PROPOSAL', false, 'NO');
  }
  if (/chaincode .*(not found|is not installed)|could not launch chaincode|connection to .*chaincode/i.test(text)) {
    return result('CHAINCODE_UNAVAILABLE', true, 'NO');
  }
  if (/endorsement|ProposalResponsePayloads do not match|enough|policy/i.test(text)) {
    return result('ENDORSEMENT_FAILURE', true, 'NO');
  }
  if (grpcCode === GRPC.UNAVAILABLE) {
    return result('PEER_UNAVAILABLE', true, 'NO');
  }
  if (grpcCode === GRPC.NOT_FOUND) {
    return result('CHAINCODE_UNAVAILABLE', true, 'NO');
  }
  return result('INTERNAL_ERROR', true, 'NO');
}
