import type { CertificateSummary } from '@/lib/certificates/types';

/**
 * PR1-M9 ownership transfer contracts (officer / administrator views only).
 *
 * Mirrors `apps/api/app/schemas/transfers.py`. The portal renders these; it
 * decides nothing. Eligibility, separation of duties, staleness, the ledger
 * result and the actions offered are all computed by the API.
 */

export const TRANSFER_STATUSES = [
  'SUBMITTED',
  'UNDER_REVIEW',
  'APPROVED',
  'REJECTED',
  'CANCELLED',
] as const;
export type TransferStatus = (typeof TRANSFER_STATUSES)[number];

export function isTransferStatus(value: string): value is TransferStatus {
  return (TRANSFER_STATUSES as readonly string[]).includes(value);
}

export type TransferLedgerState =
  | 'NOT_ANCHORED'
  | 'PENDING'
  | 'SUBMITTED'
  | 'ANCHORED'
  | 'FAILED_RETRYABLE'
  | 'FAILED_PERMANENT';

export type TransferVerificationResult =
  | 'MATCH'
  | 'MISMATCH'
  | 'NOT_ANCHORED'
  | 'ANCHOR_NOT_FOUND'
  | 'LEDGER_UNAVAILABLE';

export type TransferAction =
  | 'START_REVIEW'
  | 'APPROVE_TRANSFER'
  | 'REJECT_TRANSFER'
  | 'VERIFY_TRANSFER'
  | 'RETRY_ANCHOR'
  | 'ISSUE_REPLACEMENT';

export interface TransferQueueItem {
  readonly id: string;
  readonly transferRef: string;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly status: TransferStatus;
  readonly version: number;
  readonly requestedAt: string;
  readonly transferorName: string;
  readonly transfereeName: string;
  readonly effectiveDate: string | null;
  readonly ledgerStatus: TransferLedgerState;
}

export interface TransferQueue {
  readonly items: readonly TransferQueueItem[];
  readonly total: number;
  readonly page: number;
  readonly pageSize: number;
  readonly notice: string;
}

export interface InterestHistoryItem {
  readonly id: string;
  readonly partyType: string;
  readonly partyName: string;
  readonly interestType: string;
  readonly share: string;
  readonly startDate: string;
  readonly endDate: string | null;
  readonly isCurrent: boolean;
  readonly sourceEvent: string;
  readonly transferRef: string | null;
  readonly closedByTransferRef: string | null;
  readonly endReason: string | null;
}

export interface TransferAnchor {
  readonly anchorKey: string;
  readonly anchorSchema: string;
  readonly status: TransferLedgerState;
  readonly payloadSha256: string;
  readonly ownershipStateSha256: string;
  readonly channel: string;
  readonly chaincode: string;
  readonly chaincodeFunction: string;
  readonly fabricTxId: string | null;
  readonly blockNumber: number | null;
  readonly ledgerTxTimestamp: string | null;
  readonly submittedAt: string | null;
  readonly confirmedAt: string | null;
  readonly attemptCount: number;
  readonly nextAttemptAt: string | null;
  readonly lastErrorClass: string | null;
  readonly ledgerInput: Readonly<Record<string, string>>;
}

export interface TransferAttempt {
  readonly attemptNo: number;
  readonly operation: string;
  readonly workerId: string;
  readonly startedAt: string;
  readonly finishedAt: string | null;
  readonly outcome: string | null;
  readonly fabricTxId: string | null;
  readonly blockNumber: number | null;
  readonly errorClass: string | null;
  readonly errorSubmitted: string | null;
}

export interface TransferDecision {
  readonly decision: 'APPROVED' | 'REJECTED';
  readonly reason: string | null;
  readonly internalNote: string | null;
  readonly registrationCheck: string | null;
  readonly previousTransferCheck: string | null;
  readonly decidedBySubject: string;
  readonly decidedAt: string;
}

export interface TransferEvent {
  readonly eventType: string;
  readonly fromStatus: string | null;
  readonly toStatus: string | null;
  readonly occurredAt: string;
  readonly actorSubject: string;
  readonly details: Readonly<Record<string, unknown>>;
}

export interface TransferDetail {
  readonly id: string;
  readonly transferRef: string;
  readonly status: TransferStatus;
  readonly version: number;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly district: string;
  readonly community: string | null;
  readonly areaSqm: string;
  readonly registrationLedgerStatus: TransferLedgerState;
  readonly transferorName: string;
  readonly transfereeName: string;
  readonly transfereeRecipientCode: string;
  readonly interestType: string;
  readonly share: string;
  readonly notes: string | null;
  readonly requestedBySubject: string;
  readonly requestedAt: string;
  readonly expectedOwnershipStateRef: string;
  readonly newOwnershipStateRef: string;
  readonly currentOwnershipStateRef: string | null;
  readonly requestSha256: string;
  readonly reviewStartedAt: string | null;
  readonly reviewStartedBySubject: string | null;
  readonly approvedAt: string | null;
  readonly effectiveDate: string | null;
  readonly cancelledAt: string | null;
  readonly currentOwnership: readonly InterestHistoryItem[];
  readonly ownershipHistory: readonly InterestHistoryItem[];
  readonly decision: TransferDecision | null;
  readonly ledgerStatus: TransferLedgerState;
  readonly anchor: TransferAnchor | null;
  readonly attempts: readonly TransferAttempt[];
  readonly events: readonly TransferEvent[];
  readonly previousCertificate: CertificateSummary | null;
  readonly currentCertificate: CertificateSummary | null;
  readonly replacementCertificates: readonly CertificateSummary[];
  readonly warnings: readonly string[];
  readonly allowedActions: readonly TransferAction[];
  readonly notice: string;
}

export interface TransferVerification {
  readonly result: TransferVerificationResult;
  readonly transferId: string;
  readonly checks: Readonly<Record<string, boolean | null>>;
  readonly detail: string;
}

export interface ReplacementCertificateResult {
  readonly status: string;
  readonly certificate: CertificateSummary | null;
}

export interface ParcelTransfers {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly currentOwnershipStateRef: string | null;
  readonly transfers: readonly TransferQueueItem[];
  readonly ownershipHistory: readonly InterestHistoryItem[];
  readonly notice: string;
}
