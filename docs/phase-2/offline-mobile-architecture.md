# Offline mobile architecture

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decision: ADR-010 with ADR-004/005/007/009. Requirements: REQ-1.03, REQ-1.15, NF-06 and AC-07–AC-10/AC-29.

## Runtime and native build choice

Select one React Native/TypeScript application with role-specific surveyor/citizen navigation and shared accessible primitives. Android is the pilot delivery target; retain iOS-compatible interfaces where practical. React Native remains mandatory. Use Expo development builds/prebuild as the design baseline, subject to native compatibility gates; Expo Go is not the target runtime.

Select encrypted SQLite through an evaluated native SQLCipher integration, and MapLibre React Native for native mapping/offline packs. Expo SQLite documents SQLCipher configuration for native builds; MapLibre documents an Expo configuration plugin. These documented capabilities do not establish compatibility of the full selected device/library combination. [Expo SQLite](https://docs.expo.dev/versions/latest/sdk/sqlite/), [MapLibre Expo setup](https://maplibre.org/maplibre-react-native/docs/setup/expo/).

Use Expo-native camera/location/task modules where they pass the acceptance profile; isolate device GNSS and signing behind ports for external instruments or enterprise controls. Version pins, Android API/JDK/SDK requirements and optional iOS/macOS build tooling must be verified as one matrix before implementation. Bare React Native is the fallback only if a tested required native capability cannot be maintained through development builds/configuration plugins.

## Local components and data

```mermaid
flowchart TD
    ui[Role-specific accessible UI] --> usecase[Local survey use cases]
    usecase --> db[(Encrypted SQLite records and queue)]
    usecase --> files[(Encrypted attachment files)]
    usecase --> device[GPS, camera and device signing ports]
    device --> key[OS-protected enrolled keys]
    maps[Licensed offline map packs] --> ui
    db --> sync[Sync coordinator]
    files --> sync
    sync <-->|Current auth, uploads and manifests| api[Registry API]
    api --> conflicts[Conflict and authorization outcomes]
    conflicts --> db
```

Store assigned task snapshots, source/base versions, raw observations, proposed geometry, accuracy/CRS metadata, notes, file manifests, signatures, operation identities, upload offsets, receipts and conflict copies. Keep accepted server snapshots separate from mutable local drafts. A local assignment/role cache is not current server authority.

Keep a separate encrypted namespace/key binding per user; OS-protected wrapping keys guard data keys. Large photographs/plans need authenticated encrypted file storage, not merely paths inside an encrypted database. Stream decryption only for authorized upload/viewing and avoid plaintext temporary files/backups. Basemap packs may be non-confidential, but cached cadastral overlays and case-specific pack metadata require classification/protection.

The save operation commits both durable local evidence state and queue intent or retains a recoverable staged-file manifest. Fsync/transaction behavior and device storage exhaustion must be tested on real hardware. A spinner disappearing is not durable-save evidence. App upgrades migrate local schema without losing pending work; incompatible upgrades block safely with a recovery path.

## Offline access policy

Provision online after validating account, assignment, device and assurance. Issue a signed, bounded offline-work grant covering subject/device, assignment/version scope, policy version and expiry; retain no password. Local unlock requires the approved device PIN/biometric/key access and a valid local grant. Binding to local time alone is vulnerable to clock rollback; combine recorded trusted time, monotonic elapsed time where available and conservative reauthentication after uncertain clock/reboot conditions. Do not claim tamper-proof time on arbitrary phones.

Expiry, logout or user switch locks protected data without deleting unsynchronized evidence. Another logged-in user cannot inherit it. Remote revocation becomes observable on reconnect; server acceptance always rechecks current identity and assignment. Recover revoked/reassigned work through a separately authorized review channel, preserving original submitter/evidence provenance, not by changing the user ID on the pending operation.

Device-bound encryption can make work unrecoverable after total device/key loss. Document this operational risk, encourage supervised synchronization and define any escrow decision through privacy/security review rather than silently copying keys to a cloud backup. T-04's 72-hour endurance exercise does not approve a 72-hour access window.

## Synchronization protocol

1. Reauthenticate with Keycloak, establish current registry permissions and obtain a scoped server sync cursor. Cursor scope includes subject, assignment and policy/version; it cannot request arbitrary other users' changes.
2. Push a metadata/attachment manifest with immutable client operation ID and base server version. Create bounded upload sessions for missing bytes. Resume chunks and verify final digest/length before finalization; expired sessions can be replaced without changing the logical evidence identity.
3. Submit the complete signed evidence manifest. Server verifies signature/key eligibility, assignment, base version, scan results and hashes, then commits the accepted submission/receipt atomically. Transport completion is not qualified survey acceptance.
4. On a lost response, query/retry the same principal/operation/payload. Return the original receipt only after current access checks; changed payload under the same ID is a conflict. Persist server receipt before clearing local pending flags.
5. Pull authorized deltas with a consistent cursor watermark. Apply them transactionally; include assignment revocation/tombstones for removable cached accepted data, but quarantine rather than delete unsynced conflicting evidence.
6. Preserve both draft/base/server versions on material conflict. Qualified resolution creates a new signed/reviewed version; never automatically merge accepted geometry, rights or decision evidence by timestamp.

Queue states retain the Phase 1 meanings: LOCAL_DRAFT, QUEUED, UPLOADING, SERVER_VALIDATING, ACCEPTED, PARTIAL, RETRY_REQUIRED, CONFLICT and AUTHORIZATION_REQUIRED. Server official state is a separate dimension. Display last sync, pending item/byte counts, specific recoverable errors and available map coverage.

Use bounded retry/backoff, connectivity/cost and battery controls, and explicit foreground resume. Background scheduling and protected-key availability may delay execution; a locked device need not release sensitive keys simply to meet a sync promise. Expo background tasks are OS-scheduled and may not run immediately. [Expo BackgroundTask](https://docs.expo.dev/versions/latest/sdk/background-task/).

## Native feasibility and validation gates

Before confirming ADR-010 for production, demonstrate a compatible native build on the selected low-resource Android fleet: encrypted SQLite plus encrypted files, biometric/key lifecycle, camera/GPS accuracy metadata, signed manifest, offline map licensing/storage, low-storage behavior, background/foreground retry, revoked access and local migration. Include reboot, process kill, repeated upload interruption and conflicting edits. Keep the build/signing credentials under approved custody; cloud builds are optional.

Record a dependency matrix with selected versions, native configuration/plugins, required Android permissions, build hosts/toolchains, licenses, maintenance status and known platform limitations. Permissions must be requested in context and minimized; continuous background location is not presumed necessary for manual parcel point capture.

If native requirements fail, document the specific unsupported capability, cost and migration impact before moving to bare React Native or another storage adapter. Keep the wire sync contract and domain evidence semantics stable. No mobile scaffold or native toolchain is installed in this phase.
