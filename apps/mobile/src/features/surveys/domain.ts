export type LocalSurveyState =
  | 'ASSIGNED'
  | 'DOWNLOADED_FOR_FIELDWORK'
  | 'IN_PROGRESS'
  | 'READY_TO_SYNC'
  | 'SYNCED'
  | 'SUBMITTED_FOR_REVIEW'
  | 'ATTENTION';

export type SyncState = 'OFFLINE' | 'PENDING' | 'SYNCING' | 'SYNCED' | 'ATTENTION';
export type OutboxOperation = 'SYNC_POINTS' | 'UPLOAD_PHOTO' | 'SUBMIT_SURVEY';
export type AccuracyQuality = 'ACCEPTABLE' | 'WARNING' | 'UNACCEPTABLE';

export interface FieldPoint {
  readonly clientPointUuid: string;
  readonly sequence: number;
  readonly latitude: number;
  readonly longitude: number;
  readonly horizontalAccuracyM: number | null;
  readonly altitudeM: number | null;
  readonly verticalAccuracyM: number | null;
  readonly capturedAt: string;
  readonly source: string;
}

export interface LocalSurvey {
  readonly id: string;
  readonly serverVersion: number;
  readonly state: LocalSurveyState;
  readonly assignmentInstructions: string | null;
  readonly notes: string | null;
  readonly points: readonly FieldPoint[];
  readonly lastSuccessfulSyncAt: string | null;
  readonly lastError: string | null;
}

export interface PendingOperation {
  readonly id: string;
  readonly surveyId: string;
  readonly type: OutboxOperation;
  readonly idempotencyKey: string;
  readonly dependencies: readonly string[];
  readonly payload: string;
  readonly createdAt: string;
  readonly retryCount: number;
  readonly nextAttemptAt: string;
  readonly lastFailure: string | null;
}

export const PROTOTYPE_ACCURACY_NOTICE =
  'PROTOTYPE FIELD-QUALITY THRESHOLD — SURVEYING AUTHORITY VALIDATION REQUIRED';

/** Advisory UX policy only. Every captured accuracy value is retained. */
export function accuracyQuality(accuracyM: number | null): AccuracyQuality {
  if (accuracyM === null) return 'WARNING';
  if (accuracyM <= 10) return 'ACCEPTABLE';
  if (accuracyM <= 30) return 'WARNING';
  return 'UNACCEPTABLE';
}

export interface LocalPolygon {
  readonly type: 'Polygon';
  readonly coordinates: readonly (readonly (readonly [number, number])[])[];
}

export function localPolygon(points: readonly FieldPoint[]): LocalPolygon | null {
  if (points.length < 3) return null;
  const ring = points.map((point) => [point.longitude, point.latitude] as [number, number]);
  const first = ring[0];
  if (first === undefined) return null;
  return { type: 'Polygon', coordinates: [[...ring, first]] };
}

function orientation(a: readonly number[], b: readonly number[], c: readonly number[]): number {
  return (b[0]! - a[0]!) * (c[1]! - a[1]!) - (b[1]! - a[1]!) * (c[0]! - a[0]!);
}

function segmentsIntersect(a: readonly number[], b: readonly number[], c: readonly number[], d: readonly number[]): boolean {
  const abC = orientation(a, b, c);
  const abD = orientation(a, b, d);
  const cdA = orientation(c, d, a);
  const cdB = orientation(c, d, b);
  return abC * abD < 0 && cdA * cdB < 0;
}

/** Advisory-only local geometry feedback; PostGIS remains authoritative. */
export function localGeometryWarnings(points: readonly FieldPoint[]): readonly string[] {
  if (points.length < 3) return ['Capture at least three boundary points.'];
  const polygon = localPolygon(points);
  if (polygon === null) return ['Boundary could not be constructed.'];
  const ring = polygon.coordinates[0] ?? [];
  for (let index = 0; index < ring.length - 1; index += 1) {
    for (let other = index + 2; other < ring.length - 1; other += 1) {
      if (index === 0 && other === ring.length - 2) continue;
      const start = ring[index];
      const end = ring[index + 1];
      const otherStart = ring[other];
      const otherEnd = ring[other + 1];
      if (start && end && otherStart && otherEnd && segmentsIntersect(start, end, otherStart, otherEnd)) {
        return ['Boundary segments appear to cross. Server validation is still required.'];
      }
    }
  }
  return [];
}

export function retryDelayMs(retryCount: number, random: () => number = Math.random): number {
  const base = [5_000, 15_000, 60_000, 300_000, 1_800_000, 3_600_000][Math.min(retryCount, 5)]!;
  return Math.min(86_400_000, Math.round(base * (0.8 + random() * 0.4)));
}

export function operationReady(operation: PendingOperation, completed: ReadonlySet<string>, now: Date): boolean {
  return operation.dependencies.every((dependency) => completed.has(dependency)) && new Date(operation.nextAttemptAt) <= now;
}
