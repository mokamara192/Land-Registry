import type { AuthedResult } from '../../services/apiClient';
import type { FieldPoint, PendingOperation, SyncState } from './domain';
import { classifySyncFailure, isRetryable, nextRetry, orderedReadyOperations } from './outbox';

/**
 * Durable field-workflow sync engine (ADR-0011 constraint 6).
 *
 * The UI never coordinates individual API calls. This engine drains the
 * encrypted outbox in dependency order, classifies real request outcomes (not
 * NetInfo guesses), retries only transient failures with bounded backoff, and
 * preserves conflicted work for explicit recovery.
 *
 * Capture version is resolved immediately before every mutable request. The API
 * advances it after point sync and after each photo upload, so embedding an old
 * expected version in a submit operation would guarantee a stale-version
 * conflict. Persisting each confirmed response version makes points → photos →
 * submission safe across restart, retry and app close.
 */

export interface SyncStoragePort {
  pendingOperations(): Promise<readonly PendingOperation[]>;
  enqueue(operation: PendingOperation): Promise<void>;
  markOperationDone(id: string): Promise<void>;
  getSurveyVersion(surveyId: string): Promise<number | null>;
  markPointsSynced(surveyId: string): Promise<void>;
  markPhotoUploaded(photoId: string, serverId: string, sha256: string): Promise<void>;
  setSurveyState(
    surveyId: string,
    patch: {
      state?: string;
      serverVersion?: number;
      lastError?: string | null;
      lastSuccessfulSyncAt?: string | null;
      submittedAt?: string | null;
    },
  ): Promise<void>;
}

export interface SyncApiPort {
  getAccessToken(): Promise<string | null>;
  syncPoints(
    surveyId: string,
    expectedVersion: number,
    points: readonly FieldPoint[],
    idempotencyKey: string,
    token: string,
  ): Promise<AuthedResult<{ version: number }>>;
  uploadPhoto(
    surveyId: string,
    expectedVersion: number,
    filePath: string,
    mimeType: string,
    fileName: string,
    idempotencyKey: string,
    token: string,
  ): Promise<AuthedResult<{ id: string; sha256: string; version: number }>>;
  submit(
    surveyId: string,
    expectedVersion: number,
    idempotencyKey: string,
    token: string,
  ): Promise<AuthedResult<{ status: string; version: number; submittedAt: string }>>;
}

export interface SyncOutcome {
  readonly processed: number;
  readonly completed: number;
  readonly state: SyncState;
  readonly conflicts: readonly string[];
  readonly authRequired: boolean;
}

interface PointSyncPayload {
  readonly kind: 'SYNC_POINTS';
  readonly points: readonly FieldPoint[];
}

interface PhotoUploadPayload {
  readonly kind: 'UPLOAD_PHOTO';
  readonly photoId: string;
  readonly filePath: string;
  readonly mimeType: string;
  readonly fileName: string;
}

interface SubmitPayload {
  readonly kind: 'SUBMIT_SURVEY';
}

type OperationPayload = PointSyncPayload | PhotoUploadPayload | SubmitPayload;

interface SyncSuccess {
  readonly version: number;
  readonly submittedAt?: string;
  readonly uploadedPhoto?: { readonly id: string; readonly sha256: string; readonly localId: string };
}

function parsePayload(operation: PendingOperation): OperationPayload {
  return JSON.parse(operation.payload) as OperationPayload;
}

function completedFromPreviousPasses(operations: readonly PendingOperation[]): Set<string> {
  const pendingIds = new Set(operations.map((operation) => operation.id));
  const completed = new Set<string>();
  for (const operation of operations) {
    for (const dependency of operation.dependencies) {
      if (!pendingIds.has(dependency)) completed.add(dependency);
    }
  }
  return completed;
}

async function currentVersion(storage: SyncStoragePort, surveyId: string): Promise<number> {
  const version = await storage.getSurveyVersion(surveyId);
  if (version === null) {
    throw new Error('The locally downloaded survey is missing its server version. Refresh the assignment before syncing.');
  }
  return version;
}

async function perform(
  storage: SyncStoragePort,
  api: SyncApiPort,
  operation: PendingOperation,
  token: string,
): Promise<AuthedResult<SyncSuccess>> {
  const payload = parsePayload(operation);
  const expectedVersion = await currentVersion(storage, operation.surveyId);

  if (payload.kind === 'SYNC_POINTS') {
    const result = await api.syncPoints(
      operation.surveyId,
      expectedVersion,
      payload.points,
      operation.idempotencyKey,
      token,
    );
    return result.ok ? { ok: true, status: result.status, data: { version: result.data.version } } : result;
  }

  if (payload.kind === 'UPLOAD_PHOTO') {
    const result = await api.uploadPhoto(
      operation.surveyId,
      expectedVersion,
      payload.filePath,
      payload.mimeType,
      payload.fileName,
      operation.idempotencyKey,
      token,
    );
    return result.ok
      ? {
          ok: true,
          status: result.status,
          data: {
            version: result.data.version,
            uploadedPhoto: { id: result.data.id, sha256: result.data.sha256, localId: payload.photoId },
          },
        }
      : result;
  }

  const result = await api.submit(operation.surveyId, expectedVersion, operation.idempotencyKey, token);
  return result.ok
    ? {
        ok: true,
        status: result.status,
        data: { version: result.data.version, submittedAt: result.data.submittedAt },
      }
    : result;
}

async function recordSuccess(
  storage: SyncStoragePort,
  operation: PendingOperation,
  now: Date,
  result: SyncSuccess,
): Promise<void> {
  const payload = parsePayload(operation);
  await storage.markOperationDone(operation.id);
  await storage.setSurveyState(operation.surveyId, {
    serverVersion: result.version,
    lastSuccessfulSyncAt: now.toISOString(),
    lastError: null,
  });

  if (payload.kind === 'SYNC_POINTS') {
    await storage.markPointsSynced(operation.surveyId);
  } else if (payload.kind === 'UPLOAD_PHOTO') {
    const uploaded = result.uploadedPhoto;
    if (uploaded === undefined) throw new Error('Photo upload completed without a server evidence reference.');
    await storage.markPhotoUploaded(uploaded.localId, uploaded.id, uploaded.sha256);
  } else {
    await storage.setSurveyState(operation.surveyId, {
      state: 'SUBMITTED_FOR_REVIEW',
      submittedAt: result.submittedAt ?? now.toISOString(),
      serverVersion: result.version,
      lastSuccessfulSyncAt: now.toISOString(),
      lastError: null,
    });
  }
}

/**
 * Drain every currently-ready operation once. The ready set is recomputed after
 * each success, so a point sync can advance the capture version and immediately
 * unlock dependent photo uploads and submission in the same user-initiated run.
 */
export async function runSyncOnce(
  storage: SyncStoragePort,
  api: SyncApiPort,
  now: Date = new Date(),
): Promise<SyncOutcome> {
  const token = await api.getAccessToken();
  if (token === null) {
    return { processed: 0, completed: 0, state: 'ATTENTION', conflicts: [], authRequired: true };
  }

  const conflicts: string[] = [];
  let processed = 0;
  let completed = 0;

  while (true) {
    const all = await storage.pendingOperations();
    const next = orderedReadyOperations(all, completedFromPreviousPasses(all), now)[0];
    if (next === undefined) break;

    processed += 1;
    let result: AuthedResult<SyncSuccess>;
    try {
      result = await perform(storage, api, next, token);
    } catch (error) {
      await storage.setSurveyState(next.surveyId, {
        state: 'ATTENTION',
        lastError: error instanceof Error ? 'local_version_missing' : 'local_sync_error',
      });
      conflicts.push(next.surveyId);
      break;
    }

    if (result.ok) {
      await recordSuccess(storage, next, now, result.data);
      completed += 1;
      continue;
    }

    const kind = classifySyncFailure(result.status);
    if (kind === 'AUTH') {
      await storage.setSurveyState(next.surveyId, { state: 'ATTENTION', lastError: 'auth_expired' });
      return { processed, completed, state: 'ATTENTION', conflicts, authRequired: true };
    }
    if (kind === 'CONFLICT' || kind === 'FORBIDDEN') {
      conflicts.push(next.surveyId);
      await storage.setSurveyState(next.surveyId, {
        state: 'ATTENTION',
        lastError: kind === 'CONFLICT' ? 'version_or_state_conflict' : 'assignment_revoked',
      });
      break;
    }
    if (isRetryable(kind)) {
      await storage.enqueue(nextRetry(next, kind, now));
      await storage.setSurveyState(next.surveyId, { lastError: `retry_${kind.toLowerCase()}` });
      break;
    }
    await storage.setSurveyState(next.surveyId, { state: 'ATTENTION', lastError: 'validation_failed' });
    conflicts.push(next.surveyId);
    break;
  }

  const state: SyncState =
    conflicts.length > 0
      ? 'ATTENTION'
      : (await storage.pendingOperations()).length > 0
        ? 'PENDING'
        : 'SYNCED';
  return { processed, completed, state, conflicts, authRequired: false };
}
