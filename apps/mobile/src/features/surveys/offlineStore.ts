import { isSQLCipher, openAsync, type DB } from '@op-engineering/op-sqlite';

import { secureStore } from '../../native/secureStore';
import { newDatabaseKey } from './idempotency';
import type { FieldPoint, LocalSurvey, LocalSurveyState, PendingOperation } from './domain';
import { parseCachedQaFeedback, serializeQaFeedback, type QaFeedback } from './qaFeedback';

/**
 * Encrypted offline survey store (ADR-0005, ADR-0011).
 *
 * All field data — assignments, captured points, notes, the durable outbox and
 * photo metadata — lives in a SQLCipher database whose key is held in the OS
 * keystore, never in the database file or in code. The store fails CLOSED: if
 * the running op-sqlite build is not SQLCipher-enabled, it refuses to open
 * rather than silently writing surveyor location data to an unencrypted file.
 */

const DATABASE_KEY_NAME = 'm5.sqlcipher.key';
const DATABASE_NAME = 'm5-field-surveys.db';
/** `sync_meta` key prefix for cached PR2-M3 C-7 QA feedback, one entry per survey revision. */
const QA_FEEDBACK_PREFIX = 'qa_feedback:';

let databasePromise: Promise<DB> | null = null;

async function databaseKey(): Promise<string> {
  const existing = await secureStore.get(DATABASE_KEY_NAME);
  if (existing !== null) return existing;
  const generated = newDatabaseKey();
  await secureStore.set(DATABASE_KEY_NAME, generated);
  return generated;
}

async function ensureColumn(db: DB, table: string, column: string, definition: string): Promise<void> {
  const rows = (await db.execute(`PRAGMA table_info(${table})`)).rows;
  const found = rows.some((row) => row.name === column);
  if (!found) await db.execute(`ALTER TABLE ${table} ADD COLUMN ${definition}`);
}

async function openDatabase(): Promise<DB> {
  if (!isSQLCipher()) {
    throw new Error('Encrypted survey storage is unavailable. Fieldwork cannot start safely.');
  }
  const db = await openAsync({ name: DATABASE_NAME, encryptionKey: await databaseKey() });
  await db.executeBatch([
    ['PRAGMA journal_mode=WAL'],
    [
      'CREATE TABLE IF NOT EXISTS survey_tasks (id TEXT PRIMARY KEY, server_version INTEGER NOT NULL, ' +
        'state TEXT NOT NULL, assignment_instructions TEXT, notes TEXT, last_successful_sync_at TEXT, ' +
        'last_error TEXT, submitted_at TEXT, updated_at TEXT NOT NULL)',
    ],
    [
      'CREATE TABLE IF NOT EXISTS survey_points_local (client_point_uuid TEXT PRIMARY KEY, survey_id TEXT NOT NULL, ' +
        'sequence INTEGER NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, horizontal_accuracy_m REAL, ' +
        'altitude_m REAL, vertical_accuracy_m REAL, captured_at TEXT NOT NULL, source TEXT NOT NULL, ' +
        'synced INTEGER NOT NULL DEFAULT 0, UNIQUE(survey_id, sequence))',
    ],
    [
      'CREATE TABLE IF NOT EXISTS outbox (id TEXT PRIMARY KEY, survey_id TEXT NOT NULL, operation_type TEXT NOT NULL, ' +
        'idempotency_key TEXT NOT NULL, dependencies_json TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL, ' +
        'retry_count INTEGER NOT NULL, next_attempt_at TEXT NOT NULL, last_failure TEXT)',
    ],
    [
      'CREATE TABLE IF NOT EXISTS survey_photos_local (id TEXT PRIMARY KEY, survey_id TEXT NOT NULL, file_path TEXT NOT NULL, ' +
        'mime_type TEXT NOT NULL DEFAULT \'image/jpeg\', sha256 TEXT, captured_at TEXT NOT NULL, ' +
        'uploaded INTEGER NOT NULL DEFAULT 0, server_id TEXT)',
    ],
    ['CREATE TABLE IF NOT EXISTS sync_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)'],
  ]);
  // Forward-only local schema upgrade for stores opened before photo MIME type
  // was persisted. The default preserves existing JPEG entries.
  await ensureColumn(db, 'survey_photos_local', 'mime_type', "mime_type TEXT NOT NULL DEFAULT 'image/jpeg'");
  return db;
}

async function database(): Promise<DB> {
  databasePromise ??= openDatabase();
  return databasePromise;
}

/** Test-only reset so a mocked database can be re-opened per test. */
export function __resetDatabaseForTests(): void {
  databasePromise = null;
}

function asNullableString(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

function asNullableNumber(value: unknown): number | null {
  return value === null || value === undefined ? null : Number(value);
}

export interface LocalPhoto {
  readonly id: string;
  readonly surveyId: string;
  readonly filePath: string;
  readonly mimeType: string;
  /** Null until the server returns the authoritative digest on upload. */
  readonly sha256: string | null;
  readonly capturedAt: string;
  readonly uploaded: boolean;
  readonly serverId: string | null;
}

function rowToPoint(row: Record<string, unknown>): FieldPoint {
  return {
    clientPointUuid: String(row.client_point_uuid),
    sequence: Number(row.sequence),
    latitude: Number(row.latitude),
    longitude: Number(row.longitude),
    horizontalAccuracyM: asNullableNumber(row.horizontal_accuracy_m),
    altitudeM: asNullableNumber(row.altitude_m),
    verticalAccuracyM: asNullableNumber(row.vertical_accuracy_m),
    capturedAt: String(row.captured_at),
    source: String(row.source),
  };
}

function rowToSurvey(task: Record<string, unknown>, points: readonly FieldPoint[]): LocalSurvey {
  return {
    id: String(task.id),
    serverVersion: Number(task.server_version),
    state: String(task.state) as LocalSurveyState,
    assignmentInstructions: asNullableString(task.assignment_instructions),
    notes: asNullableString(task.notes),
    lastSuccessfulSyncAt: asNullableString(task.last_successful_sync_at),
    lastError: asNullableString(task.last_error),
    points,
  };
}

export const surveyOfflineStore = {
  async saveSurvey(survey: Omit<LocalSurvey, 'points'>): Promise<void> {
    const db = await database();
    await db.execute(
      'INSERT INTO survey_tasks (id, server_version, state, assignment_instructions, notes, ' +
        'last_successful_sync_at, last_error, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ' +
        'ON CONFLICT(id) DO UPDATE SET server_version=excluded.server_version, state=excluded.state, ' +
        'assignment_instructions=excluded.assignment_instructions, updated_at=excluded.updated_at',
      [
        survey.id,
        survey.serverVersion,
        survey.state,
        survey.assignmentInstructions,
        survey.notes,
        survey.lastSuccessfulSyncAt,
        survey.lastError,
        new Date().toISOString(),
      ],
    );
  },

  async getSurveyVersion(surveyId: string): Promise<number | null> {
    const db = await database();
    const row = (await db.execute('SELECT server_version FROM survey_tasks WHERE id = ?', [surveyId])).rows[0];
    return row === undefined ? null : Number(row.server_version);
  },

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
    const db = await database();
    const sets: string[] = ['updated_at = ?'];
    const args: (string | number | null)[] = [new Date().toISOString()];
    if (patch.state !== undefined) {
      sets.push('state = ?');
      args.push(patch.state);
    }
    if (patch.serverVersion !== undefined) {
      sets.push('server_version = ?');
      args.push(patch.serverVersion);
    }
    if (patch.lastError !== undefined) {
      sets.push('last_error = ?');
      args.push(patch.lastError);
    }
    if (patch.lastSuccessfulSyncAt !== undefined) {
      sets.push('last_successful_sync_at = ?');
      args.push(patch.lastSuccessfulSyncAt);
    }
    if (patch.submittedAt !== undefined) {
      sets.push('submitted_at = ?');
      args.push(patch.submittedAt);
    }
    args.push(surveyId);
    await db.execute(`UPDATE survey_tasks SET ${sets.join(', ')} WHERE id = ?`, args);
  },

  async updateNotes(surveyId: string, notes: string | null): Promise<void> {
    const db = await database();
    await db.execute('UPDATE survey_tasks SET notes = ?, updated_at = ? WHERE id = ?', [
      notes,
      new Date().toISOString(),
      surveyId,
    ]);
  },

  async appendPoint(surveyId: string, point: FieldPoint): Promise<void> {
    const db = await database();
    await db.execute(
      'INSERT INTO survey_points_local (client_point_uuid, survey_id, sequence, latitude, longitude, ' +
        'horizontal_accuracy_m, altitude_m, vertical_accuracy_m, captured_at, source) ' +
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
      [
        point.clientPointUuid,
        surveyId,
        point.sequence,
        point.latitude,
        point.longitude,
        point.horizontalAccuracyM,
        point.altitudeM,
        point.verticalAccuracyM,
        point.capturedAt,
        point.source,
      ],
    );
  },

  async listUnsentPoints(surveyId: string): Promise<readonly FieldPoint[]> {
    const db = await database();
    return (
      await db.execute(
        'SELECT * FROM survey_points_local WHERE survey_id = ? AND synced = 0 ORDER BY sequence',
        [surveyId],
      )
    ).rows.map(rowToPoint);
  },

  async removeUnsentPoint(surveyId: string, clientPointUuid: string): Promise<void> {
    const db = await database();
    await db.execute(
      'DELETE FROM survey_points_local WHERE survey_id = ? AND client_point_uuid = ? AND synced = 0',
      [surveyId, clientPointUuid],
    );
  },

  async markPointsSynced(surveyId: string): Promise<void> {
    const db = await database();
    await db.execute('UPDATE survey_points_local SET synced = 1 WHERE survey_id = ?', [surveyId]);
  },

  async getSurvey(surveyId: string): Promise<LocalSurvey | null> {
    const db = await database();
    const task = (await db.execute('SELECT * FROM survey_tasks WHERE id = ?', [surveyId])).rows[0];
    if (task === undefined) return null;
    const points = (
      await db.execute('SELECT * FROM survey_points_local WHERE survey_id = ? ORDER BY sequence', [surveyId])
    ).rows.map(rowToPoint);
    return rowToSurvey(task, points);
  },

  async listSurveys(): Promise<readonly LocalSurvey[]> {
    const db = await database();
    const tasks = (await db.execute('SELECT * FROM survey_tasks ORDER BY updated_at DESC')).rows;
    const result: LocalSurvey[] = [];
    for (const task of tasks) {
      const points = (
        await db.execute('SELECT * FROM survey_points_local WHERE survey_id = ? ORDER BY sequence', [
          String(task.id),
        ])
      ).rows.map(rowToPoint);
      result.push(rowToSurvey(task, points));
    }
    return result;
  },

  async savePhoto(photo: LocalPhoto): Promise<void> {
    const db = await database();
    await db.execute(
      'INSERT OR REPLACE INTO survey_photos_local (id, survey_id, file_path, mime_type, sha256, captured_at, uploaded, server_id) ' +
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
      [
        photo.id,
        photo.surveyId,
        photo.filePath,
        photo.mimeType,
        photo.sha256,
        photo.capturedAt,
        photo.uploaded ? 1 : 0,
        photo.serverId,
      ],
    );
  },

  async markPhotoUploaded(id: string, serverId: string, sha256: string): Promise<void> {
    const db = await database();
    await db.execute('UPDATE survey_photos_local SET uploaded = 1, server_id = ?, sha256 = ? WHERE id = ?', [
      serverId,
      sha256,
      id,
    ]);
  },

  async listPhotos(surveyId: string): Promise<readonly LocalPhoto[]> {
    const db = await database();
    return (
      await db.execute('SELECT * FROM survey_photos_local WHERE survey_id = ? ORDER BY captured_at', [surveyId])
    ).rows.map((row) => ({
      id: String(row.id),
      surveyId: String(row.survey_id),
      filePath: String(row.file_path),
      mimeType: String(row.mime_type),
      sha256: asNullableString(row.sha256),
      capturedAt: String(row.captured_at),
      uploaded: Number(row.uploaded) === 1,
      serverId: asNullableString(row.server_id),
    }));
  },

  async enqueue(operation: PendingOperation): Promise<void> {
    const db = await database();
    await db.execute(
      'INSERT OR REPLACE INTO outbox (id, survey_id, operation_type, idempotency_key, dependencies_json, ' +
        'payload, created_at, retry_count, next_attempt_at, last_failure) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
      [
        operation.id,
        operation.surveyId,
        operation.type,
        operation.idempotencyKey,
        JSON.stringify(operation.dependencies),
        operation.payload,
        operation.createdAt,
        operation.retryCount,
        operation.nextAttemptAt,
        operation.lastFailure,
      ],
    );
  },

  async pendingOperations(): Promise<readonly PendingOperation[]> {
    const db = await database();
    return (await db.execute('SELECT * FROM outbox ORDER BY created_at')).rows.map((row) => ({
      id: String(row.id),
      surveyId: String(row.survey_id),
      type: String(row.operation_type) as PendingOperation['type'],
      idempotencyKey: String(row.idempotency_key),
      dependencies: JSON.parse(String(row.dependencies_json)) as string[],
      payload: String(row.payload),
      createdAt: String(row.created_at),
      retryCount: Number(row.retry_count),
      nextAttemptAt: String(row.next_attempt_at),
      lastFailure: asNullableString(row.last_failure),
    }));
  },

  async markOperationDone(id: string): Promise<void> {
    const db = await database();
    await db.execute('DELETE FROM outbox WHERE id = ?', [id]);
  },

  /**
   * PR2-M3 C-7: cache the server's structured QA feedback for offline reading, in the
   * existing encrypted `sync_meta` key/value table (no schema change). Null removes it.
   */
  async saveQaFeedback(surveyId: string, feedback: QaFeedback | null): Promise<void> {
    const db = await database();
    const key = `${QA_FEEDBACK_PREFIX}${surveyId}`;
    if (feedback === null) {
      await db.execute('DELETE FROM sync_meta WHERE key = ?', [key]);
      return;
    }
    await db.execute('INSERT OR REPLACE INTO sync_meta (key, value) VALUES (?, ?)', [
      key,
      serializeQaFeedback(feedback),
    ]);
  },

  async getQaFeedback(surveyId: string): Promise<QaFeedback | null> {
    const db = await database();
    const row = (
      await db.execute('SELECT value FROM sync_meta WHERE key = ?', [`${QA_FEEDBACK_PREFIX}${surveyId}`])
    ).rows[0];
    return parseCachedQaFeedback(asNullableString(row?.value));
  },

  async listQaFeedback(): Promise<ReadonlyMap<string, QaFeedback>> {
    const db = await database();
    const rows = (
      await db.execute('SELECT key, value FROM sync_meta WHERE key LIKE ?', [`${QA_FEEDBACK_PREFIX}%`])
    ).rows;
    const result = new Map<string, QaFeedback>();
    for (const row of rows) {
      const feedback = parseCachedQaFeedback(asNullableString(row.value));
      const key = String(row.key);
      if (feedback !== null && key.startsWith(QA_FEEDBACK_PREFIX)) {
        result.set(key.slice(QA_FEEDBACK_PREFIX.length), feedback);
      }
    }
    return result;
  },
};
