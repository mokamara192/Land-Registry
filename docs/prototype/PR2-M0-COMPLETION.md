# PR2-M0 completion report — Planning, Requirements & Baseline Freeze

**Status: PR2-M0 — PLANNING DELIVERED, AWAITING APPROVAL.** No PR2 code was written. PR2-M1
does not start until explicit approval.

> **PROTOTYPE.** Planning documents only. Nothing here registers land, creates a legal
> title or claims production readiness, legal authority or government approval. Legal
> and institutional questions: **LEGAL VALIDATION REQUIRED**
> ([PR2-M0-PLANNING.md](PR2-M0-PLANNING.md) §17).

## Baseline commit

PR2-M0 baseline: **`30aea09bdeea68046702a5c43ebfe59137257cda`** (recorded after approval of
`docs: complete PR2 M0 planning and baseline freeze`, in a separate documentation-only
commit, because a commit cannot contain its own SHA).

Starting point: HEAD `c6cfc052434628987529ca34719a8f29ecd83b00` ("Final Prototype 1") on
`main`, equal to `origin/main`, tree clean.

## 1. Objective

Verify and freeze the PR1 baseline, then plan PR2: scope, six-role permission model,
jurisdiction model, requirements, data-model, architecture and threat-model deltas,
workflow architecture, ADR proposals, milestone plan, risk register, acceptance criteria
and test strategy (prompt §52 PR2-M0, §65 steps 1–20).

## 2. Delivered

| File | Status |
|---|---|
| `docs/prototype/PR2-M0-PLANNING.md` | New |
| `docs/prototype/PR2-SCOPE.md` | New |
| `docs/prototype/PR2-ROLE-PERMISSION-MATRIX.md` | New |
| `docs/prototype/PR2-WORKFLOW-CATALOGUE.md` | New |
| `docs/prototype/PR2-LIMITATIONS.md` | New (seed) |
| `docs/prototype/PR2-M0-COMPLETION.md` | New (this report) |
| `docs/architecture/adr/ADR-0018` … `ADR-0030` (13 files) | New, status **Proposed** |
| `docs/architecture/adr/README.md` | ADR index: 13 Proposed entries |
| `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md` | New: the PR2 requirements as given, stored next to the PR1 prompt |
| `README.md` | PR2-M0 status row; PR2 documents in the documentation table |
| `AGENTS.md` | §1 pointer to the PR2 baseline; states that PR1 rules and locked decisions apply unchanged until approval |

Coverage of prompt §65:

| Step | Where |
|---|---|
| 1–8 Repository, PR1 state, HEAD, migration head, Fabric version, chaincode version/sequence, uncommitted changes, source-of-truth documents | Planning §2 |
| 9 Feature map | Planning §3 |
| 10 Scope | PR2-SCOPE.md |
| 11 Six-role permission matrix | PR2-ROLE-PERMISSION-MATRIX.md |
| 12 Jurisdiction model | Planning §5, ADR-0019 |
| 13 Data-model delta | Planning §7 |
| 14 Workflow architecture | Planning §9, PR2-WORKFLOW-CATALOGUE.md, ADR-0023 |
| 15 ADRs | Planning §11, ADR-0018 … 0030 |
| 16 Milestone plan | Planning §12 |
| 17 Risk register | Planning §13 |
| 18 Acceptance criteria | Planning §14 (AC2-01 … AC2-40) |
| 19 Test strategy | Planning §15 |
| 20 Completion report | This file |

Prompt §52 also lists requirements, architecture delta and threat-model delta: Planning
§6, §8 and §10.

## 3. Verification evidence (read-only, 2026-10-26)

Evidence in `C:\sl-dlrbvp-m5-results\pr2m0-probe.txt` … `pr2m0-probe4.txt`,
`pr2m0-webchecks.out` (outside Git).

| Check | Result |
|---|---|
| HEAD / origin / ahead-behind | `c6cfc05` / `c6cfc05` / 0 0 |
| Working tree, stash, tags | clean, none, none |
| `.env` tracked | no (exit 1); ignored by `.gitignore:5` |
| Alembic current = heads | `0012_m9_ownership_transfers` |
| Fabric peer / orderer | 2.5.16 |
| Chaincode committed | `landregistry` 1.2.0, sequence 3, both organisations approved |
| Ledger height | 404 on both peers, same hash |
| API readiness | `ready`, all six checks `up` |
| Health (`--fabric`) | 48/48 |
| Integrity check | 30/30 |
| Ledger scan | 0 failing (registrations 70, certificates 46, transfers 16) |
| `ruff format --check .` / `ruff check .` | exit 0 / exit 0 |
| Secret audit | 52/52 |
| Git-ignore audit | 40/40 |
| Web release checks | 51/51 (F3) |
| Planning documents | Links, file set and audits re-checked after writing (§3a) |

### 3a. Document checks

Re-run after the documents were written (`pr2m0-final.txt`, `pr2m0-ps.txt`):

| Check | Result |
|---|---|
| Relative Markdown links in the 22 new and changed Markdown files | 120 checked, **0 broken** |
| `git status` | exactly the §2 set: 3 modified (`AGENTS.md`, `README.md`, ADR index), 20 new; nothing staged; HEAD still `c6cfc05` |
| Secret audit | **52/52** |
| Git-ignore audit | **40/40** |

This report was edited after these checks to record their results and the regression
below.

### 3b. Targeted regression of the frozen PR1 baseline `c6cfc05`

Requested at the PR2-M0 review. Run 2026-10-26 06:47:58 → 06:57:02 UTC on HEAD `c6cfc05`;
the working tree differed from it only by the PR2-M0 Markdown files, so every code path
tested is the committed one. Evidence: `pr2m0-regress.log`, `pr2m0-*.out`,
`pr2m0-vert.xml`, `pr2m0-a11y-detail2.txt` (outside Git).

Scope: what `c6cfc05` changed, which is the web portal, the `sl-dlrbvp` Keycloak login
theme, the provisioner's theme and base-URL reconciliation, and the Compose theme mount.
The PR1 end-to-end release proof was added as the cross-cutting regression.

| Gate | Command / harness | Result |
|---|---|---|
| Web typecheck / lint / build | `pnpm --filter @sl-dlrbvp/web typecheck` · `lint` · `build` | exit 0 / 0 / 0 |
| Web image rebuilt from the tree and redeployed (closes F6) | `docker compose --profile core build web`; `up -d --no-deps --force-recreate web` | exit 0 / 0; image created 06:53:29 UTC; container `healthy` |
| Keycloak provisioner idempotency | `keycloak-init` ×2 | exit 0 / 0; `changes applied: 0` both runs; "Keycloak provisioning verified" |
| Login theme, role landing, portal pages | `.m7-results/ui-roles.py` (real OIDC form) | **0 failures** (41 checks): each of the 5 roles lands on its workspace or `/not-authorised`; themed page carries the prototype disclaimer and authority label and no real-authority name; mobile client themed; wrong password re-renders the themed form |
| Web release checks (headers + automated a11y), with a known certificate | `web_release_checks.py all --public-id … --certificate-number SLP-2026-JRQ3-AW98` | **53/53** PASS |
| Officer detail-page accessibility, deterministic (closes the F3 coverage gap) | `.m7-results/pr2m0-a11y-detail.py` | First run exit 1: **harness defect** (it searched only the default transfer queue, which lists open transfers, and looked for certificate links on application pages). Fixed discovery, re-run: **5/5** page kinds PASS (applications, transfers, surveys, parcels, certificates) |
| Browser OIDC E2E | `web-auth-e2e.ps1` | **48/48** |
| Officer portal E2E | `web-officer-e2e.ps1` | **103/103** (incl. transfer `TRF-2026-T6W1-Z7DP` anchored at block 408, supersession and replacement) |
| PR1 36-step release proof and failure demonstrations | `tests/integration/test_m10_release_vertical.py` (real Keycloak, PostGIS, S3, Fabric) | **7/7** passed, 0 failures, 0 errors, 0 skipped (JUnit), 44.7 s |
| Health after the run | `health_check.py --fabric` | **48/48** |
| Integrity after the run | `app.ops.integrity_check` | **30/30** |
| Ledger consistency after the run | `app.ops.ledger_scan` | 0 failing: registrations MATCH 75; certificates MATCH 22, REVOKED 14, SUPERSEDED 19; transfers MATCH 19 |
| Working tree after the run | `git status` | only the PR2-M0 document set |

Not covered by this regression, and why: the full API unit (430) and integration (449)
suites, the Fabric outage/restart scenarios and the mobile gates. `c6cfc05` changes no file
under `apps/api`, `apps/mobile` or `blockchain/`; their last results are the PR1-M10
record. The E2E runs and the release proof added synthetic records to the development
database, as they do at every run.

## 4. Findings

| # | Finding | Severity | Action |
|---|---|---|---|
| F1 | **Unexpected repository history (prompt §59).** HEAD moved to `c6cfc05` "Final Prototype 1", a commit not made by the agent and already pushed. It holds the post-M10 UI redesign, Keycloak login theme and the documentation from the previous session (47 files). The planned M10 closure commit was never made, `PR1-M10-COMPLETION.md` still contains `PENDING-M10-BASELINE-SHA`, and the message does not follow the AGENTS.md §7 prefix convention | Governance | Reported; nothing rewritten. Freeze proposal D-08 |
| F2 | My own probe defect: `peer lifecycle chaincode querycommitted` run directly in the peer container failed the channel Writers ACL (wrong identity). The supported read-only `fabric_network.py status` returned the committed definition | Harness only | Used the supported command |
| F3 | The release crawl in `web_release_checks.py` follows the first matching links. After my redesign it opens two application detail pages and no longer reaches `/officer/surveys/<id>` or `/officer/parcels/<id>`, so those pages left the release check (51 checks without certificate arguments, 53 with them; the totals also depend on the arguments). A side effect of my earlier UI work | Low (coverage) | Covered for `c6cfc05` by the deterministic harness in §3b (5/5 page kinds pass). The repository crawl itself is fixed at the start of PR2-M1 (R-20); no code changed in M0 |
| F4 | PR1-SCOPE S-12 lists "user/role/district management", but no API endpoint checks `user:manage`, `role:manage` or `district:manage` and there are no admin pages for them. PR1-LIMITATIONS records only the missing district scoping | Documentation gap in the PR1 record | Recorded in PR2-LIMITATIONS §1; delivered by PR2-M1 |
| F5 | PR1 "six roles" means five realm roles plus the public user; PR2 means six authenticated roles plus public. One new realm role is needed | Clarification | Matrix §2, ADR-0018 |
| F6 | The web image running at inspection was built at 01:19 UTC, before the commit (02:39 UTC), so it was not proven to match the committed tree. The API image is unaffected: `c6cfc05` changes no `apps/api` file | Low | **Closed:** rebuilt from the tree and redeployed in §3b; all web gates passed on the rebuilt image |
| F8 | My own harness defect: the first deterministic detail-page run reported 2 failures because its link discovery was incomplete, not because a page failed | Harness only | Discovery fixed and re-run (§3b) |
| F7 | Only one synthetic land officer exists, so jurisdiction isolation and maker-checker cannot be shown with current users | Planning | New synthetic users in PR2-M1 (R-16) |

## 5. Rundown

**Done and verified**

- The PR1 baseline was inspected and verified read-only:
  - HEAD `c6cfc05` = `origin/main`, tree clean;
  - migration head `0012`;
  - Fabric 2.5.16, chaincode 1.2.0 sequence 3, height 404 on both peers.
- Gates on that baseline: health 48/48, integrity 30/30, ledger scan 0 failing, ruff
  format and check exit 0, secret audit 52/52, git-ignore audit 40/40, web checks 51/51.
- Targeted regression of `c6cfc05` (§3b), all passing:
  - web typecheck, lint and build; web image rebuilt from the tree and redeployed;
  - Keycloak reconcile twice with `changes applied: 0`; theme and role-landing checks;
  - web release checks 53/53; detail-page accessibility 5/5 page kinds;
  - browser OIDC E2E 48/48; officer E2E 103/103;
  - PR1 36-step release proof 7/7;
  - afterwards health 48/48, integrity 30/30, ledger scan 0 failing.
- All PR2-M0 planning outputs are written: 6 prototype documents, 13 Proposed ADRs, the ADR
  index, README and AGENTS.md pointers, and the stored PR2 prompt.

**Not verified**

- Nothing in the plan is implemented, so no PR2 behaviour is proven.
- Not re-run at M0, because `c6cfc05` changes no API, mobile or blockchain file:
  - the full API unit and integration suites;
  - the Fabric outage scenarios;
  - mobile typecheck, lint, Jest and bundles.
- Feasibility of the milestone sizes is an estimate.
- Legal and institutional assumptions are unvalidated. That includes how Western Area
  administrative units are classified (**LEGAL VALIDATION REQUIRED**).
- Mobile native validation is still pending on both Android and iOS.

**Blocked / outstanding**

- Approval of the plan and of decisions D-01 to D-13 (Planning §16), in particular:
  - D-08, the baseline freeze for `c6cfc05` and the missing M10 SHA record;
  - D-10, the Android toolchain installation.
- Commits: the baseline commit and the SHA-record commit are made after the regression;
  nothing is pushed unless requested.
- Accepting ADR-0018, ADR-0019 and ADR-0029 before PR2-M1.

**Findings**

- F1–F8 above.
- F2, F3 and F8 come from my own work:
  - F2 and F8 are harness defects.
  - F3 is accessibility-crawl coverage lost after my UI redesign.
- F6 is closed.

**Next action**

- Your formal PR2-M0 closure and the decisions in Planning §16, then authorisation of
  PR2-M1. PR2-M1 does not start before that.
