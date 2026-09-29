import type { ExpoConfig } from "expo/config";

const config: ExpoConfig = {
  name: "SL Land Registry · Field", slug: "sl-dlrbvp-field", version: "0.9.0", scheme: "sl-dlrbvp",
  orientation: "portrait", userInterfaceStyle: "light",
  platforms: ["android", "ios"],
  android: { package: "org.sl.dlrbvp.field.dev", allowBackup: false, permissions: ["ACCESS_FINE_LOCATION", "CAMERA"],
    blockedPermissions: ["android.permission.RECORD_AUDIO", "android.permission.ACCESS_BACKGROUND_LOCATION", "android.permission.READ_MEDIA_IMAGES", "android.permission.READ_MEDIA_VIDEO"] },
  ios: { bundleIdentifier: "org.sl.dlrbvp.field.dev", supportsTablet: true },
  plugins: [
    ["expo-sqlite", { useSQLCipher: true }],
    ["expo-secure-store", { configureAndroidBackup: true, faceIDPermission: "Unlock your saved survey work." }],
    ["expo-camera", { cameraPermission: "Photograph survey evidence for this assignment.", recordAudioAndroid: false }],
    ["expo-location", { locationWhenInUsePermission: "Record a boundary observation when you tap Capture GPS." }],
    "expo-local-authentication", "expo-web-browser", "@maplibre/maplibre-react-native",
    "./plugins/withFieldSecurity.cjs",
  ],
};
export default config;
