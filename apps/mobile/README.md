# SL-DLRBVP mobile

One React Native/TypeScript application targets **Android and iOS**. Phase 9 implements the surveyor workspace. Citizen features require Phase 10 authorization.

`src/App.tsx`, `src/ui`, `src/domain` and `src/native` are shared application code. The `native` TypeScript directory adapts Expo's cross-platform APIs; it is not a separate Java application. `modules/field-clock` contains a small Kotlin/Swift bridge for elapsed time, reboot observations and OS storage protection. Expo supplies the camera, GPS, SQLCipher, browser authentication and protected key-store integration on both platforms.

## Local checks

Use the pinned Node 24 version and the committed npm lockfile from this directory:

```powershell
npm ci --ignore-scripts
npm run typecheck
npm test
```

Expo Go and a web preview do not exercise the SQLCipher build or the local native module. Use a native development build.

## Android development

Install the compatible Android SDK and Java toolchain, then:

```powershell
npm run prebuild:android
npm run android
```

The prebuild script uses `--no-clean` to preserve an existing generated project. Generated `android` and `ios` directories are ignored; application configuration, local modules and config plugins are the reviewed sources.

For the local development API and Keycloak running on the same host, use `adb reverse tcp:8000 tcp:8000` and `adb reverse tcp:8080 tcp:8080`. The configured Android HTTP exception is restricted to loopback. Other configured endpoints require HTTPS.

## iOS development

Run on macOS with a compatible Xcode and its iOS SDK; native iOS compilation cannot be validated from this Windows workspace. From the same application directory and lockfile:

```sh
npm ci --ignore-scripts
npm run prebuild:ios
npm run ios
```

Use an iOS simulator for initial integration, then an actual iPhone for protected keys, authentication, GPS/camera, reboot, backgrounding and offline endurance. The simulator's `localhost` refers to its Mac; a physical phone needs reachable trusted HTTPS endpoints. Set `EXPO_PUBLIC_API_URL` and `EXPO_PUBLIC_OIDC_ISSUER` together with the deployment's exact issuer/callback configuration. Do not put secrets in `EXPO_PUBLIC_*` variables.

## Acceptance status

The shared offline test suite and TypeScript checks pass. Android native project generation passed; APK compilation and device tests remain pending. The iOS adapter and native-module configuration require macOS compilation and device checks. Passing module discovery is not native runtime acceptance.

Phase 9 backend enrollment, offline-grant and evidence/synchronization integration passes 149 backend tests and the live Keycloak/HTTP/PostGIS/private-storage/ClamAV workflow. Both Android and iOS JavaScript/Hermes bundles build successfully. The UI is not an accepted end-to-end field deployment. Pending work stays encrypted on logout, retry or conflict; production recovery, institutional device custody, licensed basemaps and approved surveying rules remain explicit gates in [ADR-032–ADR-034](../../docs/adr/phase-9-decisions.md).

See the [Phase 9 runbook](../../docs/phase-9/development-runbook.md) for the verified optional project-local Android toolchain, live API environment, contract regeneration and preserving service commands. The complete acceptance record and native-device procedure are in [validation/handoff](../../docs/phase-9/traceability-and-handoff.md).
