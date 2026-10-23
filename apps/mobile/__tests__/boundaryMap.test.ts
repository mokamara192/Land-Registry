import type { FieldPoint } from '../src/features/surveys/domain';
import { plotBoundary } from '../src/screens/surveyor/BoundaryMap';

function point(sequence: number, latitude: number, longitude: number): FieldPoint {
  return {
    clientPointUuid: `pt-${sequence}`,
    sequence,
    latitude,
    longitude,
    horizontalAccuracyM: 5,
    altitudeM: null,
    verticalAccuracyM: null,
    capturedAt: '2026-10-21T10:00:00.000Z',
    source: 'GNSS',
  };
}

describe('M5 boundary sketch plotting', () => {
  it('returns no plotted points for an empty boundary', () => {
    expect(plotBoundary([])).toEqual([]);
  });

  it('places north at the top: the highest latitude has the smallest top value', () => {
    const plotted = plotBoundary([
      point(1, 8.0, -13.0),
      point(2, 9.0, -13.0),
    ]);
    const south = plotted.find((p) => p.sequence === 1)!;
    const north = plotted.find((p) => p.sequence === 2)!;
    expect(north.top).toBeLessThan(south.top);
  });

  it('places east to the right: the greater longitude has the larger left value', () => {
    const plotted = plotBoundary([
      point(1, 8.0, -13.0),
      point(2, 8.0, -12.0),
    ]);
    const west = plotted.find((p) => p.sequence === 1)!;
    const east = plotted.find((p) => p.sequence === 2)!;
    expect(east.left).toBeGreaterThan(west.left);
  });

  it('keeps every plotted point inside the canvas bounds', () => {
    const plotted = plotBoundary([
      point(1, 8.0, -13.0),
      point(2, 8.5, -12.5),
      point(3, 9.0, -13.5),
    ]);
    for (const p of plotted) {
      expect(p.left).toBeGreaterThanOrEqual(0);
      expect(p.top).toBeGreaterThanOrEqual(0);
      expect(p.left).toBeLessThanOrEqual(240);
      expect(p.top).toBeLessThanOrEqual(240);
    }
  });

  it('does not divide by zero when all points share a coordinate', () => {
    const plotted = plotBoundary([point(1, 8.0, -13.0), point(2, 8.0, -13.0)]);
    expect(plotted.every((p) => Number.isFinite(p.left) && Number.isFinite(p.top))).toBe(true);
  });
});
