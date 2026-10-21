import * as Keychain from 'react-native-keychain';

import type { ISecureStore } from './index';

/**
 * OS keystore / keychain adapter (ADR-0001, ADR-0011).
 *
 * A thin OS-capability adapter behind the `ISecureStore` interface. It holds no
 * business logic: it stores and retrieves strings, and knows nothing about what
 * they mean.
 *
 * Used in PR1-M2 for OIDC tokens and in PR1-M5 for the SQLCipher database key.
 * Tokens must never go to AsyncStorage, which is unencrypted plain text on both
 * platforms (ADR-0005).
 *
 * Both platforms are implemented here together, as ADR-0011 requires, even
 * though iOS remains device-untested in PR1.
 *   - Android: EncryptedSharedPreferences / Keystore-backed
 *   - iOS: Keychain, with `WHEN_UNLOCKED_THIS_DEVICE_ONLY` so secrets are not
 *     carried to another device by an iCloud or encrypted backup.
 */
const ACCESSIBLE = Keychain.ACCESSIBLE.WHEN_UNLOCKED_THIS_DEVICE_ONLY;

function serviceFor(key: string): string {
  // One keychain service per logical key keeps entries independently removable.
  return `sl-dlrbvp.${key}`;
}

export const secureStore: ISecureStore = {
  async set(key: string, value: string): Promise<void> {
    await Keychain.setGenericPassword(key, value, {
      service: serviceFor(key),
      accessible: ACCESSIBLE,
    });
  },

  async get(key: string): Promise<string | null> {
    const result = await Keychain.getGenericPassword({ service: serviceFor(key) });
    if (result === false) {
      return null;
    }
    return result.password;
  },

  async remove(key: string): Promise<void> {
    await Keychain.resetGenericPassword({ service: serviceFor(key) });
  },
};
