import { StyleSheet, Text, View } from 'react-native';

import { STATUS_COLOUR, STATUS_LABEL, isStatusKey, theme } from '../theme';

/**
 * Status pill. Carries a text label as well as a colour, so status is never
 * communicated by colour alone.
 */
export function StatusBadge({ status }: { readonly status: string }) {
  const key = isStatusKey(status) ? status : 'skipped';
  const colour = STATUS_COLOUR[key];

  return (
    <View style={[styles.badge, { borderColor: colour }]}>
      <Text style={[styles.label, { color: colour }]}>{STATUS_LABEL[key]}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    borderWidth: 1,
    borderRadius: theme.radius.pill,
    paddingHorizontal: theme.spacing.sm,
    paddingVertical: 2,
    alignSelf: 'flex-start',
  },
  label: {
    fontSize: theme.fontSize.caption,
    fontWeight: '700',
    letterSpacing: 0.5,
    textTransform: 'uppercase',
  },
});
