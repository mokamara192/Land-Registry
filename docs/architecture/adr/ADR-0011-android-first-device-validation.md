# ADR-0011 — Android-first device validation with maintained iOS parity

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0 (approver direction)
**Related:** ADR-0001 (one shared React Native app)

## Context

PR1-M5 requires a real field survey captured on a physical device: GNSS capture offline,
photos, encrypted local storage, then sync. Hands-on device testing needs hardware, and
iOS additionally needs macOS with Xcode. The approver has confirmed that **Android
physical-device testing is acceptable as the required hands-on field test platform for
PR1-M5**, provided cross-platform integrity is preserved.

This is a *testing scope* decision. It does not change ADR-0001: there remains one shared
React Native + TypeScript codebase for Android and iOS.

## Decision

Android is the hands-on validation platform for PR1. iOS parity is maintained in the
codebase and configuration, and is validated later on real Apple tooling.

### Binding constraints

1. **One shared codebase.** One React Native + TypeScript application for Android and
   iOS. No Android-only application.
2. **No Android-only business logic.** Business rules, validation, geometry maths, sync
   and state live in shared TypeScript. A platform check (`Platform.OS`) may never guard a
   business rule, only a presentation or OS-capability detail.
3. **Platform-specific code stays in thin OS adapters.** Native code is limited to the
   justified adapters behind the TypeScript interfaces in ADR-0001
   (`IGeolocation`, `ICamera`, `ISecureStore`, `IQrScanner`, `IFileSystem`). Every adapter
   must have an iOS implementation written alongside the Android one, even while untested
   on device.
4. **Every mobile dependency is checked for both platforms before adoption.** A dependency
   is not added unless it supports Android *and* iOS, is actively maintained, and its iOS
   installation requirements (pods, entitlements, Info.plist keys) are recorded. The check
   is captured in `apps/mobile/docs/DEPENDENCIES.md` with the verification date.
5. **iOS configuration files are maintained, not abandoned.** `ios/` project files,
   `Podfile`, `Info.plist` usage descriptions (location, camera, photo library),
   entitlements and build settings are kept current as features land. Drift here is a
   defect.
6. **Shared TypeScript tests cover platform-independent functionality.** Domain logic,
   polygon construction, masking, validation, outbox ordering, retry and conflict
   resolution are unit-tested against the shared code, so correctness is not contingent
   on a device.
7. **Untested-on-iOS features are explicitly labelled.** Any feature not exercised on a
   physical or simulated iOS device is marked **`IOS DEVICE VALIDATION PENDING`** in the
   milestone report and in `apps/mobile/docs/PLATFORM-VALIDATION.md`.
8. **No claim of dual-platform validation without an actual iOS build.** Before the
   project is represented as validated on both platforms, an iOS build and smoke test must
   be performed on macOS with Xcode, or in a macOS CI environment, and recorded.

### iOS smoke-test definition (for when macOS tooling is available)

Minimum sequence to clear an `IOS DEVICE VALIDATION PENDING` label: install a development
build; launch; complete sign-in; grant location, camera and photo permissions; capture at
least four GNSS points; take one photo; verify the encrypted local database is created and
survives a force-quit; verify the outbox drains on reconnect; verify the map renders the
polygon offline.

## Consequences

- M5 can proceed and complete on Android hardware without blocking on macOS access.
- iOS correctness is argued from shared logic plus maintained configuration, which is
  weaker than a device test. The `IOS DEVICE VALIDATION PENDING` label exists so this is
  never silently overstated.
- Writing iOS adapter implementations that are not yet device-tested costs effort now and
  may surface defects later; accepted, because the alternative is iOS code that does not
  exist and a codebase that quietly becomes Android-only.
- Dependency selection is slower, since each candidate needs a two-platform check.
- Risk R-05 (native-module friction across platforms) is partly deferred rather than
  retired. Its mitigation is updated accordingly.

## Alternatives considered

- **Android-only prototype app:** prohibited by ADR-0001 and by the requirements.
- **Block M5 until macOS tooling is available:** rejected; it stalls the highest-risk
  milestone for a tooling dependency.
- **iOS simulator-only validation:** insufficient on its own for GNSS and camera, which
  are the point of the field test. Useful as a partial check and acceptable as the
  "simulated iOS device" path in constraint 7, but it does not substitute for the
  hardware test in constraint 8 for location-dependent behaviour.
