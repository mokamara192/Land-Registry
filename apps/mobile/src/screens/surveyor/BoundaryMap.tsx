import { useMemo } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import type { FieldPoint } from '../../features/surveys/domain';
import { theme } from '../../theme';

/**
 * Local boundary sketch.
 *
 * Deliberately NOT a geographic basemap. PR1-M5 does not require offline map
 * tiles, and the lack of a basemap must never block capture — the surveyor can
 * record every corner point and submit with no map data present. This is a
 * neutral local canvas that plots the captured points and their outline in
 * their own relative coordinate space so the surveyor can sanity-check the
 * shape in the field. PostGIS on the server remains the authority on the real
 * geometry.
 *
 * Rendered with plain Views (no native map or SVG dependency), so it works
 * fully offline and has nothing to fail.
 */

const CANVAS = 240;
const PADDING = 16;
const DOT = 10;

interface BoundaryMapProps {
  readonly points: readonly FieldPoint[];
}

interface PlottedPoint {
  readonly left: number;
  readonly top: number;
  readonly sequence: number;
}

/** Exported for unit testing the coordinate mapping without rendering. */
export function plotBoundary(points: readonly FieldPoint[]): readonly PlottedPoint[] {
  return plot(points);
}

function plot(points: readonly FieldPoint[]): readonly PlottedPoint[] {
  if (points.length === 0) return [];
  const lats = points.map((point) => point.latitude);
  const lngs = points.map((point) => point.longitude);
  const minLat = Math.min(...lats);
  const maxLat = Math.max(...lats);
  const minLng = Math.min(...lngs);
  const maxLng = Math.max(...lngs);
  const spanLat = maxLat - minLat || 1;
  const spanLng = maxLng - minLng || 1;
  const usable = CANVAS - PADDING * 2 - DOT;
  return points.map((point) => ({
    // Longitude → x, latitude → y with north at the top.
    left: PADDING + ((point.longitude - minLng) / spanLng) * usable,
    top: PADDING + ((maxLat - point.latitude) / spanLat) * usable,
    sequence: point.sequence,
  }));
}

export function BoundaryMap({ points }: BoundaryMapProps) {
  const plotted = useMemo(() => plot(points), [points]);

  return (
    <View>
      <View style={styles.canvas} accessibilityLabel={`Local sketch of ${points.length} boundary point(s)`}>
        {plotted.length === 0 ? (
          <Text style={styles.placeholder}>Capture points to see the local boundary sketch.</Text>
        ) : (
          plotted.map((point) => (
            <View key={point.sequence} style={[styles.dot, { left: point.left, top: point.top }]}>
              <Text style={styles.dotLabel}>{point.sequence}</Text>
            </View>
          ))
        )}
      </View>
      <Text style={styles.caption}>
        Local sketch only — not a geographic map. Relative positions in the device's own space. Offline map tiles
        are not part of this prototype and are not required to capture or submit.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  canvas: {
    width: CANVAS,
    height: CANVAS,
    alignSelf: 'center',
    backgroundColor: theme.colour.page,
    borderColor: theme.colour.border,
    borderRadius: theme.radius.sm,
    borderWidth: 1,
  },
  placeholder: {
    color: theme.colour.inkMuted,
    fontSize: theme.fontSize.small,
    padding: theme.spacing.md,
    textAlign: 'center',
  },
  dot: {
    position: 'absolute',
    width: DOT * 2,
    height: DOT * 2,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colour.accent,
    borderRadius: theme.radius.pill,
  },
  dotLabel: { color: theme.colour.onAccent, fontSize: theme.fontSize.caption, fontWeight: '700' },
  caption: { color: theme.colour.inkMuted, fontSize: theme.fontSize.caption, lineHeight: 16, marginTop: theme.spacing.xs },
});
