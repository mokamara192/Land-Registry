# SL-DLRBVP — Discovery and reconciliation register

Date: 2026-09-22. Governing specification: [Master_prompt.md](../../Master_prompt.md). Current deliverable: [Phase 0 foundation](project-foundation.md).

## Authority and discovery status

The user explicitly adopted the master prompt as the enduring project specification and authorized only Phase 0 discovery/foundation. Root [AGENTS.md](../../AGENTS.md) makes that specification and the current phase boundary discoverable in future repository sessions. Subsequent explicit user instructions can authorize further phases or revise decisions; document any resulting changes.

Repository inspection found the master prompt and existing `.kiro` Phase 0/1 specification drafts. No application source, dependency manifests, deployment configuration or `.git` directory was present in the initial root inventory. This session preserves the master prompt and existing drafts. Their existence and internal claims of authority do not establish stakeholder approval.

This is a targeted discovery review, not a line-by-line approval of the prior drafts. Their schemas, SQL, algorithms, cryptographic assumptions and package versions require detailed review in their relevant phases.

## Open decisions

Owners below are proposed accountable roles, not people already appointed. No pilot site, tenure selection, budget, timeline, hosting policy or workload has been confirmed during this phase. Numeric benchmarks in the foundation are planning assumptions.

| ID | Decision or evidence needed | Proposed owner | Required before |
| --- | --- | --- | --- |
| D-01 | Pilot district/community, case types, tenure systems and representative users | Sponsor / registry lead | Phase 1 scope baseline |
| D-02 | Responsible registry authority, system owner, records custodian and approval mandates | Sponsor / legal lead | Phase 1 workflow validation |
| D-03 | Notice, objections, community/family consent, witnesses, representation and appeal/referral rules | Legal / community leads | Workflow design and live case handling |
| D-04 | Official cadastral datum/CRS, survey standards, control points and measurement tolerances | Survey authority / GIS lead | Phase 3 spatial design acceptance |
| D-05 | Current parcel numbering, reference codes, boundaries and parcel split/merge rules | Registry / GIS leads | Identifier/schema design |
| D-06 | Pilot counts, polygon complexity, attachment sizes, devices, coverage and offline duration | Operations / field leads | Phase 1 non-functional acceptance |
| D-07 | Hosting/data jurisdiction, connectivity, support hours, staffing, procurement and budget | Sponsor / ICT lead | Deployment/vendor selection |
| D-08 | Availability, recoverable data loss (RPO), recovery time (RTO) and funded recovery resources | Sponsor / operations lead | Phase 2 deployment/recovery architecture |
| D-09 | Public fields, map precision, permitted search and institutional disclosure | Privacy / legal leads | Public contract and certificate design |
| D-10 | Retention, correction, legal holds, archive policy and personal-data rights | Records / privacy / legal leads | Detailed data lifecycle design |
| D-11 | Legally effective registration event, digital certificate/signature recognition and anchoring-outage policy | Legal / registry leads | Registration and certificate state design |
| D-12 | Independent Fabric participants, custody, endorsement, upgrades and dispute over ledger governance | Sponsor / Fabric lead | Phase 4 network configuration |
| D-13 | Identity evidence, external restrictions search, payment/tax evidence and manual fallback authority | Legal / registry leads | Pilot workflow acceptance |
| D-14 | Device enrollment, MFA, offline unlock validity, lost-device action and survey signing method | Security / field leads | Phase 6 and Phase 9 acceptance |
| D-15 | Map/imagery licenses, offline rights, boundaries and historical evidence provenance | GIS / procurement leads | Map-data acquisition and migration |
| D-16 | Representative staff/citizen task research, language needs, accessibility and assisted access | Product / field leads | Phase 1 stories and usability criteria |
| D-17 | Supported S3-compatible service/product and encryption/key/backup capabilities | ICT / security / procurement leads | Object-storage implementation |
| D-18 | Milestone dates, delivery team, training/support capacity and pilot outcome baseline | Sponsor / product lead | Delivery commitments and pilot planning |

Legal aspects of D-01 through D-05 and D-07 through D-15 are **LEGAL VALIDATION REQUIRED** where they determine authority, rights, disclosure, retention or legally accepted evidence. This marker is a validation task, not a claim about current Sierra Leonean legislation.

## Prior-draft reconciliation

All changes below are preliminary recommendations or scope corrections. No previously approved entity/API/table name is renamed. No production migration is required because no implementation was found; any future reuse of draft schemas or code must revisit migration impact.

| ID | Finding and source | Phase 0 disposition | Future impact |
| --- | --- | --- | --- |
| C-01 | [Phase 0 tasks](../../.kiro/specs/sl-dlrbvp-phase0/tasks.md) calls Phase 0 foundational scaffolding and requests packages, API, migrations, Fabric, web/mobile and CI | Current user instruction and master Phase 0 scope take precedence; do not execute this checklist | Reassign/review relevant tasks under their correct phases before implementation |
| C-02 | [Phase 1 requirements introduction](../../.kiro/specs/sl-dlrbvp-phase1/requirements.md) claims authority over prior requirements without external approval evidence | Retain as a draft; master prompt and explicit user decisions govern | Reconcile and establish an agreed Phase 1 baseline; preserve existing IDs through mapping |
| C-03 | [Phase 0 design](../../.kiro/specs/sl-dlrbvp-phase0/design.md) uses EPSG:32629 for all Sierra Leone cadastral data | Validate the pilot CRS/datum; consider both 28N and 29N coverage and preserve source observations | Revise GIS requirements, transformation design, accuracy claims and future fixtures |
| C-04 | Phase 0 requirements/design conclude bare React Native is required by capabilities beyond Expo | Recommend evaluating Expo development builds/prebuild with native modules; retain bare as evidence-based fallback | Update mobile ADR and native dependency/build matrix before Phase 9 |
| C-05 | Phase 0 design selects `fabric-sdk-py` inside the backend | Recommend supported Fabric Gateway client via narrow Node.js/TypeScript adapter | Review service boundary, deployment, identity custody and failure handling in Phases 2/4/12 |
| C-06 | Phase 0 design selects WatermelonDB and assumes SQLCipher integration | Prefer encrypted SQLite for bounded pilot scope; prove encryption, attachments and queue durability on target devices | Replace unsupported assumptions with an explicit mobile storage/sync decision |
| C-07 | [Phase 1 design](../../.kiro/specs/sl-dlrbvp-phase1/design.md) describes blockchain anchoring as fire-and-forget | Use durable outbox, commit reconciliation and distinct legal/certificate/anchoring states | Prevent lost events and false verification; clarify outage policy and legal effect |
| C-08 | Phase 0 design proposes a ledger ID based on a short UUID prefix and illustrative district/check-character codes | Use full collision-resistant opaque identifiers; official numbering remains open | Validate real registry numbering and check-digit algorithm before schema approval |
| C-09 | Phase 0 correctness properties require active ownership percentages on each parcel to sum to 100 universally | Apply percentage constraints only to a legally defined fractional ownership set; support other tenure structures | Review right/interest modeling and test invariants; do not flatten joint/community interests |
| C-10 | Existing design/task documents select older package/version ranges as if ready for installation | Do not carry forward pins; verify maintenance, compatibility, licenses and security when implementing | Produce lockfiles and native compatibility evidence in the relevant implementation phases |
| C-11 | Existing drafts select community MinIO as a ready production default | Retain S3-compatible architecture; upstream maintenance status requires supported product selection | Decide provider/product before infrastructure build; review residency and operational cost |
| C-12 | Phase 1 design asserts a specific signature algorithm's Android Keystore support | Do not assume hardware-backed support across pilot devices | Validate algorithm, key storage, certificate/signature format and legal recognition on the selected device fleet |
| C-13 | Prior diagrams and instructions embed detailed node counts, ports, environments and a proposed government verification domain | Treat as examples, not approved infrastructure or an owned domain | Cost topology, select operating model and provision only authorized endpoints in later phases |

The technical basis for C-03 through C-06 and C-11 is linked next to the relevant recommendations in the [foundation](project-foundation.md). Key primary references: [Fabric Gateway](https://hyperledger-fabric.readthedocs.io/en/latest/gateway.html), [Expo native modules](https://docs.expo.dev/workflow/customizing/), [Expo SQLite/SQLCipher](https://docs.expo.dev/versions/latest/sdk/sqlite/), [MapLibre Expo setup](https://maplibre.org/maplibre-react-native/docs/setup/expo/), [MinIO upstream status](https://github.com/minio/minio), and the OSGeo-maintained [28N](https://spatialreference.org/ref/epsg/32628/) / [29N](https://spatialreference.org/ref/epsg/32629/) definitions. Documentation was consulted on 2026-09-22; recheck it before implementation.

## Phase 0 review checklist

- All 30 requested foundation topics are present, including a system-context and a data-flow Mermaid diagram.
- All eight user categories, eleven MVP priorities and 25 development phases are retained.
- Sensitive data stays off-chain; technical verification and legal determination remain distinct.
- Mandatory React Native/PostGIS and preferred backend/IAM/web/Fabric architecture are retained.
- Restricted transfers, multiple rights/holders, immutable history and offline field work are core requirements.
- Proposed workload/technology choices are distinguishable from mandated requirements and validated institutional decisions.
- Phase 1 deliverables are listed as future requirements work; no Phase 1 approval or implementation is claimed.
- The existing master prompt and `.kiro` drafts are retained, with conflicts recorded here instead of silently rewriting them.

Document review cannot certify runtime correctness, security, legal compliance or native compatibility. Those require the evidence and phase gates described in the foundation.

Verification completed on 2026-09-22: all 30 numbered foundation sections, all 25 ordered roadmap phases, two Mermaid blocks, balanced Markdown fences and all local document links passed structural checks. SHA-256 comparisons confirmed that the master prompt and all seven existing `.kiro` files are unchanged. The only additions are the four Markdown documents listed in the foundation delivery record. No application tests were run because this phase created no application code. Mermaid diagrams were reviewed as text; no rendering tool was installed or run.
