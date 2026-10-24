import { authenticatedFetch, type AuthedResult } from '../../services/apiClient';

/**
 * Server-owned application states. A citizen edits only DRAFT and
 * READY_FOR_SUBMISSION; every later state is set by an officer (PR1-M6).
 */
export type ApplicationStatus =
  | 'DRAFT'
  | 'READY_FOR_SUBMISSION'
  | 'SUBMITTED'
  | 'UNDER_REVIEW'
  | 'SURVEY_CORRECTION_REQUESTED'
  | 'SURVEY_ACCEPTED'
  | 'REGISTERED'
  | 'REJECTED';

/** Explicit allow-list: anything not listed is read-only to the citizen. */
export const CITIZEN_EDITABLE_STATUSES: readonly ApplicationStatus[] = [
  'DRAFT',
  'READY_FOR_SUBMISSION',
];

export function isCitizenEditable(status: ApplicationStatus): boolean {
  return CITIZEN_EDITABLE_STATUSES.includes(status);
}
export type DocumentType =
  | 'PROOF_OF_CLAIM'
  | 'DEED_OR_AGREEMENT'
  | 'SURVEY_SUPPORT'
  | 'IDENTITY_SUPPORT'
  | 'CONSENT_SUPPORT'
  | 'MISCELLANEOUS';

export interface ApplicationDocument {
  readonly id: string;
  readonly documentType: DocumentType;
  readonly versionNo: number;
  readonly originalFilename: string;
  readonly contentType: string;
  readonly sizeBytes: number;
  readonly sha256: string;
  readonly status: 'ACTIVE' | 'REMOVE_PENDING' | 'REMOVED';
  readonly uploadedAt: string;
}

export interface SubmissionRequirements {
  readonly complete: boolean;
  readonly missingFields: readonly string[];
  readonly missingDocumentTypes: readonly string[];
  readonly provisionalGeometryValid: boolean | null;
}

export interface CitizenApplication {
  readonly id: string;
  readonly referenceNo: string;
  readonly status: ApplicationStatus;
  readonly version: number;
  readonly districtCode: string | null;
  readonly communityCode: string | null;
  readonly applicantName: string | null;
  readonly contactEmail: string | null;
  readonly contactPhone: string | null;
  readonly propertyDescription: string | null;
  readonly approximateLocation: string | null;
  readonly proposedLandUse: string | null;
  readonly proposedTenureType: string | null;
  readonly acquisitionBasis: string | null;
  readonly neighbourDescriptions: string | null;
  readonly supportingNotes: string | null;
  readonly submittedAt: string | null;
  /** Simple server wording for the status (PR1-M6). */
  readonly statusLabel?: string;
  /** Prototype parcel reference once registered. Not a legal title. */
  readonly registeredParcelRef?: string | null;
  /** Citizen-facing rejection reason only; internal officer notes are never sent. */
  readonly decisionReason?: string | null;
  readonly documents: readonly ApplicationDocument[];
  readonly submissionRequirements: SubmissionRequirements;
}

export interface ApplicationList {
  readonly items: readonly CitizenApplication[];
  readonly page: number;
  readonly pageSize: number;
  readonly total: number;
}

export interface DraftInput {
  readonly expectedVersion: number;
  readonly applicantName?: string | null;
  readonly contactEmail?: string | null;
  readonly contactPhone?: string | null;
  readonly districtCode?: string | null;
  readonly communityCode?: string | null;
  readonly propertyDescription?: string | null;
  readonly approximateLocation?: string | null;
  readonly proposedLandUse?: string | null;
  readonly proposedTenureType?: string | null;
  readonly acquisitionBasis?: string | null;
  readonly neighbourDescriptions?: string | null;
  readonly supportingNotes?: string | null;
}

export async function listApplications(
  accessToken: string,
  page: number = 1,
  pageSize: number = 20,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<ApplicationList>> {
  return authenticatedFetch<ApplicationList>(
    `/api/v1/applications?page=${page}&pageSize=${pageSize}`,
    accessToken,
    undefined,
    fetchImpl,
  );
}

export async function getApplication(
  applicationId: string,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenApplication>> {
  return authenticatedFetch<CitizenApplication>(`/api/v1/applications/${applicationId}`, accessToken, undefined, fetchImpl);
}

export async function createApplication(
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenApplication>> {
  return authenticatedFetch<CitizenApplication>(
    '/api/v1/applications',
    accessToken,
    { method: 'POST' },
    fetchImpl,
  );
}

export async function saveApplication(
  applicationId: string,
  draft: DraftInput,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenApplication>> {
  return authenticatedFetch<CitizenApplication>(`/api/v1/applications/${applicationId}`, accessToken, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(draft),
  }, fetchImpl);
}

export async function submitApplication(
  applicationId: string,
  expectedVersion: number,
  idempotencyKey: string,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<CitizenApplication>> {
  return authenticatedFetch<CitizenApplication>(`/api/v1/applications/${applicationId}/submit`, accessToken, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({ expectedVersion }),
  }, fetchImpl);
}

/**
 * Upload a file URI selected by an OS/share integration.
 *
 * M4 deliberately does not claim a native picker: none is installed and a new
 * native dependency needs Android/iOS validation. This function is the single
 * API upload boundary, ready for an approved picker in a follow-up change.
 */
export async function uploadDocumentFromUri(
  applicationId: string,
  expectedVersion: number,
  documentType: DocumentType,
  fileUri: string,
  accessToken: string,
): Promise<AuthedResult<{ readonly document: ApplicationDocument; readonly applicationVersion: number }>> {
  const source = await fetch(fileUri);
  const blob = await source.blob();
  const body = new FormData();
  body.append('documentType', documentType);
  body.append('expectedVersion', String(expectedVersion));
  body.append('file', blob);
  // The initial fetch verifies a URI is readable before this multipart request;
  // the server remains authoritative for size/magic bytes/hash.
  return authenticatedFetch<{
    readonly document: ApplicationDocument;
    readonly applicationVersion: number;
  }>(`/api/v1/applications/${applicationId}/documents`, accessToken, {
    method: 'POST',
    body,
  });
}

export function readableStatus(status: ApplicationStatus): string {
  switch (status) {
    case 'DRAFT':
      return 'Draft';
    case 'READY_FOR_SUBMISSION':
      return 'Ready to submit';
    case 'SUBMITTED':
      return 'Submitted';
    case 'UNDER_REVIEW':
      return 'Under review';
    case 'SURVEY_CORRECTION_REQUESTED':
      return 'Survey correction required';
    case 'SURVEY_ACCEPTED':
      return 'Survey accepted';
    case 'REGISTERED':
      return 'Registered (prototype record)';
    case 'REJECTED':
      return 'Rejected';
  }
}
