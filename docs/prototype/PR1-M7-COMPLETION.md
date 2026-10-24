# PR1-M7 completion report — Hyperledger Fabric registration anchoring

**Status: PR1-M7 COMPLETE.** Approved for closure 2026-10-24.

| Dimension | Status |
|---|---|
| Implementation | **COMPLETE**, verified below against a real **development** Fabric network |
| ADR-0015 (internal Node gateway adapter, CCaaS, pinned stack) | **Accepted** — Option A, with the approved adapter boundaries |
| Fabric topology | Development-only: single Raft orderer, cryptogen identities, one host. No production HA/orderer topology, no production CA/HSM validation |
| Blockchain evidence / legal effect | **LEGAL VALIDATION REQUIRED** |
| M8 certificates / QR | Not implemented (none exist) |
| Android native field validation | **PENDING** — `ANDROID NATIVE FIELD VALIDATION PENDING` (M7 adds no mobile code) |
| iOS native validation | **PENDING** — `IOS DEVICE VALIDATION PENDING` |

## Baseline commit

The verified M7 baseline commit SHA is **`899bb1e987e2098823b6e0ca426af74ab274a022`**
(`feat: complete PR1 M7 Hyperledger Fabric anchoring`, on `main`). This completion
record is committed immediately after the baseline because a Git commit cannot contain
its own SHA. It does not begin PR1-M8.

> **PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE.** Anchoring records SHA-256 commitments
> of synthetic registrations on a development network of two **synthetic** organisations
> (Prototype National Land Authority, Prototype District Land Authority). It does not
> register land, create a title or issue a certificate, and neither organisation is a
> real Sierra Leone authority. **LEGAL VALIDATION REQUIRED** on the evidentiary status of
> a ledger anchor and on whether hash commitments are personal data.

## 1. Starting point

M6 baseline `d685531f5515bac4a32fb959ccb33fa65bfc833d`, completion record
`cc10319b2025a90f88d8a1bf82059342f1aabee4`, migration head
`0009_m6_officer_registration`, branch `main`. Migration `0009` and M2–M6 history are
untouched.

## 2. Gateway decision (ADR-0015, Accepted)

No official Fabric Gateway client exists for Python. Option A was implemented while
ADR-0015 was still Proposed and was **approved at closure**: a thin internal
Node/TypeScript adapter using the official `@hyperledger/fabric-gateway` 1.13.0. The
approved boundaries are binding (ADR-0015 decision 7): Python owns all domain logic and
the `BlockchainGateway` abstraction; the adapter only handles Fabric connectivity,
signing, submit, evaluate/query and result translation; it owns no PostgreSQL state,
performs no application authorisation, never builds canonical payloads, has no public or
citizen-facing interface; Fabric credentials stay infrastructure-only; its Node
dependencies stay pinned and lockfile-controlled.

## 3. Delivered

Design: [`docs/blockchain/`](../blockchain/BLOCKCHAIN.md) —
[workflow](../blockchain/M7-WORKFLOW.md), [chaincode contract](../blockchain/CHAINCODE.md),
[canonical payload spec](../blockchain/CANONICAL-PAYLOAD.md),
[network guide](../blockchain/FABRIC-NETWORK.md),
[retry and reconciliation](../blockchain/RETRY-RECONCILIATION.md).

- **Network** (`docker-compose.yml` profile `fabric`, `blockchain/network`,
  `blockchain/scripts`): Fabric 2.5.16 orderer (Raft, channel participation) and two
  peers with CouchDB 3.4.2, all pinned by digest; cryptogen identities in a Docker volume;
  channel `landchannel`; chaincode-as-a-service; no host ports; no Docker socket.
  Cross-platform lifecycle `fabric_network.py` (`bootstrap`, `up`, `channel`, `deploy`,
  `self-test`, `status`, `stop`, `start`, `down`, `reset --destroy-ledger`).
- **Chaincode `landregistry` 1.0.0** (TypeScript): `AnchorRegistration` (NLAMSP only,
  strict 11-field validation, idempotent on `anchorId`, conflict refusal, one initial
  registration per parcel, `RegistrationAnchored` event), `GetRegistrationAnchor`,
  `VerifyRegistration`, `GetParcelHistory` (key history), `ListAnchors`,
  `GetContractInfo`. Endorsement `AND('NLAMSP.peer','DLAMSP.peer')`.
- **Gateway adapter** (`blockchain/gateway`): internal HTTP service, bearer token,
  allow-listed functions, endorse → submit → commit status, qscc transaction lookup,
  failure classification with `retryable` / `submitted`.
- **Python** (`apps/api`): `app/blockchain/canonical.py` (canonical payload v1),
  `app/blockchain/gateway.py` (single `BlockchainGateway` boundary,
  `FabricAdapterGateway`, honest `DisabledGateway`), `services/anchoring.py` (snapshot,
  state machine, reconcile-first processing, verification, citizen label),
  `repositories/anchoring.py`, `workers/anchor_worker.py` (durable worker, discovery,
  `FOR UPDATE SKIP LOCKED` lease), `routers/blockchain.py`, three new capabilities,
  readiness probe, `integrityRecordLabel` for citizens.
- **Migration `0010_m7_fabric_anchoring`** (forward-only, no backfill):
  `registration_anchors`, `blockchain_transactions`, six ledger states with mirror and
  transition guards, audit resource types.
- **Web:** ledger integrity card with request/retry/verify forms on
  `/officer/parcels/[id]` (CSRF-checked route handler), `/admin/blockchain` overview.
- **Docs:** README, PR1-SCOPE, ARCHITECTURE, DATABASE, API, BLOCKCHAIN (rewritten),
  SECURITY, SETUP, DEMO-GUIDE (Demo 0e, 21 steps), ADR index, PLATFORM-VALIDATION, and
  the five new blockchain guides.

## 4. Verification evidence (2026-10-24, this machine)

All against the real development network unless marked *test double*.

| Gate (§53) | Command / evidence | Result |
|---|---|---|
| Fabric clean start | first `fabric_network.py bootstrap` on newly created volumes | crypto + genesis generated, orderer joined (`status: active`), both peers joined |
| Chaincode deploy | same run: install on both peers, approvals `NLAMSP: true, DLAMSP: true`, commit seq 1 | committed; package ID `landregistry_1.0.0:8ee8991dbc3d…98a05` |
| Network self-test | `self-test.sh` | **4/4 PASS** (contract on both peers; DLA writer refused `SL_ACCESS_DENIED`; nothing written) |
| Idempotent re-run | second `bootstrap` | every step "already …", same package ID, self-test 4/4 |
| No host ports | `docker compose ps` | Fabric containers expose ports only on the private network |
| Chaincode unit tests | inside `docker build` | **29/29** |
| Adapter unit tests | inside `docker build` | **8/8** |
| Migration fresh → head | `tests/db/test_migrations.py` | 26/26 |
| Migration `0009 → 0010` populated | `test_m7_anchoring.py::TestUpgradeFromM6`; live dev DB via `db-migrate` | pass; no backfill; counts preserved |
| Live discovery | `anchor-worker` after the live upgrade | 9 registered parcels anchored with real tx IDs |
| `ruff format --check .` (rebuilt image) | `docker compose --profile core exec -T api python -m ruff format --no-cache --check .` | exit 0 (106 files) |
| `ruff check .` (rebuilt image) | `… python -m ruff check --no-cache .` | exit 0 |
| Image/source parity | `diff -rq` of `app`, `migrations`, `tests` | identical (106 `.py`) |
| Full API suite | `pytest -q` with live in-container API | **665: 659 passed, 6 skipped, 0 failed** |
| — of which M7 | canonical 25, unit 11, DB 24 (*test double* ledger), real-Fabric 9 | all pass |
| Real integration slice | `test_m7_fabric_ledger.py` | anchor → commit status → qscc lookup (VALID, same block) → ledger record = sent input → key history 1 → `MATCH` |
| Idempotency | same suite | resubmit → `ALREADY_ANCHORED`, original tx ID, 1 write |
| Conflict | same suite | forged payload hash → `ANCHOR_CONFLICT`; ledger unchanged |
| Unknown outcome (§45) | same suite, real commit then reply discarded | `FAILED_RETRYABLE/UNKNOWN_OUTCOME` → reconcile `FOUND_ON_LEDGER` → tx ID and block of the real commit; 1 write |
| Concurrency (§46) | two simultaneous real submits; DB claim race | one commit; key history 1; one claim wins |
| Tamper (§40/§41) | scratch-DB `land_use` edit vs real ledger | `MISMATCH` (`liveMatchesSnapshot=false`, ledger intact) |
| Privacy scan (§47) | `ListAnchors` over the whole ledger | every record: only the 15 allowed keys, no names/emails/phones, hex hashes |
| Outage (§44) | `fabric_scenarios.py outage` — orderer + both peers stopped | anchoring `FAILED_RETRYABLE` (`TIMEOUT_NOT_SUBMITTED`), registration `REGISTERED`, verify `LEDGER_UNAVAILABLE`, readiness probe down but optional; after restart anchored + `MATCH` — **PASSED** |
| Restart recovery (§43) | `fabric_scenarios.py restart` — victim submits for real then exits; new `anchor_worker --once` process | `SUBMIT ABANDONED` → `RECONCILE FOUND_ON_LEDGER`, original tx ID and block, no second submit — **PASSED** |
| No M8/M9 side effects (§48) | `TestNoM8M9SideEffects`; M6 test updated | no certificate/transfer/QR tables; ownership unchanged |
| Web typecheck / lint / build | `pnpm --filter @sl-dlrbvp/web …` | exit 0 / 0 / 0 |
| Web auth e2e | `web-auth-e2e.ps1` | pass |
| Officer + blockchain e2e | `web-officer-e2e.ps1` (run twice) | **51/51** both runs, incl. 12 M7 checks: real tx ID + block, portal verify `MATCH`, CSRF refusal, idempotent replay, citizen label only, citizen 403 |
| Mobile typecheck / lint / Jest | `pnpm --filter @sl-dlrbvp/mobile …` | exit 0 / 0 / **75/75** (9 suites) |
| Android / iOS Metro release bundles | `react-native bundle --reset-cache` | exit 0 / 0 |
| Stack health | `pnpm health` | **34/34** (Fabric `up`, optional) |
| Keycloak reconcile ×2 | `keycloak-init` twice | exit 0, 0 |
| Secret audit | `secret-audit.ps1`, extended with the two Fabric secrets, PEM keys, identity/genesis files and the six Fabric containers' logs | first run **failed 2/52** (peer config dump, see §6); after the fix **52/52** |
| Git-ignore audit | `git-ignore-audit.ps1`, extended with Fabric key and block paths | **40/40** |
| Compose validity | `docker compose --profile core --profile fabric config --quiet`; core-only service list | exit 0; core profile has no Fabric service |
| Final re-runs after the last fixes | `deploy` (new wait), `pnpm health`, officer e2e, scenarios `all` | exit 0; 34/34; 51/51 (tx block 52); outage PASSED, restart PASSED |

## 5. Not verified

- Production-grade Fabric (multi-node orderer, CA, HSM, TLS to chaincode): out of PR1
  scope; documented in FABRIC-NETWORK.md §7.
- A fresh `reset` + `bootstrap` was **not** repeated at the end: the first bootstrap ran
  on newly created volumes (clean start); repeating it would destroy the ledger that the
  development database's anchors point at. The idempotent re-run of `bootstrap` on the
  existing network is verified instead.
- Native mobile: unchanged — `ANDROID NATIVE FIELD VALIDATION PENDING`,
  `IOS DEVICE VALIDATION PENDING`. M7 has no mobile code; the Metro bundles and Jest
  suite are re-run as regression gates only.
- Legal/evidentiary status of anchors: **LEGAL VALIDATION REQUIRED**.
- Ordering of the final runs: the full API suite (665) and the Ruff/parity gates ran
  before the last two fixes (peer logging spec in `docker-compose.yml`, the
  `fabric_network.py` restart wait). Neither touches API code; the parts they affect were
  re-run afterwards (self-test, deploy, scenarios, officer e2e, health, secret audit).
- `.env`, Fabric crypto material, ledger volumes and test-result files are ignored and
  were not committed (staged-state secret and Git-ignore audits at closure).

## 6. Findings

- The outage scenario's first run failed because `ScratchDatabase.create()` calls
  `asyncio.run` inside an async test; fixed (`asyncio.to_thread`) and re-run green. The
  orchestrator now refuses to stop the ledger if the preparation phase fails.
- `@hyperledger/fabric-gateway` 1.13.0 exports `SubmitError` as a type only; the adapter
  reads the transaction ID structurally instead. Found by the image build's type check.
- The Dockerfiles' test step piped through `tee` without `pipefail`, so a failing test
  could have produced an image; fixed before the first build.
- Stale M6 tests asserted `ledger_status = 'NOT_ANCHORED'` only and the absence of
  ledger tables; updated to the M7 contract (six states, mirror guard; certificate and
  transfer tables still absent).
- The M6 health-check rule "Fabric is disabled before PR1-M7" and the prototype-info
  milestone label (still "PR1-M5") were stale; both updated.
- The API image's HTTP healthcheck was inherited by the worker container; disabled for
  the worker.
- **Secret in logs (found by the extended secret audit, fixed).** At INFO level the
  Fabric peer's `nodeCmd` logger prints the merged `core.yaml` + environment at every
  start, which includes `CORE_LEDGER_STATE_COUCHDBCONFIG_PASSWORD`. Both peers now run
  with `FABRIC_LOGGING_SPEC=nodeCmd=warning:info`; the peers were recreated (ledger
  volumes kept), their new logs contain neither the dump nor the value, and the network
  self-test still passes 4/4. The value had been visible only in local Docker logs of the
  development containers (no host port, internal network); **rotating
  `FABRIC_COUCHDB_PASSWORD` is recommended** before any shared use of this machine.
- `fabric_network.py deploy` waited for the chaincode server by matching a log line
  that could predate the restart; it now only reads lines written after the restart.

## 7. Follow-ups carried forward

- **Rotate `FABRIC_COUCHDB_PASSWORD`** before this development environment is shared
  with another person or promoted to a broader environment (see §6). The value is
  environment-supplied, so rotation changes `.env` only, not committed source.
- Native mobile validation remains `ANDROID NATIVE FIELD VALIDATION PENDING` and
  `IOS DEVICE VALIDATION PENDING`.
- PR1-M8 must require `registration_anchors.status = 'ANCHORED'` before issuing a
  certificate. PR1-M8 has not been started and needs explicit approval.
