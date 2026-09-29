# Phase 9 - Surveyor Mobile Application

Authorized 2026-09-27, continued 2026-09-28. The shared React Native/TypeScript surveyor application for **Android and iOS** and its synthetic backend integration are implemented. Native build/device acceptance remains open, so Phase 9 is not yet fully accepted for field use. Phase 10 has not been authorized or started.

## Delivered scope

- Secure PKCE/MFA login, assigned surveys and signed offline authorization.
- GPS/instrument observations, local MapLibre boundary maps, ring capture/correction, photos/plans and field notes.
- Per-user SQLCipher storage, encrypted attachments, protected device signing keys and preserved draft revisions.
- Exact signed submissions, resumable uploads, current authorization, durable receipts, bounded synchronization pages and preserved human-review conflicts.
- Actual Ed25519 verification, encrypted versioned private S3 storage, ClamAV checks and reviewed forward database guards.

[ADR-032 through ADR-034](../adr/phase-9-decisions.md) record architecture and migration decisions. The user's explicit cross-platform clarification preserves one shared application; Kotlin/Swift are small OS adapters.

## Validation

**149 backend tests and 10 mobile domain tests pass.** TypeScript, Android/iOS Metro-Hermes exports, the live Keycloak/HTTP/PostGIS/S3/ClamAV workflow, Phase 9 API smoke, and evidence restart preservation pass. Android project generation and both native-module discovery checks pass. Native binaries, physical devices and prolonged field endurance are distinct open gates; see the exact evidence and limitations in [validation/handoff](traceability-and-handoff.md).

## Review and run

- [API, offline, evidence and security contracts](mobile-api-and-security.md)
- [Additive dictionary](data-dictionary.md), [schema catalogue](schema-additions.json) and [immutable migration hashes](migration-catalogue.json)
- [Development runbook](development-runbook.md) and [mobile setup](../../apps/mobile/README.md)
- [Acceptance, release gates and Phase 10 handoff](traceability-and-handoff.md)
- [Pinned dependency matrix](dependency-matrix.json) and [bundle hashes](bundle-validation.json)
- [Generated field OpenAPI](../../packages/contracts/field.openapi.json)

## Implementation-session record

Objective: implement the nine master Phase 9 surveyor capabilities for Android and iOS. Dependencies: pinned Expo/React Native matrix, SQLCipher/MapLibre/OS key storage, the existing FastAPI/PostGIS/Keycloak foundation, and isolated digest-pinned S3/scanner services. Files: shared mobile application, narrow backend field module, forward revisions 0012-0016, preserving development helpers, contract artifacts, tests and this documentation.

Database/API changes are applicable: six additive immutable tables, a separate submitted-survey pointer, scoped enrollment/grants/uploads/submissions/receipts/deltas and transaction-bound provider observations. Applied history is frozen; corrections are forward-only. Executable tests and runtime instructions are applicable and recorded above. Security/privacy checks include current authority, exact bytes, scoped device/cursor bindings, private encrypted evidence, immutable history and no automatic accepted-boundary or legal ownership changes.

Expected development result: prepared offline work remains encrypted and recoverable after interruptions; synchronization returns received-for-review or explicit conflict status. Remaining native, institutional, legal, maps/provider and coordinated recovery gates are explicit. There are no citizen features, government screens, Fabric consumer, certificate issuance or notification delivery changes in this phase.
