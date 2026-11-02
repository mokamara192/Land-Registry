# PR2 role and permission matrix

**Status:** Proposed at PR2-M0 (2026-10-26). ADR-0018 and ADR-0019 are now **Accepted**
(PR2-M1, with acceptance clarifications); the matrix is binding. PR2-M1 implements the
catalogue, the jurisdiction model and the identity/administration/compliance-read
permissions (§7 records exactly what is implemented). Permissions of later workflows are
catalogued and gain routes in their milestones. PR2-M1 (baseline `d565d42`) and PR2-M2
(baseline `604aed5`, §8) are complete; §9 records the PR2-M3 design (authorized
2026-10-28), increment 1 as committed (`14e4ebd`, §9a) and increment 2 as committed
(`e3e9d83`, §9a-2); PR2-M3 was closed on 2026-11-02. §10 records the PR2-M4 decisions
(2026-11-02) that affect this matrix; PR2-M4 increments M4-0 and M4-A add no permission.
**Requirements:** `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md` §4–§12, §43.
**Plan:** [PR2-M0-PLANNING.md](PR2-M0-PLANNING.md) §4–§5.

> **PROTOTYPE.** Role names describe prototype responsibilities, not real Sierra Leone
> job titles, mandates or delegations. Which office may legally approve, register, restrict
> or revoke anything: **LEGAL VALIDATION REQUIRED**.

## 1. Authorization model

```
User (Keycloak subject)
  → Role            one of six realm roles, asserted by the token (ADR-0005)
  → Permissions     role baseline + optional grants within the role ceiling (PostgreSQL)
  → Organization    membership in a national registry, district land office, community body…
  → Jurisdiction    NATIONAL | DISTRICT | ADMINISTRATIVE AREA (chiefdom/ward) | COMMUNITY
  → Case            relationship to the resource (assigned, party, representative, owner)
```

A request is allowed only if **every** layer passes, evaluated server-side in the API
service layer (ADR-0006). UI hiding is presentation only.

| Layer | Source of truth | PR1 today |
|---|---|---|
| Role | Keycloak realm role in the verified token | Same (5 roles) |
| Permission | Code-defined catalogue; role baseline in code; optional grants in PostgreSQL | Code-only `CAPABILITIES_BY_ROLE`; no per-user grants |
| Organization | PostgreSQL `organizations`, `user_memberships` (new) | Absent; no `users` table |
| Jurisdiction | PostgreSQL `membership_scopes` (new) over `districts`, `administrative_areas`, `communities` | Absent; `districtCode` is a filter, not a boundary |
| Case relation | Resource columns and relation tables (applicant, assignee, party, representative) | Applicant, assigned surveyor, transfer requester/recipient |

Rules:

- **Six authenticated roles only.** Job titles (registrar, cashier, mediator, auditor, QA
  surveyor) are permission grants, never new Keycloak roles.
- **Role is a ceiling.** A grant outside the role's grantable set is refused at write time
  and ignored at read time.
- **Permission names** keep the PR1 `resource:action` syntax so existing code, tests and the
  `application_events.actor_capability` history stay valid. The PR2 prompt's dotted names
  map one to one (`dispute.read` → `dispute:read`).
- **Naming collision resolved:** PR1 `survey:review` is the land officer's registry review of
  a survey and keeps that meaning. The prompt's surveyor-side `survey.review` (technical QA)
  becomes `survey:qa_review`; `survey.return_for_correction` → `survey:qa_return`;
  `survey.certify` → `survey:certify`.
- **No public role.** Public is the absence of authentication (as in PR1
  `desired_state.py`).
- **External institutions** verify through scoped API clients (service accounts), not a
  seventh role (§6, ADR-0028).

## 2. The six roles

| # | Keycloak role (technical id) | Display name | PR1 origin | Change |
|---|---|---|---|---|
| 1 | `citizen` | Citizen / Landholder | `citizen` | Relationship-scoped rights widen (groups, disputes, payments, recipient response) |
| 2 | `surveyor` | Surveyor | `surveyor` | Adds optional QA and certification grants |
| 3 | `land_officer` | Land Officer / Registrar | `land_officer` | Approval powers become grants; jurisdiction-scoped |
| 4 | `district_admin` | District / Community Officer | `district_admin` | **Re-scoped**: community verification added; strongly jurisdiction-scoped |
| 5 | `legal_finance_compliance` | Legal / Finance / Compliance Officer | **new** | One role, modular grants (legal, finance, valuation, audit) |
| 6 | `national_admin` | National / System Administrator | `national_admin` | Adds organization, jurisdiction, workflow, template, flag and integration administration |

Decision D-01 (PR2-M0-PLANNING §16): technical ids `district_admin` and `national_admin`
are kept, display names change. Renaming would invalidate PR1 tokens, tests and the
`actor_roles` recorded in 2,589+ audit rows. The new role id `legal_finance_compliance`
was approved with the PR2-M1 authorization (final role ids: `citizen`, `surveyor`,
`land_officer`, `district_admin`, `legal_finance_compliance`, `national_admin`).

## 3. Matrix

Legend:

- **B** baseline: every user holding the role has it.
- **G** grantable: given per membership by an administrator (audited); within the role ceiling.
- **R** relationship-scoped: effective only for resources the user is a party to
  (applicant, holder, representative, transfer party, dispute party, objector, payer).
- **A** assignment-scoped: effective only for tasks or surveys assigned to the user.
- **J** jurisdiction-scoped: effective only inside the membership's jurisdiction.
- **N** national scope (membership scope `NATIONAL`).
- **MC** subject to maker-checker when the policy for the action is enabled (ADR-0023).
- **—** never.

Columns: **CIT** citizen · **SUR** surveyor · **LO** land_officer · **DCO** district_admin
(District/Community Officer) · **LFC** legal_finance_compliance · **NA** national_admin ·
**PUB** unauthenticated public.

### 3.1 Identity, profile, notifications

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `profile:manage_own` | B | B | B | B | B | B | — | new |
| `notification:view_own` | B | B | B | B | B | B | — | new (PR1 table, no API) |
| `appointment:book_own` | B·R | — | — | — | — | — | — | new |
| `appointment:manage` | — | B·A | B·J | B·J | G·J | — | — | new |

### 3.2 Applications, cases, documents

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `application:create` / `application:view_own` / `application:submit` | B·R | — | — | — | — | — | — | PR1 citizen |
| `document:upload_own` | B·R | — | — | — | — | — | — | PR1 citizen |
| `application:screen` / `application:return` | — | — | B·J | — | — | — | — | new |
| `application:review` | — | — | B·J | B·J (view) | — | N (view) | — | PR1 LO + district_admin |
| `application:recommend` | — | — | B·J | — | — | — | — | new |
| `application:approve` / `parcel:register` / `ownership:register` | — | — | G·J·MC | — | — | — | — | PR1 LO baseline → grant (migrated, §5) |
| `application:reject` | — | — | B·J | — | — | — | — | PR1 LO |
| `case:view` | R (own) | A | B·J | B·J | G·J | N | — | new |
| `case:assign` / `case:escalate` | — | — | G·J | B·J | — | N | — | PR1 declared, unused |
| `timeline:view` | R (own, redacted) | A | B·J | B·J | G·J | N | — | new |
| `document:view` (case evidence) | R (own) | A | B·J | B·J | G·J | N | — | PR1 per-surface checks |
| `document:view_sensitive` | — | — | G·J | G·J | G·J | G·N | — | new |
| `document:verify` | — | — | B·J | B·J (community evidence) | G·J | — | — | new |

### 3.3 Surveys and GIS

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `survey:view_assigned` / `survey:capture` / `survey:sync` / `survey:submit` | — | B·A | — | — | — | — | — | PR1 surveyor |
| `survey:appointment_view_own` | B·R | — | — | — | — | — | — | new |
| `survey:qa_review` / `survey:qa_return` | — | G·J (never own capture) | — | — | — | — | — | new |
| `survey:certify` | — | G·J (never own capture) | — | — | — | — | — | new |
| `survey:assign` | — | — | B·J | B·J | — | — | — | PR1 LO + district_admin |
| `survey:review` (registry review of a QA-approved survey) | — | — | B·J | — | — | — | — | PR1 LO |
| `gis:map_view` | — | A | B·J | B·J | G·J | N | — | PR1 `district:map_view` |
| `gis:export` (controlled GeoJSON/print) | — | — | G·J | G·J | — | G·N | — | new |
| `parcel:view_own` | B·R | — | — | — | — | — | — | PR1 citizen |
| `parcel:view` | — | A | B·J | B·J | G·J | N | limited public projection | new |
| `parcel:boundary_correct` (apply a correction to registered geometry) | — | — | G·J·MC | — | — | — | — | new; **no executing route before M4 maker-checker and M10 `BOUNDARY_VERSIONED`** (§9) |

### 3.4 Landholding groups, rights, restrictions

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `group:act_as_representative` | B·R (active representative record only) | — | — | — | — | — | — | new |
| `group:manage` (register group, members, representatives) | — | — | B·J | B·J | — | — | — | new |
| `community:verify` (local claim verification, meeting evidence, comments) | — | — | — | B·J | — | — | — | new |
| `right:view_own` | B·R | — | — | — | — | — | — | new |
| `right:view` | — | — | B·J | B·J | G·J | N | flag only (§3.9) | new |
| `right:register` / `right:end` | — | — | G·J·MC | — | — | — | — | generalises PR1 `ownership:register` |
| `restriction:view` | — | — | B·J | B·J | G·J | N | existence flag only | new |
| `restriction:apply` | — | — | G·J·MC | — | G·J (`restriction:manage`) | — | — | new |
| `restriction:release` | — | — | — | — | G·J·MC (`restriction:manage`) | — | — | new |

### 3.5 Transfers, certificates, corrections

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `transfer:request` | B·R | — | — | — | — | — | — | PR1 citizen |
| `transfer:respond` (accept/decline as recipient) | B·R | — | — | — | — | — | — | new |
| `transfer:review` / `transfer:recommend` | — | — | B·J | — | — | — | — | PR1 `transfer:review` |
| `transfer:approve` | — | — | G·J·MC | — | — | — | — | PR1 LO baseline → grant (migrated) |
| `certificate:view_own` | B·R | — | — | — | — | — | — | PR1 citizen |
| `certificate:verify` | B | B | B | B | B | B | public endpoints | PR1 |
| `certificate:view` | — | — | B·J | B·J | G·J | N | — | PR1 |
| `certificate:issue` | — | — | B·J | — | — | — | — | PR1 LO |
| `certificate:reissue` | — | — | G·J·MC | — | — | — | — | new |
| `certificate:revoke` | — | — | — | — | — | B·N·MC | — | PR1 NA only |
| `correction:request` | B·R | — | B·J | B·J | — | — | — | new |
| `correction:review` | — | — | B·J | — | — | — | — | new |
| `correction:approve` | — | — | G·J·MC | — | — | — | — | new |

### 3.6 Public notice, objections, disputes

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `notice:view` (published notices, generalised parcel details) | B | B | B | B | B | B | public endpoint where approved | new |
| `notice:initiate` / `notice:manage` | — | — | B·J | — | — | — | — | new |
| `objection:submit` | B (authenticated) | — | — | — | — | — | **D-07** | new |
| `objection:review` | — | — | B·J | B·J (local) | G·J | — | — | new |
| `complaint:submit` / `dispute:submit_evidence` | B·R | — | — | — | — | — | — | new |
| `dispute:read` | R (own, redacted) | — | B·J | B·J (statistics + local) | G·J | N (statistics) | — | new |
| `dispute:manage` (open, assign mediator, record mediation, decisions, referral, close) | — | — | — | — | G·J | — | — | new |

### 3.7 Workflow, tasks, maker-checker

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `task:view_own` | — | B | B | B | B | B | — | new |
| `task:view_jurisdiction` / `sla:view` | — | — | G·J | B·J | G·J | N | — | PR1 `district:caseload_manage` (declared, unused) |
| `task:assign` | — | — | G·J | B·J | — | — | — | PR1 `case:assign` (declared, unused) |
| `officer:activity_view` | — | — | — | B·J | G·J (compliance) | N | — | PR1 declared, unused |
| Checker of an MC action | — | — | holds the action's permission, scope covers the case, ≠ maker | | | | — | new |

### 3.8 Fees, payments, valuation

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `fee:view_own` / `payment:view_own` / `receipt:view_own` / `payment:pay_own` | B·R | — | — | — | — | — | — | new |
| `payment:view` (case payment state) | — | — | B·J | B·J | G·J | N | — | new |
| `fee:assess` / `payment:verify` / `receipt:manage` / `payment:reconcile` | — | — | — | — | G·J | — | — | new |
| `fee:waive` | — | — | — | — | G·J·MC | — | — | new |
| `fee_schedule:manage` | — | — | — | — | — | B·N·MC | — | new |
| `valuation:request` | B·R | — | B·J | — | — | — | — | new |
| `valuation:manage` | — | — | — | — | G·J | — | — | new |

### 3.9 Audit, compliance, reporting, data quality

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `audit:view_district` | — | — | — | B·J | G·J (`audit:read`) | — | — | PR1 declared, unused |
| `audit:view_national` | — | — | — | — | G·N (`audit:read`) | B·N | — | PR1 declared, unused |
| `compliance:review` / `integrity:review` | — | — | — | — | G·J | B·N | — | new |
| `report:view_district` | — | — | G·J | B·J | G·J (`reports:read`) | — | — | PR1 `district:report_view` |
| `report:view_national` | — | — | — | — | G·N | B·N | — | PR1 |
| `report:export` (CSV/PDF) | — | — | — | G·J | G·J | B·N | — | new |
| `investigation:export` | — | — | — | — | G·J·MC | — | — | new |
| `data_quality:view` / `risk:review` | — | — | G·J | B·J | G·J | B·N | — | new |

### 3.10 Legacy records, duplicates, integrations

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `legacy:digitize` | — | — | G·J | G·J | — | — | — | new |
| `legacy:review` / `legacy:approve` | — | — | G·J·MC | — | — | — | — | new |
| `party:duplicate_review` | — | — | G·J | — | — | G·N | — | new |
| `integration:view` | — | — | — | — | — | B·N | — | new |
| `integration:manage` (mode REAL/SANDBOX/MOCK/DISABLED) | — | — | — | — | — | B·N·MC | — | new |

### 3.11 Administration and system

| Permission | CIT | SUR | LO | DCO | LFC | NA | PUB | PR1 |
|---|---|---|---|---|---|---|---|---|
| `user:manage` / `role:manage` (memberships, grants) | — | — | — | — | — | B·N (never own membership) | — | PR1 declared, unused |
| `organization:manage` / `jurisdiction:manage` | — | — | — | — | — | B·N | — | new |
| `district:manage` / `reference_data:manage` | — | — | — | G·J (district reference data) | — | B·N | — | PR1 NA |
| `workflow_config:manage` / `notification_template:manage` / `feature_flag:manage` | — | — | — | — | — | B·N·MC | — | new |
| `record:view_national` | — | — | — | — | G·N | B·N | — | PR1 NA |
| `system:health_view` | — | — | — | — | — | B·N | — | new (PR1 page uses role) |
| `blockchain:status_view` / `blockchain:verify` | — | — | B·J | B·J | G·J | B·N | public verification only | PR1 |
| `blockchain:anchor_request` | — | — | B·J | — | — | B·N | — | PR1 |
| `blockchain:tx_view` | — | — | — | — | G·N | B·N | — | PR1 NA |

**Not granted to anyone, by design:** direct edit of a registered parcel, a right, an
ownership interest, a certificate, a ledger record or an audit row. Changes go through the
correction, rights, boundary or revocation workflows (prompt §10, §31). The PR1 database
guards that already forbid this remain in force.

## 4. Separation-of-duties rules (server-enforced)

| Rule | Statement | PR1 basis |
|---|---|---|
| SoD-1 | The checker of a maker-checker action is never its maker | new |
| SoD-2 | The surveyor who captured a survey cannot QA-review or certify it. The schema has no per-capture-version capturer; capture is assignment-scoped, so the rule is **reviewer subject ≠ `surveys.assigned_surveyor_subject`**. Enforced by `authorize()` and at the persistence boundary (QA-review insert and survey guard), never only in the UI. A QA approval never counts as a maker-checker step (ADR-0022 C-3) | new |
| SoD-3 | A staff user who is a party to a case (applicant, holder, transfer party, dispute party, representative) cannot decide, approve, check or QA it | Extends `services/review.py:155-170` |
| SoD-4 | No user can create, widen or extend their own membership, scope or grant | new |
| SoD-5 | A grant outside the role ceiling is refused | new |
| SoD-6 | Restriction release requires a different user from the one who applied it, when its policy is enabled | new |
| SoD-7 | A national administrator has no permission that edits authoritative land records directly | PR1 database guards |

Linking a staff user to a `persons` row for SoD-3 uses `user_accounts.person_id` (synthetic
data only). Where no link exists, the PR1 subject comparison still applies.

## 5. Migration of PR1 capabilities

| PR1 behaviour | PR2 effect | Backward-compatibility rule |
|---|---|---|
| `land_officer` holds approve/register/transfer-approve as baseline | Becomes grantable | Migration grants them to every existing `land_officer` membership, so the PR1 demo officer keeps working |
| `district_admin` views but does not decide (PR1 M6 decision) | Unchanged for decisions; gains community verification and scoped task assignment | — |
| No district scoping | Every staff membership gets an explicit scope | Seeded staff memberships: PR1 officer → `WAU`+`WAR` district scopes (both seed districts), so PR1 scenarios still pass; cross-district tests use new single-district users (plan §5, risk R-16) |
| `national_admin` holds `certificate:revoke` | Unchanged; maker-checker optional | Policy disabled by default so PR1 revocation tests still pass |
| Capability checks scattered between routers and services | One `authorize(principal, permission, resource)` entry point | Existing `require_capability` stays as the coarse gate |

## 6. Authorized external verification (no seventh role)

Institutions verify limited facts through a confidential **service-account client** in
Keycloak (client-credentials grant), one per synthetic institution, carrying a client scope
such as `external-verify`. The API maps the client to an `integration_clients` row that
lists the facts it may query: certificate validity, parcel registration state, restriction
existence, integrity match. Responses use the public projection rules (ADR-0010) plus only
the approved extra facts; no PII. Rate-limited and audited per client. Details: ADR-0028.

## 7. As implemented in PR2-M1

The executable catalogue is `apps/api/app/services/authorization.py` (`ROLE_BASELINE`,
`ROLE_GRANTABLE`, `ROLE_CEILING`); this table is its summary. PR1 permission values
(`resource:action`) are unchanged.

| Role | Baseline (through an ACTIVE membership + scope; citizen/surveyor without) | Grantable per membership |
|---|---|---|
| `citizen` | application create/view_own/submit, document:upload_own, parcel:view_own, certificate:view_own, transfer:request, certificate:verify (relationship-scoped) | — |
| `surveyor` | survey:view_assigned/capture/sync/submit, certificate:verify (assignment-scoped). A surveyor membership records coverage for assignment eligibility only | — |
| `land_officer` | application:review/reject, survey:assign/review, certificate:issue/view/verify, transfer:review, blockchain:status_view/anchor_request/verify, organization:view | application:approve, parcel:register, ownership:register, transfer:approve (registrar), district:report_view |
| `district_admin` | district:caseload_manage/map_view/report_view, case:assign, officer:activity_view, audit:view_district, application:review, survey:assign, certificate:view/verify, blockchain:status_view/verify, user:view, membership:manage (own-district surveyor/land_officer only), organization:view | — |
| `legal_finance_compliance` | certificate:verify, organization:view | audit:read, report:read, compliance:review, investigation:export, dispute:read/manage, restriction:manage, objection:review, valuation:manage, fee:assess, payment:verify, receipt:manage |
| `national_admin` | user:manage/view, role:manage, membership:manage, grant:manage, organization:view, district:manage, reference_data:manage, record:view_national, blockchain:tx_view/status_view/anchor_request/verify, audit:view_national, report:view_national, certificate:view/revoke/verify | — |

Rules enforced in PR2-M1: a staff role alone grants nothing; a disabled account holds
nothing; a grant outside the ceiling is refused (and inert if stored); a record outside
every scope behind the permission is 403 `outside_jurisdiction`; a record with no
district is national-only; no self-administration (SoD-4); no approver of their own case
(PR1 SoD unchanged). Synthetic assignments: `apps/api/app/db/identity_fixtures.py`.
Matrix tests: `tests/test_pr2m1_authz_unit.py`, `tests/integration/test_authorization_matrix.py`,
`tests/integration/test_pr2m1_jurisdiction.py`; portal↔API agreement:
`infrastructure/scripts/web_m1_access_checks.py`.

## 8. As implemented in PR2-M2 (landholding groups and rights registry)

Additions to §7 (executable catalogue `apps/api/app/services/authorization.py`). Every one is
jurisdiction-scoped through the caller's active memberships; lists and searches are filtered
in SQL.

| Permission | Implemented holders | Notes |
|---|---|---|
| `group:view` (new; read groups, members, representatives, consent evidence) | LO, DCO baseline; NA baseline (national); LFC grantable | Not in the §3.4 proposal; added so group reads are separable from `group:manage` |
| `group:manage` | LO, DCO baseline | Register a group; add / end members; appoint / replace / end representatives; record consent evidence |
| `right:view` | LO, DCO, NA baseline; LFC grantable | Non-restriction rights, their history and the parcel classification |
| `right:register`, `right:end` | LO grantable (registrar) | Never `OWNERSHIP` (PR1 mirror). `right:register` also sets the parcel landholding classification. **MC deferred to PR2-M4** |
| `restriction:view` | LO, DCO, NA baseline; LFC grantable | |
| `restriction:apply` (record) | LO grantable (registrar); LFC through `restriction:manage` | RECORDED ONLY |
| release a restriction | LFC through `restriction:manage` only | No separate `restriction:release` code in PR2-M2. **MC deferred to PR2-M4** |
| `group:act_as_representative`, `right:view_own`, `community:verify` | Not implemented | Citizen experience PR2-M7; community verification later |

Citizens, surveyors and the public hold none of these: every register route answers them
403 (401 without a token). National administration reads groups, rights and restrictions
nationally and writes none. Synthetic grants: `registrar.wau`, `officer.war` and
`fatmata.officer` hold `right:register`, `right:end`, `restriction:apply`; `lfc.audit` holds
`group:view`, `right:view`, `restriction:view`, `restriction:manage`
(`apps/api/app/db/identity_fixtures.py`). Tests: `tests/test_pr2m2_unit.py`,
`tests/integration/test_pr2m2_register.py`, `infrastructure/scripts/web_m1_access_checks.py`.

## 9. PR2-M3 (owner decision package 2026-10-28)

Binding detail: ADR-0022 "Acceptance clarifications" C-1 … C-8. PR2-M3 implementation was
authorized on 2026-10-28. §9a records what increment 1 built; the table below is the
approved design for the whole milestone, and rows not covered by §9a are not built yet.

### 9a. As implemented in PR2-M3 increment 1 (implemented, awaiting approval)

| Permission or rule | Implemented holders and behaviour |
|---|---|
| `survey:qa_review`, `survey:qa_return`, `survey:certify` (new codes) | Surveyor **grants** only (`_SURVEYOR_GRANTABLE`; not in any baseline). A surveyor membership's grants now apply, scoped to that membership's jurisdiction; baseline field permissions stay relation-scoped. Synthetic holders: `surveyor.wau` (WAU) and `surveyor.war` (WAR) hold all three; `musa.surveyor` (the PR1 capturer) holds none |
| SoD-2 / SoD-3 | Refused when the reviewer is `surveys.assigned_surveyor_subject` (service and `survey_qa_reviews` insert guard, SQLSTATE 42501) or the applicant (service). QA approval is not maker-checker |
| `survey:review` (registry review, LO) | ACCEPT only from `QA_APPROVED` with an APPROVED QA review of the current capture version; reject and request-correction also from `QA_APPROVED`. Registration needs a QA approval or `PR1_PRE_QA` (service and trigger) |
| Parcel status | The parcel guard refuses every stored-status change away from REGISTERED (C-5) |
| Correction proposals, `gis:map_view`, overlays, `gis:export` | Not built in increment 1 (built in increment 2, §9a-2) |

Tests: `tests/test_pr2m3_unit.py`, `tests/db/test_pr2m3_survey_qa.py`,
`tests/integration/test_pr2m3_survey_qa.py`.

### 9a-2. As implemented in PR2-M3 increment 2 (committed in `e3e9d83`; PR2-M3 closed 2026-11-02)

| Permission or rule | Implemented holders and behaviour |
|---|---|
| `survey:qa_review` (legacy route) | The same surveyor grant decides the legacy QA review of an ACCEPTED survey failing L-1..L-4 (APPROVED / NOT_APPROVED); SoD-2/SoD-3 as for QA, also enforced by the database. No certification on this route |
| `survey:assign` | Opens, assigns and closes parcel-only resurvey cases for REGISTERED parcels in scope (LO, DCO baseline) |
| `survey:review` | Registry review of a case survey (parent = case); never by its surveyor; ACCEPT only after QA approval |
| `correction:request` | **Baseline for land_officer and district_admin** (not for citizens in PR2-M3: the matrix's citizen B·R row has no route yet). Creates a proposal from the case's accepted, QA-approved resurvey; withdraws own proposal; adds notes and evidence |
| `correction:review` | Baseline for land_officer. Starts review, adds notes, rejects; never the requester or the resurvey surveyor (service + database) |
| `correction:approve`, `parcel:boundary_correct` | **Not in the catalogue**; no route. Applying needs PR2-M4 and PR2-M10 |
| `gis:map_view` | **Not added as a separate capability**: the GIS workspace uses the PR1 parcel-read set (`parcel:register`, `survey:review`, `district:map_view`, `record:view_national`) in scope, with boundary history, status history and neighbours filtered in SQL |
| RESTRICTED / DISPUTED overlays | As approved (§9b): restriction only with `restriction:view` and labelled "not enforced"; dispute always unavailable |
| `gis:export` | Grant-only for land_officer and district_admin (seeded only for `registrar.wau`). **Not grantable to national_admin** in PR2-M3 (the matrix shows G·N; national_admin has no grantable set, so this is deferred) |
| Field evidence | Survey evidence: the assigned surveyor (`survey:capture`) while the survey is open; case evidence: `survey:assign` or `correction:request`; proposal evidence: `correction:request` or `correction:review`; download: QA readers (survey) or case readers, audited |

Tests: `tests/test_pr2m3b_unit.py`, `tests/db/test_pr2m3_resurvey.py`,
`tests/integration/test_pr2m3_resurvey.py`, `infrastructure/scripts/web_m1_access_checks.py`.

### 9b. Approved design for the milestone

| Permission or rule | PR2-M3 meaning |
|---|---|
| `survey:qa_review`, `survey:qa_return`, `survey:certify` | Surveyor grants (G·J). Refused when reviewer subject = `surveys.assigned_surveyor_subject` (SoD-2) and for a party to the case (SoD-3), in the service and at the persistence boundary. QA approval is not a maker-checker step |
| `survey:review` (registry review, LO) | Unchanged PR1 meaning. `ACCEPTED` needs a `QA_APPROVED` review for the current revision, or `PR1_PRE_QA`. `PR1_PRE_QA` applies only to legacy surveys passing L-1 to L-4 (ADR-0022 C-4) |
| Parcel status (no permission grants it) | No route changes the stored status of a `REGISTERED` parcel in PR2-M3, anchored or awaiting an anchor; the parcel guard refuses it in the database (ADR-0022 C-5) |
| `correction:request` / `correction:review` (kind BOUNDARY) | Create and review a boundary-correction *proposal* from a QA-approved survey. Never changes registered geometry. Final route mapping is set in the PR2-M3 design |
| `correction:approve` (kind BOUNDARY), `parcel:boundary_correct` | No executing route in PR2-M3. Applying a correction needs M4 maker-checker (SoD-1) and M10 `BOUNDARY_VERSIONED` |
| `gis:map_view` | Authoritative layers and boundary history in scope. Boundary proposals are shown apart from history and labelled as not applied |
| RESTRICTED overlay | Returned only to callers that also hold `restriction:view` in scope. Labelled "Restriction recorded — not enforced by this prototype". Does not widen restriction visibility |
| DISPUTED overlay | Omitted or shown as "not available (planned for PR2-M5)" for every role. No synthetic dispute data |
| `gis:export` | Jurisdiction-filtered and audited. It exports no dispute state. If an export carries restriction flags, they appear only for `restriction:view` holders and keep the "not enforced" label |

## 10. PR2-M4 decisions affecting this matrix (accepted 2026-11-02)

Binding detail: ADR-0023 acceptance clarifications. M4-0 and M4-A add no permission; the
rows below take effect in the increments named.

| Permission or rule | PR2-M4 decision |
|---|---|
| Checker of an MC action (§3.7) | Holds the action's permission with a scope covering the target, re-read from PostgreSQL at decision time (A-8); never the maker (SoD-1) and never a party to the case (SoD-3), enforced in the service and by the database (A-7). Applies to every role, not only land_officer (M4-C) |
| `boundary.correction` policy | Mandatory, never disableable (A-4). The source survey's QA reviewer can be neither maker nor checker (A-5). No executor in PR2-M4: `parcel:boundary_correct` keeps no executing route (A-11) |
| `config.change` policy (`workflow_config:manage`) | Mandatory (A-6) |
| `correction:approve` | Added in M4-F for CLERICAL and RIGHTS_HOLDER corrections only (P-6); never for boundary proposals |
| Policy keys | Added for `right:register`, `right:end`, `restriction:apply` and `certificate:reissue`; `override.manual` not implemented (P-5) |
| `certificate:revoke` (NA, B·N·MC) | `certificate.revoke` on in the PR2 demo settings, off only in the fixture-only PR1-compatibility profile (P-2; settles the §5 "disabled by default" wording) |
| `transfer:approve` | Under `transfer.sensitive` for transfers created after the M4-H migration (P-8). PR1 had no reviewer ≠ approver rule (verified 2026-11-02) |
| Synthetic checkers | A second registrar per district and a second legal/finance/compliance user are added with M4-C (P-3) |
