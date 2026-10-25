# PR1-M10 release checklist — PR1-RC1

Release candidate **PR1-RC1**. Every gate below has one status:

| Status | Meaning |
|---|---|
| **PASS** | Executed in M10 on this machine; evidence named |
| **FAIL** | Executed and failed (none may remain at release) |
| **BLOCKED** | Could not be executed in this environment; reason named |
| **NOT APPLICABLE** | Does not apply to PR1 |
| **DEFERRED WITH APPROVED LIMITATION** | Deliberately not done in PR1; recorded in [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md) |

Nothing is marked PASS without an executed command. Evidence files live in the results
directory outside Git (`C:\sl-dlrbvp-m5-results`); only counts and identifiers are copied
here. Exact figures are in [PR1-M10-COMPLETION.md](PR1-M10-COMPLETION.md).

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** A PASS below is technical evidence on
> synthetic data. It is not legal validation, institutional approval or production readiness.

## 1. Baseline and environment

| # | Gate | Status | Evidence |
|---|---|---|---|
| 1.1 | Start from M9 baseline `9d36830` / record `d798bf4`, tree clean, M2–M9 history untouched | PASS | `git status` clean at start; `merge-base --is-ancestor` checks |
| 1.2 | Environment inventory (Docker, Compose, Node, Python, Java; no Android SDK, no macOS) | PASS | `m10env.txt` |
| 1.3 | Release candidate id assigned | PASS | **PR1-RC1**; [PR1-RC1-MANIFEST.md](PR1-RC1-MANIFEST.md) |

## 2. Install, migration and persistence

| # | Gate | Status | Evidence |
|---|---|---|---|
| 2.1 | Clean-install sequence documented | PASS | SETUP §5d |
| 2.2 | Full clean-install rehearsal on a second, empty stack | BLOCKED | Fixed container and volume names prevent a parallel stack on this machine, and destroying the live stack would destroy the ledger evidence. Fresh-database proof (2.3) substitutes for the database part only |
| 2.3 | Fresh migration base → head on an empty database | PASS | `m10fresh.out`: exit 0, head `0012_m9_ownership_transfers`, 34 tables, all geometry SRID 4326 |
| 2.4 | Upgrade migration 0011 (seeded) → head, no data loss | PASS | `m10fresh.out`: identical counts |
| 2.5 | Seed idempotency | PASS | second seed inserts 0 rows |
| 2.6 | Downgrade refused | PASS | exit 1 as designed |
| 2.6a | Writers restart after a quiesced backup | PASS (after fix F10) | first quiesced backup left `web` stopped (stale `db-migrate` re-run, exit 255). After the fix a second quiesced backup restarted api, worker and web (all healthy) without touching `db-migrate` |
| 2.7 | PostgreSQL backup (`pg_dump -Fc`, timestamp, size, SHA-256) | PASS | `sl_dlrbvp-pr1-rc1-20261025T180717Z.dump`, 1,014,918 bytes, SHA-256 `ed0a9dd0…1e62f885c` (tool and host `Get-FileHash` agree), alembic `0012`, writers quiesced; refuses the live database and a path inside the repo (both exit 1) |
| 2.8 | Restore into a separate database, integrity + ledger + API on the restored copy | PASS | `sl_dlrbvp_restore_rc1`: 25 tables row-count and content-fingerprint identical (twice, incl. `--replace`); integrity 30/30; ledger scan 0 failing (65 / 31 / 11); API readiness `ready` with all six checks `up`; public verification `VALID`/`MATCH`; scratch database dropped |
| 2.9 | Object-store persistence across restart | PASS | `m10ps2.log`: after restarting SeaweedFS (and every other stateful service) the ledger scan re-read all 31 certificate PDFs from S3 and matched their stored SHA-256 and ledger commitments |
| 2.10 | Object-store full backup/restore | DEFERRED WITH APPROVED LIMITATION | PR1-LIMITATIONS §8 |
| 2.11 | Fabric ledger persistence across restart and peer re-creation | PASS | `m10ps2.log`: heights 374/374 before, after peer re-creation and after restart; `landregistry` 1.2.0 seq 3 kept; ledger scan identical before/after (65 registrations, 31 certificates, 11 transfers, 0 failing) |
| 2.12 | Fabric bootstrap idempotency (re-run is a no-op) | PASS (after fix F9) | first re-run **FAILED** after Compose re-created the peers (finding F9). After the fix (`m10f-first.log`, repeated independently in `m10bf.log`): peers force-re-created, then `create-channel.sh` immediately (waited ~4 s for the peer, both "already joined", exit 0) and `bootstrap` twice (exit 0 / 0; nothing approved or committed; self-test passed); heights 374/374 and 1.2.0 seq 3 unchanged |
| 2.13 | Fabric production DR / multi-orderer HA | DEFERRED WITH APPROVED LIMITATION | PR1-LIMITATIONS §7 |

## 3. Secrets and repository hygiene

| # | Gate | Status | Evidence |
|---|---|---|---|
| 3.1 | `FABRIC_COUCHDB_PASSWORD` rotated | PASS | `m10couch.log`: old 401 / new 200 on both CouchDBs; ledger height kept; new value in `.env` only |
| 3.2 | Backup-branch logs reviewed (`test_typecheck.log`, `test_backend.log`, `test_mobile.log`, `up.log`) | PASS | 9 secret patterns, 0 hits; no rotation needed; branch untouched |
| 3.3 | Secret audit | PASS (after fix F11) | `secret-audit.ps1` **52/52** in the final release verification; an earlier run failed 4/52 on a git-ignored harness file of mine (F11) |
| 3.4 | Git-ignore audit | PASS | `git-ignore-audit.ps1` **40/40**; `.env` ignored and not in the index |
| 3.5 | History scan (no `.env`, keys, dumps, PDFs or identities ever committed) | PASS | `git log --all --name-only`: 4 matching paths, all the reviewed backup-branch logs of 3.2; no `.env`, key, dump, PDF, MSP or `.next` path |
| 3.6 | Working-tree hygiene | PASS | `git status`: 33 modified + 13 new files, all source, tests or docs; 0 dumps, PDFs, logs, XML, `.env`, `.next`, `node_modules`, caches; HEAD `d798bf4` on `main`, M9 record is an ancestor; nothing staged or committed |
| 3.7 | Development secrets differ from the public placeholders | DEFERRED WITH APPROVED LIMITATION (pending approval) | 7 of 9 `.env` secrets equal `.env.example` placeholders on this machine (F11); acceptable only for a local synthetic demo; PR1-LIMITATIONS §6 |

## 4. Dependencies and containers

| # | Gate | Status | Evidence |
|---|---|---|---|
| 4.1 | npm/pnpm audit; critical and high runtime advisories fixed | PASS | `next` 16.4.0 → 16.4.1 (2 critical, 1 high), `zod` 4.6.5 → 4.6.6, `@grpc/grpc-js` 1.14.0 → 1.14.6 (adapter 0.3.1); gateway and chaincode audit 0 |
| 4.2 | Remaining advisories classified | PASS | dev/transitive only: `@babel/core` (low), zod via eslint plugins (dev), `body-parser` via the React Native CLI dev server; accepted, PR1-LIMITATIONS §6 |
| 4.3 | pip-audit; advisories fixed | PASS | `python-multipart` 0.0.20 → 0.0.31 (6 PYSEC); rebuilt image reports `0.0.31` |
| 4.4 | Base images pinned by digest | PASS | python 3.13-slim, node 24-slim, node 22 (adapter), postgis, Fabric |
| 4.5 | Images rebuilt from the final tree; adapter unit tests in the build | PASS | `m10c` build 0 / 0; adapter **14/14** |

## 5. Security controls

| # | Gate | Status | Evidence |
|---|---|---|---|
| 5.1 | API security headers (nosniff, DENY, no-referrer, deny-all CSP, `no-store` on authenticated responses, HSTS only on HTTPS) | PASS | `test_m10_security_headers.py`; `web_release_checks.py headers`; health §7 |
| 5.2 | Web security headers (CSP with `frame-ancestors 'none'`, nosniff, no HSTS over HTTP) | PASS | `web_release_checks.py all`: 52/52 before, **54/54** after (with the real demo certificate pages) |
| 5.3 | Authentication regression (forged, unsigned, expired tokens; wrong scheme; role bypass) | PASS | `test_authentication.py` in the integration run |
| 5.4 | Keycloak reconcile ×2; second applies 0 changes | PASS | `m10c-kc-1`/`kc-2`: `changes applied: 0` both |
| 5.5 | BOLA / authorisation matrix | PASS | `test_authorization_matrix.py`, M6/M9 BOLA tests, M10 §45 unauthorised-actions test |
| 5.6 | Rate limiter | PASS (single-instance) | existing tests; documented as in-process single-instance |
| 5.7 | Browser OIDC flow (state, logout, cookie replay, no token in HTML) | PASS | `web-auth-e2e.ps1` **48/48** |
| 5.8 | Error sanitisation | PASS | health §6 envelope check; `test_error_response_does_not_reveal_which_check_failed` |
| 5.9 | District-scoped authorisation | DEFERRED WITH APPROVED LIMITATION | not enforced in PR1 (SECURITY.md, ADR-0014) |
| 5.10 | Mobile screenshot suppression | DEFERRED WITH APPROVED LIMITATION | NOT IMPLEMENTED; not required for the synthetic demo |
| 5.11 | Independent penetration test | DEFERRED WITH APPROVED LIMITATION | production hardening |

## 6. Functional regression

| # | Gate | Status | Evidence |
|---|---|---|---|
| 6.1 | `ruff format --check .` and `ruff check .` | PASS | exit 0 / 0 |
| 6.2 | API suite without integration | PASS | `m10d-unit.xml`: **430/430**, 0 failures, 0 errors, 0 skipped (an earlier run hit an environment incident, finding F7) |
| 6.3 | Full integration suite (live API, Keycloak, Fabric, S3) | PASS | `m10d-it.xml`: 449 collected, **430 passed**, 0 failed, 0 errors, 19 skipped (18 phase-driven scenario tests executed by the scenario runs in 6.9/9.9, 1 long-standing documented audience case) |
| 6.4 | GIS validation and conflicts | PASS | `test_gis_api.py`, `db/test_gis_validation.py`, M10 §44 overlap test (accept refused `parcel_conflict`, approval refused `survey_not_accepted`) |
| 6.5 | M5 offline/sync regression (API side) | PASS | `test_m5_surveyor_workflow.py` in 6.3; mobile Jest outbox suites in 6.8 |
| 6.6 | Officer portal e2e | PASS | `web-officer-e2e.ps1` **103/103** |
| 6.7 | Web typecheck / lint / build | PASS | exit 0 / 0 / 0 (after the dependency patches) |
| 6.8 | Mobile typecheck / lint / Jest; Android and iOS Metro release bundles | PASS | exit 0 / 0 / 0; bundles 1,544,455 B / 1,538,240 B |
| 6.9 | Fabric scenarios M7/M8/M9 (real outage and restart) | PASS | `m10c-scen`: `outage`, `restart`, `certificate-outage`, `certificate-restart`, `transfer-outage`, `transfer-restart` all **PASSED** |

## 7. Mobile platforms

| # | Gate | Status | Evidence |
|---|---|---|---|
| 7.1 | Android physical-device validation | BLOCKED | no Android SDK, emulator or device; `ANDROID NATIVE FIELD VALIDATION PENDING` |
| 7.2 | Android release build (APK/AAB) | BLOCKED | no Android SDK |
| 7.3 | iOS device validation | BLOCKED | no macOS/Xcode; `IOS DEVICE VALIDATION PENDING` |
| 7.4 | Shared-code parity (no Android-only business logic) | PASS | one codebase; both Metro bundles build |

## 8. Accessibility

| # | Gate | Status | Evidence |
|---|---|---|---|
| 8.1 | Automated structural checks, public + officer + admin pages | PASS | `web_release_checks.py` (part of 54/54); `role="alert"` fixes |
| 8.2 | Manual keyboard walkthrough | BLOCKED | no interactive browser in the validation environment |
| 8.3 | Screen reader | BLOCKED | **SCREEN-READER VALIDATION NOT PERFORMED** |
| 8.4 | WCAG conformance claim | NOT APPLICABLE | none is made |

## 9. Demo readiness

| # | Gate | Status | Evidence |
|---|---|---|---|
| 9.1 | 36-step master demo over HTTP (real Keycloak, PostGIS, S3, Fabric) | PASS | `TestMasterDemoScenario`: steps 1–36 in order, 16.2 s; parcel `SL-WAU-000227`, registration block 321, transfer `TRF-2026-A73Z-GZ7C` block 323, `SLP-2026-Q6AC-0FK4` SUPERSEDED → `SLP-2026-1AC5-DNJ7` VALID |
| 9.2 | Demo dataset (waiting application, open survey task, VALID, REVOKED, SUPERSEDED + replacement, tampered PDF) | PASS | `m10-demo-dataset.json` (results directory); records listed in the completion report |
| 9.3 | Failure demo: Fabric outage | PASS | scenarios `outage`, `certificate-outage`, `transfer-outage` |
| 9.4 | Failure demo: unknown outcome / crash after submit | PASS | scenarios `restart`, `certificate-restart`, `transfer-restart` |
| 9.5 | Failure demo: GIS conflict | PASS | M10 §44 test (`APP-2026-900334`); officer e2e `parcel_conflict` |
| 9.6 | Failure demo: unauthorised actions | PASS | M10 §45 test: citizen approval 403, surveyor transfer approval 403, other citizen 403/404, unauthenticated 401 on six private routes, district admin approval 403 |
| 9.7 | Failure demo: tampered PDF → MISMATCH | PASS | step 25; §47 test |
| 9.8 | Failure demo: SUPERSEDED is not INVALID | PASS | step 32; §47 test (superseded artefact still `MATCH` as the original file) |
| 9.9 | Failure demo: public verification UNAVAILABLE while the ledger is down | PASS | scenario `public-unavailable` **PASSED** |
| 9.10 | Demo reset procedure | PASS (documented) | DEMO-GUIDE §6; uses existing, tested tools |
| 9.11 | Demo accounts are synthetic, passwords only in `.env` | PASS, with limitation | DEMO-GUIDE accounts table; secret audit 52/52. The local demo password is still the public `.env.example` placeholder (3.7) |

## 10. Operational checks

| # | Gate | Status | Evidence |
|---|---|---|---|
| 10.1 | Stack health (`health_check.py --fabric`) | PASS | **48/48** before and after the scenarios, after the integration rerun and after the restarts |
| 10.2 | Integrity check (30 read-only invariants) | PASS | **30/30** at every checkpoint |
| 10.3 | Blockchain consistency scan (every anchor re-verified, PDFs re-read) | PASS | 0 failing records at every checkpoint; final: registrations MATCH 65; certificates MATCH 13, REVOKED 7, SUPERSEDED 11; transfers MATCH 11 |
| 10.4 | Performance smoke (prototype scale) | PASS | `m10-performance-smoke.json`: every max < 0.5 s (figures in the completion report); not a capacity claim |
| 10.5 | Concurrency smoke (duplicate approvals, anchors, issuance, transfer approvals) | PASS | `TestConcurrencySmoke`: one approval 200 + one 409; ≤ 1 committed anchor; one live certificate; one transfer approval 200 + one 409 |
| 10.6 | Log review (no tokens, passwords or personal data in service logs) | PASS | log scan of 10 containers (API, web, worker, adapter, Keycloak, keycloak-init, chaincode, both peers, object store): 0 JWTs, bearer credentials, password/secret/refresh-token assignments, PEM keys, synthetic full names or `.env` secret values; secret audit container-log section clean |
| 10.7 | Audit completeness | PASS | integrity invariants `api_registration_without_audit`, `approved_transfer_without_audit`, `revoked_certificate_without_audit`: 0 violations |
| 10.8 | Privacy scan (ledger holds hashes only; public view masks the owner) | PASS | M7–M9 privacy tests; step 23 masked owner |
| 10.9 | Public enumeration resistance | PASS | generic INVALID for unknown references (health §; authorisation matrix); opaque 32-char references |
| 10.10 | Certificate artefact review (prototype label, watermark, authority label) | PASS | health checks "issuing authority is the prototype label", "disclaimer…"; certificate unit tests |
| 10.11 | One-command release verification | PASS (third run) | `release_verify.py`: **11/11** steps PASS (health 48/48, Fabric status, integrity, ledger scan, web checks, Keycloak ×2 with `changes applied: 0`, ruff format 139 files, ruff check, secret audit 52/52, git-ignore audit 40/40). Run 1 failed at health (F10), run 2 at the secret audit (F11) |

## 11. Documentation

| # | Gate | Status | Evidence |
|---|---|---|---|
| 11.1 | Source-of-truth documents consistent with the code | PASS | README, PR1-SCOPE, ARCHITECTURE, DATABASE, API, BLOCKCHAIN, SECURITY, SETUP, DEMO-GUIDE, PLATFORM-VALIDATION updated |
| 11.2 | ADR review | PASS | no architectural change in M10; no new ADR |
| 11.3 | Limitations register and Demo Ready vs Production Ready | PASS | [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md) |
| 11.4 | Install guide documents the Git wrapper without depending on it | PASS | SETUP; PR1-LIMITATIONS §9 |
| 11.5 | Legal uncertainties marked **LEGAL VALIDATION REQUIRED** | PASS | PR1-LIMITATIONS §2 |

## 12. Release decision

PR1-RC1 may be declared **"SL-DLRBVP Prototype Release 1 — COMPLETE / DEMO READY"** only
after every gate above is PASS, BLOCKED with a named environmental reason, NOT APPLICABLE
or DEFERRED WITH APPROVED LIMITATION, and the M10 baseline commit is approved and made.
PR1 is never "PRODUCTION READY".

State at the end of M10 execution (2026-10-25): **no gate is FAIL.** Gates marked
DEFERRED WITH APPROVED LIMITATION that are new in M10 (2.10, 3.7) become approved only
when the user approves this milestone. BLOCKED gates (2.2, 7.1–7.3, 8.2, 8.3) stay
blocked until the missing environment exists.
