# PR1-M10 completion report — final testing, security hardening, demo readiness, release preparation

**Status: PR1-M10 — COMPLETE.** Approved for closure 2026-10-25. Release candidate
**PR1-RC1**.

**SL-DLRBVP Prototype Release 1 — COMPLETE / DEMO READY** —
**LOCAL SYNTHETIC-DATA DEMO READY — NOT PRODUCTION READY.**

> **Hard deployment boundary.** 7 of 9 local `.env` secrets still equal the public
> `.env.example` placeholders (approved for this local baseline). Before the stack is
> shared, reachable from another machine, on a wider LAN/WAN, public, or promoted toward
> pilot/production, every placeholder or default secret must be replaced with a strong
> unique secret and the affected services re-provisioned and re-validated. PR1-RC1 is not
> network-deployment-ready while they remain. `FABRIC_COUCHDB_PASSWORD` and
> `FABRIC_ADAPTER_TOKEN` are not placeholders. See [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md) §0.

| Dimension | Status |
|---|---|
| Release gates | See [PR1-M10-RELEASE-CHECKLIST.md](PR1-M10-RELEASE-CHECKLIST.md); every gate PASS, BLOCKED (environment) or DEFERRED with a recorded limitation; none FAIL. Limitations new in M10 need approval with this milestone |
| New ADR | None: M10 changes no architectural decision |
| Android native field validation | **PENDING** — `ANDROID NATIVE FIELD VALIDATION PENDING` (no SDK or device); Android release build not validated |
| iOS native validation | **PENDING** — `IOS DEVICE VALIDATION PENDING` (no macOS) |
| Accessibility | Automated checks only (54/54). **SCREEN-READER VALIDATION NOT PERFORMED**; manual keyboard-only review not performed; no WCAG compliance claim |
| Legal effect of anything PR1 does | **LEGAL VALIDATION REQUIRED** |
| Production readiness | **Not claimed.** See [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md) §1 |

> **PROTOTYPE.** PR1 runs on synthetic data. Certificates carry **"PROTOTYPE — NOT A
> LEGALLY BINDING LAND TITLE"** and **"SL-DLRBVP Prototype Registry Authority"**. Technical
> completion is not legal approval, institutional endorsement or production authorisation.

## Baseline commit

M10 baseline: **`a8d25db0c5661858b4d73b14bf8564eea1f7764d`** ("PR1 M10").

Recorded at PR2-M1 start (2026-10-26) under the approved PR2-M0 decision D-08. The planned
closure commit `chore: complete PR1 M10 release validation` was never created: the M10 code,
tests and release documents were committed directly as `a8d25db`, and the post-release web
redesign, Keycloak login theme and documentation followed as `c6cfc052434628987529ca34719a8f29ecd83b00`
("Final Prototype 1"). `c6cfc05` is the frozen **PR1 final baseline**. It passed a
targeted regression recorded in `PR2-M0-COMPLETION.md` §3b. No history was rewritten.

## 1. Starting point

| Item | Value |
|---|---|
| M9 baseline / record (HEAD before M10) | `9d36830dbecbf10e9edbc6350ed4cf55c1809b72` / `d798bf411fb0711c3a951babcb457845b71fafe3`, `main`, tree clean |
| Migration head | `0012_m9_ownership_transfers` (unchanged by M10) |
| Chaincode / adapter | `landregistry` 1.2.0 sequence 3 (unchanged) / adapter 0.3.0 → **0.3.1** (dependency patch only) |

## 2. Delivered

No new business feature. Release artefacts: [PR1-M10-RELEASE-CHECKLIST.md](PR1-M10-RELEASE-CHECKLIST.md),
[PR1-LIMITATIONS.md](PR1-LIMITATIONS.md), [PR1-RC1-MANIFEST.md](PR1-RC1-MANIFEST.md) and
this report.

- **Security hardening.** API `SecurityHeadersMiddleware` (`app/core/middleware.py`):
  nosniff, `DENY` framing, `no-referrer`, a deny-all CSP (a docs-only CSP for `/docs` and
  `/redoc`), `Cache-Control: no-store` on authenticated responses unless a route sets its
  own, HSTS only on HTTPS. Web CSP and headers in `apps/web/next.config.ts`
  (`frame-ancestors 'none'`, `form-action 'self'`, no `unsafe-eval` in production).
  Base images pinned by digest. `FABRIC_COUCHDB_PASSWORD` rotated. Dependency patches:
  `next` 16.4.1, `zod` 4.6.6, `@grpc/grpc-js` 1.14.6 (adapter 0.3.1), `python-multipart`
  0.0.31.
- **Defect fix.** WeasyPrint renders are serialised by a process-wide lock in
  `app/services/certificate_render.py` (concurrent renders crashed the interpreter, §4).
- **Operations tooling.** `app/ops/integrity_check.py` (30 read-only SQL invariants),
  `app/ops/ledger_scan.py` (re-verifies every registration, certificate and transfer
  anchor against Fabric, without writing audit rows), `infrastructure/scripts/db_backup.py`
  (backup with SHA-256 manifest, restore into a separate database, compare, drop; refuses
  the live database and paths inside the repository), `web_release_checks.py` (headers and
  automated accessibility checks through a real OIDC login), `release_verify.py`
  (one-command, non-destructive release verification), `health_check.py --fabric`
  (security-header and Fabric/worker sections). `fabric_network.py` resolves containers
  through Compose instead of fixed names.
- **Release tests.** `tests/test_m10_security_headers.py`;
  `tests/integration/test_m10_release_vertical.py` (36-step master demo over HTTP, failure
  demonstrations, demo dataset, concurrency and latency smoke);
  `tests/integration/test_m10_fabric_scenarios.py` and scenario `fabric_scenarios.py m10`
  (public verification `UNAVAILABLE` while the ledger is stopped);
  `TestConcurrentCertificateRendering`.
- **Web accessibility.** `role="alert"` on error notices (sign-in, status, officer, admin),
  `role="note"` on the survey notice; footer names the release candidate and the
  prototype disclaimer.
- **Documentation.** README, PR1-SCOPE, ARCHITECTURE, DATABASE, API, BLOCKCHAIN, SECURITY,
  SETUP (§5d clean install and release verification), DEMO-GUIDE (rewritten: master demo,
  failure demos, accounts, reset, troubleshooting), PLATFORM-VALIDATION.

## 3. Verification evidence

All on this machine, 2026-10-25, against the live development stack (synthetic data).
Evidence files are in the results directory outside Git.

### 3.1 Build and static gates

| Gate | Evidence | Result |
|---|---|---|
| Images | `docker compose --profile core build api web`; `--profile fabric build fabric-gateway` | exit 0 / 0 |
| Adapter unit tests (0.3.1 image build) | `adapter-test.log` | **14/14**, 0 failed |
| `ruff format --check .` / `ruff check .` | API container, current tree | exit 0 / 0 |
| Web typecheck / lint / build (next 16.4.1) | `pnpm --filter @sl-dlrbvp/web …` | exit 0 / 0 / 0 |
| Mobile typecheck / lint / Jest | `pnpm --filter @sl-dlrbvp/mobile …` | exit 0 / 0 / 0 |
| Android / iOS Metro release bundles | `react-native bundle --dev false` | exit 0 / 0 (1,544,455 B / 1,538,240 B) |
| `packages/validation` tests (zod 4.6.6) | `pnpm --filter … test` | exit 0 |
| Dependency audits after patching | gateway and chaincode `npm audit`; `pnpm audit --prod`; `pip-audit` | gateway 0, chaincode 0; pnpm prod: `@babel/core` low only; Python: none after `python-multipart` 0.0.31 |

### 3.2 Database

| Gate | Evidence | Result |
|---|---|---|
| Fresh migration base → head (scratch DB) | `m10fresh.out` | exit 0, 25.5 s; head `0012_m9_ownership_transfers`; 34 tables, 144 indexes (7 GiST), 375 constraints, 58 triggers; every geometry SRID 4326 |
| Upgrade 0011 (seeded) → head | same | exit 0; row counts identical |
| Seed idempotency / downgrade | same | second seed inserts 0 rows; downgrade refused (exit 1) |
| Backup | `db_backup.py backup --quiesce` | `sl_dlrbvp-pr1-rc1-20261025T180717Z.dump`, 1,014,918 B, SHA-256 `ed0a9dd054e0e38b17551eb983afb0411a0bff9b7e671444cccc81a1e62f885c` |
| Safety refusals | restore onto `sl_dlrbvp`; backup inside the repo | both refused, exit 1 |
| Restore into `sl_dlrbvp_restore_rc1` (and again with `--replace`) | `db_backup.py restore` | 25 tables identical in row count and content fingerprint (e.g. parcels 252, certificates 31, transfers 11, audit_events 2,589); 15.2 s |
| Checks on the restored copy | integrity / ledger scan / API readiness and public verification | 30/30; 0 failing (65 registrations, 31 certificates, 11 transfers); `ready`, six checks `up`; `SLP-2026-JRQ3-AW98` `VALID`/`MATCH` |

### 3.3 Test suites

| Gate | Evidence | Result |
|---|---|---|
| API suite without integration | `m10d-unit.xml` | **430/430**, 0 failures, 0 errors, 0 skipped, 859 s |
| Full integration suite (live API, Keycloak, Fabric, S3) | `m10d-it.xml` | 449 collected: **430 passed**, 0 failed, 0 errors, 19 skipped (18 phase-driven scenario tests run below; 1 documented audience case) |
| M10 release module | `test_m10_release_vertical.py` | 7/7 (standalone and inside the full run) |
| Fabric scenarios (real ledger stopped/started) | `fabric_scenarios.py all`, `m8`, `m9`, `m10` | `outage`, `restart`, `certificate-outage`, `certificate-restart`, `transfer-outage`, `transfer-restart`, `public-unavailable`: all **PASSED** |
| Browser OIDC E2E | `web-auth-e2e.ps1` | **48/48** |
| Officer portal E2E | `web-officer-e2e.ps1` | **103/103** |
| Web release checks | `web_release_checks.py all` | **54/54** (headers + automated a11y). SCREEN-READER VALIDATION NOT PERFORMED |
| Keycloak reconcile ×2 | `keycloak-init` | exit 0 / 0; `changes applied: 0` both |

### 3.4 Master demo (36 steps, one HTTP run)

Parcel `SL-WAU-000227` (application `APP-2026-900333`), 16.2 s end to end: citizen
application with synthetic evidence → officer review and surveyor assignment → offline
capture, photo, replayed acknowledgement, submission → PostGIS `CLEAR`, 487.25 m² in
EPSG:32628 → acceptance and approval → parcel and ownership → registration anchored
(block 321) and `MATCH` → certificate `SLP-2026-Q6AC-0FK4` issued and anchored → public
`VALID` with the owner masked; genuine PDF `MATCH`, tampered `MISMATCH` → transfer
`TRF-2026-A73Z-GZ7C` requested and approved; history closed/opened → transfer anchored
(block 323) and `MATCH` → old certificate `SUPERSEDED` (not `INVALID`) → replacement
`SLP-2026-1AC5-DNJ7` issued, anchored, `VALID`; the old one names it → ownership history
`INTEREST_OPENED, INTEREST_CLOSED, INTEREST_OPENED`.

Demo dataset (synthetic, in the development database): application awaiting a survey
`APP-2026-900335`; open surveyor task `APP-2026-900336`; VALID certificate
`SLP-2026-JRQ3-AW98`; REVOKED `SLP-2026-D876-7228`; SUPERSEDED `SLP-2026-Q6AC-0FK4` →
VALID `SLP-2026-1AC5-DNJ7`; tampered PDF fixture in the results directory; overlap case
`APP-2026-900334` (accept refused `parcel_conflict`, approval refused `survey_not_accepted`).

Performance smoke (prototype scale, one machine; not a capacity claim), median / max ms:
login 106 / 126; citizen application list 33 / 65; parcel lookup 24 / 61; officer review
queue 20 / 43; public verification 181 / 227; blockchain verification 152 / 440; transfer
list 25 / 41.

### 3.5 Operations, persistence and security

| Gate | Evidence | Result |
|---|---|---|
| Stack health | `health_check.py --fabric` | **48/48** at every checkpoint except the first final verification (42/48, finding F10) |
| Integrity | `app.ops.integrity_check` | **30/30** at every checkpoint (final: 65 registered parcels, 70 current / 12 closed interests, 31 certificates, 11 transfers, 228 ledger attempts, 2,589 audit events) |
| Ledger consistency | `app.ops.ledger_scan` | 0 failing at every checkpoint; final registrations 65, certificates 13 MATCH + 7 REVOKED + 11 SUPERSEDED (PDF bytes re-read from S3), transfers 11 |
| Persistence | `m10ps2.log`: restart orderer, peers, chaincode, adapter, SeaweedFS, PostGIS, API, worker, web | heights 374/374 kept; 1.2.0 seq 3 kept; ledger scan identical before/after; health 48/48; integrity 30/30 |
| CouchDB credential rotation | `m10couch.log` | old 401 / new 200 on both; 7 state DBs each; value only in `.env` |
| Backup-branch logs | `origin/backup/github-main-20261023_234329` (4 files) | 9 secret patterns, 0 hits; no rotation required |
| Bootstrap idempotency (after F9 fix) | peers force-re-created, then `create-channel.sh` and `bootstrap` ×2 | exit 0 / 0 / 0; both peers "already joined"; nothing approved or committed; self-test passed; heights 374/374 and 1.2.0 seq 3 unchanged |
| Log review | 10 service containers | 0 JWTs, bearer credentials, credential assignments, PEM keys, synthetic full names or `.env` secret values |
| Secret audit / git-ignore audit | `secret-audit.ps1` / `git-ignore-audit.ps1` | **52/52** (after F11) / **40/40** |
| History and working tree | `git log --all --name-only`; `git status` | only the 4 reviewed backup-branch logs match a sensitive pattern; working tree: 33 modified + 13 new source/test/doc files, nothing staged; HEAD `d798bf4` on `main` |

### 3.6 Final release verification (final tree, rebuilt API image)

`python infrastructure/scripts/release_verify.py --results <results>/m10-rv` — **11/11
PASS**: health 48/48, Fabric status (1.2.0 seq 3, both approvals), integrity 30/30, ledger
scan 0 failing, web checks, Keycloak reconcile ×2 (`changes applied: 0`), `ruff format
--check` (139 files) and `ruff check` exit 0, secret audit 52/52, git-ignore audit 40/40.
`pnpm health` 48/48; `alembic heads` = `alembic current` = `0012_m9_ownership_transfers`.
The first two runs failed honestly (run 1: health 42/48 because of F10; run 2: secret audit
48/52 because of F11) and were re-run only after each fix.

Not re-run after the last changes: the browser OIDC and officer portal E2E (48/48,
103/103) and the Fabric scenarios ran on the `m10c` deployment. The later changes touch no
web or API runtime code (`create-channel.sh`, `db_backup.py`, one test fixture, documents);
the API image was rebuilt from the final tree for the final gates.

## 4. Findings fixed in M10

| # | Finding | Severity | Resolution |
|---|---|---|---|
| F1 | Concurrent certificate renders crashed the API process: the unit suite exited **139** with "Fatal Python error: Segmentation fault" inside `weasyprint/svg`, called from `certificate_render.render_pdf` on a worker thread | High (process crash) | Process-wide render lock; regression test `TestConcurrentCertificateRendering`; suite 430/430 afterwards |
| F2 | `next` 16.4.0 had 2 critical (RCE) and 1 high (DoS) advisories; `zod` 4.6.5, `@grpc/grpc-js` 1.14.0 and `python-multipart` 0.0.20 (6 PYSEC) also had advisories | Critical / high | Patch-level upgrades only; web, mobile and adapter gates re-run; rebuilt API image reports `python-multipart 0.0.31` |
| F3 | Web error notices were not announced to assistive technology | Medium (a11y) | `role="alert"` / `role="note"`; automated checks 54/54 |
| F4 | `fabric_network.py` relied on fixed container names | Low | Resolves containers through `docker compose ps` |
| F5 | `FABRIC_COUCHDB_PASSWORD` rotation was an open M7–M9 limitation | Medium | Rotated; old credential refused (401), new accepted (200) on both CouchDBs; ledger kept |
| F6 | **My own M10 test defect:** the module-scoped `roles` fixture in `test_m10_release_vertical.py` requested the function-scoped `auth_header`, so the first live run reported 7 `ScopeMismatch` setup errors and the 36-step demo did not run | Test defect | Fixture now logs the synthetic users in from session-scoped fixtures; module 7/7, full integration suite 0 errors |
| F7 | **Unexplained environment incident:** during the first M10 unit rerun a PostgreSQL backend exited with code 2 at 17:00:15 UTC while a test was running `alembic upgrade head` on a scratch database; the server reinitialised and 150 database tests errored on setup ("the database system is in recovery mode") | Environment, root cause **not determined** | No data loss: integrity 30/30 and ledger scan 0 failures immediately afterwards; full unit rerun on the same stack **430/430**. Recorded, not explained |
| F8 | Harness: evidence directory missing, so the first passing vertical run wrote no evidence files; `next-version` step used a wrong path | Harness only | Directory created; next version read from the lockfile (`16.4.1`) |
| F9 | **Bootstrap not idempotent after peer re-creation:** the first `fabric_network.py bootstrap` re-run in the persistence test exited 1. Compose re-created both peers; `create-channel.sh` checked membership while the peer still refused connections, concluded "not joined", tried to join, and every retry failed with "ledger [landchannel] already exists". The ledger itself was unaffected (heights 374/374 kept; the second re-run passed) | Medium (operability) | `create-channel.sh` waits until each peer answers before deciding, and treats an existing channel ledger as joined. Regression re-run recorded in §3 |
| F10 | **`db_backup.py --quiesce` left the portal stopped:** restarting the writers with `docker compose start` also restarted their dependency, the one-shot `db-migrate` container. That container was stale (created from an API image older than migration 0012), so Alembic exited 255 ("Can't locate revision 0012_m9_ownership_transfers") and Compose did not start `web` again. The first final release verification then failed health (6 of 48: web down, stale `db-migrate`) | Medium (operability; the backup itself was correct) | Writers are now started with `up -d --no-deps --no-recreate`, so no dependency is re-run; a failing restart is reported. `db-migrate` re-created on the current image (exit 0, no-op) and the portal restarted. Fixed quiesce re-verified, final gates re-run (§3.6) |
| F11 | **My own harness file held credential values:** the secret audit in the second final verification failed 4 of 52 checks. `.m7-results/m10-backuplogs.ps1` (git-ignored, never committed) listed the shipped `.env.example` placeholder strings literally, and this machine's `.env` still uses those placeholders. A key-name-only comparison then showed **7 of the 9 `.env` secrets equal the public `.env.example` placeholders** (only `FABRIC_ADAPTER_TOKEN` and the rotated `FABRIC_COUCHDB_PASSWORD` differ) | Low for a local synthetic demo; must be fixed before sharing | The harness now reads the placeholders from `.env.example` at run time; audit re-run (§3.6). The placeholder credentials are recorded in PR1-LIMITATIONS §6: replace them before the environment is shared, exposed or promoted. Not rotated in M10: rotating them means re-provisioning Keycloak, PostgreSQL and the object store, so it is left to the approver's decision |

## 5. Remaining limitations

Binding register: [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md). Visible at closure:

- `ANDROID NATIVE FIELD VALIDATION PENDING`; Android release build not validated.
- `IOS DEVICE VALIDATION PENDING`.
- **SCREEN-READER VALIDATION NOT PERFORMED**; manual keyboard-only review not performed;
  no formal WCAG compliance claim.
- Full clean install on an independent second stack not verified.
- Object-storage backup/restore not fully proven.
- Fabric production disaster recovery/HA not proven; production Fabric/PKI/HSM topology
  is out of PR1.
- Rate limiting single-instance/in-process.
- Screenshot suppression NOT IMPLEMENTED.
- Legal and institutional questions **LEGAL VALIDATION REQUIRED**.
- Remaining placeholder credentials must be rotated before environment sharing or
  network exposure (hard deployment boundary above).
- F7, unresolved: one PostgreSQL crash/recovery during testing; no data loss detected;
  rerun, integrity verification, backup/restore and final release verification passed;
  **root cause unknown**.
- Also open: district-scoped authorisation, nonce-based web CSP, shared session store,
  penetration test.

Integration skips (19 of 449): 18 are phase-driven Fabric outage/restart scenario tests
that skip in the normal run and were executed by the scenario runner (all 7 scenarios
PASSED); 1 is the long-standing wrong-audience token case, which cannot be minted with this
Keycloak client configuration and is covered by the forged-token tests.

## 6. Release decision

Every mandatory M10 gate is PASS, BLOCKED for a named environmental reason (Android,
iOS, manual accessibility, a second clean-install stack) or DEFERRED WITH A RECORDED
LIMITATION ([PR1-M10-RELEASE-CHECKLIST.md](PR1-M10-RELEASE-CHECKLIST.md)). No gate is FAIL.

Approved 2026-10-25: **SL-DLRBVP Prototype Release 1 — COMPLETE / DEMO READY**, qualified
as **local synthetic-data demonstration validated — NOT PRODUCTION READY**. Not legally
authoritative, not government approved, not field validated on Android, not validated on
iOS, no WCAG compliance claim, no production Fabric resilience claim. Every legal or
institutional question remains **LEGAL VALIDATION REQUIRED**. Placeholder secrets: hard
deployment boundary above.

Approval decision recorded: the seven placeholder-valued local secrets were deliberately
not rotated for the baseline (Git-ignored, private local environment, synthetic data,
gates already passed; rotation would require re-provisioning after validation).

Final release evidence: API non-integration 430/430; live integration 449 collected /
430 passed / 19 skipped / 0 failed; master demo 36/36 steps; Fabric outage scenarios 7/7;
health 48/48; integrity 30/30; web security/accessibility automated checks 54/54; sign-in
E2E 48/48; officer E2E 103/103; secret audit 52/52; Git-ignore audit 40/40; backup/restore
25 compared tables identical; final release verification 11/11.

No ADR is proposed: M10 changed no locked decision. Candidates for a future milestone (not
started): nonce-based web CSP; shared rate-limit and session stores; Fabric HA/DR and
HSM-backed identities; object-storage backup; district-scoped authorisation.
