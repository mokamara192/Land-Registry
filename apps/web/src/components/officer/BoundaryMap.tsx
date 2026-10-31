import type { GeoJsonGeometry } from '@/lib/officer/types';

/**
 * Server-rendered boundary comparison map (inline SVG, no map library).
 *
 * ILLUSTRATIVE ONLY. The map draws the GeoJSON the API returned; it decides
 * nothing. Overlap, containment and validity are established by the PostGIS
 * validation result shown beside it, never by this drawing.
 *
 * Layers are distinguished by line style and a text legend as well as colour,
 * so the map does not rely on colour alone.
 */

export type LayerKind =
  | 'survey'
  | 'accepted'
  | 'provisional'
  | 'registered'
  | 'parcel'
  | 'proposed';

export interface MapLayer {
  readonly kind: LayerKind;
  readonly label: string;
  readonly geometry: GeoJsonGeometry;
}

type Ring = readonly (readonly [number, number])[];

const STYLE: Record<
  LayerKind,
  { stroke: string; fill: string; dash?: string; width: number; legend: string }
> = {
  survey: { stroke: '#0b57d0', fill: 'rgba(11,87,208,0.18)', width: 2.5, legend: 'solid blue' },
  accepted: { stroke: '#1b6b3a', fill: 'rgba(27,107,58,0.18)', width: 2.5, legend: 'solid green' },
  provisional: {
    stroke: '#8a5a00',
    fill: 'none',
    dash: '2 3',
    width: 1.5,
    legend: 'dotted amber',
  },
  registered: {
    stroke: '#a4262c',
    fill: 'rgba(164,38,44,0.12)',
    dash: '8 4',
    width: 2,
    legend: 'long-dashed red',
  },
  parcel: { stroke: '#4a5f75', fill: 'rgba(74,95,117,0.10)', dash: '4 3', width: 1.5, legend: 'dashed grey' },
  // PR2-M3 boundary-correction PROPOSAL: never the registered boundary.
  proposed: {
    stroke: '#6b2fa3',
    fill: 'none',
    dash: '1 3',
    width: 2.5,
    legend: 'dotted purple, proposed — not applied',
  },
};

function isPosition(value: unknown): value is [number, number] {
  return (
    Array.isArray(value) &&
    value.length >= 2 &&
    typeof value[0] === 'number' &&
    typeof value[1] === 'number' &&
    Number.isFinite(value[0]) &&
    Number.isFinite(value[1])
  );
}

function asRing(value: unknown): Ring | null {
  if (!Array.isArray(value)) {
    return null;
  }
  const ring = value.filter(isPosition).map((p) => [p[0], p[1]] as const);
  return ring.length >= 3 ? ring : null;
}

/** Outer and inner rings of a Polygon or MultiPolygon; anything else draws nothing. */
function ringsOf(geometry: GeoJsonGeometry): Ring[] {
  const coords = geometry.coordinates;
  if (!Array.isArray(coords)) {
    return [];
  }
  const polygons: unknown[] =
    geometry.type === 'Polygon' ? [coords] : geometry.type === 'MultiPolygon' ? coords : [];
  const rings: Ring[] = [];
  for (const polygon of polygons) {
    if (Array.isArray(polygon)) {
      for (const candidate of polygon) {
        const ring = asRing(candidate);
        if (ring !== null) {
          rings.push(ring);
        }
      }
    }
  }
  return rings;
}

const WIDTH = 640;
const HEIGHT = 420;
const PAD = 24;

export function BoundaryMap({
  layers,
  caption,
}: {
  readonly layers: readonly MapLayer[];
  readonly caption: string;
}) {
  const drawn = layers
    .map((layer) => ({ layer, rings: ringsOf(layer.geometry) }))
    .filter((entry) => entry.rings.length > 0);

  if (drawn.length === 0) {
    return <p className="notice">No boundary geometry is available to draw.</p>;
  }

  const all = drawn.flatMap((entry) => entry.rings.flat());
  const minLon = Math.min(...all.map((p) => p[0]));
  const maxLon = Math.max(...all.map((p) => p[0]));
  const minLat = Math.min(...all.map((p) => p[1]));
  const maxLat = Math.max(...all.map((p) => p[1]));
  // Equirectangular with cos(latitude) so squares look square at ~8.4 N.
  const kx = Math.cos((((minLat + maxLat) / 2) * Math.PI) / 180);
  const spanX = Math.max((maxLon - minLon) * kx, 1e-9);
  const spanY = Math.max(maxLat - minLat, 1e-9);
  const scale = Math.min((WIDTH - 2 * PAD) / spanX, (HEIGHT - 2 * PAD) / spanY);
  const offsetX = (WIDTH - spanX * scale) / 2;
  const offsetY = (HEIGHT - spanY * scale) / 2;
  const project = ([lon, lat]: readonly [number, number]) =>
    `${(offsetX + (lon - minLon) * kx * scale).toFixed(1)},${(
      HEIGHT -
      (offsetY + (lat - minLat) * scale)
    ).toFixed(1)}`;

  const label = `${caption}. ${drawn
    .map((d) => `${d.layer.label} (${STYLE[d.layer.kind].legend})`)
    .join('; ')}.`;

  return (
    <figure className="boundary-map">
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={label}
        className="boundary-map__svg"
      >
        <title>{label}</title>
        <rect x="0" y="0" width={WIDTH} height={HEIGHT} fill="#f8fafc" />
        {drawn.map(({ layer, rings }, index) => {
          const style = STYLE[layer.kind];
          return (
            <g key={`${layer.kind}-${index}`}>
              {rings.map((ring, ringIndex) => (
                <polygon
                  key={ringIndex}
                  points={ring.map(project).join(' ')}
                  fill={style.fill}
                  stroke={style.stroke}
                  strokeWidth={style.width}
                  strokeDasharray={style.dash}
                  vectorEffect="non-scaling-stroke"
                />
              ))}
            </g>
          );
        })}
      </svg>
      <figcaption>
        <p className="boundary-map__caption">{caption}</p>
        <ul className="boundary-map__legend">
          {drawn.map(({ layer }, index) => (
            <li key={`${layer.kind}-legend-${index}`}>
              <span
                aria-hidden="true"
                className="boundary-map__swatch"
                style={{
                  borderTopColor: STYLE[layer.kind].stroke,
                  borderTopStyle: STYLE[layer.kind].dash ? 'dashed' : 'solid',
                }}
              />
              {layer.label} <span className="muted">({STYLE[layer.kind].legend})</span>
            </li>
          ))}
        </ul>
        <p className="muted">
          Illustrative rendering only. The PostGIS validation result is authoritative.
        </p>
      </figcaption>
    </figure>
  );
}
