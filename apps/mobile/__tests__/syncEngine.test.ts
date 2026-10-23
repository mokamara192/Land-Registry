import type { FieldPoint, PendingOperation } from '../src/features/surveys/domain';
import {
  runSyncOnce,
  type SyncApiPort,
  type SyncStoragePort,
} from '../src/features/surveys/syncEngine';
import type { AuthedResult } from '../src/services/apiClient';

function point(): FieldPoint {
  return {
    clientPointUuid: 'pt-1',
    sequence: 1,
    latitude: 8.48,
    longitude: -13.23,
    horizontalAccuracyM: 5,
    altitudeM: null,
    verticalAccuracyM: null,
    capturedAt: '2026-10-22T12:00:00.000Z',
    source: 'GNSS',
  };
}

function op(
  id: string,
  type: PendingOperation['type'],
  payload: object,
  dependencies: readonly string[] = [],
): PendingOperation {
  return {
    id,
    surveyId: 'survey-1',
    type,
    idempotencyKey: `${id}-key`,
    dependencies,
    payload: JSON.stringify(payload),
    createdAt: '2026-10-22T12:00:00.000Z',
    retryCount: 0,
    nextAttemptAt: '2026-10-22T12:00:00.000Z',
    lastFailure: null,
  };
}

class FakeStore implements SyncStoragePort {
  queue: PendingOperation[];
  version = 1;
  pointsSynced = false;
  photos = new Map<string, { serverId: string; sha256: string }>();
  states: Record<string, { state?: string; serverVersion?: number; lastError?: string | null }> = {};

  constructor(initial: PendingOperation[]) {
    this.queue = [...initial];
  }
  async pendingOperations(): Promise<readonly PendingOperation[]> { return this.queue; }
  async enqueue(operation: PendingOperation): Promise<void> {
    this.queue = this.queue.filter((item) => item.id !== operation.id).concat(operation);
  }
  async markOperationDone(id: string): Promise<void> {
    this.queue = this.queue.filter((item) => item.id !== id);
  }
  async getSurveyVersion(): Promise<number | null> { return this.version; }
  async markPointsSynced(): Promise<void> { this.pointsSynced = true; }
  async markPhotoUploaded(photoId: string, serverId: string, sha256: string): Promise<void> {
    this.photos.set(photoId, { serverId, sha256 });
  }
  async setSurveyState(
    surveyId: string,
    patch: {
      state?: string;
      serverVersion?: number;
      lastError?: string | null;
      lastSuccessfulSyncAt?: string | null;
      submittedAt?: string | null;
    },
  ): Promise<void> {
    if (patch.serverVersion !== undefined) this.version = patch.serverVersion;
    this.states[surveyId] = { ...this.states[surveyId], ...patch };
  }
}

const okResult = <T>(data: T): AuthedResult<T> => ({ ok: true, status: 200, data });
const errResult = <T>(status: number): AuthedResult<T> => ({ ok: false, status, error: 'x' });

function api(overrides: Partial<SyncApiPort> = {}): SyncApiPort {
  return {
    getAccessToken: async () => 'token',
    syncPoints: async (_surveyId, expectedVersion) => okResult({ version: expectedVersion + 1 }),
    uploadPhoto: async (_surveyId, expectedVersion) => okResult({ id: 'server-photo', sha256: 'digest', version: expectedVersion + 1 }),
    submit: async (_surveyId, expectedVersion) => okResult({
      status: 'SUBMITTED_FOR_REVIEW',
      version: expectedVersion + 1,
      submittedAt: '2026-10-22T12:05:00.000Z',
    }),
    ...overrides,
  };
}

describe('M5 sync engine', () => {
  it('drains points, photo and submission in one dependency-ordered pass with advanced versions', async () => {
    const calls: string[] = [];
    const store = new FakeStore([
      op('submit-1', 'SUBMIT_SURVEY', { kind: 'SUBMIT_SURVEY' }, ['sync-1', 'photo-1']),
      op('photo-1', 'UPLOAD_PHOTO', {
        kind: 'UPLOAD_PHOTO', photoId: 'local-photo-1', filePath: 'file:///photo.jpg', mimeType: 'image/jpeg', fileName: 'photo.jpg',
      }, ['sync-1']),
      op('sync-1', 'SYNC_POINTS', { kind: 'SYNC_POINTS', points: [point()] }),
    ]);
    const result = await runSyncOnce(store, api({
      syncPoints: async (_id, version) => { calls.push(`points:${version}`); return okResult({ version: version + 1 }); },
      uploadPhoto: async (_id, version) => { calls.push(`photo:${version}`); return okResult({ id: 'server-photo', sha256: 'digest', version: version + 1 }); },
      submit: async (_id, version) => {
        calls.push(`submit:${version}`);
        return okResult({ status: 'SUBMITTED_FOR_REVIEW', version: version + 1, submittedAt: '2026-10-22T12:05:00.000Z' });
      },
    }), new Date('2026-10-22T12:00:01.000Z'));

    expect(calls).toEqual(['points:1', 'photo:2', 'submit:3']);
    expect(result).toMatchObject({ completed: 3, state: 'SYNCED' });
    expect(store.queue).toEqual([]);
    expect(store.pointsSynced).toBe(true);
    expect(store.photos.get('local-photo-1')).toEqual({ serverId: 'server-photo', sha256: 'digest' });
    expect(store.version).toBe(4);
    expect(store.states['survey-1']?.state).toBe('SUBMITTED_FOR_REVIEW');
  });

  it('preserves all work and requires reauthentication on auth expiry', async () => {
    const store = new FakeStore([op('sync-1', 'SYNC_POINTS', { kind: 'SYNC_POINTS', points: [point()] })]);
    const result = await runSyncOnce(store, api({ syncPoints: async () => errResult(401) }));
    expect(result.authRequired).toBe(true);
    expect(store.queue).toHaveLength(1);
    expect(store.states['survey-1']?.lastError).toBe('auth_expired');
  });

  it('surfaces reassignment/forbidden failure without discarding local work', async () => {
    const store = new FakeStore([op('sync-1', 'SYNC_POINTS', { kind: 'SYNC_POINTS', points: [point()] })]);
    const result = await runSyncOnce(store, api({ syncPoints: async () => errResult(403) }));
    expect(result.conflicts).toEqual(['survey-1']);
    expect(store.queue).toHaveLength(1);
    expect(store.states['survey-1']?.lastError).toBe('assignment_revoked');
  });

  it('requeues a transient failure with incremented retry metadata', async () => {
    const store = new FakeStore([op('sync-1', 'SYNC_POINTS', { kind: 'SYNC_POINTS', points: [point()] })]);
    const result = await runSyncOnce(store, api({ syncPoints: async () => errResult(503) }), new Date('2026-10-22T12:00:00.000Z'));
    expect(result.state).toBe('PENDING');
    expect(store.queue[0]?.retryCount).toBe(1);
  });

  it('does not retry a permanent validation failure', async () => {
    const store = new FakeStore([op('submit-1', 'SUBMIT_SURVEY', { kind: 'SUBMIT_SURVEY' })]);
    const result = await runSyncOnce(store, api({ submit: async () => errResult(422) }));
    expect(result.conflicts).toEqual(['survey-1']);
    expect(store.queue).toHaveLength(1);
    expect(store.queue[0]?.retryCount).toBe(0);
  });

  it('keeps work untouched when no token is available', async () => {
    const store = new FakeStore([op('sync-1', 'SYNC_POINTS', { kind: 'SYNC_POINTS', points: [point()] })]);
    const result = await runSyncOnce(store, api({ getAccessToken: async () => null }));
    expect(result).toMatchObject({ authRequired: true, processed: 0 });
    expect(store.queue).toHaveLength(1);
  });
});
