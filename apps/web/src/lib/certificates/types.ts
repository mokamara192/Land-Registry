/**
 * PR1-M8 certificate contracts, mirroring `apps/api/app/schemas/certificates.py`.
 *
 * Hand-written mirrors of what the API returns (JSON is camelCase). They carry
 * no business rules: eligibility, allowed actions and verification results all
 * come from the server. The public types are deliberately separate from the
 * officer types (ADR-0010): the public projection has no ids, no transaction
 * ids and an owner name that is already masked server-side.
 */

export type CertificateStatus =
  | 'PREPARING'
  | 'PENDING_ANCHOR'
  | 'ISSUED'
  | 'REVOKED'
  | 'SUPERSEDED'
  | 'FAILED';

export type CommitmentStatus =
  | 'PENDING'
  | 'SUBMITTED'
  | 'ANCHORED'
  | 'FAILED_RETRYABLE'
  | 'FAILED_PERMANENT';

export type InternalVerification =
  | 'MATCH'
  | 'MISMATCH'
  | 'NOT_ANCHORED'
  | 'ANCHOR_NOT_FOUND'
  | 'LEDGER_UNAVAILABLE'
  | 'ARTEFACT_UNAVAILABLE'
  | 'REVOKED'
  | 'SUPERSEDED';

export type PublicStatus = 'VALID' | 'INVALID' | 'REVOKED' | 'SUPERSEDED' | 'UNAVAILABLE';

export type RevocationReasonCode =
  | 'ISSUED_IN_ERROR'
  | 'DATA_CORRECTION_REQUIRED'
  | 'FRAUD_SUSPECTED'
  | 'SYNTHETIC_TEST';

export const REVOCATION_REASON_CODES: readonly RevocationReasonCode[] = [
  'ISSUED_IN_ERROR',
  'DATA_CORRECTION_REQUIRED',
  'FRAUD_SUSPECTED',
  'SYNTHETIC_TEST',
];

export function isRevocationReasonCode(value: string): value is RevocationReasonCode {
  return (REVOCATION_REASON_CODES as readonly string[]).includes(value);
}

export type CertificateAction = 'DOWNLOAD' | 'VERIFY' | 'REVOKE' | 'RETRY_ISSUE' | 'RETRY_REVOKE';

// ---------------------------------------------------------------------------
// Officer / administrator
// ---------------------------------------------------------------------------
export interface CertificateCommitment {
  readonly kind: 'ISSUE' | 'REVOKE';
  readonly ledgerKey: string;
  readonly status: CommitmentStatus;
  readonly chaincodeFunction: string;
  readonly channel: string;
  readonly chaincode: string;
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

export interface CertificateAttempt {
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

export interface CertificateHistoryEvent {
  readonly eventType: string;
  readonly occurredAt: string;
  readonly actorSubject: string;
  /** Free-form server details. Rendered only as known scalar values, never as HTML. */
  readonly details: Readonly<Record<string, unknown>>;
}

export interface CertificateSummary {
  readonly id: string;
  readonly certificateNumber: string;
  readonly status: CertificateStatus;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly templateVersion: string;
  readonly generatedAt: string;
  readonly issuedAt: string | null;
  readonly revokedAt: string | null;
  readonly pdfSha256: string | null;
  readonly issueTxId: string | null;
}

/** The immutable certificate snapshot; only the fields the portal reads are typed. */
export interface CertificateSnapshot {
  readonly owners?: readonly {
    readonly displayName?: string;
    readonly partyType?: string;
    readonly interestType?: string;
    readonly shareNumerator?: number;
    readonly shareDenominator?: number;
  }[];
  readonly districtName?: string;
  readonly communityName?: string | null;
  readonly areaSqm?: string;
  readonly measurementSrid?: number;
  readonly registrationDate?: string;
  readonly generatedAt?: string;
  readonly issuingAuthority?: string;
}

export interface CertificateDetail extends CertificateSummary {
  readonly publicVerificationId: string;
  readonly verificationUrl: string;
  readonly certificateSchema: string;
  readonly snapshotSchema: string;
  readonly issuanceContext: string;
  readonly snapshotSha256: string;
  readonly snapshot: CertificateSnapshot;
  readonly pdfSizeBytes: number | null;
  readonly revocationReasonCode: string | null;
  readonly revocationReason: string | null;
  readonly revokedBySubject: string | null;
  readonly supersededAt: string | null;
  /** PR1-M9: the replacement certificate, once ISSUED (null while it is pending). */
  readonly supersededByCertificateId: string | null;
  /** PR1-M9: the certificate this replacement supersedes (null for an initial certificate). */
  readonly supersedesCertificateId: string | null;
  /** PR1-M9: the ownership transfer a replacement certificate follows. */
  readonly transferId: string | null;
  readonly failedAt: string | null;
  readonly failureClass: string | null;
  readonly requestedBySubject: string;
  /** `data:image/svg+xml;base64,...` generated by the API. */
  readonly qrSvgDataUri: string;
  readonly commitments: readonly CertificateCommitment[];
  readonly attempts: readonly CertificateAttempt[];
  readonly history: readonly CertificateHistoryEvent[];
  readonly allowedActions: readonly CertificateAction[];
  readonly notice: string;
}

export interface CertificateEligibility {
  readonly eligible: boolean;
  readonly problems: readonly string[];
  readonly registrationLedgerStatus: string;
  readonly registrationVerification: string | null;
}

export interface ParcelCertificates {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly eligibility: CertificateEligibility;
  readonly current: CertificateSummary | null;
  readonly certificates: readonly CertificateSummary[];
  readonly allowedActions: readonly 'ISSUE_CERTIFICATE'[];
  readonly notice: string;
}

export interface IssueCertificateResult {
  readonly certificate: CertificateDetail;
  readonly created: boolean;
  readonly replayed: boolean;
  readonly processed: boolean;
  readonly processDetail: string | null;
}

export interface RevokeCertificateResult {
  readonly certificate: CertificateDetail;
  readonly replayed: boolean;
  readonly processDetail: string | null;
}

export interface CertificateVerification {
  readonly result: InternalVerification;
  readonly publicStatus: PublicStatus;
  readonly certificateId: string;
  readonly certificateNumber: string;
  readonly certificateStatus: CertificateStatus;
  readonly checks: Readonly<Record<string, boolean | null>>;
  readonly registrationVerification: string | null;
  readonly expectedPdfSha256: string | null;
  readonly ledgerPdfSha256: string | null;
  readonly issueTxId: string | null;
  readonly detail: string;
  readonly verifiedAt: string;
}

export interface CertificateCounts {
  readonly counts: Readonly<Record<string, number>>;
}

// ---------------------------------------------------------------------------
// Public (no login). Minimised projection only (ADR-0010).
// ---------------------------------------------------------------------------
export interface PublicVerification {
  readonly result: PublicStatus;
  readonly checkedAt: string;
  readonly certificateNumber?: string | null;
  readonly parcelRef?: string | null;
  /** Already masked server-side. */
  readonly ownerName?: string | null;
  readonly district?: string | null;
  readonly community?: string | null;
  /** Decimal serialised as a string. */
  readonly areaSqm?: string | number | null;
  readonly registrationDate?: string | null;
  readonly certificateDate?: string | null;
  readonly validFrom?: string | null;
  readonly revokedOn?: string | null;
  readonly supersededBy?: string | null;
  readonly issuingAuthority?: string | null;
  readonly integrity?: 'MATCH' | 'UNAVAILABLE' | null;
  readonly message: string;
  readonly disclaimer: string;
}

export type PdfCheckResultCode = 'MATCH' | 'MISMATCH' | 'INVALID' | 'UNAVAILABLE';

export interface PublicPdfCheck {
  readonly result: PdfCheckResultCode;
  readonly certificateStatus: string;
  readonly certificateNumber: string | null;
  readonly checkedAt: string;
  readonly message: string;
  readonly disclaimer: string;
}
