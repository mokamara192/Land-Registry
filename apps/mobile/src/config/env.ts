import { Platform } from 'react-native';

/**
 * Environment resolution for the mobile app.
 *
 * Deliberately dependency-free at PR1-M1. A native config library arrives when
 * there is a real build-time secret to inject; until then, hard-wiring the
 * three well-known development hosts is honest and avoids a dependency that
 * would need a two-platform compatibility review (ADR-0011 constraint 4).
 *
 * Host reachability differs by platform, which is a genuine OS-level concern
 * and therefore an acceptable use of Platform.OS. No business rule may ever be
 * branched this way.
 */

/** Android emulators reach the host machine through this alias, not localhost. */
const ANDROID_EMULATOR_HOST = 'http://10.0.2.2:8000';

/** iOS simulators share the host's network stack. */
const IOS_SIMULATOR_HOST = 'http://localhost:8000';

function resolveApiBaseUrl(): string {
  return Platform.select({
    android: ANDROID_EMULATOR_HOST,
    ios: IOS_SIMULATOR_HOST,
    default: IOS_SIMULATOR_HOST,
  });
}

export const env = {
  apiBaseUrl: resolveApiBaseUrl(),
  /** Every surface must self-identify as a prototype. */
  isPrototype: true,
  milestone: 'PR1-M1 — Foundation',
} as const;

/**
 * A physical device cannot reach the emulator alias or localhost: it needs the
 * development machine's LAN address. Surfaced in the UI so the failure is
 * self-explaining rather than a blank screen.
 */
export const PHYSICAL_DEVICE_HINT =
  'On a physical device, replace the host with your development machine\'s LAN IP ' +
  '(for example http://192.168.1.20:8000) in src/config/env.ts.';
