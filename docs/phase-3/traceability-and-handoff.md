# Phase 3 traceability, validation and Phase 4 handoff

Version 1.0, 2026-09-23. [Index](README.md). Phase 3 is authorized design work; Phase 4 network work is not started. Documentation completeness, executable schema acceptance and institutional approval are separate gates.

## Required deliverables

| Master Phase 3 item | Delivered design |
| --- | --- |
| ERD | Three relationship diagrams and an explicit mapping of all 46 master entity concepts |
| PostgreSQL schema | Ten namespaces; 85 tables in matching JSON catalogue, DDL reference and data dictionary |
| PostGIS models | Raw/proposed/accepted/search representations, constrained polygonal native geometry and explicit CRS/transform lineage |
| Primary keys | UUID roots/versions; documented compound/subtype keys |
| Foreign keys | Complete module/evidence graph and parent/version composite pointers |
| Unique constraints | Official numbers, principal/operation IDs, revision/stream sequence and one validated logical confirmation |
| Indexes | Bounded workflow/history/job/access paths and nonredundant leading child-FK candidates |
| Spatial indexes | Three GiST paths for common search, native accepted geometry and map coverage |
| Check constraints | Row-local state/value/interval/geometry consistency; limits of cross-row enforcement explicit |
| Migration plan | Nine dependency units, runtime privilege/collection-seal gates, expand/contract and consistent recovery |
| Seed-data structure | Environment-gated synthetic/technical/approved-reference classes and a valid example manifest; no executed seeds |

[ADR-013–ADR-015](../adr/phase-3-decisions.md) refine the earlier decisions. [DBI-01–DBI-22](constraints-and-transactions.md) specify database versus guarded-service enforcement. The blueprint intentionally cannot grant itself live authority or bypass open legal policies.

## Functional requirement coverage

Each S route maps database responsibility to enforcement and the original acceptance suite. Requirements with identity-provider, native-device, UI or provider behavior remain implemented in those systems; a storage row is not claimed to satisfy them by itself. Scope M/C/S and wording remain as in the SRS.

| Route | Principal persistence / query design | Enforcement obligations | Acceptance |
| --- | --- | --- | --- |
| S-01 | iam.users, roles, permissions, grants, grant_versions, browser_sessions | DBI-04–DBI-06, DBI-18 | AC-01–AC-03 |
| S-02 | workflow.cases, applications, application_versions, tasks, case_events, decisions, public_notices, objections; evidence.manifests | DBI-02–DBI-06, DBI-12, DBI-18 | AC-04–AC-06 |
| S-03 | field.surveys, survey_versions, survey_points, survey_documents; evidence.signatures; gis.proposed_geometries | DBI-10–DBI-13, DBI-19/20 | AC-07–AC-10 |
| S-04 | registry.parcels, parcel_lineage; gis.crs_definitions, transformations, boundary_versions | DBI-01/02, DBI-09–DBI-11 | AC-11/12 |
| S-05 | party.parties, party_versions, representations; registry.land_rights, right_versions, ownership_interests, right_effect_events | DBI-03, DBI-06–DBI-08 | AC-13/14 |
| S-06 | workflow.transfers, transfer_lines, external_checks; registry.right_versions, restrictions, certificates | DBI-07–DBI-09, DBI-14/15/18 | AC-15–AC-17 |
| S-07 | registry.certificates, certificate_rights, certificate_lifecycle_events, certificate_proof_requirements; evidence.signatures | DBI-12–DBI-17 | AC-18–AC-20 |
| S-08 | registry.restrictions, restriction_versions; workflow.external_checks, decisions | DBI-08/09, DBI-18 | AC-21, AC-16 |
| S-09 | workflow.disputes, dispute_parties, dispute_evidence, decisions; registry.restrictions | DBI-04–DBI-06, DBI-09 | AC-22, AC-16 |
| S-10 | registry.verification_records, certificates; proof.confirmations, processing; workflow.policy_versions | DBI-04, DBI-14–DBI-17 | AC-19/20 |
| S-11 | ops.notifications, notification_preferences, jobs, job_attempts | DBI-04, DBI-18, DBI-21 | AC-23 |
| S-12 | iam grants/reference catalogue; workflow policy versions; ops.audit_entries, audit_checkpoints, recovery_checkpoints and job status | DBI-03–DBI-06, DBI-21/22 | AC-03/24–AC-26 |
| S-13 | Scoped query projections over cases, parcels, surveys and events; ops.jobs/audit and protected evidence for exports | DBI-04, DBI-12, DBI-21 | AC-27 |
| S-14 | party.parties, representations, institutions; workflow.case_parties, decisions, policies; tenure references | DBI-05–DBI-08 | AC-06/13/28 |
| S-15 | field.devices, offline_grants, sync_operations, sync_conflicts, sync_cursors, sync_changes; gis.map_packs | DBI-12/13, DBI-18–DBI-20 | AC-07–AC-09/29 |
| S-16 | evidence.documents, document_versions, document_checks, upload_sessions, manifests, manifest_items, retention_holds | DBI-03/04, DBI-12/13/22 | AC-30/31 |
| S-17 | ops.domain_events, jobs; proof.streams, events, dependencies, attempts, confirmations, processing | DBI-16–DBI-18, DBI-21/22 | AC-32/33 |

| Requirement | Preserved name | Scope | Schema route |
| --- | --- | --- | --- |
| REQ-1.01.1 | Citizen Account Registration | M | S-01 |
| REQ-1.01.2 | Identity Verification | M | S-01 |
| REQ-1.01.3 | Multi-Factor Authentication | M | S-01 |
| REQ-1.01.4 | Login and Session Management | M | S-01 |
| REQ-1.01.5 | Password Management | M | S-01 |
| REQ-1.01.6 | OAuth 2.0 / OIDC Token Handling | M | S-01 |
| REQ-1.01.7 | Scoped Authorization | M | S-01 |
| REQ-1.02.1 | Application Initiation | M | S-02 |
| REQ-1.02.2 | Parcel Information Submission | M | S-02 |
| REQ-1.02.3 | Supporting Document Upload | M | S-02 |
| REQ-1.02.4 | Application Submission | M | S-02 |
| REQ-1.02.5 | Application Tracking | M | S-02 |
| REQ-1.02.6 | Officer Assignment and Application Review | M | S-02 |
| REQ-1.02.7 | Request for Additional Information | M | S-02 |
| REQ-1.02.8 | Application Approval | M | S-02 |
| REQ-1.02.9 | Application Rejection | M | S-02 |
| REQ-1.02.10 | Public Notice Period | C | S-02 |
| REQ-1.02.11 | State Machine Enforcement | M | S-02 |
| REQ-1.02.12 | Assisted Application Entry | M | S-02 |
| REQ-1.03.1 | Survey Assignment | M | S-03 |
| REQ-1.03.2 | Offline GPS Coordinate Capture | M | S-03 |
| REQ-1.03.3 | Parcel Boundary Polygon Capture | M | S-03 |
| REQ-1.03.4 | Field Evidence Capture | M | S-03 |
| REQ-1.03.5 | Survey Digital Signature and Submission | M | S-03 |
| REQ-1.03.6 | Offline Synchronization | M | S-03 |
| REQ-1.03.7 | Synchronization Conflict Resolution | M | S-03 |
| REQ-1.03.8 | Survey Review by Officer | M | S-03 |
| REQ-1.04.1 | Parcel Geometry Storage | M | S-04 |
| REQ-1.04.2 | Parcel Overlap Detection | M | S-04 |
| REQ-1.04.3 | Parcel Creation and Registration | M | S-04 |
| REQ-1.04.4 | Parcel Boundary History | M | S-04 |
| REQ-1.04.5 | Parcel Search | M | S-04 |
| REQ-1.04.6 | Map Visualization | M | S-04 |
| REQ-1.04.7 | Spatial Measurements and Relationships | M | S-04 |
| REQ-1.05.1 | Single Owner Registration | M | S-05 |
| REQ-1.05.2 | Joint Ownership Registration | M | S-05 |
| REQ-1.05.3 | Ownership History View | M | S-05 |
| REQ-1.05.4 | Organizational and Collective Interests | C | S-05 |
| REQ-1.06.1 | Transfer Request Initiation | M | S-06 |
| REQ-1.06.2 | Buyer Information and Consent | M | S-06 |
| REQ-1.06.3 | Transfer Approval and Execution | M | S-06 |
| REQ-1.06.4 | Transfer Block Enforcement | M | S-06 |
| REQ-1.07.1 | Certificate Generation | M | S-07 |
| REQ-1.07.2 | Certificate Download | M | S-07 |
| REQ-1.07.3 | Certificate Verification (Public) | M | S-07 |
| REQ-1.07.4 | Certificate Revocation and Supersession | M | S-07 |
| REQ-1.07.5 | Certificate Suspension and Reinstatement | M | S-07 |
| REQ-1.08.1 | Encumbrance Registration | S | S-08 |
| REQ-1.08.2 | Encumbrance Discharge | S | S-08 |
| REQ-1.08.3 | Active Encumbrance Query | M | S-08 |
| REQ-1.09.1 | Dispute Submission | S | S-09 |
| REQ-1.09.2 | Dispute State Management | S | S-09 |
| REQ-1.09.3 | Dispute Resolution and Blockchain Recording | S | S-09 |
| REQ-1.10.1 | Certificate Verification by QR Code | M | S-10 |
| REQ-1.10.2 | Certificate Verification by Certificate Number | M | S-10 |
| REQ-1.10.3 | Parcel Status Check | C | S-10 |
| REQ-1.10.4 | Public Map View | C | S-10 |
| REQ-1.11.1 | Notification Event Coverage | M | S-11 |
| REQ-1.11.2 | In-App Notification Center | M | S-11 |
| REQ-1.11.3 | Email Notifications | C | S-11 |
| REQ-1.11.4 | Push Notifications (Mobile) | C | S-11 |
| REQ-1.12.1 | User Management | M | S-12 |
| REQ-1.12.2 | Audit Log Access and Management | M | S-12 |
| REQ-1.12.3 | Suspicious Activity Monitoring | M | S-12 |
| REQ-1.12.4 | Workflow Configuration | M | S-12 |
| REQ-1.12.5 | System Health Monitoring | M | S-12 |
| REQ-1.12.6 | Blockchain Node Management | S | S-12 |
| REQ-1.13.1 | District-Level Dashboards | M | S-13 |
| REQ-1.13.2 | National Dashboard | S | S-13 |
| REQ-1.13.3 | Report Generation and Export | M | S-13 |
| REQ-1.14.1 | Customary Tenure Registration | C | S-14 |
| REQ-1.14.2 | Community Consent Workflow | C | S-14 |
| REQ-1.14.3 | Traditional Authority Witness Recording | C | S-14 |
| REQ-1.15.1 | Offline Authentication | M | S-15 |
| REQ-1.15.2 | Offline Data Storage | M | S-15 |
| REQ-1.15.3 | Offline Map Tile Caching | M | S-15 |
| REQ-1.15.4 | Background Synchronization | M | S-15 |
| REQ-1.16.1 | Document Upload and Validation | M | S-16 |
| REQ-1.16.2 | Document Version History | M | S-16 |
| REQ-1.16.3 | Document Integrity Verification | M | S-16 |
| REQ-1.16.4 | Blockchain Hash Anchoring for Critical Documents | M | S-16 |
| REQ-1.17.1 | Event Anchoring Coverage | M | S-17 |
| REQ-1.17.2 | Fail-Safe Blockchain Integration | M | S-17 |
| REQ-1.17.3 | Commit Confirmation and Reconciliation | M | S-17 |

All 84 requirements, including the original 78 IDs, are retained exactly once. Story/rule/workflow mappings remain in [Phase 1](../phase-1/traceability-and-release-gates.md); architectural responsibilities remain in [Phase 2](../phase-2/traceability-and-handoff.md).

## Quality and correctness evidence

| Quality scope | Phase 3 support and later evidence |
| --- | --- |
| NF-01, NF-15 | Bounded/indexed access paths and [query-plan acceptance](index-and-query-plan.md); approved workload/resource measurements still required |
| NF-02 | Typed version FKs, immutable evidence, guarded commands, fractions and coordinated writes; AC-05/12/13/17/36 |
| NF-03, NF-04 | Default-deny RLS, current grants, private manifests, minimal verification and explicit privilege gates; AC-01–AC-03/20/24–AC-26/29 |
| NF-05 | Source/accepted CRS separation, exact classification and control/provenance fixtures; AC-11/12 |
| NF-06 | Durable operation/receipt/conflict/cursor structures; actual native encrypted evidence endurance remains Phase 9 evidence |
| NF-07, NF-08 | Distinct pending/confidence states and consistent recovery manifests; service availability/restore tests remain required |
| NF-09, NF-16 | Clear stored status/outcome distinctions support accessible UI/operations; no accessibility or usability pass inferred from schema |
| NF-10 | Attributed audit/checkpoints/correlation and job/proof/recovery observations; operational alert routing remains to implement |
| NF-11, NF-12 | Typed catalogue, explicit contract/version migration and dependency checks; executable migration/API/native compatibility untested |
| NF-13 | Private quarantine, complete immutable object linkage and exact digests; actual scanner/release tests still required |
| NF-14 | Logical event/attempt/confirmation separation, dependency graph and truthful pending state; Fabric integration not executed |

All CP-01–CP-20 remain normative. DBI obligations and the seed/failure fixtures preserve their evidence, integrity, authorization, spatial, temporal, lifecycle and idempotency requirements. Future database tests must link to both DBI and the original AC/CP identity; a static count does not prove a correctness property.

## Unresolved gates and owners

The full eighteen D decisions and eight legal items remain OPEN in the [Phase 1 register](../phase-1/discovery-decisions.md) and [Phase 2 carry-forward](../phase-2/traceability-and-handoff.md#open-decisions-carried-forward). No item is silently closed by selecting a SQL type.

| Decisions / legal items | Competent owner | Phase 3 dependent acceptance |
| --- | --- | --- |
| D-01–D-03; LV-01/LV-02/LV-05 | Sponsor, registry, legal/community | Actual case kinds, mandates, independent reviewers, consent/notices and holds |
| D-04/D-05/D-15; LV-03/LV-04 | Survey/GIS/registry/procurement | Authoritative SRID/control, units/tolerance, topology, official codes and numbering |
| D-06–D-08/D-18 | Sponsor/product/ICT/operations | Sized database/index/backup plan, supported host/version pair, funded RPO/RTO and team |
| D-09/D-10; LV-07 | Privacy/legal/records | Public projection, retention/holds, private-field treatment and disposal |
| D-11/D-14; LV-06 | Legal/registry/security/field | Recording/effect promotion, certificate/signature trust, offline keys/authorization |
| D-12 | Sponsor/Fabric/security | Real organizations, independence, endorsement, custody and upgrade governance |
| D-13; LV-08 | Registry/legal/integration | Required external evidence, freshness and lawful fallback |
| D-16 | Product/field | Languages, assisted access and usability/device evidence |
| D-17; D-07/LV-07 | ICT/security/procurement/privacy | Object support, exact versioning, export/restore and lawful hosting |

All uncertain legal parameters remain **LEGAL VALIDATION REQUIRED**. Proposed T-01–T-10 are not approved SLA, performance, device, retention or offline access commitments.

## Exact Phase 4 handoff

Phase 4 is Hyperledger Fabric Network. After authorization, produce the ten master deliverables:

1. Network topology with separate development and candidate pilot profiles, failure domains and cost/support assumptions.
2. Organization design with symbolic roles replaced by validated participants when supplied; no claim of independence from one operator's demo.
3. CA configuration design, enrollment/revocation/rotation and distinct organizational custody.
4. Peer structure, Gateway endpoints, state database choice, private administration and recovery ownership.
5. Ordering service design, quorum/failure behavior and key/TLS ownership.
6. Channel strategy and explicit permitted metadata readership.
7. Private-data strategy retaining full personal/signature/document evidence off-chain; justify any added PDC/channel with a recorded decision.
8. Endorsement policies and lifecycle/configuration approvals; outages cannot silently weaken policy.
9. Chaincode architecture for ProofRegistry and CertificateLifecycle, deterministic invariants, schema/event versioning and ordered dependencies.
10. Development-network Docker configuration with synthetic identities/data, explicit setup commands and secret/volume handling appropriate to that authorized phase.

Use the current Node/TypeScript Gateway and TypeScript chaincode baseline subject to supported-version checks. Carry proof-schema-v1, exact private nonce/preimage encoding, full opaque IDs and separate attempts/confirmations into cross-language fixtures. Include evidence-preparation → guarded issuance → confirmed lifecycle → guarded publication as an acyclic dependency test.

Do not put PostgreSQL operational authority, geometry processing, private identity data or autonomous legal decisions into chaincode. Preserve original event aliases from ADR-009. Compare network receipts against the exact logical proof/commitment contract instead of treating a transaction ID as confirmation.

The database runtime/Alembic work belongs to Phase 5; Phase 4 cannot silently fork this model. Minimum restriction, privacy and recovery controls must still precede live transfers/publication. No network, CA, keys, channel, Docker configuration or chaincode was created by Phase 3.

## Validation record

Structural checks passed on 2026-09-23. The package contains twelve Phase 3 artifacts and one new ADR document. The catalogue, SQL and dictionary agree on 85 tables, 276 foreign keys and 242 explicit indexes, including three GiST indexes. All FK columns/types and referenced unique keys resolve; each table has a primary key. The SQL includes forced default-deny RLS for all 85 tables and history mutation guards for 59 immutable/reference tables. SQL strings/parentheses were checked lexically; this is not an engine compilation result.

All 46 master entity concepts are mapped. All 84 functional requirements retain their identifiers, names and MVP scope exactly once. Twelve Markdown files, including the root README/AGENTS, passed local reference and fence checks: 77 local links/anchors resolve, three Mermaid diagrams are present, and 118 distinct fully written requirement/control/decision references resolve to definitions. Both JSON artifacts parse, and the example seed manifest explicitly excludes production use and records no execution result.

SHA-256 comparisons confirmed all 31 governing source files were unchanged: the master, both Phase 0 documents, nine Phase 1 documents, twelve Phase 2 architecture/ADR documents, and seven prior draft/configuration files. Changes are confined to the thirteen new Phase 3/ADR artifacts and root README/AGENTS updates. No application scaffold, executable migration, infrastructure configuration or real registry/identity data was added.

The design handoff is complete. Institutional acceptance, authoritative CRS/control and legal policy validation, supported runtime selection, PostgreSQL constraint/transaction execution, query plans, security tests and recovery rehearsal remain open under the stated gates. Phase 4 has not started.

Execution limits: command discovery found no PostgreSQL client, and no PostgreSQL SQL parser was installed in the available Python environment. No database instance was provisioned or contacted, and no package was installed to simulate an engine pass. SQL lexical/catalogue checks are not SQL compilation, constraint execution, query-plan analysis or transactional/security tests. Mermaid diagrams were reviewed as text, not rendered.

Applied database changes and API changes: none. Schema/SQL is supplied as a design reference. There are no service run commands. No migration, seed loader, mobile build or Fabric network was executed.
