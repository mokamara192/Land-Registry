/**
 * PR2-M3 contracts for survey QA, resurvey cases, boundary-correction proposals, field
 * evidence and the GIS workspace, mirroring `apps/api/app/schemas/survey_qa.py` and
 * `apps/api/app/schemas/m3.py`.
 *
 * Descriptive only: every allowed action, check result, hash and validation result
 * comes from the server. The portal never decides QA, validity or a boundary.
 */

import type { GeoJsonGeometry, GeometryValidation } from '@/lib/officer/types';

export interface QaCheck {
  readonly code: string;
  readonly status: 'PASS' | 'WARN' | 'FAIL';
  readonly detail: string;
  readonly blocking: boolean;
}

export interface QaReview {
  readonly id: string;
  readonly surveyCaptureVersion: number;
  readonly surveyRevision: number;
  readonly decision: 'APPROVED' | 'RETURNED';
  readonly certified: boolean;
  readonly reviewedGeometrySha256: string;
  readonly reason: string | null;
  readonly reviewerComment: string | null;
  readonly successorSurveyId: string | null;
  readonly reviewedBySubject: string;
  readonly reviewedAt: string;
}

export interface LegacyQaReview {
  readonly id: string;
  readonly surveyCaptureVersion: number;
  readonly surveyRevision: number;
  readonly decision: 'APPROVED' | 'NOT_APPROVED';
  readonly failedCriteria: readonly string[];
  readonly reviewedGeometrySha256: string;
  readonly reason: string | null;
  readonly reviewerComment: string | null;
  readonly reviewedBySubject: string;
  readonly reviewedAt: string;
}

export interface FieldEvidence {
  readonly id: string;
  readonly parentKind: 'SURVEY' | 'RESURVEY_CASE' | 'BOUNDARY_CORRECTION';
  readonly parentId: string;
  readonly surveyRevision: number | null;
  readonly surveyCaptureVersion: number | null;
  readonly kind: string;
  readonly description: string;
  readonly partyRole: string | null;
  readonly acknowledgement: string | null;
  readonly location: GeoJsonGeometry | null;
  readonly hasFile: boolean;
  readonly contentType: string | null;
  readonly sizeBytes: number | null;
  readonly sha256: string | null;
  readonly status: 'ACTIVE' | 'SUPERSEDED';
  readonly staleReason: string | null;
  readonly supersedeReason: string | null;
  readonly supersededAt: string | null;
  readonly recordedBySubject: string;
  readonly recordedAt: string;
}

export interface QaQueueItem {
  readonly surveyId: string;
  readonly revision: number;
  readonly captureVersion: number;
  readonly status: string;
  readonly surveyPurpose: string;
  readonly ownAssignment: boolean;
  readonly submittedAt: string | null;
  readonly applicationId: string | null;
  readonly applicationReference: string | null;
  readonly parcelId: string | null;
  readonly districtCode: string | null;
}

export interface QaQueue {
  readonly items: readonly QaQueueItem[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface LegacyException {
  readonly surveyId: string;
  readonly revision: number;
  readonly captureVersion: number;
  readonly ownAssignment: boolean;
  readonly applicationId: string | null;
  readonly applicationReference: string | null;
  readonly applicationStatus: string | null;
  readonly districtCode: string | null;
  readonly failedCriteria: readonly string[];
  readonly registered: boolean;
  readonly legacyDecision: string | null;
  readonly handling: string;
}

export interface LegacyExceptionList {
  readonly items: readonly LegacyException[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface QaDetail {
  readonly surveyId: string;
  readonly revision: number;
  readonly captureVersion: number;
  readonly status: string;
  readonly surveyPurpose: string;
  readonly assignedSurveyorSubject: string;
  readonly submittedAt: string | null;
  readonly submittedGeometry: GeoJsonGeometry | null;
  readonly applicationReference: string | null;
  readonly applicationStatus: string | null;
  readonly validation: GeometryValidation;
  readonly checks: readonly QaCheck[];
  readonly evidence: {
    readonly pointCount: number;
    readonly pointsWithoutAccuracy: number;
    readonly maxHorizontalAccuracyM: number | null;
    readonly activePhotos: number;
    readonly toleranceM: number;
  };
  readonly qaBasis: 'QA_APPROVED' | 'LEGACY_QA_APPROVED' | 'PR1_PRE_QA' | null;
  readonly qaBasisLabel: string | null;
  readonly reviews: readonly QaReview[];
  readonly failedLegacyCriteria: readonly string[];
  readonly legacyReviews: readonly LegacyQaReview[];
  readonly resurveyCaseId: string | null;
  readonly resurveyCaseRef: string | null;
  readonly fieldEvidence: readonly FieldEvidence[];
  readonly allowedActions: readonly string[];
  readonly notice: string;
}

export interface CaseSummary {
  readonly id: string;
  readonly caseRef: string;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly districtCode: string;
  readonly status: 'OPEN' | 'SURVEY_ACCEPTED' | 'CLOSED';
  readonly reason: string;
  readonly openSurveys: number;
  readonly createdBySubject: string;
  readonly createdAt: string;
  readonly closedAt: string | null;
  readonly closeReason: string | null;
  readonly version: number;
}

export interface CaseList {
  readonly items: readonly CaseSummary[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface CaseSurvey {
  readonly id: string;
  readonly revision: number;
  readonly captureVersion: number;
  readonly status: string;
  readonly assignedSurveyorSubject: string;
  readonly captureMethod: string;
  readonly pointCount: number;
  readonly submittedAt: string | null;
  readonly submittedGeometry: GeoJsonGeometry | null;
  readonly qaBasis: string | null;
  readonly review: {
    readonly id: string;
    readonly decision: string;
    readonly surveyCaptureVersion: number;
    readonly reason: string | null;
    readonly successorSurveyId: string | null;
    readonly decidedBySubject: string;
    readonly decidedAt: string;
  } | null;
}

export interface ProposalSummary {
  readonly id: string;
  readonly proposalRef: string;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly caseRef: string;
  readonly status: 'REQUESTED' | 'UNDER_REVIEW' | 'REJECTED' | 'WITHDRAWN';
  readonly label: string;
  readonly applied: false;
  readonly requestedBySubject: string;
  readonly requestedAt: string;
  readonly proposedGeometrySha256: string;
}

export interface CaseDetail {
  readonly case: CaseSummary;
  readonly parcelStatus: string;
  readonly acceptedSurveyReviewId: string | null;
  readonly surveys: readonly CaseSurvey[];
  readonly validation: GeometryValidation | null;
  readonly events: readonly {
    readonly eventType: string;
    readonly surveyId: string | null;
    readonly actorSubject: string;
    readonly detail: string | null;
    readonly recordedAt: string;
  }[];
  readonly evidence: readonly FieldEvidence[];
  readonly proposals: readonly ProposalSummary[];
  readonly allowedActions: readonly string[];
  readonly notice: string;
  readonly evidenceNotice: string;
}

export interface ProposalList {
  readonly items: readonly ProposalSummary[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
  readonly notice: string;
}

export interface ProposalDetail {
  readonly id: string;
  readonly proposalRef: string;
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly parcelStatus: string;
  readonly districtCode: string;
  readonly resurveyCaseId: string;
  readonly caseRef: string;
  readonly sourceSurveyId: string;
  readonly sourceSurveyRevision: number;
  readonly sourceCaptureVersion: number;
  readonly sourceQaReviewId: string;
  readonly currentVersionNo: number;
  readonly currentGeometry: GeoJsonGeometry;
  readonly currentGeometrySha256: string;
  readonly liveGeometrySha256: string;
  readonly registeredBoundaryUnchanged: boolean;
  readonly proposedGeometry: GeoJsonGeometry;
  readonly proposedGeometrySha256: string;
  readonly geometryHashAlgorithm: string;
  readonly proposedAreaSqm: number;
  readonly proposedPerimeterM: number;
  readonly currentAreaSqm: number;
  readonly currentPerimeterM: number;
  readonly measurementSrid: number;
  readonly reason: string;
  readonly status: ProposalSummary['status'];
  readonly label: string;
  readonly applied: false;
  readonly requestedBySubject: string;
  readonly requestedAt: string;
  readonly reviewStartedBySubject: string | null;
  readonly reviewStartedAt: string | null;
  readonly decidedBySubject: string | null;
  readonly decidedAt: string | null;
  readonly decisionReason: string | null;
  readonly withdrawnBySubject: string | null;
  readonly withdrawnAt: string | null;
  readonly withdrawReason: string | null;
  readonly version: number;
  readonly events: readonly {
    readonly eventType: string;
    readonly actorSubject: string;
    readonly note: string | null;
    readonly recordedAt: string;
  }[];
  readonly evidence: readonly FieldEvidence[];
  readonly allowedActions: readonly string[];
  readonly dependency: string;
  readonly notice: string;
}

export interface StatusHistoryItem {
  readonly fromStatus: string | null;
  readonly toStatus: string;
  readonly effectiveAt: string | null;
  readonly recordedAt: string;
  readonly actorSubject: string;
  readonly origin: string;
  readonly note: string | null;
}

export interface GisWorkspace {
  readonly parcelId: string;
  readonly parcelRef: string;
  readonly districtCode: string;
  readonly status: string;
  readonly ledgerStatus: string;
  readonly geometry: GeoJsonGeometry;
  readonly areaSqm: number;
  readonly perimeterM: number;
  readonly measurementSrid: number;
  readonly liveGeometrySha256: string;
  readonly geometryHashAlgorithm: string;
  readonly boundaryHistory: readonly {
    readonly versionNo: number;
    readonly recordedAt: string;
    readonly areaSqm: number;
    readonly perimeterM: number;
    readonly measurementSrid: number;
    readonly sourceSurveyId: string | null;
    readonly geometrySha256: string;
    readonly geometry: GeoJsonGeometry;
  }[];
  readonly statusHistory: readonly StatusHistoryItem[];
  readonly nearby: readonly {
    readonly parcelId: string;
    readonly parcelRef: string;
    readonly status: string;
    readonly relationship: 'TOUCHING' | 'OVERLAP' | 'NEARBY';
    readonly geometry: GeoJsonGeometry;
  }[];
  readonly overlaps: readonly string[];
  readonly restrictedOverlay: {
    readonly available: boolean;
    readonly label: string;
    readonly active: boolean | null;
    readonly activeRestrictions: number | null;
    readonly enforced: false | null;
  } | null;
  readonly disputedOverlay: { readonly available: boolean; readonly label: string };
  readonly resurveyCases: readonly CaseSummary[];
  readonly proposals: readonly ProposalSummary[];
  readonly exportAllowed: boolean;
  readonly notice: string;
}

/** Evidence kinds accepted by the API (descriptive; LEGAL VALIDATION REQUIRED). */
export const EVIDENCE_KINDS = [
  'BOUNDARY_MARKER',
  'WITNESS_STATEMENT',
  'NEIGHBOUR_ACKNOWLEDGEMENT',
  'SITE_PHOTO',
  'SURVEY_DOCUMENT',
  'OTHER',
] as const;

export const ACKNOWLEDGEMENTS = ['ACKNOWLEDGED', 'OBJECTED', 'NOT_AVAILABLE'] as const;

export const CAPTURE_METHODS = ['GNSS_HANDHELD', 'GNSS_RTK', 'TOTAL_STATION', 'DIGITISED'] as const;
