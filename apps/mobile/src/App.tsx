import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar, StyleSheet, Text, View } from 'react-native';

import { PrototypeBanner } from './components/PrototypeBanner';
import { AuthProvider } from './features/auth/AuthContext';
import { RootNavigator } from './navigation/RootNavigator';
import { theme } from './theme';

/**
 * SL-DLRBVP mobile application root.
 *
 * ONE shared React Native + TypeScript codebase for Android and iOS (ADR-0001).
 *
 * PR1-M2 adds authentication and role-aware navigation. The role is decided by
 * the API, not by the device.
 */
export default function App() {
  return (
    <SafeAreaProvider>
      {/*
        React Native 0.87 removed StatusBar's `backgroundColor` prop. The tint
        behind the status bar now comes from the SafeAreaView background, which
        is why `root` is the accent colour and each content area sets its own.
      */}
      <StatusBar barStyle="light-content" />
      <SafeAreaView style={styles.root} edges={['top', 'left', 'right']}>
        <PrototypeBanner />
        <View style={styles.header}>
          <Text style={styles.headerTitle}>SL-DLRBVP</Text>
          <Text style={styles.headerSubtitle}>Digital Land Registry</Text>
        </View>
        <AuthProvider>
          <RootNavigator />
        </AuthProvider>
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    // Accent, so the safe-area inset behind the status bar matches the header.
    backgroundColor: theme.colour.accent,
  },
  header: {
    backgroundColor: theme.colour.accent,
    paddingHorizontal: theme.spacing.md,
    paddingVertical: theme.spacing.md,
  },
  headerTitle: {
    color: theme.colour.onAccent,
    fontSize: theme.fontSize.title,
    fontWeight: '700',
    letterSpacing: 1,
  },
  headerSubtitle: {
    color: theme.colour.onAccent,
    fontSize: theme.fontSize.small,
    opacity: 0.9,
  },
});
