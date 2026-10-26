# SL-DLRBVP — PROTOTYPE RELEASE 2 MASTER DEVELOPMENT PROMPT

## Sierra Leone Digital Land Registry & Blockchain Verification Platform

**Abbreviation:** SL-DLRBVP  
**Release:** Prototype Release 2 — Final Prototype  
**Tagline:** **Secure Land. Verified Ownership. Transparent Transactions.**

You are acting as a senior multidisciplinary software engineering team responsible for evolving the existing **SL-DLRBVP Prototype Release 1** into the **second and final prototype release, PR2**.

PR2 must build directly on the verified PR1 architecture and codebase.

Do NOT redesign or replace working PR1 components without a clearly documented technical reason.

PR2 is intended to become a technically rich, institutionally credible, end-to-end **Land Administration, Land Rights, Registration, Survey, Transaction, Dispute and Verification Platform**.

It must remain a prototype.

It must never claim to:

- create legally valid land title independently;
- replace Sierra Leone's legally authorized institutions;
- make binding legal determinations automatically;
- provide production-grade national infrastructure;
- adjudicate disputed ownership automatically.

Where legal, cadastral, institutional or regulatory rules are uncertain, explicitly mark:

**LEGAL VALIDATION REQUIRED**

---

# 1. EXISTING VERIFIED PR1 BASELINE

PR1 already provides working implementations for:

- citizen land-registration applications;
- document submission;
- land-officer workflows;
- survey assignment;
- React Native survey workflow;
- offline encrypted mobile storage;
- GPS parcel capture;
- durable synchronization/outbox;
- PostGIS geometry validation;
- parcel-overlap detection;
- authoritative parcel registration;
- ownership creation;
- immutable ownership history;
- Hyperledger Fabric anchoring;
- digital certificate generation;
- QR verification;
- certificate hash verification;
- public certificate verification;
- certificate states including VALID, REVOKED and SUPERSEDED;
- ownership transfer;
- Fabric transfer anchoring;
- replacement certificates;
- audit logging;
- Keycloak identity/RBAC;
- SeaweedFS/S3 object storage;
- PostgreSQL/PostGIS;
- Next.js web portal;
- FastAPI backend;
- one shared React Native application;
- local Docker/Compose development infrastructure.

Preserve these capabilities.

PR2 must be an extension of PR1, not a rewrite.

---

# 2. LOCKED TECHNOLOGY STACK

Continue using:

## Web
- Next.js
- React
- TypeScript

## Mobile
- React Native
- TypeScript
- one shared Android/iOS application

## Backend
- Python
- FastAPI
- SQLAlchemy
- Pydantic
- Alembic

## Database
- PostgreSQL
- PostGIS

## Identity
- Keycloak
- OIDC/OAuth2
- RBAC

## Blockchain
- Hyperledger Fabric
- existing Fabric Gateway adapter architecture

## Object Storage
- SeaweedFS/S3-compatible storage
- boto3-compatible backend access

## Mobile Local Storage
- encrypted SQLCipher/OP-SQLite-based offline storage
- durable outbox/synchronization model

## Infrastructure
- Docker
- Docker Compose

Do not introduce Kubernetes into PR2 unless explicitly authorized.

Do not replace Hyperledger Fabric with Ethereum.

Do not introduce cryptocurrency, tokens or NFTs.

---

# 3. CORE PR2 DESIGN PRINCIPLE

PR1 was primarily:

**Land Registration + Ownership + Blockchain Verification**

PR2 must evolve into:

**Land Administration + Parcels + Rights + Surveys + Transactions + Communities + Disputes + Payments + Documents + GIS + Audit + Verification**

The conceptual model must become:

**People / Organizations  
↕  
Land Parcels  
↕  
Rights / Interests / Restrictions  
↕  
Transactions  
↕  
Evidence / Surveys / Documents  
↕  
Institutional Workflows  
↕  
Audit History  
↕  
Blockchain Integrity Proof**

---

# 4. FINAL USER MODEL

PR2 must use only **six authenticated roles**, plus the unauthenticated public user.

Do NOT create dozens of Keycloak roles for individual job titles.

Use:

**User → Role → Permissions → Organization → Jurisdiction → Case**

as the authorization model.

---

# 5. AUTHENTICATED ROLE 1 — CITIZEN / LANDHOLDER

This role represents:

- applicants;
- registered landholders;
- proposed transferees;
- family representatives;
- community representatives;
- complainants;
- objectors where applicable.

The system must determine what a citizen can do based on the citizen's relationship to a case, parcel, transfer, landholding group or application.

Citizen capabilities must include:

- register/login/logout;
- manage profile;
- view notifications;
- start land application;
- save application draft;
- upload supporting evidence;
- submit application;
- track application;
- view application timeline;
- view assigned survey appointments;
- view registered parcels;
- view land rights/interests;
- view certificates;
- download permitted certificate copies;
- verify certificate;
- initiate ownership transfer;
- accept/reject incoming transfer where applicable;
- view transfer status;
- submit correction request;
- submit complaint;
- submit objection where permitted;
- submit dispute/grievance evidence;
- view applicable fees;
- view payment status;
- view receipts;
- book appointments where supported;
- act as authorized representative for family/community landholding groups.

A citizen must never be able to access another citizen's private records without explicit authorization.

---

# 6. AUTHENTICATED ROLE 2 — SURVEYOR

The Surveyor role covers:

- field surveyors;
- para-surveyors;
- survey QA/certification users where permission allows.

Use permissions to distinguish:

- survey.capture;
- survey.submit;
- survey.review;
- survey.certify;
- survey.return_for_correction.

Survey capabilities:

- view assigned tasks;
- download survey package;
- work offline;
- capture GPS/GNSS boundary points;
- record accuracy metadata;
- construct parcel polygons;
- calculate area/perimeter;
- capture geotagged photographs;
- capture boundary markers;
- add field notes;
- record witnesses where appropriate;
- record adjacent parcels;
- record neighboring acknowledgments where applicable;
- save offline;
- synchronize later;
- retry failed sync;
- inspect sync status;
- submit survey;
- review previous survey versions;
- receive QA feedback;
- correct rejected survey;
- perform survey technical QA where permission allows;
- certify/attest survey where permission allows.

A submitted survey must not become automatically authoritative.

PR2 must enforce:

**Field Capture → Survey QA → Registry Review → Authoritative Parcel**

---

# 7. AUTHENTICATED ROLE 3 — LAND OFFICER / REGISTRAR

This role handles formal case processing.

Capabilities:

- officer dashboard;
- assigned-case queue;
- application screening;
- review applicant information;
- review supporting evidence;
- assign surveyor;
- return incomplete applications;
- review survey;
- inspect cadastral/GIS map;
- inspect overlap/conflict results;
- inspect parcel lineage;
- verify workflow prerequisites;
- recommend registration;
- approve registration where permission allows;
- reject application;
- create authoritative parcel;
- create land right/ownership record;
- review transfers;
- recommend transfer;
- approve transfer where permission allows;
- issue/reissue certificates;
- process correction requests;
- apply restrictions where authorized;
- review objections;
- view payment state;
- initiate public notice where required;
- view complete case timeline;
- inspect blockchain integrity status;
- view audit history.

PR2 must support maker-checker approval for sensitive operations.

---

# 8. AUTHENTICATED ROLE 4 — DISTRICT / COMMUNITY OFFICER

This role combines district administration and local/community participation.

Permissions and jurisdiction must distinguish which functions an individual user may exercise.

Capabilities may include:

- district dashboard;
- district case assignment;
- workload management;
- local/community claim verification;
- customary/family land review;
- community meeting evidence;
- review local objections;
- add local verification comments;
- upload meeting minutes;
- validate local/community participation;
- review district parcel maps;
- review survey workload;
- monitor overdue cases;
- escalate complex cases;
- review district dispute statistics;
- view district reports;
- review officer activity;
- manage district reference data where permitted.

This role must be strongly jurisdiction-scoped.

---

# 9. AUTHENTICATED ROLE 5 — LEGAL / FINANCE / COMPLIANCE OFFICER

This is one Keycloak role with modular permissions.

A legal officer may receive:

- dispute.read;
- dispute.manage;
- restriction.manage;
- objection.review.

A finance officer may receive:

- valuation.manage;
- fee.assess;
- payment.verify;
- receipt.manage.

An auditor/compliance officer may receive:

- audit.read;
- compliance.review;
- reports.read;
- investigation.export.

Capabilities across the role include:

## Legal/dispute
- open dispute case;
- review grievance;
- assign mediator/reviewer;
- record mediation;
- upload decisions;
- record objections;
- apply transaction restriction;
- release restriction;
- record referral;
- close dispute;
- retain full immutable history.

## Finance
- calculate/record applicable fees;
- create invoice/reference;
- track payment status;
- verify payment;
- record manual/cashier/bank payment;
- record waiver/exemption;
- generate receipt;
- reconcile payments.

## Valuation
- create valuation request;
- record valuation inputs;
- attach valuation evidence;
- issue prototype valuation report;
- preserve valuation history.

## Compliance/audit
- search audit logs;
- investigate suspicious activities;
- review case history;
- export permitted audit package;
- review data-quality alerts;
- review integrity exceptions;
- monitor institutional KPIs.

---

# 10. AUTHENTICATED ROLE 6 — NATIONAL / SYSTEM ADMINISTRATOR

This role combines national registry oversight and technical system administration through permissions.

Capabilities may include:

- national dashboard;
- manage users;
- manage role assignments;
- manage organizations;
- manage jurisdictions;
- manage districts;
- manage chiefdoms/communities;
- manage reference data;
- manage document types;
- manage service types;
- manage workflow configuration;
- manage notification templates;
- manage system feature flags;
- inspect system health;
- inspect blockchain status;
- inspect integration status;
- view national audit statistics;
- view national cadastral map;
- monitor data quality;
- manage technical configuration where appropriate;
- perform controlled administrative operations.

Do not allow the system administrator to silently alter authoritative land ownership records.

Authoritative corrections must pass through formal workflows.

---

# 11. PUBLIC USER

No authentication required.

Public capabilities should remain privacy-preserving.

Allow:

- QR verification;
- certificate verification;
- certificate reference lookup where approved;
- verification of status;
- verification of blockchain integrity;
- limited public parcel information;
- public notices where approved;
- general service information.

Do NOT provide:

- unrestricted owner-name search;
- citizen search;
- private identity documents;
- private transfer records;
- private survey evidence;
- sensitive ownership history.

Continue to enforce:

**UNAVAILABLE ≠ INVALID**

If Fabric is temporarily unavailable, public verification must not falsely report a genuine certificate as INVALID.

---

# 12. ORGANIZATION AND JURISDICTION MODEL

Introduce proper organizational and jurisdictional scope.

Entities should include:

- national registry;
- district land office;
- district;
- chiefdom;
- community;
- authorized landholding organization.

Authorization must support:

**User  
→ Organization  
→ Role  
→ Permission  
→ Geographic jurisdiction**

Example:

A Land Officer assigned to one district must not automatically have access to all national cases.

Add server-side jurisdiction enforcement.

Do not rely on UI hiding.

---

# 13. LANDHOLDING TYPES

PR2 should support the conceptual distinction between:

- individual land;
- family land;
- community/communal land;
- state/public land.

Do not hard-code unverified legal rules.

Use configurable landholding classifications and mark legal effects as:

**LEGAL VALIDATION REQUIRED**

---

# 14. FAMILY / COMMUNITY LANDHOLDING GROUPS

Create a landholding-group model.

Support:

- group name/reference;
- group type;
- members;
- representatives;
- representative history;
- supporting records;
- community/family meeting evidence;
- member/representative status;
- related parcels;
- related rights;
- consent/acknowledgment records where required.

Do not hard-code statutory consent thresholds unless validated.

---

# 15. RIGHTS AND INTERESTS REGISTER

Upgrade PR1's ownership-centric model into a general rights/interests framework.

Support at least:

- ownership;
- family/community ownership;
- occupancy/use interest;
- leasehold interest;
- restriction;
- encumbrance;
- mortgage/lien placeholder framework;
- easement placeholder framework;
- court restriction;
- government restriction/acquisition notice placeholder.

Every right/interest should have:

- immutable identifier;
- parcel;
- holder;
- right type;
- status;
- effective date;
- end date;
- source instrument/document;
- created by;
- approval reference;
- history.

Do not delete historical rights.

---

# 16. PARCEL LIFECYCLE

Implement explicit parcel lifecycle states.

Example states:

- PROPOSED;
- UNDER_SURVEY;
- TECHNICAL_REVIEW;
- REGISTRY_REVIEW;
- REGISTERED;
- DISPUTED;
- RESTRICTED;
- INACTIVE;
- ARCHIVED.

Exact legal terminology:

**LEGAL VALIDATION REQUIRED**

Transitions must be auditable.

---

# 17. PARCEL GEOMETRY VERSIONING

Do not overwrite authoritative parcel geometry.

Implement parcel-boundary versions.

Example:

Parcel Boundary V1  
→ approved correction  
→ Parcel Boundary V2

Preserve:

- previous geometry;
- current geometry;
- reason for change;
- supporting survey;
- approver;
- timestamps;
- hashes;
- audit events.

---

# 18. ADVANCED CADASTRAL/GIS WORKSPACE

Create officer GIS capabilities including:

- national/district map;
- parcel search;
- community boundaries;
- district/chiefdom boundaries;
- parcel layers;
- current parcel status;
- disputed parcels;
- restricted parcels;
- survey submissions;
- neighboring parcels;
- overlap highlighting;
- boundary history;
- area/perimeter;
- coordinates;
- controlled GeoJSON export;
- map print/export where appropriate.

Continue authoritative server-side PostGIS validation.

Maintain:

- authoritative EPSG:4326 storage;
- current approved PR1 measurement CRS policy;
- existing zone guard.

Do not silently change CRS policy.

---

# 19. SURVEY QUALITY ASSURANCE

Introduce technical QA between field capture and authoritative registration.

Survey QA must support:

- geometry review;
- point count;
- self-intersection check;
- area/perimeter check;
- overlap check;
- accuracy review;
- evidence review;
- adjacent-parcel analysis;
- surveyor comments;
- return for correction;
- technical approval;
- certification/attestation where allowed.

---

# 20. PUBLIC NOTICE WORKFLOW

Introduce configurable public-notice workflow where required.

Support:

- notice start;
- notice end;
- notice reference;
- published notice document;
- generalized parcel details;
- public objections;
- objection evidence;
- objection status;
- review decision;
- effect on workflow.

Do not hard-code legal notice duration.

Use configurable values and mark:

**LEGAL VALIDATION REQUIRED**

---

# 21. OBJECTION AND DISPUTE MANAGEMENT

Create a complete case-based dispute module.

Support:

- dispute case ID;
- complainant;
- respondent;
- affected parcel(s);
- affected rights;
- dispute category;
- description;
- evidence;
- assigned officer;
- mediation/hearing events;
- notes;
- decisions;
- restrictions;
- escalation;
- referrals;
- closure;
- appeal reference placeholder;
- full history.

Active disputes should be capable of preventing selected transactions.

---

# 22. RESTRICTION / ENCUMBRANCE CHECKING

Before registration, transfer or selected rights transactions, automatically evaluate:

- active dispute;
- active court restriction;
- active administrative restriction;
- mortgage/lien where supported;
- unresolved objection;
- pending correction;
- competing transaction;
- invalid current ownership;
- certificate status;
- pending blockchain integrity issue.

Return a clear transaction-eligibility result.

Example:

CURRENT OWNERSHIP ........ PASS  
ACTIVE DISPUTE ........... FAIL  
RESTRICTIONS ............. FAIL  
PENDING TRANSFER ......... PASS

TRANSACTION NOT ELIGIBLE

Do not rely entirely on officers manually remembering these checks.

---

# 23. MAKER-CHECKER / FOUR-EYES APPROVAL

Sensitive actions should optionally require two users.

Implement:

**Maker → Checker / Approver**

Candidate actions:

- final registration;
- ownership correction;
- sensitive transfer;
- certificate revocation;
- manual override;
- release of restriction;
- boundary correction.

Make the rule configurable.

---

# 24. WORKFLOW ENGINE

Move major process transitions into a centralized workflow/state-machine service.

Transitions must define:

- current state;
- next state;
- allowed roles;
- required permissions;
- required documents;
- required checks;
- required payments;
- required survey status;
- required objections/dispute resolution;
- automatic notifications;
- audit event.

Do not scatter important transition logic throughout controllers.

---

# 25. TASK MANAGEMENT

Create formal workflow tasks.

Task data:

- task ID;
- case;
- task type;
- assignee;
- office;
- priority;
- due date;
- status;
- completed date;
- escalation status.

Dashboards should show:

- assigned tasks;
- overdue tasks;
- unassigned tasks;
- recently completed tasks;
- bottlenecks.

---

# 26. SERVICE LEVEL / SLA TRACKING

Track processing duration for:

- application screening;
- survey assignment;
- survey completion;
- technical review;
- public notice;
- registration review;
- transfer review;
- dispute handling.

SLA values should be configurable.

Do not represent them as statutory unless legally validated.

---

# 27. PAYMENT AND FEE MODULE

Implement a provider-neutral payment framework.

Flow:

Service Request  
→ Fee Assessment  
→ Invoice/Reference  
→ Payment Attempt  
→ Payment Confirmation  
→ Receipt  
→ Reconciliation

Support prototype methods:

- mock mobile money;
- bank reference;
- cashier/manual payment;
- waived/exempt fee.

Do not store card details.

Do not hard-code a real commercial payment provider without approval.

---

# 28. VALUATION MODULE

Add prototype land/property valuation workflow.

Support:

- valuation request;
- parcel;
- applicant;
- land-use classification;
- improvements;
- valuation inputs;
- assessor;
- estimated value;
- report;
- evidence;
- historical valuations.

Do not invent statutory valuation formulas.

---

# 29. DOCUMENT MANAGEMENT

Upgrade evidence handling.

Every document should support:

- document ID;
- document type;
- related case;
- related person/entity;
- version;
- object-storage key;
- SHA-256;
- uploader;
- upload date;
- verification status;
- sensitivity classification;
- supersession;
- access rules.

Original uploaded evidence must remain immutable.

Annotations and verification records must be separate.

---

# 30. DOCUMENT VERIFICATION

Allow officers to classify evidence as:

- PENDING;
- VERIFIED;
- REJECTED;
- EXPIRED;
- REPLACED.

Record:

- verifier;
- verification date;
- reason;
- notes.

Do not imply external authenticity validation unless an actual external authority has verified it.

---

# 31. CORRECTION / RECTIFICATION WORKFLOW

Never allow direct silent edits to authoritative registry records.

Implement:

Correction Request  
→ Evidence  
→ Review  
→ Approval  
→ New version/state  
→ Previous state retained  
→ Audit event

Differentiate:

- clerical correction;
- parcel-boundary correction;
- rights-holder correction;
- ownership transfer.

Do not disguise material ownership changes as clerical corrections.

---

# 32. OWNERSHIP / RIGHTS TRANSFER PR2

Preserve PR1 whole-interest transfer.

Enhance with:

- recipient confirmation;
- eligibility checks;
- restrictions check;
- dispute check;
- payment check where applicable;
- maker-checker approval;
- notification;
- immutable ownership history;
- Fabric transfer anchor;
- certificate supersession;
- replacement certificate.

Complex transactions such as partial share transfers or inheritance should only be added if explicitly approved.

Otherwise retain:

**OUT OF PR2 / LEGAL VALIDATION REQUIRED**

---

# 33. COMPLETE PARCEL / RIGHTS HISTORY

Create a unified timeline.

Example:

Application Submitted  
Survey Assigned  
Survey Completed  
QA Approved  
Public Notice  
Registration Approved  
Ownership Created  
Fabric Anchor  
Certificate Issued  
Restriction Added  
Transfer Requested  
Transfer Approved  
Old Ownership Closed  
New Ownership Created  
Old Certificate SUPERSEDED  
Replacement Certificate Issued

Nothing should erase history.

---

# 34. NOTIFICATION ENGINE

Implement event-driven notifications.

Support channels:

- in-app;
- email-ready;
- SMS-ready.

Events include:

- application submitted;
- application returned;
- survey assigned;
- survey scheduled;
- survey submitted;
- public notice opened;
- objection received;
- payment required;
- payment confirmed;
- registration approved;
- certificate issued;
- transfer requested;
- recipient action required;
- transfer approved;
- dispute opened;
- dispute resolved;
- correction approved.

Do not hard-code one SMS provider.

---

# 35. APPOINTMENT AND SCHEDULING

Support scheduling for:

- surveys;
- site inspection;
- citizen appointment;
- mediation;
- hearing;
- community meeting.

Include calendar/list views.

---

# 36. DASHBOARDS

## Citizen Dashboard
Show:

- applications;
- properties;
- current certificates;
- transfers;
- payments;
- disputes;
- appointments;
- notifications.

## Surveyor Dashboard
Show:

- assigned surveys;
- offline work;
- due jobs;
- rejected surveys;
- sync status;
- QA status.

## Land Officer Dashboard
Show:

- assigned cases;
- pending screening;
- survey-returned cases;
- GIS conflicts;
- notice cases;
- registrations ready;
- transfers;
- overdue tasks;
- blockchain pending;
- certificate pending.

## District Dashboard
Show:

- district workload;
- survey workload;
- registrations;
- disputes;
- overdue cases;
- community reviews;
- officer workload.

## Legal/Finance/Compliance Dashboard
Show modular widgets based on permissions.

## National/Admin Dashboard
Show:

- national statistics;
- district statistics;
- registered parcels;
- disputes;
- transfers;
- system health;
- data quality;
- blockchain health;
- processing trends.

---

# 37. REPORTING AND ANALYTICS

Include:

- applications by district/status;
- processing times;
- registrations;
- survey performance;
- GIS conflicts;
- ownership transfers;
- disputes;
- objections;
- restrictions;
- payments;
- outstanding fees;
- certificates;
- certificate status;
- blockchain anchors;
- district performance;
- data quality;
- system usage.

Support controlled CSV/PDF export.

---

# 38. DATA QUALITY DASHBOARD

Detect and report:

- parcel with no valid geometry;
- registered parcel with no current right;
- multiple current ownership interests;
- orphan document;
- certificate without anchor;
- inconsistent ownership history;
- expired restriction still active;
- stale transfer;
- failed blockchain job;
- invalid geometry;
- missing required evidence.

No unexplained integrity violation should be ignored.

---

# 39. RISK / FRAUD INDICATORS

Add rules-based risk flags.

Examples:

- overlapping geometry;
- duplicate document hash;
- rapid consecutive transfers;
- unusual officer activity;
- repeated failed authorization;
- conflicting ownership;
- active dispute transaction;
- multiple active certificates;
- duplicate payment reference.

Use:

- LOW
- MEDIUM
- HIGH
- CRITICAL

Risk flags must support human review.

Do not let an automated risk score determine ownership.

---

# 40. LEGACY RECORD DIGITIZATION

Add controlled digitization workflow for older paper records.

Flow:

Scan / Upload  
→ Enter Metadata  
→ Index  
→ Quality Review  
→ Link Parcel  
→ Verification  
→ Approve Digitization

Record:

- source register/book;
- page/reference;
- source office;
- digitizer;
- reviewer;
- original scan;
- hash;
- status.

Digitized evidence must not automatically become legally authoritative.

---

# 41. DUPLICATE PERSON / ENTITY REVIEW

Implement potential-duplicate detection.

Examples:

- similar names;
- same identity evidence;
- same email/phone where appropriate.

Do not auto-merge.

Use:

Potential Duplicate  
→ Review  
→ Confirm Separate / Link / Merge  
→ Audit

---

# 42. EXTERNAL INTEGRATION GATEWAY

Create abstraction interfaces for potential future integrations.

Adapters may include:

- identity verification;
- courts;
- payment/mobile money;
- planning/local councils;
- revenue authority;
- environmental authority;
- mining;
- agriculture;
- SMS;
- email.

Each integration should support:

- REAL;
- SANDBOX;
- MOCK;
- DISABLED.

Do not pretend a mock integration is live.

---

# 43. AUTHORIZED EXTERNAL VERIFICATION

Do not create another top-level Keycloak role.

Use API clients/service accounts or permission-scoped access where appropriate.

Allow authorized institutions to verify limited facts such as:

- certificate validity;
- parcel registration state;
- restriction existence;
- integrity match.

Do not expose unnecessary PII.

---

# 44. BLOCKCHAIN PR2

Preserve:

**PostgreSQL/PostGIS = authoritative operational registry**  
**Hyperledger Fabric = integrity/audit verification layer**

Do not move sensitive registry data on-chain.

Possible PR2 canonical events:

- PARCEL_REGISTERED;
- RIGHT_REGISTERED;
- RIGHT_ENDED;
- OWNERSHIP_TRANSFERRED;
- CERTIFICATE_ISSUED;
- CERTIFICATE_REVOKED;
- RESTRICTION_REGISTERED;
- RESTRICTION_RELEASED;
- BOUNDARY_VERSIONED;
- DISPUTE_RESOLUTION_ANCHORED.

Do not let Fabric determine legal validity.

---

# 45. PUBLIC VERIFICATION V2

Improve verification UI.

Show:

- verification status;
- certificate status;
- issuance date;
- parcel-safe reference;
- issuing prototype authority;
- superseded/revoked status;
- integrity status;
- verification timestamp;
- blockchain reference where appropriate.

Statuses may include:

- VALID;
- INVALID;
- REVOKED;
- SUPERSEDED;
- UNAVAILABLE.

Keep:

**UNAVAILABLE ≠ INVALID**

---

# 46. SECURITY REQUIREMENTS

PR2 must strengthen:

- server-side authorization;
- jurisdiction scoping;
- BOLA prevention;
- least privilege;
- secure sessions;
- secret management;
- secure object access;
- rate limiting;
- CSRF protection;
- file validation;
- audit;
- encryption;
- error sanitization;
- secure logging;
- protected admin operations.

Do not commit secrets.

---

# 47. AUDIT REQUIREMENTS

Audit all important events.

Every audit event should include, where applicable:

- actor;
- role;
- permissions;
- organization;
- jurisdiction;
- action;
- resource;
- previous state;
- new state;
- timestamp;
- correlation ID;
- case ID;
- IP/session metadata where appropriate.

Audit logs must be append-oriented.

---

# 48. MOBILE PR2

Maintain one shared React Native app.

Citizen mode should include:

- dashboard;
- applications;
- application status;
- my land;
- certificate;
- transfer;
- notifications;
- complaints;
- appointments.

Surveyor mode should include:

- assignments;
- offline tasks;
- GPS capture;
- boundary map;
- photos;
- notes;
- offline storage;
- sync status;
- survey submission;
- QA feedback.

Role-aware navigation must hide irrelevant functions.

Server-side authorization remains mandatory.

---

# 49. LOW-BANDWIDTH DESIGN

Optimize PR2 for constrained connectivity.

Use:

- paginated APIs;
- compressed images;
- resumable uploads where practical;
- lazy map loading;
- offline mobile workflows;
- lightweight dashboards;
- retry queues;
- clear connection status.

Do not sacrifice data integrity for offline convenience.

---

# 50. ACCESSIBILITY

Improve:

- semantic labels;
- keyboard navigation;
- focus states;
- form associations;
- error announcements;
- screen-reader semantics;
- accessible status badges;
- responsive layouts.

Do not claim formal WCAG compliance without appropriate validation.

---

# 51. PR2 PRIORITY LEVELS

## P0 — Mandatory final prototype

Must include:

- six-role authorization model;
- organization/jurisdiction scoping;
- enhanced citizen portal;
- survey QA;
- family/community landholding framework;
- rights/interests framework;
- public notice;
- objection/dispute management;
- restrictions;
- maker-checker;
- workflow/task management;
- fee/payment framework;
- stronger GIS;
- geometry versioning;
- correction workflow;
- improved transfers;
- dashboards;
- notifications;
- reporting;
- data quality;
- enhanced public verification;
- complete audit history.

## P1 — Strongly recommended

Include if P0 is stable:

- valuation;
- appointments;
- legacy digitization;
- duplicate-person review;
- risk indicators;
- advanced district analytics;
- external integration gateway;
- authorized external verification.

## P2 — Enhancement only

Only implement if P0/P1 remain stable:

- deeper analytics;
- richer map exports;
- additional mock external integrations;
- advanced performance dashboards;
- additional low-bandwidth enhancements.

Do not destabilize P0 to implement P2.

---

# 52. RECOMMENDED PR2 MILESTONE PLAN

## PR2-M0 — PR2 Planning & Baseline Freeze

Deliver:

- PR1 baseline verification;
- PR2 scope;
- role model;
- permission model;
- jurisdiction model;
- requirements;
- data-model delta;
- architecture delta;
- threat-model delta;
- milestone plan;
- acceptance criteria;
- ADR proposals.

STOP for approval.

---

## PR2-M1 — Identity, Permissions & Jurisdiction

Implement:

- six authenticated roles;
- granular permissions;
- organizations;
- office membership;
- jurisdiction;
- server-side scope checks;
- role-aware navigation.

Exit:

Cross-district unauthorized access fails reliably.

STOP for approval.

---

## PR2-M2 — Landholding Groups & Rights Registry

Implement:

- family/community landholding groups;
- members;
- representatives;
- rights/interests;
- restrictions/encumbrances;
- historical rights.

Exit:

Individual and group land rights can be registered without overwriting history.

STOP for approval.

---

## PR2-M3 — Survey QA & Advanced GIS

Implement:

- survey QA;
- boundary versioning;
- cadastral workspace;
- spatial history;
- neighboring parcel checks;
- advanced validation.

Exit:

Field survey cannot become authoritative without approved QA.

STOP for approval.

---

## PR2-M4 — Workflow, Tasks & Maker-Checker

Implement:

- workflow engine;
- workflow transitions;
- task assignment;
- SLA tracking;
- maker-checker.

Exit:

Major transactions follow configurable institutional workflows.

STOP for approval.

---

## PR2-M5 — Public Notice, Objections & Disputes

Implement:

- public notice;
- objections;
- dispute cases;
- restrictions;
- mediation/referral placeholders;
- transaction blocking.

Exit:

A disputed/restricted parcel cannot incorrectly complete protected transactions.

STOP for approval.

---

## PR2-M6 — Fees, Payments & Valuation

Implement:

- fee assessment;
- invoice;
- payment abstraction;
- receipts;
- reconciliation;
- valuation workflow.

Exit:

Applicable services can be assessed, paid/waived and audited.

STOP for approval.

---

## PR2-M7 — Citizen & Community Experience

Implement:

- richer citizen dashboard;
- family/community representation;
- transfer recipient confirmation;
- complaints;
- appointments;
- notifications.

Exit:

Citizen can interact with all major PR2 workflows.

STOP for approval.

---

## PR2-M8 — Administration, Reporting & Data Quality

Implement:

- district/national dashboards;
- reporting;
- data quality;
- risk indicators;
- audit/compliance workspace.

Exit:

Administrators can monitor institutional operations and integrity.

STOP for approval.

---

## PR2-M9 — Legacy Digitization & Integration Gateway

Implement:

- legacy record digitization;
- duplicate-entity review;
- external integration abstractions;
- authorized verification.

Exit:

Legacy evidence and future institutional integrations are demonstrable safely.

STOP for approval.

---

## PR2-M10 — Blockchain V2 & Verification V2

Implement:

- approved new canonical blockchain events;
- rights/restriction anchors where justified;
- richer history verification;
- improved public verification.

Exit:

New PR2 integrity events verify on real development Fabric.

STOP for approval.

---

## PR2-M11 — End-to-End Final Prototype

Prove the complete PR2 lifecycle.

Exit:

All P0 vertical scenarios work end to end.

STOP for approval.

---

## PR2-M12 — Final Validation & Demo Readiness

Perform:

- clean environment validation;
- migrations;
- regression;
- backup/restore;
- real Fabric verification;
- security;
- browser;
- mobile;
- API;
- GIS;
- performance smoke tests;
- accessibility;
- documentation;
- demo scripts;
- release candidate.

Exit:

PR2 can be declared:

**SL-DLRBVP FINAL PROTOTYPE — COMPLETE / DEMO READY**

Do NOT claim production readiness.

---

# 53. FINAL PR2 DEMONSTRATION SCENARIO

The final prototype should demonstrate:

Citizen Login  
→ Land Application  
→ Evidence Upload  
→ Fee Assessment  
→ Payment/Exemption  
→ Officer Screening  
→ Survey Assignment  
→ Offline Field Survey  
→ Survey QA  
→ PostGIS Validation  
→ Community/Local Review where applicable  
→ Public Notice  
→ Objection Handling  
→ Dispute Resolution where applicable  
→ Registrar Approval  
→ Parcel Registration  
→ Land Right Registration  
→ Fabric Anchor  
→ Certificate Issue  
→ Public QR Verification  
→ Restriction Check  
→ Transfer Request  
→ Recipient Acceptance  
→ Officer Review  
→ Maker-Checker Approval  
→ Old Right Closed Historically  
→ New Right Created  
→ Fabric Transfer Anchor  
→ Old Certificate SUPERSEDED  
→ Replacement Certificate VALID  
→ Full Timeline/Audit History

Also demonstrate:

- overlap rejection;
- active-dispute transaction blocking;
- unauthorized cross-district access rejection;
- document verification;
- payment status;
- parcel-boundary versioning;
- data-quality dashboard;
- legacy record digitization;
- Fabric outage/recovery;
- tampered certificate detection;
- public privacy protection.

---

# 54. DATA MIGRATION

Do not destroy PR1 data.

Create Alembic migrations incrementally from existing migration head.

Every migration must:

- preserve previous records;
- be reversible where practical;
- have tests;
- protect production-like data assumptions;
- avoid destructive recreation unless explicitly approved.

---

# 55. BACKWARD COMPATIBILITY

Preserve existing PR1:

- registrations;
- ownership records;
- transfers;
- certificates;
- blockchain anchors;
- QR references;
- survey records;
- application records.

PR1 data must remain valid after PR2 migrations.

---

# 56. DOCUMENTATION

Maintain/update:

- README.md
- AGENTS.md
- PR2-SCOPE.md
- ARCHITECTURE.md
- DATABASE.md
- API.md
- BLOCKCHAIN.md
- SECURITY.md
- PLATFORM-VALIDATION.md
- DEMO-GUIDE.md
- SETUP.md
- PR2-LIMITATIONS.md
- role/permission matrix
- workflow catalogue
- ADR index

Each milestone must have:

`PR2-Mx-COMPLETION.md`

---

# 57. ADR RULE

Create an ADR for any material architectural decision.

Do not silently change:

- authority boundaries;
- DB/Fabric semantics;
- CRS;
- blockchain payload architecture;
- privacy policy;
- mobile architecture;
- authorization model;
- object storage;
- ownership-history rules;
- transfer semantics.

---

# 58. COMMIT / MILESTONE GOVERNANCE

Do not move from PR2-Mx to PR2-Mx+1 without explicit approval.

For each milestone:

1. implement;
2. run tests;
3. fix failures;
4. update documentation;
5. produce completion report;
6. STOP;
7. request approval;
8. create approved baseline commit;
9. record baseline SHA in completion document;
10. create documentation-only SHA-record commit;
11. verify clean tree;
12. STOP again before next milestone.

Never amend previous verified milestone baselines.

---

# 59. GIT SAFETY

Never:

- reset verified baselines;
- force-push;
- rewrite shared history;
- import foreign code automatically;
- delete backup branches automatically;
- commit `.env`;
- commit secrets;
- commit DB dumps;
- commit generated certificates;
- commit Fabric MSP/private keys;
- commit runtime ledger data;
- commit test logs unnecessarily.

If unexpected repository history appears:

STOP and report it.

---

# 60. SECURITY GATES

At each milestone verify:

- RBAC;
- jurisdiction;
- BOLA;
- secret audit;
- Git-ignore audit;
- error sanitization;
- public privacy;
- file access;
- SQL/injection protections;
- object-storage access;
- audit completeness.

No milestone can be considered complete with unresolved critical security failures.

---

# 61. TESTING EXPECTATIONS

Use:

- unit tests;
- service tests;
- database tests;
- PostGIS tests;
- migration tests;
- API integration tests;
- Keycloak tests;
- web tests;
- mobile tests;
- Fabric tests;
- authorization tests;
- E2E tests;
- failure/recovery tests.

Never fake blockchain test success.

---

# 62. LEGAL BOUNDARY

Where legal rules are not formally confirmed:

Use:

**LEGAL VALIDATION REQUIRED**

Do not infer statutory:

- approval periods;
- public notice durations;
- committee vote thresholds;
- inheritance rules;
- mortgage priority;
- compulsory acquisition rules;
- transfer taxation;
- legal effect of certificates.

---

# 63. FINAL DEFINITION OF DONE

PR2 is complete only when:

1. all six authenticated roles work;
2. public verification works;
3. jurisdiction is enforced;
4. individual and group landholding is supported;
5. rights/interests are historized;
6. survey QA works;
7. advanced GIS works;
8. public notice works;
9. objections/disputes work;
10. restrictions block inappropriate transactions;
11. payments/fees work at prototype level;
12. workflow/tasks work;
13. maker-checker works;
14. corrections preserve history;
15. transfers preserve history;
16. Fabric anchoring works;
17. certificates verify;
18. tampering is detected;
19. reporting works;
20. audit history is complete;
21. privacy checks pass;
22. backup/restore works;
23. final end-to-end demo passes;
24. all critical tests pass;
25. documentation matches implementation.

---

# 64. FINAL RELEASE LANGUAGE

The final approved release may be called:

**SL-DLRBVP Final Prototype — PR2**

and after final verification:

**SL-DLRBVP FINAL PROTOTYPE — COMPLETE / DEMO READY**

It must NOT be called:

- production ready;
- legally authoritative;
- government approved;
- national deployment ready;

unless separately validated.

---

# 65. FIRST REQUIRED ACTION

Do NOT begin PR2 coding immediately.

Start only with:

# PR2-M0 — Planning, Requirements & Baseline Freeze

First:

1. inspect the complete existing repository;
2. verify current PR1 state;
3. identify current HEAD;
4. verify migration head;
5. verify Fabric version;
6. verify chaincode version/sequence;
7. identify uncommitted changes;
8. inspect PR1 source-of-truth documents;
9. map existing features to PR2 requirements;
10. prepare PR2 scope;
11. prepare the six-role permission matrix;
12. prepare jurisdiction model;
13. prepare data-model delta;
14. prepare workflow architecture;
15. identify necessary ADRs;
16. prepare PR2 milestone plan;
17. prepare risk register;
18. prepare acceptance criteria;
19. prepare test strategy;
20. produce `PR2-M0-COMPLETION.md`.

Then STOP.

Do not implement PR2-M1 until explicit approval is given.
