import { getValidAccessToken } from '../auth/authService';
import type { AuthedResult } from '../../services/apiClient';
import type { FieldPoint } from './domain';
import type { SyncApiPort } from './syncEngine';
import { submitSurvey, syncPoints, uploadSurveyPhoto } from './surveyApi';

/** Concrete authenticated API port for the shared sync engine. */
export const liveSyncApi: SyncApiPort = {
  getAccessToken(): Promise<string | null> {
    return getValidAccessToken();
  },

  async syncPoints(
    surveyId: string,
    expectedVersion: number,
    points: readonly FieldPoint[],
    idempotencyKey: string,
    token: string,
  ): Promise<AuthedResult<{ version: number }>> {
    const result = await syncPoints(surveyId, expectedVersion, points, idempotencyKey, token);
    return result.ok ? { ok: true, status: result.status, data: { version: result.data.version } } : result;
  },

  async uploadPhoto(
    surveyId: string,
    expectedVersion: number,
    filePath: string,
    mimeType: string,
    fileName: string,
    idempotencyKey: string,
    token: string,
  ): Promise<AuthedResult<{ id: string; sha256: string; version: number }>> {
    const result = await uploadSurveyPhoto(
      surveyId,
      expectedVersion,
      filePath,
      mimeType,
      fileName,
      idempotencyKey,
      token,
    );
    return result.ok
      ? {
          ok: true,
          status: result.status,
          data: { id: result.data.id, sha256: result.data.sha256, version: result.data.surveyVersion },
        }
      : result;
  },

  async submit(
    surveyId: string,
    expectedVersion: number,
    idempotencyKey: string,
    token: string,
  ): Promise<AuthedResult<{ status: string; version: number; submittedAt: string }>> {
    const result = await submitSurvey(surveyId, expectedVersion, idempotencyKey, token);
    return result.ok
      ? {
          ok: true,
          status: result.status,
          data: { status: result.data.status, version: result.data.version, submittedAt: result.data.submittedAt },
        }
      : result;
  },
};
