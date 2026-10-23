# PR1-M5 surveyor offline field workflow

**Status: PR1-M5 COMPLETE** — verification evidence in `PR1-M5-COMPLETION.md`.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** Field observations, evidence,
> geometry and validation are synthetic prototype records. A survey submitted for review
> is not an approved survey, registered parcel, ownership record, certificate or ledger
> transaction. **SURVEYING AUTHORITY VALIDATION REQUIRED** for any field-quality threshold
> or real-world evidentiary process.

## Scope boundary

M5 enables an assigned surveyor to download an authorised task, work locally without a
network, record ordered GNSS observations and notes, queue evidence/synchronisation, obtain
server PostGIS validation, and submit the survey for later review. It stops at
`SUBMITTED_FOR_REVIEW`. M5 does not implement M6 officer approval/rejection/registration,
M7 Fabric, M8 certificates or M9 transfers.

## State model

The encrypted device store represents field/sync progress:

```text
ASSIGNED → DOWNLOADED_FOR_FIELDWORK → IN_PROGRESS → READY_TO_SYNC → SYNCED
                                                               → SUBMITTED_FOR_REVIEW
```

The server retains only authoritative remote capture states: `ASSIGNED`, `IN_PROGRESS` and
`SUBMITTED_FOR_REVIEW`. Existing legacy M3 states remain readable for migration compatibility,
but M5 creates no endpoint to approve, reject or register a survey. A device-local sync state
is never asserted as a server state.

## Ownership and task minimisation

The server filters assigned-survey queries by the verified Keycloak `sub` and rechecks that
same subject for every point sync, photo upload, validation and submission. Assignment IDs,
surveyor IDs, cached role claims and local records cannot grant access. Task downloads include
only survey/context, district/community, optional provisional application geometry, allowed
instructions, current server version and submission state; they omit unrelated citizen data.

## Offline store and outbox

ADR-0004 requires OP-SQLite with SQLCipher. A random database key is generated once and stored
only through the existing Keychain/Keystore boundary; access, refresh and ID tokens are never
stored in survey tables or outbox payloads. The relational local store holds assignments,
points, photos, notes, local geometry state, sync metadata and typed outbox operations.

Outbox order is explicit:

```text
SYNC_POINTS → UPLOAD_PHOTO → SUBMIT_SURVEY
```

Each operation has a stable local operation ID, idempotency key, dependencies, retry count,
last failure, next attempt time and terminal/attention state. Jobs are removed only after the
server confirms the exact operation. Connectivity is advisory; the engine also handles actual
request failure and retries only classified transient failures with bounded backoff. Version
conflicts preserve local data and become `ATTENTION`, never an overwrite or automatic discard.

## Capture quality and geometry

Each point preserves local UUID, ordered sequence, latitude/longitude, horizontal accuracy,
optional altitude/vertical accuracy, UTC device capture timestamp and capture source. The UI
labels the configurable quality bands as **PROTOTYPE FIELD-QUALITY THRESHOLD — SURVEYING
AUTHORITY VALIDATION REQUIRED**; low-quality observations remain visible and are never silently
dropped.

The shared local validator provides only advisory checks: minimum three points, polygon closure,
obvious self-intersection and near-zero area. It may render a neutral local geometry canvas when
map tiles are unavailable. It never substitutes for authoritative PostGIS geometry validation,
area, perimeter, zone guard, duplicate, overlap, containment or adjacency results. M5 preserves
the separation between citizen provisional geometry, survey observations, survey draft geometry
and a later M6-approved parcel geometry.

## Evidence

A field photo is referenced by a durable local image file URI, recorded in the encrypted store
and uploaded through the authenticated API to the private `SURVEY_PHOTOS` bucket. The server is
the authority on the evidence: it verifies permitted image magic bytes, bounded size and SHA-256,
stores opaque keys, HEAD-verifies metadata and attempts compensating cleanup after any post-PUT
failure, and returns the authoritative digest that the device then records. No citizen
document-upload endpoint is reused as a substitute for survey evidence.

A live in-app device-camera adapter is intentionally deferred. The candidate dependency,
`react-native-vision-camera` 5, pulls the Nitro native module stack (`react-native-nitro-modules`,
`react-native-nitro-image`), an ABI-coupled set that could not be validated for both platforms in
this environment and did not produce a clean Metro bundle. Shipping an unvalidated two-platform
native dependency is exactly what ADR-0011 guards against, and a faked capture would be worse than
none, so the photo surface takes a durable file URI and leaves live capture recorded as
**ANDROID NATIVE FIELD VALIDATION PENDING**. The `ICamera` contract is retained as the target
shape for when a device-validated camera dependency is approved.

## Native/device limitation

Location (`@react-native-community/geolocation`), connectivity
(`@react-native-community/netinfo`) and encrypted storage (`@op-engineering/op-sqlite` with
SQLCipher) are thin OS adapters behind shared TypeScript contracts; the photo surface takes a
durable file URI pending an approved camera dependency. The shared logic is unit-tested (Jest),
the whole app type-checks and lints clean, and the surveyor screens plus every native adapter
import resolve into a real Metro bundle for **both** platforms (`react-native bundle` completes
for `--platform android` and `--platform ios`). What remains is on-device execution: an Android
Gradle build and GNSS/SQLCipher-at-rest run on a device or emulator is **ANDROID NATIVE FIELD
VALIDATION PENDING**, and iOS remains **IOS DEVICE VALIDATION PENDING**. These are honest
limitations of this environment (no device, no Gradle/Xcode), not gaps in the shared code.

Offline basemap tiles are not claimed unless actually downloaded and licensed; the boundary view
is a neutral local sketch, and lack of tiles never blocks point capture, sync or submission.
