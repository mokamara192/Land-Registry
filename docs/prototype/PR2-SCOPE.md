# PR2-SCOPE — Authoritative scope for Prototype Release 2 (Final Prototype)

**Status:** Proposed at PR2-M0 (2026-10-26). It became the PR2 scope baseline with the
PR2-M0 baseline (`30aea09`, record `3008355`). Changes after that require explicit approval
and an entry in §6. The baseline is a planning scope: each milestone still needs its own
authorization (§5a). PR2-M3 was authorized on 2026-10-28 and closed on 2026-11-02. PR2-M4
was authorized on 2026-11-02 for increments M4-0 and M4-A only; PR2-M5 onwards is not
authorized.
**Requirements baseline:** `SL-DLRBVP_PR2_Master_AI_Development_Prompt.md`.
**Plan:** [PR2-M0-PLANNING.md](PR2-M0-PLANNING.md). **Builds on:** PR1-RC1
([PR1-SCOPE.md](PR1-SCOPE.md), [PR1-LIMITATIONS.md](PR1-LIMITATIONS.md)).

> **PROTOTYPE.** PR2 does not legally register land, does not issue legally binding Sierra
> Leone titles, does not replace any authorised institution, makes no binding legal
> determination and adjudicates no dispute. All data is synthetic. Certificates keep
> **"PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE"** and **"SL-DLRBVP Prototype Registry
> Authority"**. Every uncertain legal, cadastral, institutional or regulatory rule is
> **LEGAL VALIDATION REQUIRED**.

## 1. Principle

PR2 is an extension of PR1, not a rewrite. Every PR1 capability, record, anchor, QR
reference and certificate stays valid (§4). The locked stack is unchanged (AGENTS.md §3).

## 2. In scope

Priority per prompt §51: **P0** mandatory, **P1** if P0 is stable, **P2** only if P0 and
P1 remain stable. Milestone = planned PR2 milestone (PR2-M0-PLANNING §12).

### 2.1 P0 — mandatory final prototype

| # | Capability | Requirement summary (prompt §) | Milestone | ADR |
|---|---|---|---|---|
| S2-01 | Six-role authorization | Six realm roles + public; permission catalogue; grants within role ceiling; SoD rules (§4–§11) | M1 | 0018 |
| S2-02 | Organization and jurisdiction scoping | Users, organizations, memberships, scopes; server-side object, list, report and export filtering; cross-district denial (§12) | M1 | 0019 |
| S2-03 | Enhanced citizen portal | Dashboard, timeline, notifications, rights, certificates, transfers (incl. incoming), corrections, complaints, objections, fees and receipts, group representation (§5, §36, §48) | M7 (built up from M2) | 0018 |
| S2-04 | Survey QA | QA between field capture and registry review; return for correction; certification grant; SoD-2 enforced server-side and at the persistence boundary (§6, §19). `ACCEPTED` requires a `QA_APPROVED` review for the current revision; `PR1_PRE_QA` marks only legacy surveys passing L-1 to L-4 (ADR-0022 C-4; never shown as QA-approved); failing surveys and surveys `SUBMITTED_FOR_REVIEW` at migration need QA by a reviewer ≠ `surveys.assigned_surveyor_subject`; mobile QA feedback in shared code (ADR-0022 C-3, C-4, C-7). **As delivered (2026-10-29, §6): the QA gate, the legacy QA route and the web QA pages are built. Mobile QA feedback (C-7) implemented 2026-10-31 (first version in `c4f733a`; structured follow-up committed separately on 2026-11-02) (§6): the surveyor app shows the QA return reason and the returned revision from a structured `qaFeedback` field added to the existing assigned-survey response (derived from the authoritative QA review, never from instruction text); no QA review record, review time, `QA_IN_REVIEW` or `QA_APPROVED` is shown to the surveyor (no surveyor endpoint exists); not run on a device** | M3 | 0022 |
| S2-05 | Family/community landholding framework | Landholding classifications; groups, members, representatives (history), consent/acknowledgement evidence (§13–§14) | M2 | 0020 |
| S2-06 | Rights/interests framework | General rights register with types, holders, status, dates, source, approval, history; PR1 ownership preserved (§15) | M2 | 0021 |
| S2-07 | Public notice | Configurable notice per service type, generalised public details, objection window, effect on workflow (§20) | M5 | 0024 |
| S2-08 | Objection and dispute management | Objections; dispute cases with parties, subjects, evidence, mediation/hearing events, decisions, referrals, closure, appeal placeholder (§21) | M5 | 0024 |
| S2-09 | Restrictions | Court/administrative/dispute restrictions and encumbrance placeholders; apply, release (MC), expire; history (§15, §22) | M2 (record), M5 (blocking) | 0021, 0024 |
| S2-10 | Transaction eligibility | Automatic checks before registration, transfer and rights transactions with a persisted PASS/FAIL/UNAVAILABLE result (§22) | M5 | 0024 |
| S2-11 | Maker-checker | Configurable two-person approval for sensitive actions; payload-bound requests (§23) | M4 | 0023 |
| S2-12 | Workflow engine and tasks | Central code-defined transitions with guards and effects; cases; tasks; SLA tracking (§24–§26) | M4 | 0023 |
| S2-13 | Fee and payment framework | Assessment, invoice, payment attempt, confirmation, receipt, reconciliation; mock mobile money, bank reference, cashier, waiver; no card data (§27) | M6 | 0025 |
| S2-14 | Stronger GIS | Officer cadastral workspace: national/district map, search, boundaries, layers, status overlays, neighbours, overlap, history, controlled GeoJSON export; CRS policy unchanged (§18). Overlays (ADR-0022 C-6): RESTRICTED shows recorded restriction evidence, labelled "not enforced", only to `restriction:view` holders in scope; DISPUTED is omitted or shown as unavailable until PR2-M5 provides an authoritative dispute source, never synthetic. Boundary-correction proposals are shown apart from authoritative boundary history. **As delivered (2026-10-29, §6): a per-parcel GIS QA workspace (boundary and status history with hashes, neighbours in scope, overlays as above, resurvey cases, proposals) and a per-parcel audited GeoJSON export behind the `gis:export` grant; no national/district map, search or layer switching** | M3 | 0022 |
| S2-15 | Geometry versioning | Parcel boundary versions with reason, survey, approver, hashes, audit; no overwrite (§17). M3: proposed versions only; registered geometry, `parcel_geometry_versions` (append-only, no row updated) and registration anchors unchanged. A new authoritative version of a registered parcel needs M4 maker-checker and M10 `BOUNDARY_VERSIONED` (ADR-0022 C-2, C-8) | M3 (proposal); apply after M4 + M10 | 0022, 0023, 0028 |
| S2-16 | Correction workflow | Clerical, boundary and rights-holder corrections with evidence, review, approval, new version, history kept (§31). Boundary: proposal in M3, application not before M4 + M10 (milestone not yet assigned, ADR-0022 OI-2). **M4 (2026-11-02, §6): CLERICAL and RIGHTS_HOLDER only; clerical never changes a certificate snapshot or anchor payload; rights-holder excludes OWNERSHIP rights; no boundary correction executed or applied** | M3 (boundary proposal), M4 | 0022, 0023 |
| S2-17 | Improved transfers | Recipient confirmation, eligibility, restriction and dispute checks, payment check, maker-checker, notifications; PR1 whole-interest scope kept (§32) | M4, M7 | 0030 |
| S2-18 | Dashboards | Citizen, surveyor, land officer, district, legal/finance/compliance (permission-driven widgets), national (§36) | M7, M8 | — |
| S2-19 | Notifications | Event-driven in-app delivery; email-ready and SMS-ready channels as MOCK/DISABLED adapters; templates (§34) | M4 (outbox), M7 | 0027 |
| S2-20 | Reporting | Listed reports with controlled CSV/PDF export, jurisdiction-filtered (§37) | M8 | 0029 |
| S2-21 | Data quality | Data-quality rules and dashboard; no unexplained violation ignored (§38) | M8 | — |
| S2-22 | Enhanced public verification | Verification v2 page and statuses; UNAVAILABLE ≠ INVALID; owner masked (§11, §45) | M10 | 0028 |
| S2-23 | Complete audit history | Audit v2 context; unified parcel/case timeline; audit read API (§33, §47) | M1 (audit), M4 (timeline) | 0029 |
| S2-24 | Document management and verification | Case documents, versions, sensitivity, access rules, verification records separate from originals (§29–§30) | M4 | 0026 |
| S2-25 | Blockchain v2 | New hash-only canonical events where justified; chaincode 1.3.0 seq 4; PR1 anchors still verify (§44) | M10 | 0028 |

S2-24 and S2-25 are not in the prompt's P0 list by name but are required by P0 items
(document verification gates workflows; "complete audit history" and the M10 milestone
need ledger events). Recorded as decision D-06.

### 2.2 P1 — strongly recommended

| # | Capability | Milestone | ADR |
|---|---|---|---|
| S2-30 | Valuation workflow (assessor-entered values, no formula) | M6 | 0025 |
| S2-31 | Appointments and scheduling (survey, inspection, citizen, mediation, hearing, community meeting) | M7 | 0023 |
| S2-32 | Legacy record digitization (scan → metadata → index → QA → link → verify → approve; never automatically authoritative) | M9 | 0023, 0026 |
| S2-33 | Duplicate person/entity review (no auto-merge) | M9 | 0020 |
| S2-34 | Risk/fraud indicators (LOW/MEDIUM/HIGH/CRITICAL, human review, never decides ownership) | M8 | — |
| S2-35 | Advanced district analytics | M8 | — |
| S2-36 | External integration gateway (REAL/SANDBOX/MOCK/DISABLED; MOCK never shown as live) | M9 | 0027 |
| S2-37 | Authorized external verification (service-account clients, limited facts, no PII) | M9 | 0028 |

### 2.3 P2 — enhancement only

Deeper analytics, richer map exports, additional mock integrations, advanced performance
dashboards, additional low-bandwidth enhancements. Not planned into any milestone; taken
up only by explicit approval after M11.

### 2.4 Cross-cutting (every milestone)

Security (§46, §60 gates), audit (§47), low-bandwidth design (§49: pagination, compressed
images, lazy map loading, retry queues, connection status), accessibility (§50, no WCAG
claim), one shared React Native app with role-aware navigation (§48, ADR-0001/0011),
backward compatibility (§55), non-destructive migrations (§54).

## 3. Out of scope

| Item | Status |
|---|---|
| Partial-share transfers, inheritance/succession, multiple sellers/buyers, subdivision/amalgamation workflows, mortgages/leases/easements as full lifecycles | **OUT OF PR2 / LEGAL VALIDATION REQUIRED** unless separately approved (prompt §32). Mortgage/lien and easement exist only as placeholder right types |
| Real integrations (identity registry, courts, payment providers, SMS/e-mail providers, revenue, planning, environment, mining, agriculture) | MOCK or DISABLED adapters only |
| Real money, card payments | Never |
| Automated adjudication, automated ownership decisions from risk scores | Never |
| Statutory durations, thresholds, formulas, taxes | Configurable synthetic values, **LEGAL VALIDATION REQUIRED** |
| Kubernetes, HA, multi-region, production PKI/HSM, production Fabric topology | Out (locked) |
| Production readiness, legal authority, government approval, national deployment readiness | Never claimed (prompt §64) |
| Real personal data | Never |

**Prohibited (unchanged from PR1):** Flutter or separate native apps, text coordinate
storage, Ethereum/public chains, tokens/NFTs/cryptocurrency, simulated ledger responses,
personal data on-chain, client-side overlap or validity logic, hard-coded secrets, real
authority branding, unnecessary microservices, undocumented architecture changes.

## 4. Backward-compatibility commitments

PR1 data must remain valid after every PR2 migration:

- registrations, ownership interests and ownership history unchanged in place;
- transfers, certificates (numbers, QR references, PDFs and their SHA-256) unchanged;
- every PR1 registration, certificate and transfer anchor verifies identically
  (`app.ops.ledger_scan` 0 failing before and after each migration);
- survey and application records keep their states; new states are additive;
- migrations are incremental from `0012_m9_ownership_transfers`, preserve records, are
  reversible where practical, and are tested on a seeded copy before the live database.

## 5. Acceptance

PR2 acceptance criteria AC2-01 … AC2-41: [PR2-M0-PLANNING.md](PR2-M0-PLANNING.md) §14,
traced to prompt §63 (25-point definition of done) and §53 (final demonstration).

## 5a. Milestone status

| Milestone | Status |
|---|---|
| PR2-M0 Planning, requirements and baseline freeze | **PR2-M0 — COMPLETE** (baseline `30aea09`, record `3008355`) |
| PR2-M1 Identity, permissions and jurisdiction (S2-01, S2-02; closes PR1 S-12 user/role administration) | **PR2-M1 — COMPLETE** (baseline `d565d42`, record `c7cb4bf`) |
| PR2-M2 Landholding groups and rights registry (S2-03, S2-04 register part) | **PR2-M2 — COMPLETE AND FROZEN** (implementation baseline `604aed51ff1157004839ff7d849358c9d97a8965`, on `origin/main`; SHA-record commit `f23998e92ee614bf24875724369762623576dd07`, local and not pushed; report `PR2-M2-COMPLETION.md`) |
| PR2-M3 Survey QA and advanced GIS (S2-04, S2-14, S2-15/S2-16 proposal part) | **PR2-M3 — CLOSED by the project owner (2026-11-02)** for the prototype development sequence. C-7 baseline `128fe9fd7b26d2d6edfd73bf9c15867abb980fc8`, cleanup-only commit `500374247eb79bf683a3983be53c61372c54612c`, SHA record `9837876d3c7505532d8edc9993cfe7e8def90cac` (all three local, not on `origin/main` when recorded). The closure covers ADR-0022 L-1 … L-8, the ADR-0029 increment-2 slice and the scope narrowings. Native mobile validation stays PENDING; the 18 phase-gated Fabric scenario tests were not run and the isolated adapter's contract version was not verified (`PR2-M3-COMPLETION.md` §C11a). History: decision package approved and ADR-0022 accepted (2026-10-28); implementation authorized 2026-10-28 from planning commit `8ebbb41`. Increment 1 (survey QA gate, C-5 parcel status protection, migration `0015`) committed by the operator in `14e4ebd`. Increment 2 (legacy QA route, parcel-only resurvey cases resolving OI-9, field evidence, parcel status history, GIS workspace, boundary-correction proposals, web QA pages, migration `0016`) committed as `e3e9d8349b52dba82b698edbcce6c9ab69853e30` (on `origin/main`); SHA-record commit `cce3d2b3c3ede88562c538e0d0af4627e2492928` (operator). Mobile QA feedback (C-7) implemented 2026-10-31 in shared React Native code; its first version was committed by the operator as `c4f733af2ab54abcb09d2fa8c7767d424de2045f` ("New", on `origin/main`); the structured-feedback follow-up was committed separately on 2026-11-02 after the full API unit + DB suite (623/0) and an isolated full API integration run (579 tests, 0 failed, 19 skipped), SHA in `PR2-M3-COMPLETION.md` §C12 |
| PR2-M4 Workflow, tasks and maker-checker (S2-11, S2-12, S2-16 clerical and rights-holder part, S2-17 maker-checker part, S2-19 outbox, S2-23 timeline, S2-24) | **In progress.** Decision package accepted and M4 authorized for increments M4-0 and M4-A only (2026-11-02; ADR-0023 accepted; PR2-M0-PLANNING §16b). M4-0 aligns the documents; M4-A places the PR1 application and transfer matrices behind a code-defined workflow registry without behaviour change (`PR2-M4-COMPLETION.md`). M4-B onwards needs the owner's review of the M4-A report |
| PR2-M5 … PR2-M12 | Not started |

## 6. Scope change log

| Date | Change | Approved by | Reason |
|---|---|---|---|
| 2026-10-26 | PR2 scope proposed at PR2-M0 | user (PR2-M0 COMPLETE) | Initial planning |
| 2026-11-02 | PR2-M3 closed. PR2-M4 boundaries set by the accepted decision package (ADR-0023 A-1 … A-19, P-1 … P-9; PR2-M0-PLANNING §16b): code-defined transitions, only values configurable; `boundary.correction` and `config.change` maker-checker mandatory; source-survey QA reviewer neither maker nor checker of a boundary correction; no boundary correction executed or applied (OI-2 deferral); S2-16 in M4 = CLERICAL and RIGHTS_HOLDER only, clerical never touching certificate snapshots or anchor payloads, rights-holder excluding OWNERSHIP rights; S2-24 documents in the DOCUMENTS bucket under `case_documents/` (no new bucket); S2-19 in-app only in M4; S2-23 staff timeline as a redacted read model; registration gains SCREENING, RETURNED_INCOMPLETE and REGISTRY_DECISION_PENDING only (COMMUNITY_REVIEW and PUBLIC_NOTICE in M5); S2-17 in M4 = maker-checker (`APPROVAL_PENDING`, `transfer.sensitive`) for new transfers only; eligibility (S2-10, M5) and fees (S2-13, M6) out of M4. Implementation authorized for M4-0 and M4-A only | project owner | Keep M4 to the workflow foundation; boundary application needs M10 and its own milestone |
| 2026-10-28 | PR2-M3 boundaries set by the owner's six-decision package (rows M3-1 to M3-6, ADR-0022 accepted, PR2-M0-PLANNING §16a), plus one additional OI-6 clarification recorded at the pre-commit review (row M3-4a, not a package decision). Boundary corrections are proposals only in M3: applying one needs M4 maker-checker and M10 `BOUNDARY_VERSIONED`. SoD-2 is server- and persistence-enforced (reviewer ≠ `surveys.assigned_surveyor_subject`). `PR1_PRE_QA` applies only to legacy surveys passing L-1 to L-4, and failing or in-flight surveys need QA (OI-5 resolved). No `REGISTERED` parcel changes stored status in M3 (OI-6 resolved). RESTRICTED overlay is recorded evidence only; DISPUTED is unavailable until M5. Android toolchain preparation is planning only. No implementation authorized | project owner | Keep M3 consistent with the ledger invariant and the M4/M5/M10 dependencies |
| 2026-10-29 | PR2-M3 increment 2 delivered S2-04 (legacy QA route, web QA pages), S2-14 (per-parcel GIS workspace and export) and the S2-15/S2-16 proposal part with these boundaries: boundary proposals are never applied (states REQUESTED / UNDER_REVIEW / REJECTED / WITHDRAWN; no approve or apply capability or route); "return" of a proposal is a note plus withdrawal (no W-07 state); OI-9 resolved by a parcel-only resurvey case (no application fabricated); `correction:request` has no citizen route yet; no separate `gis:map_view` capability (PR1 parcel-read set); `gis:export` not grantable to national_admin yet; GIS workspace is per parcel (no national/district map, search or layers); field-evidence files reuse the `SURVEY_PHOTOS` bucket under `field_evidence/`; mobile QA feedback (C-7) not built (PR2-LIMITATIONS §5a) | pending owner review when recorded; increment 2 later committed as `e3e9d83` | Keep M3 to proposals and evidence; applying corrections needs M4 + M10 |
| 2026-10-31 | PR2-M3 C-7 (mobile QA feedback) delivered in shared React Native code with these boundaries: feedback is read from the existing surveyor endpoint `GET /api/v1/surveys/assigned`, whose items gain (owner's follow-up, same day) an optional structured `qaFeedback` `{status: QA_RETURNED, revision, reason}` derived from the authoritative RETURNED QA review; instruction text is never interpreted, and registry corrections carry no structured feedback; no new API endpoint, permission, migration or local schema; the surveyor sees the shared reason and the revision only (no reviewer comment, identity, checks, review time, `QA_IN_REVIEW` or `QA_APPROVED`); offline the app lists the encrypted device copies, labelled as possibly out of date; no QA action on mobile; not run on a device (PR2-LIMITATIONS §5b, ADR-0022 L-9) | project owner: ADR-0022 L-9 accepted (2026-10-31); the initial C-7 implementation is committed in `c4f733a`; the structured-feedback follow-up passed the final regression validation and was committed on the owner's authorization (2026-11-02, `PR2-M3-COMPLETION.md` §C12) | C-7 requires the `QA_RETURNED` reason and its revision; a surveyor-readable QA record would be a new disclosure and endpoint needing an owner decision |
| 2026-10-26 | PR2-M2 delivered the landholding-group and rights-register part of S2-03/S2-04 with these boundaries: restrictions are RECORDED ONLY (enforcement PR2-M5); consent records are evidence only (no threshold); no maker-checker on register writes (PR2-M4); group ownership cannot exceed the whole with the PR1 owner, so on a PR1-registered parcel a group holds non-ownership rights; evidence is a reference, not an uploaded document (documents v2, PR2-M4); no citizen view of rights (PR2-M7); no mobile change (PR2-LIMITATIONS §4) | pending M2 approval when recorded; PR2-M2 later closed **COMPLETE AND FROZEN** (baseline `604aed5`, §5a) | Kept M2 to the register and its data model |
| 2026-10-26 | PR2-M1 delivered S2-01 and S2-02 with these boundaries: no Keycloak user creation from the API/portal (provisioner or self-registration only), no reference-data editing, no audit export (PR2-LIMITATIONS §3). The adjacent-parcel jurisdiction gap first recorded here was fixed before M1 approval | pending M1 approval when recorded; PR2-M1 later closed **COMPLETE** (baseline `d565d42`, §5a) | Kept M1 to identity, permissions and jurisdiction |
