# Mobile contracts and security

2026-09-28. This is a development/test-gated surveyor interface. Read [ADR-032–ADR-034](../adr/phase-9-decisions.md), [database additions](data-dictionary.md), [OpenAPI](../../packages/contracts/field.openapi.json) and the [validation/handoff](traceability-and-handoff.md). Citizen workflows, government screens, legal decisions, certificate issuance and Fabric consumers remain outside Phase 9.

## Shared application and trust boundaries

One React Native/TypeScript application targets Android and iOS. Expo supplies cross-platform SQLCipher, camera, location, authentication and file APIs; a small Kotlin/Swift module provides a boot-aware monotonic clock and platform protection. Java/Kotlin/Swift adapters do not replace the shared application.

System-browser authorization code with PKCE uses the existing public `sl-dlrbvp-mobile` client. The exact development callback is `sl-dlrbvp://oauth/callback`; the loopback harness callback remains allowlisted. `/auth/me` resolves the registry principal. IAM labels/JWT roles confer no registry authority. Access tokens stay in memory, refresh credentials use locally authenticated SecureStore, and the server performs live introspection followed by current database authorization. A custom scheme is a development choice; verified application links and domain custody remain a release gate.

The vault namespace binds issuer and registry user UUID. A random SQLCipher key, AES-256-GCM attachment key and software Ed25519 seed are protected at rest by OS SecureStore/local authentication. Missing keys beside existing work fail into recovery without overwriting files. Attachments are encrypted, persisted, authenticated and hashed before a draft references them. Local database operations serialize on one keyed connection. Draft revisions, exact signed submissions and receipts remain retained; a receipt and local queue acknowledgement commit together. Native extraction, kill/reboot, biometric/key invalidation and recovery claims require actual device evidence.

Offline access requires a prepared assignment and verified server-signed grant bound to user, device, survey, assignment and policy. Server issuance time plus elapsed time that includes sleep constrain expiry; reboot uncertainty, rollback or non-finite clock observations deny access without deleting work. Capture/signing rechecks the grant. Offline screens filter expired assignments and periodically lock active work; backgrounding obscures the React view and locks after a 30-second development grace. Android also sets the secure-window flag. iOS app-switcher timing is explicitly a native privacy acceptance test, not proven by the JavaScript check. Offline revocation cannot be instantaneous; current authority is checked again at synchronization.

## HTTP interface

All routes below start with `/api/v1/field`, require bearer authentication and return the standard success/error envelope with a correlation UUID and `Cache-Control: no-store`. Integers representing versions, sequence numbers and lengths use decimal strings. UUIDs are opaque identifiers, not authorization.

| Method and route | Contract |
| --- | --- |
| `GET /assignments?after=<UUID>` | Current authorized active assignments, at most 200; `nextSurveyId` continues the ordered page. A final empty page is possible. Mobile retains its previous cache until a complete refresh succeeds. |
| `POST /devices/challenge` | Exact base64 32-byte public key; user-bound, expiring challenge; bounded outstanding challenges |
| `POST /devices/enroll` | Challenge UUID, same public key and actual 64-byte Ed25519 challenge signature; immutable device/evidence identity |
| `POST /surveys/{id}/grant` | Device UUID and assignment-version string; server-signed EdDSA token and public key obtained over authenticated transport |
| `POST /uploads` | Survey/device/assignment and closed attachment descriptor; returns stable upload UUID, state and completed length |
| `PUT /uploads/{id}/chunks/{offset}` | Raw chunk ≤256 KiB and `X-Content-SHA256`; exact replay permitted, gaps or differing bytes denied |
| `POST /uploads/{id}/complete` | Reads/decrypts exact chunk versions, checks length/digest/type and scans actual bytes; commits only a verified private final version |
| `POST /submissions` | Exact manifest UTF-8 string plus base64 Ed25519 signature; body ≤2 MiB, manifest ≤1 MiB |
| `GET /operations/{id}` | Retained scoped receipt; unknown/other-principal IDs return null without revealing existence; withdrawn current authority denies a known owned receipt |
| `POST /surveys/{id}/changes` | Device/assignment and optional opaque cursor; at most 100 changes, `hasMore`, next cursor, snapshot flag and separate submitted/accepted pointers |

Other bodies retain the 16 KiB foundation bound. Only exact chunk/submission routes receive increased limits. No raw object locator, signing seed, device clock/boot observation, document bytes or private manifest preimage is returned by these responses. OpenAPI and its generated TypeScript declarations are checked in; the generator is isolated because its TypeScript 5 peer requirement differs from the app's TypeScript 6.

## Exact evidence and synchronization

The manifest schema is `SL-DLRBVP_SURVEY_V1`; signatures cover `SL-DLRBVP:SURVEY:v1\n` followed by the **exact preserved UTF-8 manifest bytes**. Duplicate JSON members and unknown fields are rejected. The manifest binds operation/user/device/key version, survey/assignment/policy, base version, grant UUIDs, capture interval, raw source coordinates and reference frame, actual reported accuracy, explicit derived ring closure, attachment digests/types/lengths, notes, landmarks and neighboring parcels. Local paths never leave the device.

There are at most 1,000 points and 20 attachments, each ≤10 MiB. JPEG/PNG inputs are decoded/verified with a 24-million-pixel limit; PDF input receives envelope checks plus scanning, not a claim of complete PDF structural safety. Smartphone WGS84 points and manual instrument transcription retain their source and method. Indicative display measurements confer no cadastral approval. A local boundary renders without internet; licensed offline basemap acquisition is not enabled without a provider decision.

S3 object keys are opaque; exact object version IDs, plaintext hashes and AES-GCM envelope authentication are checked on readback. ClamAV uses INSTREAM and records the actual engine/signature version. Client verification flags are never trusted. Generated closed-schema server JSON has an explicit internal validation policy; uploaded opaque files always use byte/type/scanner checks. Anonymous bucket and object access are denied. There is no external object deletion operation.

External I/O and cryptography occur before database locks. The server HMAC context binds the specific action and exact observed payload digest to its database transaction. Commit then rechecks fresh MFA, active canonical principal/grants, device/key, current assignment/policy, evidence holds and snapshot state under sorted principal → parcel → case → survey locks. Final accepted-boundary work retains Phase 8's separate cadastral mutex and professional approval protocol.

Upload identity and chunk bytes are immutable. An expired seven-day lease can resume only with fresh current authority and matching original content/assignment. The renewal appends an audit entry referencing enrollment evidence; it does not bypass scanning or holds. Storage writes can succeed before a database failure: such objects remain retained for reconciliation.

Submission, sealed point/document collections, signature evidence, operation, receipt, audit and ordered change commit atomically. `ACCEPTED` in a sync receipt means **received for professional review**. It does not set `accepted_version_id`, replace accepted geometry, register ownership or confirm Fabric. A differing base or review state yields an immutable `CONFLICT` with base/submitted/server evidence. Human review can issue a new survey using the existing independently authorized `ASSIGN_SURVEY` command; no silent transplant or last-write-wins merge occurs.

Retries reuse exact operation/signature/manifest bytes. Receipt lookup recovers a lost response before attachments are retransmitted. A temporary HTTP quarantine/error remains retryable; only a committed conflict receipt establishes a material conflict state. Cursor pages bind user/device/assignment/policy and expiry. Cursor and receipt updates commit locally together, fence late workers and never overwrite drafts or remove pending work when a snapshot is requested.
