/**
 * PR1-M6 officer review contracts, mirroring `apps/api/app/schemas/review.py`.
 *
 * These types describe what the API returns. They carry no business rules:
 * every allowed action, state transition and validation result comes from the
 * server (`allowedActions`, `validation`), never from the portal.
 */

export type ReviewStatus =
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'SURVEY_CORRECTION_REQUESTED'
  | 'SURVEY_ACCEPTED'
  | 'REGISTERED'
  | 'REJECTED';

export const REVIEW_STATUSES: readonly ReviewStatus[] = [
  'SUBMITTED',
  'UNDER_REVIEW',
  'SURVEY_CORRECTION_REQUESTED',
  'SURVEY_ACCEPTED',
  'REGISTERED',
  'REJECTED',
];

export type InitialInterestType = 'FREEHOLD_SOLE' | 'LEASEHOLD' | 'CUSTOMARY';

export const INITIAL_INTEREST_TYPES: readonly InitialInterestType[] = [
  'FREEHOLD_SOLE',
  'LEASEHOLD',
  'CUSTOMARY',
];

/** GeoJSON as returned by the API. Rendering only; never sent back. */
export interface GeoJsonGeometry {
  readonly type: string;
  readonly coordinates: unknown;
}

export interface QueueItem {
  readonly id: string;
  readonly referenceNo: string;
  readonly status: ReviewStatus;
  readonly version: number;
  readonly districtCode: string | null;
  readonly communityCode: string | null;
  readonly submittedAt: string | null;
  readonly updatedAt: string;
  readonly surveyCount: number;
  readonly latestSurveyId: string | null;
  readonly latestSurveyStatus: string | null;
}

export interface QueueResponse {
  readonly items: readonly QueueItem[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface ReviewDocument {
  readonly id: string;
  readonly documentType: string;
  readonly versionNo: number;
  readonly originalFilename: string;
  readonly contentType: string;
  readonly sizeBytes: number;
  readonly sha256: string;
  readonly status: string;
  readonly uploadedAt: string;
}

export interface ReviewSurveySummary {
  readonly id: string;
  readonly revision: number;
  readonly captureVersion: number;
  readonly status: string;
  readonly surveyPurpose: string;
  readonly captureMethod: string;
  readonly assignedSurveyorSubject: string;
  readonly supersedesSurveyId: string | null;
  readonly pointCount: number;
  readonly photoCount: number;
  readonly submittedAt: string | null;
  readonly createdAt: string;
}

export interface SurveyReviewRecord {
  readonly id: string;
  readonly surveyId: string;
  readonly decision: 'ACCEPTED' | 'REJECTED' | 'CORRECTION_REQUESTED';
  readonly surveyRevision: number;
  readonly surveyCaptureVersion: number;
  readonly areaSqm: number | null;
  readonly perimeterM: number | null;
  readonly measurementSrid: number | null;
  readonly acceptedGeometry: GeoJsonGeometry | null;
  readonly reason: string | null;
  readonly internalNote: string | null;
  readonly successorSurveyId: string | null;
  readonly decidedBySubject: string;
  readonly decidedAt: string;
}

export interface RegistrationDecision {
  readonly id: string;
  readonly decision: 'APPROVED' | 'REJECTED';
  readonly surveyId: string | null;
  readonly parcelId: string | null;
  readonly interestType: string | null;
  readonly reason: string | null;
  readonly internalNote: string | null;
  readonly decidedBySubject: string;
  readonly decidedAt: string;
}

export interface StatusHistoryEntry {
  readonly fromStatus: string;
  readonly toStatus: string;
  readonly action: string;
  readonly actorSubject: string;
  readonly actorCapability: string;
  readonly reason: string | null;
  readonly surveyId: string | null;
  readonly parcelId: string | null;
  readonly occurredAt: string;
}

export interface AuditEntry {
  readonly occurredAt: string;
  readonly actorSubject: string;
  readonly action: string;
  readonly outcome: string;
  readonly resourceType: string;
  readonly resourceId: string | null;
}

export interface ApplicationReview {
  readonly id: string;
  readonly referenceNo: string;
  readonly status: ReviewStatus;
  readonly version: number;
  readonly districtCode: string | null;
  readonly communityCode: string | null;
  readonly applicant: {
    readonly name: string | null;
    readonly contactEmail: string | null;
    readonly contactPhone: string | null;
    readonly submittedAt: string | null;
  };
  readonly propertyDescription: string | null;
  readonly approximateLocation: string | null;
  readonly proposedLandUse: string | null;
  readonly proposedTenureType: string | null;
  readonly acquisitionBasis: string | null;
  readonly neighbourDescriptions: string | null;
  readonly supportingNotes: string | null;
  readonly provisionalGeometry: GeoJsonGeometry | null;
  readonly registeredParcelId: string | null;
  readonly registeredParcelRef: string | null;
  readonly documents: readonly ReviewDocument[];
  readonly surveys: readonly ReviewSurveySummary[];
  readonly surveyReviews: readonly SurveyReviewRecord[];
  readonly registrationDecision: RegistrationDecision | null;
  readonly history: readonly StatusHistoryEntry[];
  readonly auditTrail: readonly AuditEntry[];
  readonly allowedActions: readonly string[];
  readonly notice: string;
}

export interface SurveyPoint {
  readonly sequence: number;
  readonly latitude: number;
  readonly longitude: number;
  readonly altitudeM: number | null;
  readonly horizontalAccuracyM: number | null;
  readonly verticalAccuracyM: number | null;
  readonly capturedAt: string;
  readonly source: string | null;
}

export interface ValidationRelationship {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly relationship: string;
  readonly overlapAreaSqm: number | null;
  readonly overlapPctOfExisting: number | null;
  readonly intersectionOverUnion: number | null;
  readonly sharedBoundaryM: number | null;
}

export interface GeometryValidation {
  readonly geometryValid: boolean;
  readonly failure: { readonly code: string; readonly message: string } | null;
  readonly steps: readonly { readonly step: number; readonly name: string; readonly status: string }[];
  readonly storageSrid: number;
  readonly measurementSrid: number;
  readonly measurement: {
    readonly areaSqm: number;
    readonly perimeterM: number;
    readonly measurementSrid: number;
  } | null;
  readonly spatialStatus: string;
  readonly hasConflicts: boolean;
  readonly relationships: readonly ValidationRelationship[];
}

export interface NearbyParcel {
  readonly id: string;
  readonly parcelRef: string;
  readonly status: string;
  readonly geometry: GeoJsonGeometry;
}

export interface SurveyPhotoMeta {
  readonly id: string;
  readonly contentType: string;
  readonly sizeBytes: number;
  readonly sha256: string;
  readonly status: string;
  readonly uploadedAt: string;
}

export interface SurveyReviewDetail {
  readonly id: string;
  readonly revision: number;
  readonly captureVersion: number;
  readonly status: string;
  readonly surveyPurpose: string;
  readonly captureMethod: string;
  readonly assignedSurveyorSubject: string;
  readonly assignedBySubject: string;
  readonly supersedesSurveyId: string | null;
  readonly horizontalAccuracyTargetM: number | null;
  readonly notes: string | null;
  readonly assignmentInstructions: string | null;
  readonly submittedAt: string | null;
  readonly submittedGeometry: GeoJsonGeometry | null;
  readonly points: readonly SurveyPoint[];
  readonly photos: readonly SurveyPhotoMeta[];
  readonly validation: GeometryValidation;
  readonly nearbyParcels: readonly NearbyParcel[];
  readonly application: {
    readonly id: string;
    readonly referenceNo: string;
    readonly status: ReviewStatus;
    readonly version: number;
    readonly provisionalGeometry: GeoJsonGeometry | null;
  };
  readonly review: SurveyReviewRecord | null;
  readonly allowedActions: readonly string[];
  readonly notice: string;
}

export interface OwnershipInterest {
  readonly id: string;
  readonly partyType: 'PERSON' | 'INSTITUTION';
  readonly partyName: string;
  readonly interestType: string;
  readonly shareNumerator: number;
  readonly shareDenominator: number;
  readonly startDate: string;
  readonly endDate: string | null;
  readonly isCurrent: boolean;
  readonly sourceEvent: string;
  readonly registrationDecisionId: string | null;
}

export interface ParcelOwnership {
  readonly parcel: {
    readonly id: string;
    readonly parcelRef: string;
    readonly status: string;
    readonly areaSqm: number;
    readonly perimeterM: number;
    readonly measurementSrid: number;
    readonly registeredAt: string | null;
    readonly ledgerStatus: LedgerStatus;
    readonly sourceSurveyId: string | null;
    readonly registrationApplicationId: string | null;
  };
  readonly interests: readonly OwnershipInterest[];
  readonly history: readonly {
    readonly ownershipInterestId: string;
    readonly eventType: string;
    readonly effectiveOn: string;
    readonly recordedBySubject: string;
    readonly recordedAt: string;
  }[];
  readonly notice: string;
}

export interface EvidenceDownload {
  readonly url: string;
  readonly expiresInSeconds: number;
}

// ---------------------------------------------------------------------------
// PR1-M7 ledger anchoring (mirrors app/schemas/blockchain.py)
// ---------------------------------------------------------------------------
export type LedgerStatus =
  | 'NOT_ANCHORED'
  | 'PENDING'
  | 'SUBMITTED'
  | 'ANCHORED'
  | 'FAILED_RETRYABLE'
  | 'FAILED_PERMANENT';

export type VerificationResult =
  | 'MATCH'
  | 'MISMATCH'
  | 'NOT_ANCHORED'
  | 'LEDGER_UNAVAILABLE'
  | 'ANCHOR_NOT_FOUND';

export interface LedgerAnchorSummary {
  readonly anchorKey: string;
  readonly anchorSchema: string;
  readonly payloadSha256: string;
  readonly geometrySha256: string;
  readonly ownershipStateSha256: string;
  readonly channel: string;
  readonly chaincode: string;
  readonly fabricTxId: string | null;
  readonly blockNumber: number | null;
  readonly submittedAt: string | null;
  readonly confirmedAt: string | null;
  readonly attemptCount: number;
  readonly nextAttemptAt: string | null;
  readonly lastErrorClass: string | null;
}

export interface ParcelLedger {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly parcelStatus: string;
  readonly ledgerStatus: LedgerStatus;
  readonly ledgerStatusLabel: string;
  readonly anchor: LedgerAnchorSummary | null;
  readonly allowedActions: readonly ('REQUEST_ANCHOR' | 'RETRY_ANCHOR' | 'VERIFY')[];
  readonly notice: string;
}

export interface LedgerVerification {
  readonly result: VerificationResult;
  readonly parcelRef: string;
  readonly fabricTxId: string | null;
  readonly blockNumber: number | null;
  readonly checks: Readonly<Record<string, boolean | null>>;
  readonly detail: string;
  readonly verifiedAt: string;
}

export interface BlockchainStatus {
  readonly ledger: {
    readonly enabled: boolean;
    readonly reachable: boolean;
    readonly detail: string;
    readonly channel: string;
    readonly chaincode: string;
    readonly contractVersion: string | null;
  };
  readonly counts: Readonly<Record<string, number>>;
  readonly recent: readonly {
    readonly id: string;
    readonly parcelId: string;
    readonly parcelRef: string;
    readonly status: LedgerStatus;
    readonly attemptCount: number;
    readonly fabricTxId: string | null;
    readonly lastErrorClass: string | null;
    readonly updatedAt: string;
  }[];
  readonly notice: string;
}
