import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { PHYSICAL_DEVICE_HINT, env } from '../../config/env';
import { useAuth } from '../../features/auth/AuthContext';
import { theme } from '../../theme';

/**
 * Sign-in screen.
 *
 * Sign-in opens the system browser (Chrome Custom Tabs / SFSafariViewController)
 * for an Authorization Code + PKCE flow. Credentials are never typed into a
 * surface this app controls.
 */
export function SignInScreen({ errorMessage }: { readonly errorMessage: string | null }) {
  const { signIn, status } = useAuth();
  const busy = status === 'checking';

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <Text style={styles.title}>Sign in</Text>
      <Text style={styles.intro}>
        Citizens and surveyors sign in with their SL-DLRBVP account. You will be taken to a
        secure browser page to enter your details.
      </Text>

      {errorMessage !== null && (
        <View style={[styles.card, styles.cardError]}>
          <Text style={styles.cardTitle}>Sign-in problem</Text>
          <Text style={styles.body}>{errorMessage}</Text>
          <Text style={styles.caption}>{PHYSICAL_DEVICE_HINT}</Text>
        </View>
      )}

      <View style={styles.card}>
        <Pressable
          style={[styles.button, busy && styles.buttonDisabled]}
          onPress={() => void signIn()}
          disabled={busy}
          accessibilityRole="button"
          accessibilityLabel="Sign in to SL-DLRBVP"
          accessibilityState={{ disabled: busy }}
        >
          {busy ? (
            <ActivityIndicator color={theme.colour.onAccent} />
          ) : (
            <Text style={styles.buttonLabel}>Sign in</Text>
          )}
        </Pressable>
        <Text style={styles.caption}>Connecting to {env.apiBaseUrl}</Text>
      </View>

      <View style={styles.card}>
        <Text style={styles.cardTitle}>Prototype accounts</Text>
        <Text style={styles.body}>
          Every account in this system is synthetic. The test users for this milestone are
          listed in infrastructure/docker/keycloak/README.md.
        </Text>
      </View>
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
  body: { fontSize: theme.fontSize.small, color: theme.colour.ink },
  caption: { fontSize: theme.fontSize.caption, color: theme.colour.inkMuted },
  button: {
    backgroundColor: theme.colour.accent,
    borderRadius: theme.radius.sm,
    paddingVertical: theme.spacing.sm + 2,
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 44,
  },
  buttonDisabled: { opacity: 0.6 },
  buttonLabel: {
    color: theme.colour.onAccent,
    fontWeight: '700',
    fontSize: theme.fontSize.body,
  },
});
