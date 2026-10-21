# ADR-0001 — One shared React Native app for Android and iOS

**Status:** Accepted · **Date:** 2026-10-08 · **Milestone:** PR1-M0

## Context

The prototype needs two very different mobile experiences (citizen and field surveyor)
on both Android and iOS, including GNSS capture, camera, QR scanning, offline encrypted
storage and map rendering. The master requirements mandate React Native + TypeScript and
prohibit Flutter and separate native applications.

## Decision

Build **one** React Native + TypeScript application serving both roles, with navigation
and feature exposure driven by role claims in the OIDC token.

Native code is permitted only as thin OS-capability adapters behind TypeScript
interfaces. Two are anticipated:

| Adapter | Reason | Logic allowed |
|---|---|---|
| Continuous GNSS capture service (Kotlin + Swift) | Foreground-service and background-location handling cannot be guaranteed from JS alone during a field survey | None; emits raw fixes |
| SQLCipher-backed SQLite binding | Encryption at rest for survey data; provided by a library, not hand-written | None |

Any additional native module requires its own ADR.

## Consequences

- Single codebase, single release pipeline, shared business logic and validation.
- Role-aware navigation adds a branching layer in the navigator; mitigated by separate
  screen folders per role.
- A development build (not Expo Go) is required from M1 because of the native modules.
- Both platforms must be exercised in M5; platform-specific permission flows (iOS
  background location, Android foreground service notification) are explicit tasks.

## Alternatives considered

- **Two apps (citizen and surveyor):** rejected; duplicates auth, sync and API layers for
  a prototype, and the requirement mandates one shared app.
- **Flutter:** prohibited.
- **Native Kotlin + Swift apps:** prohibited.
- **Expo managed workflow:** rejected; SQLCipher and the GNSS service need custom native
  code.
