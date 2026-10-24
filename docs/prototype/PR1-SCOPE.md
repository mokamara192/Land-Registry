# PR1-SCOPE — Authoritative scope for Prototype Release 1

**Status:** Baseline set at PR1-M0. Changes require explicit approval and an entry in §4.
**Full rationale:** `docs/prototype/PR1-M0-PLANNING.md`

> PROTOTYPE. Not legally authoritative. Does not register land. Does not issue legally
> binding Sierra Leone land titles. All data is synthetic.

---

## 1. In scope

PR1 delivers one complete vertical slice of the land registration lifecycle.

| # | Capability | Detail |
|---|---|---|
| S-01 | Authentication & RBAC | Keycloak OIDC, 6 roles, protected API/web/mobile |
| S-02 | Citizen registration | Draft, property details, document upload, submit, status tracking |
| S-03 | Survey assignment | Officer review queue, surveyor assignment, instructions, task lifecycle |
| S-04 | Offline surveyor workflow | GPS capture, polygon build, photos, notes, encrypted local store, outbox sync |
| S-05 | Server-side GIS validation | Validity, area, perimeter, overlap, duplicate, adjacency, district containment |
| S-06 | Officer review & decision | Map review, overlap report, request correction, approve, reject |
| S-07 | Ownership registration | Parcel registration, ownership interest, ownership history, audit |
| S-08 | Blockchain anchoring | Fabric dev network, chaincode, hash-only anchors, persisted tx references |
| S-09 | Certificates | Watermarked PDF with QR and mandatory disclaimer |
| S-10 | Public verification | QR / certificate number / parcel ID lookup returning VALID, INVALID, REVOKED, SUPERSEDED, SUSPENDED, with a minimised projection and the owner's name masked by default |
| S-11 | Ownership transfer | Request, checks, officer approval, close-and-open ownership, ledger event, new certificate, supersession |
| S-12 | Administration | User/role/district management, system records, ledger browser |
| S-13 | Audit trail | Append-only log of all required events |
| S-14 | Lightweight reporting | Counters only |
| S-15 | Seed/demo dataset | Per master prompt §14, all records synthetic, geography limited to Western Area Urban and Western Area Rural |

---

## 2. Out of scope

Deferred, with reasons, in `PR1-M0-PLANNING.md` §3. Summary:

**Platform/ops:** Kubernetes, HA/multi-region, cloud IaC, backup/DR, observability stack,
load and penetration testing, full CI/CD.

**Functional:** real institutional integrations (OARG, MLHCP, NRA, ECSL, NCRA), identity
verification against civil registration, payments and fees, mortgages/leases/caveats
lifecycle, dispute resolution, customary and family tenure workflows, subdivision and
amalgamation, legacy record migration, cadastral map production, survey-instrument
integration, real SMS/email/push delivery, localisation beyond English, open-data portal,
offline web portal, biometrics.

**Prohibited (not merely deferred):** Flutter or separate native apps, text coordinate
storage, Ethereum or public chains, faked ledger responses, on-chain personal data,
hard-coded secrets, claims of legal validity.

---

## 3. Acceptance criteria

39 criteria, listed in `PR1-M0-PLANNING.md` §19. PR1 is not accepted until all pass on a
clean environment.

## 3a. Milestone status

| Milestone | Status |
|---|---|
| PR1-M0 Planning & readiness | Approved (CRS correction applied) |
| PR1-M1 Foundation | **COMPLETE — corrective verification passed.** Originally reported complete at 27/27 stack checks; reopened when the secret audit found `.gitignore` existed but `git init` had never been run, so nothing was actually ignored. Git initialised and the ignore rules proven by `git-ignore-audit.ps1` (28 checks) |
| PR1-M2 Authentication & roles | **COMPLETE** — final verified baseline `25d4c1af9be782beaa4427d6d29011cccca6fbbc`; Android/iOS physical/native validation **PENDING** (`IOS DEVICE VALIDATION PENDING`), non-blocking under ADR-0011 |
| PR1-M3 Database & GIS foundation | **COMPLETE** — verified baseline `f8f25c43703a99091868bad8d59469a6b6bd7101`; M4 is the next approved milestone |
| PR1-M4 Citizen registration | **COMPLETE** — verified citizen-owned `DRAFT` / `READY_FOR_SUBMISSION` / `SUBMITTED` workflow, private documents, optimistic concurrency, idempotent submit and M4 BOLA controls. No final parcel, ownership, certificate, survey assignment or Fabric action is created |
| PR1-M5 Surveyor offline field workflow | **COMPLETE** — verified assigned-survey download, encrypted SQLCipher store, explicit GNSS capture, local boundary sketch, durable point/photo/submit outbox, server-side PostGIS submission and idempotent private evidence replay; stops at `SUBMITTED_FOR_REVIEW`. Native device runs remain `ANDROID NATIVE FIELD VALIDATION PENDING` / `IOS DEVICE VALIDATION PENDING`; live camera capture deferred. See `PR1-M5-COMPLETION.md` |
| PR1-M6 Officer review & registration | **COMPLETE.** Covers S-03 (review queue, server-side assignment guard), S-06 (map review, overlap report, accept / request correction / reject) and the registration part of S-07 (atomic decision, `REGISTERED` parcel, initial ownership, history, audit for the officer surface). Prototype records only, `NOT_ANCHORED`; no Fabric, certificate, QR or transfer. See `PR1-M6-WORKFLOW.md` and `PR1-M6-COMPLETION.md` |
| PR1-M7 Blockchain anchoring | **COMPLETE.** Covers S-08 for registrations: real **development** Fabric network (two synthetic orgs, single Raft orderer, `landchannel`; no production HA/CA/HSM), `landregistry` chaincode, internal gateway adapter (ADR-0015, Accepted), immutable canonical snapshot, hash-only anchors, durable worker with reconciliation, verification (`MATCH` / `MISMATCH` / `NOT_ANCHORED` / `LEDGER_UNAVAILABLE` / `ANCHOR_NOT_FOUND`). Certificate (M8) and transfer (M9) anchoring not started. See `docs/blockchain/M7-WORKFLOW.md` and `PR1-M7-COMPLETION.md` |

### PR1-M1 corrective note

The Git foundation was a stated M1 deliverable. `.gitignore` and `.gitattributes` were
written, but the workspace was never initialised as a repository, so `.env` was not in
fact protected — there was no repository to ignore it. This was found by the PR1-M2
secret audit, not by M1 verification, which is itself the lesson: a file's existence is
not evidence that its rule functions.

Corrected in PR1-M2 by initialising the repository and adding
`infrastructure/scripts/git-ignore-audit.ps1`, which proves the behaviour — including that
`.env.example` is *not* ignored despite matching a negation rule, a case where
`git check-ignore`'s exit code alone is misleading.

---

## 4. Scope change log

| Date | Change | Approved by | Reason |
|---|---|---|---|
| 2026-10-08 | Baseline established at PR1-M0 | approver | Initial planning |
| 2026-10-08 | Object store changed from MinIO to **SeaweedFS** (S3-compatible). **Flagged for confirmation** | implementation decision at M1 | MinIO's community edition was archived and its public images withdrawn from Docker Hub and Quay, so it cannot be pulled. The requirement permits "another S3-compatible object storage solution". Access is confined to the S3 API (ADR-0012) |
| 2026-10-08 | Seed geography fixed to **Western Area Urban** and **Western Area Rural** (synthetic boundaries, synthetic parcels) | approver | Keeps PR1 concentrated on the residential lifecycle; avoids nationwide tenure and multi-UTM-zone complexity |
| 2026-10-08 | Public owner-name **masked by default**; configuration flag retained | approver | Privacy-preserving default pending legal/privacy validation (ADR-0010) |
| 2026-10-08 | Certificate issuing authority fixed to **SL-DLRBVP Prototype Registry Authority**; no real-authority branding | approver | Prevents a prototype certificate appearing officially issued (ADR-0007) |
| 2026-10-08 | M5 hands-on device validation is **Android**; iOS parity maintained in code and config, labelled `IOS DEVICE VALIDATION PENDING` until a real iOS build and smoke test | approver | Unblocks the highest-risk milestone without making the app Android-only (ADR-0011) |
| 2026-10-08 | PR1 measurement CRS corrected **EPSG:32629 → EPSG:32628**; national CRS strategy deferred to ADR-0009 | approver | Western Area lies in UTM zone 28N, not 29N |
| 2026-10-14 | Keycloak realm configuration moved to an explicit post-import reconciling provisioner; `fullScopeAllowed` disabled with least-privilege role scope mappings | approver | Realm import alone did not produce the required client-scope links, and did so silently (ADR-0013) |
| 2026-10-14 | `identity_usable` added as a required readiness dependency | approver | A structurally healthy Keycloak was functionally unusable; container health is insufficient evidence |
| 2026-10-14 | PR1-M1 reopened and corrected for the Git/secrets foundation | approver | `.gitignore` existed but the workspace was not a Git repository |
| 2026-10-21 | Ruff formatting made a required gate (`ruff format --check` and `ruff check`, separate; format target 100, E501 hard limit 120) | approver | "Format pass" needed an exact executable meaning (`AGENTS.md` §6.1) |
| 2026-10-21 | Canonical health entry point moved to `pnpm health` → `infrastructure/scripts/health_check.py` (Python standard library); PowerShell kept only as a Windows wrapper | approver | Repository health must not require PowerShell on Linux, WSL or macOS |
| 2026-10-21 | Process-local (`globalThis`) web session store accepted as a **PR1 limitation**, single-process deployment only | approver | Fixes duplicate stores across Next.js server bundles; not production-ready |
| 2026-10-21 | M3 retains ADR-0002 `MultiPolygon` storage for parcels; single Polygon survey/submission geometry is promoted with `ST_Multi`, and active parcel interior overlap is forbidden while boundary touches remain allowed | approver (M3 directive) | Preserves approved canonical storage while keeping the PR1 field workflow single-part; spatial facts are not legal determinations |
| 2026-10-21 | M3 schema is Alembic-only; Compose runs `db-migrate` and synthetic `db-seed` one-shots before API startup; readiness verifies the expected revision | approver (M3 directive) | Prevents schema/image drift and manual database mutation |
| 2026-10-23 | Commit `42355c7` (external `ours` merge of an unrelated history) kept as a history-reconciliation marker only; no history rewrite; foreign code not adopted | project owner | See `docs/development/REPOSITORY-HISTORY.md` |
| 2026-10-24 | M6: "approved for registration" is not a resting state (approval and registration are one transaction); initial ownership is single-applicant only; `district_admin` views but does not decide; district scoping not enforced in PR1 | approver (PR1-M6 closure, ADR-0014) | Keeps the register consistent; M4 records one applicant; no officer–district assignment exists in PR1 |
