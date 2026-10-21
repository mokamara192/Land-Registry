# Mobile dependency register

Required by **ADR-0011 constraint 4**: every mobile dependency is checked for Android
**and** iOS compatibility before adoption, and the check is recorded here with its date.

A dependency is not added unless it:

1. supports Android and iOS,
2. is actively maintained and not deprecated,
3. has its iOS installation requirements recorded (pods, entitlements, `Info.plist` keys),
4. does not pull business logic into platform-specific code.

Last reviewed: 2026-10-08 (PR1-M1)

---

## Runtime dependencies

| Package | Version | Android | iOS | iOS requirements | Notes |
|---|---|---|---|---|---|
| `react` | 19.2.3 | ✅ | ✅ | none | Pinned to the version React Native 0.87.1 is built against. Also used by the web app, so the workspace holds exactly one React. |
| `react-native` | 0.87.1 | ✅ | ✅ | CocoaPods install on macOS | Core framework (ADR-0001). |
| `react-native-safe-area-context` | 5.10.1 | ✅ | ✅ | Autolinked pod | Safe-area insets. Ships from the RN template. |
| `react-native-app-auth` | 8.5.0 | ✅ | ✅ | Autolinked pod (AppAuth-iOS); URL scheme `sldlrbvp` registered in `Info.plist` under `CFBundleURLTypes`; `AppDelegate` must forward `openURL` | OIDC Authorization Code + PKCE (ADR-0005). Uses the system browser (Chrome Custom Tabs / SFSafariViewController), not a WebView. Android additionally needs `manifestPlaceholders = [appAuthRedirectScheme: "sldlrbvp"]` in `app/build.gradle` and a `VIEW` intent filter in `AndroidManifest.xml`. Checked 2026-10-08: peer `react-native >= 0.63.0`, satisfied. |
| `react-native-keychain` | 10.0.0 | ✅ | ✅ | Autolinked pod; Keychain Sharing entitlement needed only if sharing across app groups (not used); Face ID usage string already present | OS keystore / keychain for OIDC tokens (M2) and the SQLCipher key (M5). No peer dependencies. Checked 2026-10-08. |
| `@sl-dlrbvp/shared-types` | workspace | ✅ | ✅ | none | Pure TypeScript, no native code. |
| `@sl-dlrbvp/validation` | workspace | ✅ | ✅ | none | Pure TypeScript (Zod). See the Babel note below. |

### Transitive note: Zod and Babel

`@sl-dlrbvp/validation` depends on Zod 4, which ships `export * as ns from '...'`. React
Native's Babel preset does not transform that syntax, so Metro fails to bundle without
`@babel/plugin-transform-export-namespace-from`. The plugin is declared in
`babel.config.js` with a comment explaining why. Verified by bundling for both platforms.

---

## Development dependencies

| Package | Version | Notes |
|---|---|---|
| `typescript` | 5.9.3 | One TypeScript version across the whole workspace. The RN 0.87 template suggests TS 6, but 5.9.3 typechecks the project cleanly and avoids running two majors. Revisit when TS 6 is the ecosystem default. |
| `eslint` | 10.12.0 | Matches the rest of the monorepo. See the deliberate deviation below. |
| `typescript-eslint` | 8.71.1 | Declares support for ESLint 8, 9 and 10. |
| `@eslint/js` | 10.0.1 | Paired with ESLint 10. |
| `jest` | 29.7.0 | React Native's supported test runner, via `@react-native/jest-preset`. |
| `@types/jest` | 29.5.14 | Matches Jest 29. |
| `@babel/*` | 7.28.x | From the RN template, plus the export-namespace plugin. |
| `@react-native/*` | 0.87.1 | Babel preset, Jest preset, Metro config, TypeScript config. Version-locked to `react-native`. |
| `@react-native-community/cli*` | 20.2.0 | CLI and platform packages. |

### Deliberate deviation: no `@react-native/eslint-config`

The React Native template's ESLint config depends on **ESLint 8**, which is end-of-life.
Adopting it would either pin the mobile app to a dead ESLint major or force two ESLint
versions into the workspace. Instead the mobile app uses the shared
`@sl-dlrbvp/config/eslint.base.mjs` preset on ESLint 10, with React Native globals
declared explicitly in `eslint.config.mjs`.

Cost of this choice: we lose React Native's curated rule set, including some
React-Hooks-specific rules. When `eslint-plugin-react-hooks` and the RN config support
ESLint 10, reassess and add them back.

### Known condition: ESLint 10 peer ranges

`eslint-plugin-import`, `eslint-plugin-jsx-a11y` and `eslint-plugin-react` (pulled in by
`eslint-config-next` for the web app) declare peer support up to ESLint 9. Linting runs
correctly on ESLint 10 — verified — but `pnpm peers check` reports the unmet ranges. The
alternative was ESLint 9, which npm flags as deprecated. Monitored; no action unless
linting actually breaks.

---

## Dependencies anticipated in later milestones

Not yet installed. Each needs a two-platform check at the time of adoption, recorded here.

| Milestone | Purpose | Likely package | Known iOS requirements to verify |
|---|---|---|---|
| M2 | OIDC with PKCE | `react-native-app-auth` | URL scheme registration, `LSApplicationQueriesSchemes` |
| M2/M5 | Keystore / Keychain | `react-native-keychain` | Keychain sharing entitlement, Face ID usage string (already added) |
| M5 | Encrypted SQLite (ADR-0004) | `@op-engineering/op-sqlite` with SQLCipher | Pod configuration flag to enable SQLCipher |
| M5 | Maps with offline tiles | MapLibre React Native | Pod, and location usage strings (already added) |
| M5 | Camera | `react-native-vision-camera` | Camera and photo-library usage strings (already added) |
| M5 | Connectivity detection | `@react-native-community/netinfo` | none expected |
| M8 | QR scanning | Vision Camera code scanner | Camera usage string (already added) |
