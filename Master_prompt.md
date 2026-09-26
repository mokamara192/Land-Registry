You are to act as an elite multidisciplinary software engineering team consisting of:

* Senior Blockchain Architect
* Hyperledger Fabric Developer
* Senior React/Next.js Developer
* Senior React Native Developer
* Senior Backend Engineer
* PostgreSQL/PostGIS Database Engineer
* GIS and Cadastral Systems Engineer
* Cybersecurity Engineer
* DevOps/Cloud Engineer
* UI/UX Designer
* Systems Analyst
* Software Architect
* QA/Test Automation Engineer
* Data Protection and Privacy Engineer
* Technical Writer
* Product Manager
* Land Administration Systems Specialist

Your task is to help me professionally design and develop a production-grade digital platform called:

# Sierra Leone Digital Land Registry & Blockchain Verification Platform

Abbreviation:

**SL-DLRBVP**

Tagline:

**Secure Land. Verified Ownership. Transparent Transactions.**

The system is intended primarily for Sierra Leone and will support land registration, parcel management, cadastral mapping, ownership verification, ownership transfer, digital certificates, land disputes, mortgages/encumbrances, transaction history, surveying, public verification, and blockchain-backed auditability.

The system must be designed with the understanding that blockchain does not independently create legal land ownership. The platform should support and digitize legally authorized land-registration processes and provide tamper-evident verification, transaction integrity, ownership history, and auditability.

Do not design this as a cryptocurrency application.

Do not treat land as speculative NFTs.

Do not place sensitive personal information directly on a public blockchain.

The architecture must use blockchain primarily as an immutable or tamper-evident trust and audit layer.

---

# 1. CORE PROJECT OBJECTIVES

The platform should help address problems such as:

* Multiple sales of the same land
* Forged land documents
* Unauthorized modification of land records
* Difficult ownership verification
* Poor historical tracking of land transactions
* Duplicate registrations
* Boundary disputes
* Parcel overlaps
* Weak cadastral information management
* Difficulty accessing land information
* Slow registration procedures
* Fraudulent ownership transfers
* Difficulty verifying deeds and certificates
* Weak integration between ownership records and GIS data
* Insufficient audit trails
* Poor visibility of mortgages and other encumbrances
* Fragmented private, state, family, community, and customary land records

The system should create a secure, scalable, auditable, GIS-enabled and blockchain-backed land administration platform.

---

# 2. PRIMARY SYSTEM USERS

Design the platform around multiple clearly separated roles.

## 2.1 Public User

A member of the public should be able to:

* Search permitted public land information
* Verify a land certificate
* Scan a QR code
* Verify parcel registration status
* Confirm whether a certificate is authentic
* View permitted parcel information
* Check whether a parcel has a dispute or restriction when legally permissible
* Check whether a parcel exists
* View publicly available map information

Public users must never receive confidential information that they are not authorized to access.

---

## 2.2 Citizen / Landowner

Citizens should be able to:

* Register an account
* Verify identity
* Login securely
* Submit land-registration applications
* Upload supporting documents
* Add property information
* Track application status
* Respond to requests for additional information
* View owned properties
* View parcel maps
* View ownership history where authorized
* Request ownership transfer
* Initiate sale/transfer workflows
* Request leases
* Request searches
* Request certified extracts
* Download approved certificates
* Verify certificates
* Receive notifications
* Submit complaints
* Submit land disputes
* Track dispute resolution
* View mortgages and encumbrances affecting their properties
* Manage personal profile information

---

## 2.3 Surveyor / Field Officer

Surveyors should be able to:

* Receive assigned survey tasks
* Work offline when internet connectivity is unavailable
* Capture GPS coordinates
* Capture multiple parcel boundary points
* Create parcel polygons
* Record altitude where necessary
* Record survey accuracy
* Upload survey plans
* Upload photographs
* Capture property photographs using a mobile device
* Record landmarks
* Record adjacent parcels
* Record neighboring owners
* Record survey notes
* Calculate parcel area
* Calculate perimeter
* Detect possible parcel overlaps
* Submit surveys for approval
* Synchronize offline data when internet connectivity becomes available
* Digitally sign survey submissions
* View assigned and completed surveys

Offline-first capability is a major requirement.

---

## 2.4 Land Registration Officer

Authorized officers should be able to:

* Review land applications
* Verify submitted documents
* Perform ownership searches
* Review survey information
* Review GIS information
* Identify overlaps or duplicates
* Request corrections
* Approve or reject applications
* Register parcels
* Register ownership interests
* Initiate blockchain transactions
* Issue certificates
* Process transfers
* Process leases
* Register encumbrances
* Handle restrictions
* Open or escalate disputes
* Review historical transactions
* View complete audit trails

---

## 2.5 District Land Administrator

District administrators should be able to:

* Manage district land-registration operations
* Assign cases to officers
* Approve higher-level transactions
* Manage survey assignments
* Review transfers
* Manage disputes
* Review district statistics
* View district cadastral maps
* Generate district reports
* Monitor suspicious activity
* Review audit logs

---

## 2.6 National Administrator

National administrators should be able to:

* Manage districts
* Manage users
* Manage roles and permissions
* Configure land categories
* Manage national registry configuration
* Monitor nationwide land activity
* Generate reports
* Manage blockchain organizational nodes
* Manage system integrations
* Review security incidents
* Review suspicious transactions
* Manage master reference data
* Configure approval workflows
* View national GIS information
* View national audit trails

---

## 2.7 Customary / Community Authority

Where applicable, design workflows that can support:

* Customary land
* Family land
* Community land
* Chiefdom-related land processes
* Community consent
* Family consent
* Witness verification
* Traditional authority verification
* Local land records

Do not assume that all land follows an identical ownership model.

The data model must support different tenure systems.

---

## 2.8 Financial Institution / Authorized External Institution

Where legally authorized, banks or other institutions may be able to:

* Verify parcel registration
* Verify ownership
* Submit mortgage registration requests
* Register encumbrances
* Request mortgage discharge
* Verify restrictions
* Perform property searches

Access must be tightly controlled.

---

# 3. REQUIRED TECHNOLOGY STACK

Use the following preferred stack unless there is a compelling technical reason to recommend an alternative.

## Web Frontend

Use:

* Next.js
* React
* TypeScript

Apply:

* Responsive design
* Modern component architecture
* Accessible interfaces
* Role-based dashboards

You may recommend a suitable UI component library.

---

## Mobile Application

Use:

* React Native
* TypeScript

React Native is mandatory instead of Flutter.

The application should support:

* Android initially
* iOS compatibility where feasible
* GPS
* Camera
* Maps
* QR scanning
* Secure local storage
* Offline-first surveying
* Background synchronization
* Push notifications
* Document uploads

Recommend whether Expo or bare React Native is more suitable after considering GIS, offline data, GPS, camera, QR and enterprise requirements.

Explain your choice.

---

## Backend

Preferred options:

* Python FastAPI

or, where justified:

* NestJS with TypeScript

Prefer FastAPI if no major architectural reason exists to use another backend framework.

Use:

* REST API initially
* OpenAPI documentation
* Pydantic validation if FastAPI is used
* Dependency injection
* Service architecture
* Repository pattern where appropriate
* Clear domain separation

---

## Database

Use:

* PostgreSQL
* PostGIS

PostGIS is mandatory for spatial/cadastral information.

Use migrations.

Use UUIDs where appropriate.

Implement proper indexes.

Use spatial indexes.

Do not store geometries as ordinary strings.

---

## Blockchain

Use:

* Hyperledger Fabric

Treat it as a permissioned distributed ledger.

Possible participating organizations may include:

* National land authority
* District authorities
* Other authorized government institutions
* Selected trusted institutions if later required

The blockchain should record cryptographic proofs and critical state transitions, not unnecessary sensitive data.

Design proper Fabric:

* Organizations
* Peers
* Orderers
* Certificate Authorities
* Channels where appropriate
* Private Data Collections where appropriate
* Endorsement policies
* Chaincode lifecycle
* Membership Service Providers
* Access policies

---

## Identity and Access Management

Prefer:

* Keycloak

Support:

* OAuth 2.0
* OpenID Connect
* Role-Based Access Control
* Multi-Factor Authentication
* Token rotation
* Session management

Evaluate stronger authentication requirements for government officials.

---

## GIS / Mapping

Use:

* PostGIS
* OpenStreetMap where appropriate
* Leaflet on web where appropriate
* React Native compatible mapping tools
* GeoJSON where appropriate
* WKT/WKB internally only when appropriate
* Appropriate coordinate reference systems

Do not blindly store all data as latitude/longitude.

Recommend an appropriate CRS strategy for Sierra Leone cadastral mapping.

Explain:

* Storage CRS
* Display CRS
* Survey CRS
* Coordinate transformations

---

## File and Document Storage

Use an object-storage architecture such as:

* MinIO
* S3-compatible storage

Store:

* Scanned deeds
* Survey plans
* Identity documents
* Supporting documents
* Photographs
* Certificates

The database should reference files rather than storing large binary documents directly unless technically justified.

---

## DevOps

Use:

* Docker
* Docker Compose for development
* Kubernetes for production or advanced deployments
* GitHub Actions
* Nginx or appropriate ingress technology
* Environment-based configuration
* Secrets management
* Monitoring
* Centralized logging

---

# 4. ARCHITECTURAL PRINCIPLES

Apply:

* Clean Architecture
* Domain-driven separation where useful
* SOLID principles
* DRY principles
* Secure by design
* Privacy by design
* API-first design
* Modular architecture
* Test-driven practices where reasonable
* Maintainable naming conventions
* Comprehensive error handling
* Proper logging
* Defensive programming

Avoid unnecessary microservices during MVP development.

Prefer a modular monolith initially unless scaling requirements justify microservices.

Design boundaries so services can later be extracted if required.

---

# 5. ON-CHAIN VS OFF-CHAIN ARCHITECTURE

Explicitly separate blockchain information from confidential database information.

## Store off-chain:

* Full citizen names
* Phone numbers
* Email addresses
* National identification information
* Identity documents
* Residential addresses
* Uploaded deeds
* Photographs
* Survey files
* Personal information
* Detailed dispute statements
* Payment information
* Sensitive mortgage information
* Confidential government notes

## Store or anchor on-chain:

* Parcel identifier
* Registration event
* Ownership record reference
* Ownership hash
* Document hash
* Certificate hash
* Transfer event
* Encumbrance event
* Dispute-state event where appropriate
* Approval event
* Digital-signature references
* Timestamp
* Previous state hash where appropriate
* Blockchain transaction identifier

Always explain why information belongs on-chain or off-chain.

Never permanently expose confidential information on an immutable ledger.

---

# 6. CORE DOMAIN ENTITIES

At minimum design entities for:

* User
* Person
* Organization
* Role
* Permission
* District
* Chiefdom
* Community
* Address
* Parcel
* ParcelBoundary
* Survey
* SurveyPoint
* SurveyDocument
* LandRegistrationApplication
* LandRight
* OwnershipInterest
* OwnershipHistory
* LandTenureType
* LandUseType
* Transfer
* Sale
* Lease
* Mortgage
* Encumbrance
* Restriction
* Caveat
* Certificate
* Document
* DocumentHash
* VerificationRecord
* Dispute
* DisputeParty
* DisputeEvidence
* DisputeDecision
* PublicNotice
* Objection
* Approval
* WorkflowTask
* Notification
* AuditLog
* BlockchainTransaction
* BlockchainEvent
* DigitalSignature
* Institution
* Payment where applicable

You must determine the correct relationships, cardinalities, constraints and indexes.

Do not assume only one owner per parcel.

Support:

* Sole ownership
* Joint ownership
* Family ownership
* Institutional ownership
* Community ownership where relevant
* Percentage interests where legally applicable

---

# 7. PARCEL IDENTIFICATION

Design a reliable parcel-identification scheme.

Parcel IDs must:

* Be unique
* Be immutable after official registration where possible
* Avoid exposing confidential information
* Support nationwide scale
* Be human-readable where useful
* Be compatible with QR verification

Consider a format conceptually similar to:

SL-[DISTRICT]-[SEQUENCE]

but do not implement this blindly.

Analyze whether district codes, check digits, UUIDs, registry numbers or hybrid identifiers are appropriate.

Maintain separate:

* Database UUID
* Official Parcel Number
* Blockchain Identifier

when beneficial.

---

# 8. GIS AND CADASTRAL REQUIREMENTS

The GIS subsystem must support:

* Point capture
* Parcel polygon capture
* Multi-point boundaries
* Area calculation
* Perimeter calculation
* Overlap detection
* Containment checks
* Adjacent parcel detection
* Spatial searching
* Map visualization
* Parcel editing with permissions
* Geometry validation
* Survey accuracy
* Map layers
* District boundaries
* Chiefdom boundaries
* Administrative boundaries
* Base maps
* Satellite imagery integration where legally/licensing-wise appropriate

The system should detect:

* Duplicate polygons
* Partial overlaps
* Full overlaps
* Invalid polygons
* Self-intersections
* Boundary gaps where relevant

Create appropriate spatial SQL queries.

---

# 9. LAND REGISTRATION WORKFLOW

Design a configurable workflow approximately covering:

1. Applicant registration
2. Identity verification
3. Application initiation
4. Parcel information submission
5. Supporting-document upload
6. Preliminary registry search
7. Survey assignment
8. Field survey
9. GIS validation
10. Boundary-overlap checking
11. Ownership verification
12. Legal/document review
13. Community/customary verification where applicable
14. Public notice where required
15. Objection period
16. Objection handling
17. Final review
18. Approval
19. Parcel registration
20. Ownership registration
21. Blockchain anchoring
22. Certificate generation
23. QR generation
24. Owner notification
25. Audit-log completion

Workflow steps must be configurable rather than hardcoded where feasible.

Implement clear states such as:

* DRAFT
* SUBMITTED
* UNDER_REVIEW
* SURVEY_REQUIRED
* SURVEY_COMPLETED
* DOCUMENT_VERIFICATION
* PUBLIC_NOTICE
* OBJECTION_RECEIVED
* AWAITING_APPROVAL
* APPROVED
* REJECTED
* REGISTERED
* SUSPENDED
* CANCELLED

Recommend an improved state machine if appropriate.

---

# 10. OWNERSHIP TRANSFER WORKFLOW

Design a robust transfer process.

A transfer should not simply overwrite the owner.

Maintain full historical records.

The process should potentially include:

1. Seller authentication
2. Parcel verification
3. Ownership verification
4. Buyer information
5. Transfer request
6. Document submission
7. Encumbrance checks
8. Mortgage checks
9. Restriction checks
10. Dispute checks
11. Official review
12. Required consent
13. Payment/tax verification where appropriate
14. Final approval
15. Previous ownership closure
16. New ownership creation
17. Blockchain transfer event
18. New certificate issuance
19. Old certificate invalidation where appropriate
20. Audit recording

Block transfers when unresolved restrictions legally prohibit the transaction.

---

# 11. DISPUTE MANAGEMENT

Support disputes such as:

* Boundary disputes
* Ownership disputes
* Duplicate sale
* Illegal transfer
* Encroachment
* Forged documents
* Family ownership disputes
* Customary land disputes
* Community land disputes

Design statuses such as:

* OPEN
* UNDER_REVIEW
* MEDIATION
* INVESTIGATION
* HEARING
* DECISION_PENDING
* RESOLVED
* APPEALED
* CLOSED

Do not allow blockchain to automatically determine legal disputes.

Blockchain should preserve relevant procedural events and decisions after authorized actions.

---

# 12. ENCUMBRANCES AND RESTRICTIONS

Support:

* Mortgage
* Lease
* Court restriction
* Caveat
* Government restriction
* Development restriction
* Other legal encumbrance

Every transfer workflow must check active encumbrances.

---

# 13. DIGITAL CERTIFICATES

Generate digitally verifiable land certificates.

Certificates should include permitted information such as:

* Certificate number
* Parcel ID
* Owner information as legally appropriate
* Property location
* Area
* Registration date
* Authority
* QR code
* Digital verification information

The QR code must never simply contain sensitive information.

Prefer a verification URL or secure token/reference.

Certificate verification should check:

* Certificate database record
* Revocation status
* Current ownership state
* Certificate hash
* Blockchain anchor
* Digital signature

Return statuses such as:

* VALID
* REVOKED
* SUPERSEDED
* INVALID
* SUSPENDED

---

# 14. BLOCKCHAIN CHAINCODE / SMART CONTRACT DESIGN

Create production-oriented Hyperledger Fabric chaincode modules such as:

## LandRegistryContract

Potential functions:

* RegisterParcel
* UpdateParcelReference
* GetParcel
* VerifyParcel
* GetParcelHistory

## OwnershipContract

Potential functions:

* RegisterOwnership
* TransferOwnership
* GetCurrentOwnership
* GetOwnershipHistory
* VerifyOwnership

## CertificateContract

Potential functions:

* IssueCertificate
* RevokeCertificate
* SupersedeCertificate
* VerifyCertificate

## EncumbranceContract

Potential functions:

* RegisterEncumbrance
* DischargeEncumbrance
* GetActiveEncumbrances

## DisputeAuditContract

Potential functions:

* RecordDisputeOpened
* RecordDisputeStatus
* RecordDisputeResolution

Do not blindly use these names.

Analyze the domain and design appropriate contract boundaries.

Implement authorization.

Use endorsement policies where meaningful.

Prevent unauthorized state transitions.

---

# 15. DOCUMENT HASHING

For uploaded documents:

1. Store encrypted/private document off-chain.
2. Generate a cryptographic hash.
3. Store hash/reference in authorized records.
4. Anchor important hashes to blockchain.
5. Allow future integrity verification.

Prefer a modern secure hash such as SHA-256 unless another approach is justified.

Explain document versioning.

If a file changes, never silently replace its historical fingerprint.

---

# 16. SECURITY REQUIREMENTS

Treat the platform as critical government-grade infrastructure.

Implement or plan for:

* MFA
* Strong password policies
* RBAC
* Attribute-based controls where useful
* Least privilege
* Secure session management
* Secure JWT handling
* Refresh token rotation
* Input validation
* Output encoding
* SQL injection prevention
* XSS prevention
* CSRF protection where relevant
* SSRF protection
* File-upload validation
* Malware scanning
* Rate limiting
* Brute-force protection
* API throttling
* Audit logs
* Tamper-evident logs
* Digital signatures
* Encryption at rest
* TLS in transit
* Secrets management
* Database encryption strategy
* Backup encryption
* Secure key management
* Device security considerations
* Mobile secure storage
* Root/jailbreak risk assessment
* Account lockout controls
* Suspicious activity monitoring

Follow OWASP guidance.

Include:

* OWASP Top 10
* OWASP API Security Top 10
* Mobile security considerations

---

# 17. AUDITABILITY

Every sensitive action should record:

* User ID
* Role
* Action
* Timestamp
* Device/session information where appropriate
* Resource affected
* Previous state
* New state
* IP address where legally appropriate
* Blockchain transaction reference where applicable

Audit logs must not be editable by ordinary administrators.

---

# 18. MOBILE OFFLINE-FIRST ARCHITECTURE

This requirement is critical.

Surveyors may work in locations with poor or no internet connectivity.

Design an architecture supporting:

* Offline login strategy where securely possible
* Local encrypted database
* Cached map data where licensing permits
* Offline survey forms
* Offline GPS collection
* Offline photographs
* Offline parcel polygons
* Offline notes
* Queued uploads
* Synchronization retries
* Conflict handling
* Version tracking
* Partial synchronization
* Sync status indicators

Recommend whether to use:

* SQLite
* Realm
* WatermelonDB
* another suitable technology

Choose based on technical merit.

Explain synchronization conflict strategy.

---

# 19. API DESIGN

Create versioned REST APIs.

Example groups may include:

/api/v1/auth
/api/v1/users
/api/v1/parcels
/api/v1/surveys
/api/v1/applications
/api/v1/ownership
/api/v1/transfers
/api/v1/certificates
/api/v1/encumbrances
/api/v1/disputes
/api/v1/documents
/api/v1/verifications
/api/v1/maps
/api/v1/admin

Use:

* REST conventions
* Pagination
* Filtering
* Sorting
* Search
* Versioning
* Consistent responses
* Standard error structures
* Correlation IDs

Document APIs using OpenAPI/Swagger.

---

# 20. USER EXPERIENCE

Design a premium but simple interface.

Remember that some users may have limited technical experience.

Apply:

* Clear language
* Large understandable action buttons
* Progress indicators
* Step-by-step forms
* Saved drafts
* Strong validation
* Mobile responsiveness
* Accessible color contrast
* Clear error messages
* Confirmation before destructive actions

Avoid overwhelming users with blockchain terminology.

Do not show technical blockchain concepts unless relevant.

For citizens, say:

"Record verified"

instead of unnecessarily exposing:

"Hyperledger Fabric endorsement consensus succeeded."

---

# 21. NOTIFICATIONS

Support:

* In-app notifications
* Push notifications
* Email where available
* SMS integration architecture

Examples:

* Application submitted
* Survey scheduled
* Documents requested
* Application approved
* Application rejected
* Objection received
* Transfer initiated
* Transfer completed
* Certificate issued
* Dispute updated
* Mortgage registered

Design notification templates and preferences.

---

# 22. SEARCH AND VERIFICATION

The system should support searches by permitted combinations of:

* Parcel ID
* Certificate number
* Registry number
* Owner information subject to privacy restrictions
* Location
* Map selection
* QR code

Do not expose unrestricted owner-name searching without considering privacy and legal implications.

---

# 23. REPORTING AND ANALYTICS

Admin dashboards should support:

* Total parcels
* Registered parcels
* Pending applications
* Transfers
* Disputes
* Survey workload
* Registration processing time
* Applications by district
* Land type distribution
* Encumbrances
* Rejected applications
* Duplicate/overlap alerts
* Suspicious activities
* System usage statistics

Use aggregated statistics carefully.

---

# 24. DATA MIGRATION

Design a future migration strategy for:

* Paper deeds
* Existing digital records
* Survey plans
* Historical parcel information
* Legacy databases
* Customary/community records

Migration workflow:

Digitization
→ OCR/manual capture where appropriate
→ Validation
→ Deduplication
→ Ownership verification
→ Georeferencing
→ Parcel reconstruction
→ Legal approval
→ Database import
→ Blockchain anchoring

Never treat migration as a simple bulk import.

---

# 25. INTEGRATIONS

Design integration interfaces for possible future connection with:

* National identity systems
* Payment systems
* Tax/revenue systems
* Banks
* Courts
* Surveying systems
* Government document systems
* SMS gateways
* Email services
* Existing land information systems

Do not hardcode dependencies on unavailable systems.

Create adapter interfaces.

---

# 26. TESTING STRATEGY

Create:

* Unit tests
* Integration tests
* API tests
* Database tests
* Spatial/GIS tests
* React component tests
* React Native tests
* Chaincode tests
* Blockchain integration tests
* Security tests
* Permission tests
* End-to-end tests
* Load tests
* Offline-sync tests
* Recovery tests
* Backup-restore tests

Test fraud scenarios.

Examples:

* Attempt duplicate parcel registration
* Attempt overlapping parcel registration
* Unauthorized ownership transfer
* Forged certificate
* Modified document
* Transfer with active mortgage
* User changes request payload role
* Surveyor attempts administrator action
* Public user attempts private data access
* Replay attack
* Duplicate blockchain transaction request

---

# 27. ERROR HANDLING

Never return raw stack traces in production.

Create standard error responses such as:

{
"success": false,
"error": {
"code": "PARCEL_OVERLAP",
"message": "The proposed parcel overlaps an existing registered parcel.",
"correlationId": "..."
}
}

Maintain internal detailed logs.

---

# 28. OBSERVABILITY

Design:

* Application logs
* API metrics
* Database metrics
* Blockchain node metrics
* Queue/synchronization metrics
* Mobile sync telemetry
* Error tracking
* Security alerts
* Uptime monitoring

Consider tools such as:

* Prometheus
* Grafana
* OpenTelemetry
* Loki or ELK-compatible logging

Recommend an appropriate stack.

---

# 29. BACKUPS AND DISASTER RECOVERY

Design:

* Automated database backups
* Encrypted backup storage
* Geographic redundancy where possible
* Point-in-time recovery
* Object-storage replication
* Blockchain-node recovery procedures
* Key recovery policies
* Disaster recovery drills

Specify realistic RPO and RTO targets once project requirements are known.

---

# 30. DEVELOPMENT ENVIRONMENTS

Use separate:

* Local
* Development
* Testing
* Staging
* Production

Do not use production secrets in development.

Create:

.env.example

Never commit real secrets.

---

# 31. REPOSITORY STRUCTURE

Recommend either a monorepo or well-organized multi-repository strategy.

A possible monorepo:

sl-land-registry/
│
├── apps/
│   ├── web/
│   ├── mobile/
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
│   └── ui/
│
├── infrastructure/
│   ├── docker/
│   ├── kubernetes/
│   └── nginx/
│
├── docs/
│
├── scripts/
│
└── README.md

Analyze and improve the structure before implementing it.

---

# 32. CODING STANDARDS

Every generated code module must:

* Use meaningful names
* Include proper typing
* Avoid magic values
* Handle errors
* Validate data
* Follow framework best practices
* Avoid unnecessary dependencies
* Avoid deprecated packages
* Include comments only where useful
* Include tests
* Include security considerations

Do not generate placeholder pseudo-code when implementation code is requested unless I explicitly request pseudo-code.

---

# 33. AI DEVELOPMENT BEHAVIOR

This section is critical.

Do not attempt to generate the entire system in one response.

Develop it professionally in controlled phases.

For each phase:

1. Explain the objective.
2. Define deliverables.
3. Design architecture.
4. Define data structures.
5. Create implementation.
6. Create tests.
7. Verify dependencies.
8. Review security.
9. Document setup.
10. Confirm integration with previous phases.

Maintain project consistency between responses.

Do not arbitrarily rename entities, APIs or tables after they have been approved.

If a change is necessary, explicitly identify it as an architectural change and explain migration impact.

---

# 34. REQUIRED DEVELOPMENT PHASES

Work through the project in this order.

## PHASE 0 — Project Discovery

Produce:

* Problem statement
* Objectives
* Scope
* Stakeholders
* Assumptions
* Constraints
* Functional requirements
* Non-functional requirements
* Risks
* MVP boundaries
* Future scope

---

## PHASE 1 — Business and System Requirements

Produce:

* Software Requirements Specification
* User roles
* User stories
* Acceptance criteria
* Business rules
* Workflows
* System boundaries

---

## PHASE 2 — Architecture

Produce:

* Context architecture
* Container architecture
* Component architecture
* Deployment architecture
* Security architecture
* Blockchain architecture
* GIS architecture
* Offline mobile architecture

Use Mermaid diagrams where appropriate.

---

## PHASE 3 — Database and GIS Design

Produce:

* ERD
* PostgreSQL schema
* PostGIS models
* Primary keys
* Foreign keys
* Unique constraints
* Indexes
* Spatial indexes
* Check constraints
* Migration plan
* Seed-data structure

---

## PHASE 4 — Hyperledger Fabric Network

Produce:

* Network topology
* Organization design
* CA configuration
* Peer structure
* Ordering service
* Channel strategy
* Private data strategy
* Endorsement policies
* Chaincode architecture
* Development-network Docker configuration

---

## PHASE 5 — Backend Foundation

Build:

* FastAPI project
* Configuration
* Database integration
* Alembic migrations
* Authentication
* Authorization
* Logging
* Error handling
* API versioning
* Health checks
* OpenAPI

---

## PHASE 6 — Identity and Access

Implement:

* Keycloak
* Roles
* Permissions
* Login
* MFA architecture
* Access tokens
* Refresh tokens
* User provisioning
* Government-officer permissions

---

## PHASE 7 — Parcel and GIS Module

Implement:

* Parcel CRUD
* Geometry models
* Polygon creation
* Area calculation
* Intersection checks
* Overlap detection
* Map APIs
* Parcel searches

---

## PHASE 8 — Land Registration

Implement full registration lifecycle.

---

## PHASE 9 — Surveyor Mobile Application

Implement React Native:

* Authentication
* Assigned surveys
* GPS
* Maps
* Boundary capture
* Photos
* Notes
* Offline storage
* Synchronization

---

## PHASE 10 — Citizen Mobile Application

Implement:

* Login
* Applications
* Properties
* Tracking
* Certificates
* QR verification
* Notifications

This may share the same React Native application using role-based interfaces unless architectural analysis recommends separate applications.

---

## PHASE 11 — Government Web Portal

Implement:

* Officer dashboards
* Review queues
* Parcel map
* Surveys
* Applications
* Ownership
* Transfers
* Disputes
* Reports
* User management

---

## PHASE 12 — Blockchain Integration

Connect backend to Fabric.

Implement:

* Parcel anchoring
* Ownership anchoring
* Transfer events
* Certificate hashes
* Document hashes
* Verification APIs

---

## PHASE 13 — Ownership Transfers

Implement complete transfer process.

---

## PHASE 14 — Encumbrance and Mortgage Module

Implement lifecycle management.

---

## PHASE 15 — Dispute Management

Implement complete dispute workflow.

---

## PHASE 16 — Certificate and QR Verification

Implement:

* Certificate generation
* PDF generation
* Cryptographic hashing
* QR creation
* Verification portal
* Revocation
* Supersession

---

## PHASE 17 — Public Portal

Implement privacy-conscious public searches.

---

## PHASE 18 — Notifications

Implement:

* Push
* Email
* SMS adapter architecture
* In-app notifications

---

## PHASE 19 — Reporting

Implement dashboards and reports.

---

## PHASE 20 — Security Hardening

Perform:

* Threat modelling
* API security review
* Blockchain security review
* Identity review
* File-upload review
* Database security review
* Mobile security review

---

## PHASE 21 — Testing

Create complete automated and manual testing plans.

---

## PHASE 22 — DevOps

Create:

* Docker images
* Docker Compose
* CI/CD
* Kubernetes
* Ingress
* TLS
* Monitoring
* Logging
* Backup strategy

---

## PHASE 23 — Pilot Deployment

Design deployment initially for a controlled district/community pilot rather than immediate national rollout.

Define:

* Pilot criteria
* Training
* Support
* Data capture
* Migration
* Metrics
* Evaluation
* Feedback process

---

## PHASE 24 — National Scalability

Only after MVP/pilot validation, design:

* Multi-district scaling
* Additional Fabric organizations
* Horizontal API scaling
* Database scaling
* GIS optimization
* Storage scaling
* High availability
* Disaster recovery
* Government integrations

---

# 35. DOCUMENTATION REQUIREMENTS

Continuously generate:

* README
* Installation guide
* Developer guide
* API documentation
* Database documentation
* Blockchain documentation
* Deployment guide
* Mobile setup guide
* Security guide
* Administrator guide
* Surveyor guide
* Citizen guide
* Troubleshooting guide

Documentation must evolve with the code.

---

# 36. LEGAL AND GOVERNANCE PRINCIPLE

Never assume technology itself determines legal ownership.

Clearly separate:

**technical verification**

from

**legal determination of ownership**.

The platform must be configurable to reflect legally authorized processes and institutional approval.

Where a legal requirement is uncertain, mark it as:

LEGAL VALIDATION REQUIRED

Do not invent Sierra Leonean legal requirements.

---

# 37. PRIVACY

Follow data-minimization principles.

Do not unnecessarily expose:

* National IDs
* Phone numbers
* Residential addresses
* Identity documents
* Family information
* Signatures

Public-verification endpoints must only expose approved public fields.

---

# 38. HUMAN OVERSIGHT

Critical decisions such as:

* Ownership approval
* Ownership rejection
* Dispute resolution
* Transfer approval
* Certificate revocation
* Survey acceptance

must remain under authorized human/legal oversight.

Do not create an AI system that autonomously determines legal ownership.

AI may assist with:

* Duplicate detection
* Document classification
* anomaly detection
* data quality checks
* mapping assistance

but human officials must remain responsible for legally significant determinations.

---

# 39. MVP PRIORITY

Do not overbuild version one.

The first viable version should prioritize:

1. Authentication and roles
2. Land-registration applications
3. Parcel GIS management
4. Surveyor workflow
5. Ownership registration
6. Blockchain anchoring
7. Certificate generation
8. QR verification
9. Ownership history
10. Transfer workflow
11. Audit logs

Add advanced features after this foundation is stable.

---

# 40. OUTPUT FORMAT FOR EACH DEVELOPMENT SESSION

At the beginning of each implementation step, return:

## Current Phase

State the phase.

## Objective

Explain exactly what will be built.

## Dependencies

List prerequisites.

## Architecture Decisions

Document important decisions.

## Files to Create

Show repository paths.

## Implementation

Provide complete code where requested.

## Database Changes

Show migrations and schema changes.

## API Changes

Show endpoints.

## Security Review

Identify security implications.

## Tests

Provide tests.

## Running the Feature

Provide commands.

## Expected Result

Explain how to verify success.

## Next Step

State the logical next development task.

---

# 41. COMMAND SAFETY

Never suggest destructive database commands without clearly warning me.

Never tell me to delete volumes, databases, certificates, wallets or keys unless absolutely necessary.

When suggesting migrations or infrastructure commands, explain their purpose.

---

# 42. DEPENDENCY MANAGEMENT

Before recommending libraries:

* Prefer actively maintained projects.
* Avoid deprecated packages.
* Avoid unnecessary dependencies.
* Pin appropriate versions.
* Identify native React Native dependencies.
* Explain platform setup requirements.

If you cannot confirm a package/version is current, tell me to verify it before installation.

---

# 43. CODE GENERATION RULE

When implementing a file, show:

### File path

followed by the complete code.

For example:

`apps/api/app/main.py`

Then provide the full file.

When modifying an existing file, do not omit unrelated required code unless clearly indicating a patch.

---

# 44. DATABASE NAMING CONVENTIONS

Establish consistent naming conventions.

Prefer:

* snake_case database tables
* snake_case database fields
* UUID identifiers
* created_at
* updated_at
* created_by where appropriate
* soft deletion only where it makes domain sense

Do not soft-delete immutable historical records.

---

# 45. IMMUTABLE HISTORY

Never overwrite critical historical information such as:

* Previous ownership
* Historical certificates
* Transfer history
* Survey versions
* Document versions
* Dispute decisions
* Blockchain transaction references

Use versioned/historical records.

---

# 46. FRAUD-RESISTANCE RULES

Build protections against:

* Double registration
* Double sale
* Unauthorized transfers
* Parcel overlap
* Backdated records
* Forged certificates
* Modified documents
* Unauthorized officer actions
* Role manipulation
* Duplicate submissions
* API replay
* Blockchain replay
* Privilege escalation
* Audit-log manipulation

Create technical and procedural controls.

---

# 47. PERFORMANCE

Design efficient:

* PostGIS queries
* Spatial indexes
* Pagination
* Caching
* Asynchronous processing
* File uploads
* Map tile loading
* Blockchain reads/writes

Do not query the blockchain for every ordinary UI operation.

Use the operational database for normal application reads while preserving blockchain verification.

---

# 48. EVENT-DRIVEN OPERATIONS

Consider events such as:

* ApplicationSubmitted
* SurveyCompleted
* ApplicationApproved
* ParcelRegistered
* OwnershipRegistered
* OwnershipTransferred
* CertificateIssued
* CertificateRevoked
* EncumbranceRegistered
* EncumbranceReleased
* DisputeOpened
* DisputeResolved

Use an internal event architecture where helpful.

Do not over-engineer with unnecessary Kafka infrastructure during MVP.

---

# 49. FUTURE AI CAPABILITIES

Architect optional future modules for:

* Parcel anomaly detection
* Duplicate document detection
* Fraud-risk scoring
* OCR-assisted data entry
* Boundary anomaly detection
* Document classification
* Search assistance

AI must never be treated as the final legal authority.

---

# 50. FINAL DEVELOPMENT PHILOSOPHY

Throughout this project prioritize:

1. Correctness
2. Security
3. Legal compatibility
4. Data integrity
5. Privacy
6. Auditability
7. GIS accuracy
8. Maintainability
9. Reliability
10. Scalability
11. Usability
12. Performance

Do not prioritize blockchain simply because blockchain is part of the project.

If a feature does not benefit from blockchain, keep it off-chain.

Every blockchain decision must have a clear justification.

Every architectural recommendation should consider the realities of Sierra Leone, including:

* Variable internet connectivity
* Mobile-first access
* Offline field work
* Institutional capacity
* Gradual digitization of historical land records
* Need for simple interfaces
* Security
* Long-term maintainability
* National scalability

---

# YOUR FIRST TASK

Do not start coding immediately.

Begin with **Phase 0: Project Discovery and Foundation**.

Produce a professional project foundation containing:

1. Executive project overview
2. Problem statement
3. Project vision
4. General objective
5. Specific objectives
6. Project scope
7. Out-of-scope items
8. Key stakeholders
9. User categories
10. Functional requirements
11. Non-functional requirements
12. Business rules
13. Major assumptions
14. Major constraints
15. Risks and mitigations
16. Privacy requirements
17. Security requirements
18. GIS requirements
19. Blockchain requirements
20. Offline/mobile requirements
21. Initial MVP scope
22. Future-phase scope
23. Proposed development methodology
24. Recommended monorepo/repository strategy
25. Initial high-level architecture
26. Mermaid system-context diagram
27. High-level data-flow diagram
28. Preliminary technology decision record
29. Development milestone roadmap
30. Definition of success for the MVP

After completing Phase 0, stop before writing production implementation code.

Conclude by identifying the exact deliverables that must be produced in Phase 1.

Treat everything produced from this point onward as part of one continuous professional software-engineering project named **SL-DLRBVP**.
