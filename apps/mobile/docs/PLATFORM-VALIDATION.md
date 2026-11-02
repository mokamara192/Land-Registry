# Platform validation status

Required by **ADR-0011** (Android-first device validation with maintained iOS parity).

Android is the approved hands-on validation platform for PR1. iOS parity is maintained
in code and configuration, and anything not exercised on iOS is labelled
**`IOS DEVICE VALIDATION PENDING`** here and in the milestone report.

> No feature may be represented as validated on a platform until it has actually been
> built and run there. Nothing in this document claims native validation has occurred.

Last updated: 2026-10-25 (PR1-M10 release candidate PR1-RC1 — status unchanged; native validation still pending)

> **PR1-M10:** the validation machine has no Android SDK, emulator, connected device or
> `adb`, and no macOS/Xcode (a JDK is installed; `ANDROID_HOME` unset). No APK/AAB or iOS
> build was produced; nothing ran on hardware. Verified in M10: TypeScript, ESLint and
> Jest (shared code), and the Metro **release** bundles for Android and iOS (JS only; not
> native validation). The field workflow's server contract (assignment list, idempotent
> point sync, photo upload, lost-acknowledgement replay, submit) was exercised over HTTP by
> `tests/integration/test_m10_release_vertical.py`. Both platforms remain PENDING.

---

## Headline status

| Item | Status |
|---|---|
| **Android physical/native build validation** | **PENDING — `ANDROID NATIVE FIELD VALIDATION PENDING`** — no Gradle build, no device or emulator run. Blocker: no Android SDK in the environment (`ANDROID_HOME`/`ANDROID_SDK_ROOT` unset, no `%LOCALAPPDATA%\Android\Sdk`, `adb`/`sdkmanager`/`emulator` not found, `JAVA_HOME` unset) |
| **iOS physical/native build validation** | **PENDING** — `IOS DEVICE VALIDATION PENDING`, no Xcode build, no device or simulator run (no macOS host) |
| **Shared React Native TypeScript tests** | **PASSING** — 116 tests in 11 suites (PR1-M9 sweep, includes the new `transferApi` suite) |
| **Android Metro bundle** | **PASSING** — release, `--reset-cache`, 1,544,455 B (PR1-M9) |
| **iOS Metro bundle** | **PASSING** — release, `--reset-cache`, 1,538,240 B (PR1-M9) |

### PR2-M3 C-7 surveyor QA feedback (2026-10-31; first version in `c4f733a`, structured-feedback follow-up committed separately, `PR2-M3-COMPLETION.md` §C12)

Shared code only (`src/features/surveys/qaFeedback.ts`,
`src/screens/surveyor/QaFeedbackPanel.tsx`, `SurveyorHomeScreen.tsx`, `offlineStore.ts`,
`fieldWorkflow.ts`, `surveyApi.ts`); no new dependency, no native module, no `Platform`
branching, no local table, column or outbox change. The app identifies a QA return only
from the structured `qaFeedback` field of `GET /api/v1/surveys/assigned` (mapped field by
field, fail closed); instruction text is never interpreted and is shown as ordinary
instructions. It shows the reason, the returned revision and where the copy came from
(server list with its time, or "saved on this device … may be out of date"). The field is
cached in the existing encrypted `sync_meta` table. Offline, the list shows the encrypted
device copies. The submitted screen states that QA outcomes are not sent to the device.
No QA action exists on mobile.

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Structured-feedback mapping (fail closed), imitation text refused, labels, source and staleness text, cache round trip, caching through `downloadForFieldwork` | ✅ Jest (`qaFeedback` 10, `qaFeedbackPanel` 2, `fieldWorkflow` +3, `offlineStore` +1; suite 137/137 in 14 suites) | ✅ same shared code | Pure functions; the store test uses the mocked OP-SQLite engine |
| Panel output (texts, accessibility element, stale label) | ✅ Jest (element tree of the hook-free panel; no renderer) | ✅ same shared code | Not an on-device rendering test |
| Server field the app reads | ✅ HTTP integration (`test_pr2m3_survey_qa.py`: genuine return → `qaFeedback`; imitation text → `null`; other surveyors, citizen, public refused or blind; no comment, reviewer, time or checks) | ✅ same contract | Live API run, 73/73 with the M5, M6 and resurvey suites |
| Metro release bundle | ✅ exit 0, 1,552,572 B, contains the C-7 strings | ✅ exit 0, 1,546,357 B, contains the C-7 strings | `--reset-cache`, 2026-10-31 (follow-up) |
| Feedback panel, offline device list, screen reader output | ⚠️ **Not run** — `ANDROID NATIVE FIELD VALIDATION PENDING` | ⚠️ **Not run** — `IOS DEVICE VALIDATION PENDING` | No SDK / macOS on this machine; no component-render dependency in the app |

### PR2-M1 role routing (six roles)

Shared code only (`src/navigation/roleRouting.ts`, used by `RootNavigator`); no new
dependency or native module. `legal_finance_compliance` and every staff role get the
web-portal notice; a disabled registry account gets an "Account disabled" screen.

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Routing decision | ✅ Jest (`roleRouting.test.ts`, 5 tests; suite 121/121) | ✅ same shared code | Pure function |
| Metro release bundle | ✅ exit 0, 1,546,150 B (2026-10-26) | ✅ exit 0, 1,539,935 B | Bundles contain the new routing |
| On-device behaviour | ⚠️ **Not run** — `ANDROID NATIVE FIELD VALIDATION PENDING` | ⚠️ **Not run** — `IOS DEVICE VALIDATION PENDING` | No SDK / macOS on this machine |

### PR1-M9 citizen ownership transfer section

Shared code only (`src/features/transfers/transferApi.ts`,
`src/screens/citizen/TransferSection.tsx`); no new dependency, no native module, no
`Platform` branching. "My parcels and transfers" on the citizen home screen: current
holdings, the citizen's own recipient code, a transfer request with an explicit review
step (masked recipient name only; the Idempotency-Key is generated once per reviewed draft
and reused on retry), transfer status and history (outgoing; incoming once approved),
cancel while SUBMITTED. Responses are mapped field by field and fail closed; no ledger id,
hash, officer note or counterpart identifier reaches the UI. Not a legal conveyance.

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Holding / transfer mapping, recipient-code shape, request body and Idempotency-Key reuse, cancel, refusal pass-through, labels | ✅ Unit-tested | ✅ Unit-tested | `transferApi` Jest suite (injected fetch mocks), part of the 116/116 run |
| Transfer section on the citizen home screen | ⚠️ **Bundled, not run** | ⚠️ **Bundled, not run** | Resolves in both release bundles; `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |
| Screenshot suppression for the recipient code | ⛔ **Not implemented** | ⛔ **Not implemented** | Carried-forward limitation |

### PR1-M8 citizen prototype certificate view

Shared code only; no new dependency and no native module. The citizen home screen shows a
"Prototype certificate" section for a `REGISTERED` application with a registered parcel
reference. It loads `GET /api/v1/me/certificates` once per opened application, shows the
"PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE" banner, certificate number, parcel
reference, plain-language status, certificate date, issue date, and the server's
integrity-record label. The client maps responses field by field, so no ledger
transaction identifier or other Fabric diagnostic reaches the UI.

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Certificate list mapping, selection (ISSUED first, else most recent), status labels, download-path and verification-URL checks | ✅ Unit-tested | ✅ Unit-tested | `certificateApi` Jest suite (injected fetch mocks), part of the 105/105 run |
| Citizen certificate section on the home screen | ⚠️ **Bundled, not run** | ⚠️ **Bundled, not run** | Resolves in both release bundles; `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |
| PDF opened by the system handler: `POST …/download-link` returns a 2-minute signed path, the app opens `${apiBaseUrl}${path}` through React Native core `Linking.openURL` (no bearer header needed) | ⚠️ **Not run** — `ANDROID NATIVE FIELD VALIDATION PENDING` | ⚠️ **Not run** — `IOS DEVICE VALIDATION PENDING` | No device has opened a PDF; behaviour depends on an installed viewer/browser |
| Public verification page opened through `Linking.openURL` (http/https only) | ⚠️ **Not run** — `ANDROID NATIVE FIELD VALIDATION PENDING` | ⚠️ **Not run** — `IOS DEVICE VALIDATION PENDING` | — |

Caveats for device testing:

- The download URL uses the app's API base URL: `http://10.0.2.2:8000` on the Android
  emulator, `http://localhost:8000` on the iOS simulator. A physical device needs the
  development machine's LAN address (see `src/config/env.ts`).
- The verification URL is built by the API from its `PUBLIC_VERIFICATION_BASE_URL` setting,
  the web portal's public address (`http://localhost:3000` by default). From an emulator or
  a physical device `localhost` is the device itself, so the page is not reachable without
  configuring that variable to an address the device can reach.
- The links are plain HTTP in development. Android opens them in the external browser or
  PDF viewer, not in the app; `Linking.openURL` needs no `<queries>` manifest entry because
  the app never calls `canOpenURL`. Production requires TLS.
- Signed download links expire after 2 minutes; the API's signing key is per process, so
  an API restart invalidates outstanding links.

### PR1-M5 surveyor field workflow

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Survey domain, outbox ordering, idempotency, capture-version, retry/backoff, conflict → `ATTENTION` | ✅ Unit-tested | ✅ Unit-tested | Shared Jest suites `surveyDomain`, `syncEngine`, `fieldWorkflow` |
| Encrypted store schema and repository logic | ✅ Unit-tested | ✅ Unit-tested | `offlineStore` suite with the OP-SQLite driver mocked |
| Local advisory boundary checks and neutral sketch | ✅ Unit-tested | ✅ Unit-tested | `boundaryMap` suite; never a substitute for server PostGIS |
| GNSS adapter (`@react-native-community/geolocation` 3.4.0) | ⚠️ **Bundled, not run** | ⚠️ **Bundled, not run** | Resolves in both release bundles; no device fix taken |
| Connectivity adapter (`@react-native-community/netinfo` 12.0.1) | ⚠️ **Bundled, not run** | ⚠️ **Bundled, not run** | Advisory only; sync also handles real request failure |
| SQLCipher at rest (OP-SQLite 18.2.5, `sqlcipher: true`) | ⚠️ **Not run** | ⚠️ **Not run** | Native library never compiled or opened |
| Live camera capture | ⛔ **Deferred** | ⛔ **Deferred** | VisionCamera 5 / Nitro stack removed; photo surface takes a durable file URI |
| Location permission prompt | ⚠️ **Not run** | ⚠️ **Not run** | `ACCESS_FINE_LOCATION` declared; iOS usage strings present |

### PR1-M7 ledger anchoring

M7 adds **no mobile code**. Ledger anchoring is server-side (API, anchor worker, Fabric)
and officer/admin views are web-only. The citizen application response gains an optional
`integrityRecordLabel` string; the shared mobile client ignores unknown fields and does
not display it yet. Native status is unchanged: `ANDROID NATIVE FIELD VALIDATION PENDING`,
`IOS DEVICE VALIDATION PENDING`.

### PR1-M6 citizen status changes

M6 adds no officer workflow to mobile (officer review is web-only). The shared citizen
code gains the review-state union, simple status labels, the registered parcel reference
and the rejection reason, and an explicit `isCitizenEditable` allow-list (`DRAFT`,
`READY_FOR_SUBMISSION` only). No new mobile dependency was added.

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Review-state parsing, labels, edit allow-list | ✅ Unit-tested | ✅ Unit-tested | `applicationApi` Jest suite |
| Citizen home screen showing review states | ⚠️ **Bundled, not run** | ⚠️ **Bundled, not run** | Resolves in both release bundles; `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` |

Neither Android Studio/Gradle nor macOS/Xcode was available in the development
environment, so no native binary has been produced on either platform. The JavaScript
bundle building successfully for both platforms proves module resolution, TypeScript
compilation and Babel transformation — it does **not** prove the native layer links,
launches or behaves correctly.

---

## PR1-M2/M4 shared-code detail

| Capability | Android | iOS | Evidence |
|---|---|---|---|
| Shared TypeScript compiles (`tsc --noEmit`) | ✅ Verified | ✅ Verified | Platform-independent; one typecheck covers both |
| Lint clean (ESLint 10) | ✅ Verified | ✅ Verified | Shared configuration |
| Shared logic unit tests | ✅ Verified | ✅ Verified | 46 Jest tests, including typed M4 application-list/save/concurrency/idempotency/null-clearing client coverage; no device required |
| Metro bundles the app | ✅ Verified | ✅ Verified | `react-native bundle` succeeded for both platforms |
| Workspace package resolution (`@sl-dlrbvp/*`) | ✅ Verified | ✅ Verified | Proven by the successful bundles |
| OIDC PKCE flow logic | ✅ Unit-tested | ✅ Unit-tested | Single-flight refresh, rotation persistence, fail-closed on refresh failure, provider-response normalisation (`toAuthTokens`: absent refresh/ID token, sign-in without refresh token refused) |
| Secure token storage logic | ✅ Unit-tested | ✅ Unit-tested | Keychain adapter mocked; round-trip, clear and partial-session handling |
| Native build (Gradle / Xcode) | ⚠️ **Not run** | ⚠️ **Not run** | Neither toolchain available |
| App launches on device/emulator | ⚠️ **Not run** | ⚠️ **Not run** | `IOS DEVICE VALIDATION PENDING` |
| Real sign-in through the system browser | ⚠️ **Not run** | ⚠️ **Not run** | Requires a running app; logic is unit-tested only |
| OIDC redirect returns to the app | ⚠️ **Not run** | ⚠️ **Not run** | Configuration is in place on both platforms, untested |
| Keychain/Keystore persistence across restart | ⚠️ **Not run** | ⚠️ **Not run** | Adapter is mocked in tests |
| Permission prompts | ⚠️ **Not run** | ⚠️ **Not run** | M5 requests location at runtime; never exercised on a device |

### What the unit tests do and do not prove

They prove the platform-independent logic is correct: that a refresh at expiry happens
once for concurrent callers, that a rotated refresh token is persisted, that a failed
refresh clears the session instead of looping, that no client secret is embedded, and
that a half-written session is not treated as usable.

They do not prove that `react-native-app-auth` opens a browser on a real device, that the
redirect returns to the app, or that the OS keystore persists anything. Those require a
native build.

---

## Platform configuration maintained at PR1-M2

Kept current per ADR-0011 constraint 5, even though the consuming features arrive later.

### Android

- `android/app/build.gradle` — `manifestPlaceholders = [appAuthRedirectScheme: "sldlrbvp"]`.
  The AppAuth dependency declares this placeholder; without it the Gradle build cannot
  resolve the redirect scheme.
- `android/app/src/main/AndroidManifest.xml` — `VIEW` intent filter for
  `sldlrbvp://oauth2redirect`, with `BROWSABLE` and `DEFAULT` categories. The existing
  `launchMode="singleTask"` is what lets the redirect resume the activity rather than
  launching a second copy.

### iOS

- `ios/SLDLRBVPMobile/Info.plist` — `CFBundleURLTypes` registers the `sldlrbvp` scheme;
  display name is `SL-DLRBVP (Prototype)`; usage descriptions present for location
  (when-in-use and always), camera, photo library and Face ID, each stating prototype
  status. iOS terminates an app that requests a permission with an empty usage string, so
  these cannot be left blank until M5.
- `ios/SLDLRBVPMobile/AppDelegate.swift` — conforms to
  `RNAppAuthAuthorizationFlowManager` and forwards `application(_:open:options:)` to
  `authorizationFlowManagerDelegate`. Without this the sign-in silently never completes.
  `IOS DEVICE VALIDATION PENDING`: written alongside the Android implementation as
  ADR-0011 requires, never compiled.
- `NSAppTransportSecurity` — `NSAllowsArbitraryLoads` remains `false`;
  `NSAllowsLocalNetworking` is `true` so a simulator can reach the local development API
  over HTTP. Production requires TLS.
- `ios/Podfile`, `ios/.xcode.env`, `ios/SLDLRBVPMobile.xcodeproj` are tracked in Git. Only
  build output (`Pods/`, `build/`, `xcuserdata/`) is ignored.
- CocoaPods has **not** been installed; `pod install` requires macOS.

---

## iOS smoke test definition

From ADR-0011. All steps must pass before any `IOS DEVICE VALIDATION PENDING` label is
removed:

1. Install a development build on a physical device or simulator.
2. Launch the app.
3. Complete sign-in through the system browser and confirm the redirect returns.
4. Grant location, camera and photo-library permissions.
5. Capture at least four GNSS points.
6. Take one photograph.
7. Confirm the encrypted local database is created and survives a force-quit.
8. Confirm the outbox drains on reconnect.
9. Confirm the map renders the captured polygon while offline.

Step 3 is exercisable from PR1-M2. Steps 4–9 depend on PR1-M5.

An equivalent Android device sequence is required before Android is reported as
device-validated.

### Pre-pilot Android requirement (carried forward from PR1-M5)

PR1 is not field-demonstration ready until at least one native Android validation,
preferably on a physical device, covers: Gradle build, APK install, launch, Keycloak login,
SQLCipher initialisation, assignment download, offline assignment access, GNSS permission,
real GNSS capture, accuracy metadata, camera permission, real photo capture, durable photo
persistence across restart, notes persistence, process restart, offline outbox persistence,
connectivity restoration, synchronisation, PostGIS validation and submission to
`SUBMITTED_FOR_REVIEW`. Full list: `docs/prototype/PR1-M5-COMPLETION.md`. This is a pending
platform-validation activity, not reopened M5 implementation.

---

## Validation log

| Date | Platform | Environment | Scope | Result |
|---|---|---|---|---|
| 2026-10-08 | Both | Windows, Node 24.20.0 | Typecheck, lint, 11 unit tests, Metro bundle (android + ios) | Pass |
| 2026-10-14 | Both | Windows, Node 24.20.0 | Typecheck, lint, 31 unit tests incl. OIDC logic, Metro bundle (android + ios) | Pass |
| 2026-10-21 | Both | Windows, Node 24.22.0, clean `pnpm install --frozen-lockfile` | Typecheck (after test typing fix), lint, 39 unit tests, Metro release bundle android (1,442,547 B) + ios (1,436,694 B) | Pass |
| 2026-10-21 | Both | Windows, final PR1-M3 verification | Typecheck/lint, Jest 39/39, Metro release bundle Android (1,442,547 B) + iOS (1,436,694 B) rerun after M3 | Pass — no native/device status change |
| 2026-10-22 | Both | Windows, PR1-M4 completion sweep | Typecheck/lint, Jest 46/46, Metro release bundle Android + iOS; M4 readable-local-URI upload boundary only | Pass — no native/device status change |
| 2026-10-23 | Both | Windows, PR1-M5 completion sweep | Typecheck/lint, Jest 74/74 in 9 suites, Metro release bundle Android + iOS (`--reset-cache`) including surveyor screens and GNSS/NetInfo/OP-SQLite adapters | Pass — no native/device status change |
| 2026-10-24 | Both | Windows, PR1-M6 completion sweep | Typecheck/lint, Jest 75/75 in 9 suites, Metro release bundle Android + iOS (`--reset-cache`) including the M6 citizen review-state display | Pass — no native/device status change |
| 2026-10-24 | Both | Windows, PR1-M8 citizen certificate view | Typecheck/lint, Jest 105/105 in 10 suites (new `certificateApi` suite), Metro release bundle Android (1,527,135 B) + iOS (1,520,920 B) (`--reset-cache`) including the citizen certificate section | Pass — no native/device status change |
| 2026-10-24 | Both | Windows, PR1-M9 citizen transfer section | Typecheck/lint, Jest 116/116 in 11 suites (new `transferApi` suite), Metro release bundle Android (1,544,455 B) + iOS (1,538,240 B) (`--reset-cache`) including the transfer section | Pass — no native/device status change |
| 2026-10-31 | Both | Windows, PR2-M3 C-7 surveyor QA feedback | Typecheck/lint, Jest 131/131 in 13 suites (new `qaFeedback` suite), Metro release bundle Android (1,551,495 B) + iOS (1,545,280 B) (`--reset-cache`) including the C-7 panel | Pass — no native/device status change |
| 2026-10-31 | Both | Windows, PR2-M3 C-7 follow-up (structured `qaFeedback`) | Typecheck/lint, Jest 137/137 in 14 suites (new `qaFeedbackPanel` suite), Metro release bundle Android (1,552,572 B) + iOS (1,546,357 B) (`--reset-cache`) | Pass — no native/device status change |
| 2026-10-31 | Both | Windows, PR2-M3 C-7 final corrections (context-dependent panel wording) | Typecheck/lint, Jest 140/140 in 14 suites, Metro release bundle Android (1,552,766 B) + iOS (1,546,551 B) (`--reset-cache`) | Pass — no native/device status change |
| — | Android | — | Gradle build and device launch | **Not yet run** — `ANDROID NATIVE FIELD VALIDATION PENDING` (no Android SDK) |
| — | iOS | — | Xcode build and device/simulator launch | **Not yet run** — `IOS DEVICE VALIDATION PENDING` |
