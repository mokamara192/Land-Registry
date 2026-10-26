# PR2-M1 — Identity, Permissions & Jurisdiction: completion report

**Status:** Implemented and verified on the local stack; **approved for baseline closure**
(2026-10-26). Not pushed. PR2-M2 not started and not authorised.
**PR2-M1 baseline commit:** `d565d426b0f2a5845ac8b4a3f784f07602f06472`
**Base (parent of the baseline):** `main` at `5f5adba0292482a864576d764b11b276cb3ceb21`
(docs-only PR1 M10 SHA correction on top of the PR2-M0 record `3008355` / baseline
`30aea09`).
**Decisions:** ADR-0018 (Accepted), ADR-0019 (Accepted), ADR-0029 (PR2-M1 audit part
Accepted; rest Proposed).

> **PROTOTYPE.** Every organization, account, membership, jurisdiction and grant is
> synthetic. Which real office may exercise which power: **LEGAL VALIDATION REQUIRED.**
> Nothing here registers land or issues a binding title.

---

## 1. Pre-implementation steps (as authorised)

| Step | Result |
|---|---|
| PR1 M10 baseline correction (docs only) | Commit `5f5adba` ("docs: record PR1 M10 baseline SHA"): records `a8d25db` as the M10 baseline and `c6cfc05` as the PR1 final baseline. Only a staged-diff JWT scan ran before that commit; the secret and git-ignore audits were **not** run for it (they ran for the M1 tree, §6) |
| ADR-0018 | Wording matched the approved six-role + granular-permission model. **Accepted**, with an "Acceptance clarifications (PR2-M1)" section |
| ADR-0019 | Wording matched the approved organization/jurisdiction model. **Accepted**, with clarifications |
| ADR-0029 | **Partially Accepted**: audit context columns, append-only rule, scoped audit read API. Timeline, `case_id`, session/IP hashes and export stay **Proposed** |
| Deterministic accessibility crawl (first M1 technical task) | `infrastructure/scripts/web_release_checks.py` now opens one detail page of every kind deterministically (APPROVED/REJECTED transfer listings, certificate links from parcel/transfer pages) and FAILS, not skips, when a kind is missing; crawl extended to the access and compliance pages |

## 2. Implementation summary

Model: **User → Role → Permissions → Organization → Jurisdiction → Resource/Case**. Access
is never authorised by role alone.

| Area | What was built |
|---|---|
| Permission catalogue | `apps/api/app/services/authorization.py`: six roles; `ROLE_BASELINE`, `ROLE_GRANTABLE`, `ROLE_CEILING`; 16 new permissions (identity administration, legal/finance/compliance modules). PR1 `resource:action` values unchanged. Final approval powers (`application:approve`, `parcel:register`, `ownership:register`, `transfer:approve`) are land-officer GRANTS |
| Authorization context | `apps/api/app/authz/`: `compute_context` (pure), `load_context` (per request, PostgreSQL), `ScopeSet` coverage, `scope_sql` for SQL filters, `resolver` (resource → district/community/area), audited `permission_guard` |
| Enforcement | Every staff route (`/officer/*`, `/parcels/*`, officer survey reads, `/certificates/*`, `/officer/transfers/*`, `/blockchain/*`) resolves the addressed record's jurisdiction before the handler: out of scope → 403 `outside_jurisdiction` + `DENIED` audit row; nonexistent (or a citizen's unsubmitted application) → the handler's 404. Queues, counts, the directory, audit search and the registry summary filter inside SQL. Parcel creation and survey assignment check jurisdiction in the service; survey assignment also requires the assignee to hold an active surveyor membership covering the case (422 `surveyor_not_eligible`). Ledger diagnostics need national scope |
| Account state | `user_accounts` row created on the first authenticated request; `DISABLED` removes every permission on the next request whatever the token says |
| Administration API | `apps/api/app/api/v1/routers/access.py` + `services/identity_admin.py`: directory, account detail, register existing Keycloak user, enable/disable, realm-role assign/remove (six-role allowlist), memberships, scopes, grants; reasons required; SoD-4 (no self-administration); district administrators limited to surveyor/land-officer memberships of their own district office |
| Keycloak changes from the API | `apps/api/app/integrations/keycloak_admin.py`, client-credentials token of the confidential service-account client `sl-dlrbvp-admin-service` (realm-management `view-users`, `query-users`, `manage-users` only). No Keycloak credential reaches a browser or device; the master admin is never used by the API |
| Compliance read API | `GET /compliance/audit-events` (scoped, itself audited, no export), `GET /compliance/registry-summary` (scoped counts) |
| `/me` | Adds `accountStatus` and `memberships` (scope labels) |
| Defect fixes found during M1 | (1) `get_principal` opened a DB session before verifying the token, so a 401 needed the database; the token is now verified first and the context loaded in its own session. (2) `app.db.seed` skipped the organizations on an already-seeded database (identity seed created them, so no data was wrong); fixed. (3) Survey assignment now checks jurisdiction before revealing case state; unsubmitted applications keep their PR1 answers |
| Web portal | Permission-based guards from a live `/api/v1/me` (`lib/auth/access.ts`, `guard.ts`, `permissions.ts`); navigation built from permissions; `/portal` routes by permissions; new pages `/access/users`, `/access/users/[id]` (+ form-POST route), `/access/organizations`, `/compliance`, `/compliance/audit`, `/compliance/reports`; `/admin` access panel; reasoned `/not-authorised`; sixth role in labels. Mismatch fixed: survey detail pages admitted `district_admin` although the API requires `survey:review` |
| Mobile | `src/navigation/roleRouting.ts` (pure) used by `RootNavigator`: `legal_finance_compliance` → web-portal notice; disabled account → "Account disabled"; `Principal` gains optional `accountStatus`/`memberships`. One shared codebase; no platform-specific logic |
| Shared types | `packages/shared-types/src/roles.ts`: six roles, labels, `WEB_PORTAL_ROLES` |

## 3. Migration, organizations, Keycloak and seeded users

**Migration** `0013_pr2m1_identity_access` (file `apps/api/migrations/versions/0013_pr2m1_identity_access.py`):
`organizations`, `user_accounts`, `user_memberships`, `membership_scopes`,
`membership_permission_grants` with guard triggers (end/revoke only, no deletes, role ↔
organization type, district office stays inside its district, scope shape and
same-district FKs); audit context columns and indexes; new audit resource types.
Downgrade refused. Details: `docs/database/DATABASE.md` §PR2-M1. The revision id was
shortened during validation: the first id (33 characters) exceeded `alembic_version`'s
`varchar(32)` and failed on a scratch database before any live upgrade.

**Live dev database upgrade** (after scratch validation by the DB suite):

| Item | Value |
|---|---|
| Backup | `pg_dump -Fc`, 1,165,566 bytes, SHA-256 `7fa3bba0…db07e9`, revision `0012_m9_ownership_transfers`, quiesced (outside the repository) |
| Upgrade | `0012_m9_ownership_transfers -> 0013_pr2m1_identity_access` |
| PR1 row counts before → after | districts 2→2, communities 5→5, persons 8→8, citizen_profiles 4→4, registration_applications 402→402, application_documents 269→269, parcels 262→262, ownership_interests 100→100, ownership_history 120→120, surveys 342→342, registration_decisions 110→110, registration_anchors 75→75, certificates 55→55, ownership_transfers 19→19 |
| audit_events | 3,223 → 3,291 (+68 = exactly the identity seed's audited changes) |
| New tables after seeding | organizations 3, user_accounts 13, user_memberships 15, membership_scopes 15, membership_permission_grants 22 |

**Organizations:** `SLP-NR` (national registry), `SLP-DLO-WAU`, `SLP-DLO-WAR` (district
land offices).

**Keycloak provisioner** (run twice): run 1 `changes applied: 25` (role
`legal_finance_compliance`; its scope mapping on web, mobile and test-harness clients;
client `sl-dlrbvp-admin-service` with exactly the three realm-management roles; 9 users
and their roles); run 2 **`changes applied: 0`**. The provisioner verified the service
account can list users (200) and is refused clients (403), and minted a real token for
every synthetic user.

**Identity seed** (`python -m app.ops.identity_seed`, run twice): run 1 68 changes; run 2
**`changes applied: 0`**.

**Seeded synthetic users** (password `KEYCLOAK_DEMO_USER_PASSWORD`; no real personal data):

| User | Role | Membership / scope | Grants |
|---|---|---|---|
| `aminata.citizen`, `ibrahim.citizen` | citizen | none (relationship-scoped); different records | — |
| `musa.surveyor` | surveyor | WAU and WAR offices | — |
| `surveyor.wau` / `surveyor.war` | surveyor | one district each | — |
| `fatmata.officer` | land_officer | WAU and WAR | registrar (approve, parcel/ownership register, transfer approve) |
| `officer.wau` | land_officer | WAU | none |
| `registrar.wau` | land_officer | WAU | registrar |
| `officer.war` | land_officer | WAR | registrar |
| `saidu.district` | district_admin | WAU | — |
| `district.war` | district_admin | WAR | — |
| `lfc.audit` | legal_finance_compliance | WAU | `audit:read`, `report:read`, `compliance:review` |
| `lfc.finance` | legal_finance_compliance | WAU | `fee:assess`, `payment:verify`, `receipt:manage` |
| `admin.national`, `admin.checker` | national_admin | national registry, NATIONAL | — |
| `noroles.test` | none | — | — |

Maker-checker candidates for later milestones: `registrar.wau`/`officer.wau` (WAU),
`fatmata.officer`/`officer.war` (WAR), `admin.national`/`admin.checker` (national).

## 4. Authorization matrix (as enforced)

Full table: `docs/prototype/PR2-ROLE-PERMISSION-MATRIX.md` §7. Required scenarios and
their evidence:

| Scenario | Evidence (all real Keycloak tokens, real PostGIS) |
|---|---|
| Citizen A cannot reach Citizen B's application, documents or transfers | `TestCrossCitizen` (403 `application_forbidden`, the unchanged PR1 contract; transfers 404) |
| District A officer works District A cases, refused District B | `TestCrossDistrictOfficers` (both directions, 403 `outside_jurisdiction`, nonexistent 404, direct write refused, queue/count filtered in SQL, `DENIED` audit row with the resolved district) |
| District A admin cannot administer District B users or cases | `TestDistrictAdministration` (directory filtered, detail 403, end-membership 403, no grants/status/role changes, no scope outside own district, no district_admin membership creation; positive own-district surveyor membership add/end) |
| Surveyor cannot perform land-officer approval | `TestRoleBoundaries::test_surveyor_cannot_perform_land_officer_approval` |
| Land officer cannot perform national-admin operations | `TestRoleBoundaries::test_land_officer_cannot_perform_national_admin_operations` (7 routes) |
| LFC permissions individually enforced | `TestLegalFinanceCompliance` (audit/report need their own grants; never case processing; district-scoped results; grant → 200 → revoke → 403 with the SAME token; ceiling refusals) |
| National access only by explicit permission | `test_national_admin_has_no_case_review_power`, `test_district_scope_never_reaches_national_diagnostics` |
| Missing or malformed jurisdiction fails closed | unit `TestCoverage` (no district → national only; malformed scope rows ignored), DB scope triggers, API malformed-scope 422 |
| Disable/enable applies immediately; SoD-4 | `TestAccountLifecycle` |
| UI route protection agrees with the API; direct calls cannot bypass | `web_m1_access_checks.py`: 10 users × 10 pages, page decision vs API decision, landing, direct POST bypass and CSRF (257/257) |

## 5. Test results (exact counts, final run on the current tree)

| Gate | Result |
|---|---|
| `ruff format --check` / `ruff check` (mounted tree, and in the rebuilt API image) | 159 files formatted, 0 findings; both exit 0 in the image (after §11) |
| API unit + DB suite (`tests --ignore=tests/integration`) | **494 passed, 0 failed, 0 skipped** (after the §11 correction; 484 before it) — includes new `test_pr2m1_authz_unit.py` 34, `tests/db/test_pr2m1_identity.py` 20 and the 10 adjacency-jurisdiction tests in `tests/db/test_gis_validation.py` (50 in that file) |
| API integration suite (live API, real Keycloak/PostGIS/S3/Fabric) | **539 tests: 520 passed, 0 failed, 19 skipped** (after §11; 522 before it) — includes new `test_pr2m1_jurisdiction.py` 51 and `test_pr2m1_adjacency.py` 17 (all passed), updated `test_authorization_matrix.py` 86, `test_authentication.py` 71, `test_token_claims.py` 74, `test_gis_api.py` 66, and the PR1 36-step release vertical 7/7. Skips: 18 phase-driven Fabric outage/crash scenarios (run only by their dedicated harness) and 1 audience test that cannot mint a wrong-audience token on this client (PR1). (The pre-§11 run had a 20th skip: a PR1 placement test whose random location was occupied) |
| Web typecheck / lint / build | exit 0 / 0 / 0 |
| Mobile typecheck / lint / Jest | exit 0 / 0 / **121 passed (12 suites)**, incl. new `roleRouting.test.ts` |
| Mobile Metro release bundles (shared code, not a device run) | Android exit 0 (1,546,150 bytes), iOS exit 0 (1,539,935 bytes); both contain the new routing (`legal_finance_compliance`) |
| Keycloak provisioner ×2 | 25 changes, then **0** |
| Identity seed ×2 | 68 changes, then **0** |
| `web_release_checks.py all` (headers + deterministic a11y crawl incl. new pages) | **62/62** |
| `web_m1_access_checks.py` | **257/257** |
| UI role landing / Keycloak theme (`ui-roles`) | 0 failures |
| Web auth E2E / officer E2E | **48/48** / **103/103** |
| `health_check.py --fabric` | **48/48**, schema `0013_pr2m1_identity_access` ready |
| `integrity_check` / `ledger_scan` | **30/30** / 0 failing records |
| `secret-audit.ps1` (now includes `KEYCLOAK_ADMIN_SERVICE_CLIENT_SECRET`) | **53/53** |
| `git-ignore-audit.ps1` | **41/41**; `.env` ignored (`.gitignore:5`) and untracked |

Real-browser screenshots (headless Edge, 1440 px and 600 px) of every new page and the
refusal/outcome states were inspected; two layout issues were fixed (a word broken
mid-word in the scope table, missing space above the grants table) and a truncated
filter label was shortened. At 600 px the grants table scrolls horizontally inside its
container, like the other workspace tables.

## 6. Security results

- No Keycloak administration credential in any client: the portal only forwards
  same-origin form POSTs; the API holds the service-account secret (environment only,
  strong value generated locally, placeholder in `.env.example`).
- Cross-district and cross-citizen BOLA refused server-side; refusals audited.
- Disabled accounts hold nothing on their next request; Keycloak user disabled and
  sessions ended by the API.
- Admin responses carry no secret, password, credential or token (tested).
- An unauthenticated request is now answered 401 without touching the database.

## 7. Findings

| # | Finding | Status |
|---|---|---|
| F1 | Migration revision id longer than `alembic_version.varchar(32)` | Fixed before any live upgrade (scratch DB) |
| F2 | `get_principal` needed the DB before rejecting an invalid token (`test_m10_security_headers` caught it) | Fixed |
| F3 | Already-seeded databases skipped organization seeding | Fixed (no wrong data: the identity seed creates them) |
| F4 | A citizen's draft resolved to a jurisdiction 403 instead of the PR1 404 for officers (`test_m6_officer_workflow`) | Fixed in the resolver |
| F5 | Survey assignment revealed case state before the jurisdiction check | Fixed; PR1 409 for unsubmitted cases kept |
| F6 | Web survey pages admitted `district_admin` although the API requires `survey:review` | Fixed (guards mirror API permissions) |
| F7 | Upgrade tests populate old revisions with current service code; 0013's audit columns don't exist there | Test-side helper `pre_pr2_audit_schema()` writes PR1 audit columns during that population and refuses any PR2 value |
| F8 | My own integration assumption: cross-citizen access is 404 | Wrong; the PR1 contract is 403 `application_forbidden`. Test corrected, behaviour unchanged |
| F10 | The adjacent-parcel listing was not filtered by the caller's jurisdiction (reported as a known gap in the first version of this report) | **Fixed** before approval (§11) |
| F9 | Harness: the first integration run spanned a ~5 h host suspension, so its tokens expired mid-run (65 spurious failures); the harness's JWT redaction also broke the JUnit XML; the first bundle attempt used a wrong CLI path | Re-run clean; redaction markers made XML-safe; bundles re-run with the hoisted CLI |

## 8. Known limitations (also in `PR2-LIMITATIONS.md` §3)

No Keycloak user creation from the API/portal; no reference-data editing; no audit
export/timeline; ledger diagnostics national-only (the adjacent-parcel gap originally
listed here is fixed, §11); LFC workflows other than audit search and the registry summary not built
(grantable and enforced only); the Keycloak login theme still lists three staff roles
(LFC users sign in through the same form); mobile routing proven by Jest only —
`ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`;
SCREEN-READER VALIDATION NOT PERFORMED; seven local `.env` secrets still equal shipped
placeholders (unchanged PR1 boundary; the new admin-service secret is strong).

## 9. ADR status

ADR-0018 **Accepted**; ADR-0019 **Accepted**; ADR-0029 **Partially Accepted** (PR2-M1
audit part); ADR-0020…0028, ADR-0030 **Proposed**. No new ADR: every M1 decision sits
inside the accepted ADRs' clarification sections.

## 11. Correction: adjacent-parcel jurisdiction (2026-10-26, authorised separately)

**Original finding.** The first version of this report listed "the adjacent-parcel
listing is not jurisdiction-filtered" as a known limitation. That was an authorization
gap: a district-scoped user could read the identifiers, references and shared boundary
lengths of neighbouring parcels in another district.

**Root cause.** `GET /parcels/{id}/adjacent-parcels` checked only the ADDRESSED parcel's
jurisdiction (in `permission_guard`). The neighbours came from
`GisValidationService.adjacent_parcels`, a PR1 PostGIS query with no notion of the caller,
so every touching active parcel was returned.

**Rule implemented.** One query: `ST_Touches` adjacency AND active status AND the caller's
scope (`scope_sql` over the neighbour's district, community and the community's
administrative area). The scope is `principal.authz.scope_for(*PARCEL_READ_CAPABILITIES)`,
the union of the ACTIVE scopes behind the same permissions the route guard accepts, built
from role + grants + ACTIVE membership + ACTIVE scope. The scope argument is required
(there is no unscoped variant); an empty, relation-only, inactive or malformed scope
returns nothing. Unchanged: the addressed parcel still gets 404 when absent, 403
`outside_jurisdiction` with a `DENIED` audit row when out of scope, and 403 `forbidden`
for callers without a parcel-read permission (citizens, surveyors, LFC, no-role). The web
portal does not call this endpoint; the API is the only path and it is filtered.

**Response contract.** Unchanged (same fields). Only the set of neighbours returned to a
non-national caller can be smaller. There is no count or pagination field, so the list
length is the only "count", and it reflects authorized rows only.

**Files changed.**
`apps/api/app/gis/validation.py` (scoped `_ADJACENT_SQL`, required `scope` argument),
`apps/api/app/services/cadastre.py` (`adjacent_parcels` takes the principal and derives
the scope), `apps/api/app/api/v1/routers/gis.py` (passes the principal),
`apps/api/tests/db/test_gis_validation.py` (existing adjacency tests pass a national
scope; new `TestAdjacencyJurisdiction`), new
`apps/api/tests/integration/test_pr2m1_adjacency.py`; docs `API.md`, `SECURITY.md`,
`PR2-LIMITATIONS.md`, `PR2-SCOPE.md`, this report.

**Tests added.**

| Requirement | DB test (`TestAdjacencyJurisdiction`, real PostGIS) | Live API test (`test_pr2m1_adjacency.py`) |
|---|---|---|
| 1 District A caller, District A neighbour returned | `test_district_a_scope_returns_only_district_a_neighbours` | `test_district_a_caller_gets_the_district_a_neighbour` |
| 2 District B neighbour not returned | `test_district_b_neighbour_is_never_returned_to_district_a` | `test_district_a_caller_never_sees_the_district_b_neighbour` |
| 3 Mixed result, only authorized rows | `test_district_b_scope_sees_only_its_own_neighbour`, `test_community_scope_is_narrower_than_its_district` | `test_fixture_is_really_mixed_for_an_officer_of_both_districts`, `test_district_b_caller_reading_its_own_parcel_sees_no_district_a_neighbour` |
| 4 National explicitly authorized | `test_national_scope_returns_both_districts`, `test_national_scope_built_by_the_loader_reads_both` | `test_national_caller_with_explicit_permission_and_scope_sees_both` (both national admins) |
| 5 National role without grant/scope | `test_national_role_without_an_active_scope_reads_nothing` | (no such live user exists; covered at DB level) |
| 6 Citizen cannot enumerate | `test_relation_only_scope_reads_nothing` | `test_callers_without_a_parcel_read_permission_cannot_enumerate` [citizen, citizen_other, surveyor, lfc_audit, lfc_finance, no_roles] |
| 7 Missing jurisdiction fails closed | `test_empty_scope_fails_closed`, malformed row in `test_national_role_without_an_active_scope_reads_nothing` | `test_a_nonexistent_parcel_stays_404` |
| 8 Inactive membership / scope | `test_disabled_account_reads_nothing` | `test_inactive_scope_fails_closed_and_restoring_it_restores_access`, `test_inactive_membership_fails_closed_and_a_new_one_restores_access` (same token; reverted) |
| 9 Direct API request | — | every test above calls the API directly; `test_unauthenticated_request_is_401` |
| 10 Counts / metadata | `test_district_b_neighbour_is_never_returned_to_district_a` (length 3, no trace) | `hides()` asserts no id or reference of a filtered parcel anywhere in the body, including the 403 body; `test_the_refused_anchor_is_audited_with_its_district` |

The live fixture registers three synthetic PROVISIONAL test parcels on the synthetic
WAU/WAR line (latitude 8.38) at a location the server first confirms CLEAR: A and B in
WAU, C in WAR, so A's adjacency is genuinely mixed.

**Final gate counts after the correction** (current tree):

| Gate | Result |
|---|---|
| Targeted: `tests/db/test_gis_validation.py` / `test_pr2m1_adjacency.py` | 50/50 / 17/17 |
| Full integration (shared parcel/GIS module) | 539: 520 passed, 0 failed, 19 skipped |
| Full unit + DB | 494 passed, 0 failed |
| `web_m1_access_checks.py` | 257/257 |
| Health / integrity | 48/48 / 30/30 |
| Secret audit / git-ignore audit | 53/53 / 41/41 |
| ruff format / check | first correction run: format pass, check failed once (E402: an import placed below the new module-level SQL in `gis/validation.py`); import moved to the top, both gates re-run on the tree and in the rebuilt image, together with the targeted adjacency and GIS tests, the portal checks, health and integrity (results below the table) |

Re-run after the E402 import move (import order only, no behaviour change): ruff format
159 files formatted and ruff check clean, on the tree and in the rebuilt API image;
`test_gis_validation.py` + `test_pr2m1_adjacency.py` + `test_gis_api.py` **133/133**;
`web_m1_access_checks.py` 257/257; health 48/48; integrity 30/30. The full integration and
unit+DB counts above come from the run immediately before that move.

No Fabric, mobile, web, migration or role-model code changed in the correction, so the
Fabric outage scenarios and mobile bundles were not re-run.

## 12. Rundown

| Section | Content |
|---|---|
| Done and verified | §2–§5 and §11: catalogue, jurisdiction model (now including the adjacent-parcel query), migration (live upgrade with identical PR1 counts), admin and compliance API, Keycloak service account, seeds, web and mobile changes; 494 unit/DB, 539 integration (0 failed), 62 web checks, 257 portal↔API checks, 48 + 103 E2E, 121 Jest, provisioner and identity seed idempotent, health 48/48, integrity 30/30, ledger 0 failing, secret 53/53, git-ignore 41/41 |
| Not verified | Native Android/iOS runtime of the routing change (no SDK/macOS); screen-reader use; production-like multi-instance behaviour; anything legal or institutional |
| Blocked / outstanding | Baseline approved; baseline commit recorded above and its SHA-record commit follows. Nothing pushed. PR2-M2 not authorised |
| Findings | §7 (F1–F9), including my own wrong test assumption (F8) |
| Next action | Your formal PR2-M1 closure and a decision on PR2-M2 authorisation |
