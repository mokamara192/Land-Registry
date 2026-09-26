# Phase 2 traceability, validation and Phase 3 handoff

Version 1.0, 2026-09-23. Parent: [architecture package](README.md). This handoff completes the authorized architecture documentation. Institutional acceptance and runtime capability validation remain open; Phase 3 has not started.

## Deliverable coverage

The [package index](README.md) links all eight master Phase 2 architecture views: context, container, component, deployment, security, blockchain, GIS and offline mobile. Diagrams describe trust boundaries, runtime placement, module dependencies, transaction sequencing, Fabric topology, spatial processing and mobile data flow. The security view adds fifteen threats and evidence obligations.

[ADR-001–ADR-012](../adr/phase-2-decisions.md) record context, selected design, alternatives, consequences and migration/validation impacts. [Contracts and data ownership](contracts-and-data-ownership.md) maps every Phase 1 IF-01–IF-11 boundary to a component, payload and failure rule, with versioned events and independent state axes. These artifacts satisfy the nine items in the [Phase 1 architecture handoff](../phase-1/traceability-and-release-gates.md#exact-phase-2-handoff).

## Functional requirement routes

Each route identifies the owning modules, principal architecture view, decisions and Phase 1 acceptance scenarios. Shared authorization, audit, contracts and recovery apply to every route. The table below enumerates each SRS requirement exactly once; it does not replace its normative text.

Scope retains the SRS meaning: M = mandatory MVP behavior, C = conditional on validated policy/availability, S = limited MVP slice with deeper capability deferred. A conditional legal workflow cannot be enabled merely because its route has a design.

| Route / requirement area | Component responsibility | Principal view | Decisions | Acceptance scenarios |
| --- | --- | --- | --- | --- |
| A-01 Authentication and identity | CMP-01 | [View](security-architecture.md) | ADR-004, ADR-012 | AC-01, AC-02, AC-03 |
| A-02 Applications | CMP-02, CMP-07 | [View](component-architecture.md) | ADR-001, ADR-002, ADR-004, ADR-005, ADR-012 | AC-04, AC-05, AC-06 |
| A-03 Survey management | CMP-03, CMP-04, CMP-07 | [View](offline-mobile-architecture.md) | ADR-004, ADR-007, ADR-009, ADR-010 | AC-07, AC-08, AC-09, AC-10 |
| A-04 GIS and parcels | CMP-03 | [View](gis-architecture.md) | ADR-006, ADR-007 | AC-11, AC-12 |
| A-05 Ownership and history | CMP-05 | [View](component-architecture.md) | ADR-002, ADR-006, ADR-012 | AC-13, AC-14 |
| A-06 Transfers | CMP-05, CMP-06, CMP-08 | [View](component-architecture.md) | ADR-002, ADR-006, ADR-008 | AC-15, AC-16, AC-17 |
| A-07 Certificates | CMP-08, CMP-09 | [View](contracts-and-data-ownership.md) | ADR-005, ADR-008, ADR-009 | AC-18, AC-19, AC-20 |
| A-08 Encumbrances | CMP-06 | [View](component-architecture.md) | ADR-002, ADR-006, ADR-012 | AC-21, AC-16 |
| A-09 Disputes | CMP-06 | [View](context-architecture.md) | ADR-002, ADR-006, ADR-012 | AC-22, AC-16 |
| A-10 Public verification | CMP-08 | [View](security-architecture.md) | ADR-004, ADR-008, ADR-012 | AC-19, AC-20 |
| A-11 Notifications | CMP-11 | [View](container-architecture.md) | ADR-002, ADR-004, ADR-012 | AC-23 |
| A-12 Administration and audit | CMP-01, CMP-02, CMP-09, CMP-10, CMP-12 | [View](security-architecture.md) | ADR-003, ADR-004, ADR-011, ADR-012 | AC-03, AC-24, AC-25, AC-26 |
| A-13 Reporting | CMP-11 | [View](contracts-and-data-ownership.md) | ADR-001, ADR-004, ADR-011, ADR-012 | AC-27 |
| A-14 Customary/community cases | CMP-02, CMP-05 | [View](context-architecture.md) | ADR-004, ADR-012 | AC-06, AC-13, AC-28 |
| A-15 Offline mobile | CMP-04 | [View](offline-mobile-architecture.md) | ADR-004, ADR-005, ADR-010 | AC-07, AC-08, AC-09, AC-29 |
| A-16 Documents | CMP-07, CMP-09 | [View](contracts-and-data-ownership.md) | ADR-002, ADR-005, ADR-009 | AC-30, AC-31 |
| A-17 Blockchain anchoring | CMP-09 | [View](blockchain-architecture.md) | ADR-002, ADR-003, ADR-009, ADR-012 | AC-32, AC-33 |

| Requirement | Preserved name | Scope | Architecture route |
| --- | --- | --- | --- |
| REQ-1.01.1 | Citizen Account Registration | M | A-01 |
| REQ-1.01.2 | Identity Verification | M | A-01 |
| REQ-1.01.3 | Multi-Factor Authentication | M | A-01 |
| REQ-1.01.4 | Login and Session Management | M | A-01 |
| REQ-1.01.5 | Password Management | M | A-01 |
| REQ-1.01.6 | OAuth 2.0 / OIDC Token Handling | M | A-01 |
| REQ-1.01.7 | Scoped Authorization | M | A-01 |
| REQ-1.02.1 | Application Initiation | M | A-02 |
| REQ-1.02.2 | Parcel Information Submission | M | A-02 |
| REQ-1.02.3 | Supporting Document Upload | M | A-02 |
| REQ-1.02.4 | Application Submission | M | A-02 |
| REQ-1.02.5 | Application Tracking | M | A-02 |
| REQ-1.02.6 | Officer Assignment and Application Review | M | A-02 |
| REQ-1.02.7 | Request for Additional Information | M | A-02 |
| REQ-1.02.8 | Application Approval | M | A-02 |
| REQ-1.02.9 | Application Rejection | M | A-02 |
| REQ-1.02.10 | Public Notice Period | C | A-02 |
| REQ-1.02.11 | State Machine Enforcement | M | A-02 |
| REQ-1.02.12 | Assisted Application Entry | M | A-02 |
| REQ-1.03.1 | Survey Assignment | M | A-03 |
| REQ-1.03.2 | Offline GPS Coordinate Capture | M | A-03 |
| REQ-1.03.3 | Parcel Boundary Polygon Capture | M | A-03 |
| REQ-1.03.4 | Field Evidence Capture | M | A-03 |
| REQ-1.03.5 | Survey Digital Signature and Submission | M | A-03 |
| REQ-1.03.6 | Offline Synchronization | M | A-03 |
| REQ-1.03.7 | Synchronization Conflict Resolution | M | A-03 |
| REQ-1.03.8 | Survey Review by Officer | M | A-03 |
| REQ-1.04.1 | Parcel Geometry Storage | M | A-04 |
| REQ-1.04.2 | Parcel Overlap Detection | M | A-04 |
| REQ-1.04.3 | Parcel Creation and Registration | M | A-04 |
| REQ-1.04.4 | Parcel Boundary History | M | A-04 |
| REQ-1.04.5 | Parcel Search | M | A-04 |
| REQ-1.04.6 | Map Visualization | M | A-04 |
| REQ-1.04.7 | Spatial Measurements and Relationships | M | A-04 |
| REQ-1.05.1 | Single Owner Registration | M | A-05 |
| REQ-1.05.2 | Joint Ownership Registration | M | A-05 |
| REQ-1.05.3 | Ownership History View | M | A-05 |
| REQ-1.05.4 | Organizational and Collective Interests | C | A-05 |
| REQ-1.06.1 | Transfer Request Initiation | M | A-06 |
| REQ-1.06.2 | Buyer Information and Consent | M | A-06 |
| REQ-1.06.3 | Transfer Approval and Execution | M | A-06 |
| REQ-1.06.4 | Transfer Block Enforcement | M | A-06 |
| REQ-1.07.1 | Certificate Generation | M | A-07 |
| REQ-1.07.2 | Certificate Download | M | A-07 |
| REQ-1.07.3 | Certificate Verification (Public) | M | A-07 |
| REQ-1.07.4 | Certificate Revocation and Supersession | M | A-07 |
| REQ-1.07.5 | Certificate Suspension and Reinstatement | M | A-07 |
| REQ-1.08.1 | Encumbrance Registration | S | A-08 |
| REQ-1.08.2 | Encumbrance Discharge | S | A-08 |
| REQ-1.08.3 | Active Encumbrance Query | M | A-08 |
| REQ-1.09.1 | Dispute Submission | S | A-09 |
| REQ-1.09.2 | Dispute State Management | S | A-09 |
| REQ-1.09.3 | Dispute Resolution and Blockchain Recording | S | A-09 |
| REQ-1.10.1 | Certificate Verification by QR Code | M | A-10 |
| REQ-1.10.2 | Certificate Verification by Certificate Number | M | A-10 |
| REQ-1.10.3 | Parcel Status Check | C | A-10 |
| REQ-1.10.4 | Public Map View | C | A-10 |
| REQ-1.11.1 | Notification Event Coverage | M | A-11 |
| REQ-1.11.2 | In-App Notification Center | M | A-11 |
| REQ-1.11.3 | Email Notifications | C | A-11 |
| REQ-1.11.4 | Push Notifications (Mobile) | C | A-11 |
| REQ-1.12.1 | User Management | M | A-12 |
| REQ-1.12.2 | Audit Log Access and Management | M | A-12 |
| REQ-1.12.3 | Suspicious Activity Monitoring | M | A-12 |
| REQ-1.12.4 | Workflow Configuration | M | A-12 |
| REQ-1.12.5 | System Health Monitoring | M | A-12 |
| REQ-1.12.6 | Blockchain Node Management | S | A-12 |
| REQ-1.13.1 | District-Level Dashboards | M | A-13 |
| REQ-1.13.2 | National Dashboard | S | A-13 |
| REQ-1.13.3 | Report Generation and Export | M | A-13 |
| REQ-1.14.1 | Customary Tenure Registration | C | A-14 |
| REQ-1.14.2 | Community Consent Workflow | C | A-14 |
| REQ-1.14.3 | Traditional Authority Witness Recording | C | A-14 |
| REQ-1.15.1 | Offline Authentication | M | A-15 |
| REQ-1.15.2 | Offline Data Storage | M | A-15 |
| REQ-1.15.3 | Offline Map Tile Caching | M | A-15 |
| REQ-1.15.4 | Background Synchronization | M | A-15 |
| REQ-1.16.1 | Document Upload and Validation | M | A-16 |
| REQ-1.16.2 | Document Version History | M | A-16 |
| REQ-1.16.3 | Document Integrity Verification | M | A-16 |
| REQ-1.16.4 | Blockchain Hash Anchoring for Critical Documents | M | A-16 |
| REQ-1.17.1 | Event Anchoring Coverage | M | A-17 |
| REQ-1.17.2 | Fail-Safe Blockchain Integration | M | A-17 |
| REQ-1.17.3 | Commit Confirmation and Reconciliation | M | A-17 |

All 84 identifiers come from the [Phase 1 SRS](../phase-1/software-requirements-specification.md), including all 78 legacy identifiers. No requirement is removed or promoted from conditional/deferred to approved MVP scope. Story, business-rule, workflow and implementation-phase mappings remain in the [Phase 1 traceability package](../phase-1/traceability-and-release-gates.md).

## Quality, interface and correctness coverage

| Quality requirement | Architecture responsibility | Later acceptance evidence |
| --- | --- | --- |
| NF-01 Performance | Bounded API/map queries, separate workers, indexing and measured capacity; ADR-001/007/011 | AC-34; approved T-01–T-03 |
| NF-02 Integrity | Atomic operational changes, shared locks, immutable versions and idempotency; ADR-002/006/008/009 | AC-05/12/13/17/36 |
| NF-03 Authentication/security | Current scoped authority, IAM assurance, key separation and threat controls; ADR-004/005/010/012 | AC-01–AC-03/24–AC-26/29 |
| NF-04 Privacy | Off-chain private evidence, allowlisted projections, controlled files/exports; ADR-004/005/009/012 | AC-03/20/23/27/31/32; LV-07 |
| NF-05 Spatial accuracy | Source/accepted/display separation and validated transformations; ADR-006/007 | AC-11/12; approved control fixtures |
| NF-06 Offline resilience | Durable encrypted records/files, receipts and conflict preservation; ADR-010 | AC-07–AC-10/29; T-04/T-10 |
| NF-07 Availability/degradation | Truthful capability states, bounded jobs and independent service recovery; ADR-002/003/011 | AC-19/26/32/33/35/36; T-07 |
| NF-08 Recovery | Consistent database/object/key/proof checkpoints and fenced restore; ADR-005/011 | AC-35/36; T-08 |
| NF-09 Accessibility | Accessible web/native primitives, assisted routes and device/browser matrix; ADR-001/010 | AC-34 plus manual task/assistive-technology review |
| NF-10 Observability/audit | Durable audit with protected checkpoints and redacted telemetry; ADR-002/011 | AC-24/26; owned alert/runbook exercises |
| NF-11 Maintainability | Modular boundaries, typed versioned contracts and supported native builds; ADR-001/003/009/010 | Dependency/build evidence and regression suite when code exists |
| NF-12 Interoperability | REST/OpenAPI, scoped sync, geometry conventions and adapter contracts; ADR-003/007/009/010 | IF-01–IF-11 contract/failure/version tests |
| NF-13 File safety | Private quarantine, scanning, exact object versions and release integrity; ADR-005 | AC-30/31; T-06 |
| NF-14 Ledger reliability | Durable intent, validated commit and stream reconciliation; ADR-002/003/009 | AC-32/33 |
| NF-15 Capacity/resource use | Bounded pagination, geometry, map packs, uploads and jobs; ADR-001/007/010/011 | AC-07/20/27/34; approved load/file/device profiles |
| NF-16 Usability/operations | Visible draft/sync/proof states, clear corrections and operational recovery; ADR-008/010/011 | AC-04/23/34/35; T-09/T-10 |

Interface details are centralized in the contracts table rather than redefined here. IF-01/02 cover client/access boundaries; IF-03/04 operational/object persistence; IF-05/06 ledger/sync; IF-07/08 maps/signing; IF-09/10 notifications/external evidence; IF-11 telemetry/recovery. No external system is represented as a functioning live integration.

All CP-01–CP-20 retain their normative wording and AC links in [Phase 1 correctness properties](../phase-1/traceability-and-release-gates.md#correctness-properties-retained-and-corrected). Their design responsibilities are evidence/commitments (ADR-005/008/009), temporal rights and atomic history (ADR-002/006/012), spatial validity/concurrency (ADR-006/007), lifecycle (ADR-008), authorization/audit (ADR-004/011/012), holds (ADR-006/012), and idempotent synchronization (ADR-002/009/010). These mappings specify implementation obligations, not passing tests.

## Open decisions carried forward

Every D item remains OPEN. The responsible roles must supply named reviewers and recorded evidence; an architecture recommendation does not close the decision. The full questions remain in [discovery decisions](../phase-1/discovery-decisions.md).

| Decision | Owner | Dependent design and gate |
| --- | --- | --- |
| D-01 Pilot/tenure scope | Sponsor/registry | ADR-012; select eligible district/community cases before institutional scope approval |
| D-02 Mandates/custody/delegations | Sponsor/legal | ADR-004/012; before grants with legal powers or real-data handling |
| D-03 Notice/consent/objection/referral | Legal/community/registry | ADR-012 and versioned workflow guards; before dependent workflow acceptance |
| D-04 CRS/control/accuracy | Survey/GIS | ADR-007; before authoritative Phase 3 spatial acceptance |
| D-05 Numbering/geography/corrections | Registry/GIS | ADR-006/007; before official allocation/lineage design acceptance |
| D-06 Pilot measurements | Product/field/operations | ADR-001/010/011; before capacity/device baseline approval |
| D-07 Hosting/budget/operating model | Sponsor/ICT/privacy | ADR-005/011; before vendor/hosting commitment |
| D-08 Availability/RPO/RTO | Sponsor/operations/security | ADR-011; deployment/recovery acceptance remains pending funded targets |
| D-09 Public disclosure | Privacy/legal/registry | ADR-008/012; before activating real public views or maps |
| D-10 Retention/rights/archives | Records/privacy/legal | ADR-005/009/012; before lifecycle schema acceptance or live collection |
| D-11 Legal effect/certificates | Legal/registry/security | ADR-008; final legal-state/issuance acceptance remains pending |
| D-12 Fabric governance | Sponsor/Fabric/security | ADR-003/012; before Phase 4 production membership/configuration |
| D-13 External checks/freshness | Registry/legal/integration | ADR-002/012; before dependent clearance/transfer acceptance |
| D-14 Device/assurance/offline keys | Security/field | ADR-004/008/010; before Phase 6/9 acceptance |
| D-15 Maps/control/provenance | GIS/procurement | ADR-007/010; before acquisition or migration |
| D-16 Users/languages/accessibility | Product/field | ADR-001/010; before usability acceptance |
| D-17 Object provider capabilities | ICT/security/procurement | ADR-005; before object-service implementation commitment |
| D-18 Delivery/team/support/outcomes | Sponsor/product | ADR-011/012; before dates, staffing and pilot launch commitments |

All legal items below remain **LEGAL VALIDATION REQUIRED**. Architecture documentation completion does not waive an earlier dependency gate that is still open.

| Legal item | Accountable reviewer roles | Evidence needed before dependent acceptance |
| --- | --- | --- |
| LV-01 Institutional powers | Sponsor/legal | Mandates, jurisdiction and actual delegations for each privileged action |
| LV-02 Tenure/case workflows | Registry/legal/community | Accepted holders, representation, consents, notices and permitted case transitions |
| LV-03 Survey validity | Survey authority/GIS | CRS/control, instruments/accuracy, qualified acceptance and signature policy |
| LV-04 Parcel identity/topology | Registry/GIS/legal | Official numbering, split/merge/correction and layered-right procedures |
| LV-05 Holds/disputes | Registry/legal/court liaison | Blocking effect, external searches and authority to activate/release |
| LV-06 Legal effect/signatures | Legal/registry/security | Recording/effect event, certificate form, issuance/revocation/reinstatement and outage policy |
| LV-07 Data governance | Privacy/legal/records/ICT | Custody, lawful purposes/disclosure, retention/holds, hosting and incident obligations |
| LV-08 External evidence | Registry/legal/integration | Required checks, freshness and authorized manual alternatives |

No new numerical SLA, legal deadline, survey tolerance or offline access interval is approved. T-01–T-10 remain the proposed profiles in [non-functional acceptance](../phase-1/non-functional-acceptance.md). Proof freshness, audit checkpoint cadence, exact provider limits and native versions also require evidence before live activation.

## Required capability evidence in later phases

| Exercise | Required demonstration | Phase / responsible lead |
| --- | --- | --- |
| Spatial and concurrency | Validated control fixtures; equality/containment/touching; concurrent new polygons across districts; transfer/hold and publication races | Phase 3 design and dependent implementation; GIS/backend/QA |
| Gateway and lifecycle | Supported client/chaincode matrix, both-org endorsement, validated receipts, uncertain outcome reconciliation and ordered certificate dependency graph | Phase 4 and Phase 12 integration; Fabric/backend |
| Identity and grants | PKCE/session/CSRF, MFA/recovery, current grant checks, out-of-band revocation observation and denied replay | Phase 6; IAM/security |
| Native field capability | SQLCipher plus attachment encryption, protected keys, camera/GPS/signature/maps, restart/expiry/low storage, interrupted sync and local upgrades | Phase 9; mobile/field/security |
| Evidence and issuance | Scan isolation, immutable complete object linkage, exact signed bytes, signer recovery, withheld publication and adverse status races | Document/certificate phases; backend/security |
| Performance and disclosure | Approved load mix, query plans/bounds, accessible tasks and no leaks through search/exports/telemetry | Relevant feature phases and Phase 21; engineering/QA/privacy |
| Consistent recovery | Isolated restore including missing objects/keys, ledger ahead of database, safe reopening and measured service recovery | Continuous operations and Phase 22 before pilot; operations/security |
| Institutional readiness | Recorded D/LV decisions, approved devices/providers/policy, trained owners and pilot acceptance evidence | Before dependent activation and Phase 23; sponsor/competent authorities |

None of these exercises ran in Phase 2. Security and basic CI begin with implementation; later consolidated phases do not defer essential controls.

## Exact Phase 3 handoff

Phase 3 is Database and GIS Design. Start only after authorization for that phase. Read the master, Phase 0 foundation, Phase 1 requirements and this architecture baseline. Produce all eleven master deliverables:

1. **ERD:** map every master entity/concept to its module, relationships and lifecycle. Distinguish User/account from Person/Organization/representation; rights sets from individual holders; accepted history from current pointers.
2. **PostgreSQL schema:** define operational domains, versioned policies/decisions, independent legal/certificate/publication/proof state, scoped grants, audit, idempotency, outbox/jobs, sync and recovery metadata with a data dictionary.
3. **PostGIS models:** separate raw/proposed/accepted geometry; preserve source CRS/accuracy and transformation provenance; specify common search representation and approved measurement paths. Mark authoritative CRS/tolerances provisional until LV-03 evidence.
4. **Primary keys:** full immutable internal IDs, separately governed official numbers, opaque public/ledger references and immutable version/operation identities.
5. **Foreign keys:** enforce parent/version/evidence/actor and predecessor/successor integrity, with deletion/retention behavior that preserves required history and holds.
6. **Unique constraints:** official identity, scoped command/operation deduplication, one accepted logical proof and policy-appropriate current-record uniqueness. Explain invariants requiring coordination beyond a single constraint.
7. **Indexes:** current rights/holds, scoped case queues, temporal/history access, command/outbox claims, verification and audit access, justified by bounded query patterns.
8. **Spatial indexes:** GiST/candidate filtering by declared representation, complete conflict search and CRS-safe exact operations; plan query-plan/load evidence without inventing performance results.
9. **Check constraints:** typed state/value relationships, valid intervals and applicable tenure fractions, geometry validity/SRID rules and safe defaults. Do not impose parcel-wide ownership percentages or discard rejected evidence.
10. **Migration plan:** ordered initial schema/extensions, privileges, expand/contract compatibility, validation/rollback or roll-forward, immutable proof preservation and consistent backup/restore. Do not apply migrations to a live database as part of design.
11. **Seed-data structure:** synthetic roles/reference fixtures and clearly marked policy samples, with no production credentials, invented official codes, real personal records or unapproved legal defaults.

Include schema-level support for the shared principal/parcel lock protocol, original signing/commitment preimages and nonce custody, object-version linkage, ordered proof dependencies, withheld publication, survey conflict evidence and offline receipt retention. Define the service/repository enforcement where database constraints alone cannot express an invariant. Conditional legal fields and workflows must remain explicitly gated.

Phase 3 may document schema/SQL design for review; this Phase 2 handoff does not create SQL, migrations, application code, infrastructure or seed execution.

## Completion and validation record

| Gate | Current outcome |
| --- | --- |
| Architecture documentation | Eight views, twelve formal ADRs, interface/state contracts and complete requirement mapping prepared |
| Institutional architecture acceptance | OPEN: D/LV dependencies, capacity/recovery targets, disclosure, hosting and signature policy remain unvalidated |
| Runtime/native compatibility | NOT EXECUTED: no packages, toolchains, services or infrastructure installed |
| Phase 3 implementation/design | NOT STARTED; exact deliverables handed off for subsequent authorization |

Checks passed on 2026-09-23: twelve architecture/ADR Markdown files exist; fourteen files including root README/AGENTS were checked; all 102 local links and heading anchors resolve; Markdown fences balance and eight Mermaid diagrams are present. Traceability enumerates all 84 requirements exactly once, including all 78 legacy IDs, through seventeen architecture routes. Definitions resolve for twelve ADRs, twelve components, fifteen threats, eleven interfaces, sixteen quality requirements, eighteen open decisions and eight legal validation items. All 147 distinct fully written control/decision references resolve to definitions.

Full SHA-256 comparisons against the retained baseline confirmed that the master prompt and all nine Phase 1 documents are unchanged. The two Phase 0 files and seven prior draft/configuration files were also preserved outside the edit scope. The final inventory contains the twelve new architecture/ADR documents and updates to root README/AGENTS; no application scaffold or executable implementation files were added. These document checks do not satisfy institutional acceptance, native feasibility or runtime security/performance/recovery gates.

Database changes, API implementation changes, executable application tests and runtime instructions are not applicable to this documentation phase. Read the Markdown in a viewer with Mermaid support; diagrams are reviewed as text and are not claimed to have been rendered.
