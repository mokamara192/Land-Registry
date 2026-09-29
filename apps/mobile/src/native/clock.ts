import { requireNativeModule } from "expo";
import { Platform } from "react-native";
import type { ClockObservation } from "../domain/types.ts";

export function observeClock(): ClockObservation {
  // No Date.now fallback: an absent native clock cannot authorize offline work.
  return requireNativeModule<{ observe(): ClockObservation }>("FieldClock").observe();
}

export async function protectStorage(uri: string): Promise<void> {
  if (Platform.OS === "ios") {
    await requireNativeModule<{ protectStorage(uri: string): Promise<void> }>("FieldClock").protectStorage(uri);
  }
}
