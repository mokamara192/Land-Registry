import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../../features/auth/AuthContext';
import { theme } from '../../theme';

type Reason = 'web_portal_role' | 'no_role' | 'account_disabled';

const MESSAGES: Record<Reason, { title: string; body: string }> = {
  web_portal_role: {
    title: 'Use the web portal',
    body:
      'Officer, administrator and legal, finance and compliance work is done in the ' +
      'SL-DLRBVP web portal, not in the mobile app. The mobile app serves citizens and ' +
      'surveyors.',
  },
  no_role: {
    title: 'No role assigned',
    body:
      'Your account is signed in but has no role, so there is nothing available to you ' +
      'yet. A national administrator assigns roles.',
  },
  account_disabled: {
    title: 'Account disabled',
    body:
      'Your registry account is disabled, so no permission applies to it. A national ' +
      'administrator can enable it again.',
  },
};

/**
 * Shown when a signed-in user has no mobile experience.
 *
 * Deliberately explicit rather than showing an empty dashboard: being told why
 * is more useful than a blank screen.
 */
export function NoAccessScreen({ reason }: { readonly reason: Reason }) {
  const { principal, signOut } = useAuth();
  const message = MESSAGES[reason];

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <Text style={styles.title}>{message.title}</Text>
      <View style={styles.card}>
        <Text style={styles.body}>{message.body}</Text>
        {principal !== null && (
          <Text style={styles.caption}>
            Signed in as {principal.username}
            {principal.roles.length > 0 && ` · ${principal.roles.join(', ')}`}
          </Text>
        )}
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
  content: { padding: theme.spacing.md },
  title: {
    fontSize: theme.fontSize.title,
    fontWeight: '700',
    color: theme.colour.ink,
    marginBottom: theme.spacing.sm,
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
  body: { fontSize: theme.fontSize.small, color: theme.colour.ink },
  caption: { fontSize: theme.fontSize.caption, color: theme.colour.inkMuted },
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
