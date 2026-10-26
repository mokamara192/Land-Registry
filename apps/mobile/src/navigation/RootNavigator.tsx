import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { useAuth } from '../features/auth/AuthContext';
import { CitizenHomeScreen } from '../screens/citizen/CitizenHomeScreen';
import { SignInScreen } from '../screens/shared/SignInScreen';
import { SurveyorHomeScreen } from '../screens/surveyor/SurveyorHomeScreen';
import { NoAccessScreen } from '../screens/shared/NoAccessScreen';
import { theme } from '../theme';
import { routeFor } from './roleRouting';

/**
 * Role-aware navigation (ADR-0001).
 *
 * The role comes from `/api/v1/me`, so the server decides what this user is.
 * The device never decodes the token to award itself a role, and these branches
 * are a user-experience concern only: every screen's data call is authorised
 * again by the API.
 *
 * PR1-M4 adds the citizen draft/status experience. A deliberately lightweight
 * in-screen state stack is used until navigation becomes complex enough to
 * justify a maintained two-platform navigator dependency. Surveyor field work
 * remains PR1-M5.
 */
export function RootNavigator() {
  const { status, principal, error } = useAuth();

  if (status === 'checking') {
    return (
      <View style={styles.centre}>
        <ActivityIndicator accessibilityLabel="Checking your sign-in status" />
        <Text style={styles.caption}>Checking your sign-in status…</Text>
      </View>
    );
  }

  if (status === 'error') {
    return <SignInScreen errorMessage={error} />;
  }

  if (status === 'signed_out' || principal === null) {
    return <SignInScreen errorMessage={null} />;
  }

  // PR2-M1: the routing decision is a pure, unit-tested function (roleRouting.ts).
  switch (routeFor(principal)) {
    case 'citizen':
      return <CitizenHomeScreen />;
    case 'surveyor':
      return <SurveyorHomeScreen />;
    case 'web_portal_role':
      // Officer, administrator and compliance work is a web-portal experience by
      // design (PR1-M0 §5). Saying so beats showing an empty citizen dashboard.
      return <NoAccessScreen reason="web_portal_role" />;
    case 'account_disabled':
      return <NoAccessScreen reason="account_disabled" />;
    default:
      return <NoAccessScreen reason="no_role" />;
  }
}

const styles = StyleSheet.create({
  centre: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: theme.colour.page,
    gap: theme.spacing.sm,
  },
  caption: {
    fontSize: theme.fontSize.small,
    color: theme.colour.inkMuted,
  },
});
