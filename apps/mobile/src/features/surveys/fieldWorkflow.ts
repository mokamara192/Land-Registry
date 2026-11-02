import { runSyncOnce, type SyncApiPort, type SyncOutcome, type SyncStoragePort } from './syncEngine';
import { newIdempotencyKey, newStableOperationId } from './idempotency';
import type { FieldPoint, LocalSurvey, PendingOperation } from './domain';
import type { AssignedSurvey } from './surveyApi';
import type { LocalPhoto } from './offlineStore';
import { toQaFeedback, type QaFeedback } from './qaFeedback';

/**
 * Shared field-workflow orchestration (ADR-0011 constraint 6).
 *
 * Field capture writes only to encrypted local storage. Sync/submit then builds
 * a durable dependency chain:
 *
 *   unsynced points → each unsent photo → submit-for-review
 *
 * Each remote mutation resolves the persisted server capture version at execution
 * time in `syncEngine`, because the server increments that version after every
 * point sync and every photo. This is safe across restart, retry and app close:
 * the entire dependency graph and its idempotency keys remain in the outbox.
 */

export interface FieldStore extends SyncStoragePort {
  saveSurvey(survey: Omit<LocalSurvey, 'points'>): Promise<void>;
  /** PR2-M3 C-7: cache (or clear) the server's structured QA feedback for offline reading. */
  saveQaFeedback(surveyId: string, feedback: QaFeedback | null): Promise<void>;
  getSurvey(surveyId: string): Promise<LocalSurvey | null>;
  appendPoint(surveyId: string, point: FieldPoint): Promise<void>;
  updateNotes(surveyId: string, notes: string | null): Promise<void>;
  listUnsentPoints(surveyId: string): Promise<readonly FieldPoint[]>;
  listPhotos(surveyId: string): Promise<readonly LocalPhoto[]>;
}

/** Bring an assignment into encrypted local storage for offline fieldwork. */
export async function downloadForFieldwork(store: FieldStore, assignment: AssignedSurvey): Promise<void> {
  const existing = await store.getSurvey(assignment.id);
  await store.saveSurvey({
    id: assignment.id,
    serverVersion: assignment.version,
    state: existing?.state ?? 'DOWNLOADED_FOR_FIELDWORK',
    assignmentInstructions: assignment.assignmentInstructions,
    notes: existing?.notes ?? null,
    lastSuccessfulSyncAt: existing?.lastSuccessfulSyncAt ?? null,
    lastError: null,
  });
  // Only the structured server field counts; the instructions stay ordinary text.
  await store.saveQaFeedback(assignment.id, toQaFeedback(assignment.qaFeedback));
}

/** Append one explicitly captured GNSS point to encrypted local storage. */
export async function captureFieldPoint(
  store: FieldStore,
  surveyId: string,
  fix: {
    latitude: number;
    longitude: number;
    accuracyM: number | null;
    altitudeM: number | null;
    verticalAccuracyM?: number | null;
    capturedAt: string;
    source: string;
  },
): Promise<FieldPoint> {
  const survey = await store.getSurvey(surveyId);
  if (survey === null) throw new Error('Download the assigned survey before capturing field points.');
  const point: FieldPoint = {
    clientPointUuid: newStableOperationId('pt'),
    sequence: survey.points.length + 1,
    latitude: fix.latitude,
    longitude: fix.longitude,
    horizontalAccuracyM: fix.accuracyM,
    altitudeM: fix.altitudeM,
    verticalAccuracyM: fix.verticalAccuracyM ?? null,
    capturedAt: fix.capturedAt,
    source: fix.source,
  };
  await store.appendPoint(surveyId, point);
  if (survey.state === 'DOWNLOADED_FOR_FIELDWORK') {
    await store.setSurveyState(surveyId, { state: 'IN_PROGRESS' });
  }
  return point;
}

function op(
  surveyId: string,
  type: PendingOperation['type'],
  dependencies: readonly string[],
  payload: object,
  now: Date,
): PendingOperation {
  const prefix = type === 'SYNC_POINTS' ? 'op-sync' : type === 'UPLOAD_PHOTO' ? 'op-photo' : 'op-submit';
  return {
    id: newStableOperationId(prefix),
    surveyId,
    type,
    idempotencyKey: newIdempotencyKey(type.toLowerCase()),
    dependencies,
    payload: JSON.stringify(payload),
    createdAt: now.toISOString(),
    retryCount: 0,
    nextAttemptAt: now.toISOString(),
    lastFailure: null,
  };
}

function pendingForSurvey(operations: readonly PendingOperation[], surveyId: string): readonly PendingOperation[] {
  return operations.filter((operation) => operation.surveyId === surveyId);
}

/**
 * Queue point sync only when unsent points exist and a sync is not already
 * durable in the outbox. Returns its id for later dependencies, or null.
 */
export async function queuePointSync(
  store: FieldStore,
  surveyId: string,
  now: Date = new Date(),
): Promise<string | null> {
  const pending = pendingForSurvey(await store.pendingOperations(), surveyId);
  const existing = pending.find((operation) => operation.type === 'SYNC_POINTS');
  if (existing !== undefined) return existing.id;

  const points = await store.listUnsentPoints(surveyId);
  if (points.length === 0) return null;
  const operation = op(surveyId, 'SYNC_POINTS', [], { kind: 'SYNC_POINTS', points }, now);
  await store.enqueue(operation);
  await store.setSurveyState(surveyId, { state: 'READY_TO_SYNC', lastError: null });
  return operation.id;
}

function queuedPhotoIds(operations: readonly PendingOperation[]): ReadonlySet<string> {
  const ids = new Set<string>();
  for (const operation of operations) {
    if (operation.type !== 'UPLOAD_PHOTO') continue;
    const payload = JSON.parse(operation.payload) as { photoId?: unknown };
    if (typeof payload.photoId === 'string') ids.add(payload.photoId);
  }
  return ids;
}

/** Queue every locally stored but not-yet-uploaded photo after point sync. */
export async function queuePhotoUploads(
  store: FieldStore,
  surveyId: string,
  pointSyncId: string | null,
  now: Date = new Date(),
): Promise<readonly string[]> {
  const pending = pendingForSurvey(await store.pendingOperations(), surveyId);
  const alreadyQueued = queuedPhotoIds(pending);
  const photos = await store.listPhotos(surveyId);
  const newOperations: PendingOperation[] = [];
  const dependencies = pointSyncId === null ? [] : [pointSyncId];

  for (const photo of photos) {
    if (photo.uploaded || alreadyQueued.has(photo.id)) continue;
    const extension = photo.mimeType === 'image/png' ? 'png' : 'jpg';
    newOperations.push(
      op(
        surveyId,
        'UPLOAD_PHOTO',
        dependencies,
        {
          kind: 'UPLOAD_PHOTO',
          photoId: photo.id,
          filePath: photo.filePath,
          mimeType: photo.mimeType,
          fileName: `survey-${surveyId}-${photo.id}.${extension}`,
        },
        now,
      ),
    );
  }

  for (const operation of newOperations) await store.enqueue(operation);
  if (newOperations.length > 0) {
    await store.setSurveyState(surveyId, { state: 'READY_TO_SYNC', lastError: null });
  }
  return newOperations.map((operation) => operation.id);
}

/** Queue the currently available point/photo work; safe to call repeatedly. */
export async function queueFieldworkSync(
  store: FieldStore,
  surveyId: string,
  now: Date = new Date(),
): Promise<readonly string[]> {
  const pointSyncId = await queuePointSync(store, surveyId, now);
  const photoIds = await queuePhotoUploads(store, surveyId, pointSyncId, now);
  return pointSyncId === null ? photoIds : [pointSyncId, ...photoIds];
}

/**
 * Queue one submit only after all currently outstanding point/photo operations.
 * The submit payload deliberately contains no version: the engine obtains the
 * persisted version immediately before calling the API.
 */
export async function queueSubmit(
  store: FieldStore,
  surveyId: string,
  dependencies: readonly string[],
  now: Date = new Date(),
): Promise<string> {
  const pending = pendingForSurvey(await store.pendingOperations(), surveyId);
  const existing = pending.find((operation) => operation.type === 'SUBMIT_SURVEY');
  if (existing !== undefined) return existing.id;

  const operation = op(surveyId, 'SUBMIT_SURVEY', dependencies, { kind: 'SUBMIT_SURVEY' }, now);
  await store.enqueue(operation);
  await store.setSurveyState(surveyId, { state: 'READY_TO_SYNC', lastError: null });
  return operation.id;
}

/** Queue all work needed before a submit, in its required dependency order. */
export async function queueSubmissionWorkflow(
  store: FieldStore,
  surveyId: string,
  now: Date = new Date(),
): Promise<void> {
  const dependencies = await queueFieldworkSync(store, surveyId, now);
  const existing = pendingForSurvey(await store.pendingOperations(), surveyId)
    .filter((operation) => operation.type !== 'SUBMIT_SURVEY')
    .map((operation) => operation.id);
  await queueSubmit(store, surveyId, [...new Set([...dependencies, ...existing])], now);
}

/** Drain the durable outbox once, surfacing a UI-renderable outcome. */
export function synchronise(store: FieldStore, api: SyncApiPort, now: Date = new Date()): Promise<SyncOutcome> {
  return runSyncOnce(store, api, now);
}

export function describeOutcome(outcome: SyncOutcome): string {
  if (outcome.authRequired) {
    return 'Your session expired. Sign in again; your field data is kept safely on this device.';
  }
  if (outcome.conflicts.length > 0) {
    return 'Some work needs your attention. It was kept, not discarded.';
  }
  if (outcome.state === 'SYNCED') {
    return outcome.completed > 0 ? 'All queued work synced.' : 'Nothing was waiting to sync.';
  }
  if (outcome.state === 'PENDING') return 'Some work is still queued and will retry.';
  return 'Sync finished.';
}
