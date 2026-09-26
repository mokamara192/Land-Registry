# SL-DLRBVP — Discovery decisions and reconciliation

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). This is the current decision register; the [Phase 0 register](../phase-0/discovery-register.md) remains an unchanged historical record.

## Confirmed project instructions and evidence limits

- The user authorized proceeding to Phase 1. The master specification remains the governing project brief.
- Phase 1 produces requirements documentation. No application implementation, migrations, infrastructure, deployment or Phase 2 design work is authorized by this phase alone.
- The eleven MVP priorities and all eight user categories remain in scope as defined by the master and Phase 0; conditional capabilities require selected pilot policy.
- Existing `.kiro` documents are source drafts, not approvals. The new SRS retains all 78 functional IDs and adds six explicit gap requirements. Prior entities and implemented API/schema names are not renamed; no implementation migration exists at this stage.
- No stakeholder interviews, institutional sign-offs, government delegations, pilot selection, legal interpretation, vendor agreement, approved workload or funded service target were supplied or conducted in this session.

Document completion and institutional validation are separate. The package can be reviewed now. Live processing, disclosure and pilot acceptance require closure of the specific blocking decisions below. Owners are roles awaiting appointment; deadlines are dependency gates, not fabricated calendar dates.

## Open discovery decisions carried forward

All D-01–D-18 remain **OPEN** except that their questions, owners, gates and safe interim behavior have been specified here. Existing candidate targets do not close a decision.

| ID | Required decision/evidence | Owner | Dependency deadline | Interim requirement |
| --- | --- | --- | --- | --- |
| D-01 | Select pilot district/community, eligible case types and tenure scope | Sponsor/registry | Before institutional SRS scope approval | Controlled-pilot assumption; disable unvalidated case types; LV-02 |
| D-02 | Verify mandates, accountable owner/custodian, officer delegations and jurisdiction | Sponsor/legal | Before approval-role activation and sensitive real-data use | No legal authority inferred from admin role; LV-01/LV-07 |
| D-03 | Confirm notices, objections, consent, witnesses, representation and appeal/referral | Legal/community/registry | Before dependent workflow design is accepted | Configurable guarded branches with no invented deadlines; LV-02/LV-05 |
| D-04 | Confirm survey CRS/datum/control and accuracy/measurement policy | Survey/GIS | Before Phase 3 authoritative spatial design acceptance | Preserve source evidence; no single nationwide UTM assumption; LV-03 |
| D-05 | Confirm numbering, geography codes and split/merge/correction policy | Registry/GIS | Before official identifier allocation design | Full immutable internal references; official scheme unresolved; LV-04 |
| D-06 | Measure pilot counts, geometry/file sizes, field devices and connectivity | Product/field/operations | Before non-functional baseline approval | Use T-01–T-04/T-06 as labeled synthetic test assumptions |
| D-07 | Choose lawful hosting jurisdiction, budget, procurement and operating model | Sponsor/ICT/privacy | Before deployment/vendor commitment or live hosting | Private storage architecture only; no assumed data-residency rule; LV-07 |
| D-08 | Approve availability, RPO/RTO and resourced recovery procedure | Sponsor/operations/security | Before Phase 2 deployment/recovery architecture exit | T-07/T-08 are proposals, not SLAs |
| D-09 | Approve public fields, exact-reference search, map precision and institutional disclosure | Privacy/legal/registry | Before any live public contract activation | Default-deny; candidate allowlist only; LV-07 |
| D-10 | Approve retention, legal holds, correction/access rights and archive governance | Records/privacy/legal | Before data lifecycle/schema acceptance and live collection | Version history without blanket permanent PII retention; LV-07 |
| D-11 | Define legal recording/effective event and digital certificate/signature effects, including outages | Legal/registry/security | Before final state/issuance architecture acceptance | Preserve decision and pending proof separately; no unapproved legal-effect claim; LV-06 |
| D-12 | Confirm Fabric participants, meaningful independence, endorsement, keys and upgrade governance | Sponsor/Fabric/security | Before Phase 4 network configuration | No production topology or independent-trust claim from a single-operator demo |
| D-13 | Validate external checks, evidence freshness and lawful manual alternatives | Registry/legal/integration | Before dependent transfer/registration acceptance | Missing mandatory evidence blocks completion; LV-08 |
| D-14 | Select device/MFA/key/signature, offline authorization and recovery policy | Security/field | Before Phase 6/9 acceptance | No instant offline revocation or universal hardware-key support claim; LV-03/LV-06 |
| D-15 | Obtain licensed maps/control/boundaries and source evidence provenance | GIS/procurement | Before map-data acquisition or migration | No assumed offline rights; basemaps remain distinct from accepted legal boundaries |
| D-16 | Research representative users, languages, assisted access and accessibility | Product/field | Before story/usability acceptance | Plain-language/assisted requirements; T-09/T-10 pending |
| D-17 | Select supported S3-compatible product/provider and custody/recovery capabilities | ICT/security/procurement | Before object-storage implementation | Vendor neutral; Phase 0 support concern remains to be rechecked at procurement |
| D-18 | Agree delivery dates/team, training/support and pilot outcome baseline | Sponsor/product | Before delivery commitments and pilot launch plan | Ordered phase gates only, no invented schedule or staffing |

## Stakeholder discovery agenda and evidence log

| Session to arrange | Participants | Required outputs | Current evidence |
| --- | --- | --- | --- |
| Mandate and workflow review | Registry sponsor, legal counsel, district leadership | LV-01/LV-02/LV-05/LV-06 decisions with effective sources and real case exceptions | Not conducted |
| Tenure and participation workshop | Citizens/co-holders, customary/family/community representatives, assisted-service staff | Representation/consent model, complaints route, language/access needs and unsupported-case referral | Not conducted |
| Survey/data review | Survey authority, GIS custodians, working surveyors | Approved CRS/control fixtures, instrument/accuracy policy, sample plans and field connectivity/device measurements | Not conducted |
| Privacy/security/operations workshop | Records custodian, privacy/security/ICT, procurement | Disclosure/retention/hosting, assurance/key custody, budgeted support/RPO/RTO and incident responsibilities | Not conducted |
| Pilot acceptance workshop | Sponsor, district officers, field staff, QA and support | Approved scope, task/load profiles, success measures, trained role owners and readiness gates | Not conducted |

For each future session record participants/capacity, date, source evidence, decisions, dissent/remaining questions, linked requirement changes and accountable follow-up. Do not replace missing evidence with assumed stakeholder consent.

## Disposition of Phase 0 conflicts

“Requirements addressed” means the new package avoids the unsafe assumption. It does not approve a library, legal rule or deployment choice.

| Conflict | Current disposition and affected artifacts | Migration / next action |
| --- | --- | --- |
| C-01 Phase 0 implementation task list | Scope corrected: Phase 1 docs only; root status/instructions reflect authorization | No code migration; re-plan tasks in correct later phases |
| C-02 Draft's self-declared authority | SRS authority and status explicit; preserve functional IDs and provide exact traceability | Reconcile approval record at stakeholder review |
| C-03 Universal EPSG:32629 | REQ-1.04.1, NF-05 and LV-03 require validated CRS/provenance rather than universal zone | Phase 2/3 CRS ADR and control-point evidence |
| C-04 Bare React Native asserted mandatory | React Native remains mandatory; Expo/bare decision remains a Phase 0 recommendation for native validation | Phase 2 ADR and Phase 9 compatibility exercise |
| C-05 Python Fabric client assumed | Supported Gateway integration remains an architecture decision satisfying IF-05 | Phase 2/4/12 adapter/identity design |
| C-06 WatermelonDB/SQLCipher presumed | REQ-1.15.2 specifies encrypted durable behavior without adopting an unverified integration | Prove selected native storage, attachment/key protection and sync |
| C-07 Fire-and-forget anchoring | REQ-1.17.2/.3, BR-007/033 and WF-11 require durable intent and commit reconciliation | Phase 2 operational transaction/recovery design |
| C-08 Truncated ledger UUID and illustrative official codes | BR-010 and D-05 preserve uniqueness and defer official numbering policy | Validate full identifier and lineage design in Phase 3 |
| C-09 Universal 100% / equal collective shares | REQ-1.05.2/.4, BR-027, CP-03 and AC-13 constrain only applicable fractional rights sets | Phase 3 tenure-aware model; no synthetic percentages |
| C-10 Older pins presented as current | NF-11 defers compatibility/support verification and pinning to implementation | No package installed; record dependency evidence when selected |
| C-11 Community MinIO default | IF-04 remains S3-compatible; vendor decision D-17 stays open | Recheck support/residency/licensing before selection |
| C-12 Device signature hardware assumptions | REQ-1.03.5 and D-14 require exact evidence signatures and device/custody validation | Native/key-policy exercise; no unsupported hardware claim |
| C-13 Assumed topology, domain and ports | Interface requirements do not assert provisioned endpoints or fixed node counts | Cost/provision through authorized architecture/operations work |

## Additional contradictions addressed in Phase 1

| ID | Prior draft assumption | Corrected requirement / rationale |
| --- | --- | --- |
| C-14 | Names a ministry/custodian and allows national administrators to approve by role | LV-01/LV-07 and BR-008 require actual mandate/custody evidence; no institutional name asserted as legally correct |
| C-15 | Transfer atomically includes database, Fabric commit and PDF signing/issuance | BR-033 and AC-17 separate atomic operational changes from recoverable external work; no distributed rollback claim |
| C-16 | Fixed publicly exposed boundary/dispute/restriction flags | LV-07, IF/public-field policy and AC-20 default-deny pending disclosure approval, including sensitive booleans |
| C-17 | Immediate token revocation on every device while relying only on cached token roles | Current write checks, measured online propagation and bounded offline policy replace the inconsistent promise |
| C-18 | Conflicting performance/availability targets, node counts and mandatory libraries | NF-01–NF-16 map all old NFR families; T-01–T-10 are explicit proposals; topology remains later design |
| C-19 | All certificates of a parcel superseded, universal terminal verification result and invalid treated as lifecycle | WF-04/WF-07 scope supersession to affected rights and separate lifecycle, integrity and unavailable proof |
| C-20 | Event-name typo `CertificateSuperseeded` and variants of release/discharge names | Requirements describe semantic event obligations; canonical event vocabulary and explicit alias/migration mapping must be chosen in Phase 2, not silently renamed now |
| C-21 | WatermelonDB protocol and stub adapters required as if functional requirements | IF-06/IF-10 define observable sync/evidence behavior; no dependency on a specific sync library or mock government clearance |
| C-22 | Offline indefinite/no-loss wording and 24-hour cached credential alongside multi-day field work | NF-06/T-04 distinguish evidence endurance from local authorization and total-device-loss risk; expired access cannot delete unsynced work |

The source drafts remain unchanged. This review reconciles requirements and known contradictions; it does not certify the old implementation snippets, SQL, algorithms or dependency versions.

## Phase 1 change and delivery record

| Item | Recorded result |
| --- | --- |
| Objective | Requirements package with explicit roles, stories, acceptance, rules, workflows, boundaries and traceability |
| Architecture decisions | Retain Phase 0 direction; document behavioral constraints and questions for Phase 2, not final topology/schema |
| Files | Nine Markdown artifacts under `docs/phase-1`; root `README.md` and `AGENTS.md` updated for current scope |
| Database/API/production implementation | None; conceptual contracts only |
| Security review | Authorization boundaries, fraud/failure scenarios, privacy classification, audit and key/offline requirements specified; no runtime security certification |
| Tests | Future AC/CP scenarios defined; document structural/reference checks reported in the traceability document; no executable application tests |
| Setup/run instructions | Not applicable; read Markdown with Mermaid support; no dependencies installed |
| Integration with prior phases | Master, Phase 0 and `.kiro` sources preserved; mappings and semantic changes recorded here |
| Next phase | Phase 2 architecture, after subsequent user authorization; carry unresolved decisions into explicit architecture constraints |

The documentation handoff is ready when reference/coverage checks pass. Institutional requirements acceptance remains pending named reviewers, evidence and resolution of the dependent open decisions; no such sign-off is implied by “proceed to phase 1.”
