import { StyleSheet, Text, View } from 'react-native';

import type { FeedbackView } from '../../features/surveys/qaFeedback';
import { theme } from '../../theme';

/**
 * PR2-M3 C-7 read-only QA return feedback, built only from the server's structured
 * `qaFeedback` field (never from instruction text). Status is carried by text, not colour
 * alone. `standalone` makes the panel one accessibility element; inside a pressable card
 * the card reads the text itself.
 */
export function QaFeedbackPanel({
  view,
  standalone = false,
}: {
  view: FeedbackView;
  standalone?: boolean;
}) {
  return (
    <View
      style={styles.panel}
      accessible={standalone}
      accessibilityRole={standalone ? 'summary' : undefined}
      accessibilityLabel={standalone ? view.accessibilityLabel : undefined}
    >
      <Text style={styles.title}>{view.title}</Text>
      <Text style={styles.state}>{view.stateLine}</Text>
      <Text style={styles.reasonLabel}>Reason</Text>
      <Text style={styles.reason}>{view.reason}</Text>
      <Text style={styles.caption}>{view.revisionLine}</Text>
      <Text style={view.stale ? styles.stale : styles.caption}>{view.sourceLine}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  panel: {
    backgroundColor: theme.colour.warningBg,
    borderColor: theme.colour.warningBorder,
    borderRadius: theme.radius.sm,
    borderWidth: 1,
    gap: theme.spacing.xs,
    padding: theme.spacing.sm,
  },
  title: { color: theme.colour.warningInk, fontSize: theme.fontSize.body, fontWeight: '700' },
  state: { color: theme.colour.warningInk, fontSize: theme.fontSize.small, fontWeight: '700' },
  reasonLabel: {
    color: theme.colour.warningInk,
    fontSize: theme.fontSize.caption,
    fontWeight: '700',
  },
  reason: { color: theme.colour.ink, fontSize: theme.fontSize.body, lineHeight: 22 },
  caption: { color: theme.colour.warningInk, fontSize: theme.fontSize.small, lineHeight: 18 },
  stale: {
    color: theme.colour.warningInk,
    fontSize: theme.fontSize.small,
    fontStyle: 'italic',
    lineHeight: 18,
  },
});
