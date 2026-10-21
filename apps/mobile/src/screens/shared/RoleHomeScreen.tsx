import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../../features/auth/AuthContext';
import { theme } from '../../theme';

export interface UpcomingItem {
  readonly label: string;
  readonly milestone: string;
}

/**
 * Shared layout for a role's landing screen.
 *
 * Both role home screens are the same shape at PR1-M2: identity, the
 * capabilities the server granted, and what is coming. Sharing the layout keeps
 * the difference between roles in the data, not duplicated in markup.
 */
export function RoleHomeScreen({
  heading,
  intro,
  scopePath,
  upcoming,
}: {
  readonly heading: string;
  readonly intro: string;
  readonly scopePath: string;
  readonly upcoming: readonly UpcomingItem[];
}) {
  const { principal, signOut } = useAuth();

  if (principal === null) {
    return null;
  }

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <Text style={styles.title}>{heading}</Text>
      <Text style={styles.intro}>{intro}</Text>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Signed in</Text>
        <Text style={styles.body}>
          {principal.fullName ?? principal.username}
          {principal.fullName !== null && ` (${principal.username})`}
        </Text>
        <Text style={styles.caption}>
          Role{principal.roles.length > 1 ? 's' : ''}: {principal.roles.join(', ')}
        </Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>What you may do</Text>
        <Text style={styles.caption}>
          Granted by the server. Every request is authorised again by the API.
        </Text>
        {principal.capabilities.map((capability) => (
          <Text key={capability} style={styles.capability}>
            • {capability}
          </Text>
        ))}
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Coming next</Text>
        {upcoming.map((item) => (
          <Text key={item.label} style={styles.body}>
            • {item.label} — {item.milestone}
          </Text>
        ))}
        <Text style={styles.caption}>Server area: {scopePath}</Text>
      </View>

      <Pressable
        style={styles.button}
        onPress={() => void signOut()}
        accessibilityRole="button"
        accessibilityLabel="Sign out"
      >
        <Text style={styles.buttonLabel}>Sign out</Text>
      </Pressable>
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
  cardTitle: {
    fontSize: theme.fontSize.subtitle,
    fontWeight: '700',
    color: theme.colour.ink,
  },
  body: { fontSize: theme.fontSize.small, color: theme.colour.ink },
  caption: { fontSize: theme.fontSize.caption, color: theme.colour.inkMuted },
  capability: {
    fontSize: theme.fontSize.caption,
    color: theme.colour.ink,
    fontFamily: 'monospace',
  },
  button: {
    backgroundColor: theme.colour.accent,
    borderRadius: theme.radius.sm,
    paddingVertical: theme.spacing.sm + 2,
    paddingHorizontal: theme.spacing.md,
    alignSelf: 'flex-start',
    minHeight: 44,
    justifyContent: 'center',
  },
  buttonLabel: {
    color: theme.colour.onAccent,
    fontWeight: '700',
    fontSize: theme.fontSize.body,
  },
});
