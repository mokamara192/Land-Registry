import {
  accuracyQuality,
  localGeometryWarnings,
  localPolygon,
  retryDelayMs,
  type FieldPoint,
  type PendingOperation,
} from '../src/features/surveys/domain';
import { classifySyncFailure, isRetryable, orderedReadyOperations } from '../src/features/surveys/outbox';

const point = (sequence: number, latitude = 8.4, longitude = -13.2): FieldPoint => ({
  clientPointUuid: `point-${sequence}`,
  sequence,
  latitude,
  longitude,
  horizontalAccuracyM: 4,
  altitudeM: null,
  verticalAccuracyM: null,
  capturedAt: '2026-10-22T12:00:00.000Z',
  source: 'DEVICE_GNSS',
});

const operation = (type: PendingOperation['type'], dependencies: readonly string[] = []): PendingOperation => ({
  id: `${type}-1`, surveyId: 'survey-1', type, idempotencyKey: `${type}-key`, dependencies,
  payload: '{}', createdAt: '2026-10-22T12:00:00.000Z', retryCount: 0,
  nextAttemptAt: '2026-10-22T12:00:00.000Z', lastFailure: null,
});

describe('M5 shared field domain', () => {
  it('retains accuracy bands as advisory prototype feedback', () => {
    expect(accuracyQuality(5)).toBe('ACCEPTABLE');
    expect(accuracyQuality(20)).toBe('WARNING');
    expect(accuracyQuality(40)).toBe('UNACCEPTABLE');
    expect(accuracyQuality(null)).toBe('WARNING');
  });

  it('builds a closed local polygon only after three observations', () => {
    expect(localPolygon([point(1), point(2)])).toBeNull();
    const polygon = localPolygon([point(1), point(2, 8.401, -13.2), point(3, 8.4, -13.201)]);
    expect(polygon?.coordinates[0]?.length).toBe(4);
    expect(localGeometryWarnings([point(1), point(2)])).toEqual(['Capture at least three boundary points.']);
  });

  it('orders outbox work by point sync, photos, then submit dependencies', () => {
    const sync = operation('SYNC_POINTS');
    const photo = operation('UPLOAD_PHOTO', [sync.id]);
    const submit = operation('SUBMIT_SURVEY', [photo.id]);
    const now = new Date('2026-10-22T12:00:01.000Z');
    expect(orderedReadyOperations([submit, photo, sync], new Set(), now)).toEqual([sync]);
    expect(orderedReadyOperations([submit, photo], new Set([sync.id]), now)).toEqual([photo]);
  });

  it('retries only transient transport/server failures with bounded jitter', () => {
    expect(isRetryable(classifySyncFailure(0))).toBe(true);
    expect(isRetryable(classifySyncFailure(503))).toBe(true);
    expect(isRetryable(classifySyncFailure(409))).toBe(false);
    expect(retryDelayMs(99, () => 0.5)).toBeLessThanOrEqual(86_400_000);
  });
});
