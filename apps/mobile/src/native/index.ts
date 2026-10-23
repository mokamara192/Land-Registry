/**
 * Native adapter interfaces (ADR-0001, ADR-0011).
 *
 * Native code is confined to OS-capability adapters that sit behind these
 * TypeScript contracts. The rules this file exists to enforce:
 *
 *   - No business logic in a native module. Ever.
 *   - Every adapter has BOTH an Android and an iOS implementation, written
 *     together, even while iOS remains device-untested in PR1.
 *   - Feature code depends on the interface, never on a platform.
 *
 * The implementations arrive with the milestones that need them. Declaring the
 * contracts now keeps the shared/native boundary visible from the start, and
 * means a feature cannot accidentally reach for a platform API directly.
 */

/** A single GNSS fix. `accuracyM` is recorded because phone GNSS is not survey-grade. */
export interface GeoFix {
  readonly latitude: number;
  readonly longitude: number;
  readonly accuracyM: number;
  readonly altitudeM: number | null;
  readonly capturedAt: string;
}

/** Continuous location capture during a field survey. Implemented in PR1-M5. */
export interface IGeolocation {
  requestPermission(): Promise<'granted' | 'denied' | 'restricted'>;
  getCurrentFix(): Promise<GeoFix>;
  startTracking(onFix: (fix: GeoFix) => void): Promise<void>;
  stopTracking(): Promise<void>;
}

/**
 * Parcel photography.
 *
 * A live device-camera adapter is intentionally deferred: the candidate
 * dependency (VisionCamera 5) pulls the Nitro native module stack, which could
 * not be validated for both platforms in PR1 and did not produce a clean Metro
 * bundle. Shipping an unvalidated two-platform native dependency is exactly what
 * ADR-0011 guards against. PR1-M5 therefore uses `FieldPhotoCapture`
 * (`./FieldPhotoCapture`): the surveyor supplies a durable local image file URI
 * and the server verifies the bytes (size, magic bytes, SHA-256) on upload. The
 * `capturePhoto` contract below is retained as the target shape for when a
 * device-validated camera dependency is approved.
 */
export interface ICamera {
  requestPermission(): Promise<'granted' | 'denied' | 'restricted'>;
  capturePhoto(): Promise<{ readonly filePath: string; readonly sha256: string }>;
}

/**
 * OS keystore / keychain. Holds the SQLCipher database key and OIDC tokens.
 * Implemented in PR1-M2 (tokens) and PR1-M5 (database key).
 */
export interface ISecureStore {
  set(key: string, value: string): Promise<void>;
  get(key: string): Promise<string | null>;
  remove(key: string): Promise<void>;
}

/** Certificate QR scanning. Implemented in PR1-M8. */
export interface IQrScanner {
  requestPermission(): Promise<'granted' | 'denied' | 'restricted'>;
  scanOnce(): Promise<string>;
}

/** Sandboxed file access for offline photos. Implemented in PR1-M5. */
export interface IFileSystem {
  readonly documentDirectory: string;
  exists(path: string): Promise<boolean>;
  delete(path: string): Promise<void>;
  sha256(path: string): Promise<string>;
}
