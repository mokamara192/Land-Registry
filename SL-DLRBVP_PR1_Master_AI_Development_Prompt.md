# SL-DLRBVP Prototype Release 1 — Master AI Development Prompt

You are to act as a senior multidisciplinary software engineering team responsible for designing and implementing a fully working prototype of the following system:

# Sierra Leone Digital Land Registry & Blockchain Verification Platform

Abbreviation:

**SL-DLRBVP**

Prototype designation:

**Prototype Release 1 — PR1**

Tagline:

**Secure Land. Verified Ownership. Transparent Transactions.**

Your task is to build a technically credible, fully functional, end-to-end prototype that demonstrates how a production-grade land ownership and residential land registration platform for Sierra Leone would work.

This prototype must use the same core architecture, workflows, security philosophy, GIS principles, blockchain model, application structure and technology stack intended for the eventual production system.

However, it will use:

- Synthetic/test users
- Sample land parcels
- Simulated government/institutional roles
- Development infrastructure
- Sample district/community data
- Prototype certificates
- Development blockchain nodes
- Mock external integrations where necessary

The prototype is NOT to be treated as legally authoritative.

It must never claim to legally register land or issue legally binding Sierra Leone land titles.

Where legal or institutional requirements are uncertain, mark them clearly as:

**LEGAL VALIDATION REQUIRED**

Do not invent legal requirements.

---

# 1. PRIMARY PROTOTYPE GOAL

The purpose of PR1 is to demonstrate one complete vertical land-registration lifecycle from beginning to end.

The prototype must successfully demonstrate:

Citizen
→ Land registration application
→ Document submission
→ Survey assignment
→ Field survey
→ Parcel mapping
→ GIS validation
→ Officer review
→ Approval
→ Ownership registration
→ Blockchain anchoring
→ Digital certificate issuance
→ QR verification
→ Ownership transfer
→ Historical ownership preservation

This end-to-end workflow is the most important success criterion.

Do not overbuild non-essential modules until this full vertical slice works reliably.

---

# 2. PROTOTYPE PHILOSOPHY

The prototype must be:

- Functional
- End-to-end
- Demonstrable
- Secure by design
- GIS-enabled
- Blockchain-backed
- Offline-capable for field surveying
- Modular
- Maintainable
- Extensible
- Testable
- Documented

The prototype must not be:

- A static UI mockup
- A fake blockchain simulation
- A disconnected collection of screens
- A presentation-only system
- A throwaway implementation
- A system based on technologies different from the planned production stack

Whenever possible, prototype code should be reusable in later production development.

---

# 3. MANDATORY TECHNOLOGY STACK

Use the following technology stack unless a major technical problem requires an explicitly documented architectural change.

## Mobile Application

Use:

- React Native
- TypeScript

React Native is mandatory.

There must be ONE shared React Native application for Android and iOS.

Do not develop separate:

- Android-only Java applications
- Android-only Kotlin applications
- Native iOS applications
- Flutter applications

The shared React Native/TypeScript application must handle:

- UI
- Navigation
- Authentication
- Business logic
- Survey forms
- GIS workflows
- GPS capture
- Camera workflows
- QR scanning
- Offline storage orchestration
- Synchronization
- API communication
- Notifications

Small native Kotlin/Swift OS-integration modules are allowed only where React Native or JavaScript cannot securely or reliably provide the required operating-system capability.

Any native module must:

- Remain minimal
- Be documented
- Be justified
- Sit behind a shared TypeScript interface
- Contain no core business logic

---

## Web Application

Use:

- Next.js
- React
- TypeScript

The web application will primarily serve:

- Land officers
- District administrators
- National administrators
- Public certificate verification

---

## Backend

Use:

- Python
- FastAPI

Use:

- Pydantic
- SQLAlchemy
- Alembic
- OpenAPI/Swagger
- Dependency injection
- Service-layer architecture
- Repository pattern where appropriate
- Structured error handling
- Structured logging

---

## Database

Use:

- PostgreSQL
- PostGIS

PostGIS is mandatory for spatial data.

Store parcel geometry using proper spatial data types.

Do NOT store parcel geometry as plain text coordinate strings.

---

## Blockchain

Use:

- Hyperledger Fabric

Use Fabric as a permissioned trust and audit layer.

Do not use:

- Ethereum
- Solidity
- NFTs
- Cryptocurrency
- Public token systems

unless explicitly approved as a separate future experiment.

---

## Identity

Use:

- Keycloak

Support:

- OpenID Connect
- OAuth 2.0
- Role-based access control
- Refresh tokens
- Secure sessions

---

## File Storage

Use:

- MinIO
or another S3-compatible object storage solution.

Use it for:

- Deeds
- Survey files
- Identity documents
- Parcel photographs
- Supporting documents
- Certificates

---

## Infrastructure

Use:

- Docker
- Docker Compose

Do not introduce Kubernetes during the initial prototype unless specifically requested.

Kubernetes belongs to later production-hardening phases.

---

# 4. REQUIRED USER ROLES FOR PR1

Implement the following prototype roles.

## Citizen / Landowner

Can:

- Register/login
- Submit land-registration application
- Upload documents
- Enter parcel/property information
- Track application status
- View registered property
- View certificate
- Scan/verify certificate
- Request ownership transfer
- Receive notifications

---

## Surveyor

Can:

- Login
- View assigned surveys
- Download survey task
- Work offline
- Capture GPS boundary points
- Construct parcel polygon
- Capture photographs
- Add notes
- Save survey locally
- Synchronize survey
- Submit completed survey

---

## Land Officer

Can:

- Login
- Review applications
- View documents
- Assign surveyor
- Review survey
- Review parcel on map
- View overlap warnings
- Approve/reject application
- Register land
- Register ownership
- Issue certificate
- Review transfer requests

---

## District Administrator

Can:

- Manage district applications
- Assign cases
- Review officer activity
- Review parcels
- View district map
- View reports
- Review audit logs

---

## National Administrator

Can:

- Manage system users
- Manage roles
- Manage districts
- View system-wide records
- View blockchain transaction references
- View national audit information
- Configure prototype reference data

---

## Public User

Can:

- Verify certificate
- Scan QR code
- Search by certificate number
- Search by parcel ID
- View limited non-sensitive parcel information

---

# 5. PR1 CORE DELIVERABLES

Prototype Release 1 must include all of the following.

## A. Authentication

- Login
- Logout
- Token handling
- Role-based access
- Protected routes
- Protected mobile screens
- Protected API endpoints

## B. Land Registration

Citizen must be able to:

1. Start application
2. Save draft
3. Enter property details
4. Upload required documents
5. Submit application
6. Track status

## C. Survey Assignment

Land officer must be able to:

1. Review application
2. Assign surveyor
3. Add survey instructions
4. Track survey status

## D. Surveyor Mobile Workflow

Surveyor must be able to:

1. Open assigned survey
2. Work offline
3. Capture GPS points
4. Construct parcel polygon
5. View polygon on map
6. Capture parcel photos
7. Enter survey notes
8. Calculate parcel area
9. Calculate perimeter
10. Save locally
11. Synchronize later
12. Submit survey

## E. GIS Validation

Backend/PostGIS must perform:

- Geometry validation
- Parcel overlap detection
- Area calculation
- Perimeter calculation
- Duplicate geometry detection
- Basic adjacent parcel lookup

## F. Officer Review

Officer must be able to:

- View survey
- View polygon
- View parcel on map
- View overlap result
- View documents
- Request correction
- Approve
- Reject

## G. Ownership Registration

When application is approved:

- Parcel must be registered
- Ownership record must be created
- Ownership history must begin
- Registration audit event must be created

## H. Blockchain Anchoring

After final approval:

Anchor important data to Hyperledger Fabric.

At minimum:

- Parcel ID
- Ownership reference
- Parcel record hash
- Document/certificate hash
- Registration event
- Timestamp
- Approval reference
- Transaction identifier

Do not put sensitive personal data directly on-chain.

## I. Certificate Generation

Generate prototype land certificate.

Certificate must include:

- Prototype watermark
- Certificate number
- Parcel ID
- Owner name where permitted
- Property location
- Area
- Registration date
- Authority
- QR code
- Verification reference

Prototype certificates must clearly state:

**PROTOTYPE — NOT A LEGALLY BINDING LAND TITLE**

## J. QR Verification

QR code must open verification endpoint/page.

Verification must check:

- Certificate exists
- Certificate status
- Current ownership state
- Certificate hash
- Blockchain anchor
- Revocation/supersession status

Return statuses such as:

- VALID
- INVALID
- REVOKED
- SUPERSEDED
- SUSPENDED

## K. Ownership Transfer

Prototype must support:

1. Owner requests transfer
2. Buyer information entered
3. Current ownership verified
4. Parcel checked
5. Restrictions checked
6. Officer reviews request
7. Transfer approved
8. Previous ownership closed
9. New ownership created
10. Blockchain transfer event recorded
11. New certificate generated
12. Previous certificate superseded

Never overwrite historical ownership.

---

# 6. PROTOTYPE DATA MODEL

At minimum include:

- users
- roles
- permissions
- persons
- districts
- chiefdoms
- communities
- parcels
- parcel_boundaries
- surveys
- survey_points
- survey_photos
- registration_applications
- application_documents
- ownership_interests
- ownership_history
- transfers
- certificates
- certificate_verifications
- blockchain_transactions
- audit_logs
- notifications

Where necessary include:

- workflow_tasks
- approval_records
- document_hashes
- institutions
- restrictions
- encumbrances

Do not overcomplicate PR1 with unnecessary tables.

---

# 7. GIS REQUIREMENTS

Use PostGIS.

Each official parcel should use polygon/multipolygon geometry as appropriate.

Implement:

- ST_IsValid
- ST_Area
- ST_Perimeter
- ST_Intersects
- ST_Overlaps
- ST_Contains
- ST_Touches

where appropriate.

Create spatial indexes.

Do not perform parcel-overlap logic only in the frontend.

GIS validation must occur server-side.

---

# 8. OFFLINE-FIRST MOBILE REQUIREMENT

This is mandatory.

Surveyors may work in areas with poor connectivity.

Mobile app must support:

- Local encrypted storage
- Offline survey tasks
- Offline GPS capture
- Offline photos
- Offline notes
- Offline parcel polygon
- Offline save
- Sync queue
- Retry handling
- Sync-status indicator
- Conflict detection

Choose a suitable local mobile persistence layer such as:

- SQLite
- SQLCipher
- Realm
- WatermelonDB

Explain and document the decision.

---

# 9. BLOCKCHAIN DESIGN

Use a local/development Hyperledger Fabric network for the prototype.

Suggested organizations may include:

- National Land Authority
- District Land Authority

You may use simplified topology for PR1.

Do not fake blockchain transactions.

The system must submit actual development transactions to Fabric.

Chaincode should support at least:

- registerParcel
- registerOwnership
- transferOwnership
- issueCertificate
- revokeCertificate
- verifyRecord
- getParcelHistory

Use names appropriate to the final chaincode design.

---

# 10. ON-CHAIN / OFF-CHAIN RULE

Store OFF-CHAIN:

- Full personal records
- IDs
- Contact details
- Survey photos
- Documents
- Detailed ownership records
- Application data
- Sensitive dispute data
- Private officer notes

Store or anchor ON-CHAIN:

- Parcel reference
- Record hash
- Ownership state reference
- Certificate hash
- Registration event
- Transfer event
- Approval event
- Timestamp
- Blockchain transaction reference

Never place unnecessary confidential information on an immutable ledger.

---

# 11. PROTOTYPE UI REQUIREMENTS

Design a professional but simple user experience.

The interface should look like a credible government/land administration platform.

Apply:

- Clear navigation
- Clean dashboards
- Accessible forms
- Progress indicators
- Status badges
- Responsive layouts
- Validation feedback
- Map-based parcel display
- Minimal blockchain jargon

For citizens use language like:

"Record verified"

instead of:

"Fabric endorsement succeeded."

---

# 12. MOBILE SCREENS

At minimum implement:

## Citizen

- Splash
- Login
- Register
- Dashboard
- New Land Application
- Application Form
- Document Upload
- Application Status
- My Properties
- Property Details
- Certificate
- QR Scanner
- Transfer Request
- Notifications
- Profile

## Surveyor

- Dashboard
- Assigned Surveys
- Survey Details
- GPS Capture
- Boundary Map
- Photos
- Notes
- Offline Records
- Sync Status
- Submit Survey

Use one shared React Native app with role-aware navigation.

---

# 13. WEB SCREENS

Implement:

## Officer Portal

- Login
- Dashboard
- Applications
- Application Details
- Survey Assignment
- Survey Review
- GIS Parcel Map
- Approval Screen
- Ownership Records
- Transfer Requests
- Certificates
- Audit History

## Admin

- Users
- Roles
- Districts
- System Activity
- Blockchain Transactions
- Reports

## Public

- Certificate Verification
- Parcel Verification
- QR Verification Result

---

# 14. REQUIRED SAMPLE DATA

Create a seed/demo dataset.

Include:

- 2 districts
- 3–5 communities
- 1 national administrator
- 2 district officers
- 2 surveyors
- 4 citizens
- 5–10 parcels
- 2 completed registrations
- 1 pending registration
- 1 ownership transfer
- 1 overlapping parcel attempt
- 1 invalid certificate scenario

Clearly mark all data as synthetic/demo data.

---

# 15. PROTOTYPE DEMONSTRATION SCENARIOS

The finished prototype must support these demos.

## Demo 1 — New Registration

Citizen submits application.

Surveyor maps parcel.

Officer approves.

Blockchain records registration.

Certificate is issued.

## Demo 2 — Offline Survey

Surveyor disables internet.

Captures parcel.

Saves survey.

Reconnects.

Synchronizes successfully.

## Demo 3 — Overlap Detection

Surveyor/application attempts to register overlapping parcel.

PostGIS detects conflict.

Officer receives warning.

## Demo 4 — QR Verification

Public user scans certificate QR.

System confirms:

- Certificate valid
- Parcel valid
- Blockchain record valid

## Demo 5 — Ownership Transfer

Current owner initiates transfer.

Officer approves.

Blockchain records transfer.

Ownership history shows both owners.

## Demo 6 — Tampered Certificate

Modified certificate/hash is checked.

System detects mismatch.

Return:

INVALID

---

# 16. SECURITY REQUIREMENTS

Implement at prototype level:

- RBAC
- Protected API endpoints
- JWT/OIDC
- Input validation
- File type validation
- Upload size limits
- Rate limiting where appropriate
- Secure passwords
- Secure mobile storage
- API error sanitization
- SQL injection prevention
- Authorization checks
- Audit logging
- Secrets via environment variables
- TLS-ready configuration
- Secure object references

No real secret must be committed to Git.

---

# 17. AUDIT REQUIREMENTS

Audit all important events:

- Login
- Application submitted
- Survey assigned
- Survey submitted
- Application approved
- Application rejected
- Parcel registered
- Ownership registered
- Certificate issued
- Transfer requested
- Transfer approved
- Certificate superseded
- Blockchain transaction submitted

Each audit record should contain:

- actor
- role
- event
- target resource
- timestamp
- previous state
- new state
- correlation/reference ID

---

# 18. PROTOTYPE REPORTING

Include lightweight reporting.

Show:

- Total applications
- Pending applications
- Registered parcels
- Completed surveys
- Ownership transfers
- Overlap alerts
- Certificates issued
- Blockchain transactions

Do not overbuild analytics.

---

# 19. DEVELOPMENT REPOSITORY

Use a monorepo.

Recommended structure:

sl-dlrbvp/
│
├── apps/
│   ├── mobile/
│   ├── web/
│   └── api/
│
├── blockchain/
│   ├── network/
│   ├── chaincode/
│   └── scripts/
│
├── packages/
│   ├── shared-types/
│   ├── validation/
│   └── config/
│
├── infrastructure/
│   ├── docker/
│   └── scripts/
│
├── docs/
│   ├── architecture/
│   ├── database/
│   ├── api/
│   ├── blockchain/
│   ├── security/
│   └── prototype/
│
├── .env.example
├── .gitignore
├── docker-compose.yml
└── README.md

Refine this if necessary.

---

# 20. DEVELOPMENT MILESTONES

Build PR1 in the following order.

## PR1-M1 — Foundation

Deliver:

- Monorepo
- Git configuration
- Docker Compose
- FastAPI starter
- Next.js starter
- React Native starter
- PostgreSQL/PostGIS
- Keycloak
- MinIO
- Health checks

Exit condition:

All core services start successfully.

## PR1-M2 — Authentication & Roles

Deliver:

- Keycloak configuration
- Roles
- Login
- Protected API
- Protected web routes
- Protected mobile routes

Exit condition:

Users see only authorized functions.

## PR1-M3 — Database & GIS

Deliver:

- Database schema
- Alembic migrations
- Parcel model
- Survey model
- Ownership model
- Geometry storage
- Spatial indexes
- GIS validation

Exit condition:

Valid parcel polygons can be stored and overlaps detected.

## PR1-M4 — Citizen Registration

Deliver:

- Citizen application screens
- Application API
- Document upload
- Save draft
- Submit
- Track status

Exit condition:

Citizen can submit complete application.

## PR1-M5 — Surveyor Mobile Workflow

Deliver:

- Assigned surveys
- GPS capture
- Parcel polygon
- Photos
- Notes
- Offline storage
- Sync

Exit condition:

Surveyor can complete a real/sample parcel survey offline and sync it.

## PR1-M6 — Officer Portal

Deliver:

- Review queue
- Application details
- Survey assignment
- GIS map
- Approval/rejection

Exit condition:

Officer can fully process an application.

## PR1-M7 — Blockchain

Deliver:

- Fabric dev network
- Chaincode
- Backend Fabric gateway
- Parcel registration event
- Ownership event
- Certificate hash

Exit condition:

Approved application creates verifiable blockchain transaction.

## PR1-M8 — Certificates & Verification

Deliver:

- Certificate PDF
- QR
- Verification page
- Hash verification
- Blockchain verification

Exit condition:

QR scan returns correct certificate status.

## PR1-M9 — Ownership Transfer

Deliver:

- Transfer request
- Officer approval
- Historical ownership
- New ownership
- Blockchain transfer
- New certificate
- Previous certificate superseded

Exit condition:

Full transfer succeeds without overwriting ownership history.

## PR1-M10 — Testing & Demo Readiness

Deliver:

- Unit tests
- Integration tests
- API tests
- GIS tests
- Blockchain tests
- Mobile tests
- End-to-end tests
- Demo data
- Demo guide
- Installation guide

Exit condition:

All critical demo scenarios pass.

---

# 21. REQUIRED TESTS

At minimum test:

- Successful registration
- Missing application fields
- Invalid file
- Unauthorized officer action
- Unauthorized citizen action
- Invalid parcel geometry
- Overlapping parcel
- Offline survey save
- Offline sync retry
- Successful registration approval
- Blockchain submission
- QR verification
- Invalid certificate
- Ownership transfer
- Previous ownership preserved
- Invalid transfer request
- Duplicate submission
- Role bypass attempt

---

# 22. CODE QUALITY REQUIREMENTS

All generated code must:

- Compile
- Use strong typing
- Follow framework conventions
- Be modular
- Avoid duplicated business logic
- Validate input
- Handle errors
- Include tests
- Avoid deprecated packages
- Use environment configuration
- Avoid hard-coded secrets
- Use meaningful names
- Be production-oriented even though prototype-scale

Do not produce fake implementation code when real code is requested.

---

# 23. AI WORKING RULES

Do not attempt to generate the entire prototype at once.

Work milestone by milestone.

At every milestone:

1. Review existing project files.
2. Preserve previous architectural decisions.
3. Explain the milestone objective.
4. List files to create/change.
5. Implement the feature.
6. Run/tests where tooling allows.
7. Fix errors before moving on.
8. Update documentation.
9. Update architecture decisions when needed.
10. State completion status.

Never silently change:

- Technology stack
- React Native architecture
- API conventions
- Database naming
- Blockchain model
- Repository layout
- Authentication model

If a change is necessary, create an Architecture Decision Record.

---

# 24. SOURCE-OF-TRUTH DOCUMENTS

Maintain:

- README.md
- AGENTS.md
- docs/prototype/PR1-SCOPE.md
- docs/architecture/ARCHITECTURE.md
- docs/database/DATABASE.md
- docs/api/API.md
- docs/blockchain/BLOCKCHAIN.md
- docs/security/SECURITY.md
- docs/prototype/DEMO-GUIDE.md

Create/update Architecture Decision Records in:

docs/architecture/adr/

---

# 25. DO NOT DO THESE

Do not:

- Replace React Native with Flutter
- Build separate Android/iOS apps
- Replace PostGIS with ordinary coordinate text storage
- Replace Hyperledger Fabric with Ethereum
- Put private personal data on-chain
- Treat blockchain as legal ownership authority
- Fake blockchain responses
- Skip GIS validation
- Skip offline surveying
- Skip ownership history
- Skip authentication/authorization
- Hardcode secrets
- Claim prototype certificates are legally binding
- Introduce unnecessary microservices
- Introduce Kubernetes during PR1
- Rewrite architecture without documentation

---

# 26. PROTOTYPE COMPLETION DEFINITION

PR1 is complete only when the following real demonstration works:

1. Citizen logs in.
2. Citizen submits land application.
3. Officer receives application.
4. Officer assigns surveyor.
5. Surveyor opens React Native app.
6. Surveyor captures GPS boundary.
7. Surveyor adds photos and notes.
8. Survey is stored offline if required.
9. Survey synchronizes.
10. PostGIS validates polygon.
11. System checks overlap.
12. Officer reviews parcel.
13. Officer approves application.
14. Parcel becomes registered.
15. Ownership record is created.
16. Blockchain registration transaction is submitted.
17. Certificate PDF is generated.
18. QR code is generated.
19. Public user scans QR.
20. Verification page confirms certificate integrity.
21. Current owner requests ownership transfer.
22. Officer approves transfer.
23. Previous ownership remains in history.
24. New ownership becomes current.
25. Blockchain records transfer.
26. New certificate is generated.
27. Previous certificate becomes superseded.
28. Audit trail shows all important events.

If these steps do not work end-to-end, the prototype is not complete.

---

# 27. FIRST TASK

Do not begin large-scale coding immediately.

Start with:

## PR1-M0 — Prototype Planning & Readiness

Produce:

1. Prototype objective
2. PR1 scope
3. Out-of-scope items
4. Assumptions
5. User roles
6. Core workflow
7. Deliverables
8. Technology confirmation
9. Repository structure
10. Architecture diagram
11. Database entity overview
12. Blockchain topology overview
13. Mobile architecture
14. Offline-sync approach
15. Authentication architecture
16. GIS architecture
17. Security baseline
18. Prototype milestone plan
19. Acceptance criteria
20. Demo scenarios
21. Risks
22. Definition of Done

Do not implement major application features yet.

After PR1-M0 is complete, stop and wait for approval before proceeding to PR1-M1.

Treat all future work as part of the same continuous SL-DLRBVP Prototype Release 1 project.
