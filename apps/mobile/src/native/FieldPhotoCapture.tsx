import { useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { theme } from '../theme';

/**
 * Parcel photo evidence surface (ADR-0001, ADR-0011).
 *
 * A live device-camera adapter needs a camera dependency whose native stack
 * (VisionCamera's Nitro modules) could not be validated for both platforms in
 * PR1 and did not pass a clean Metro bundle, so it is deliberately NOT shipped
 * here: an unvalidated two-platform native dependency is exactly what ADR-0011
 * guards against, and a faked capture would be worse than none.
 *
 * Instead, this surface accepts a durable local image file URI — the same
 * honest pattern the citizen document flow uses — and hands it to the caller to
 * upload. The server is the authority on the evidence: it sniffs magic bytes,
 * enforces size and recomputes the SHA-256 before accepting the object
 * (ADR-0012), so a filename or a claimed path is never treated as evidence on
 * its own. Live in-app camera capture is recorded as pending approved,
 * device-validated camera dependency work.
 */

export interface CapturedFieldPhoto {
  /** A durable local image file URI the surveyor supplied (file://…). */
  readonly filePath: string;
  /** The MIME type to declare on upload; the server verifies the real bytes. */
  readonly mimeType: string;
}

interface FieldPhotoCaptureProps {
  readonly onCaptured: (photo: CapturedFieldPhoto) => void;
  readonly onCancel: () => void;
}

const JPEG = 'image/jpeg';
const PNG = 'image/png';

export function FieldPhotoCapture({ onCaptured, onCancel }: FieldPhotoCaptureProps) {
  const [uri, setUri] = useState('');
  const [mimeType, setMimeType] = useState<typeof JPEG | typeof PNG>(JPEG);
  const [error, setError] = useState<string | null>(null);

  const submit = (): void => {
    const trimmed = uri.trim();
    if (!trimmed) {
      setError('Enter a readable local image file URI before adding it.');
      return;
    }
    setError(null);
    onCaptured({ filePath: trimmed, mimeType });
  };

  return (
    <ScrollView contentContainerStyle={styles.page}>
      <Text style={styles.title}>Add a parcel photo</Text>
      <Text style={styles.body}>
        Live in-app camera capture is pending approved, device-validated camera dependency work (ANDROID NATIVE
        FIELD VALIDATION PENDING). For now, add a durable local image file URI, for example a photo captured with
        the device camera app and shared into this app.
      </Text>
      <Text style={styles.body}>
        The server verifies the file's size, type (magic bytes) and SHA-256 before accepting it. A filename alone
        is never evidence.
      </Text>

      <Text style={styles.label}>Image file URI</Text>
      <TextInput
        accessibilityLabel="Parcel photo file URI"
        autoCapitalize="none"
        placeholder="file:///…/parcel-corner.jpg"
        style={styles.input}
        value={uri}
        onChangeText={setUri}
      />

      <Text style={styles.label}>File type</Text>
      <View style={styles.row}>
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ selected: mimeType === JPEG }}
          style={[styles.choice, mimeType === JPEG && styles.choiceOn]}
          onPress={() => setMimeType(JPEG)}
        >
          <Text style={mimeType === JPEG ? styles.choiceOnText : styles.choiceText}>JPEG</Text>
        </Pressable>
        <Pressable
          accessibilityRole="button"
          accessibilityState={{ selected: mimeType === PNG }}
          style={[styles.choice, mimeType === PNG && styles.choiceOn]}
          onPress={() => setMimeType(PNG)}
        >
          <Text style={mimeType === PNG ? styles.choiceOnText : styles.choiceText}>PNG</Text>
        </Pressable>
      </View>

      {error ? (
        <Text accessibilityLiveRegion="polite" style={styles.error}>
          {error}
        </Text>
      ) : null}

      <Pressable accessibilityRole="button" style={styles.primary} onPress={submit}>
        <Text style={styles.primaryText}>Add photo to this survey</Text>
      </Pressable>
      <Pressable accessibilityRole="button" style={styles.secondary} onPress={onCancel}>
        <Text style={styles.secondaryText}>Cancel</Text>
      </Pressable>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { backgroundColor: theme.colour.page, gap: theme.spacing.md, padding: theme.spacing.md, paddingBottom: theme.spacing.xl },
  title: { color: theme.colour.ink, fontSize: theme.fontSize.title, fontWeight: '700' },
  body: { color: theme.colour.inkMuted, fontSize: theme.fontSize.body, lineHeight: 22 },
  label: { color: theme.colour.ink, fontSize: theme.fontSize.small, fontWeight: '700' },
  input: { backgroundColor: theme.colour.surface, borderColor: theme.colour.border, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.ink, minHeight: 44, padding: theme.spacing.sm },
  row: { flexDirection: 'row', gap: theme.spacing.sm },
  choice: { borderColor: theme.colour.accent, borderRadius: theme.radius.md, borderWidth: 1, paddingHorizontal: theme.spacing.md, paddingVertical: theme.spacing.sm },
  choiceOn: { backgroundColor: theme.colour.accent },
  choiceText: { color: theme.colour.accent, fontWeight: '700' },
  choiceOnText: { color: theme.colour.onAccent, fontWeight: '700' },
  primary: { alignItems: 'center', backgroundColor: theme.colour.accent, borderRadius: theme.radius.md, padding: theme.spacing.md },
  primaryText: { color: theme.colour.onAccent, fontWeight: '700' },
  secondary: { alignItems: 'center', borderColor: theme.colour.accent, borderRadius: theme.radius.md, borderWidth: 1, padding: theme.spacing.md },
  secondaryText: { color: theme.colour.accent, fontWeight: '700' },
  error: { backgroundColor: theme.colour.warningBg, borderColor: theme.colour.warningBorder, borderRadius: theme.radius.sm, borderWidth: 1, color: theme.colour.warningInk, padding: theme.spacing.sm },
});
