import type { PropsWithChildren } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from "react-native";

export const colors = { ink: "#15392f", muted: "#53675e", green: "#176b4f", paper: "#f2f4ed", white: "#ffffff", line: "#cbd7cc", amber: "#80540b", danger: "#952f2f" };
export function Button({ title, onPress, disabled = false, secondary = false }: { title: string; onPress(): void; disabled?: boolean; secondary?: boolean }) {
  return <Pressable accessibilityRole="button" accessibilityLabel={title} disabled={disabled} onPress={onPress}
    style={({ pressed }) => [styles.button, secondary && styles.secondary, (disabled || pressed) && { opacity: 0.5 }]}>
    <Text style={[styles.buttonText, secondary && { color: colors.ink }]}>{title}</Text>
  </Pressable>;
}
export function Card({ children }: PropsWithChildren) { return <View style={styles.card}>{children}</View>; }
export function Heading({ children }: PropsWithChildren) { return <Text accessibilityRole="header" style={styles.heading}>{children}</Text>; }
export function Copy({ children }: PropsWithChildren) { return <Text style={styles.copy}>{children}</Text>; }
export function Busy({ message }: { message: string }) { return <View accessibilityLiveRegion="polite" style={styles.row}><ActivityIndicator color={colors.green}/><Copy>{message}</Copy></View>; }
export function Input({ label, value, onChangeText, multiline = false, maxLength = 4000 }: { label: string; value: string; onChangeText(value: string): void; multiline?: boolean; maxLength?: number }) {
  return <View style={{ gap: 6 }}><Text style={styles.label}>{label}</Text><TextInput accessibilityLabel={label} value={value} onChangeText={onChangeText}
    multiline={multiline} maxLength={maxLength} autoCorrect={false} style={[styles.input, multiline && { minHeight: 96, textAlignVertical: "top" }]}/></View>;
}
export const styles = StyleSheet.create({
  page: { flex: 1, backgroundColor: colors.paper }, content: { padding: 20, gap: 16, paddingBottom: 48 },
  header: { backgroundColor: colors.ink, padding: 22, gap: 6 }, eyebrow: { color: "#b7d7c7", fontSize: 12, fontWeight: "700", letterSpacing: 2 },
  title: { color: colors.white, fontSize: 30, fontWeight: "700" }, subtitle: { color: "#dce9de", fontSize: 15 },
  card: { backgroundColor: colors.white, borderRadius: 16, padding: 18, borderWidth: 1, borderColor: colors.line, gap: 12 },
  heading: { color: colors.ink, fontWeight: "700", fontSize: 21 }, copy: { color: colors.muted, fontSize: 16, lineHeight: 24 },
  label: { color: colors.ink, fontSize: 15, fontWeight: "600" }, input: { borderWidth: 1, borderColor: colors.line, borderRadius: 10, padding: 13, color: colors.ink, backgroundColor: colors.white, fontSize: 17 },
  button: { minHeight: 50, padding: 13, backgroundColor: colors.green, borderRadius: 10, justifyContent: "center", alignItems: "center" },
  secondary: { backgroundColor: "#e7eee6", borderWidth: 1, borderColor: colors.line }, buttonText: { color: colors.white, fontWeight: "700", fontSize: 16 },
  row: { flexDirection: "row", alignItems: "center", gap: 12, flexWrap: "wrap" },
  error: { color: colors.danger, backgroundColor: "#fff0e9", padding: 14, fontSize: 16, lineHeight: 23, borderRadius: 10 },
});
