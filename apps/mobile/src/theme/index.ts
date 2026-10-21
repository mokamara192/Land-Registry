/**
 * Visual tokens.
 *
 * Restrained, government-service palette with accessible contrast. Status is
 * never conveyed by colour alone: every status also carries a text label.
 */
export const theme = {
  colour: {
    ink: '#10243a',
    inkMuted: '#4a5f75',
    surface: '#ffffff',
    page: '#f3f5f8',
    border: '#cdd7e2',
    accent: '#0b5033',
    onAccent: '#ffffff',
    up: '#1b6b3a',
    degraded: '#8a5a00',
    down: '#a4262c',
    skipped: '#55657a',
    warningBg: '#fff4d6',
    warningBorder: '#a97c0b',
    warningInk: '#3d2c00',
  },
  spacing: {
    xs: 4,
    sm: 8,
    md: 16,
    lg: 24,
    xl: 32,
  },
  radius: {
    sm: 4,
    md: 8,
    pill: 999,
  },
  fontSize: {
    caption: 12,
    small: 13,
    body: 15,
    subtitle: 17,
    title: 22,
  },
} as const;

export type StatusKey = 'up' | 'degraded' | 'down' | 'skipped';

export const STATUS_COLOUR: Record<StatusKey, string> = {
  up: theme.colour.up,
  degraded: theme.colour.degraded,
  down: theme.colour.down,
  skipped: theme.colour.skipped,
};

export const STATUS_LABEL: Record<StatusKey, string> = {
  up: 'Up',
  degraded: 'Degraded',
  down: 'Down',
  skipped: 'Not in scope yet',
};

export function isStatusKey(value: string): value is StatusKey {
  return value === 'up' || value === 'degraded' || value === 'down' || value === 'skipped';
}

/** Human labels for the dependency names the API reports. */
export const DEPENDENCY_LABEL: Record<string, string> = {
  database: 'PostgreSQL + PostGIS',
  keycloak: 'Keycloak (identity)',
  object_storage: 'Object storage (S3)',
  blockchain_fabric: 'Hyperledger Fabric',
};
