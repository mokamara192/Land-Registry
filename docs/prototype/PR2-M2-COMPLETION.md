# PR2-M2 — Landholding Groups & Rights Registry: completion report

**Status:** **PR2-M2 — COMPLETE AND FROZEN.** Implementation baseline
`604aed51ff1157004839ff7d849358c9d97a8965` (on `origin/main`); baseline closure in §12.
**PR2-M3 is NOT AUTHORIZED** and requires separate approval; no PR2-M3 work is included.

> PROTOTYPE on synthetic data. Not a legally binding land title. The legal definition of
> family and community land, group membership, representative authority, consent,
> succession / inheritance, right types, priority between rights and encumbrances,
> mortgage / lien, easement and customary effects and the legal force of a restriction:
> **LEGAL VALIDATION REQUIRED**.

Evidence files are outside Git in `C:\sl-dlrbvp-m5-results\` (`pr2m2-*`, `m2f-a-*`).

## 1. Baseline

| Item | Value |
|---|---|
| Starting commit | `c7cb4bf0bb397e2ff6015cd1fb75c75bdbac8b0f` (PR2-M1 SHA record) on PR2-M1 baseline `d565d426b0f2a5845ac8b4a3f784f07602f06472` |
| **PR2-M2 implementation baseline** | `604aed51ff1157004839ff7d849358c9d97a8965` (subject `PR2`), parent `c7cb4bf0bb397e2ff6015cd1fb75c75bdbac8b0f`; published on `origin/main` |
| Migration before | `0013_pr2m1_identity_access` |
| Migration after | `0014_pr2m2_land_rights` (22 chars, within `varchar(32)`) |
| ADR gate | ADR-0020 **Accepted** within its PR2-M2 boundaries (duplicate review still Proposed, PR2-M9); ADR-0021 **Accepted, Option A**; ADR-0029 **PR2-M2 audit slice Accepted** only. Index updated |

## 2. Schema (migration `0014_pr2m2_land_rights`)

**Tables added (10):** `landholding_classifications`, `right_types`, `landholding_groups`,
`landholding_group_members`, `landholding_group_representatives`,
`group_consent_records`, `land_rights`, `land_right_events`, `restriction_details`,
`parcel_landholding_classifications`. Sequences `landholding_group_ref_seq`,
`land_right_ref_seq`.

**Columns added to existing tables:** none. `parcels.landholding_type` was replaced by the
equivalent historised table `parcel_landholding_classifications` (ADR-0020 boundary 5), so
no PR1 parcel row is ever updated.

**Changes to PR1 tables:** one trigger, `ownership_interests_sync_land_right`; the
`audit_events_resource_type` CHECK widened with seven resource types. No PR1 row changes.

**Constraints (principal):** holder shape (`land_rights_holder_shape`: no holder, or exactly
the reference of PERSON / INSTITUTION / LANDHOLDING_GROUP); `land_rights_ownership_is_pr1_link`
(OWNERSHIP ⇔ PR1 link); `land_rights_pr1_link_origin`, `land_rights_pr1_link_fields`;
status / end shape; share bounds; date order; `restriction_details_recorded_only`
(`enforcement = 'RECORDED_ONLY'`); composite FKs forcing same district (group community),
same parcel (events, restriction details, affected right) and same group (consent
respondent); member / representative end shape; reference-data shape and category rules.

**Indexes (principal):** `land_rights_one_per_ownership_interest` (unique, partial),
`landholding_group_members_one_active`, `landholding_group_representatives_one_primary`,
`landholding_group_representatives_one_active`,
`parcel_landholding_classifications_one_active` (all unique, partial); lookup indexes on
parcel, holders, group, district, events.

**Triggers:** `sl_land_rights_guard` (holder rule, share rule, REGISTERED parcel, active
group, PR1-link consistency, end-only lifecycle, linked right ends only after its PR1
interest); `land_rights_record_event` (history); deferred
`land_rights_ownership_share_total` and `land_rights_restriction_details`;
`sl_group_party_guard` (members and representatives end-only);
`sl_landholding_groups_guard`; `sl_group_consent_records_guard`;
`sl_restriction_details_guard`; `sl_parcel_landholding_classifications_guard`;
reference-code and semantics guards; `sl_forbid_mutation` on events, restriction details
and consent records; `ownership_interests_sync_land_right`. Downgrade refused.

Full description: `docs/database/DATABASE.md` (PR2-M2 section).

## 3. Backfill (live development database)

| Item | Result |
|---|---|
| PR1 ownership interests | 153 (120 current, 33 closed) |
| OWNERSHIP rights created | 153 (120 ACTIVE, 33 ENDED), origin `PR1_BACKFILL` |
| History events | 186 = 153 CREATED + 33 ENDED |
| Interests without a link / duplicate links | 0 / 0 |
| Mismatches (parcel, holder, status/dates, share) | 0 |
| Reconciliation, read-only | `RECONCILIATION PASSED - 14/14`, 0 missing |
| Reconciliation `--apply` (idempotency) | inserted 0, 14/14 |
| After the whole verification run | 184 interests, 184 linked (153 backfill + 31 opened by PR1 writes through the trigger), 143 ACTIVE, 14/14 |

## 4. PR1 preservation

Writers (api, anchor-worker, web) were stopped from just before the "before" evidence to
after the reconciliation (`pr2m2-deploy.log`). Backup first: `sl_dlrbvp-pre-pr2m2-20261026T215911Z.dump`,
1,681,515 bytes, SHA-256 `7c7ce9b3…26a1`, revision `0013`, 25 tables.

**Row counts and content fingerprints** (md5 over every row, ordered by id) of 25 PR1/M1
tables were identical **before migration, after migration and after reconciliation**:
`districts` 2, `communities` 5, `persons` 8, `institutions` 1, `citizen_profiles` 4,
`registration_applications` 549, `registration_decisions` 159, `registration_anchors` 96,
`parcels` 352, `parcel_geometry_versions` 352, `ownership_interests` 153,
`ownership_history` 186, `ownership_transfers` 32, `ownership_transfer_decisions` 32,
`ownership_transfer_events` 308, `transfer_anchors` 32, `certificates` 87,
`certificate_events` 448, `certificate_ledger_events` 107, `blockchain_transactions` 462,
`surveys` 468, `organizations` 3, `user_memberships` 21, `membership_scopes` 24,
`membership_permission_grants` 25; `audit_events` 5,429 before and after. (Files
`pr2m2-evidence-before.json`, `-after-migrate.json`, `-after-reconcile.json`.)

After the services restarted, PR1 tables changed only through normal PR1 processing: the
recreated anchor worker anchored the backlog (finding F6) and the identity seed added the
M2 grants; `ownership_interests` and `ownership_history` were still identical at the end of
the deployment.

| Check | Before migration | After migration | End of verification |
|---|---|---|---|
| Ledger scan | PASSED: registrations MATCH 96, NOT_ANCHORED 19; certificates MATCH 35, REVOKED 20, SUPERSEDED 32; transfers MATCH 28, NOT_ANCHORED 4 | **identical** | PASSED, 0 failing: registrations MATCH 138; certificates MATCH 49, REVOKED 24, SUPERSEDED 40; transfers MATCH 40 |
| Integrity check | 30/30 | 44/44 | 44/44 |

**Certificate verification regression:** the M8 integration suite and the M10 36-step
release vertical pass (§7); public verification of superseded / replacement certificates
is re-proved in scenario 9.
**Transfer regression:** M9 transfer API and real-Fabric suites pass, plus scenario 9.

## 5. Functional evidence (prompt §30)

| Scenario | Proof |
|---|---|
| 1 PR1 ownership compatibility | Backfill §3; `TestPr1OwnershipLink::test_api_registration_produces_one_linked_ownership_right` (a parcel registered through the PR1 API gets exactly one ACTIVE OWNERSHIP right, origin PR1_SYNC, holder, share and interest link equal to PR1); ledger scan and certificates unchanged (§4) |
| 2 Individual right | `test_individual_held_right_with_history` (LEASEHOLD held by a person: holder type, parcel, type, CREATED event; WAR registrar refused) |
| 3 Family / community group | `world` fixture + `TestGroupsAndRights`: FAMILY group with evidence, three members, a representative, consent evidence, a group-held OCCUPANCY_USE right |
| 4 Representative history | `test_representative_a_is_replaced_by_b_and_kept_in_history`: a second PRIMARY is refused (409); replacement ends A (reason kept) and appoints B in one transaction; history shows both |
| 5 Rights history | `test_group_held_right_then_ended`: ENDED right stays listed with CREATED + ENDED events; second end 409 |
| 6 Restriction record | `TestRestrictions`: recorded (RECORDED_ONLY, affected right), visible to LFC, national admin, officer and district admin, audited (`RESTRICTION_RECORDED` found by audit search), not released by `restriction:apply`, released by `restriction:manage`. Not blocking: `test_pr2m2_ownership_rights_follow_the_transfer_and_restrictions_do_not_block` approves, anchors and completes a PR1 transfer on the real ledger with an ACTIVE restriction on the parcel |
| 7 District isolation | `TestDistrictIsolation`: WAR staff get 403 on WAU group, parcel register and right; WAU groups absent from WAR lists; WAR writes to WAU group / parcel 403; parcel lookup 404; person search excludes WAU members; WAU registrar cannot name a WAR group as holder or create a WAR group; unknown ids 404 |
| 8 Citizen privacy | `TestPrivacy`: citizen, other citizen, surveyor and `lfc.finance` 403 on every register route, no member data in the body; public 401; portal pages redirect (`web_m1_access_checks.py`) |
| 9 PR1 transfer compatibility | Real Fabric test above: old OWNERSHIP right ENDED (CREATED, ENDED) with the PR1 end date, new one ACTIVE linked to the new interest and held by the recipient; transfer anchor MATCH; old certificate SUPERSEDED, replacement ISSUED and publicly VALID / MATCH |

Database-level proofs of the same rules: `tests/db/test_pr2m2_land_rights.py` (25 tests).

## 6. Security

| Area | Result |
|---|---|
| Jurisdiction | All M2 routes use `permission_guard` with the group or parcel/right resolver; lists, counts, person search, parcel lookup and group-held rights filtered in SQL; body-addressed groups / rights / parcels re-checked (`TestDistrictIsolation`, 4 tests incl. multi-route loops) |
| BOLA | Cross-district reads and writes 403, unknown ids 404, lookup outside scope 404 |
| Citizen / public privacy | `TestPrivacy` (5 tests); web refusals for citizen, surveyor, no-role user, `lfc.finance` |
| Portal bypass | `web_m1_access_checks.py`: direct POSTs to add a member as `officer.war`, `lfc.finance`, `aminata.citizen` refused by the API, member count unchanged; end-right POST without `right:end` refused; malformed id 404; cross-site POST 403 |
| Secret audit | **PASSED, 53/53** |
| Git-ignore audit | **PASSED, 41/41** (`.env` ignored and not tracked) |

## 7. Test results (final runs)

| Suite | Result |
|---|---|
| API unit | 230 passed (incl. `test_pr2m2_unit.py` 9) |
| API DB (real PostGIS, scratch databases) | 298 passed (incl. `test_pr2m2_land_rights.py` 25) — unit + DB 528, 0 failed, 0 skipped, exit 0 |
| API integration (real Keycloak, PostGIS, S3, Fabric) | 560 tests: **541 passed, 19 skipped, 0 failed, 0 errors** (incl. `test_pr2m2_register.py` 20 and the new real-Fabric scenario-9 test) |
| Skipped (19) | 18 phase-driven Fabric outage/crash scenarios (M7, M8, M9, M10) that run only in their orchestrated phases, as in PR1-M10 and PR2-M1; 1 wrong-audience token test that cannot be minted on this client (covered by forged-token tests) |
| Web | typecheck / lint / build exit 0 |
| Web release checks (headers + automated accessibility) | **66/66** (adds `/register`, `/register/groups`, `/register/groups/<id>`, `/register/parcels/<id>`). Automated static checks only: not a WCAG claim; SCREEN-READER VALIDATION NOT PERFORMED |
| Portal access checks | **312/312** |
| Web auth E2E / officer E2E | 48/48 / 103/103 |
| Health | 48/48 |
| Integrity | 44/44 |
| Ledger scan | PASSED, 0 failing |
| Reconciliation | 14/14 |
| Ruff format / check | 168 files formatted / all checks passed (tree and rebuilt image) |
| Identity seed / Keycloak provisioner | 21 changes then 0 / 0 changes |
| Mobile | No mobile change; mobile gates and bundles not re-run (prompt §26) |

## 8. Findings (including failed first runs)

| # | Finding | Resolution |
|---|---|---|
| F1 | First DB run: 2 of 71 targeted tests errored — `ALTER TABLE … DISABLE TRIGGER` refused because the seed left pending deferred trigger events | Tests fire pending events first (`SET CONSTRAINTS ALL IMMEDIATE`); 25/25 since |
| F2 | First `ruff check`: one E501 (a 123-char seed row in the migration) | Row reflowed; both gates pass |
| F3 | First integration run: all 19 tests of `test_pr2m2_register.py` errored at setup (module-scoped fixture used the function-scoped `auth_header`) | Fixture builds headers from the session-scoped `token_factory`; 20/20 pass |
| F4 | First web release checks 65/66 and portal checks 301/302: no group existed for the group-detail page and the bypass section, a consequence of F3 | Passed after F3 (66/66, 312/312). The checks fail rather than skip when a page kind is missing |
| F5 | The first launch of the deployment harness never executed (the terminal stayed at a continuation prompt) | Nothing ran against the stack; relaunched |
| F6 | **Anchor backlog found during the M2 deployment.** Observed: the pre-migration ledger scan showed 19 registrations and 4 transfers NOT_ANCHORED; before the deployment the anchor worker was running an older, untagged API image (PR2-M1 closure diagnostics); the PR2-M1 deployment harness had not recreated the worker (the SETUP procedure does). **Suspected, not proven:** the worker waits while the database schema revision differs from the one its image expects, so it may have been idle since migration 0013. | After the PR2-M2 harness recreated the worker, the backlog was anchored and the end-of-verification ledger scan showed 0 NOT_ANCHORED and 0 failing records. **Status: backlog resolved; root cause UNCONFIRMED** — the old worker's logs were unavailable (its container was replaced). The current ledger scan (§12) shows the ledger is consistent now; it does not establish the worker's historical behaviour |
| F7 | Design: four new outcome codes collided with existing portal wording (`parcel_not_registered`, `parcel_not_found`, `forbidden`, `reason_required`) | Renamed to `register_parcel_not_registered` or reused existing wording before the first run |
| F8 | Design boundary: every PR1-registered parcel has a whole PR1 owner, so group *ownership* cannot be added to one without exceeding the whole | Kept as a data rule (`ownership_share_exceeded`), proven in API and DB tests; group ownership is representable where shares allow (DB test) and a group holds non-ownership rights on registered parcels. Recorded as a limitation |

## 9. Limitations (not implemented / not validated)

See `PR2-LIMITATIONS.md` §4. In short: restrictions are recorded only (blocking is PR2-M5);
consent is evidence only; no maker-checker on register writes (PR2-M4); no group ownership
on a parcel already wholly owned in PR1; evidence is a reference, not an uploaded or
verified document; no citizen view or citizen acting for a group (PR2-M7); no
inactivate-group route and no reference-data editing; no certificate v2 or ledger events
for rights (PR2-M10); duplicate-party review deferred (PR2-M9); mobile unchanged
(`ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` unchanged);
accessibility is automated static checks only. Legal meaning: **LEGAL VALIDATION REQUIRED**.

## 10. Changed files

Modified (29): `AGENTS.md`, `README.md`; API `app/authz/guards.py`, `app/authz/resolver.py`,
`app/db/identity_fixtures.py`, `app/db/schema.py`, `app/main.py`,
`app/ops/integrity_check.py`, `app/services/authorization.py`,
`tests/db/test_pr2m1_identity.py`, `tests/integration/test_m9_fabric_transfers.py`; web
`app/officer/parcels/[id]/page.tsx`, `lib/auth/permissions.ts`, `lib/officer/outcomes.ts`;
docs `api/API.md`, `architecture/ARCHITECTURE.md`, ADR-0020, ADR-0021, ADR-0029, ADR index,
`database/DATABASE.md`, `prototype/DEMO-GUIDE.md`, `PR2-LIMITATIONS.md`,
`PR2-ROLE-PERMISSION-MATRIX.md`, `PR2-SCOPE.md`, `PR2-WORKFLOW-CATALOGUE.md`,
`security/SECURITY.md`; scripts `web_m1_access_checks.py`, `web_release_checks.py`.

New (20): API `api/v1/routers/land_rights.py`, `ops/land_rights_reconcile.py`,
`repositories/land_rights.py`, `schemas/land_rights.py`, `services/land_rights.py`,
`migrations/versions/0014_pr2m2_land_rights.py`, `tests/db/test_pr2m2_land_rights.py`,
`tests/integration/test_pr2m2_register.py`, `tests/test_pr2m2_unit.py`; web
`app/register/layout.tsx`, `app/register/page.tsx`, `app/register/groups/page.tsx`,
`app/register/groups/create/route.ts`, `app/register/groups/[id]/page.tsx`,
`app/register/groups/[id]/actions/route.ts`, `app/register/parcels/[id]/page.tsx`,
`app/register/parcels/[id]/actions/route.ts`, `lib/register/outcomes.ts`,
`lib/register/types.ts`; this report.

No mobile, chaincode, gateway, Keycloak realm or compose file changed. `.env` is untracked;
no dump, PDF, key, log or build output is in the change set.

## 11. Rundown

| Section | Content |
|---|---|
| Done and verified | Migration 0014, backfill 153/153 with identical PR1 fingerprints and ledger scan before/after, register API, `/register` portal, 14 integrity invariants, reconciliation helper; unit + DB 528/528, integration 541 passed / 19 phase skips / 0 failed, web 66/66 and 312/312, E2E 48/48 and 103/103, health 48/48, integrity 44/44, ledger scan 0 failing, secret 53/53, git-ignore 41/41, ruff clean |
| Not verified | Mobile (no mobile change in M2; mobile gates not re-run); screen-reader / manual accessibility testing; legal and institutional validation of every rule; the root cause of F6 (old worker logs unavailable) |
| Blocked / outstanding | No outstanding PR2-M2 implementation or verification blockers. The limitations in §9 and §12 remain |
| Findings | F1–F8 above; F6 backlog resolved, root cause unconfirmed |
| Next action | None within PR2-M2. PR2-M3 requires separate authorization |

## 12. Baseline closure

| Item | Value |
|---|---|
| **PR2-M2 implementation baseline** | `604aed51ff1157004839ff7d849358c9d97a8965` — subject `PR2`, parent `c7cb4bf0bb397e2ff6015cd1fb75c75bdbac8b0f`, on `origin/main`. It contains the 49-file change set of §10 (29 modified, 20 added). It was committed and pushed by the project operator, outside the agent's guarded commit procedure and with the subject `PR2` rather than a descriptive message; it is accepted as the baseline as is (not amended or rewritten) |
| SHA-record commit | The documentation-only commit `docs: record PR2 M2 baseline SHA` records this baseline SHA in this report. Its parent is `604aed51ff1157004839ff7d849358c9d97a8965`, it changes only `docs/prototype/PR2-M2-COMPLETION.md`, and it was not pushed by the closure task. A commit cannot contain its own SHA; that SHA is given in the closure report to the operator |
| Closure decision | **PR2-M2 — COMPLETE AND FROZEN** |
| Outstanding PR2-M2 blockers | None (implementation or verification) |
| PR2-M3 | **NOT AUTHORIZED**; requires separate approval |

**Latest verification on the baseline** (run by the project operator on 2026-10-27 with
`docker compose exec api python -m app.ops.integrity_check` and
`docker compose exec api python -m app.ops.ledger_scan`; recorded here as operator-supplied
evidence, not re-run for this documentation change). These are distinct from the
migration, reconciliation, test-suite and deployment evidence of §3, §4 and §7
(2026-10-26).

| Integrity check figure | Value |
|---|---|
| Schema revision | `0014_pr2m2_land_rights` |
| Checked at | `2026-10-27T14:58:24+00:00` |
| Parcels registered | 138 |
| Ownership interests: current / closed / total | 143 / 41 / 184 |
| Ownership history rows | 225 |
| Registration anchors anchored | 138 |
| Certificates issued / revoked / superseded | 49 / 24 / 40 |
| Transfers approved / transfer anchors anchored | 40 / 40 |
| Blockchain attempts | 630 |
| Audit events | 6,844 |
| PR1-linked land rights | 184 |
| Active rights-register entries (non-PR1) | 1 |
| Landholding groups | 2 |
| Recorded restrictions | 1 |
| Result | **INTEGRITY CHECK PASSED - 44/44**, 0 violations |

| Ledger scan figure | Value |
|---|---|
| Fabric | enabled; channel `landchannel`, chaincode `landregistry` |
| Registrations | 138 MATCH |
| Certificates | 49 MATCH, 24 REVOKED, 40 SUPERSEDED |
| Approved transfers | 40 MATCH |
| Result | **LEDGER SCAN PASSED - 0 failing record(s)** |

REVOKED and SUPERSEDED are certificate lifecycle states whose integrity checks passed, not
verification failures. The ledger figures equal the end-of-verification figures of §4.

**Remaining limitations** (not completed work): legal and institutional validation of
groups, rights, restrictions, consent, ownership and inheritance rules (**LEGAL VALIDATION
REQUIRED**); manual and screen-reader accessibility validation (automated static checks
only); mobile validation not re-run because PR2-M2 changed no mobile code
(`ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING` unchanged); the
historical root cause of finding F6 remains **UNCONFIRMED**; and the limitations in §9 and
`PR2-LIMITATIONS.md` §4. PR2-M3 requires separate authorization.
