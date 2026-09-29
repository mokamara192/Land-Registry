# Phase 9 validation and handoff

Recorded 2026-09-28. The shared Android/iOS surveyor implementation and synthetic backend integration are delivered. **Native build/device acceptance remains open; Phase 9 is not yet fully accepted for field use.** Phase 10 is not authorized. Historical Phase 4–8 results and institutional/legal/operational gates retain their original meaning.

## Requirement coverage

| Master Phase 9 requirement | Implementation | Evidence and limit |
| --- | --- | --- |
| Authentication | System browser/PKCE, exact callback, registry `/auth/me`, protected refresh, live introspection, current MFA/grants | Real Keycloak/HTTP workflow passes; native browser/key-store interactions need both-device acceptance |
| Assigned surveys | Scoped keyset pages, atomic local refresh, device preparation and signed offline grants | Real database and HTTP scope checks; reassignment denies old receipts while preserving prior intake |
| GPS | Permission-controlled foreground point capture, mock-location rejection, actual accuracy and time | Shared source and both bundles validated; actual sensors not exercised |
| Maps | Native MapLibre local boundary/point display and indicative measures | Both bundles resolve native adapter imports; native rendering and licensed basemap packs remain open |
| Boundary capture | Preserved raw CRS/axes/units, manual instrument transcription, explicit derived closure, editable draft revisions | Domain geometry/history checks and real immutable PostGIS intake pass; no legal CRS/accuracy approval |
| Photos | Camera capture, authenticated encrypted copies, bounded uploads, actual type and malware checks | Real JPEG/S3/ClamAV workflow passes; physical camera/private-cache behavior needs devices |
| Notes | Preserved observations, landmarks, neighbors; signed with exact candidate | Domain and real signature/tampering checks pass |
| Offline storage | SQLCipher, per-user protected keys, AES-GCM files, serialized transactions, grant/clock enforcement | Logic and native configuration checks pass; extraction, reboot, kill, biometric invalidation and endurance need devices |
| Synchronization | Exact-byte queue, chunk resume, lease renewal, current authority, durable receipts, bounded deltas, human conflicts | Real database/adversarial and live-provider workflows pass; native network interruption and prolonged offline trials remain open |

## Executed results

- Full backend suite: **149 passed** against retained migrated PostgreSQL/PostGIS databases; latest helper database `dlrbvp_test_6ae7640375604672`. The registration/field fixture suite uses an additional isolated retained database. This includes prior identity, parcel and registration regressions plus 14 field database tests and 2 field HTTP tests.
- Focused final field run: **16 passed**, helper database `dlrbvp_test_d393226fea4245f4`. Tests cover actual Ed25519, signature/manifest tampering, provider-observation forgery, revoked device, reassignment, capture outside grant, sealed intake/receipt history, encrypted chunk replay, expired-lease recovery, scanner quarantine, concurrent idempotency, bounded cursors, body limits and private error handling. Its S3/scanner test doubles are explicitly labeled.
- Live synthetic field workflow: **passed**, database `dlrbvp_test_792173c01a9546d2`. Real Keycloak PKCE/MFA/introspection, real HTTP, actual Ed25519 and signed offline grant, SeaweedFS exact encrypted object versions, real ClamAV scan, repeated chunks/submission, lost-ACK receipt lookup, non-disclosing other-principal lookup, preserved conflict/delta and current grant withdrawal. That run used head 0015; the isolated 0016 correction concerns the separately tested expired-lease audit reference.
- Mobile domain tests: **10 passed**. They cover scope/expiry/reboot/clock rollback, immutable signed bytes and draft history, interrupted transactions/restart, lost acknowledgement, revoked access, preserved conflicts, late-worker fencing, atomic cursor/receipt commits and retryable quarantine. These are transactional test doubles, not SQLCipher device tests.
- TypeScript and Expo's installed dependency compatibility check **passed** (React type definitions aligned to 19.2.4). Android and iOS Metro/Hermes exports **passed**, producing separate approximately 2.2 MB bundles; exact hashes are in [bundle-validation.json](bundle-validation.json). A bundle is not a native binary or a device run.
- Android native generation passed with SQLCipher enabled, backups disabled, loopback-only development HTTP and local module discovery. Both Android/iOS native-module discovery and iOS privacy-manifest parsing passed. Native compilation status is tracked below.
- Real evidence verification and stop/resume preservation **passed**: anonymous bucket/object denial, encrypted exact-version readback, real clean-image scan, harmless EICAR quarantine, unchanged credentials/keys and retained object version.
- Native demo preparation **passed** with retained database `dlrbvp_test_dfcb12700cb5442e`, an active synthetic survey assignment and protected user/environment files. No demo API is left running, and the normal database receives no fabricated policies or grants.
- The normal preserved development database migrated through **0016**. Phase 9 API HTTP smoke/readiness, anonymous route protection and development OpenAPI **passed** with the restricted runtime role and live-introspection environment.
- Database and identity stop/resume preservation **passed** after the Phase 9 upgrade: unchanged database identity/context keys/credential files and unchanged realm/client IDs, signing keys and user count.
- Backend lint and Python dependency consistency **passed**. The existing FastAPI/Starlette test client emits one upstream `httpx` deprecation warning; tests still pass. No dependency was changed solely to suppress it.

The initial renewal test found a null audit-evidence reference; the transaction rolled back. Revision 0016 fixes forward without editing applied 0015. The first real S3 write exposed insufficient logical volume capacity; the reviewed 4→16 adjustment preserved storage/credentials. The initial Android compilation reached native Gradle configuration but lacked an SDK. Toolchain installation/build progress must not be described as a successful APK before the command actually succeeds.

## Open release gates

| Gate | Required evidence |
| --- | --- |
| P9-R01 Android native build | Compile the generated project with the pinned modules/JDK/SDK, record APK hash and native dependency matrix; retain build log |
| P9-R02 iOS native build | macOS/Xcode build from the same lockfile, pod resolution, Swift clock adapter and privacy manifest validation; record artifact and toolchain |
| P9-R03 Native privacy and durability | On Android and iPhone: SQLCipher/file extraction check, per-user isolation, background/app-switcher redaction, biometric invalidation, no backup leakage, force-stop/kill/reboot, interrupted save/upload and missing-key recovery behavior |
| P9-R04 Offline field endurance | Actual approved device fleet, prolonged offline capture including the proposed 72-hour scenario, storage/battery pressure, clock/reboot uncertainty, resumed network and grant expiry. Duration is a proposed acceptance target, not authorization to extend an expired grant. |
| P9-R05 Survey and maps | Authority-validated CRS/accuracy/instrument/legal evidence rules; licensed basemap/offline-pack provider and limits. **LEGAL VALIDATION REQUIRED** where legal authority/admissibility applies. |
| P9-R06 Institutional identity/device custody | Approved enrollment/revocation/key recovery, identity evidence, offline duration, verified app links, signing-key rotation and institutional custodians. Development software keys are not hardware attestation. |
| P9-R07 Production evidence and recovery | Approved storage/scanner/signing provider, malware incident handling, key custody, immutable retention, rate/capacity/DoS limits, orphan reconciliation and coordinated database/object/key restore |
| P9-R08 Independent review and downstream integration | Human review UI, actual survey acceptance in the approved common frame, complete legal evidence and previously open DBI/registration gates; Fabric/certificate/notification consumers remain separately authorized work |

## Device acceptance procedure

For **each** target, record OS/device model, build hash, actual native dependency versions and timestamp. Use synthetic assignments only. Sign in with MFA, open an assigned survey, confirm SQLCipher is active, capture GPS and instrument points without conflating frames, save photo/plan/notes, close/reopen/edit the boundary, and sign a queued candidate. Inspect app storage to confirm no plaintext database/photo or copied secret; do not publish private artifacts.

Lose network before save, during chunk upload, after server commit and before local receipt commit. Force-stop and reopen with local authentication. Verify the exact operation/signature/manifest bytes survive, offsets resume, a lost acknowledgement does not duplicate a version, local cursor/receipt commits are atomic, and edited drafts remain preserved. Test user switching, denied sensors, revoked registry grant/device, reassignment, expired grant, wall-clock rollback, reboot and missing/invalidated key. Work must remain retained while unauthorized access fails closed.

Check the app switcher/background capture before and after the grace period, screen lock, Android secure-window behavior and iOS data-protection/backup exclusion. A React state change alone is insufficient proof. Test low disk and process death during encrypted file staging; no queue entry may claim evidence whose durable bytes are absent. Verify photo temporary-copy cleanup only after successful encrypted persistence.

Connect again, obtain current authority and synchronize. Confirm received-for-review status is separate from professional acceptance; a material conflict retains both candidates and requires an authorized human decision. Record findings and repair failures before closing the corresponding gate.

## Next-phase boundary

Phase 10 requires explicit user authorization. Its citizen screens may share this React Native shell, but must use separate permission-aware workflows and preserve per-principal vault isolation. Do not expose survey manifests, private object locators or sensitive field data through public/citizen projections. Reuse exact OpenAPI types, current identity checks and immutable history; do not broaden database grants or promote synthetic profiles into legal policy.
