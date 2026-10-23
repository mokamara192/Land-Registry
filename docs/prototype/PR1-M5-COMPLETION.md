# PR1-M5 completion report — Surveyor Offline Field Workflow

**Status: PR1-M5 COMPLETE.**

| Dimension | Status |
|---|---|
| Implementation status | **COMPLETE** |
| Android native field validation | **PENDING** — `ANDROID NATIVE FIELD VALIDATION PENDING` |
| iOS native validation | **PENDING** — `IOS DEVICE VALIDATION PENDING` |

The complete mobile field experience has **not** been validated on a physical device or
emulator on either platform.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** M5 observations, evidence and
> geometry are synthetic. A survey `SUBMITTED_FOR_REVIEW` is not an approved survey,
> registered parcel, ownership interest, certificate or ledger transaction.
> **SURVEYING AUTHORITY VALIDATION REQUIRED** for every field-quality threshold and
> evidentiary process. **LEGAL / ADMINISTRATIVE VALIDATION REQUIRED** before any
> real-world workflow.

## Baseline commit

The verified M5 baseline commit SHA is **`08bfa713a5339a89a7f6aa4280146e3e3e1b6279`**
(`feat: complete PR1 M5 surveyor offline field workflow`). This completion record is
committed immediately after the baseline because a Git commit cannot contain its own SHA.
It does not begin PR1-M6.

## Delivered workflow

Full design: [`PR1-M5-WORKFLOW.md`](PR1-M5-WORKFLOW.md).

- **Assigned-task download:** `GET /api/v1/surveys/assigned` returns only the verified
  `sub`'s `ASSIGNED`/`IN_PROGRESS` surveys as a minimised task projection. Every sync,
  photo, validation and submit call rechecks the same subject server-side.
- **Encrypted offline store:** OP-SQLite with SQLCipher (ADR-0004). The random database key
  lives only behind the Keychain/Keystore boundary; tokens are never stored in survey
  tables or outbox payloads.
- **Durable ordered outbox:** `SYNC_POINTS → UPLOAD_PHOTO → SUBMIT_SURVEY` with stable
  operation IDs, idempotency keys, explicit dependencies, bounded backoff for classified
  transient failures and `ATTENTION` on version conflicts (local data is never overwritten
  or discarded). The capture version is resolved when each job executes, not when queued.
- **Server authority:** strictly ordered immutable point append with `expectedVersion`
  concurrency; authoritative PostGIS validation; private `SURVEY_PHOTOS` evidence with
  magic-byte, size and SHA-256 checks, opaque keys, HEAD verification and compensating
  cleanup; idempotent replay of points, photos and submission. `SUBMITTED_FOR_REVIEW` is
  immutable in both the service and the database.
- **Mobile surveyor UI:** task list, explicit GNSS capture with prototype quality bands,
  neutral local boundary sketch with advisory checks only, file-URI photo evidence, notes and
  sync status. No business rule or overlap logic runs on the client.
- **Migrations:** additive `0006_m5_surveyor_workflow`, `0007_m5_capture_guard_fix` and
  `0008_m5_photo_idempotency`. Downgrade below M5 is refused so evidence and idempotency
  history are retained.

## Verification evidence

All API gates ran in one-off `docker compose run --rm --no-deps` containers built from the
current tree. An image/source parity check (`diff -rq` of `app`, `migrations`, `tests`,
`alembic.ini`, `pyproject.toml` against the host) found **zero differences over 75 Python
files**, so the results describe this tree, not a stale image.

| Area | Check | Result |
|---|---|---|
| API format | `ruff format --check .` | exit 0; **75 files already formatted** |
| API lint | `ruff check .` | exit 0; all checks passed |
| API regression suite | `python -m pytest -q` with live API, Keycloak, PostGIS and S3 | exit 0; **502 tests: 501 passed, 0 failed, 0 errors, 1 skipped** (the documented audience-mapper skip) |
| M5 live workflow | `tests/integration/test_m5_surveyor_workflow.py` | **4 passed** (vertical slice with zero side effects; immutability and idempotent submit; BOLA/IDOR/role controls; unauthenticated/malformed rejection) |
| M5 database integrity | `tests/db/test_m5_survey_constraints.py` | **3 passed** |
| Migrations | `tests/db/test_migrations.py` | **26 passed** (clean upgrade to `0008`, M3 round trip, downgrade refusal, deterministic offline SQL) |
| Live schema | `alembic heads` / `alembic current` | both `0008_m5_photo_idempotency (head)` |
| Regression context | M4 constraints 11, applications API 11, GIS API 66, GIS validation 40, constraints 42, S3 compatibility 35, authorisation matrix 59, authentication 65 (1 skip), token claims 64 | all passed |
| Health | `pnpm health` | exit 0; **34/34**; schema `0008`, real token verified, Fabric correctly skipped before M7 |
| Keycloak reconciliation | `keycloak-init` run twice | both exit 0, `changes applied: 0`, real tokens verified for all 7 synthetic users |
| Browser OIDC E2E | `web-auth-e2e.ps1` | exit 0; **48/48** |
| Web | typecheck, lint, production build | all exit 0 |
| Mobile static checks | TypeScript and ESLint | both exit 0 |
| Mobile unit tests | Jest | **74 passed in 9 suites** |
| Mobile bundles | Metro release bundle Android and iOS, `--reset-cache` | both exit 0; one known `ReactNativeFeatureFlags` exports-resolution warning only |
| Secret audit | `secret-audit.ps1` | exit 0; **30/30** |
| Git ignore audit | `git-ignore-audit.ps1` | exit 0; **37/37** |

## Not verified

- **Android native:** no Gradle build, emulator or device run. Blocker: no Android SDK in
  the environment (`ANDROID_HOME`/`ANDROID_SDK_ROOT` unset, no `%LOCALAPPDATA%\Android\Sdk`,
  `adb`/`sdkmanager`/`emulator` not found, `JAVA_HOME` unset). GNSS fixes, the location
  permission prompt, SQLCipher at rest across force-quit and outbox drain on reconnect have
  not run on hardware. **ANDROID NATIVE FIELD VALIDATION PENDING.**
- **iOS:** no macOS/Xcode host; nothing compiled or launched. **IOS DEVICE VALIDATION
  PENDING.**
- Metro bundles prove module resolution and transformation for both platforms, not that the
  native layer links, launches or behaves correctly.
- Metro success does not prove native linking, app launch, GPS behaviour, camera
  behaviour, SQLCipher native operation or physical field behaviour.
- No automated test proves an already-populated M4 database upgrading to M5. The live
  development database upgrade to `0008` succeeded and the existing migration tests are
  green.

## Carry-forward requirement — pre-pilot native Android validation

Before SL-DLRBVP PR1 is considered **field-demonstration ready**, at least one native
Android validation must be performed, preferably on a **physical Android device** rather
than only an emulator, covering:

1. Native Gradle build
2. APK installation
3. Application launch
4. Keycloak login
5. SQLCipher initialisation
6. Assignment download
7. Offline assignment access
8. GNSS permission
9. Real GNSS capture
10. Accuracy metadata
11. Camera permission
12. Real photo capture
13. Durable photo persistence across restart
14. Notes persistence
15. Application/process restart
16. Offline outbox persistence
17. Connectivity restoration
18. Synchronisation
19. PostGIS validation
20. Submission to `SUBMITTED_FOR_REVIEW`

This is a pending platform-validation activity. It does not reopen M5 implementation.
Camera items 11–12 additionally require an approved, two-platform-validated camera
dependency (see the deferral below). The iOS equivalent remains governed by the ADR-0011
smoke test in `apps/mobile/docs/PLATFORM-VALIDATION.md`.

## Known limitations and deferred work

- Live in-app camera capture is deferred: VisionCamera 5 pulls the Nitro native stack, which
  could not be validated on both platforms and broke the Metro bundle. The photo surface
  takes a durable local file URI and the server verifies the bytes. Recorded in the ADR
  index under recorded limitations.
- Field-quality thresholds are prototype configuration, not asserted surveying standards.
- No offline basemap tiles are bundled or claimed; the boundary view is a neutral sketch.
- M5 does not implement officer approval/rejection or registration (M6), Fabric anchoring
  (M7), certificates (M8) or transfers (M9).
- The prototype web session store remains process-local (unchanged).

## Findings resolved during validation

- Two stale legacy tests still asserted pre-M5 behaviour: `SUBMITTED` without
  `SUBMITTED_FOR_REVIEW` timestamps, and the M4 head revision. Both now assert the M5
  contract (`SUBMITTED_FOR_REVIEW`, head `0008_m5_photo_idempotency`).
- The `0008` downgrade refusal message lacked the word the migration-policy test requires;
  it now states that M5 intentionally refuses downgrade to retain evidence idempotency
  history. Downgrade is still refused.
- A queued submit could carry a stale capture version; the sync engine now resolves it at
  execution time. Photo upload gained server-side idempotency (`0008`) so a retried upload
  replays the original response without another object write or version increment.
- `git-ignore-audit.ps1` threw a null-method error when `git add --dry-run` produced no
  output for an already-tracked `.env.example`. The check itself was correct; the detail
  rendering now handles empty output.
- Verification tooling: `docker exec` and background terminal launches were unreliable on
  this host. Gates were rerun in one-off containers and detached processes writing exit
  codes to files, with a single-instance guard after a delayed duplicate launch was found
  and both copies stopped. Those contaminated results were discarded and the gates rerun.

PR1-M5 implementation is complete; Android and iOS native validation remain pending. Stop
here; do not begin PR1-M6 automatically.
