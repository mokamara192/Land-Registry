import { authenticatedFetch, type AuthedResult } from '../../services/apiClient';
import type { FieldPoint } from './domain';

export interface AssignedSurvey {
  readonly id: string;
  readonly surveyPurpose: string;
  readonly status: string;
  readonly version: number;
  readonly captureMethod: string;
  readonly horizontalAccuracyTargetM: number | null;
  readonly assignmentInstructions: string | null;
  readonly pointCount: number;
  readonly updatedAt: string;
  /**
   * PR2-M3 C-7: authoritative QA return of the previous revision, or null/absent.
   * Untyped on purpose: always read it through `toQaFeedback` (fail closed).
   */
  readonly qaFeedback?: unknown;
}

export interface AssignedSurveyList { readonly items: readonly AssignedSurvey[]; }

export interface SurveySyncResult {
  readonly surveyId: string;
  readonly status: string;
  readonly version: number;
  readonly points: readonly FieldPoint[];
  readonly replayed: boolean;
}

export async function listAssignedSurveys(accessToken: string, fetchImpl: typeof fetch = fetch): Promise<AuthedResult<AssignedSurveyList>> {
  return authenticatedFetch<AssignedSurveyList>('/api/v1/surveys/assigned', accessToken, undefined, fetchImpl);
}

export async function syncPoints(surveyId: string, expectedVersion: number, points: readonly FieldPoint[], idempotencyKey: string, accessToken: string, fetchImpl: typeof fetch = fetch): Promise<AuthedResult<SurveySyncResult>> {
  return authenticatedFetch<SurveySyncResult>(`/api/v1/surveys/${surveyId}/sync`, accessToken, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({ expectedVersion, points }),
  }, fetchImpl);
}

export async function submitSurvey(surveyId: string, expectedVersion: number, idempotencyKey: string, accessToken: string, fetchImpl: typeof fetch = fetch): Promise<AuthedResult<{ readonly id: string; readonly status: string; readonly version: number; readonly submittedAt: string }>> {
  return authenticatedFetch(`/api/v1/surveys/${surveyId}/submit`, accessToken, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({ expectedVersion }),
  }, fetchImpl);
}

export interface SurveyPhotoUploadResult {
  readonly id: string;
  readonly contentType: string;
  readonly sizeBytes: number;
  readonly sha256: string;
  readonly uploadedAt: string;
  readonly surveyVersion: number;
}

/**
 * Upload a single field photo as multipart/form-data.
 *
 * The server sniffs magic bytes, enforces size and recomputes the SHA-256
 * before accepting the object (ADR-0012), so a filename is never evidence.
 * `fileUri` is a durable path produced by the camera adapter. `Content-Type`
 * is intentionally left for the runtime to set the multipart boundary.
 */
export async function uploadSurveyPhoto(
  surveyId: string,
  expectedVersion: number,
  fileUri: string,
  mimeType: string,
  fileName: string,
  idempotencyKey: string,
  accessToken: string,
  fetchImpl: typeof fetch = fetch,
): Promise<AuthedResult<SurveyPhotoUploadResult>> {
  const form = new FormData();
  form.append('expectedVersion', String(expectedVersion));
  form.append('file', { uri: fileUri, name: fileName, type: mimeType } as unknown as Blob);
  return authenticatedFetch<SurveyPhotoUploadResult>(`/api/v1/surveys/${surveyId}/photos`, accessToken, {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: form,
  }, fetchImpl);
}
