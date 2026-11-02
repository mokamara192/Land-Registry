import type { FieldPoint, LocalSurvey, PendingOperation } from '../src/features/surveys/domain';
import {
  captureFieldPoint,
  describeOutcome,
  downloadForFieldwork,
  queueFieldworkSync,
  queuePointSync,
  queueSubmissionWorkflow,
  type FieldStore,
} from '../src/features/surveys/fieldWorkflow';
import type { LocalPhoto } from '../src/features/surveys/offlineStore';
import type { QaFeedback } from '../src/features/surveys/qaFeedback';
import type { AssignedSurvey } from '../src/features/surveys/surveyApi';

function assignment(overrides: Partial<AssignedSurvey> = {}): AssignedSurvey {
  return {
    id: 'survey-1', surveyPurpose: 'Boundary survey', status: 'ASSIGNED', version: 1,
    captureMethod: 'GNSS', horizontalAccuracyTargetM: 10, assignmentInstructions: 'North plot',
    pointCount: 0, updatedAt: '2026-10-21T00:00:00.000Z', ...overrides,
  };
}

class MemoryStore implements FieldStore {
  tasks = new Map<string, Omit<LocalSurvey, 'points'>>();
  points = new Map<string, Array<FieldPoint & { synced: boolean }>>();
  photos = new Map<string, LocalPhoto[]>();
  queue: PendingOperation[] = [];
  qaFeedback = new Map<string, QaFeedback>();

  async saveSurvey(survey: Omit<LocalSurvey, 'points'>): Promise<void> {
    this.tasks.set(survey.id, survey);
    if (!this.points.has(survey.id)) this.points.set(survey.id, []);
    if (!this.photos.has(survey.id)) this.photos.set(survey.id, []);
  }
  async saveQaFeedback(surveyId: string, feedback: QaFeedback | null): Promise<void> {
    if (feedback === null) this.qaFeedback.delete(surveyId);
    else this.qaFeedback.set(surveyId, feedback);
  }
  async getSurvey(surveyId: string): Promise<LocalSurvey | null> {
    const task = this.tasks.get(surveyId);
    if (task === undefined) return null;
    return { ...task, points: (this.points.get(surveyId) ?? []).map(({ synced: _synced, ...point }) => point) };
  }
  async getSurveyVersion(surveyId: string): Promise<number | null> {
    return (await this.getSurvey(surveyId))?.serverVersion ?? null;
  }
  async appendPoint(surveyId: string, point: FieldPoint): Promise<void> {
    this.points.set(surveyId, [...(this.points.get(surveyId) ?? []), { ...point, synced: false }]);
  }
  async listUnsentPoints(surveyId: string): Promise<readonly FieldPoint[]> {
    return (this.points.get(surveyId) ?? []).filter((point) => !point.synced).map(({ synced: _synced, ...point }) => point);
  }
  async markPointsSynced(surveyId: string): Promise<void> {
    this.points.set(surveyId, (this.points.get(surveyId) ?? []).map((point) => ({ ...point, synced: true })));
  }
  async updateNotes(surveyId: string, notes: string | null): Promise<void> {
    const task = this.tasks.get(surveyId);
    if (task !== undefined) this.tasks.set(surveyId, { ...task, notes });
  }
  async setSurveyState(
    surveyId: string,
    patch: { state?: string; serverVersion?: number; lastError?: string | null; lastSuccessfulSyncAt?: string | null },
  ): Promise<void> {
    const task = this.tasks.get(surveyId);
    if (task === undefined) return;
    this.tasks.set(surveyId, {
      ...task,
      state: (patch.state as LocalSurvey['state']) ?? task.state,
      serverVersion: patch.serverVersion ?? task.serverVersion,
      lastError: patch.lastError !== undefined ? patch.lastError : task.lastError,
      lastSuccessfulSyncAt: patch.lastSuccessfulSyncAt !== undefined ? patch.lastSuccessfulSyncAt : task.lastSuccessfulSyncAt,
    });
  }
  async listPhotos(surveyId: string): Promise<readonly LocalPhoto[]> { return this.photos.get(surveyId) ?? []; }
  async markPhotoUploaded(photoId: string, serverId: string, sha256: string): Promise<void> {
    for (const [surveyId, photos] of this.photos) {
      this.photos.set(surveyId, photos.map((photo) => photo.id === photoId ? { ...photo, uploaded: true, serverId, sha256 } : photo));
    }
  }
  async enqueue(operation: PendingOperation): Promise<void> { this.queue = this.queue.filter((item) => item.id !== operation.id).concat(operation); }
  async markOperationDone(id: string): Promise<void> { this.queue = this.queue.filter((item) => item.id !== id); }
  async pendingOperations(): Promise<readonly PendingOperation[]> { return this.queue; }
}

type RandomSource = { getRandomValues<T extends ArrayBufferView>(values: T): T };

beforeAll(() => {
  const holder = globalThis as { crypto?: RandomSource };
  if (holder.crypto === undefined) {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    holder.crypto = (require('node:crypto') as { webcrypto: RandomSource }).webcrypto;
  }
});

describe('M5 field workflow orchestration', () => {
  it('downloads an assignment into local storage as ready for fieldwork', async () => {
    const store = new MemoryStore();
    await downloadForFieldwork(store, assignment());
    expect(await store.getSurvey('survey-1')).toMatchObject({ state: 'DOWNLOADED_FOR_FIELDWORK', serverVersion: 1 });
  });

  it('preserves local progress when re-downloading an in-progress survey', async () => {
    const store = new MemoryStore();
    await downloadForFieldwork(store, assignment());
    await captureFieldPoint(store, 'survey-1', fix());
    await downloadForFieldwork(store, assignment({ version: 2 }));
    const local = await store.getSurvey('survey-1');
    expect(local?.state).toBe('IN_PROGRESS');
    expect(local?.points).toHaveLength(1);
    expect(local?.serverVersion).toBe(2);
  });

  it('assigns monotonic point sequences and flips state on first capture', async () => {
    const store = new MemoryStore();
    await downloadForFieldwork(store, assignment());
    await captureFieldPoint(store, 'survey-1', fix());
    await captureFieldPoint(store, 'survey-1', fix());
    const local = await store.getSurvey('survey-1');
    expect(local?.state).toBe('IN_PROGRESS');
    expect(local?.points.map((point) => point.sequence)).toEqual([1, 2]);
  });

  it('queues only unsent points and avoids duplicate point-sync operations', async () => {
    const store = new MemoryStore();
    await downloadForFieldwork(store, assignment({ version: 3 }));
    await captureFieldPoint(store, 'survey-1', fix());
    const first = await queuePointSync(store, 'survey-1');
    const second = await queuePointSync(store, 'survey-1');
    const sync = store.queue.find((operation) => operation.type === 'SYNC_POINTS')!;
    expect(first).toBe(second);
    expect(store.queue).toHaveLength(1);
    expect(JSON.parse(sync.payload)).toMatchObject({ kind: 'SYNC_POINTS', points: [{ sequence: 1 }] });
    expect(JSON.parse(sync.payload)).not.toHaveProperty('expectedVersion');
  });

  it('queues field photo uploads after points and submission after both', async () => {
    const store = new MemoryStore();
    await downloadForFieldwork(store, assignment());
    await captureFieldPoint(store, 'survey-1', fix());
    store.photos.set('survey-1', [{
      id: 'photo-1', surveyId: 'survey-1', filePath: 'file:///parcel.jpg', mimeType: 'image/jpeg', sha256: null,
      capturedAt: '2026-10-21T10:00:00.000Z', uploaded: false, serverId: null,
    }]);

    await queueFieldworkSync(store, 'survey-1');
    await queueSubmissionWorkflow(store, 'survey-1');
    const sync = store.queue.find((operation) => operation.type === 'SYNC_POINTS')!;
    const photo = store.queue.find((operation) => operation.type === 'UPLOAD_PHOTO')!;
    const submit = store.queue.find((operation) => operation.type === 'SUBMIT_SURVEY')!;
    expect(photo.dependencies).toEqual([sync.id]);
    expect(submit.dependencies).toEqual(expect.arrayContaining([sync.id, photo.id]));
    expect(JSON.parse(submit.payload)).toEqual({ kind: 'SUBMIT_SURVEY' });
  });

  it('does not queue a point sync when every local point was already confirmed', async () => {
    const store = new MemoryStore();
    await downloadForFieldwork(store, assignment());
    await captureFieldPoint(store, 'survey-1', fix());
    await store.markPointsSynced('survey-1');
    expect(await queuePointSync(store, 'survey-1')).toBeNull();
  });

  it('caches the structured QA return of a revision for offline reading (C-7)', async () => {
    const store = new MemoryStore();
    const qaFeedback = { status: 'QA_RETURNED', revision: 1, reason: 'Synthetic: corner 2 is outside tolerance.' };
    await downloadForFieldwork(store, assignment({ id: 'survey-2', assignmentInstructions: 'Re-walk corner 2.', qaFeedback }));
    expect(await store.getSurvey('survey-2')).toMatchObject({
      state: 'DOWNLOADED_FOR_FIELDWORK',
      assignmentInstructions: 'Re-walk corner 2.',
    });
    expect(store.qaFeedback.get('survey-2')).toEqual(qaFeedback);
    expect(store.queue).toHaveLength(0);
  });

  it('never caches instruction text that merely imitates a QA return (C-7)', async () => {
    const store = new MemoryStore();
    const imitation = 'QA RETURNED (revision 1): Synthetic staff text, not a QA decision.';
    await downloadForFieldwork(store, assignment({ id: 'survey-3', assignmentInstructions: imitation }));
    expect((await store.getSurvey('survey-3'))?.assignmentInstructions).toBe(imitation);
    expect(store.qaFeedback.has('survey-3')).toBe(false);
  });

  it('clears a cached QA return when the server no longer reports one (C-7)', async () => {
    const store = new MemoryStore();
    const qaFeedback = { status: 'QA_RETURNED', revision: 1, reason: 'Synthetic reason.' };
    await downloadForFieldwork(store, assignment({ id: 'survey-4', qaFeedback }));
    await downloadForFieldwork(store, assignment({ id: 'survey-4', qaFeedback: null }));
    expect(store.qaFeedback.has('survey-4')).toBe(false);
  });

  it('describes outcomes without ever implying work was lost', () => {
    expect(describeOutcome({ processed: 1, completed: 1, state: 'SYNCED', conflicts: [], authRequired: false })).toMatch(/synced/i);
    expect(describeOutcome({ processed: 1, completed: 0, state: 'ATTENTION', conflicts: ['s'], authRequired: false })).toMatch(/kept, not discarded/i);
    expect(describeOutcome({ processed: 0, completed: 0, state: 'ATTENTION', conflicts: [], authRequired: true })).toMatch(/kept safely/i);
  });
});

function fix(): Parameters<typeof captureFieldPoint>[2] {
  return {
    latitude: 8.48, longitude: -13.23, accuracyM: 6, altitudeM: 12,
    capturedAt: '2026-10-21T10:00:00.000Z', source: 'GNSS',
  };
}
