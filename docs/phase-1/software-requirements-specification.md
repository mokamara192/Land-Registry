# SL-DLRBVP — Software Requirements Specification

Version: 1.0 requirements draft. Date: 2026-09-22. Phase: 1 — Business and System Requirements. Status: prepared for stakeholder validation; no claim of legal, institutional or operational approval.

Governing sources: [master specification](../../Master_prompt.md), [Phase 0 foundation](../phase-0/project-foundation.md) and [discovery register](../phase-0/discovery-register.md). The user's instruction to proceed authorizes Phase 1 documentation. It does not resolve unanswered institutional questions or authorize later implementation phases.

## 1. Purpose and specification structure

Specify observable behavior for a controlled Sierra Leone land-registry pilot, preserving authorized human decision-making, privacy, spatial accuracy, offline field work and tamper-evident history. Technical verification establishes consistency of recorded evidence; it does not create legal ownership.

This SRS is the index and functional catalogue for the Phase 1 package:

- [Roles and permissions](roles-and-permissions.md)
- [User stories and acceptance scenarios](user-stories-and-acceptance.md)
- [Business rules and legal validation](business-rules-and-legal-validation.md)
- [Workflows](workflows.md)
- [System boundaries and interfaces](system-boundaries-and-interfaces.md)
- [Non-functional acceptance](non-functional-acceptance.md)
- [Traceability and release gates](traceability-and-release-gates.md)
- [Discovery decisions and draft reconciliation](discovery-decisions.md)

The master and subsequent explicit user decisions govern conflicts. Existing `.kiro` files are preserved historical drafts. All 78 prior functional requirement IDs are retained with explicit semantic corrections in the decisions register; six new requirements extend the catalogue. Prior subcriteria are not automatically carried forward where they contradict this package. No approved entity, API or table has been renamed.

## 2. Scope and priority

**M** = mandatory MVP behavior. **S** = mandatory safety/operational subset described in the row; broader lifecycle deferred. **C** = conditional: mandatory when the selected legally approved pilot case/channel needs it, otherwise disabled or deferred with a recorded decision. A C classification cannot waive an applicable legal process.

Include all eleven master MVP priorities: authentication/roles, applications, parcel GIS, survey workflow, ownership registration, anchoring, certificates, QR verification, ownership history, transfers and audit. Include supporting evidence storage, basic holds/referrals, notification center, monitoring and recovery.

Exclude cryptocurrency, speculative NFTs and autonomous legal adjudication permanently. Defer national rollout, full institutional lending and dispute proceedings, mass migration/OCR, advanced analytics/AI, unavailable government integrations and optional channels. A legally necessary prerequisite must be completed or its dependent case type disabled; it cannot be replaced by a mock result.

Keep Next.js/React/TypeScript, React Native/TypeScript, FastAPI, PostgreSQL/PostGIS, Keycloak, S3-compatible storage and permissioned Hyperledger Fabric as the project direction. Phase 0 technology recommendations remain provisional. This phase does not select new package versions, native libraries, physical schemas, endpoint payloads or deployment topology.

## 3. Terminology and policy status

| Term | Meaning |
| --- | --- |
| Parcel | Referenced spatial land unit with proposed/accepted boundary versions; not necessarily a single owner or single right |
| Party / user | Legal person, organization or validated collective representation versus an authenticated account; they are distinct concepts |
| LandRight / OwnershipInterest | Nature of a right versus a holder's interest in the relevant rights set; percentages may be inapplicable |
| Official decision | Attributed action by a person with verified authority under the applicable policy |
| Effective time / recording time | Claimed legally effective time supported by evidence versus trustworthy system recording time; both retained |
| Certificate lifecycle / proof status | Whether a certificate is current, suspended, revoked or superseded versus whether required evidence/anchor checks are confirmed |
| Hold | An evidenced restriction or pending eligibility assessment; its legal effect requires validated authority and scope |
| Offline unlock | Local access to previously provisioned work; not a renewed server login or proof that remote permissions remain valid |
| Policy version | Reviewed, effective rule set governing a case, including legal parameters and disclosure rules |
| LEGAL VALIDATION REQUIRED | No approved legal evidence is available for this rule/parameter; resolve the linked LV item before dependent live operation |

Requirements are engineering specifications derived from the brief. Legal validity is tracked separately. Stakeholders have not supplied pilot geography, tenure policy, mandate, budget, workload, service commitments or interviews; no such approval is fabricated.

## 4. Functional requirements

Every “shall” is subject to the common authorization, auditing, error, privacy and failure rules below. The traceability matrix maps each ID to its master/Phase 0 source and acceptance scenarios.

### 01. Authentication and identity

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.01.1 | Citizen Account Registration | M | The platform shall register a citizen through an approved self-service or assisted identity channel, prevent account enumeration and audit account creation; email ownership alone shall not imply verified legal identity. |
| REQ-1.01.2 | Identity Verification | M | The platform shall record identity-check evidence, reviewer, outcome and policy version separately from account authentication; required assurance and accepted evidence remain LV-01/LV-02. |
| REQ-1.01.3 | Multi-Factor Authentication | M | Government, privileged and institutional accounts shall require MFA before sensitive access; recovery and step-up policies shall preserve assurance and be auditable. |
| REQ-1.01.4 | Login and Session Management | M | The platform shall enforce approved session lifetimes, logout, revocation and inactivity policy; offline unlock shall not extend API access or promise instantaneous remote revocation. |
| REQ-1.01.5 | Password Management | M | Credential recovery shall use approved, time-limited, single-use proof without disclosing account existence; secrets and recovery tokens shall not enter application logs. |
| REQ-1.01.6 | OAuth 2.0 / OIDC Token Handling | M | Clients shall use Keycloak OIDC authorization-code/PKCE flows; the API shall validate signature, issuer, audience, expiry and current authorization context before protected operations. |
| REQ-1.01.7 | Scoped Authorization | M | Every protected read, search, export and mutation shall enforce resource, jurisdiction, assignment, party relationship and action permissions server-side, denying ungranted access. |

### 02. Land registration applications

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.02.1 | Application Initiation | M | An eligible applicant or authorized representative shall create an attributed draft with a unique reference, represented party, tenure/case type and workflow-policy version. |
| REQ-1.02.2 | Parcel Information Submission | M | An application shall capture proposed location, boundary evidence, rights/holders and provenance without treating an applicant polygon as an accepted legal boundary. |
| REQ-1.02.3 | Supporting Document Upload | M | Applications shall link immutable document versions through the common quarantine, validation and access process; incomplete or rejected uploads shall not satisfy evidence requirements. |
| REQ-1.02.4 | Application Submission | M | Submission shall validate applicable mandatory evidence and identity/representation policy, snapshot the submitted version and create one submission on a same-payload retry. |
| REQ-1.02.5 | Application Tracking | M | Applicants shall see permitted status, outstanding actions, reasons and timestamps for their cases without viewing confidential officer notes or third-party evidence. |
| REQ-1.02.6 | Officer Assignment and Application Review | M | Authorized case managers shall assign scoped reviewers and surveys; reassignment shall be audited and shall invalidate stale permissions before subsequent protected actions. |
| REQ-1.02.7 | Request for Additional Information | M | A reviewer shall specify corrections and preserve prior versions; resubmission shall restart affected checks and invalidate approvals dependent on changed evidence. |
| REQ-1.02.8 | Application Approval | M | A legally authorized approver shall record a reasoned decision only after current evidence, survey, restrictions, required notices and consents pass policy and separation-of-duties checks. |
| REQ-1.02.9 | Application Rejection | M | A qualified reviewer shall record a reasoned rejection and permitted response/referral route; rejection shall preserve the application and decision evidence. |
| REQ-1.02.10 | Public Notice Period | C | For a case requiring notice, the platform shall record authorized content, publication proof and legally defined timing; objections or incomplete timing shall prevent approval progression. |
| REQ-1.02.11 | State Machine Enforcement | M | The platform shall allow only versioned workflow transitions with current guards, expected record version and authorized actor; registration history shall not be reset to draft. |
| REQ-1.02.12 | Assisted Application Entry | M | An authorized officer shall capture applications on behalf of an identified party with representation/attestation evidence; the record shall distinguish applicant, operator and approver. |

### 03. Survey management

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.03.1 | Survey Assignment | M | A survey shall identify its assigned surveyor, case, location, source version, required evidence and permitted offline scope; assignment changes shall remain auditable. |
| REQ-1.03.2 | Offline GPS Coordinate Capture | M | The mobile app shall preserve observations, source CRS/datum, time, accuracy, method/instrument and optional altitude without converting missing accuracy into an acceptable default. |
| REQ-1.03.3 | Parcel Boundary Polygon Capture | M | The surveyor shall assemble and revise boundary geometry with provisional measurements; server validation and authorized acceptance shall determine the accepted version. |
| REQ-1.03.4 | Field Evidence Capture | M | Photos, plans, landmarks, adjacency, permitted neighboring-party observations and notes shall retain provenance and linkage to their survey version, including while offline. |
| REQ-1.03.5 | Survey Digital Signature and Submission | M | Submission shall bind a verified surveyor signature to the exact evidence manifest/version; altered or incomplete signed evidence shall be rejected pending correction. |
| REQ-1.03.6 | Offline Synchronization | M | Synchronization shall authenticate, validate assignment, resume attachments and durably acknowledge accepted operations; repeat identifiers with changed payloads shall conflict. |
| REQ-1.03.7 | Synchronization Conflict Resolution | M | Concurrent changes to accepted boundaries or evidence shall preserve both versions and require authorized review rather than last-write-wins replacement. |
| REQ-1.03.8 | Survey Review by Officer | M | An independent qualified reviewer shall accept, reject or request correction with reasons under the approved survey policy; acceptance shall identify the immutable evidence version. |

### 04. GIS and parcel management

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.04.1 | Parcel Geometry Storage | M | The platform shall store native PostGIS geometry with declared reference systems and original observations; transformations and measurement tolerances require validated survey policy. |
| REQ-1.04.2 | Parcel Overlap Detection | M | Validation shall detect equality, partial intersection, containment and invalid polygons; touching boundaries and layered rights shall be assessed under explicit policy, including concurrent registration. |
| REQ-1.04.3 | Parcel Creation and Registration | M | Official registration shall allocate a unique stable number and full immutable internal reference only through the approved workflow; retry and concurrency shall not create duplicate parcels. |
| REQ-1.04.4 | Parcel Boundary History | M | An accepted boundary change shall create a new linked version with authority and evidence; historical geometry and its measurements shall remain reconstructable. |
| REQ-1.04.5 | Parcel Search | M | Authorized searches shall support permitted identifier, location, map and approved party filters with bounded pagination and consistent row/field authorization. |
| REQ-1.04.6 | Map Visualization | M | Maps shall separate basemaps, proposed surveys and accepted boundaries, display attribution/accuracy context and expose only approved layers for the caller. |
| REQ-1.04.7 | Spatial Measurements and Relationships | M | Area, perimeter, adjacency, containment and spatial search shall use validated coordinate transformations and units; client estimates shall be distinguished from authoritative accepted measurements. |

### 05. Ownership registration and history

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.05.1 | Single Owner Registration | M | A registered right shall link its holder, legal basis, tenure, effective date, recording time and approval evidence; an account identity shall not stand in for a legal party. |
| REQ-1.05.2 | Joint Ownership Registration | M | The platform shall represent multiple holders and applicable fractional or undivided interests without inventing equal percentages; fractional totals apply only within the appropriate rights set. |
| REQ-1.05.3 | Ownership History View | M | Authorized history shall retain predecessor/successor interests and correction decisions; disclosure of former holders' personal details shall follow the caller's permitted purpose. |
| REQ-1.05.4 | Organizational and Collective Interests | C | Supported tenure cases shall represent organizations, families or communities through validated legal representation and consent evidence, without forcing collective rights into one citizen account. |

### 06. Ownership transfers

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.06.1 | Transfer Request Initiation | M | An entitled party or authorized representative shall initiate an attributed request for specific rights; early block checks shall preserve a restricted request/audit trail without allowing completion. |
| REQ-1.06.2 | Buyer Information and Consent | M | The request shall record receiving parties, validated representation, necessary consents and transaction evidence; no universal co-holder/consent rule shall be assumed across tenures. |
| REQ-1.06.3 | Transfer Approval and Execution | M | Completion shall atomically transition affected operational interests, invalidate affected current-certificate eligibility, append history/audit and persist required follow-up events; external signing/ledger actions shall reconcile separately. |
| REQ-1.06.4 | Transfer Block Enforcement | M | Approval and completion shall recheck current rights, restrictions, dispute holds, required external evidence and consent under concurrency control; unknown eligibility shall block completion. |

### 07. Certificates and QR verification

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.07.1 | Certificate Generation | M | Authorized issuance shall bind a certificate to a specific rights version, finalize signed bytes, preserve its hash and request an anchor; only eligible confirmed proof may become fully verified. |
| REQ-1.07.2 | Certificate Download | M | Downloads shall authorize the caller and requested version, verify critical document integrity and label historical/revoked copies clearly; pending artifacts shall not be offered as issued certificates. |
| REQ-1.07.3 | Certificate Verification (Public) | M | Verification shall evaluate lifecycle, current rights relevance, document/signature evidence and anchor confirmation, returning an approved minimal outcome with freshness and uncertainty. |
| REQ-1.07.4 | Certificate Revocation and Supersession | M | Authorized revocation or replacement shall record reason, predecessor/successor and audit evidence; terminal certificates shall never return to active validity through an update. |
| REQ-1.07.5 | Certificate Suspension and Reinstatement | M | A suspension shall prevent a valid result immediately; authorized reinstatement shall rerun eligibility checks and record a new event, while revoked/superseded versions remain terminal. |

### 08. Encumbrances and mortgages

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.08.1 | Encumbrance Registration | S | The MVP shall record restrictions/encumbrance holds with source authority, affected right, effective interval, evidence and blocking assessment; institutional mortgage origination is later scope. |
| REQ-1.08.2 | Encumbrance Discharge | S | Only an authorized decision supported by release evidence shall end a hold; record history and anchor obligations shall remain, and ending one hold shall not remove others. |
| REQ-1.08.3 | Active Encumbrance Query | M | Transfer checks shall read current effective restrictions and required external-search evidence; absent or stale evidence shall not be interpreted as a clear title. |

### 09. Dispute management

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.09.1 | Dispute Submission | S | Citizens or authorized staff shall record an attributed complaint, affected interest and private evidence; intake shall trigger review, not automatic legal adjudication. |
| REQ-1.09.2 | Dispute State Management | S | MVP intake, review, referral and hold assessment shall be auditable; detailed mediation/hearing/appeal management is later scope unless legally required for a pilot case. |
| REQ-1.09.3 | Dispute Resolution and Blockchain Recording | S | An authorized decision shall reference competent authority and evidence; any hold change is separately authorized and selected procedural commitments may be anchored without narratives. |

### 10. Public verification

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.10.1 | Certificate Verification by QR Code | M | A QR reference shall resolve to permitted verification information without acting as a credential for private files; a copied code shall not establish the surrounding document's integrity. |
| REQ-1.10.2 | Certificate Verification by Certificate Number | M | A permitted exact-reference lookup shall apply equivalent verification and rate/privacy controls; unrestricted owner-name discovery shall be unavailable. |
| REQ-1.10.3 | Parcel Status Check | C | Public parcel status shall be disclosed only under an approved field/search policy; unauthorized and undisclosed records shall not leak existence through response differences. |
| REQ-1.10.4 | Public Map View | C | A public map shall be enabled only for approved datasets, precision and disclosure purposes; absence of an approved policy shall keep this capability disabled. |

### 11. Notifications

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.11.1 | Notification Event Coverage | M | Application, survey, correction, decision, transfer, certificate and relevant hold events shall produce attributed notifications after the responsible state change is durable. |
| REQ-1.11.2 | In-App Notification Center | M | Recipients shall see only their authorized notifications and read/unread state; notification text shall direct users to authenticated records without unnecessary private details. |
| REQ-1.11.3 | Email Notifications | C | Email delivery shall use an approved provider, verified destination and channel policy with retries/delivery status; failure shall not reverse a registry decision. |
| REQ-1.11.4 | Push Notifications (Mobile) | C | Push shall follow device enrollment and preferences, exclude confidential content and stale-device access, and retain in-app status when device/provider delivery is unavailable. |

### 12. Administration and audit

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.12.1 | User Management | M | Authorized identity administrators shall provision/suspend scoped accounts and grants with review and audit; no user shall approve their own privilege elevation. |
| REQ-1.12.2 | Audit Log Access and Management | M | Sensitive events and authorized audit reads/exports shall be attributable and protected from ordinary administrator edits; access to audit data shall itself be scoped. |
| REQ-1.12.3 | Suspicious Activity Monitoring | M | Defined security/integrity signals shall create reviewable alerts without automatically deciding ownership or guilt; thresholds and response ownership require configuration. |
| REQ-1.12.4 | Workflow Configuration | M | Authorized policy changes shall be versioned, tested and reviewed before activation; existing cases shall retain their policy version or undergo an explicit audited migration. |
| REQ-1.12.5 | System Health Monitoring | M | Operators shall observe availability, failed jobs, anchor age, sync failures, storage and backup health without exposing credentials or private payloads through public probes. |
| REQ-1.12.6 | Blockchain Node Management | S | Authorized infrastructure operators shall follow controlled membership/key/change procedures; a national administration UI role shall not automatically confer node-shell or signing-key access. |

### 13. Reporting and analytics

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.13.1 | District-Level Dashboards | M | District users shall see scoped workload, status, age, processing-time and survey summaries with defined denominators and refresh time. |
| REQ-1.13.2 | National Dashboard | S | Authorized oversight shall aggregate the pilot within permitted disclosure rules; national-scale analytics and nationwide rollout remain later scope. |
| REQ-1.13.3 | Report Generation and Export | M | Exports shall apply the same row/field controls as interactive views, record audit evidence and protect against disclosure via small aggregates, downloaded files or spreadsheet content. |

### 14. Customary and community land

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.14.1 | Customary Tenure Registration | C | Only validated pilot tenure workflows shall be enabled; unsupported cases shall receive an assisted referral without being converted into a different ownership model. |
| REQ-1.14.2 | Community Consent Workflow | C | Where required, verified representatives shall provide scoped consent under the applicable policy; missing, withdrawn or disputed consent shall require renewed review. |
| REQ-1.14.3 | Traditional Authority Witness Recording | C | Relevant witness identity, capacity, jurisdiction, attestation and evidence shall be recorded privately; witness status alone shall not grant registration approval. |

### 15. Offline mobile behavior

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.15.1 | Offline Authentication | M | Approved offline unlock shall allow only previously provisioned scoped work within policy; expiry shall lock protected work without silently deleting unsynchronized evidence. |
| REQ-1.15.2 | Offline Data Storage | M | Assigned data, evidence files and durable queue metadata shall be encrypted with protected keys, separated by user and recoverable after process restart. |
| REQ-1.15.3 | Offline Map Tile Caching | M | Users shall obtain permitted map packs for assigned areas within storage/licensing limits, see coverage/freshness and retain capture capability when basemaps are unavailable. |
| REQ-1.15.4 | Background Synchronization | M | The app shall request background sync where the OS permits, expose queued/partial/failed/conflict status and provide foreground resume; immediate background execution is not guaranteed. |

### 16. Document management

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.16.1 | Document Upload and Validation | M | Private uploads shall enforce approved file/size quotas, quarantine and malware/type checks, compute integrity metadata and finalize record/object linkage before use as accepted evidence. |
| REQ-1.16.2 | Document Version History | M | Replacement shall create a new version with provenance and fingerprint; historical access and any legally authorized retention action shall be controlled and evidenced. |
| REQ-1.16.3 | Document Integrity Verification | M | The system shall verify critical document bytes against their expected fingerprint on release and scheduled checks, block corrupted release and record an alert without overwriting expected evidence. |
| REQ-1.16.4 | Blockchain Hash Anchoring for Critical Documents | M | Only selected authorized critical document commitments shall be anchored under a versioned privacy policy; payloads shall omit document contents and unnecessary personal references. |

### 17. Blockchain anchoring

| ID | Capability | Scope | Required behavior |
| --- | --- | --- | --- |
| REQ-1.17.1 | Event Anchoring Coverage | M | Selected approved parcel, rights, transfer, certificate and critical-document events shall retain versioned commitments and ledger receipts; selected hold/dispute events require separate privacy approval. |
| REQ-1.17.2 | Fail-Safe Blockchain Integration | M | An operational decision and durable anchoring intent shall not be lost between commits; ledger outages shall preserve pending work and truthful status without asserting unconfirmed verification or legal effect. |
| REQ-1.17.3 | Commit Confirmation and Reconciliation | M | Anchoring shall require a validated commit outcome, not merely submission; ambiguous outcomes shall reconcile before retry, and duplicate logical events shall not create conflicting accepted ledger state. |

## 5. Common behavior and information requirements

Protected reads and writes shall enforce the [permission policy](roles-and-permissions.md), including search, exports, files, history and asynchronous jobs. An unchanged identifier in a retry is insufficient if its payload or caller differs. All material operations require a trustworthy recording time and appropriate audit evidence; private evidence is not copied indiscriminately into logs or ledger payloads.

Validation failures shall return a stable, documented error category, safe explanation and correlation reference. Distinguish unauthenticated/unauthorized, missing or undisclosed, invalid input, stale version, policy/eligibility hold, pending work and unavailable dependency without exposing private state or stack traces. Exact HTTP codes and endpoint contracts belong to Phase 2 design.

Core conceptual data shall include accounts and scoped grants; parties and representatives; administrative geography; parcel/boundary/survey versions; application/task/approval/notice/objection evidence; rights/interests/history; transfer and affected-interest scope; encumbrance/restriction/caveat; dispute parties/evidence/decisions; versioned documents/hashes/signatures; certificates; verification records; audit; notification; ledger events/receipts. Later Sale, Lease, Mortgage, Institution and Payment lifecycles remain traceable to the master. Relationships and database constraints belong to Phase 3.

The platform shall preserve attribution, provenance, source version, legal/effective interval where applicable and distinct system recording time. It shall never infer legal truth from a matching hash, database presence, successful identity check or map intersection alone.

## 6. Non-functional and external-interface requirements

The 16 current NF requirements and their measurable/provisional targets are defined in [non-functional acceptance](non-functional-acceptance.md). Data classes, public allowlist, trust boundaries and dependency-outage behavior are defined in [system boundaries](system-boundaries-and-interfaces.md). Both documents form part of this SRS, rather than optional guidance.

## 7. Verification and phase boundary

Acceptance scenarios AC-01–AC-36 are specified, not executed. Requirement/role/workflow reviews and document consistency checks are the verification available in Phase 1. No production code, schema, migrations, runnable API, network or application tests are created here.

Documentation can be complete with owned open decisions. A legally operating pilot cannot be accepted while its blocking LV decisions, service targets or operational readiness evidence remain unresolved. Phase 2 must produce the architecture views and formal decision records listed in the release-gate document after that phase is authorized.

