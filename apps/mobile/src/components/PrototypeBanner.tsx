import { StyleSheet, Text, View } from 'react-native';

import { theme } from '../theme';

/**
 * Unavoidable prototype notice, shown on every screen.
 *
 * This app must never be mistaken for an official service that legally
 * registers land.
 */
export function PrototypeBanner() {
  return (
    <View style={styles.container} accessibilityRole="alert">
      <Text style={styles.tag}>PROTOTYPE</Text>
      <Text style={styles.text}>
        Synthetic demonstration data. Does not legally register land.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    backgroundColor: theme.colour.warningBg,
    borderBottomColor: theme.colour.warningBorder,
    borderBottomWidth: 2,
    paddingHorizontal: theme.spacing.md,
    paddingVertical: theme.spacing.sm,
    flexDirection: 'row',
    alignItems: 'center',
    gap: theme.spacing.sm,
  },
  tag: {
    color: theme.colour.warningInk,
    fontSize: theme.fontSize.caption,
    fontWeight: '700',
    letterSpacing: 1,
    borderColor: theme.colour.warningBorder,
    borderWidth: 1,
    borderRadius: theme.radius.sm,
    paddingHorizontal: theme.spacing.xs,
  },
  text: {
    color: theme.colour.warningInk,
    fontSize: theme.fontSize.caption,
    flex: 1,
  },
});
