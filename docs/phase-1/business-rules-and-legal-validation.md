# SL-DLRBVP — Business rules and legal validation

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). Rules BR-001–BR-030 retain the prior draft identifiers with the corrected semantics below; BR-031–BR-036 extend them. These are product/engineering rules, not assertions of Sierra Leonean law.

## Business rules

All material transitions require current authorization, evidence version, policy version, recording time and audit. A linked legal validation item is a prerequisite for the applicable live operation. No legal rule in this register is marked validated: no competent-authority evidence has been supplied.

| ID | Current rule | Legal/policy dependency |
| --- | --- | --- |
| BR-001 | Proposed registration must assess equality, containment, partial overlap and topology against the relevant accepted boundary set, including concurrent candidates; authorized treatment of layered rights/shared boundaries is explicit | LV-03, LV-04 |
| BR-002 | A substantiated dispute hold or unresolved eligibility assessment blocks dependent transfer completion until an authorized release/assessment; mere intake is not an automatic legal judgment | LV-05 |
| BR-003 | Current effective encumbrances and restrictions are checked against affected rights immediately before completion; unknown/stale required external evidence blocks completion | LV-05, LV-08 |
| BR-004 | A completed transfer or correction that supersedes a certificate's covered rights version marks that issued certificate SUPERSEDED immediately; the replacement may still be pending, but the old certificate cannot remain valid | LV-06 |
| BR-005 | Sensitive actions, protected evidence access, decisions, failed critical transitions and administrative changes are attributable and auditable; decision success requires durable audit evidence | LV-07 for retained fields |
| BR-006 | Confidential personal content never enters ledger payloads or ledger-visible identities; hashes/opaque identifiers still undergo linkability and purpose review | LV-07 |
| BR-007 | Preserve decisions and durable anchoring intent during ledger outage; legal effect follows the validated policy, and fully verified publication waits for required confirmation | LV-06 |
| BR-008 | Only a person with a verified mandate, explicit scoped approval grant and required independent-review conditions may approve a legal action; role labels alone are insufficient | LV-01 |
| BR-009 | A state transition requires an allowed edge, current version, guards, authority and policy; changed material evidence invalidates affected prior approvals | LV-02, LV-03 |
| BR-010 | Registered parcel numbers are unique, stable and never reused; a correction or split/merge uses an authorized lineage process rather than silent renumbering | LV-04 |
| BR-011 | Preserve the complete authorized lineage of rights and interests; close/supersede affected versions without overwriting historical legal events | LV-07 |
| BR-012 | Replacing a document creates a new immutable version and fingerprint; any retention/redaction action must retain an evidenced disposition and follow approved policy | LV-07 |
| BR-013 | A QR code contains an approved verification reference, never private identity data; knowledge of the reference is not authorization to retrieve private files | LV-07 |
| BR-014 | Ordinary users, administrators and application interfaces cannot edit/delete audit history; privileged threats require independent tamper evidence and recovery controls | LV-07 |
| BR-015 | A submitted survey must bind a valid authorized signature to its exact version/manifest; signature validity does not replace accuracy or legal acceptance review | LV-03, LV-06 |
| BR-016 | Registration eligibility requires up-to-date accepted survey/GIS assessment and a concurrency-safe final check; earlier checks cannot authorize a stale boundary | LV-03, LV-04 |
| BR-017 | Required collective/community/family consent and representative capacity are determined by validated tenure policy; missing or contested evidence prevents progression | LV-02 |
| BR-018 | A registered case cannot be reset to a draft; correction, suspension, reversal or annulment, if authorized, uses a linked decision/history process | LV-01, LV-06 |
| BR-019 | An institution submits a request and supporting legal/consent evidence; only an authorized registry decision can register or discharge its encumbrance | LV-05 |
| BR-020 | Transfer creates successors and closes only affected interests atomically in the operational record; unaffected co-holders/rights and complete history are preserved | LV-02, LV-06 |
| BR-021 | Competent humans decide disputes; the platform records evidence and procedural outcomes, with a separate decision for hold activation/release | LV-01, LV-05 |
| BR-022 | Only approved versioned commitments, necessary event metadata and opaque references may be anchored; a UUID is not automatically anonymous and human identifiers require privacy review | LV-07 |
| BR-023 | Verify critical released document bytes against their expected fingerprint/signature policy; mismatch blocks release and raises an attributed integrity incident, never a replacement of the expected hash | LV-06 |
| BR-024 | Authentication, recovery, failed assurance and grant changes produce protected audit events; log no password, token, recovery secret or unnecessary identity evidence | LV-07 |
| BR-025 | Public endpoints have bounded queries and configurable abuse controls, validated against shared-network access; rate limits do not grant disclosure rights | Operational policy NF-03 |
| BR-026 | Survey observations preserve actual CRS, datum, method and accuracy; missing or insufficient quality cannot be silently treated as valid, and mobile estimates are provisional | LV-03 |
| BR-027 | Where law defines fractional interests, enforce a complete valid allocation within that rights set; undivided/joint/collective rights may have no numerical fractions and must not receive invented equal shares | LV-02 |
| BR-028 | Required public notice timing uses proven publication and the validated calendar/time policy; unresolved objections block dependent approval; no hardcoded universal duration | LV-02 |
| BR-029 | Finalize/sign certificate bytes, then hash and anchor them; a generated artifact is not an issued verified certificate until all required checks pass | LV-06 |
| BR-030 | Production errors carry safe categories and correlation references without stack traces, database details, tokens or unauthorized object existence | No legal claim |
| BR-031 | Apply least privilege and record/field authorization consistently to direct reads, joins, history, counts, exports, files and asynchronous outputs | LV-01, LV-07 |
| BR-032 | Sync acceptance rechecks caller/assignment/version and verifies completed evidence; replay is bound to caller, operation and payload; conflicts preserve both versions | LV-03; offline policy NF-06 |
| BR-033 | The operational rights/history/audit/outbox commit is atomic; object finalization, signing, notification and Fabric commit are recoverable separate steps with truthful pending/failure status | LV-06 |
| BR-034 | Certificate lifecycle and integrity/anchor availability are separate; invalid evidence, revoked status, supersession, suspension and temporary inability to verify must not collapse into one status | LV-06, LV-07 |
| BR-035 | Reports/notifications disclose only the permitted view at delivery time; their failure never reverses an authorized registry transaction | LV-07 |
| BR-036 | Retention actions cannot silently destroy unsynchronized evidence, critical history or material under a legal hold; privacy minimization and archival requirements require an explicit reviewed policy | LV-07 |

## Legal validation register

Status for every item below: **LEGAL VALIDATION REQUIRED — OPEN**. Owners are proposed roles; responsible individuals must be appointed. Deadlines are dependency gates because no calendar plan is approved. A rule is validated only by recorded competent-authority review of its applicable text, scope, effective date and implementation interpretation.

| ID | Questions / required evidence | Owner | Deadline / blocked capability | Phase 0 decisions |
| --- | --- | --- | --- | --- |
| LV-01 | Which institution has each registration, survey-acceptance, transfer, restriction, dispute and certificate power? Supply current mandate, delegations, jurisdiction and authorized officer appointments | Sponsor / legal lead | Before approval-role activation or live case handling | D-02 |
| LV-02 | For each selected tenure/case: eligible holders, representation, identity assurance, fractional/undivided interests, consent, witnesses, notices/objections, fees and valid transfer types; supply signed workflow interpretation | Registry / legal / community leads | Before enabling the case type; unsupported cases remain referred | D-01, D-03, D-13 |
| LV-03 | Accepted surveyor qualification, instruments, control network, datum/CRS, ground/grid area, tolerances and signature/evidence acceptance; supply survey authority standard and approved control fixtures | Survey authority / GIS lead | Before authoritative spatial model/acceptance | D-04, D-14, D-15 |
| LV-04 | Official identifiers, current administrative codes, renumbering/corrections, splits/merges and layered-right/boundary rules; supply registry numbering and cadastral procedure | Registry / GIS / legal leads | Before official number allocation and registration | D-05 |
| LV-05 | Which holds prohibit which transactions, how disputes trigger review, who may release/override, required mortgage/court/external evidence and appeal effect; supply competent authority procedures | Registry / legal / court liaison | Before transfer completion or live restriction/dispute decisions | D-03, D-13 |
| LV-06 | Legally effective recording event/date; recognition of digital certificate and survey signatures; certificate form, correction, suspension, revocation, reinstatement and outage behavior; supply approved process and signature/custody policy | Legal / registry / security leads | Before legal state design acceptance and issuance | D-11, D-14 |
| LV-07 | Responsible controller/custodian/processor, permitted purposes, public fields/maps/search, institutional disclosures, retention, rights handling, hosting/cross-border transfers and incident duties; supply approved data policy | Privacy / legal / records / ICT leads | Before personal-data acquisition, public disclosure or live hosting | D-07, D-09, D-10, D-15 |
| LV-08 | Required identity/payment/tax/court/encumbrance searches, evidence freshness and legally authorized manual fallback; supply interface or manual verification procedure | Registry / legal / integration leads | Before depending on external clearance in live cases | D-13 |

## Evidence and policy change control

For each validation decision retain: reviewer/authority, source title and version, jurisdiction/tenure/case scope, review date, effective interval, approved interpretation, linked rules/requirements, unresolved exceptions and review trigger. A URL or a general statement that law was reviewed is not sufficient approval evidence.

No stakeholder interview, statutory interpretation, signature recognition or government mandate has been confirmed in this session. Prior draft claims about named ministries, blanket administrator authority, fixed notice periods or equal family shares are not adopted.

When approved policy changes, version it and identify affected in-flight and completed cases. Do not reinterpret historical evidence silently. A completed record needing legal correction requires a new authorized procedure; an in-flight case may be migrated only with an explicit impact record and renewed affected checks.

The [workflows](workflows.md) describe technical guards and configurable branches. They do not assign legal powers by themselves.
