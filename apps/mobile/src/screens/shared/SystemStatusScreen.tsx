import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

import type { ReadinessResponseInput } from '@sl-dlrbvp/validation';

import { PHYSICAL_DEVICE_HINT, env } from '../../config/env';
import { getReadiness } from '../../services/apiClient';
import { DEPENDENCY_LABEL, theme } from '../../theme';
import { StatusBadge } from '../../components/StatusBadge';

/**
 * PR1-M1 connectivity screen.
 *
 * Proves the mobile app reaches the API and renders its real readiness report.
 * Role-aware navigation, authentication and the citizen/surveyor screens arrive
 * in PR1-M2 onwards.
 */
export function SystemStatusScreen() {
  const [readiness, setReadiness] = useState<ReadinessResponseInput | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const result = await getReadiness();
    if (result.ok) {
      setReadiness(result.data);
      setError(null);
    } else {
      setReadiness(null);
      setError(result.error);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <ScrollView
      style={styles.scroll}
      contentContainerStyle={styles.content}
      refreshControl={<RefreshControl refreshing={loading} onRefresh={() => void load()} />}
    >
      <Text style={styles.title}>System status</Text>
      <Text style={styles.intro}>
        Live readiness reported by the API. Every dependency below is probed for real.
      </Text>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>API endpoint</Text>
        <Text style={styles.mono}>{env.apiBaseUrl}</Text>
        <Text style={styles.caption}>{env.milestone}</Text>
      </View>

      {loading && readiness === null && error === null && (
        <View style={styles.card}>
          <ActivityIndicator accessibilityLabel="Checking system status" />
          <Text style={styles.caption}>Contacting the API…</Text>
        </View>
      )}

      {error !== null && (
        <View style={[styles.card, styles.cardError]}>
          <Text style={styles.cardTitle}>Cannot reach the API</Text>
          <Text style={styles.body}>{error}</Text>
          <Text style={styles.caption}>
            Start the stack with `docker compose --profile core up -d`, then pull to refresh.
          </Text>
          <Text style={styles.caption}>{PHYSICAL_DEVICE_HINT}</Text>
          <Pressable
            style={styles.button}
            onPress={() => void load()}
            accessibilityRole="button"
            accessibilityLabel="Retry the system status check"
          >
            <Text style={styles.buttonLabel}>Retry</Text>
          </Pressable>
        </View>
      )}

      {readiness !== null && (
        <View style={styles.card}>
          <View style={styles.summaryRow}>
            <Text style={styles.cardTitle}>
              {readiness.status === 'ready' ? 'Ready' : 'Not ready'}
            </Text>
            <StatusBadge status={readiness.status === 'ready' ? 'up' : 'down'} />
          </View>
          <Text style={styles.caption}>
            Checked in {readiness.totalLatencyMs.toFixed(0)} ms · API v{readiness.version}
          </Text>

          {readiness.checks.map((check) => (
            <View key={check.name} style={styles.checkRow}>
              <View style={styles.checkHeader}>
                <Text style={styles.checkName}>
                  {DEPENDENCY_LABEL[check.name] ?? check.name}
                </Text>
                <StatusBadge status={check.status} />
              </View>
              <Text style={styles.caption}>
                {check.required ? 'Required' : 'Optional'}
                {check.latencyMs === null ? '' : ` · ${check.latencyMs.toFixed(0)} ms`}
              </Text>
              {check.detail !== null && <Text style={styles.body}>{check.detail}</Text>}
            </View>
          ))}
        </View>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  scroll: { backgroundColor: theme.colour.page },
  content: { padding: theme.spacing.md, paddingBottom: theme.spacing.xl },
  title: {
    fontSize: theme.fontSize.title,
    fontWeight: '700',
    color: theme.colour.ink,
    marginBottom: theme.spacing.xs,
  },
  intro: {
    fontSize: theme.fontSize.small,
    color: theme.colour.inkMuted,
    marginBottom: theme.spacing.md,
  },
  card: {
    backgroundColor: theme.colour.surface,
    borderColor: theme.colour.border,
    borderWidth: 1,
    borderRadius: theme.radius.md,
    padding: theme.spacing.md,
    marginBottom: theme.spacing.md,
    gap: theme.spacing.xs,
  },
  cardError: { borderColor: theme.colour.down },
  cardTitle: {
    fontSize: theme.fontSize.subtitle,
    fontWeight: '700',
    color: theme.colour.ink,
  },
  summaryRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: theme.spacing.sm,
  },
  checkRow: {
    borderTopColor: theme.colour.border,
    borderTopWidth: 1,
    paddingTop: theme.spacing.sm,
    marginTop: theme.spacing.sm,
    gap: 2,
  },
  checkHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: theme.spacing.sm,
  },
  checkName: {
    fontSize: theme.fontSize.body,
    fontWeight: '600',
    color: theme.colour.ink,
    flexShrink: 1,
  },
  body: { fontSize: theme.fontSize.small, color: theme.colour.ink },
  caption: { fontSize: theme.fontSize.caption, color: theme.colour.inkMuted },
  mono: { fontFamily: 'monospace', fontSize: theme.fontSize.small, color: theme.colour.ink },
  button: {
    backgroundColor: theme.colour.accent,
    borderRadius: theme.radius.sm,
    paddingVertical: theme.spacing.sm,
    paddingHorizontal: theme.spacing.md,
    alignSelf: 'flex-start',
    marginTop: theme.spacing.sm,
  },
  buttonLabel: {
    color: theme.colour.onAccent,
    fontWeight: '700',
    fontSize: theme.fontSize.body,
  },
});
