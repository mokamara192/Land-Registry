import type { Observation } from "./types.ts";

const radians = (value: number) => value * Math.PI / 180;
const earthRadius = 6371008.8;

export function displayCoordinates(points: Observation[]): [number, number][] {
  // Do not reinterpret a projected instrument observation as longitude/latitude.
  if (points.some(p => p.sourceSrid !== 4326 || p.axes !== "LONGITUDE_LATITUDE" || p.unit !== "degree" || Math.abs(Number(p.y)) > 85)) return [];
  return points.map(p => [Number(p.x), Number(p.y)]);
}

export function closeBoundary(points: Observation[], id: string): Observation[] {
  if (points.length < 3 || points.some(p => p.role === "RING_CLOSURE")) {
    throw new Error("Capture at least three points before closing the boundary.");
  }
  const first = points[0]!;
  return [...points, { ...first, id, role: "RING_CLOSURE", method: "DERIVED_RING_CLOSURE" }];
}

export function validateDraftGeometry(points: Observation[]): void {
  if (points.length < 4 || points.length > 1000) throw new Error("A closed boundary needs 4–1,000 points.");
  const first = points[0]!;
  const last = points.at(-1)!;
  if (last.role !== "RING_CLOSURE" || first.x !== last.x || first.y !== last.y || first.z !== last.z) {
    throw new Error("Close the boundary before submitting.");
  }
  for (const point of points) {
    if (point.sourceSrid !== first.sourceSrid || point.sourceCrs !== first.sourceCrs || point.verticalDatum !== first.verticalDatum || point.axes !== first.axes || point.unit !== first.unit ||
        !Number.isFinite(Number(point.x)) || !Number.isFinite(Number(point.y)) ||
        (point.accuracyM !== null && (!Number.isFinite(Number(point.accuracyM)) || Number(point.accuracyM) < 0))) {
      throw new Error("Preserve one source reference system and valid observations per submission.");
    }
    if (point.sourceSrid === 4326 && (Math.abs(Number(point.x)) > 180 || Math.abs(Number(point.y)) > 90)) {
      throw new Error("Coordinates are outside the WGS84 range.");
    }
  }
  if (new Set(points.filter(p => p.role === "OBSERVATION").map(p => `${Number(p.x)},${Number(p.y)}`)).size < 3) {
    throw new Error("The boundary needs at least three distinct observations.");
  }
}

/** A spherical preview only. Server cadastral review uses its approved projected frame. */
export function indicativeMeasurements(points: Observation[]): { areaM2: number; perimeterM: number } | null {
  const coordinates = displayCoordinates(points);
  if (coordinates.length < 4 || points.at(-1)?.role !== "RING_CLOSURE") return null;
  let area = 0, perimeter = 0;
  for (let i = 1; i < coordinates.length; i++) {
    const [x1, y1] = coordinates[i - 1]!;
    const [x2, y2] = coordinates[i]!;
    const longitude = radians(x2 - x1), latitude = radians(y2 - y1);
    if (Math.abs(x2 - x1) > 1 || Math.abs(y2 - y1) > 1) return null;
    area += longitude * (2 + Math.sin(radians(y1)) + Math.sin(radians(y2)));
    const h = Math.sin(latitude / 2) ** 2 + Math.cos(radians(y1)) * Math.cos(radians(y2)) * Math.sin(longitude / 2) ** 2;
    perimeter += 2 * earthRadius * Math.asin(Math.sqrt(Math.min(1, Math.max(0, h))));
  }
  return { areaM2: Math.abs(area * earthRadius ** 2 / 2), perimeterM: perimeter };
}
