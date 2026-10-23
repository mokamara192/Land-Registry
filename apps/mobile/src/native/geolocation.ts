import { PermissionsAndroid, Platform } from 'react-native';
import Geolocation, {
  type GeolocationError,
  type GeolocationResponse,
} from '@react-native-community/geolocation';

import type { GeoFix, IGeolocation } from './index';

/**
 * GNSS adapter (ADR-0001, ADR-0011).
 *
 * A thin OS-capability adapter behind `IGeolocation`. It holds no survey logic:
 * it asks the OS for permission, turns a single callback-style fix into a
 * Promise, and refuses a physically impossible reading. What counts as an
 * acceptable field accuracy is an advisory UX policy that lives in shared
 * domain code, not here — every captured value, good or poor, is returned
 * faithfully so nothing is silently discarded.
 *
 * Both platforms are written together (ADR-0011) even while iOS stays
 * device-untested in PR1:
 *   - Android: runtime ACCESS_FINE_LOCATION request via PermissionsAndroid.
 *   - iOS: Geolocation.requestAuthorization, backed by the Info.plist
 *     when-in-use usage description.
 */

const FIX_TIMEOUT_MS = 20_000;

function isFiniteNumber(value: number): boolean {
  return typeof value === 'number' && Number.isFinite(value);
}

/**
 * Reject a physically impossible reading rather than storing it. A fix that is
 * NaN, infinite or out of the valid lat/long range is a device fault, not a
 * poor-quality-but-real measurement, and must never enter a boundary.
 */
function toGeoFix(position: GeolocationResponse): GeoFix {
  const { latitude, longitude, altitude, accuracy } = position.coords;
  if (!isFiniteNumber(latitude) || !isFiniteNumber(longitude)) {
    throw new Error('The location reading was not a finite coordinate.');
  }
  if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
    throw new Error('The location reading was outside the valid coordinate range.');
  }
  if (!isFiniteNumber(accuracy) || accuracy < 0) {
    throw new Error('The location reading reported no usable accuracy.');
  }
  return {
    latitude,
    longitude,
    accuracyM: accuracy,
    altitudeM: altitude !== null && isFiniteNumber(altitude) ? altitude : null,
    capturedAt: new Date(position.timestamp).toISOString(),
  };
}

async function requestAndroidPermission(): Promise<'granted' | 'denied' | 'restricted'> {
  const result = await PermissionsAndroid.request(
    PermissionsAndroid.PERMISSIONS.ACCESS_FINE_LOCATION,
    {
      title: 'Location access for field survey',
      message:
        'Boundary capture needs your location to record parcel corner points. ' +
        'Readings are stored encrypted on this device until you sync.',
      buttonPositive: 'Allow',
      buttonNegative: 'Deny',
    },
  );
  if (result === PermissionsAndroid.RESULTS.GRANTED) return 'granted';
  if (result === PermissionsAndroid.RESULTS.NEVER_ASK_AGAIN) return 'restricted';
  return 'denied';
}

function requestIosPermission(): Promise<'granted' | 'denied' | 'restricted'> {
  return new Promise((resolve) => {
    Geolocation.requestAuthorization(
      () => resolve('granted'),
      (error: GeolocationError) => resolve(error.code === error.PERMISSION_DENIED ? 'denied' : 'restricted'),
    );
  });
}

export const geolocation: IGeolocation = {
  requestPermission(): Promise<'granted' | 'denied' | 'restricted'> {
    // Permission acquisition is a genuine OS-level concern: Android uses a
    // runtime PermissionsAndroid request, iOS uses CoreLocation authorization.
    // Platform.select dispatches at the OS boundary only; no survey rule is
    // branched here.
    const request = Platform.select({
      android: requestAndroidPermission,
      ios: requestIosPermission,
      default: requestIosPermission,
    });
    return request();
  },

  getCurrentFix(): Promise<GeoFix> {
    // An explicit, user-initiated single fix. There is deliberately no implicit
    // capture: a boundary point is only recorded when the surveyor asks for it.
    return new Promise((resolve, reject) => {
      Geolocation.getCurrentPosition(
        (position) => {
          try {
            resolve(toGeoFix(position));
          } catch (error) {
            reject(error instanceof Error ? error : new Error('Invalid location reading.'));
          }
        },
        (error: GeolocationError) => {
          reject(new Error(`Location unavailable (code ${error.code}): ${error.message}`));
        },
        { enableHighAccuracy: true, timeout: FIX_TIMEOUT_MS, maximumAge: 0 },
      );
    });
  },

  startTracking(onFix: (fix: GeoFix) => void): Promise<void> {
    watchId = Geolocation.watchPosition(
      (position) => {
        try {
          onFix(toGeoFix(position));
        } catch {
          // A single impossible reading in a stream is dropped, not surfaced:
          // the surveyor still has explicit capture for every recorded point.
        }
      },
      undefined,
      { enableHighAccuracy: true, distanceFilter: 0, interval: 2_000, fastestInterval: 1_000 },
    );
    return Promise.resolve();
  },

  stopTracking(): Promise<void> {
    if (watchId !== null) {
      Geolocation.clearWatch(watchId);
      watchId = null;
    }
    return Promise.resolve();
  },
};

let watchId: number | null = null;
