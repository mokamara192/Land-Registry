/**
 * Encrypted offline store tests (ADR-0011 constraint 6).
 *
 * op-sqlite is a native adapter and cannot load under Jest, so it is mocked
 * with a tiny in-memory engine that understands only the handful of statements
 * the store issues. What is under test is the store's own logic: that it fails
 * CLOSED when SQLCipher is unavailable, and that assignments, points, the
 * outbox and photo metadata round-trip through it so a restart would find the
 * same data. The real SQLCipher-at-rest behaviour is proven separately on a
 * device and recorded in platform validation.
 */

// Jest only permits a mock factory to reference outer variables whose names are
// prefixed with `mock`. This flag lets a test force the SQLCipher-unavailable
// path to prove the store fails closed.
let mockSqlcipherEnabled = true;

interface Row {
  [column: string]: unknown;
}

// A deliberately minimal store: tables are arrays of row objects keyed by the
// primary key, matched to the exact statements offlineStore.ts runs.
jest.mock('@op-engineering/op-sqlite', () => {
  const tables = {
    survey_tasks: new Map<string, Row>(),
    survey_points_local: new Map<string, Row>(),
    outbox: new Map<string, Row>(),
    survey_photos_local: new Map<string, Row>(),
    sync_meta: new Map<string, Row>(),
  };

  function execute(sql: string, args: unknown[] = []): { rows: Row[] } {
    const text = sql.trim();
    if (text.startsWith('PRAGMA table_info(survey_photos_local)')) {
      return { rows: [{ name: 'mime_type' }] };
    }
    if (text.startsWith('PRAGMA') || text.startsWith('CREATE TABLE') || text.startsWith('ALTER TABLE')) {
      return { rows: [] };
    }
    if (text.startsWith('INSERT INTO survey_tasks')) {
      const [id, server_version, state, assignment_instructions, notes, last_successful_sync_at, last_error] = args;
      const existing = tables.survey_tasks.get(String(id));
      tables.survey_tasks.set(String(id), {
        ...existing,
        id,
        server_version,
        state,
        assignment_instructions,
        notes: existing?.notes ?? notes,
        last_successful_sync_at,
        last_error,
      });
      return { rows: [] };
    }
    if (text.startsWith('UPDATE survey_tasks SET notes')) {
      const [notes, , id] = args;
      const row = tables.survey_tasks.get(String(id));
      if (row !== undefined) row.notes = notes;
      return { rows: [] };
    }
    if (text.startsWith('UPDATE survey_tasks SET')) {
      const id = args[args.length - 1];
      const row = tables.survey_tasks.get(String(id));
      if (row !== undefined) {
        if (text.includes('state = ?')) row.state = findArg(text, args, 'state = ?');
        if (text.includes('server_version = ?')) row.server_version = findArg(text, args, 'server_version = ?');
        if (text.includes('last_error = ?')) row.last_error = findArg(text, args, 'last_error = ?');
        if (text.includes('last_successful_sync_at = ?')) {
          row.last_successful_sync_at = findArg(text, args, 'last_successful_sync_at = ?');
        }
      }
      return { rows: [] };
    }
    if (text.startsWith('INSERT INTO survey_points_local')) {
      const uuid = String(args[0]);
      tables.survey_points_local.set(uuid, {
        client_point_uuid: uuid,
        survey_id: args[1],
        sequence: args[2],
        latitude: args[3],
        longitude: args[4],
        horizontal_accuracy_m: args[5],
        altitude_m: args[6],
        vertical_accuracy_m: args[7],
        captured_at: args[8],
        source: args[9],
        synced: 0,
      });
      return { rows: [] };
    }
    if (text.startsWith('UPDATE survey_points_local SET synced = 1')) {
      const surveyId = String(args[0]);
      for (const row of tables.survey_points_local.values()) {
        if (row.survey_id === surveyId) row.synced = 1;
      }
      return { rows: [] };
    }
    if (text.startsWith('SELECT server_version FROM survey_tasks WHERE id')) {
      const row = tables.survey_tasks.get(String(args[0]));
      return { rows: row === undefined ? [] : [{ server_version: row.server_version }] };
    }
    if (text.startsWith('SELECT * FROM survey_tasks WHERE id')) {
      const row = tables.survey_tasks.get(String(args[0]));
      return { rows: row === undefined ? [] : [row] };
    }
    if (text.startsWith('SELECT * FROM survey_tasks')) {
      return { rows: [...tables.survey_tasks.values()] };
    }
    if (text.startsWith('SELECT * FROM survey_points_local WHERE survey_id')) {
      const surveyId = String(args[0]);
      return {
        rows: [...tables.survey_points_local.values()]
          .filter((row) => row.survey_id === surveyId && (!text.includes('synced = 0') || Number(row.synced) === 0))
          .sort((a, b) => Number(a.sequence) - Number(b.sequence)),
      };
    }
    if (text.startsWith('INSERT OR REPLACE INTO survey_photos_local')) {
      tables.survey_photos_local.set(String(args[0]), {
        id: args[0],
        survey_id: args[1],
        file_path: args[2],
        mime_type: args[3],
        sha256: args[4],
        captured_at: args[5],
        uploaded: args[6],
        server_id: args[7],
      });
      return { rows: [] };
    }
    if (text.startsWith('UPDATE survey_photos_local SET uploaded = 1')) {
      // UPDATE ... SET uploaded = 1, server_id = ?, sha256 = ? WHERE id = ?
      const row = tables.survey_photos_local.get(String(args[2]));
      if (row !== undefined) {
        row.uploaded = 1;
        row.server_id = args[0];
        row.sha256 = args[1];
      }
      return { rows: [] };
    }
    if (text.startsWith('SELECT * FROM survey_photos_local WHERE survey_id')) {
      const surveyId = String(args[0]);
      return { rows: [...tables.survey_photos_local.values()].filter((row) => row.survey_id === surveyId) };
    }
    if (text.startsWith('INSERT OR REPLACE INTO outbox')) {
      tables.outbox.set(String(args[0]), {
        id: args[0],
        survey_id: args[1],
        operation_type: args[2],
        idempotency_key: args[3],
        dependencies_json: args[4],
        payload: args[5],
        created_at: args[6],
        retry_count: args[7],
        next_attempt_at: args[8],
        last_failure: args[9],
      });
      return { rows: [] };
    }
    if (text.startsWith('SELECT * FROM outbox')) {
      return { rows: [...tables.outbox.values()] };
    }
    if (text.startsWith('DELETE FROM outbox WHERE id')) {
      tables.outbox.delete(String(args[0]));
      return { rows: [] };
    }
    if (text.startsWith('INSERT OR REPLACE INTO sync_meta')) {
      tables.sync_meta.set(String(args[0]), { key: args[0], value: args[1] });
      return { rows: [] };
    }
    if (text.startsWith('DELETE FROM sync_meta WHERE key = ?')) {
      tables.sync_meta.delete(String(args[0]));
      return { rows: [] };
    }
    if (text.startsWith('SELECT value FROM sync_meta WHERE key = ?')) {
      const row = tables.sync_meta.get(String(args[0]));
      return { rows: row === undefined ? [] : [{ value: row.value }] };
    }
    if (text.startsWith('SELECT key, value FROM sync_meta WHERE key LIKE ?')) {
      const prefix = String(args[0]).replace(/%$/, '');
      return { rows: [...tables.sync_meta.values()].filter((row) => String(row.key).startsWith(prefix)) };
    }
    throw new Error(`Unhandled SQL in test engine: ${text}`);
  }

  // Resolve the argument that corresponds to a named `col = ?` fragment by
  // counting the `?` placeholders that precede it in the statement.
  function findArg(sql: string, args: unknown[], fragment: string): unknown {
    const before = sql.slice(0, sql.indexOf(fragment));
    const placeholderIndex = (before.match(/\?/g) ?? []).length;
    return args[placeholderIndex];
  }

  const db = {
    executeBatch: async () => undefined,
    execute: async (sql: string, args?: unknown[]) => execute(sql, args),
  };

  return {
    isSQLCipher: () => mockSqlcipherEnabled,
    openAsync: async () => db,
  };
});

jest.mock('../src/native/secureStore', () => {
  const values = new Map<string, string>();
  return {
    secureStore: {
      get: async (key: string) => values.get(key) ?? null,
      set: async (key: string, value: string) => {
        values.set(key, value);
      },
      remove: async (key: string) => {
        values.delete(key);
      },
    },
  };
});

type RandomSource = { getRandomValues<T extends ArrayBufferView>(values: T): T };

beforeAll(() => {
  const holder = globalThis as { crypto?: RandomSource };
  if (holder.crypto === undefined) {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    holder.crypto = (require('node:crypto') as { webcrypto: RandomSource }).webcrypto;
  }
});

import {
  surveyOfflineStore,
  __resetDatabaseForTests,
} from '../src/features/surveys/offlineStore';

beforeEach(() => {
  mockSqlcipherEnabled = true;
  __resetDatabaseForTests();
});

describe('M5 encrypted offline store', () => {
  it('fails closed when the SQLCipher build is not active', async () => {
    mockSqlcipherEnabled = false;
    __resetDatabaseForTests();
    await expect(surveyOfflineStore.saveSurvey(task())).rejects.toThrow(/Encrypted survey storage/);
  });

  it('round-trips an assignment and its captured points', async () => {
    await surveyOfflineStore.saveSurvey(task());
    await surveyOfflineStore.appendPoint('survey-1', point(1));
    await surveyOfflineStore.appendPoint('survey-1', point(2));
    const survey = await surveyOfflineStore.getSurvey('survey-1');
    expect(survey?.serverVersion).toBe(4);
    expect(survey?.points.map((p) => p.sequence)).toEqual([1, 2]);
  });

  it('persists notes independently of the assignment row', async () => {
    await surveyOfflineStore.saveSurvey(task());
    await surveyOfflineStore.updateNotes('survey-1', 'Fenced on the east side');
    expect((await surveyOfflineStore.getSurvey('survey-1'))?.notes).toBe('Fenced on the east side');
  });

  it('keeps a durable outbox that survives drain of a single operation', async () => {
    await surveyOfflineStore.saveSurvey(task());
    await surveyOfflineStore.enqueue(operation('op-1'));
    await surveyOfflineStore.enqueue(operation('op-2'));
    expect(await surveyOfflineStore.pendingOperations()).toHaveLength(2);
    await surveyOfflineStore.markOperationDone('op-1');
    const remaining = await surveyOfflineStore.pendingOperations();
    expect(remaining.map((o) => o.id)).toEqual(['op-2']);
  });

  it('records photo metadata and marks it uploaded with a server id', async () => {
    await surveyOfflineStore.saveSurvey(task());
    await surveyOfflineStore.savePhoto({
      id: 'photo-1',
      surveyId: 'survey-1',
      filePath: 'file:///tmp/a.jpg',
      mimeType: 'image/jpeg',
      sha256: null,
      capturedAt: '2026-10-21T10:00:00.000Z',
      uploaded: false,
      serverId: null,
    });
    await surveyOfflineStore.markPhotoUploaded('photo-1', 'srv-9', 'deadbeef');
    const photos = await surveyOfflineStore.listPhotos('survey-1');
    expect(photos[0]?.uploaded).toBe(true);
    expect(photos[0]?.serverId).toBe('srv-9');
    expect(photos[0]?.sha256).toBe('deadbeef');
  });

  it('persists the returned server version and excludes confirmed points from a later sync batch', async () => {
    await surveyOfflineStore.saveSurvey(task());
    // The native mock intentionally persists across calls; mark any setup data
    // from earlier checks as confirmed before adding this test's fresh point.
    await surveyOfflineStore.markPointsSynced('survey-1');
    await surveyOfflineStore.appendPoint('survey-1', point(1));
    expect(await surveyOfflineStore.listUnsentPoints('survey-1')).toHaveLength(1);
    await surveyOfflineStore.markPointsSynced('survey-1');
    await surveyOfflineStore.setSurveyState('survey-1', { state: 'SYNCED', serverVersion: 5 });
    expect(await surveyOfflineStore.listUnsentPoints('survey-1')).toEqual([]);
    expect(await surveyOfflineStore.getSurveyVersion('survey-1')).toBe(5);
    expect((await surveyOfflineStore.getSurvey('survey-1'))?.state).toBe('SYNCED');
  });

  it('caches structured QA feedback in the encrypted store for offline reading (C-7)', async () => {
    const feedback = { status: 'QA_RETURNED' as const, revision: 2, reason: 'Synthetic: re-observe corner 3.' };
    await surveyOfflineStore.saveSurvey(task());
    await surveyOfflineStore.saveQaFeedback('survey-1', feedback);
    // A fresh open (as after an app restart) still finds it.
    __resetDatabaseForTests();
    expect(await surveyOfflineStore.getQaFeedback('survey-1')).toEqual(feedback);
    expect(await surveyOfflineStore.getQaFeedback('survey-unknown')).toBeNull();
    const all = await surveyOfflineStore.listQaFeedback();
    expect(all.get('survey-1')).toEqual(feedback);
    await surveyOfflineStore.saveQaFeedback('survey-1', null);
    expect(await surveyOfflineStore.getQaFeedback('survey-1')).toBeNull();
    expect((await surveyOfflineStore.listQaFeedback()).has('survey-1')).toBe(false);
  });
});

function task() {
  return {
    id: 'survey-1',
    serverVersion: 4,
    state: 'DOWNLOADED_FOR_FIELDWORK' as const,
    assignmentInstructions: 'North plot',
    notes: null,
    lastSuccessfulSyncAt: null,
    lastError: null,
  };
}

function point(sequence: number) {
  return {
    clientPointUuid: `pt-${sequence}`,
    sequence,
    latitude: 8.48,
    longitude: -13.23,
    horizontalAccuracyM: 6,
    altitudeM: 12,
    verticalAccuracyM: null,
    capturedAt: '2026-10-21T10:00:00.000Z',
    source: 'GNSS',
  };
}

function operation(id: string) {
  return {
    id,
    surveyId: 'survey-1',
    type: 'SYNC_POINTS' as const,
    idempotencyKey: `${id}-key`,
    dependencies: [] as string[],
    payload: '{}',
    createdAt: '2026-10-21T10:00:00.000Z',
    retryCount: 0,
    nextAttemptAt: '2026-10-21T10:00:00.000Z',
    lastFailure: null,
  };
}
