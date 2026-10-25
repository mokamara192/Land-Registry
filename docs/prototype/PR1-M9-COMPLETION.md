# PR1-M9 completion report — ownership transfer, history preservation, certificate supersession

**Status: PR1-M9 — COMPLETE.** Approved for closure 2026-10-24.

| Dimension | Status |
|---|---|
| Implementation | **COMPLETE**, verified below against the real **development** Fabric network |
| ADR-0017 (ownership transfer, history, supersession) | **Accepted**, with the approved architectural boundaries stated in the ADR |
| S-11 scope narrowing (PR1-SCOPE §1, §3c, §4) | **Approved**: one sole current owner transfers the whole share to one transferee only |
| Legal effect of a transfer, consent, formalities | **LEGAL VALIDATION REQUIRED** |
| PR1-M10 | Not started |
| Android native field validation | **PENDING** — `ANDROID NATIVE FIELD VALIDATION PENDING` |
| iOS native validation | **PENDING** — `IOS DEVICE VALIDATION PENDING` |

> **PROTOTYPE.** A transfer recorded here is a prototype workflow record on synthetic data.
> It is **not** a legally binding Sierra Leone conveyance and does not transfer land.
> Certificates remain **"PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"** under
> **"SL-DLRBVP Prototype Registry Authority"**. No transferee consent is invented: the
> prototype does not capture consent or any legal formality.

## Baseline commit

The verified M9 baseline commit SHA is **`9d36830dbecbf10e9edbc6350ed4cf55c1809b72`**
(`feat: complete PR1 M9 ownership transfer workflow`, on `main`). This completion record
is committed immediately after the baseline because a Git commit cannot contain its own
SHA. It does not begin PR1-M10.

## 1. Starting point

| Item | Value |
|---|---|
| M8 baseline | `955e4c412ca9dd78be37305fd784bd2ce545f3b3` |
| M8 completion record (HEAD before M9) | `7e94f88685d7ae5a14cd2a7587079089d1a21aee`, branch `main` |
| Migration head before | `0011_m8_certificates` (not edited by M9) |
| Chaincode before | `landregistry` 1.1.0, lifecycle sequence 2; adapter 0.2.0 |

## 2. Delivered

Specs: [PR1-M9-WORKFLOW.md](PR1-M9-WORKFLOW.md),
[TRANSFER-STATE-MACHINE.md](TRANSFER-STATE-MACHINE.md),
[CERTIFICATE-SUPERSESSION.md](CERTIFICATE-SUPERSESSION.md),
[OWNERSHIP-HISTORY.md](../database/OWNERSHIP-HISTORY.md),
[TRANSFER-CANONICAL-PAYLOAD.md](../blockchain/TRANSFER-CANONICAL-PAYLOAD.md),
[TRANSFER-FABRIC-CONTRACT.md](../blockchain/TRANSFER-FABRIC-CONTRACT.md),
[TRANSFER-RECONCILIATION.md](../blockchain/TRANSFER-RECONCILIATION.md),
[ADR-0017](../architecture/adr/ADR-0017-ownership-transfer.md) (Accepted).

- **Migration `0012_m9_ownership_transfers`** (forward-only; downgrade refused):
  `ownership_transfers`, `ownership_transfer_decisions`, `ownership_transfer_events`,
  `transfer_anchors`; opaque immutable `citizen_profiles.transfer_recipient_ref`;
  `ownership_interests.transfer_id / closed_by_transfer_id / end_reason` with a separate
  guard (the M3/M6 guard is unchanged); `blockchain_transactions.transfer_anchor_id`;
  `certificates.transfer_id / supersedes_certificate_id`, TRANSFER issuance context,
  supersession and one-successor guards; `SUCCESSOR_LINKED`; audit resource
  `OWNERSHIP_TRANSFER`. One active transfer per parcel by partial unique index.
- **API:** canonical documents (`transfer_canonical.py`); repository, service and router
  for citizen (`/api/v1/me/…`) and officer (`/api/v1/officer/transfers…`) routes;
  eligibility, stale-owner protection, separation of duties, atomic approval, reconcile-first
  anchoring, verification, replacement certificate (snapshot v2, template
  `pr1-certificate-v2`), successor link, holder-based citizen certificate visibility,
  successor number in the public SUPERSEDED view, recipient lookup rate limit; worker
  drains transfer anchors and prepares replacements (now with S3 settings).
- **Chaincode `landregistry` 1.2.0:** `AnchorOwnershipTransfer`, `GetOwnershipTransfer`,
  `VerifyOwnershipTransfer`, `GetParcelOwnershipChain`; supersession in
  `GetCertificate`/`VerifyCertificate`; one-successor ownership-state guard; conflict
  refusal; `IssueCertificate` TRANSFER-context rules. M7/M8 functions unchanged.
- **Adapter 0.3.0:** allow-list, argument counts and classification of the new codes.
- **Web:** `/officer/transfers` queue, `/officer/transfers/[id]` workspace and CSRF-checked
  actions route, transfers and chronology on the parcel page, predecessor/successor links
  on the certificate page, "Replaced by" on the public page, landing link.
- **Mobile (shared code):** `transferApi.ts` + "My parcels and transfers" section;
  `transferApi` Jest suite.
- **Tests:** `tests/test_m9_transfer_unit.py`, `tests/db/test_m9_transfers.py`
  (+ `m9_helpers.py`), `tests/integration/test_m9_fabric_transfers.py`,
  `test_m9_fabric_scenarios.py`, `test_m9_transfer_api.py`; authorisation-matrix additions;
  `fabric_scenarios.py m9`; officer e2e §2c. Stale absence/version assertions in M7/M8
  tests updated to the new contract.
- **Docs:** updated README, PR1-SCOPE, ARCHITECTURE, DATABASE, API, BLOCKCHAIN, SECURITY,
  SETUP, DEMO-GUIDE (Demo 0g), PLATFORM-VALIDATION, ADR index; added the seven specs above,
  ADR-0017 and this report. No new dependency.

## 3. Verification evidence (2026-10-24, this machine)

### 3.1 Deployment to the live development stack

| Step | Evidence | Result |
|---|---|---|
| Images | `docker compose --profile core build api web` | exit 0 / 0 |
| Backup | `pg_dump -Fc` → `sl_dlrbvp-pre-0012.dump` (results dir, outside the repo) | exit 0 |
| Live migration | `db-migrate` | exit 0; `alembic_version` before `0011_m8_certificates`, after **`0012_m9_ownership_transfers`** |
| Data preserved | before = after: parcels 192, registered 35, registration_anchors 35, anchored 35, ownership_interests 41, current 40, ownership_history 42, blockchain_transactions 78, certificates 2, certificate_events 12, citizen_profiles 4, audit_events 1291 | identical |
| Recipient refs backfilled | profiles with `RCP-` ref 4, distinct 4; transfers 0, transfer anchors 0 | as expected |
| Chaincode upgrade | `fabric_network.py upgrade`: package `landregistry_1.2.0:ab22a53fd94dc1a7a3d595bd4cacc8cf138731db30c2921b59c7c1063a202e33`; approved NLAMSP, DLAMSP; committed | **`Version: 1.2.0, Sequence: 3`, Approvals `[DLAMSP: true, NLAMSP: true]`**; ledger volumes kept |
| Contract info | evaluate | `version 1.2.0`; event types incl. `OWNERSHIP_TRANSFER`; schema `sl-dlrbvp/transfer-anchor/v1` |
| Services | api, web, anchor-worker recreated; adapter 0.3.0 healthy | running |

### 3.2 Gates

| Gate | Evidence | Result |
|---|---|---|
| Chaincode unit tests | inside the 1.2.0 image build | **125/125**, 0 failed |
| Adapter unit tests | inside the 0.3.0 image build | **14/14**, 0 failed |
| M9 unit + DB | `test_m9_transfer_unit.py`, `db/test_m9_transfers.py` (JUnit) | **54/54**, 0 skipped |
| Full API suite without integration | `pytest tests --ignore=tests/integration` (JUnit) | **419/419**, 0 failed, 0 skipped |
| Full integration suite, live API + Keycloak + Fabric + S3 | `pytest tests/integration` (JUnit) | **439: 423 passed, 0 failed, 16 skipped** — 15 phase-driven scenario tests (run below) + 1 long-standing documented audience case |
| M9 integration re-run on the final formatted tree | `test_m9_fabric_transfers.py`, `test_m9_transfer_api.py`, `test_authorization_matrix.py` | **112/112**, 0 skipped |
| Transfer scenarios (real ledger stopped/started) | `fabric_scenarios.py m9` | `transfer-outage` **PASSED**, `transfer-restart` **PASSED** |
| `ruff format --check .` / `ruff check .` | rebuilt API image, `docker compose --profile core exec -T api …` | exit 0 (133 files already formatted) / exit 0 |
| Live schema | `alembic heads` / `alembic current` | both `0012_m9_ownership_transfers (head)` |
| Keycloak reconcile ×2 | `keycloak-init` twice | exit 0 / 0; second run `changes applied: 0` |
| Stack health | `pnpm health` | **36/36**; schema at `0012`; Fabric `up` (contract 1.2.0) |
| Fabric status | `fabric-tools status.sh` | exit 0 |
| Browser OIDC E2E | `web-auth-e2e.ps1` | **48/48** (transcript scrubbed) |
| Officer portal E2E (M6/M7/M8 + new §2c) | `web-officer-e2e.ps1` | first run 102/103 (script defect, §5); after the fix **103/103** |
| Secret audit | `secret-audit.ps1` | **52/52** |
| Git-ignore audit | `git-ignore-audit.ps1` | **40/40**; `.env` ignored and not in the index; nothing staged |
| Web typecheck / lint / build | `pnpm --filter @sl-dlrbvp/web …` | exit 0 / 0 / 0 |
| Mobile typecheck / lint / Jest | `pnpm --filter @sl-dlrbvp/mobile …` | exit 0 / 0 / **116/116** (11 suites) |
| Android / iOS Metro release bundles | `react-native bundle --dev false --reset-cache` | exit 0 / 0 (1,544,455 B / 1,538,240 B) |
| Accessibility | — | Semantic headings, labelled form fields, status in text; **no WCAG claim** (needs manual assistive-technology testing) |

### 3.3 Ledger evidence (synthetic data; no secret)

| Evidence | Value |
|---|---|
| Real-Fabric vertical slice (`test_vertical_slice_transfer_to_valid_replacement`, scratch DB) | transfer **`TRF-2026-PHHN-Q81Y`**, transfer tx **`67d774f847efeb8ee70b4158ed9c8d7bebfa0155f75819f7a17d4cacb557c3e9`**, block **219**, payloadSha256 `0da307b5c9daf864a864edbe15bbe312d886a704fbc7471f2e00986aeb010fad`; superseded `SLP-2026-C6KC-2QJE` → replacement **`SLP-2026-BT12-HSEA`**, tx `9db422d0fa6a3975418702242e936fc4fcc1f2a9fe939c5a2e23f94e80b2065c`, block 220 |
| HTTP flow with real Keycloak users (live DB) | `TRF-2026-73CR-PQ3G`, ledger ANCHORED, tx `cac3b586a6d6aca32ef682e9d72866509dc6b815b9442d87ce2ee4f7b61cde27`, replacement ISSUED inline |
| Portal e2e §2c (live DB) | `TRF-2026-9JQ9-TMGJ`, tx `a8698cacc894cdd2bc4a900b304fb51edf9919c06408e5f72b660f90be8cf6c0`, block 215; `SLP-2026-68ZJ-NGRT` SUPERSEDED → `SLP-2026-NH69-S2DA` VALID |
| Outage scenario | anchor failure classified `TIMEOUT_NOT_SUBMITTED`, no tx recorded, new owner kept; a second transfer approved during the outage (registration check `LEDGER_UNAVAILABLE`); after recovery tx `8acbb55709c5d158263892007fbabf078081a83c3b6718c77dac9922a1f6ee97` → `SLP-2026-ZQ47-3HPV`, tx `ae0e8db9a9958bd6c76bee1238dc02f971a18cb27a85a6a9fe243a2c79337a19` → `SLP-2026-FS1A-9Y77` |
| Crash scenario | real `AnchorOwnershipTransfer` committed by a "dead" worker; a new `anchor_worker --once` process reconciled the same tx (`SUBMIT ABANDONED` → `RECONCILE FOUND_ON_LEDGER`, no second submit) and issued the replacement in the same pass |
| M7/M8 regression on the live DB under 1.2.0 | **43** registration anchors `MATCH`; **3** ISSUED certificates `MATCH` |

## 4. Mandatory test coverage

| # | Requirement | Where proven |
|---|---|---|
| 56 | Concurrent approvals → exactly one | `TestApproval::test_concurrent_approvals_produce_one_transfer` |
| 57 | Double transfer / one active per parcel; ledger one-successor guard | `TestRequest::test_one_active_transfer_per_parcel`; `test_ledger_refuses_conflicts_and_stale_successors` (real Fabric) |
| 58 | Previous owner refused | `test_previous_owner_refused_new_owner_eligible`; HTTP flow |
| 59 | New owner eligible (after anchoring) and can transfer onward | same; chained second transfer anchored |
| 60 | History intact | `test_approval_is_atomic_and_preserves_history`; `OPENED/CLOSED/OPENED`; e2e §2c |
| 61 | Supersession | `test_approval_is_atomic…`, `test_replacement_is_issued_linked_and_valid`, real-Fabric slice |
| 62 | Superseded artefact preserved | byte-for-byte PDF and snapshot checks (DB, real S3 slice, e2e) |
| 63 | Transfer anchor outage | `test_ledger_outage_keeps_the_new_owner_and_recovers`; real outage scenario |
| 64 | Restart / unknown outcome | `test_lost_response…`, `test_crash_after_submit…`; real unknown-outcome test; real crash scenario |
| 65 | Replacement-certificate outage | `test_replacement_certificate_outage_is_retried`; real outage scenario (replacements after recovery) |
| 66 | Tamper | `test_tampering_is_detected_and_blocks_the_replacement` (ledger field, supersession, missing record, DB edit); ledger conflict test |
| 67 | Privacy | `test_ledger_input_holds_no_personal_data`, `test_anchor_is_hash_only…`, real `test_ledger_privacy`, citizen view tests |
| 68 | M7/M8 regression | full suites above; `TestM7M8RegressionAfterUpgrade` (43 + 3 MATCH) |
| 69 | Chaincode tests | 125/125 in the image build |
| 70 | Backend tests | 419/419 + 423 integration passes |
| 71 | Real Fabric vertical slice | §3.3 |
| — | Authorisation: BOLA, surveyor cannot approve, read-only stays read-only, cancel only before review, reject has no side effects | `TestRequest`, `TestReviewDecisions`, `test_m9_transfer_api.py`, authorisation matrix |
| — | Migration gates: fresh → head, 0011 → head (populated, counts and rows preserved), downgrade refused | `m9_db` fixture, `TestUpgradeFromM8`, `TestM9MigrationPolicy`; live upgrade §3.1 |

## 5. Findings and fixes during M9

- **Web typecheck** first failed in the transfer actions route (`code` is
  `string | null | undefined`); fixed before the image build.
- **Officer e2e script defect:** under Windows PowerShell 5.1, `.Count` on a single
  pipeline object is not reliable, so the new §2c history check failed although the data
  was correct (the same API response also passed the workspace and supersession checks).
  The check now wraps results in `@()` and prints the counts; 103/103 after the fix.
- **Mobile file corruption** from a PowerShell line move (encoding); the component was
  rewritten cleanly; all mobile gates pass.
- **Formatting-only change after tests:** the final `ruff format` reformatted two integration
  test files. `test_m9_transfer_api.py` was re-run afterwards (112/112);
  `test_m9_fabric_scenarios.py` was not re-run after its formatting-only change.

## 6. Accepted limitations (carried forward; none is complete)

| Limitation | Status |
|---|---|
| Android native field validation | `ANDROID NATIVE FIELD VALIDATION PENDING` |
| iOS device validation | `IOS DEVICE VALIDATION PENDING` |
| Screenshot suppression (incl. recipient code screen) | **NOT IMPLEMENTED** |
| Rate limiters (public verification, recipient lookups), log-hash and download-link keys | In-process, single-instance only |
| Fabric topology | Development only; production Fabric out of PR1 scope |
| `FABRIC_COUCHDB_PASSWORD` | Must be rotated before the environment is shared or promoted |
| Accessibility | No manual assistive-technology or expert review; no WCAG claim |
| Transfer legal effect, consent, formalities, wider transfer types | **LEGAL VALIDATION REQUIRED** |

## 7. Approvals recorded at closure (2026-10-24)

1. PR1-M9 approved for closure.
2. ADR-0017 **Accepted** with its approved architectural boundaries.
3. S-11 narrowing **approved** (PR1-SCOPE §1, §3c, §4).

Post-gate changes before the baseline commit were ADR status and documentation wording
only; no executable code changed, so the test gates were not rerun. The secret and
git-ignore audits were rerun against the staged state.

PR1-M10 has not been started.
