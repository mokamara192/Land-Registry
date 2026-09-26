# SL-DLRBVP — Phase 0: Project Discovery and Foundation

**Sierra Leone Digital Land Registry & Blockchain Verification Platform**  
**Secure Land. Verified Ownership. Transparent Transactions.**

Date: 2026-09-22. Status: discovery baseline prepared for review; institutional decisions remain unvalidated. Governing specification: [Master_prompt.md](../../Master_prompt.md). Open decisions and prior-draft reconciliation: [discovery register](discovery-register.md).

This document contains the 30 foundation deliverables requested by the master prompt. It records requirements and preliminary recommendations, not an approved legal process or a completed implementation. `P0-FR`, `P0-NFR`, `P0-BR`, and `P0-TDR` identifiers are discovery references; Phase 1 will map these to formal SRS identifiers without silently renaming existing entities or approved requirements.

## 1. Executive project overview

SL-DLRBVP will help authorized institutions manage land applications, spatial parcels, rights, evidence, approvals, transfers, and certificates as one traceable process. Citizens will submit and track applications; surveyors will capture evidence offline; officials will review and authorize changes; the public will verify permitted certificate and parcel information.

PostgreSQL/PostGIS will support operational records and spatial validation. Private object storage will hold documents. Hyperledger Fabric will preserve cryptographic commitments and critical event history across authorized organizations. A matching hash demonstrates consistency with an anchored record; it does not establish the truth of the original evidence or legal ownership.

The initial deployment is a controlled district/community pilot. National expansion follows evidence of legal suitability, usability, survey quality, security, reliable operations, and institutional capacity. Pilot geography, tenure types, budget, delivery dates, and operating authority remain unconfirmed.

## 2. Problem statement

The project brief identifies multiple sales, forged documents, duplicate registrations, unauthorized record changes, poor ownership verification, fragmented records, boundary disputes, parcel overlaps, and weak audit trails as problems to address. Their prevalence and current process costs have not been independently measured during this discovery exercise.

Digitization alone can preserve inaccurate or disputed information. The platform must therefore connect evidence, surveyed boundaries, responsible reviewers, legally applicable procedure, and versioned history. It must support correction and dispute handling without silently erasing earlier records. Field research in Phase 1 must establish a baseline for processing time, backlog, data quality, connectivity, and user access.

## 3. Project vision

Provide an accessible, trustworthy record of authorized land-administration actions that citizens and institutions can use to register, manage, and verify land interests while protecting privacy and recognizing different tenure systems.

Trust comes from accountable institutions, validated evidence, accurate surveying, controlled access, and independently verifiable history. Blockchain supports these processes; it cannot substitute for them.

## 4. General objective

Design and incrementally deliver a secure, auditable, GIS-enabled land-administration platform for Sierra Leone that supports legally authorized registration and transactions, dependable offline field work, and privacy-conscious verification.

## 5. Specific objectives

| Objective | Intended evidence of improvement |
| --- | --- |
| Reduce duplicate and fraudulent registration opportunities | Duplicate, overlap, replay, and concurrent-registration controls demonstrated against reviewed scenarios |
| Improve application visibility | Applicants and officers can identify current status, outstanding tasks, and recorded decisions |
| Improve cadastral quality | Accepted surveys retain provenance, coordinate reference, accuracy, and versioned geometry |
| Preserve rights and transaction history | Authorized reviewers can reconstruct the chain of recorded interests and transfers |
| Make certificates verifiable | Valid, modified, revoked, suspended, and superseded examples produce appropriate results |
| Support connectivity constraints | Survey evidence survives offline work, app restarts, and interrupted synchronization |
| Protect sensitive records | Role, jurisdiction, assignment, and public-field controls pass negative access tests |
| Support sustainable operations | Trained operators demonstrate monitoring, incident response, and consistent backup restoration |

These are improvement objectives, not a promise to eliminate fraud or resolve all historical disputes.

## 6. Project scope

The full platform scope includes identity and access; applications; parcel GIS; surveying; land rights and ownership interests; registration and transfers; leases, mortgages, encumbrances and restrictions; dispute procedures; documents; digital certificates; public verification; notifications; reporting; audit; and controlled institutional integrations.

Delivery channels are a responsive government/citizen/public web portal and an Android-first mobile application with role-specific surveyor and citizen interfaces. iOS compatibility is a design consideration; pilot support is not presumed. Authorized assisted application entry must support citizens without smartphones or reliable internet.

The platform records legally authorized outcomes. External institutions retain responsibility for legal authority, evidence acceptance, court decisions, identity attestations, survey standards, and any payment or tax determinations. Their exact interfaces and mandates require discovery.

## 7. Out-of-scope items

Permanently excluded: cryptocurrency, speculative land NFTs, public-chain disclosure of confidential records, autonomous AI ownership adjudication, and blockchain deciding legal disputes.

Excluded from the initial MVP: national rollout, property marketplaces, automated valuation, predictive fraud scoring, OCR-led mass migration, full mortgage servicing, full dispute/hearing case management, compulsory external identity/payment/court integrations, and broad public owner-name search. Unsupported tenure processes must be referred for assisted review rather than forced into an unsuitable model.

Phase 0 itself excludes application scaffolding, dependency installation, database schemas and migrations, chaincode, running infrastructure, and production code. Detailed architecture belongs to Phase 2 and database/GIS implementation design to Phase 3.

## 8. Key stakeholders

| Stakeholder group | Responsibility or interest | Discovery participation |
| --- | --- | --- |
| Legally designated land-registration authority and project sponsor | Mandate, accountable ownership, funding and acceptance | Confirm mandate, pilot sponsorship and decision authority |
| District land operations and registry staff | Case processing, staffing, records and local service delivery | Map actual workflows, exceptions, workload and training needs |
| Surveying authority, licensed surveyors and GIS custodians | Survey acceptance, control points, reference systems and data quality | Validate CRS, source datasets, accuracy and overlap policy |
| Citizens, landholders, co-holders and applicants | Access, transparency, privacy and correction | Test assisted/mobile flows and understandable status messages |
| Family, community and customary representatives | Relevant rights, consent and participation | Validate representation and context-specific procedures |
| Legal advisers, courts and dispute-resolution bodies | Legal interpretation and authoritative decisions | Validate applicable rules and referral boundaries |
| Banks and other authorized institutions | Controlled verification and future encumbrance workflows | Define permitted purposes and data access |
| Government ICT, security, privacy and records teams | Hosting, retention, keys, operations and incident management | Set operational and disclosure policies |
| Auditors, funders and implementation partners | Evidence of correctness, costs and sustainable delivery | Review controls, outcomes and ownership of operations |

These are stakeholder categories, not assertions about the statutory powers of a named institution. Authority assignments are `LEGAL VALIDATION REQUIRED`.

## 9. User categories

| Category | Principal access | Boundary |
| --- | --- | --- |
| Public user | Approved certificate/parcel verification and permitted map information | No access to confidential personal records or general owner directory |
| Citizen / landowner | Own applications, authorized interests, documents, certificates and requests | A login or identity check is not proof of land ownership |
| Surveyor / field officer | Assigned surveys, field capture, submission and correction | Cannot approve their own ownership registration |
| Land registration officer | Assigned review, evidence checks and authorized decisions | Server enforces scope and separation of duties |
| District land administrator | District assignment, escalation, oversight and permitted approval | No implicit authority over other districts |
| National administrator | Configuration, roles, reference data and national oversight | System administration does not automatically confer legal approval rights |
| Customary / community authority | Scoped attestations, consent and relevant records | Jurisdiction and representative authority must be verified |
| Financial / authorized external institution | Purpose-limited verification and later mortgage requests | No unrestricted access to citizen records |

Operational service accounts, Fabric identities and independent audit access require separate least-privilege policies; they are not citizen-facing roles. Community and institutional participation may be officer-assisted in the pilot if legally acceptable.

## 10. Functional requirements

Priority **M** means necessary for the MVP; **S** means the minimum safety subset in the MVP with the broader lifecycle later; **L** means later scope. Master prompt section references provide initial traceability.

| ID | Requirement | Priority | Master sections |
| --- | --- | --- | --- |
| P0-FR-01 | Authenticate users; enforce roles, jurisdiction, assignment and record-level access; support officer MFA | M | 2, 3, 16 |
| P0-FR-02 | Capture application drafts, submit evidence, request corrections, track review and record reasoned decisions | M | 9 |
| P0-FR-03 | Register stable parcel references; retain geometry versions, administrative location and permitted map views | M | 7, 8 |
| P0-FR-04 | Assign surveys; capture boundary points, accuracy, notes, photos and plans; support signed submission and review | M | 2.3, 8, 18 |
| P0-FR-05 | Validate geometry; identify duplicates, containment and overlaps; calculate area/perimeter in an appropriate CRS | M | 8 |
| P0-FR-06 | Register land rights and one or more holders with evidence, tenure and effective dates; preserve history | M | 6, 45 |
| P0-FR-07 | Process transfers through current-right, consent, restriction, evidence and human approval checks | M | 10, 12 |
| P0-FR-08 | Privately store, scan, hash and version documents; enforce authorized upload/download | M | 5, 15, 16 |
| P0-FR-09 | Anchor selected approved events and commitments; reconcile outcomes, retries and ledger transaction references | M | 5, 14, 48 |
| P0-FR-10 | Issue signed certificates; manage suspension, revocation and supersession; verify QR references and exact document integrity | M | 13, 16 |
| P0-FR-11 | Record append-only audit evidence for sensitive reads, writes, approvals and access/configuration changes | M | 17, 45 |
| P0-FR-12 | Persist offline survey work and attachments; synchronize resumably and idempotently; expose conflicts | M | 18 |
| P0-FR-13 | Provide public allowlisted verification; show unavailable or pending evidence without claiming success | M | 13, 22, 37 |
| P0-FR-14 | Record active restrictions, mortgage/dispute holds and supporting authority; enforce blocking checks | S | 11, 12 |
| P0-FR-15 | Provide status notifications and basic review/workload/audit summaries; keep delivery failures separate from registry outcomes | M | 21, 23 |
| P0-FR-16 | Manage complete lease, mortgage, encumbrance and discharge workflows with institutional access | L | 12 |
| P0-FR-17 | Manage dispute parties, evidence, mediation/hearing, decisions and appeals | L | 11 |
| P0-FR-18 | Support governed migration, government adapters, advanced reporting and national expansion | L | 24, 25, 34 |

The MVP must support any notice, objection, representative-consent or tenure-specific step required for its selected cases. These cannot be deferred merely because the full dispute module is later scope. Phase 1 must establish which cases the pilot is legally able to process.

## 11. Non-functional requirements

| ID | Requirement and proposed verification |
| --- | --- |
| P0-NFR-01 Correctness | Atomic official rights transitions, validated workflow transitions, duplicate/replay prevention and complete historical lineage; verify concurrency and failure scenarios |
| P0-NFR-02 Security | Least privilege, officer MFA, encryption, upload protection and continuous security review; test unauthorized actions and sensitive data leakage |
| P0-NFR-03 Privacy | Data minimization, explicit disclosure allowlist, purpose-limited access and retention controls; inspect public APIs, logs, exports and notifications |
| P0-NFR-04 Performance | Candidate benchmark: 10,000 pilot parcels and 50 concurrent users; p95 ordinary API reads within 2 seconds and bounded spatial searches within 5 seconds on an agreed reference environment, excluding bulk files and external systems |
| P0-NFR-05 Connectivity | Candidate field exercise: 72 hours offline with approved cached assignments; no silent loss after restart, interrupted upload or repeat synchronization; offline authorization duration is a separate policy |
| P0-NFR-06 Reliability | Persist durable work before acknowledgement; explicit degraded states and recoverable retries; no false verification during ledger or identity-service outages |
| P0-NFR-07 Recovery | Encrypted, restorable database, objects, keys and Fabric state with reconciliation; Phase 1 must set funded RPO/RTO and availability targets before deployment design |
| P0-NFR-08 Accessibility and usability | Target WCAG 2.2 AA for the web, accessible native controls, saved drafts and plain language; validate with keyboard, screen reader and representative users |
| P0-NFR-09 Maintainability | Typed contracts, migrations, modular domain boundaries, reproducible builds and operator/developer documentation; meaningful automated tests for critical behavior |
| P0-NFR-10 Observability | Correlated API/worker audit and operational logs, pending-anchor age, sync failures, backup status and security alerts; avoid storing sensitive payloads in telemetry |
| P0-NFR-11 Scalability | Pagination, bounded GIS queries, spatial indexes, asynchronous jobs and ordinary reads from PostgreSQL; load-test before expanding the pilot |
| P0-NFR-12 Interoperability | Versioned REST/OpenAPI, GeoJSON exchange with explicit coordinate conventions, S3-compatible storage and isolated external adapters |

Numbers above are provisional test assumptions, not approved service commitments. Workload, dataset complexity, device storage, network profiles and support hours must be measured and agreed in Phase 1. Accessibility reference: [W3C WCAG 2.2](https://www.w3.org/TR/WCAG22/).

## 12. Business rules

| ID | Preliminary rule |
| --- | --- |
| P0-BR-01 | Ownership approval/rejection, survey acceptance, transfer approval, dispute decisions and certificate revocation require an authorized human action with evidence and audit |
| P0-BR-02 | Registration must not silently duplicate an official parcel or approve a conflicting overlap; shared edges and layered rights require contextual evaluation |
| P0-BR-03 | A parcel can have multiple rights and multiple holders; percentages are constrained only within a legally applicable fractional interest set, never across all rights on a parcel |
| P0-BR-04 | A transfer closes or supersedes the affected interests and creates successors atomically; it never simply overwrites a current owner field |
| P0-BR-05 | Transfer completion rechecks active rights, restrictions, disputes, encumbrances and required consents under concurrency control; unresolved prohibitions or missing evidence block completion |
| P0-BR-06 | Historical documents, surveys, interests, certificates, decisions and ledger references are versioned; corrections record a new authorized event |
| P0-BR-07 | Database UUID, official parcel number and ledger key have distinct purposes; numbers are not reused and administrative boundary changes must not renumber registered parcels silently |
| P0-BR-08 | Only eligible, reviewed cases can be registered; no public notice, consent or objection step may be skipped when required for that case |
| P0-BR-09 | Technical document integrity, official record status and legal entitlement are distinct claims; identity verification alone establishes none of the latter |
| P0-BR-10 | Legal registration status, certificate lifecycle status and anchoring status are separately tracked; an unconfirmed anchor cannot produce a fully verified result |
| P0-BR-11 | Idempotency binds an operation identifier to a caller, operation and payload digest; a repeat with different content is a conflict rather than a success |
| P0-BR-12 | Offline changes remain submissions until the server revalidates permissions, assignment, base version, evidence and restrictions |

The applicable tenure rules, notice/objection periods, signatures, approvals, legal effective dates, fees/taxes, exception powers and disclosure rules are **LEGAL VALIDATION REQUIRED**. This document does not assert what Sierra Leonean law permits.

## 13. Major assumptions

| Assumption | Status and validation owner |
| --- | --- |
| A sponsor and legally accountable registration authority will participate | Unconfirmed; project sponsor/legal lead |
| One controlled district/community and limited approved case types will form the pilot | Planning assumption; sponsor and district operations |
| Staff can provide sample records, workflow interviews and supervised user testing | Unconfirmed; registry and survey leads |
| Supported Android devices can store encrypted work and periodically reconnect | To measure; mobile/field lead |
| Approved base maps, administrative boundaries, control points and survey standards can be obtained | Unconfirmed; GIS lead |
| At least two meaningful institutional participants can govern a pilot Fabric network | Unconfirmed; sponsor; a single-operator demo is not evidence of independent trust |
| Identity and payment evidence can initially be checked through an approved manual process | LEGAL VALIDATION REQUIRED; legal/operations lead |
| A trained team can operate identity, storage, backups, keys and Fabric | Unconfirmed; ICT operations lead |

No budget, delivery date, statutory approval, vendor contract, domain name or nationwide data authority is assumed to be confirmed.

## 14. Major constraints

The mandated React Native, PostGIS and permissioned Fabric choices shape delivery. FastAPI and Keycloak are the preferred defaults. The system must preserve privacy and history while remaining maintainable as a modular monolith.

Field conditions include variable connectivity, battery limitations, device loss, limited local storage and potentially inadequate consumer GPS accuracy. Staff capacity, training and gradual conversion of paper records constrain rollout. Survey accuracy must come from accepted methods and control, not an attractive map or a projection change.

Hosting jurisdiction, retention, cross-border transfers, records disclosure and official certificate recognition are `LEGAL VALIDATION REQUIRED`. Map and imagery licensing, native dependency compatibility, procurement, operational support and key custody must be resolved before live use. No unavailable government API becomes a hard dependency.

## 15. Risks and mitigations

Ratings are initial qualitative judgments, pending stakeholder review.

| Risk | Impact | Mitigation / required evidence | Accountable role |
| --- | --- | --- | --- |
| Invalid legal process or misleading certificate authority | Critical | Validate selected tenure workflows and certificate effect; restrict pilot case types | Sponsor/legal lead |
| Inaccurate legacy evidence becomes digitally trusted | High | Record provenance, verify originals, review migration and retain uncertainty flags | Registry lead |
| Wrong datum/CRS or poor survey accuracy | High | Validate control points, source metadata and transformation accuracy; reject unqualified surveys | GIS/survey lead |
| Insider fraud or collusion | Critical | Separation of duties, scoped permissions, independent audit and multi-party governance | Security/operations leads |
| Disclosure of citizen or community records | Critical | Minimize collection, private storage, field allowlists and disclosure testing | Privacy/security leads |
| Lost device or unsynchronized work | High | Encrypted durable queues, scoped cache, field recovery procedure and interrupted-sync tests | Mobile/operations leads |
| Duplicate transfer or concurrent overlap registration | Critical | Commit-time validation, concurrency controls, idempotency and adversarial tests | Backend/GIS leads |
| Database/ledger divergence | High | Transactional outbox, commit-status checks, reconciliation and blocked false verification | Backend/Fabric leads |
| Ledger key compromise or institution outage | Critical | Separate keys, rotation/revocation, custody procedures and recovery exercises | Fabric/security leads |
| Unsupported dependencies or native build failures | High | Recheck maintenance, pin compatible versions and run native proof-of-capability work in its authorized phase | Engineering lead |
| Inadequate operating budget or staff | High | Cost the pilot, simplify deployment and train named operators before launch | Sponsor/ICT lead |
| Exclusion of vulnerable or non-digital users | High | Assisted service, representative user research, accessible forms and documented complaints/referrals | Product/field leads |
| Open scope or premature national expansion | High | Explicit MVP acceptance gates and evidence-led district rollout | Product/sponsor |

## 16. Privacy requirements

Keep names, identifiers, contact details, residential addresses, family information, identity evidence, photographs, documents, signature material, detailed disputes and sensitive mortgage/payment data off-chain in access-controlled records or private object storage. Partition access by purpose, jurisdiction and relationship to the case.

Public verification starts from a default-deny field policy. Candidate public output is a verification outcome and approved parcel/certificate references and status dates. Owner names, detailed boundaries and dispute/restriction reasons are not automatically public. Even an opaque identifier or hash may remain linkable; approval is required for the actual disclosure policy, not assumed from hashing.

Store only necessary data on survey devices, separate users' caches, protect attachments as well as databases, and define retention after successful synchronization. Offline revocation cannot be instantaneous; short, scoped offline authorization and mandatory server reauthorization limit exposure.

Phase 1 must establish processing purposes, institutional responsibilities, lawful basis, retention, correction and access procedures, legal holds, public fields, redaction, breach handling and hosting requirements: **LEGAL VALIDATION REQUIRED**. Corrections must preserve required historical evidence without retaining unnecessary personal content forever. Immutable evidence and personal-data retention need an explicit reconciliation policy.

## 17. Security requirements

Use Keycloak OIDC with authorization-code/PKCE client flows, token validation, session revocation and refresh-token controls. Require MFA for officials and privileged users; evaluate phishing-resistant credentials and step-up authentication for sensitive approvals. Exact credential/device policy remains to be validated.

The API is the authorization boundary. Validate caller identity, role, jurisdiction, assignment, record relationship and allowed state transition server-side. Client-supplied roles or owner identifiers do not grant authority. Separate legal approvers, infrastructure operators, auditors and service identities.

Protect transport with TLS and internal service authentication; encrypt records, objects, backups and device caches according to threat and hosting models. Keep signing keys separate from data and configuration. Establish key generation, custody, rotation, revocation and recovery. Do not assume a specific signing algorithm is hardware-backed on every target device.

Use validated parameterized queries, output encoding, CSRF protection where applicable, constrained CORS, rate limits, brute-force controls and SSRF defenses. Quarantine uploads pending type/size/content validation and malware checks; prevent untrusted file execution and unauthorized object access. Log identifiers and outcomes instead of tokens, secrets or complete private payloads.

Audit access and significant changes with actor, effective authority, affected resource, reason, server time, correlation reference, and protected previous/new-state evidence. Ordinary administrators cannot edit audit records. Separate audit storage/permissions and tamper evidence must address privileged-operator threats as well as application misuse.

Security review and negative tests accompany each implementation increment; Phase 20 is a consolidation and hardening milestone, not the beginning of security work.

## 18. GIS requirements

Store versioned spatial geometries as PostGIS geometry/geography types with explicit reference-system metadata and spatial indexes. Preserve original survey observations, source CRS/datum, units, instrument/method, horizontal and vertical accuracy, timestamps, operator, control references and transformation provenance. Raw evidence and accepted cadastral boundaries have different statuses.

| Concern | Preliminary strategy |
| --- | --- |
| Authoritative storage CRS | Use the surveying authority's approved projected cadastral CRS for the pilot; if none is supplied, evaluate WGS 84 / UTM 28N or 29N according to site and distortion, with authority review before acceptance |
| Nationwide search representation | Maintain a derived, consistently transformed geographic geometry for discovery and exchange while retaining the accepted source/projected geometry and its version |
| Survey CRS | Preserve the instrument's actual datum/reference frame and units; consumer GNSS WGS 84 is an input possibility, not the compulsory authoritative survey system |
| Display and exchange | GeoJSON longitude/latitude in WGS 84 for interchange; web tile rendering commonly uses Web Mercator. Neither degree units nor Web Mercator provides authoritative cadastral area |
| Measurements | Calculate area/perimeter using an approved projected survey model and document grid-versus-ground and vertical considerations where relevant |
| Transformations | Use validated PostGIS/PROJ transformations, required grids and control-point comparisons; reject missing/ambiguous CRS rather than guessing |

Sierra Leone appears in the areas of use of both UTM zone 28N (18°W–12°W) and zone 29N (12°W–6°W). Consequently, the prior draft's universal EPSG:32629 claim is not a sufficient cadastral strategy. These definitions establish zone coverage, not approval or survey accuracy. [OSGeo Spatial Reference: EPSG:32628](https://spatialreference.org/ref/epsg/32628/), [EPSG:32629](https://spatialreference.org/ref/epsg/32629/).

Transform coordinates instead of merely changing an SRID label; PostGIS distinguishes these operations. [PostGIS ST_Transform documentation](https://postgis.net/docs/ST_Transform.html).

Validate closed rings, self-intersections, duplicates, slivers, containment, partial/full overlaps and appropriate topology. Touching parcel boundaries do not by themselves constitute overlapping land. Avoid relying solely on an overlap predicate that misses containment or equality. Cross-zone and cross-boundary comparisons need a common valid analysis CRS. Accuracy tolerances and exceptions are approved policy, not invented constants.

Keep map layers licensed, attributed and separate from legal boundary evidence. Offline maps require self-hosted data or a provider permitting offline use; the standard OpenStreetMap tile service prohibits offline prefetching. [OSMF tile usage policy](https://operations.osmfoundation.org/policies/tiles/).

**LEGAL VALIDATION REQUIRED:** official CRS, datum/control network, surveyor qualification, accepted survey accuracy, area reporting, authoritative administrative boundaries and boundary-approval rules. Phase 3 will define spatial schemas, SQL, indexes and validation fixtures after these requirements are understood.

## 19. Blockchain requirements

Hyperledger Fabric is a permissioned evidence and event layer. Proposed participants are the legally designated registry organization and a pilot district organization, subject to meaningful institutional independence and an agreed governance charter. Production node count, quorum, failure domains and operator responsibilities belong to Phases 2 and 4.

| Information | Placement and justification |
| --- | --- |
| Personal identities, contact/identity evidence, full documents, photographs, geometry detail and sensitive case narratives | Off-chain: access control, minimization, managed correction and retention |
| Official case and rights records | Off-chain operational state with versioned evidence; ordinary UI reads must not require a ledger query |
| Opaque parcel/right references, event type, record version and approved cryptographic commitments | On-chain when they add cross-organization integrity evidence without unnecessary disclosure |
| Document/certificate commitments and previous-event commitments | On-chain for integrity/history verification after privacy review; retain algorithm and canonicalization version off-chain with the evidence |
| Human approval and signature evidence | Full signed evidence off-chain; approved opaque references/commitments only on-chain |
| Transaction identifiers and commit outcomes | Ledger-assigned references mirrored off-chain for reconciliation and verification |

SHA-256 is the initial hashing candidate from the master prompt. Do not publish direct hashes of low-entropy personal values such as national IDs or names. Design ownership commitments over canonical, versioned evidence with a privacy-preserving nonce strategy and authorized proof access. Hashes, event timing and Fabric transaction certificates still create metadata/linkability risks. Use organizational service identities where appropriate and keep human identity mapping protected off-chain.

The network design must address MSPs, CAs, enrollment/revocation, peers, orderers, channel access, endorsement, chaincode authorization and lifecycle upgrades. Start from the fewest channels required by actual governance. Private Data Collections require a specific business justification; their existence does not make permanent personal-data storage acceptable. A development topology is not a production trust model.

Use a durable transactional outbox: commit the authorized operational event and pending anchor together in PostgreSQL; a worker submits the proof; record successful commit validation and reconcile ambiguous outcomes before retrying. Enforce duplicate-event prevention on-chain as well as in the application. There is no distributed atomic transaction spanning PostgreSQL and Fabric.

Keep anchoring states conceptually separate: pending, submitted, confirmed, failed/retryable and reconciliation-required. Exact enum names belong to the detailed design. Preserve the human decision during an outage without claiming ledger confirmation. Whether registration legally takes effect before anchoring is **LEGAL VALIDATION REQUIRED**. The preliminary product policy is to withhold a fully verified certificate result until required proofs and signatures are confirmed.

For FastAPI integration, propose a narrow internal Node.js/TypeScript adapter using Fabric Gateway. Fabric's current documentation directs applications to Gateway clients in Go, Node or Java; this small technical boundary avoids selecting an unverified Python SDK and does not move domain rules into microservices. [Hyperledger Fabric Gateway documentation](https://hyperledger-fabric.readthedocs.io/en/latest/gateway.html).

## 20. Offline/mobile requirements

Recommend React Native/TypeScript with **Expo development builds and prebuild**, subject to a native compatibility exercise. Expo supports custom native modules in development builds, so the prior assumption that all enterprise/GIS needs force bare React Native is too broad. Local builds can retain organizational control over build credentials; cloud builds are optional. [Expo native customization](https://docs.expo.dev/workflow/customizing/), [local builds](https://docs.expo.dev/guides/local-app-overview/).

Prefer encrypted SQLite with an explicit, domain-aware synchronization queue for the initial survey workload. Expo SQLite documents SQLCipher support in native builds. WatermelonDB/Realm may be reconsidered if measured data volume and synchronization requirements justify their additional abstractions; their encryption and lifecycle support must be independently verified. [Expo SQLite documentation](https://docs.expo.dev/versions/latest/sdk/sqlite/).

MapLibre React Native is the preliminary native map candidate: it documents an Expo configuration plugin and offline packs. Its native code requires a rebuilt application; Expo Go is insufficient for this proposed combination. Validate compatibility across the selected React Native/Expo versions, target Android devices and GIS libraries before installation. [MapLibre Expo setup](https://maplibre.org/maplibre-react-native/docs/setup/expo/), [offline manager](https://maplibre.org/maplibre-react-native/docs/modules/offline-manager/).

Required behavior:

1. Provision and authenticate online before an approved offline work period. Unlock cached work locally using a device-bound policy; do not treat an expired access token as permission to call the API.
2. Download only assigned cases and approved maps/reference data. Display cache scope, freshness, available storage and unsynchronized work.
3. Save points, polygons, notes, accuracy, photos and document references durably before reporting success. Encrypt attachments as well as database contents; keep keys in suitable OS-protected storage.
4. Give submissions stable operation identifiers and base versions. Upload attachments resumably with integrity checks; finalize only after required evidence is complete.
5. Reauthenticate and recheck server-side access, assignment, version and business rules on reconnect. Retry with backoff and idempotency; expose partial progress.
6. Preserve both versions of conflicting geometry/evidence and route review to an authorized person. Never use automatic last-write-wins for accepted boundaries or ownership. Device timestamps cannot decide precedence.
7. Offer explicit foreground synchronization and recover after interrupted work. Background execution is best effort because operating systems control scheduling. [Expo BackgroundTask documentation](https://docs.expo.dev/versions/latest/sdk/background-task/).

If the native exercise proves that external GNSS drivers, device-management integration or sustained background operation cannot be supported with maintainable Expo plugins, adopt bare React Native through a documented architecture decision. Android native work requires compatible Node/JDK/Android SDK tooling; local iOS builds require macOS/Xcode. No toolchain is installed during Phase 0.

## 21. Initial MVP scope

All eleven priorities from master section 39 remain included:

| Priority | Pilot deliverable |
| --- | --- |
| 1. Authentication and roles | Scoped citizen, surveyor, officer and administrator access; privileged MFA and public verification access |
| 2. Land-registration applications | Assisted/self-service application, evidence upload, review, correction and legally applicable notice/consent steps |
| 3. Parcel GIS management | Validated boundaries, permitted map/search views, measurements and duplicate/overlap review |
| 4. Surveyor workflow | Assignment, offline capture, synchronization, conflict review and authorized acceptance |
| 5. Ownership registration | Rights and multiple holders appropriate to selected tenure, with evidence and authorized approval |
| 6. Blockchain anchoring | Registration, rights, transfer and certificate proof anchoring with durable retries and reconciliation |
| 7. Certificate generation | Authorized digitally signed document with version and lifecycle controls |
| 8. QR verification | Opaque verification reference, status/signature/hash/anchor checks and minimal disclosure |
| 9. Ownership history | Complete authorized view of predecessor and successor interests and evidence |
| 10. Transfer workflow | Consents and current-right/restriction checks, review, atomic rights changes and certificate supersession |
| 11. Audit logs | Protected, attributable action history and audit review |

Necessary supporting scope includes private evidence storage, basic notifications, operational summaries, backups, monitoring, training and restriction/dispute holds. Minimal holds must capture scope, source/authority, effective dates, evidence and authorized release; officers must check external records when no complete digital register exists. Unknown eligibility blocks a transfer pending review.

The pilot supports only validated tenure processes. The model must accommodate people, organizations and collective interests, and avoid assuming one owner per parcel. It need not enable every tenure workflow or institution portal on day one.

## 22. Future-phase scope

After the initial capability is stable, deepen mortgage/lease and discharge operations, dispute hearings and appeals, community/institution self-service, certified extracts, reporting, government adapters, licensed imagery, controlled historical migration and additional tenure workflows. Extend notification channels when operational services and consent policies are ready.

After pilot validation, consider multi-district rollout, additional Fabric participants, higher availability, horizontal API capacity, larger GIS/tile infrastructure, expanded disaster recovery, iOS field support and government integrations. Optional OCR, anomaly detection and fraud-risk assistance remain advisory, with human accountability.

Phases 14 and 15 must still be addressed in their prescribed order before pilot preparation: deliver the MVP safety subset and explicitly record the advanced lifecycle backlog. Their later position does not permit transfers in Phase 13 to bypass restriction checks. The minimum restriction dependency must be identified in Phases 1–3 and satisfied before transfer acceptance.

## 23. Proposed development methodology

Use iterative delivery within the master prompt's ordered phases. Start each phase with its objective, prerequisites, deliverables and decision status. Decompose implementation into reviewable vertical slices and attach requirements, security considerations, meaningful tests and documentation to each slice.

Maintain a requirements traceability matrix linking master sections, discovery IDs, SRS requirements, stories, business rules, tests and release evidence. Record architectural decisions and migration impacts explicitly. Preserve approved names and distinguish proposed changes from accepted decisions.

Use automated checks for permissions, geometry behavior, state transitions, concurrency, immutable history, replay/idempotency, exact-byte certificate integrity and offline recovery. Add integration, end-to-end, mobile-device, Fabric and restore testing at the relevant implementation phases. Do not postpone all testing to Phase 21.

Use version control and reviewed changes once repository tooling is authorized. Introduce CI with the first implementation, then expand deployment automation in Phase 22. Keep local/development/test/staging/production configuration isolated; use synthetic data for routine development and never commit secrets.

Every phase produces an evidence-based review and a handoff. Documentation phases produce reviewed specifications rather than artificial code or tests. In this session, work stops after Phase 0; outstanding institutional questions do not prevent completion of the discovery document.

## 24. Recommended monorepo/repository strategy

Recommend one monorepo for coordinated API, web, mobile, GIS and ledger-contract changes. Python and TypeScript keep their native dependency/lockfile tooling. Shared client contracts should derive from OpenAPI; shared TypeScript validation supports UX but does not replace backend validation. Share design tokens where useful rather than assuming DOM components can run on mobile.

Use the existing project root; avoid creating a second nested `sl-land-registry` root. The following is a **proposed future layout**, not a scaffold created in Phase 0:

```text
Master_prompt.md
AGENTS.md
README.md
apps/
  web/                         Next.js portals
  mobile/                      React Native surveyor/citizen interfaces
  api/                         FastAPI domains, adapters, workers and migrations
blockchain/
  network/                     environment-specific network definitions
  chaincode/                   narrowly scoped contracts and tests
  gateway/                     internal supported Fabric Gateway adapter
  scripts/                     network lifecycle operations
packages/
  api-client/                  generated TypeScript API contract/client
  validation/                  shared client-side input conventions
  design-tokens/               cross-platform design values
  ui-web/                      web-specific reusable components if needed
infrastructure/
  docker/
  kubernetes/
  ingress/
  observability/
docs/
  phase-0/                     current discovery documentation
  phase-1/                     future SRS and requirements artifacts
  adr/                         future formal architecture decisions
  guides/                      evolving user/developer/operator guidance
tests/
  end-to-end/                  cross-application scenarios
  fixtures/                    synthetic survey/rights/document evidence
scripts/                       developer and verification utilities
.github/workflows/             future CI/CD
```

Keep unit/domain tests near their owning application. Track migrations with the API and network secrets outside version control. Separate repositories only when independent ownership, access restrictions or release cadence justify the added coordination. Framework versions, workspace manager and build orchestration remain to be pinned at implementation time.

## 25. Initial high-level architecture

The web and mobile clients communicate through secured REST APIs. Keycloak authenticates identities; FastAPI applies domain authorization and workflows. Its internal modules cover identity/access integration, applications/workflow, parcels/GIS, surveys/sync, parties/rights, transfers/restrictions, documents, certificates/verification, audit, notifications and administration.

Within each domain, separate transport, application use cases, domain policy and infrastructure/repositories where this improves clarity. Domain logic does not depend directly on UI, storage vendors or ledger SDKs. Background workers use the same application/domain codebase; they are runtime processes of the modular monolith, not an independently owned microservice estate.

PostgreSQL/PostGIS stores operational state, versioned geometry, metadata, history and a transactional outbox. Private S3-compatible storage holds evidence and certificates. A narrow Fabric Gateway adapter anchors approved commitments; normal reads remain in PostgreSQL. Internal delivery can begin with a database-backed outbox worker; a separate message broker is justified only by measured needs.

Conceptual data groups, retained from master section 6:

| Boundary | Principal concepts and relationships |
| --- | --- |
| Identity and parties | User is an account; Person, Organization and Institution represent parties; Role/Permission grants are scoped rather than equivalent to ownership |
| Geography and parcels | District, Chiefdom, Community and Address locate Parcel; ParcelBoundary and Survey versions describe evidence and accepted geometry; LandUseType is reference data |
| Survey and evidence | Survey has SurveyPoints and SurveyDocuments; Document has versions, DocumentHashes and access policy; DigitalSignature binds evidence to an authorized signer |
| Applications and review | LandRegistrationApplication coordinates WorkflowTasks, Approvals, PublicNotices and Objections under versioned workflow policy |
| Rights and transactions | Parcel relates to LandRights and OwnershipInterests; holders can be persons or organizations/collective parties; LandTenureType governs representation; OwnershipHistory preserves succession; Transfer, Sale and Lease record distinct events/rights |
| Restrictions and disputes | Mortgage, Encumbrance, Restriction and Caveat constrain eligible actions; Dispute has DisputeParties, DisputeEvidence and DisputeDecisions |
| Proofs and operations | Certificate refers to an issued version of rights evidence; VerificationRecord records an appropriately minimized verification event; BlockchainTransaction/Event and AuditLog link evidence; Notification and optional Payment support operations |

Precise cardinalities, percentage constraints, temporal validity and SQL indexes await Phase 3 after Phase 1 business validation. Never model all ownership as a single parcel-to-user foreign key.

For identifiers, provisionally use a full immutable internal UUID and a collision-resistant opaque ledger key; never truncate a UUID for national uniqueness. Reserve a separate human-readable official parcel number. Evaluate a national sequence/check-digit scheme against district-coded numbering and existing registry references. District codes can become obsolete, so jurisdiction should remain separate metadata. Official numbering and split/merge lineage are Phase 1 discovery items; no format is approved here.

## 26. Mermaid system-context diagram

```mermaid
flowchart LR
    public[Public user] -->|Permitted verification| platform[SL-DLRBVP]
    citizen[Citizen and landholder] -->|Applications and requests| platform
    surveyor[Surveyor and field officer] -->|Offline capture and later sync| platform
    officers[Registry officers and district administrators] -->|Review and authorized decisions| platform
    national[National administration and audit] -->|Configuration and oversight| platform
    community[Customary and community representatives] -->|Scoped evidence and consent| platform
    institutions[Authorized institutions] -.->|Future institutional workflows| platform
    platform <-->|OIDC identity| iam[Keycloak]
    platform <-->|Proofs and commit receipts| fabric[Permissioned Fabric organizations]
    platform -->|Approved basemap requests| maps[Licensed or self-hosted map service]
    platform -.->|Future governed adapters| external[Identity, court, payment and messaging systems]
    authority[Legally competent authorities] -->|Validated rules and official decisions| platform
```

The context view shows relationships, not hosting ownership. Private records remain inside the platform's controlled data boundary. External integrations shown with dashed arrows are not presumed available. Customary participation can be assisted rather than requiring a dedicated portal for the pilot.

## 27. High-level data-flow diagram

```mermaid
flowchart TD
    field[Field surveyor] -->|Points, photos and notes| local[(Encrypted device database and files)]
    local -->|Reauthenticated resumable sync| intake[Validate access, evidence and base version]
    applicant[Citizen or assisted entry] -->|Application and evidence| intake
    iam[Keycloak] -->|Identity context| intake
    intake -->|Quarantine and scan files| objects[(Private versioned object storage)]
    intake -->|Drafts and accepted submissions| db[(PostgreSQL and PostGIS)]
    db -->|Case and GIS checks| review[Authorized human review]
    review -->|Approved command with version checks| commit[Atomic record, history, audit and outbox commit]
    commit --> db
    db -->|Pending outbox items| worker[Anchoring worker and Gateway adapter]
    worker -->|Approved references and commitments| ledger[(Hyperledger Fabric)]
    ledger -->|Validated commit result| reconcile[Receipt reconciliation]
    reconcile --> db
    db -->|Eligible approved record| certificate[Generate, sign and finalize certificate]
    certificate -->|Final immutable bytes| objects
    certificate -->|Hash and anchoring request| db
    verifier[Public QR verifier] -->|Opaque reference| verify[Allowlisted verification service]
    db -->|Lifecycle, current record and confirmed proofs| verify
    objects -->|Authorized integrity check when needed| verify
    ledger -->|Proof reconciliation when needed| verify
    verify -->|Minimal status with freshness or uncertainty| verifier
```

Uploads are not trusted evidence until validation and linkage complete. A document manifest links the correct object version to its record and hash. Database and object storage writes require recoverable finalization; neither is assumed atomic with the other.

Finalize signed certificate bytes before hashing and anchoring them. Its QR code contains a stable opaque reference, avoiding a circular requirement to embed the final file hash or transaction receipt into bytes that are themselves being hashed. Attach or associate proof receipts separately. Publication/fully verified status requires all required record, signature and anchor checks; pending/unavailable is distinct from forged/invalid.

Scanning a valid QR code alone cannot prove that every printed statement around that code is authentic. Verification should display the approved certificate reference/status and offer authorized comparison with the issued document; exact-file integrity checks require the actual document bytes or a validated signature. Do not overstate what a copied QR code proves.

## 28. Preliminary technology decision record

Mandatory choices below come from the master specification. Recommendations are not evidence that software is installed, compatible or institutionally approved. Recheck maintenance, security notices, licenses and compatibility at implementation, then pin versions and lock dependencies.

| ID | Decision | Status / rationale / next validation |
| --- | --- | --- |
| P0-TDR-01 | Modular monolith and monorepo | Preferred baseline; lower operational cost with explicit domain boundaries |
| P0-TDR-02 | Next.js, React and TypeScript web | Required/preferred stack retained; select accessible UI components after requirements and prototypes |
| P0-TDR-03 | React Native and TypeScript; Expo development builds/prebuild | React Native mandatory; Expo recommendation supported by native customization options, subject to GIS/device exercise in section 20 |
| P0-TDR-04 | FastAPI with Pydantic and REST/OpenAPI | Preferred backend; no demonstrated reason to replace it with NestJS |
| P0-TDR-05 | PostgreSQL/PostGIS with migrations | PostGIS mandatory; native spatial types and indexes; Alembic migration planning in later phases |
| P0-TDR-06 | Authority-validated CRS and preserved source observations | Replaces the draft's unverified universal zone assumption; see section 18 |
| P0-TDR-07 | Permissioned Fabric and supported Gateway adapter | Required ledger; Node.js/TypeScript adapter provisionally preferred for SDK compatibility; details in section 19 |
| P0-TDR-08 | Keycloak OIDC, scoped authorization and officer MFA | Preferred identity provider; distinguish IAM identity from legal authority and registry rights |
| P0-TDR-09 | Private S3-compatible object storage; vendor pending | Required architecture retained; support, residency, encryption, versioning and recovery determine vendor selection |
| P0-TDR-10 | Encrypted SQLite and explicit survey sync queue | Recommended for bounded offline scope; SQLCipher/native build and device key behavior must be demonstrated |
| P0-TDR-11 | Leaflet candidate for web; MapLibre React Native candidate for mobile | Web tool follows master preference; mobile offline/native capabilities require compatible versions and licensed tiles |
| P0-TDR-12 | Transactional outbox plus background worker | Avoid lost events and premature queue infrastructure; introduce broker only with a stated need |
| P0-TDR-13 | Docker/Compose locally; GitHub Actions; ingress/TLS; Kubernetes production target | Retain requested direction; cost and operational readiness gate topology and rollout, not nationwide HA from day one |
| P0-TDR-14 | OpenTelemetry instrumentation, Prometheus metrics, Grafana dashboards and centralized logs | Provisional observability direction from master options; select supported versions and log backend during operations design |

Storage support requires a fresh decision: the community `minio/minio` repository is archived and explicitly states it is no longer maintained. Preserve S3 compatibility; evaluate a supported offering/provider before adopting it for production. This is not a change to the master prompt's storage architecture, which permits S3-compatible alternatives. [MinIO upstream repository](https://github.com/minio/minio).

No dependency versions from the earlier drafts are adopted as current pins. The changes proposed here affect future design documents and package selections; no application or data migration is required in this workspace because implementation has not begun. Formal ADRs belong to Phase 2.

## 29. Development milestone roadmap

Follow the original phase sequence; milestones are dependency gates rather than invented dates.

| Phase | Deliverable / exit evidence |
| --- | --- |
| 0 — Project Discovery | This foundation, discovery register, MVP boundary and Phase 1 handoff; no implementation |
| 1 — Business and System Requirements | Reconciled SRS, roles/stories/acceptance, rules, workflows, boundaries and validated discovery decisions |
| 2 — Architecture | Context/container/component/deployment, security, blockchain, GIS and offline architecture with formal ADRs |
| 3 — Database and GIS Design | ERD, schema, temporal/uniqueness constraints, spatial models/indexes, migrations and seed design |
| 4 — Hyperledger Fabric Network | Governed organizations, MSP/CA/channel/endorsement design, chaincode architecture and development network |
| 5 — Backend Foundation | Configured FastAPI, database/migrations, authentication/authorization integration points, logging, errors, health and OpenAPI |
| 6 — Identity and Access | Keycloak provisioning, roles/scopes, sessions, login and MFA with authorization tests |
| 7 — Parcel and GIS Module | Validated geometry, map/search APIs, area/perimeter and duplicate/overlap controls |
| 8 — Land Registration | Configured registration workflow, evidence/review/approval and preserved rights history |
| 9 — Surveyor Mobile Application | Assigned field work, encrypted offline capture and tested synchronization |
| 10 — Citizen Mobile Application | Role-based applications, status, properties and certificate/verification interfaces as backend capabilities become available |
| 11 — Government Web Portal | Review queues, mapping, authorized registration, administration and audit interfaces |
| 12 — Blockchain Integration | Durable parcel/rights/document/certificate proof integration, verification and reconciliation |
| 13 — Ownership Transfers | Complete pilot transfer workflow with restriction safety dependency and concurrency protection |
| 14 — Encumbrance and Mortgage Module | Pilot restriction/encumbrance lifecycle and source verification; advanced institution workflows explicitly bounded |
| 15 — Dispute Management | Pilot dispute intake/holds/referral and authorized outcome recording; advanced proceedings explicitly bounded |
| 16 — Certificate and QR Verification | Final signed PDFs, commitments, QR verification, revocation and supersession |
| 17 — Public Portal | Approved disclosure/search boundaries and public verification UX |
| 18 — Notifications | Reliable in-app delivery and provider adapters; activate push/email/SMS according to pilot requirements and services |
| 19 — Reporting | Pilot workload, processing and audit reports; privacy-reviewed aggregates |
| 20 — Security Hardening | Consolidated threat, API, identity, mobile, database, file and blockchain review; remediation evidence |
| 21 — Testing | Full automated/manual, fraud, load, offline, recovery and backup-restore acceptance evidence |
| 22 — DevOps | Reproducible builds/deployments, secrets, TLS, monitoring, logging, backup and operational runbooks |
| 23 — Pilot Deployment | Authorized controlled release, training, supervised capture/migration, support, baseline metrics and evaluation |
| 24 — National Scalability | Scale only after pilot evidence: governance, capacity, additional organizations/districts, HA/DR and integrations |

Interfaces can be specified early and validated with synthetic fixtures, but final cross-module behavior is accepted only when its dependencies exist. Do not label a placeholder citizen certificate screen or an unanchored database record as a finished certificate feature. Security, tests and CI run throughout implementation even though their consolidation phases are later.

## 30. Definition of success for the MVP

The MVP succeeds when a controlled pilot demonstrates the full approved registration-to-verification and transfer lifecycle with reliable field work, acceptable operational cost and legally validated procedures.

| Gate | Required evidence |
| --- | --- |
| Governance and legal readiness | Named accountable sponsor/operators; validated pilot tenure, evidence, notice/consent, survey, disclosure and certificate rules; no unresolved blocking legal decision |
| Registration | Representative eligible cases progress from application through accepted survey, human approval, registration, confirmed anchor and certificate issuance |
| Ownership and transfer integrity | Multi-holder scenarios preserve history; concurrent/replayed transfers cannot double-complete; active prohibitions and missing consent prevent completion |
| GIS quality | Known invalid, duplicate, contained, intersecting and touching-boundary examples produce expected outcomes; measurements and transformations pass authority-approved control checks |
| Certificate verification | Issued, altered, revoked, superseded and suspended samples behave correctly; pending anchors and outages never appear fully verified; copied QR limitations are handled |
| Privacy and security | Public access cannot retrieve private records; role/jurisdiction/assignment tests pass; privileged MFA works; no unresolved critical/high exploitable finding in pilot scope |
| Offline resilience | Approved field exercise completes through disconnect, restart, partial upload, permission change and conflicting versions without silent loss or duplicate accepted submissions |
| Blockchain resilience | Retry and ambiguous-commit exercises produce one logical accepted event, traceable receipts and reconciled operational state |
| Operations and recovery | Trained operators demonstrate alerts, key procedures and restoration of consistent database/object/ledger evidence against agreed RPO/RTO |
| Usability and performance | Representative citizens and officials complete agreed tasks; accessibility review and agreed workload/device/network benchmarks pass |
| Pilot outcomes | Measure completion rate, median processing time, correction/overlap rates, sync success, support burden and cost against Phase 1 baseline; sponsor reviews expansion evidence |

Candidate quantitative performance/offline targets are in section 11. Phase 1 must set approved values, denominators, test profiles and observation windows. A working UI, a Fabric transaction, or a successful demo alone does not meet these gates.

## Phase 0 delivery record

| Session item | Result |
| --- | --- |
| Current phase and objective | Phase 0; establish a consistent, reviewable project foundation |
| Dependencies | Master specification, existing draft inspection and primary technical documentation; institutional discovery remains open |
| Architecture decisions | Preliminary records in section 28; no final infrastructure topology or data schema |
| Files created | Root `AGENTS.md`, root `README.md`, this foundation and `docs/phase-0/discovery-register.md` |
| Implementation | Documentation only; no application scaffold or executable production code |
| Database/API changes | None |
| Security review | Discovery-level requirements, threat/risk identification and privacy boundaries; no claim of an implementation audit |
| Verification | Passed: all 30 numbered topics, all 25 phases, two Mermaid blocks, balanced Markdown fences and existing local-link targets. SHA-256 comparison confirmed the master prompt and all seven prior draft/configuration files are unchanged. File inventory contains only documentation/configuration, with four new Markdown files. Mermaid syntax was reviewed, but diagrams were not rendered by an automated renderer |
| Running the feature | Not applicable; review Markdown with Mermaid support; no dependencies installed |
| Expected result | All 30 discovery deliverables are available, assumptions/conflicts are explicit and the next phase is defined |
| Integration with earlier work | Master prompt and prior `.kiro` drafts retained; discrepancies recorded separately |
| Next step | Phase 1 requirements work, only when subsequently authorized |

## Exact Phase 1 deliverables

Phase 1 must produce the following requirements artifacts, reconciling the existing `.kiro` drafts rather than assuming their approval. These are a handoff, not files created or Phase 1 work performed in this session.

| Proposed artifact | Required contents / completion condition |
| --- | --- |
| `docs/phase-1/software-requirements-specification.md` | Versioned SRS: purpose, scope, terminology, functional/non-functional requirements, interfaces, data classifications and MVP/future priorities |
| `docs/phase-1/roles-and-permissions.md` | All eight user categories; resource/action matrix; district/assignment/party scope; service/audit identities; MFA and separation-of-duties requirements |
| `docs/phase-1/user-stories-and-acceptance.md` | Prioritized role-based stories and measurable positive, negative and failure-path acceptance criteria, including assisted service |
| `docs/phase-1/business-rules-and-legal-validation.md` | Validated tenure, representation, consent, notice, objection, approval, restriction, numbering, signature, effective-date, retention and disclosure rules with evidence/owners; unresolved items marked LEGAL VALIDATION REQUIRED |
| `docs/phase-1/workflows.md` | Registration, survey review/offline sync, transfer, certificate lifecycle, holds and referral; states, actors, guards, exceptions, concurrency, audit and anchoring outcomes |
| `docs/phase-1/system-boundaries-and-interfaces.md` | In-scope responsibility, human/legal authority, external adapters, trust boundaries, public fields, ownership of data and unavailable-system fallbacks |
| `docs/phase-1/non-functional-acceptance.md` | Approved workload/device/network assumptions, performance/accessibility targets, offline policy, availability, RPO/RTO, support model and verification methods |
| `docs/phase-1/traceability-and-release-gates.md` | Master-to-discovery-to-SRS/story/rule/test mapping; all eleven MVP priorities; backlog; closure criteria and pilot acceptance evidence |
| `docs/phase-1/discovery-decisions.md` | Stakeholder interviews, selected pilot/tenure, governance/hosting/budget decisions, assumption validation and disposition of every prior-draft conflict |

Phase 1 is complete when these artifacts agree on requirements and expose unresolved decisions with owners, evidence and deadlines. It does not authorize skipping Phase 2 architecture or starting production implementation from the earlier draft task list.
