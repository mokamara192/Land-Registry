# Phase 9 development runbook

2026-09-28. Synthetic data only. Preserve every `.runtime` directory, database, object version, signing/encryption key, realm/client ID and Fabric ledger. Read the [contract](mobile-api-and-security.md), [dictionary](data-dictionary.md) and [validation gates](traceability-and-handoff.md) first.

## Dependencies and services

The existing environment uses Python 3.14.7, PostgreSQL 18.6/PostGIS 3.6.4 and Keycloak 26.7.4. Install the original backend lock first on a new machine, then the Phase 9 additions. The additional lock records the tested Windows x64 CPython 3.14 wheel hashes; a different OS/ABI needs a reviewed lock, not removal of hash verification.

```powershell
.\apps\api\.venv\Scripts\python.exe -m pip install --require-hashes -r apps/api/requirements-phase9.lock
.\apps\api\.venv\Scripts\python.exe -m pip check
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py up
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py migrate
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py up
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py configure
.\apps\api\.venv\Scripts\python.exe infrastructure/development/evidence/dev.py up
.\apps\api\.venv\Scripts\python.exe infrastructure/development/evidence/dev.py verify
.\apps\api\.venv\Scripts\python.exe infrastructure/development/evidence/dev.py api-env
```

Database `up` provisions the internal NOLOGIN field owner while preserving existing state. `migrate` applies reviewed forward revisions through `0016_field_renewal_audit`; startup never migrates. It creates no institutional policy, real person, survey assignment or grant in the normal development database. Test harnesses seed clearly synthetic fixtures in separate retained databases.

Identity `configure` reconciles only the known old/new exact mobile callback set while retaining the existing realm, users, clients, MFA and introspection. Unexpected callback drift fails for review. Evidence `up` creates random protected credentials only for an empty environment, then starts authenticated SeaweedFS 4.47 and ClamAV 1.5.3 using digest-pinned images. Ports bind only to loopback: S3 **58333**, scanner **53310**. The bucket must have versioning enabled. ClamAV's first startup/signature update may take time; verification fails closed until it is ready.

For an existing early Phase 9 environment with the four-slot storage configuration, run evidence `upgrade-capacity` before `up`. It accepts only the recorded exact 4→16 volume-slot change, keeps the original volumes and keys, and writes a private review record. Do not edit fingerprints to adopt unrelated configuration drift.

## API and synthetic workflow

The protected evidence `.runtime/api.env` copies the existing Phase 6 live-introspection environment and adds only the evidence credential-file path. It does not print secrets or replace earlier environments.

```powershell
Set-Location apps/api
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --env-file ../../infrastructure/development/evidence/.runtime/api.env --no-access-log --no-proxy-headers
```

From `apps/api`, run `.\.venv\Scripts\python.exe -m scripts.smoke --field` for temporary real HTTP readiness/authentication checks on port 58005. Readiness requires the current migration head and restricted runtime role. `/docs` is development-only. Anonymous field routes return 401; a configured evidence adapter and current MFA/registry authority are required for field operations. Provider failures return a generic retryable response without locators or credentials.

For a reproducible complete backend workflow, run from the repository root:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py test-field
```

This creates two synthetic IAM users and a retained test database, uses actual PKCE/MFA/introspection, starts a temporary API on **58009**, enrolls an actual Ed25519 key, obtains a signed grant, uploads/scans encrypted evidence, submits and replays exact bytes, preserves a conflicting candidate, fetches changes and checks current grant withdrawal. Case/profile bootstrap is explicitly synthetic. It does not claim native app execution or legal accuracy. Private reports and synthetic user credentials stay in identity `.runtime`; the temporary API always stops. OTP anti-reuse may require a new 30-second interval.

For an assigned survey that stays available to the native app, run `identity/dev.py prepare-field-demo` with the same Python interpreter and full path as above. It prepares a **separate retained synthetic database**, enrolls two synthetic MFA users and prints only the paths to its protected environment/user files plus the survey ID. It does not start an API or modify the normal database. Start the API on port 8000 using the returned environment path; the private `surveyor` record contains the test login and TOTP seed for local custodian use. Do not paste credentials into source, logs or screenshots. The API's unchanged development context gate applies. Each preparation creates a new retained fixture; it never resets an existing device/demo.

## Mobile development

From `apps/mobile`, use Node 24 and the pinned lockfile:

```powershell
npm ci --ignore-scripts
npm run typecheck
npm test
npm run prebuild:android
npm run android
```

The app is shared between Android and iOS: Expo 57.0.25, React Native 0.86.3, React 19.2.3, MapLibre 11.4.0 and TypeScript 6.0.3. Expo modules are SDK-pinned. Generated native directories and build products are ignored. `--no-clean` preserves an existing generated native project. Expo Go/web cannot validate SQLCipher or the local native module.

The exact verified package revisions/archive hashes are recorded in [android-toolchain.json](android-toolchain.json). The optional Windows installer creates a project-local JDK 17 and Android SDK, checks official archive SHA-256 values and keeps global environment settings unchanged. Review the [Android SDK terms](https://developer.android.com/studio/terms) before explicitly accepting:

```powershell
powershell -NoProfile -File infrastructure/development/mobile/install-android.ps1 -AcceptSdkLicenses
powershell -NoProfile -File infrastructure/development/mobile/build-android.ps1
```

Run those two commands from the repository root after prebuild. Downloads/JDK/logs live in ignored `infrastructure/development/mobile/.runtime`; the SDK uses the shorter ignored root `.runtime/sdk` to avoid Windows path-length limits. Interrupted downloads resume and checksum mismatch fails closed. The build script selects the recorded toolchain only for its child process and requests an arm64 development APK. A separate x86_64 build is needed for an x86_64 emulator. A debug APK and a Metro/Hermes export are not release signing, device custody or field acceptance.

For Android USB devices/emulators with host services, configure `adb reverse tcp:8000 tcp:8000`, `adb reverse tcp:8080 tcp:8080` and the Metro port when needed. `npm start` serves the development bundle on localhost. The app allows development HTTP only on loopback. Physical devices without port reversal require trusted reachable HTTPS API/issuer endpoints. Public Expo configuration must never contain secrets.

On **macOS with Xcode**, use the same app/lockfile and run `npm run prebuild:ios` then `npm run ios`. The simulator's localhost refers to that Mac; a physical iPhone needs reachable trusted HTTPS endpoints. iOS compilation, provisioning and device acceptance cannot be established from this Windows workspace. See [mobile README](../../apps/mobile/README.md).

Sign in online, refresh assigned surveys and open one to prepare its offline grant. Capture GPS/instrument observations, close/reopen the ring, save photos/plans and notes, then review/sign/queue. Edits preserve previous draft revisions. Synchronization uploads exact evidence and shows separate received/conflict/authorization/retry states. “Received” means professional review remains necessary. Background task scheduling is not required for data durability; foreground resume is the implemented reliable path.

## Checks and contracts

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py test -q --tb=short
.\apps\api\.venv\Scripts\python.exe -m ruff check --config apps/api/pyproject.toml apps/api infrastructure/development
.\apps\api\.venv\Scripts\python.exe infrastructure/development/evidence/dev.py verify-preservation
```

From `apps/mobile`, `expo export --platform all --output-dir dist --max-workers 2` through the local Expo executable builds both JavaScript/Hermes bundles. It does not compile Swift/Kotlin or run a device. Run `npm test` and `npm run typecheck` after application changes.

To regenerate the checked-in contract, set `PYTHONPATH=apps/api` at the root and run `python apps/api/scripts/export_field_contract.py` using the API interpreter. Then from `apps/mobile/tools/contracts`, run `npm ci --ignore-scripts` and `node_modules/.bin/openapi-typescript ../../../../packages/contracts/field.openapi.json -o ../../src/generated/field-api.d.ts` (use `.cmd` on Windows). The isolated generator uses TypeScript 5.9.3 to satisfy its own peer constraint without changing Expo's TypeScript 6 application. Review the resulting diff and typecheck the app.

## Preserving stop and recovery

Stop mobile/API sessions before restarting their dependencies. Stop Keycloak before the shared database:

```powershell
.\apps\api\.venv\Scripts\python.exe infrastructure/development/evidence/dev.py stop
.\apps\api\.venv\Scripts\python.exe infrastructure/development/identity/dev.py stop
.\apps\api\.venv\Scripts\python.exe infrastructure/development/database/dev.py stop
```

For database preservation, stop identity, run database `verify-preservation`, resume identity with `up`, then run identity `verify-preservation`. Run this without concurrent tests. Evidence `verify-preservation` independently checks anonymous denial, a real clean scan, harmless EICAR quarantine and exact encrypted-version/key preservation across stop/resume.

Never clear app storage, invalidate OS keys, uninstall the app, drop a database, remove a volume, regenerate credentials or use `down -v` as troubleshooting. A device with missing keys retains its files for an approved recovery process. An expired grant requires online reauthorization; upload lease expiry can resume exact chunks after current checks. Reassignment retains old drafts and blocks old scope; a reviewer decides the next survey. Invalid/quarantined evidence needs review, not a forged verified flag. Unreferenced external objects remain retained. Coordinated backup restore and total device/key-loss recovery remain release gates.
