# SL-DLRBVP — PR2-M0 Planning, Requirements & Baseline Freeze

**System:** Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP)
**Release:** Prototype Release 2 (PR2) — Final Prototype
**Milestone:** PR2-M0 — Planning, Requirements & Baseline Freeze
**Status:** PR2-M0 planning **complete** (baseline `30aea09`, record `3008355`). This plan
is kept as the PR2 planning baseline. Later milestones record their state in
[PR2-SCOPE.md](PR2-SCOPE.md) §5a: PR2-M1 and PR2-M2 are complete. **PR2-M3 is not
authorized**, and approval of this plan does not authorize any later milestone.
**Requirements baseline:** `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md`
**Last updated:** 2026-10-28 (PR2-M3 decision package recorded: §16a and the M3 rows of
§3, §7, §12, §14; PR2-M3 implementation not authorized)

> **PROTOTYPE NOTICE.** PR2 is a technical prototype on synthetic data. It does not
> legally register land, issue legally binding Sierra Leone titles, replace any authorised
> institution, make binding legal determinations or adjudicate disputes. Every statement
> about statutory process, institutional mandate, durations, thresholds, fees or legal
> effect is **LEGAL VALIDATION REQUIRED**. PR2 will never be described as production
> ready, legally authoritative, government approved or national deployment ready.

## 0. Documents produced by PR2-M0

| Document | Content |
|---|---|
| This plan | Baseline verification, feature map, models, deltas, milestone plan, risks, acceptance criteria, test strategy, decisions |
| [PR2-SCOPE.md](PR2-SCOPE.md) | Authoritative PR2 scope (P0/P1/P2), out of scope, backward-compatibility commitments |
| [PR2-ROLE-PERMISSION-MATRIX.md](PR2-ROLE-PERMISSION-MATRIX.md) | Six-role model, permission catalogue, separation of duties, PR1 migration |
| [PR2-WORKFLOW-CATALOGUE.md](PR2-WORKFLOW-CATALOGUE.md) | Workflow definitions W-01 … W-18, eligibility checks |
| ADR-0018 … ADR-0030 (`docs/architecture/adr/`) | 13 ADR proposals, status **Proposed** |
| [PR2-M0-COMPLETION.md](PR2-M0-COMPLETION.md) | Completion report and rundown |
| `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md` (repo root) | The PR2 requirements, stored next to the PR1 prompt |

---

## 1. Objective

Evolve PR1 (land registration + ownership + blockchain verification) into a land
administration prototype covering parcels, rights, surveys, transactions, communities,
disputes, payments, documents, GIS, audit and verification, as an **extension of PR1, not
a rewrite**, on the locked stack, ending at **SL-DLRBVP FINAL PROTOTYPE — COMPLETE / DEMO
READY** (prompt §64) after PR2-M12.

PR2-M0 itself delivers planning only: the PR1 baseline is verified and frozen, and every
PR2 decision that needs approval is listed (§16).

---

## 2. PR1 baseline verification (2026-10-26, read-only)

Evidence files are outside Git in `C:\sl-dlrbvp-m5-results\` (`pr2m0-probe*.txt`,
`pr2m0-webchecks.out`). Nothing was changed by these checks.

### 2.1 Repository

| Item | Value |
|---|---|
| HEAD | `c6cfc052434628987529ca34719a8f29ecd83b00` "Final Prototype 1", branch `main` |
| `origin/main` | same SHA; ahead/behind 0/0 |
| Working tree before M0 docs | clean (`git status --porcelain` empty), no stash, no tags |
| Previous commits | `a8d25db` "PR1 M10" ← `d798bf4` M9 SHA record ← `9d36830` M9 baseline … |
| Other branches | `backup-before-history-merge` (`2219de1`), `backup-before-sync` (`c7d4cd5`), `origin/backup/github-main-20261023_234329` (`de9719e`), `origin/backup/local-landreg` (`2219de1`) — all pre-existing, untouched |
| `.env` | not tracked (`git ls-files --error-unmatch .env` exit 1); ignored by `.gitignore:5`; tracked env-like files only `.env.example` and `apps/mobile/ios/.xcode.env` |

**Unexpected history, reported under prompt §59.** `c6cfc05` was not created by the agent.
It contains 47 files (+6,516 / −1,819): the post-M10 web redesign, the `sl-dlrbvp`
Keycloak login theme, staff workspace layouts, provisioner theme reconciliation and the
matching documentation (README, API, ARCHITECTURE, SETUP, DEMO-GUIDE, PR1-LIMITATIONS,
PR1-M10-COMPLETION, PR1-SCOPE, SECURITY, Keycloak README). It matches the work done in the
previous session; no file outside that set is in it. It is already on `origin/main`.
Consequences: the planned M10 closure commit (`chore: complete PR1 M10 release
validation`) was never made, `PR1-M10-COMPLETION.md` line 33 still reads
`PENDING-M10-BASELINE-SHA`, and the commit message does not follow the AGENTS.md §7
convention. Nothing is rewritten; the freeze proposal is decision D-08.

### 2.2 Runtime

| Item | Verified value | Method |
|---|---|---|
| Alembic | `current` = `heads` = **`0012_m9_ownership_transfers`**; 12 linear revision files | `alembic current` / `heads` in the API container |
| API readiness | `ready`; database, schema `0012`, Keycloak, identity_usable, object storage (3/3 buckets), Fabric (contract 1.2.0) all `up` | `/health/ready` |
| PostgreSQL / PostGIS | 16.9 / 3.5.2; SRIDs 4326 and 32628 present | readiness detail |
| Fabric | peer and orderer **2.5.16** (commit `f871cf9`); CouchDB 3.4.2; fabric-ca 1.5.22 image | `peer version`, image list |
| Chaincode | `landregistry` **1.2.0, sequence 3**, approvals DLAMSP true, NLAMSP true; installed packages 1.0.0, 1.1.0, 1.2.0; event types INITIAL_REGISTRATION, CERTIFICATE_ISSUED, CERTIFICATE_REVOKED, OWNERSHIP_TRANSFER | `fabric_network.py status` |
| Ledger | `landchannel` height **404** on both peers, same block hash | `peer channel getinfo` |
| Keycloak | 26.8.0; five realm roles `citizen`, `surveyor`, `land_officer`, `district_admin`, `national_admin` | realm import |
| Other images | `sl-dlrbvp/api:0.1.0` (built 2026-10-25 18:16 UTC), `sl-dlrbvp/web:0.1.0` (built 2026-10-26 01:19 UTC), SeaweedFS 4.48, postgis 16-3.5 | `docker ps`, `docker inspect` |

### 2.3 Gates re-run for the freeze

| Gate | Result |
|---|---|
| `health_check.py --fabric` | **48/48** PASS |
| Integrity check | **30/30** PASS |
| Ledger scan | 0 failing: registrations MATCH 70; certificates MATCH 18, REVOKED 12, SUPERSEDED 16; transfers MATCH 16 |
| `ruff format --check .` / `ruff check .` | exit 0 (139 files) / exit 0 |
| Secret audit | **52/52** PASS |
| Git-ignore audit | **40/40** PASS; reports the 7 placeholder-valued `.env` secrets by key name (PR1 hard deployment boundary, unchanged) |
| Web release checks | **51/51** PASS (see finding F3 in the completion report) |

A targeted regression of the `c6cfc05` change surface (web portal, Keycloak theme and
provisioner, Compose theme mount) plus the PR1 36-step release proof was then run on the
frozen tree: all gates passed. Results: PR2-M0-COMPLETION.md §3b. Not re-run, because
`c6cfc05` changes no file under `apps/api`, `apps/mobile` or `blockchain/`: the full API
unit and integration suites, the Fabric outage scenarios and the mobile gates (last
results: the PR1-M10 record). Record counts are higher than at M10 because E2E runs add
synthetic records to the development database.

### 2.4 Source-of-truth documents inspected

README, AGENTS.md, PR1-SCOPE, PR1-M0-PLANNING, PR1-LIMITATIONS, PR1-M10-COMPLETION,
DEMO-GUIDE, ARCHITECTURE, ADR index and ADR-0001…0017, DATABASE (with migrations
0001–0012), OWNERSHIP-HISTORY, API, BLOCKCHAIN and chaincode sources, SECURITY,
SETUP, PLATFORM-VALIDATION, and the code that PR2 changes first:
`services/authorization.py`, `services/workflow.py`, `core/security.py`,
`services/applications.py`, `services/review.py`, Keycloak `desired_state.py`.

---

## 3. PR1 → PR2 feature map

Status: **Kept** works and stays; **Extend** works and gets added behaviour; **Partial**
something exists; **New** nothing exists.

| PR2 requirement (prompt §) | PR1 today | Status | PR2 work | Milestone |
|---|---|---|---|---|
| Six roles + public (§4–§11) | 5 realm roles, code map `CAPABILITIES_BY_ROLE`, public verification endpoints | Extend | New `legal_finance_compliance` role, permission catalogue, grants, SoD | M1 |
| Organization / jurisdiction (§12) | `districts`, `administrative_areas` (unseeded), `communities`; no `users` table; no scope enforcement (PR1-LIMITATIONS §3) | New | Users, orgs, memberships, scopes, `ScopeResolver`, SQL filters | M1 |
| Citizen capabilities (§5) | Applications, documents, submit, track, certificates, transfers (request/cancel), recipient code | Extend | Profile, notifications, timeline, rights, incoming transfer response, corrections, complaints, objections, fees, appointments, group representation | M2–M7 |
| Surveyor + QA (§6, §19) | Assigned surveys, offline SQLCipher store, GNSS capture, photos, outbox sync, submit, correction revisions | Extend | QA states and reviews, certification, markers, witnesses, neighbour acknowledgements, accuracy metadata, QA feedback on mobile | M3 |
| Land officer (§7) | Review queue, assign surveyor, accept/correct/reject survey, approve/reject registration, issue certificate, transfer review/approve | Extend | Screening, return, recommend, maker-checker, corrections, restrictions, notices, objections, payment state, timeline | M3–M6 |
| District/community officer (§8) | `district_admin` views; capabilities declared, unused | Partial | Jurisdiction-scoped dashboard, case assignment, community verification, meeting evidence, local objections | M1, M5, M8 |
| Legal/finance/compliance (§9) | — | New | Disputes, restrictions, fees/payments, valuation, audit/compliance workspace | M5, M6, M8 |
| National/system admin (§10) | `/admin` dashboard, blockchain page, certificate revocation | Partial | Users, memberships, orgs, jurisdictions, reference data, templates, flags, workflow settings, integration status | M1, M4, M8, M9 |
| Public (§11, §45) | QR/number verification, PDF check, VALID/INVALID/REVOKED/SUPERSEDED/UNAVAILABLE, owner masked | Extend | Verification v2, published notices, service information | M5, M10 |
| Landholding types and groups (§13–§14) | CUSTOMARY as a value; `institutions.type='COMMUNITY'` | New | Classifications, groups, members, representatives, consent evidence | M2 |
| Rights register (§15) | `ownership_interests` + `ownership_history` (insert-or-close) | Extend | `land_rights` supertype linked to PR1 interests, restrictions, placeholders | M2 |
| Parcel lifecycle (§16) | PROVISIONAL/REGISTERED/SUPERSEDED/RETIRED | Extend | Derived pre-registration stages, INACTIVE/ARCHIVED, status history, overlays. No `REGISTERED` parcel (anchored or awaiting an anchor) changes stored status in M3; a future transition needs a separately authorized design and verification tests (ADR-0022 C-5) | M3 |
| Geometry versioning (§17) | `parcel_geometry_versions` append-only; registered parcels cannot be reshaped | Partial | Versioned boundary corrections with reason, survey, approver, hash. M3: proposals only; applying one to a registered parcel needs M4 maker-checker and M10 `BOUNDARY_VERSIONED` (ADR-0022 C-2) | M3 (proposal), after M4 + M10 (apply) |
| Cadastral/GIS workspace (§18) | Server-side PostGIS validation, overlap trigger, adjacency endpoint, Leaflet map on officer pages | Extend | Map workspace, layers, overlays, search, history, controlled GeoJSON export | M3 |
| Public notice (§20) | — | New | Notices, objection window | M5 |
| Objections and disputes (§21) | — | New | Objection and dispute cases | M5 |
| Restriction checking (§22) | Transfer refuses unanchored/mismatched registration | Partial | Eligibility service | M5 |
| Maker-checker (§23) | Self-decision guard (`review.py:155-170`); revocation admin-only | Partial | Approval requests | M4 |
| Workflow engine (§24) | `services/workflow.py` + per-service logic + DB guards | Partial | Central registry, cases | M4 |
| Tasks and SLA (§25–§26) | Survey assignment only | Partial | Tasks, SLA clocks | M4 |
| Payments (§27) and valuation (§28) | Out of PR1 | New | Payment port with mock adapters; valuation | M6 |
| Document management and verification (§29–§30) | Application documents with SHA-256, versions, removal lifecycle; survey photos; certificate PDFs | Extend | Case documents, links, sensitivity, verification records | M4 |
| Corrections (§31) | `CORRECTION` vocabulary only | Partial | Correction workflow | M3, M4 |
| Transfer v2 (§32) | Whole FREEHOLD_SOLE 1/1 transfer, anchor, supersession, replacement | Extend | Recipient response, eligibility, payment, maker-checker | M4, M7 |
| Unified history (§33) | Domain event tables; ownership history | Partial | Timeline read model | M4 |
| Notifications (§34) | `application_notifications`, 4 types, no API, no channel | Partial | Outbox, templates, in-app, mock email/SMS | M4, M7 |
| Appointments (§35) | — | New | Scheduling | M7 |
| Dashboards (§36) | Officer and admin dashboards with counts (redesigned) | Extend | Six role dashboards | M7, M8 |
| Reporting (§37), data quality (§38), risk (§39) | Counters; `ops/integrity_check.py` (30 invariants), `ops/ledger_scan.py` | Partial | Reports and exports, data-quality engine, risk flags | M8 |
| Legacy digitization (§40), duplicates (§41) | — | New | Digitization workflow; duplicate review | M9 |
| Integration gateway (§42), external verification (§43) | Fabric adapter, S3, Keycloak only | Partial | Ports with modes; service-account verification | M9 |
| Blockchain v2 (§44) | 1.2.0 seq 3, hash-only, 4 event types | Extend | New hash-only events, 1.3.0 seq 4 | M10 |
| Security (§46), audit (§47) | BOLA tests, headers, rate limits (in-process), audit_events append-only | Extend | Jurisdiction, SoD, audit context, audit read API | M1 onward |
| Mobile (§48), low bandwidth (§49) | One RN app, citizen + surveyor modes; Android/iOS native validation PENDING | Extend | Citizen dashboard, notifications, complaints, appointments, QA feedback | M3, M7 |
| Accessibility (§50) | Automated static checks; no screen-reader validation | Extend | Per-milestone automated checks; manual review planned for M12 | all |

---

## 4. Role and permission model

Full matrix: [PR2-ROLE-PERMISSION-MATRIX.md](PR2-ROLE-PERMISSION-MATRIX.md) (ADR-0018).

- Exactly six realm roles: `citizen`, `surveyor`, `land_officer`, `district_admin`
  (displayed "District / Community Officer"), `legal_finance_compliance` (new),
  `national_admin` (displayed "National / System Administrator"). Public stays the absence
  of authentication.
- **User → Role → Permissions → Organization → Jurisdiction → Case**, evaluated in one
  service-layer `authorize()` call. Tokens assert the role only.
- Permissions keep the PR1 `resource:action` syntax; role baseline plus optional,
  audited grants within a role ceiling (for example `survey:qa_review`,
  `application:approve`, `dispute:manage`, `fee:assess`, `audit:read`).
- Separation of duties SoD-1 … SoD-7 (maker ≠ checker, capturer ≠ QA, party ≠ decider,
  no self-granting, no direct edit of authoritative records).
- PR1 behaviour is preserved by migrating land-officer approval powers into grants and
  scoping the PR1 demo users to both seed districts.

## 5. Jurisdiction model

ADR-0019.

```
organizations (NATIONAL_REGISTRY ─┬─ DISTRICT_LAND_OFFICE ─ COMMUNITY_BODY
                                  └─ LANDHOLDING_ORGANIZATION / PARTNER_INSTITUTION)
user_accounts ── user_memberships (org × role × validity) ── membership_scopes
                                                              NATIONAL | DISTRICT
                                                              | ADMIN_AREA | COMMUNITY
geography: districts ─ administrative_areas (CHIEFDOM | WARD | OTHER) ─ communities
resources: application / parcel → (district, admin area, community)
           survey → application; transfer, certificate → parcel;
           case-type records → their case or parcel(s)
```

Rules:

1. Every staff object access resolves the resource's jurisdiction server-side and checks it
   against the caller's active scopes; failure is 403 with no resource detail and a
   `DENIED` audit row.
2. Every list, count, dashboard, report, map layer and export applies the scope in SQL.
3. Citizens are relationship-scoped, never jurisdiction-scoped.
4. Multi-parcel cases: view needs scope over any affected parcel, decide needs all.
5. Draft applications without a district are visible only to their owner and national
   scope.
6. Workers act as `system`, audited.
7. Seed: national registry, two district land offices (WAU, WAR), synthetic
   administrative-area codes, and new single-district staff users to prove isolation.
   Whether Western Area units are chiefdoms, wards or other units: **LEGAL VALIDATION
   REQUIRED** (D-02).

---

## 6. Requirements

The requirement statements are the scope items S2-01 … S2-37 in
[PR2-SCOPE.md](PR2-SCOPE.md) §2, each traced to its prompt section, milestone and ADR,
with the role-level detail in the matrix and the process detail in the workflow catalogue.
Acceptance is §14. Non-functional requirements carried into every milestone:

| ID | Requirement |
|---|---|
| NFR-01 | Server-side authorization, jurisdiction and BOLA checks on every new endpoint; no reliance on UI hiding |
| NFR-02 | Every state change writes an audit row in the same transaction; denials are audited after rollback |
| NFR-03 | No history is deleted or overwritten: records are closed, ended, superseded or versioned |
| NFR-04 | Migrations are incremental from `0012`, preserve PR1 data, are reversible where practical, and are tested on a seeded copy |
| NFR-05 | PR1 regression suite and the 36-step release demo pass at the end of every milestone |
| NFR-06 | Paginated list APIs, compressed images, lazy map loading, retry queues, visible connection status (low bandwidth) |
| NFR-07 | No PII on Fabric, in notification bodies, in public responses or in logs |
| NFR-08 | MOCK and SANDBOX integrations are labelled as such everywhere they appear |
| NFR-09 | Configurable values (durations, thresholds, fees, maker-checker switches) are never presented as statutory |
| NFR-10 | Mobile stays one shared React Native codebase; every mobile dependency checked for Android and iOS; untested iOS labelled `IOS DEVICE VALIDATION PENDING` |
| NFR-11 | Automated accessibility checks for every new web page; no WCAG compliance claim |

---

## 7. Data-model delta

All new tables follow DATABASE.md conventions (`snake_case` plurals, `uuid` keys,
`timestamptz`, declared FKs, `is_synthetic` where people or organizations are held,
append-only via `sl_forbid_mutation` for histories). Migration numbers are indicative.

| Migration (indicative) | New tables | Changes to existing tables | Backfill |
|---|---|---|---|
| `0013` M1 identity and jurisdiction | `user_accounts`, `organizations`, `user_memberships`, `membership_scopes`, `membership_permission_grants` | `parcels.administrative_area_id`, `registration_applications.administrative_area_id` (nullable, same-district FK); `audit_events` v2 columns (nullable) and new `resource_type` values | Organizations, PR1 users' memberships and scopes, migrated land-officer grants |
| `0014` M2 groups and rights (**as implemented**, `0014_pr2m2_land_rights`) | `landholding_classifications`, `landholding_groups`, `landholding_group_members`, `landholding_group_representatives`, `group_consent_records`, `right_types`, `land_rights`, `land_right_events`, `restriction_details`, `parcel_landholding_classifications` (historised parcel classification) | None. *Original plan: a nullable `parcels.landholding_type` column. It was replaced at PR2-M2 by `parcel_landholding_classifications`, so no PR1 parcel row is updated (ADR-0020, PR2-M2-COMPLETION).* | One OWNERSHIP `land_rights` row per PR1 `ownership_interests` row (link only; PR1 rows untouched) |
| `0015` M3 survey QA and boundaries (revised by ADR-0022 C-2, C-4, C-5, C-8; plan text kept. **As implemented:** `0015_pr2m3_survey_qa` (increment 1, `14e4ebd`) and `0016_pr2m3_resurvey_boundary` (increment 2, `e3e9d83`); proposals are `boundary_correction_proposals`, see PR2-M3-COMPLETION and DATABASE.md) | `survey_qa_reviews`, `survey_boundary_markers`, `survey_witnesses`, `survey_neighbour_acknowledgements`, `parcel_status_history`, `boundary_corrections` (proposals only; nothing applies them in M3); an additive `PR1_PRE_QA` legacy record if the M3 design chooses one (OI-4) | `surveys.status` + QA states; survey guard widened (`SUBMITTED_FOR_REVIEW → QA_IN_REVIEW`; `ACCEPTED` only with a `QA_APPROVED` review for the current `capture_version` or `PR1_PRE_QA`; SoD-2 reviewer ≠ `surveys.assigned_surveyor_subject`); `survey_points` accuracy metadata where absent. **No change to `parcel_geometry_versions`** (it already has `version_no` and `source_survey_id`; append-only, no row updated). **No reshape bypass in `parcels_05_guard`.** The parcel guard is widened only to *refuse* every status change away from `REGISTERED`, anchored or awaiting an anchor (C-5); `INACTIVE` / `ARCHIVED` stay unreachable for registered parcels | No UPDATE of final or append-only rows. `PR1_PRE_QA` only for surveys passing L-1 to L-4 (ADR-0022 C-4): an `ACCEPTED` `survey_reviews` row, its `survey_capture_version` = the survey's `capture_version`, `accepted_geometry` not null, `decided_at` before the cut-over recorded when `0015` runs. Recorded additively. Failing surveys and `SUBMITTED_FOR_REVIEW` surveys keep their status and need QA by a reviewer ≠ `surveys.assigned_surveyor_subject`. Migration report: counts passing and failing (with id and failed criterion), counts `SUBMITTED_FOR_REVIEW`, states the handling of each exception |
| `0016` M4 workflow (**renumbered:** `0016` is taken by PR2-M3; PR2-M4 migrations start at `0017_pr2m4_*`, one per increment, downgrade refused, ADR-0023 A-18; the list below is the plan, narrowed by ADR-0023 A-14, P-7 and P-8: no new bucket, registration gains SCREENING, RETURNED_INCOMPLETE and REGISTRY_DECISION_PENDING only, COMMUNITY_REVIEW and PUBLIC_NOTICE wait for M5) | `cases`, `case_parties`, `workflow_tasks`, `sla_policies`, `sla_clock_events`, `approval_policies`, `approval_requests`, `workflow_settings`, `correction_requests`, `correction_events`, `document_types`, `documents`, `document_links`, `document_verifications`, `notification_events` | `registration_applications.status` + SCREENING, RETURNED_INCOMPLETE, COMMUNITY_REVIEW, PUBLIC_NOTICE, REGISTRY_DECISION_PENDING; `ownership_transfers.status` + APPROVAL_PENDING; guards widened | Cases for every PR1 application and transfer; PR1 notifications into the in-app model |
| `0017` M5 notice, objections, disputes | `public_notices`, `objections`, `disputes`, `dispute_parties`, `dispute_subjects`, `dispute_events`, `dispute_decisions`, `referrals`, `eligibility_evaluations` | Decision tables reference `eligibility_evaluation_id` (nullable for PR1 rows) | — |
| `0018` M6 fees and valuation | `fee_schedules`, `fee_items`, `fee_assessments`, `invoices`, `payment_attempts`, `payments`, `receipts`, `fee_waivers`, `reconciliation_runs`, `valuation_requests`, `valuation_inputs`, `valuation_reports` | — | — |
| `0019` M7 citizen experience | `appointments`, `notification_templates`, `notification_deliveries`, `notification_preferences` | `ownership_transfers.status` + AWAITING_RECIPIENT, RECIPIENT_ACCEPTED, RECIPIENT_DECLINED; recipient response columns | — |
| `0020` M8 reporting and quality | `data_quality_runs`, `data_quality_findings`, `risk_flags`, `risk_flag_reviews`, `report_exports` | — | — |
| `0021` M9 legacy and integrations | `legacy_records`, `legacy_record_events`, `party_duplicate_candidates`, `party_duplicate_reviews`, `party_links`, `integration_adapters`, `integration_calls`, `integration_clients` | — | — |
| `0022` M10 blockchain v2 | `ledger_events` | `blockchain_transactions.ledger_event_id` and widened exactly-one-subject CHECK | — |

Object storage: new buckets `sl-dlrbvp-case-documents` and `sl-dlrbvp-legacy-scans` (S3
API only, ADR-0012).

Ledger: chaincode 1.3.0 sequence 4, new key prefix `evt:v1:`; PR1 prefixes unchanged.

Integrity invariants added per milestone (extending the 30 in `app.ops.integrity_check`):
for example, PR1 interest ↔ ownership right link consistent; no `ACCEPTED` survey without
QA approval (except `PR1_PRE_QA`); no registered geometry change without an approved
boundary correction (from M3: none at all until the apply step exists, ADR-0022 C-2); no
`parcel_geometry_versions` row added for an already-registered parcel in M3; no executed
maker-checker action without a distinct checker; no completed protected transaction with a
non-ELIGIBLE evaluation; no state change without audit.

---

## 8. Architecture delta

Unchanged: the modular monolith (ADR-0006), routers → services → repositories, the BFF web
session, mobile PKCE, the Fabric gateway adapter, the anchor worker, S3-only storage,
Docker Compose.

| Area | Added |
|---|---|
| API packages | `app/authz` (catalogue, `authorize()`, `ScopeResolver`), `app/workflow` (definitions, engine, maker-checker), `app/eligibility`, `app/notifications`, `app/payments` (port + mock adapters), `app/integrations` (gateway, modes), `app/reporting`, `app/dataquality`; routers per domain under `/api/v1` |
| Workers | New Compose service `jobs-worker` from the API image: SLA timers, notification delivery, restriction expiry, data-quality runs, reconciliation. Anchor worker unchanged except new `ledger_events` processing in M10 |
| Keycloak | Realm role `legal_finance_compliance`; new synthetic users; service-account clients for external verification (M9); provisioner extended, still idempotent (ADR-0013) |
| Web | Role workspaces under the existing `WorkspaceShell`: officer (GIS workspace, tasks, approvals, notices, objections), district, legal/finance/compliance, national admin (users, memberships, organizations, settings, integrations, data quality); citizen web portal (decision D-09); public notices and verification v2 |
| Mobile | Citizen dashboard, rights, incoming transfers, notifications, complaints, appointments; surveyor QA feedback, markers, witnesses, neighbour acknowledgements; offline outbox gains the new operation types |
| Shared packages | `packages/validation` gains PR2 schemas used by web and mobile |
| Fabric | Chaincode 1.3.0 (generic registry events), adapter 0.4.0 |

---

## 9. Workflow architecture

[PR2-WORKFLOW-CATALOGUE.md](PR2-WORKFLOW-CATALOGUE.md) and ADR-0023.

- One code-defined, versioned transition registry; services call the engine; routers
  translate only.
- Each transition declares permission, scope, required documents, checks, payments,
  survey state, objection/dispute state, maker-checker key, reason requirement,
  notifications, audit action, task and SLA effects.
- Values (durations, switches, required documents and fees per service type) live in
  versioned, audited `workflow_settings`.
- PostgreSQL guard triggers stay and are widened with each new state.
- Cases give every process one key for tasks, jurisdiction, timeline and dashboards.
- The eligibility service is the single place that answers "may this transaction
  complete?", and its persisted result is referenced by the decision.

---

## 10. Threat-model delta

New or widened threats introduced by PR2 (PR1 controls in SECURITY.md stay).

| # | Threat | Control | Gate |
|---|---|---|---|
| T-01 | Cross-jurisdiction BOLA on objects, lists, reports, maps, exports | `authorize()` + SQL scope filters; generated matrix tests | M1+ |
| T-02 | Privilege escalation through grant administration (self-grant, grant beyond ceiling) | SoD-4/5; grants audited; optional maker-checker | M1 |
| T-03 | Maker-checker bypass (same user, replayed or altered payload, stale target) | SoD-1; payload SHA-256; target version check; single execution | M4 |
| T-04 | Party acting officially on own case | SoD-3 with `user_accounts.person_id` | M1, M4 |
| T-05 | Group representative impersonation or stale representation | Active representative record required; history; audit | M2 |
| T-06 | Silent edits of authoritative records by administrators | No permission exists; DB guards; correction workflows only | all |
| T-07 | Public notice disclosure of personal or precise location data | Generalised projection; automated PII scan of public responses | M5 |
| T-08 | Timeline or dispute leakage to other parties | Per-audience redaction; relationship checks | M4, M5 |
| T-09 | Abuse of objection/complaint submission (spam, oversized evidence, PII echo) | Authenticated by default (D-07), rate limits, upload validation | M5, M7 |
| T-10 | Payment reference tampering, duplicate confirmation, mock mistaken for live | Idempotent provider refs; duplicate risk flag; MOCK labels; no card data | M6 |
| T-11 | Bulk exfiltration through exports | Permission + scope; audited `report_exports`; row limits | M8 |
| T-12 | PII in SMS/e-mail bodies | Reference-only templates; template review test | M7 |
| T-13 | External verification client abuse | Per-client permitted facts, rate limits, audit; no PII | M9 |
| T-14 | Real personal data entering through legacy scans or duplicate review | Synthetic-only rule; upload labelling; data-handling notice in UI | M9 |
| T-15 | Configuration tampering (SLA, fees, maker-checker off) | `config.change` maker-checker; versioned settings; audit | M4 |
| T-16 | Chaincode upgrade breaking verification of PR1 anchors | Upgrade rehearsal, ledger scan before/after, rollback plan | M10 |

Carried PR1 limitations that PR2 does not remove unless separately approved: in-memory web
session store, in-process rate limiting, plain HTTP on localhost, placeholder secrets on
this machine, no penetration test.

---

## 11. ADR proposals

All **Proposed** at PR2-M0. Each must be accepted before the milestone that implements it.
Current status: the [ADR index](../architecture/adr/README.md) (as of 2026-11-02: 0018 …
0023 and 0026 accepted; 0027, 0029 and 0030 partially accepted; 0024, 0025 and 0028
Proposed).

| ADR | Title | Needed by |
|---|---|---|
| [0018](../architecture/adr/ADR-0018-pr2-authorization-model.md) | Six roles, permission catalogue, database-held grants | M1 |
| [0019](../architecture/adr/ADR-0019-organizations-and-jurisdiction-scoping.md) | Organizations, memberships, server-side jurisdiction | M1 |
| [0020](../architecture/adr/ADR-0020-parties-and-landholding-groups.md) | Parties, landholding groups, duplicate review | M2 (M9) |
| [0021](../architecture/adr/ADR-0021-rights-interests-restrictions-register.md) | Rights, interests and restrictions register | M2 |
| [0022](../architecture/adr/ADR-0022-parcel-lifecycle-survey-qa-boundary-versions.md) | Parcel lifecycle, survey QA, boundary versions | M3 |
| [0023](../architecture/adr/ADR-0023-workflow-engine-tasks-sla-maker-checker.md) | Workflow engine, cases, tasks, SLA, maker-checker | M4 |
| [0024](../architecture/adr/ADR-0024-notice-objections-disputes-eligibility.md) | Notice, objections, disputes, eligibility | M5 |
| [0025](../architecture/adr/ADR-0025-fees-payments-valuation.md) | Fees, payments, valuation | M6 |
| [0026](../architecture/adr/ADR-0026-document-management-v2.md) | Document management v2 | M4 |
| [0027](../architecture/adr/ADR-0027-notifications-and-integration-gateway.md) | Notifications and integration gateway | M4 (M9) |
| [0028](../architecture/adr/ADR-0028-blockchain-v2-and-verification-v2.md) | Blockchain v2, verification v2, external verification | M10 (M9) |
| [0029](../architecture/adr/ADR-0029-audit-v2-and-unified-timeline.md) | Audit v2 and unified timeline | M1 (M4) |
| [0030](../architecture/adr/ADR-0030-transfer-v2.md) | Transfer v2 | M4 (M7) |

ADR-0009 (national CRS strategy) stays Open; PR2 does not change CRS policy.

---

## 12. Milestone plan

One milestone at a time; each ends with a completion report and **STOP for approval**.
Governance per prompt §58: implement → test → fix → document → `PR2-Mx-COMPLETION.md` →
STOP → approval → baseline commit → SHA recorded in the completion document →
documentation-only SHA-record commit → clean tree verified → STOP. Verified baselines are
never amended, reset or force-pushed.

| Milestone | Delivers | Key exit criterion | ADRs accepted before start | Depends on |
|---|---|---|---|---|
| **M0** Planning & baseline freeze | This document set | Approval of the plan and decisions §16 | — | — |
| **M1** Identity, permissions & jurisdiction | Role 5; permission catalogue and grants; users, organizations, memberships, scopes; `authorize()` and SQL scope filters retrofitted to every PR1 staff endpoint; admin UI for users/memberships/grants; audit v2 columns; role-aware navigation (web, mobile); synthetic staff users per district | Cross-district unauthorized access fails reliably (objects, lists, counts, maps, exports); PR1 regression and 36-step demo pass | 0018, 0019, 0029 (audit part) | M0 |
| **M2** Landholding groups & rights registry | Classifications, groups, members, representatives, consent evidence; `land_rights` linked to PR1 interests; restrictions recorded; right history; citizen rights view | Individual and group rights registered without overwriting history; PR1 anchors still verify | 0020, 0021 | M1 |
| **M3** Survey QA & advanced GIS | QA states and reviews (SoD-2 enforced server-side and in the survey guard), certification, field evidence, mobile QA feedback (shared code); derived lifecycle stages and status history; boundary-correction **proposals** (create, QA, review, track; never applied, registered geometry and anchors unchanged); cadastral workspace with layers, RESTRICTED overlay (recorded, not enforced), DISPUTED overlay unavailable until M5, neighbours, authoritative boundary history, GeoJSON export. Rules: ADR-0022 C-1 … C-8 | A field survey cannot become authoritative without approved QA; ledger scan registrations stay MATCH and no registered parcel's geometry changes | 0022 (accepted 2026-10-28) | M1, M2. Applying a boundary correction is **not** in M3: it depends on M4 (maker-checker) **and** M10 (`BOUNDARY_VERSIONED`) |
| **M4** Workflow, tasks & maker-checker | Workflow engine with PR1 matrices migrated; cases; tasks; SLA; maker-checker; clerical and rights-holder corrections; documents v2 and verification; notification outbox (in-app); timeline; transfer approval maker-checker. Provides the maker-checker that boundary-correction application needs; applying a correction still waits for M10 (ADR-0022 C-2) | Major transactions follow configurable workflows; no checker = maker | 0023, 0026, 0027 (outbox), 0029 (timeline), 0030 (MC part) | M1–M3 |
| **M5** Public notice, objections & disputes | Notices and public notice page; objections; dispute cases; dispute restrictions; eligibility service wired into registration, transfer and rights transactions | A disputed or restricted parcel cannot complete protected transactions | 0024 | M2, M4 |
| **M6** Fees, payments & valuation | Fee configuration, assessment, invoice, mock payment adapters, receipts, waivers (MC), reconciliation; valuation (P1) | Applicable services are assessed, paid or waived, and audited | 0025 | M4 |
| **M7** Citizen & community experience | Citizen dashboard (web per D-09, mobile), group representation, transfer recipient response, complaints, appointments (P1), notification templates and mock channels | Citizen can take part in every major PR2 workflow | 0030 (recipient part), 0027 (channels) | M2–M6 |
| **M8** Administration, reporting & data quality | District, LFC and national dashboards; reports and controlled exports; data-quality engine and dashboard; risk flags (P1); audit/compliance workspace and audit read API | Administrators can monitor operations and integrity | 0029 | M1–M7 |
| **M9** Legacy digitization & integration gateway (P1) | Digitization workflow; duplicate review; integration ports and modes; external verification clients | Legacy evidence and future integrations demonstrable safely, MOCK labelled | 0020 (duplicates), 0027 (gateway), 0028 (external verification) | M4, M8 |
| **M10** Blockchain v2 & verification v2 | `ledger_events`, chaincode 1.3.0 seq 4, adapter 0.4.0, anchors for approved new events, history verification, public verification v2. `BOUNDARY_VERSIONED`, with verification of a parcel whose live geometry differs from its registration anchor, is a prerequisite for applying boundary corrections (ADR-0022 C-2, OI-1) | New integrity events verify on the real development Fabric; PR1 anchors unchanged | 0028 | M2–M5 |
| **M11** End-to-end final prototype | The §53 scenario and its failure demonstrations as automated and scripted runs | All P0 vertical scenarios work end to end | — | M1–M10 |
| **M12** Final validation & demo readiness | Clean-environment install, migrations from `0012`, regression, backup/restore (incl. object storage), real Fabric, security gates, browser, mobile, API, GIS, performance smoke, accessibility, documents, demo scripts, release candidate | **SL-DLRBVP FINAL PROTOTYPE — COMPLETE / DEMO READY**, not production ready | — | M11 |

Placement notes (decision D-12): the prompt's milestone list does not name the correction
workflow, document management or the notification outbox. They are placed where their
dependants need them: boundary correction in M3 (it needs boundary versions; proposal part
only, see the revision below), clerical and
rights-holder correction, documents v2 and the outbox in M4 (workflow guards and effects
need them).

**Revised for boundary correction (owner decision package, 2026-10-28; ADR-0022 C-2).**
M3 holds only the *proposal* part of a boundary correction: create, QA, review and track a
proposed boundary version. Applying a proposal to a registered parcel needs maker-checker
(M4) and the `BOUNDARY_VERSIONED` ledger event with matching verification (M10), both
implemented and verified. No milestone has been assigned to the apply step yet (ADR-0022
OI-2). Clerical, rights-holder correction, documents v2 and the outbox stay in M4.

---

## 13. Risk register

Likelihood (L) and impact (I): H / M / L.

| # | Risk | L | I | Mitigation | Owner milestone |
|---|---|---|---|---|---|
| R-01 | PR2 scope is very large for one team; P0 slips | H | H | Strict P0 first; P1 only when P0 is stable; P2 never planned; milestone exits enforced | all |
| R-02 | Jurisdiction retrofit breaks PR1 endpoints and tests | H | H | PR1 users scoped to both districts; generated matrix tests; PR1 regression gate per milestone | M1 |
| R-03 | Rights generalisation breaks PR1 anchors, certificates or transfers | M | H | ADR-0021 Option A (link, do not rewrite); ledger scan before/after every migration | M2 |
| R-04 | Parcel/survey/application state widening breaks DB guards or clients | M | H | Additive states; guards widened in the same migration; old-state tests kept | M3, M4 |
| R-05 | Legal rules unknown (notices, consent, fees, approvals) | H | M | Configurable values; **LEGAL VALIDATION REQUIRED** everywhere; nothing hard-coded | all |
| R-06 | Mobile cannot be device-validated: no Android SDK, no device setup, Java 27 only (RN needs JDK 17), no macOS | H | H | D-10: install Android toolchain with approval; meanwhile Jest, typecheck, lint, Metro bundles for both platforms; labels `ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`; citizen web portal (D-09) for demo coverage | M3, M7, M12 |
| R-07 | Chaincode upgrade fails or alters verification | M | H | Rehearse on a scratch network; ledger scan before/after; rollback to 1.2.0 seq 3 definition | M10 |
| R-08 | Placeholder secrets (7 of 9) remain on this machine | Certain | M (local) / H (shared) | Hard deployment boundary kept; new PR2 secrets strong from the start; rotation plan D-11 | M1, M12 |
| R-09 | In-memory web session store and in-process rate limits | Certain | M | Recorded limitation; single-process demo; replacement needs an ADR | M12 |
| R-10 | Performance drops with scope joins, timeline unions and map layers | M | M | Indexes on scope columns; pagination; performance smoke each milestone | M1, M3, M8 |
| R-11 | Synthetic data drifts toward realism (real place names, real people) | M | H | Synthetic codes for areas; name lists reviewed; `is_synthetic` checks | M1, M2, M9 |
| R-12 | Commits made outside the milestone governance (as `c6cfc05`) | M | M | Report under §59; SHA records per milestone; D-08 freeze | all |
| R-13 | Agent terminal instability on this machine (shell tool returns −1) | H | L | Harness scripts in `.m7-results/`, results outside Git | all |
| R-14 | Unexplained PostgreSQL crash (PR1-M10 F7) recurs | L | M | Integrity and ledger scans after long test runs; record, do not hide | all |
| R-15 | Test suite runtime grows beyond practical limits (PR1 unit suite 859 s) | H | M | Test markers per milestone; parallel DB fixtures; full run at milestone end | all |
| R-16 | Too few synthetic staff users to prove isolation and maker-checker (one officer today) | Certain | M | New users per district and per grant (M1) | M1 |
| R-17 | Mock payments or notifications mistaken for live | M | H | Mode labels in API, UI, receipts; tests assert labels | M6, M7, M9 |
| R-18 | Accessibility overstated | M | M | Automated checks only, no WCAG claim; manual review planned for M12 | all |
| R-19 | PR1 downgrades from `0009` are refused; PR2 migrations may also be one-way | M | M | Backup before each migration; reversible where practical; one-way steps named in the completion report | all |
| R-20 | Web automated a11y crawl coverage depends on data order (F3) | Certain | L | Make the crawl deterministic at the start of M1 | M1 |

---

## 14. Acceptance criteria

DoD = prompt §63 item; Demo = prompt §53. "PR1-compat config" means the maker-checker
switches that PR1 scenarios do not know about are off (D-05).

| # | Criterion | Trace | Milestone |
|---|---|---|---|
| AC2-01 | Each of the six roles signs in through Keycloak and receives exactly the permissions of the matrix (generated test over every permission × role) | DoD 1 | M1 |
| AC2-02 | Public verification works without authentication and returns only the minimised projection | DoD 2 | M1, M10 |
| AC2-03 | A user scoped to one district is refused objects and sees no records of another district in lists, counts, maps, reports and exports | DoD 3, Demo | M1 |
| AC2-04 | Grants beyond the role ceiling and self-grants are refused and audited | §46 | M1 |
| AC2-05 | Individual and group (family/community) rights can be registered | DoD 4 | M2 |
| AC2-06 | A citizen acts for a group only while an active representative record exists | §14 | M2 |
| AC2-07 | Rights are opened, ended or cancelled, never edited or deleted; history complete | DoD 5 | M2 |
| AC2-08 | An active restriction blocks the transactions it lists | DoD 10, Demo | M5 |
| AC2-09 | A survey cannot reach registry acceptance without an approved QA review for its current capture revision. Only surveys passing **all** of L-1 to L-4 carry `PR1_PRE_QA` (ADR-0022 C-4): an `ACCEPTED` `survey_reviews` row; its `survey_capture_version` = the survey's `capture_version`; its `accepted_geometry` not null; its `decided_at` before the cut-over recorded when `0015` runs. `PR1_PRE_QA` is shown as "Accepted under PR1 (pre-QA)", never as QA-approved. Failing surveys and surveys `SUBMITTED_FOR_REVIEW` at migration need QA by a reviewer ≠ `surveys.assigned_surveyor_subject`; no stored survey status is remapped; review history stays append-only. Tests cover each criterion failing on its own. The migration report counts passing and failing surveys (id and failed criterion) and states how each exception is handled. The refusal is proven at the API and directly against the database guard | DoD 6 | M3 |
| AC2-10 | The capturing surveyor cannot QA or certify their own survey (SoD-2: reviewer subject ≠ `surveys.assigned_surveyor_subject`), refused by the service and by the persistence guard, not only hidden in the UI | §6 | M3 |
| AC2-11 | GIS workspace shows layers, status overlays, neighbours, overlaps and boundary history; export is jurisdiction-filtered and audited. RESTRICTED overlay = recorded restriction evidence labelled "not enforced", only for `restriction:view` holders in scope; DISPUTED overlay omitted or shown as unavailable until M5, never synthetic | DoD 7 | M3 |
| AC2-12 | A boundary correction creates a new version; the previous geometry and its hash remain. **Split by ADR-0022 C-2:** M3 proves a *proposed* boundary version is recorded, QA'd and reviewed with its own geometry hash, labelled as not applied, while the registered geometry, its `parcel_geometry_versions` history and its anchor are unchanged. The applied new version needs M4 maker-checker and M10 `BOUNDARY_VERSIONED` | §17, Demo | M3 (proposal); apply after M4 + M10 |
| AC2-13 | A public notice uses a configured duration and shows only generalised parcel details | DoD 8 | M5 |
| AC2-14 | An open objection blocks the registry decision until decided | DoD 9, Demo | M5 |
| AC2-15 | A dispute case runs its lifecycle with full history; an active dispute blocks a transfer | DoD 9, Demo | M5 |
| AC2-16 | Eligibility results are persisted, referenced by the decision, and show UNAVAILABLE distinctly from FAIL | §22 | M5 |
| AC2-17 | Fees are assessed, paid through a labelled mock adapter or waived with maker-checker; receipts issued; reconciliation reports exceptions | DoD 11, Demo | M6 |
| AC2-18 | Transitions happen only through the workflow engine; the database refuses illegal transitions directly | DoD 12 | M4 |
| AC2-19 | Tasks are created and closed by transitions; overdue tasks are detected | DoD 12 | M4 |
| AC2-20 | Maker-checker: checker ≠ maker; the stored payload is executed; a changed target expires the request | DoD 13, Demo | M4 |
| AC2-21 | Corrections preserve history; a clerical correction cannot change a holder, share or boundary. In M3 a boundary correction exists only as a proposal (AC2-12) | DoD 14 | M3, M4 |
| AC2-22 | Transfer v2: recipient acceptance, eligibility, payment, maker-checker, PR1 close-and-open and history | DoD 15, Demo | M4, M7 |
| AC2-23 | New ledger events anchor and verify on the real development Fabric; outage gives UNAVAILABLE; recovery completes | DoD 16, Demo | M10 |
| AC2-24 | Certificates verify; a tampered PDF gives MISMATCH; revoked and superseded states display correctly | DoD 17–18, Demo | M10 |
| AC2-25 | Reports listed in prompt §37 exist, are jurisdiction-filtered, and every export is audited | DoD 19 | M8 |
| AC2-26 | Every state change has an audit row with v2 context; the unified timeline lists the §33 sequence for the demo parcel | DoD 20 | M4, M11 |
| AC2-27 | Automated privacy scan: public endpoints and notices expose no owner name, contact, document, coordinates or private history | DoD 21, Demo | M5, M10, M12 |
| AC2-28 | Backup and restore cover PostgreSQL (all PR2 tables) and object storage | DoD 22 | M12 |
| AC2-29 | PR1 regression: PR1 unit and integration suites pass on the PR2 tree (PR1-compat config), and so does the PR1 master demo. Up to M2 the demo is its 36 PR1 steps. From M3 it is the 36 PR1 steps plus one inserted, mandatory QA step before registry acceptance (PR1 step 14), performed by a synthetic QA surveyor who is not the assigned surveyor. The QA gate is never configured off, and tests that accepted surveys directly gain the QA step without losing assertions (ADR-0022 C-4) | §55 | every milestone |
| AC2-30 | All PR1 registration, certificate and transfer anchors verify identically after every migration (ledger scan 0 failing) | §55 | every milestone |
| AC2-31 | Every migration upgrades a seeded `0012` copy without data loss and has tests; reversibility stated | §54 | every milestone |
| AC2-32 | The full §53 scenario passes end to end, with each listed failure demonstration | DoD 23 | M11 |
| AC2-33 | All critical tests pass and the §60 security gates pass at each milestone | DoD 24 | every milestone |
| AC2-34 | Source-of-truth documents match the implementation | DoD 25 | every milestone |
| AC2-35 | In-app notifications are delivered; email/SMS adapters are labelled MOCK and their bodies contain no PII | §34 | M4, M7 |
| AC2-36 | Data-quality rules of prompt §38 run; every finding is explained or resolved | §38, Demo | M8 |
| AC2-37 | Digitized legacy records never become authoritative without the approval step (P1) | §40, Demo | M9 |
| AC2-38 | Duplicate review never merges automatically (P1) | §41 | M9 |
| AC2-39 | Integration modes are shown everywhere; MOCK is never presented as live (P1) | §42 | M9 |
| AC2-40 | Mobile remains one app with role-aware navigation; typecheck, lint, Jest and Android/iOS release bundles pass; native validation status reported with the PENDING labels unless actually performed. M3 QA feedback uses the same API contracts and states as the web QA workflow | §48, ADR-0011 | M3, M7, M12 |
| AC2-41 | No PR2-M3 workflow changes the geometry, the stored status or the registration anchor of a `REGISTERED` parcel, whether its anchor is confirmed or still awaiting confirmation. Evidence: ledger scan registrations stay MATCH before and after M3; no `parcel_geometry_versions` row is added for an already-registered parcel and no existing row is updated; a direct database attempt to move a `REGISTERED` parcel to any other status is refused by the parcel guard; and no API route performs such a change. Boundary *proposals* never touch the parcel (ADR-0022 C-2, C-5, C-8). A future lifecycle transition needs a separately authorized design and verification tests proving that existing registrations still verify | §17, §44, §55 | M3 |

---

## 15. Test strategy

| Layer | What | Where / how |
|---|---|---|
| Unit | Permission catalogue, effective-permission calculation, scope resolution, workflow definitions, eligibility checks, canonical payloads | `apps/api/tests`, pytest |
| Database | New constraints, guard triggers, append-only rules, backfills, integrity invariants | `tests/db`, scratch databases from migrations |
| PostGIS | QA checks, boundary versions, overlays, export geometry, zone guard unchanged | `tests/db` with `gis_helpers` |
| Migration | Upgrade a seeded `0012` copy (restored from a `db_backup.py` dump) to each new head; compare PR1 row fingerprints; ledger scan | per milestone |
| Authorization | Generated from the matrix: every endpoint × role × in-scope / out-of-scope × relationship, positive and negative, with audit assertions | `tests/authz` (new) |
| API integration | Live Keycloak, PostGIS, S3, Fabric (SETUP §4a) | integration suite |
| Keycloak | Provisioner idempotency (`changes applied: 0` on the second run), new role and users, service-account clients | `keycloak-init` ×2 |
| Web | Typecheck, lint, build; HTTP E2E scripts extended per workspace; automated security headers and accessibility (crawl made deterministic, F3) | `web-auth-e2e.ps1`, `web-officer-e2e.ps1`, `web_release_checks.py` |
| Mobile | Typecheck, lint, Jest, Android and iOS Metro release bundles; native Android runs only after the D-10 toolchain is actually installed and a build or device run is actually performed (preparation approved 2026-10-28, §16a); iOS stays `IOS DEVICE VALIDATION PENDING` | `pnpm --filter @sl-dlrbvp/mobile …` |
| Fabric | Chaincode unit tests; real-network scenarios incl. outage and restart for new event types; no faked success | `fabric_scenarios.py` |
| Regression | PR1 suites and the 36-step master demo at every milestone end | `test_m10_release_vertical.py` |
| E2E | The §53 scenario and failure demonstrations | M11 |
| Security gates (§60) | RBAC, jurisdiction, BOLA, secret audit, git-ignore audit, error sanitisation, public privacy scan, file access, injection tests, object-storage access, audit completeness | every milestone |
| Performance smoke | Medians and maxima for login, lists, map layers, verification, eligibility | M1, M3, M8, M12 (not a capacity claim) |
| Failure and recovery | Fabric outage, worker crash, unknown outcome, backup/restore | M10, M12 |

Exact pass meaning stays AGENTS.md §6.1 (exit 0 for each command, rebuilt images). Evidence
goes outside the repository. Tests use synthetic users and data only.

---

## 16. Decisions required at PR2-M0 approval

| # | Decision | Recommendation |
|---|---|---|
| D-01 | Role technical ids | Keep `district_admin` and `national_admin` (display names change); new role `legal_finance_compliance` |
| D-02 | Seed geography and chiefdoms | Keep Western Area Urban and Rural only (locked seed geography); synthetic sub-district areas with neutral codes; chiefdom scope tested with test-only rows. Alternative: add one synthetic provincial district inside UTM 28N, which changes PR1-SCOPE seed geography |
| D-03 | Out-of-scope staff object access | 403 without detail, consistent with the PR1 citizen BOLA convention; lists filtered |
| D-04 | Parcel lifecycle | ADR-0022 Option A: derived pre-registration stages; DISPUTED/RESTRICTED as overlays |
| D-05 | Maker-checker defaults | PR2 demo configuration: on for `registration.final`, `transfer.sensitive`, `certificate.revoke`, `restriction.release`, `boundary.correction`, `correction.ownership`, `fee.waiver`, `config.change`, `integration.mode_change`. PR1 regression runs with a documented PR1-compat configuration |
| D-06 | S2-24 documents v2 and S2-25 blockchain v2 | Treat as P0 (P0 items depend on them) |
| D-07 | Who may submit an objection | Authenticated citizens only in PR2; public reads notices. **LEGAL VALIDATION REQUIRED** for the real rule |
| D-08 | PR1 baseline freeze | Treat `c6cfc05` as the frozen PR1 final baseline (PR1-RC1 plus the approved-in-session UI refresh); record `a8d25db` as the M10 baseline in place of `PENDING-M10-BASELINE-SHA` in a documentation-only commit; no rewrite. An annotated local tag `pr1-final` is optional and pushed only on request |
| D-09 | Citizen web portal | Add citizen pages to the Next.js portal for the P0 citizen features, keeping mobile citizen mode at parity for core flows; shared schemas in `packages/validation` |
| D-10 | Mobile toolchain on this machine | Install JDK 17, Android SDK/platform tools and use a USB device with `adb reverse` (needs your approval for installs) before M3; otherwise mobile stays `ANDROID NATIVE FIELD VALIDATION PENDING` |
| D-11 | Placeholder secrets | Keep the PR1 decision for local work; generate strong values for every new PR2 secret; rotate the seven placeholders in the M12 clean-environment validation |
| D-12 | Milestone placement of corrections, documents v2 and the notification outbox | As in §12 placement notes |
| D-13 | Committing PR2-M0 | Baseline commit `docs: complete PR2 M0 planning and baseline freeze`, then SHA-record commit; push only on request |

## 16a. PR2-M3 decision package (owner-approved 2026-10-28)

The project owner approved six primary decisions for documentation and architecture
clarification: rows M3-1 to M3-6. Row M3-4a is not a seventh package decision. It is an
additional clarification recorded during the pre-commit review, resolving ADR-0022 OI-6.
OI-5 was resolved in the same review inside decision M3-4. **PR2-M3 implementation is
not authorized** by any of them. It needs a separate explicit authorization. Binding
detail: ADR-0022, "Acceptance clarifications" C-1 … C-8 and open issues OI-1 … OI-9. OI-9 records the missing parcel-only `RESURVEY` path as an M3 design
dependency, not an authorization.

| # | Decision | Recorded effect |
|---|---|---|
| M3-1 | ADR-0022 and the M3 architecture | ADR-0022 **Accepted — Option A** (confirms D-04), with clarifications. Survey QA, registry review, first registration and boundary-correction application are separate controls (C-1) |
| M3-2 | Proposed boundary changes versus authoritative geometry | M3 creates, QAs, reviews and tracks *proposed* boundary versions only. Registered geometry, `parcel_geometry_versions` and registration anchors stay unchanged. Applying a correction needs M4 maker-checker **and** M10 `BOUNDARY_VERSIONED` with matching verification, both implemented and verified (C-2). Revises the D-12 placement note (§12) |
| M3-3 | Separation of duties and maker-checker | SoD-2 is enforced in the service and at the persistence boundary. QA approval is not maker-checker approval. M3 has no route that applies a boundary correction (C-3) |
| M3-4 | QA gate, PR1 compatibility, migration | `PR1_PRE_QA` covers only surveys passing the legacy acceptance test L-1 to L-4 (resolves ADR-0022 OI-5). It is recorded additively and never presented as QA-approved. Failing surveys and `SUBMITTED_FOR_REVIEW` surveys keep their state and need explicit QA. The migration report counts both groups and the exceptions. The demo is the 36 PR1 steps plus a mandatory QA step, and the gate is never switched off (C-4; AC2-09, AC2-29). D-05's PR1-compat configuration covers maker-checker switches only |
| M3-4a | *Additional clarification, pre-commit review (not a package decision):* registered-parcel status during M3 (resolves ADR-0022 OI-6) | No stored-status change away from `REGISTERED`, anchored or awaiting an anchor. Refused by the service and the parcel guard. Any future transition needs a separately authorized design and verification tests (C-5, AC2-41) |
| M3-5 | Android toolchain preparation and mobile QA feedback | D-10 is approved **as preparation and planning only**. Prerequisites are listed below. Nothing is installed by this decision, and no build or device result is claimed (C-7) |
| M3-6 | DISPUTED and RESTRICTED overlays | RESTRICTED = recorded restriction evidence, labelled "not enforced", visible only to `restriction:view` holders in scope. DISPUTED is omitted or shown as unavailable until M5, and never synthetic (C-6) |

**D-10 prerequisites, verified from the repository on 2026-10-28 (read-only):**

- The app uses React Native `0.87.1` with the new architecture and Hermes enabled
  (`apps/mobile/android/gradle.properties`).
- The Gradle wrapper is `9.4.1`.
- `apps/mobile/android/build.gradle` declares compileSdk 37, targetSdk 36 and minSdk 24,
  Build-Tools `37.0.0`, NDK `27.1.12297006` and Kotlin `2.2.0`.
- JDK 17 is the version recommended by the React Native environment-setup guide, and the
  version planned by D-10. No JDK, SDK or build has been installed or run.
- The Android SDK command-line tools and platform-tools (`adb`) are needed, with the SDK
  packages above.
- A USB-debuggable Android device is needed, with `adb reverse` for the API port (`8000`,
  `apps/mobile/src/config/env.ts`) and for the Keycloak issuer address that the API
  advertises at sign-in (discovered by `src/features/auth/authService.ts`).
- State of this machine (re-checked 2026-10-28): `JAVA_HOME` and `ANDROID_HOME` are
  unset, there is no `%LOCALAPPDATA%\Android\Sdk`, and `adb` is not on the PATH.
- Installing anything needs its own execution step under an authorized milestone.
- `SETUP.md` gains an Android section only after the steps have been performed and
  checked.
- Labels stay `ANDROID NATIVE FIELD VALIDATION PENDING` and
  `IOS DEVICE VALIDATION PENDING`.

## 16b. PR2-M4 decision package (owner-accepted 2026-11-02)

On 2026-11-02 the project owner formally closed PR2-M3, accepted the PR2-M4 decision
package and authorized PR2-M4 increments **M4-0** (documentation alignment) and **M4-A**
(code-defined workflow registry) only. Each later increment needs the owner's review of
the previous increment's report. Binding detail: ADR-0023 "Acceptance clarifications"
A-1 … A-19 and P-1 … P-9; ADR-0026, ADR-0027, ADR-0029 and ADR-0030 acceptance sections;
ADR-0022 "PR2-M3 closure and PR2-M4 decisions"; report `PR2-M4-COMPLETION.md`.

| Topic | Accepted decision |
|---|---|
| Transitions | Code-defined transitions, guards and effects; only permitted values are configurable; no administrator-defined graphs (A-1 … A-3) |
| Mandatory policies | `boundary.correction` and `config.change` can never be disabled (A-4, A-6; resolves ADR-0022 OI-3) |
| Boundary corrections | Source-survey QA reviewer is neither maker nor checker (A-5; resolves OI-7). No boundary correction is executed or applied in M4; OI-2 stays a hard deferral (A-11) |
| Separation of duties | SoD-1 and SoD-3 enforced at the database boundary too (A-7); checker eligibility re-read from PostgreSQL at decision time (A-8); a changed target version expires a request (A-9) |
| Corrections | CLERICAL and RIGHTS_HOLDER only (A-10); clerical never touches certificate snapshots or anchor payloads (A-12); rights-holder excludes OWNERSHIP rights (A-13) |
| Documents, notifications, timeline | DOCUMENTS bucket, prefix `case_documents/` (A-14); in-app notifications only (A-15); staff timeline is a redacted read-only SQL read model (A-16) |
| Runtime and migrations | Jobs worker from the existing API image (A-17); migrations from `0017_pr2m4_*`, downgrade refused (A-18) |
| Scope | M5 eligibility and notices and M6 fees stay out (A-19); D-05 demo settings with a fixture-only PR1-compatibility profile (P-2); increment order M4-0 … M4-I (P-9) |

---

## 17. Legal validation register (PR2)

Each item stays **LEGAL VALIDATION REQUIRED** until confirmed by the competent Sierra Leone
institutions and qualified legal counsel; the prototype uses configurable placeholders.

- Which office may screen, approve, register, restrict, release, revoke or correct.
- Legal status and naming of parcel lifecycle states and survey certification.
- Who may QA, certify or attest a survey; survey QA tolerances.
- Legal effect of a boundary change or correction, and who may approve one.
- Witness and neighbouring-landholder acknowledgement requirements for a survey.
- Family and community land: membership, representation, consent and any thresholds.
- Right types, their legal effect and priority; mortgage, lien, easement and acquisition
  notice rules.
- Public notice requirement, duration, publication channel and who may object.
- Dispute procedure, mediation, hearings, decisions, referral and appeal routes.
- Fees, waivers, exemptions, taxes, stamp duty and valuation methods.
- Transfer formalities, transferee consent and approval requirements.
- Legal effect of certificates, ledger records and digitized legacy records.
- Western Area administrative units (chiefdoms, wards or other) and office jurisdictions.
- Data protection obligations for any future non-synthetic data.
