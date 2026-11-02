# AGENTS.md — Working rules for SL-DLRBVP PR1

Binding rules for every contributor, human or AI, working on this repository.

---

## 1. Project identity

Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP),
Prototype Release 1 (PR1). All work is part of one continuous project. Requirements
baseline: `SL-DLRBVP_PR1_Master_AI_Development_Prompt.md`. Elaborated plan:
`docs/prototype/PR1-M0-PLANNING.md`.

**PR2 (Final Prototype)** is in progress. Requirements baseline:
`SL-DLRBVP_PR2_Master_AI_Development_Prompt.md`; plan `docs/prototype/PR2-M0-PLANNING.md`
(milestone order §12); scope `docs/prototype/PR2-SCOPE.md`. PR2-M0 and PR2-M1 are
COMPLETE. PR2-M2 (landholding groups and rights registry) is COMPLETE AND FROZEN. PR2-M3
(survey QA and advanced GIS) was CLOSED by the owner on 2026-11-02 (increment 1
`14e4ebd`, increment 2 `e3e9d83`, C-7 baseline `128fe9f`, cleanup `5003742`, SHA record
`9837876`; report `PR2-M3-COMPLETION.md`). PR2-M4 (workflow, tasks and maker-checker) is
authorized for increments M4-0 and M4-A only (2026-11-02); every later increment needs
the owner's review of the previous report. ADR-0018, ADR-0019, ADR-0020 (within its
PR2-M2 boundaries), ADR-0021 (Option A), ADR-0022 (Option A, with its acceptance
clarifications and implementation log L-1 … L-9), ADR-0023 (with clarifications A-1 …
A-19, P-1 … P-9) and ADR-0026 (storage narrowed) are Accepted; ADR-0029 (PR2-M1, PR2-M2,
PR2-M3 slices and the PR2-M4 staff timeline and `case_id`), ADR-0027 (in-app outbox) and
ADR-0030 (maker-checker part) are partially accepted. The other PR2 ADRs remain Proposed,
and the rules and locked decisions below apply unchanged until an ADR amends them.

**Workflow (PR2-M4, ADR-0023):** transitions, guards and effects are defined in code (the
registry `app/workflow/`, from increment M4-A); only permitted values are configurable and administrators never define
transition graphs. The PostgreSQL transition guards stay and are widened in the same
migration as any new state. `boundary.correction` and `config.change` maker-checker are
mandatory and never switchable; the survey QA gate is not a setting. Never execute or
apply a boundary correction in PR2-M4 (ADR-0022 OI-2). M4 corrections are CLERICAL and
RIGHTS_HOLDER only: clerical never changes a certificate snapshot or an anchor payload,
rights-holder never touches an OWNERSHIP right. PR2-M4 migrations start at
`0017_pr2m4_*` and refuse downgrade.

**Survey QA (PR2-M3, ADR-0022 C-4/C-5):** a survey reaches registry acceptance only from
`QA_APPROVED`; the assigned surveyor never QAs their own survey (enforced in the service
and by PostgreSQL); `PR1_PRE_QA` is a separate legacy marker and never a QA approval;
a REGISTERED parcel never changes status or geometry in place. Never let a
boundary-correction proposal change registered geometry or reach an applied state: its
states are REQUESTED, UNDER_REVIEW, REJECTED and WITHDRAWN only, no capability approves
or applies a proposal (the `correction:approve` planned for M4-F covers CLERICAL and
RIGHTS_HOLDER corrections only, ADR-0023 P-6), and `parcel_geometry_versions` accepts
rows only from the parcel trigger. A resurvey case is parcel-only (never fabricate an application) and a case
survey is never a registration basis. A legacy QA review is a separate append-only record;
never update a survey or its `survey_reviews` history to "fix" a legacy acceptance.

**Rights register (PR2-M2, ADR-0021):** `ownership_interests` stays the PR1 ownership model
and is never replaced; each interest has exactly one `OWNERSHIP` row in `land_rights`,
written by the database in the PR1 transaction. Never register or end `OWNERSHIP` through
the register, never change certificate snapshots or ledger payloads for it, and never
treat a recorded restriction as blocking (that is PR2-M5) or a consent record as a count.

PR2 milestones follow §5 plus the commit governance in the PR2 prompt §58.

**Roles (PR2-M1, ADR-0018):** six authenticated realm roles — `citizen`, `surveyor`,
`land_officer`, `district_admin`, `legal_finance_compliance`, `national_admin`; public
access is the absence of authentication. Never authorise by role alone: permissions come
from the role baseline through an ACTIVE membership and ACTIVE jurisdiction scope, plus
grants inside the role ceiling, all read from PostgreSQL per request (`app/authz/`).
Every new staff endpoint uses `app.authz.guards.permission_guard` (or checks jurisdiction
in the service for body-addressed records) and filters lists in SQL.

---

## 2. Prototype rules (non-negotiable)

1. Never claim the system legally registers land or issues binding Sierra Leone titles.
2. Mark every legal or institutional uncertainty as **LEGAL VALIDATION REQUIRED**. Never
   invent a legal requirement.
3. Use synthetic data only. Real personal data must never enter this system.
4. Every certificate prominently carries **"PROTOTYPE — NOT A LEGALLY BINDING LAND
   TITLE"**, a watermark, and the issuing-authority label
   **"SL-DLRBVP Prototype Registry Authority"**. Never use the name or branding of the
   National Land Commission, the Ministry of Lands, the Government of Sierra Leone or any
   other real authority in a way that could imply official issuance.
5. Public verification masks the owner's name server-side by default and returns only the
   minimised projection in ADR-0010. Never widen public disclosure without an approved
   policy change.
6. Mobile: Android is the PR1 hands-on validation platform, but the app stays one shared
   cross-platform codebase. No Android-only business logic. Check every mobile dependency
   for Android **and** iOS before adding it. Maintain iOS configuration. Label anything
   untested on iOS **`IOS DEVICE VALIDATION PENDING`** (ADR-0011).
7. Never fake a blockchain transaction, a validation result, or any other
   backend behaviour. If something cannot be implemented, report it as not implemented.

---

## 3. Locked decisions — never change silently

| Area | Locked choice | Reference |
|---|---|---|
| Mobile | One React Native + TypeScript app, Android + iOS | ADR-0001 |
| Web | Next.js + React + TypeScript | ARCHITECTURE.md |
| Backend | Python + FastAPI, routers → services → repositories | ADR-0006 |
| Database | PostgreSQL + PostGIS, geometry columns, SRID 4326; PR1 measurement in EPSG:32628 (UTM 28N, configurable) | ADR-0002, ADR-0009 |
| Blockchain | Hyperledger Fabric, 2 orgs, hash-only anchoring | ADR-0003 |
| Offline store | SQLite + SQLCipher via OP-SQLite, custom outbox | ADR-0004 |
| Identity | Keycloak OIDC, web BFF session, mobile PKCE | ADR-0005 |
| Object storage | S3-compatible, accessed **only** via the S3 API. SeaweedFS in PR1 (MinIO archived) | ADR-0012 |
| Certificates | WeasyPrint HTML→PDF, canonical JSON hashing with `hash_version`, prototype authority label | ADR-0007 |
| Public disclosure | Minimised public projection, owner name masked by default, separate public/authenticated schemas | ADR-0010 |
| Mobile validation | Android hands-on for PR1, maintained iOS parity, `IOS DEVICE VALIDATION PENDING` labelling | ADR-0011 |
| Seed geography | Western Area Urban + Western Area Rural, synthetic boundaries | PR1-SCOPE |
| Repository layout and naming | Monorepo per `docs/architecture/adr/ADR-0008` | ADR-0008 |
| Infrastructure | Docker + Docker Compose. No Kubernetes in PR1 | — |

Changing any of these requires a new ADR **before** implementation, plus approval.

---

## 4. Prohibited

Flutter · separate native apps · text coordinate storage · Ethereum, Solidity, NFTs,
tokens · simulated ledger responses · personal data on-chain · client-side overlap or
validity logic · skipping authentication or authorisation · skipping ownership history ·
hard-coded secrets · committed credentials · Kubernetes · unnecessary microservices ·
undocumented architecture changes.

---

## 5. Milestone workflow

Work one milestone at a time, in the order in `PR1-M0-PLANNING.md` §18. For each
milestone:

1. Review existing project files first.
2. Preserve previous architectural decisions.
3. State the milestone objective.
4. List the files to create and change.
5. Implement.
6. Run builds and tests where tooling allows.
7. Fix every error before moving on.
8. Update the affected source-of-truth documents in the same change.
9. Add an ADR if any decision was taken.
10. Report completion: what was built, what was verified, what was not verified, new risks.
11. Stop and wait for approval before the next milestone.

### 5.1 Mandatory end-of-execution rundown

**Every execution ends with a rundown. No exceptions, including partial or
interrupted work.**

State plainly:

| Section | Content |
|---|---|
| Done and verified | What was built, and the evidence (counts, exit codes, named checks) |
| Not verified | What was built but not proven, and why |
| Blocked / outstanding | What remains, and what it is waiting on |
| Findings | Defects discovered, including ones in my own earlier work |
| Next action | The single next step |

Rules for the rundown:

- Never present a passing command as proof of a requirement it does not cover.
- Never imply native, device, legal or production validation that has not occurred.
- Name the gap when something was reported complete and later found incomplete.
- Keep it proportional: a short execution gets a short rundown.

---

## 6. Definition of Done — per task

Compiles and type-checks · lint and format pass (exact commands in §6.1) · input validated · errors handled and
sanitised · server-side authorisation enforced on new endpoints · audit events written for
state changes · tests for the happy path and at least one failure path · no secrets or
real personal data · naming conventions followed · no duplicated business logic.

Full milestone and release-level definitions: `PR1-M0-PLANNING.md` §22.

### 6.1 Exact meaning of "compiles", "lint pass" and "format pass"

Each is a set of commands that must all **exit 0**. A gate is not passed by reasoning
about the code, by a partial run, or by a run against a stale container image.

| Area | Gate | Command (exit 0 required) |
|---|---|---|
| API | **format pass** | `docker compose --profile core exec api python -m ruff format --check .` |
| API | **lint pass** | `docker compose --profile core exec api python -m ruff check .` |
| API | tests | `docker compose --profile core exec api python -m pytest -q` (plus the integration run in `SETUP.md` §4a) |
| Web | typecheck / lint / build | `pnpm --filter @sl-dlrbvp/web typecheck` · `lint` · `build` |
| Mobile | typecheck / lint / tests | `pnpm --filter @sl-dlrbvp/mobile typecheck` · `lint` · `test` |
| Repository | health | `pnpm health` (cross-platform, Python standard library; no PowerShell required) |

Ruff rules, configured in `apps/api/pyproject.toml`:

- `ruff format --check` and `ruff check` are **separate, both required** gates. Neither
  substitutes for the other.
- Formatter target line length is **100** (`[tool.ruff] line-length`).
- The hard pycodestyle maximum is **120** (`[tool.ruff.lint.pycodestyle] max-line-length`),
  enforced as E501. The gap exists because the formatter cannot always break a line (for
  example one carrying a trailing `# type: ignore[...]`); a single limit made the two gates
  contradict each other.
- The API image bakes the source in at build time. Rebuild it
  (`docker compose --profile core up -d --build api`) before running these gates, or the
  result describes an older tree.
- Do not mass-reformat in the same change as behavioural edits without saying so; run
  `ruff format`, inspect the diff, then run both gates.

---

## 7. Code conventions

| Concern | Convention |
|---|---|
| Python | `snake_case`, type hints everywhere, Ruff, Pydantic v2, SQLAlchemy 2.x style |
| TypeScript | `camelCase` values, `PascalCase` types and components, strict mode, no `any` |
| Database | `snake_case` plural tables, `uuid` PKs, `timestamptz`, declared FKs |
| API | `/api/v1`, kebab-case resources, `camelCase` JSON, envelope errors with correlation IDs |
| Directories | kebab-case |
| Shared code | Only `packages/*` may be imported by more than one app |
| Secrets | Environment variables only; update `.env.example` with placeholders |
| Commits | Imperative mood, scoped prefix (`api:`, `web:`, `mobile:`, `chaincode:`, `docs:`) |

---

## 8. Source-of-truth documents

Keep current: `README.md`, `AGENTS.md`, `docs/prototype/PR1-SCOPE.md`,
`docs/architecture/ARCHITECTURE.md`, `docs/architecture/adr/`,
`docs/database/DATABASE.md`, `docs/api/API.md`, `docs/blockchain/BLOCKCHAIN.md`,
`docs/security/SECURITY.md`, `docs/prototype/DEMO-GUIDE.md`.

A code change that makes one of these wrong is incomplete until the document is updated.
