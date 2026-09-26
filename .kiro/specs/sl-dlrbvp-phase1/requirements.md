# Requirements Document
## Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP)
### Phase 1 — Business and System Requirements (Software Requirements Specification)

---

## Introduction

This document is the Phase 1 Software Requirements Specification (SRS) for the Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP). It expands on the Phase 0 Project Discovery and Foundation document to provide a complete, production-grade specification of all user roles, user stories, acceptance criteria, business rules, system workflows, non-functional requirements, system boundaries, and correctness properties required for the implementation phases that follow.

The SL-DLRBVP is a national digital infrastructure platform for Sierra Leone that combines a GIS-enabled land registry, permissioned blockchain audit layer, mobile offline surveying capability, and a public verification portal. The platform supports and digitizes legally authorized land-registration processes. It does not autonomously determine legal ownership. All legally significant decisions require authorized human approval.

This SRS is the authoritative requirements reference for all subsequent development phases (Phase 3 through Phase 24). Any conflict between this document and Phase 0 requirements shall be resolved in favor of this document, with deviations explicitly documented.

### Traceability Convention

Requirements in this document are numbered using the format **REQ-1.{area}.{number}**, where `{area}` is a two-digit functional area code and `{number}` is a sequential requirement number within that area. Each requirement includes a traceability reference to the relevant Phase 0 requirement(s) where applicable, denoted as *(Phase 0: Req X)*.

### Legal Validation Convention

Where a requirement depends on Sierra Leonean law, regulations, or government policy that has not yet been formally confirmed, the requirement is marked: **LEGAL_VALIDATION_REQUIRED**. These requirements must be validated with appropriate legal and regulatory authorities before implementation.

---

## Glossary

- **SL-DLRBVP**: Sierra Leone Digital Land Registry & Blockchain Verification Platform — the system described in this specification
- **SRS**: Software Requirements Specification — this document
- **Platform**: Refers to the SL-DLRBVP system as a whole
- **Parcel**: A legally defined unit of land with defined boundary, unique identifier, and associated ownership record
- **Parcel_Registry**: The authoritative backend component responsible for storing, managing, and querying parcel records
- **Ownership_Registry**: The backend component responsible for recording and managing all legal ownership interests and their history
- **Certificate_Service**: The backend component responsible for generating, issuing, hashing, and verifying digital land certificates
- **Blockchain_Service**: The Hyperledger Fabric integration component responsible for anchoring cryptographic proofs and critical state transitions to the permissioned ledger
- **Survey_Module**: The mobile and backend component responsible for field survey data capture, processing, validation, and synchronization
- **GIS_Engine**: The PostGIS-powered spatial processing component responsible for geometry storage, spatial queries, overlap detection, and coordinate transformation
- **IAM_Service**: The Keycloak-based Identity and Access Management component responsible for authentication, authorization, roles, and token management
- **Document_Store**: The MinIO-based object storage component for all binary assets — scanned documents, photographs, survey plans, and certificates
- **Verification_Portal**: The public-facing web interface for certificate and parcel status verification, accessible without authentication
- **Workflow_Engine**: The configurable state-machine component managing the lifecycle of land registration applications, transfers, and disputes
- **Audit_Log**: An append-only, tamper-resistant record of all system actions; not modifiable by ordinary administrators
- **Blockchain_Anchor**: A cryptographic hash or event reference stored on the Hyperledger Fabric ledger, pointing to an off-chain record without containing PII
- **On-chain**: Information stored directly on the Hyperledger Fabric distributed ledger
- **Off-chain**: Information stored in the operational PostgreSQL database or MinIO object storage
- **CRS**: Coordinate Reference System — the mathematical system defining how coordinates relate to Earth's surface
- **EPSG:32629**: WGS 84 / UTM Zone 29N — the primary storage CRS for Sierra Leone cadastral data (LEGAL_VALIDATION_REQUIRED for official confirmation)
- **EPSG:4326**: WGS 84 geographic coordinate system — used for all external API responses and display
- **PostGIS**: A spatial extension to PostgreSQL enabling geographic data types, spatial indexing, and spatial query operations
- **Chaincode**: Smart contract code executing on Hyperledger Fabric peers; enforces business rules on the permissioned ledger
- **Encumbrance**: A legal claim, lien, or restriction on a parcel — includes mortgages, caveats, court restrictions, government restrictions, leases, and development restrictions
- **Land_Right**: A legally recognized interest in land such as freehold, leasehold, customary right, or community right
- **Tenure_Type**: The legal classification of how land is held — freehold, leasehold, customary, family, community, or state
- **Transfer**: The process of legally changing the registered ownership of a parcel from one person or entity to another
- **MVP**: Minimum Viable Product — the first deployable version, targeted at a single pilot district
- **PII**: Personally Identifiable Information — names, national IDs, phone numbers, email addresses, residential addresses, identity documents, photographs of individuals
- **RBAC**: Role-Based Access Control — the access control model used throughout the platform
- **MFA**: Multi-Factor Authentication — required for all government officer and institutional accounts
- **TOTP**: Time-based One-Time Password — the preferred MFA mechanism for officer accounts
- **JWT**: JSON Web Token — the access token format issued by the IAM_Service
- **QR_Code**: A machine-readable two-dimensional barcode embedded in certificates, encoding a verification URL token
- **Verification_Token**: A cryptographically random URL-safe token stored in the certificate record and encoded in the QR code
- **Officer**: A Land Registration Officer — authorized to review, approve, and process land registration applications and certificates
- **District_Admin**: A District Land Administrator — authorized to manage district operations, assign cases, and approve higher-level transactions
- **National_Admin**: A National Administrator — holds system-wide configuration and management authority
- **Surveyor**: A licensed field officer who captures GPS coordinates, boundary points, photographs, and survey evidence
- **Citizen**: A registered member of the public with ownership or application interests in the platform
- **Public_User**: An unauthenticated person accessing only the public Verification_Portal
- **Community_Authority**: A customary or community authority — a chiefdom, family head, or traditional authority — involved in traditional land governance workflows
- **Financial_Institution**: A bank or authorized financial institution with restricted access for mortgage and encumbrance operations
- **WatermelonDB**: The offline-capable local database library used in the Survey_Module mobile application
- **SQLCipher**: The encrypted SQLite extension used to protect the local WatermelonDB database on mobile devices
- **Celery**: The Python task queue used for asynchronous background processing (blockchain anchoring, notifications, document hashing)
- **Alembic**: The PostgreSQL schema migration tool used by the backend API
- **Official_Parcel_Number**: The human-readable, immutable parcel reference assigned at registration, in the format SL-{DISTRICT_CODE}-{SEQUENCE}-{CHECK}
- **Blockchain_Identifier**: The on-chain reference for a parcel, derived from the database UUID
- **GeoJSON**: The JSON-based standard format for geographic feature exchange used in all API requests and responses
- **SHA-256**: The cryptographic hash algorithm used for document and certificate integrity verification
- **LEGAL_VALIDATION_REQUIRED**: A marker indicating a requirement that depends on Sierra Leonean law, regulations, or government policy and must be validated before implementation

---

## Section 1: User Role Definitions

### Role 1: Public User

**Description:** An unauthenticated or minimally identified person accessing the public Verification_Portal. Public Users have no account in the system and cannot perform any write operations.

**Responsibilities:**
- Verify the authenticity of a land certificate using a certificate number, QR code, or verification token
- Check whether a parcel exists and its registration status using a parcel identifier
- View publicly approved parcel boundary information on the map
- Check whether a parcel has a publicly disclosable dispute or restriction (LEGAL_VALIDATION_REQUIRED for exact disclosure rules)

**System Access Boundaries:**
- Read-only access to the Verification_Portal only
- No access to citizen PII, ownership details, application records, survey data, audit logs, or administrative functions
- No authentication required; subject to rate limiting

**Authentication/Authorization Requirements:**
- No authentication required
- Rate limiting: 60 requests per minute per IP address enforced at the Nginx ingress layer
- No session token issued

---

### Role 2: Citizen / Landowner

**Description:** A registered individual or entity with ownership or application interests in land parcels tracked by the system. Citizens represent individual landowners, potential landowners, or authorized representatives of landowners.

**Responsibilities:**
- Register an account and complete identity verification
- Initiate and manage land registration applications
- Upload supporting documents for applications
- Track application status and respond to officer information requests
- View owned parcels, ownership certificates, and ownership history
- Initiate and participate in ownership transfer workflows
- Submit and track land disputes
- Download verified certificates
- Manage personal profile and notification preferences

**System Access Boundaries:**
- Full access to own applications, own parcels, own certificates, own disputes, and own notifications
- Read-only access to publicly approved parcel information for other parcels
- No access to other citizens' PII, application details, or confidential records
- No access to officer review queues, administrative functions, or audit logs

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service (Keycloak)
- MFA via TOTP is optional but strongly encouraged; LEGAL_VALIDATION_REQUIRED for whether MFA should be mandatory for citizens
- JWT access tokens with 15-minute TTL; refresh tokens with configurable TTL
- Scoped to own data by application-layer resource ownership checks

---

### Role 3: Surveyor / Field Officer

**Description:** A licensed field officer responsible for capturing GPS boundary data, photographs, and survey evidence in the field. Surveyors frequently work in locations with no internet connectivity and require full offline capability.

**Responsibilities:**
- Receive and manage assigned survey tasks
- Capture GPS coordinates and parcel boundary polygons in the field
- Record photographs, altitude, accuracy metadata, and survey notes
- Calculate and record parcel area and perimeter
- Record adjacent parcels, neighboring owner references, and landmarks
- Digitally sign and submit completed surveys for officer review
- Synchronize offline data when connectivity is restored
- View assigned and completed survey history

**System Access Boundaries:**
- Access to assigned survey tasks only
- No access to application approval workflows, ownership registration, certificate issuance, or administrative functions
- Read-only access to cached parcel boundaries for overlap awareness in the field
- Cannot approve or reject surveys (surveys are submitted to officers for approval)

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service
- MFA via TOTP strongly recommended; LEGAL_VALIDATION_REQUIRED for mandatory MFA enforcement for surveyors
- Offline authentication using securely cached credentials with 24-hour TTL
- Device-bound encrypted credential cache; biometric unlock on mobile

---

### Role 4: Land Registration Officer

**Description:** An authorized government official responsible for reviewing land registration applications, conducting administrative checks, approving or rejecting applications, registering parcels, issuing certificates, and processing encumbrances and transfers.

**Responsibilities:**
- Review submitted land registration applications
- Verify submitted documents and survey information
- Perform ownership and duplicate searches
- Identify and act on parcel overlaps or duplicates
- Request corrections or additional information from citizens
- Approve or reject applications through the defined state machine
- Register parcels, ownership interests, and issue certificates
- Process ownership transfers within authorized scope
- Register and discharge encumbrances
- Open, escalate, and review disputes
- Review complete audit trails for assigned cases

**System Access Boundaries:**
- Access to the full application review queue for the assigned district
- Access to parcel GIS management for the assigned district
- Access to ownership registration and certificate issuance functions
- Access to audit logs for own cases and assigned district records
- No access to system configuration, blockchain node management, or national-level administrative functions

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service
- MFA via TOTP is **mandatory** for all Officer accounts
- Hardware FIDO2 key supported as an alternative to TOTP
- JWT access tokens with 15-minute TTL
- Session activity logging for all authenticated actions

---

### Role 5: District Land Administrator

**Description:** A senior government official responsible for overseeing all land administration operations within an assigned district. District Admins have elevated approval authority and management responsibilities within their district scope.

**Responsibilities:**
- Manage district land registration operations
- Assign cases and survey tasks to Officers and Surveyors
- Approve higher-level transactions requiring district-level authorization
- Review and approve ownership transfers within the district
- Manage and resolve district-level disputes
- Review district performance statistics and generate reports
- View district cadastral maps and audit logs
- Monitor suspicious activity patterns within the district
- Manage district-level user accounts and role assignments

**System Access Boundaries:**
- Full access to all land records, applications, transfers, and disputes within the assigned district
- Access to user management functions for Officers and Surveyors within the district
- Access to district-level audit logs and reports
- No access to records outside the assigned district
- No access to national-level system configuration or blockchain node management

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service
- MFA via TOTP is **mandatory** for all District_Admin accounts
- Hardware FIDO2 key supported as an alternative to TOTP
- JWT access tokens with 15-minute TTL

---

### Role 6: National Administrator

**Description:** A trusted system administrator with full authority over the national platform configuration, user management, blockchain node management, and system-wide oversight.

**Responsibilities:**
- Manage all districts, users, roles, and permissions platform-wide
- Configure land tenure categories, workflow parameters, and master reference data
- Manage Hyperledger Fabric organizational nodes and network configuration
- Monitor nationwide land registration activity and suspicious transactions
- Review national-level audit logs and security incidents
- Configure system integrations and manage adapter settings
- Generate national reports and analytics
- Manage backup, recovery, and system health
- Approve pilot and national deployment readiness

**System Access Boundaries:**
- Full access to all platform functions, records, and configuration
- Access to national-level audit logs including security events
- Access to blockchain node management and chaincode lifecycle management
- Responsibility for secrets management and key rotation procedures

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service
- MFA via TOTP is **mandatory**; hardware FIDO2 key strongly recommended as primary
- JWT access tokens with 15-minute TTL
- All National_Admin actions subject to enhanced audit logging with dual approval for critical configuration changes (LEGAL_VALIDATION_REQUIRED for dual-approval policy)

---

### Role 7: Customary / Community Authority

**Description:** A traditional authority, chiefdom official, family head, or community representative involved in the governance of customary, family, or community land within their jurisdiction.

**Responsibilities:**
- Provide and record community or customary consent for land registration applications
- Verify family or community ownership interests
- Participate as a witness in traditional land conveyances
- Review and confirm customary tenure claims within their jurisdiction
- Record traditional authority endorsements for applicable applications

**System Access Boundaries:**
- Access to applications and parcels within their authorized jurisdiction only
- Consent recording and witness verification functions only
- No access to applications outside their jurisdiction, national configuration, or financial institution functions
- LEGAL_VALIDATION_REQUIRED for exact jurisdictional boundaries and authority scope

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service
- MFA via TOTP recommended; LEGAL_VALIDATION_REQUIRED for mandatory MFA enforcement
- Access scoped to defined chiefdom or community area by application-layer authorization

---

### Role 8: Financial Institution / Authorized External Institution

**Description:** A bank or other legally authorized financial institution with permission to register and discharge mortgages and encumbrances, and to verify parcel ownership for lending purposes.

**Responsibilities:**
- Register mortgage encumbrances on parcels where owner consent has been confirmed
- Request mortgage discharge when a mortgage is settled
- Verify parcel ownership and registration status for lending due diligence
- Query active encumbrances on a parcel
- Receive notifications about encumbrance status changes relevant to active lending relationships

**System Access Boundaries:**
- Access to parcel verification and encumbrance registration/discharge functions only
- Access limited to parcels with active or pending lending relationships
- No access to land registration workflows, ownership transfers, dispute management, or administrative functions
- All access actions subject to audit logging

**Authentication/Authorization Requirements:**
- Username and password authentication via IAM_Service using institutional accounts
- MFA via TOTP is **mandatory** for all Financial_Institution accounts
- Institutional certificate authentication recommended for API-level access (LEGAL_VALIDATION_REQUIRED for regulatory requirements)
- JWT access tokens with 15-minute TTL; institutional API keys for machine-to-machine access where applicable


---

## Requirements

---

## Section 2: Functional Requirements

---

### Functional Area 1: Authentication and Identity (REQ-1.01.x)

*(Phase 0 Traceability: Requirements 4, 17, 26)*

---

#### REQ-1.01.1 — Citizen Account Registration

**User Story:** As a Citizen, I want to register an account on the platform, so that I can submit land registration applications and manage my owned properties.

**Acceptance Criteria:**

1. WHEN a new user submits a registration request with a valid email address, full name, and password meeting the strength policy, THE IAM_Service SHALL create a new Citizen account with an UNVERIFIED status.
2. WHEN a new Citizen account is created, THE IAM_Service SHALL send an email verification link to the registered email address with a time-limited token.
3. WHEN a Citizen clicks the email verification link within the permitted time window, THE IAM_Service SHALL set the account status to VERIFIED and permit login.
4. IF a Citizen attempts to register with an email address already associated with an existing account, THEN THE IAM_Service SHALL return a validation error without revealing whether the email is registered.
5. THE IAM_Service SHALL enforce a minimum password length of 12 characters, requiring at least one uppercase letter, one lowercase letter, one digit, and one special character.
6. THE IAM_Service SHALL prevent a new password from matching any of the previous 10 passwords for that account.
7. WHEN a Citizen account is created, THE Audit_Log SHALL record the creation event including account ID, timestamp, IP address, and registration channel.

---

#### REQ-1.01.2 — Identity Verification

**User Story:** As a Citizen, I want to verify my identity, so that my account is linked to my legal identity and my applications carry appropriate evidentiary weight.

**Acceptance Criteria:**

1. THE IAM_Service SHALL support identity verification by submission of a government-issued identity document reference and personal details for matching. — LEGAL_VALIDATION_REQUIRED for accepted identity document types under Sierra Leonean law
2. WHEN identity verification is submitted, THE SL-DLRBVP SHALL record the verification submission reference and mark the account as IDENTITY_VERIFICATION_PENDING until a National_Admin or authorized verification process confirms the match.
3. THE SL-DLRBVP SHALL NOT store the full national ID number in plain text in the operational database; the national ID reference SHALL be stored in an encrypted form. — LEGAL_VALIDATION_REQUIRED for data protection compliance
4. IF identity verification fails, THEN THE IAM_Service SHALL notify the Citizen with a clear explanation of what information to resubmit and SHALL NOT reveal the specific mismatch detail beyond a general guidance message.
5. WHEN identity verification is confirmed, THE IAM_Service SHALL upgrade the account to IDENTITY_VERIFIED status and record the verification event in the Audit_Log.
6. THE SL-DLRBVP SHALL allow Citizens with UNVERIFIED or IDENTITY_VERIFICATION_PENDING status to initiate draft applications but SHALL require IDENTITY_VERIFIED status before a formal application submission is accepted. — LEGAL_VALIDATION_REQUIRED for minimum identity assurance level required by Sierra Leone land law

---

#### REQ-1.01.3 — Multi-Factor Authentication

**User Story:** As a government Officer, I want MFA enforced on my account, so that my access to sensitive land records is protected even if my password is compromised.

**Acceptance Criteria:**

1. THE IAM_Service SHALL enforce TOTP-based MFA for all Officer, District_Admin, National_Admin, and Financial_Institution accounts; these accounts SHALL NOT be usable for land registry functions without MFA enrollment.
2. THE IAM_Service SHALL support hardware FIDO2 security keys as an alternative to TOTP for Officer, District_Admin, and National_Admin accounts.
3. WHEN an Officer account is created, THE IAM_Service SHALL require TOTP enrollment before the account can be used to perform any land registry operation.
4. THE IAM_Service SHALL support MFA enrollment for Citizen and Surveyor accounts as an opt-in feature, with the platform displaying clear guidance on the security benefit.
5. WHEN a user attempts to authenticate with MFA but fails the TOTP or FIDO2 verification, THE IAM_Service SHALL log the failed attempt and enforce account lockout after 5 consecutive failures within a 10-minute window.
6. THE IAM_Service SHALL provide a secure MFA recovery process using pre-generated recovery codes issued at enrollment; recovery code use SHALL be logged to the Audit_Log and SHALL trigger a prompt to re-enroll MFA.

---

#### REQ-1.01.4 — Login and Session Management

**User Story:** As an authenticated user, I want to log in securely and manage my active session, so that my access is appropriately bounded and sessions can be terminated when needed.

**Acceptance Criteria:**

1. WHEN a user submits valid credentials and completes MFA where required, THE IAM_Service SHALL issue a JWT access token with a 15-minute TTL and a refresh token with a configurable TTL set by role policy.
2. THE IAM_Service SHALL use RS256-signed JWT tokens; the FastAPI backend SHALL validate token signatures using the IAM_Service JWKS endpoint cached with a 5-minute TTL.
3. WHEN an access token expires, THE SL-DLRBVP SHALL require the client to use the refresh token to obtain a new access token without requiring re-authentication.
4. WHEN a user logs out, THE SL-DLRBVP SHALL revoke the active session at the IAM_Service and invalidate the refresh token.
5. WHEN an account exceeds 5 consecutive failed login attempts within a 10-minute window, THE IAM_Service SHALL lock the account for a configurable lockout period and notify the account owner by email.
6. THE SL-DLRBVP SHALL record every successful login, failed login attempt, logout, and session expiry in the Audit_Log.
7. WHILE a user session is active, THE SL-DLRBVP SHALL terminate the session after a configurable period of inactivity, returning the user to the login screen and invalidating the access token.
8. WHEN a National_Admin revokes a user account or session, THE IAM_Service SHALL immediately invalidate all active tokens for that account across all devices.

---

#### REQ-1.01.5 — Password Management

**User Story:** As a user, I want to reset my password securely if I forget it, so that I can regain access to my account without compromising security.

**Acceptance Criteria:**

1. WHEN a user requests a password reset, THE IAM_Service SHALL send a time-limited, single-use reset link to the registered email address.
2. THE IAM_Service SHALL NOT reveal whether an email address is registered when processing a password reset request; the response SHALL be identical for registered and unregistered addresses.
3. WHEN a password reset link is used, THE IAM_Service SHALL require the user to set a new password meeting the strength policy and SHALL invalidate all existing sessions after the reset.
4. THE IAM_Service SHALL enforce a minimum interval between password changes to prevent rapid password cycling. — LEGAL_VALIDATION_REQUIRED for government password policy standards
5. WHEN a user's password is changed, THE Audit_Log SHALL record the change event including account ID, timestamp, and IP address.

---

#### REQ-1.01.6 — OAuth 2.0 / OIDC Token Handling

**User Story:** As the platform's backend API, I want all authentication handled via the IAM_Service OAuth 2.0 / OIDC flows, so that no credentials are stored or validated outside the identity provider.

**Acceptance Criteria:**

1. THE IAM_Service SHALL implement the OAuth 2.0 Authorization Code Flow with PKCE for web application authentication.
2. THE IAM_Service SHALL issue tokens conforming to the OpenID Connect 1.0 specification.
3. THE backend API SHALL extract user roles from the `realm_access.roles` claim in the JWT payload and SHALL NOT perform an additional round-trip to the IAM_Service per request.
4. THE backend API SHALL reject any request on an authenticated endpoint that does not carry a valid, non-expired JWT signed by the IAM_Service.
5. THE SL-DLRBVP SHALL support token refresh using the OAuth 2.0 refresh token grant without re-prompting for credentials.
6. THE IAM_Service SHALL issue separate token scopes for different client types (web application, mobile application, institutional API access).

---

### Functional Area 2: Land Registration Application (REQ-1.02.x)

*(Phase 0 Traceability: Requirements 5, 8, 9)*

---

#### REQ-1.02.1 — Application Initiation

**User Story:** As a Citizen, I want to initiate a land registration application, so that I can begin the formal process of registering ownership of a parcel.

**Acceptance Criteria:**

1. WHEN an authenticated Citizen initiates a land registration application, THE Workflow_Engine SHALL create an application record in DRAFT state with a unique application reference number in a defined format.
2. THE application reference number SHALL be assigned at creation and SHALL NOT change at any subsequent state transition.
3. THE Workflow_Engine SHALL record the initiating Citizen's account ID, creation timestamp, and application type in the application record.
4. WHEN an application is created in DRAFT state, THE SL-DLRBVP SHALL permit the Citizen to save partial data and return to complete the application at a later time.
5. THE Workflow_Engine SHALL auto-save application draft data at a minimum interval of 60 seconds while the form is active, preventing data loss due to connectivity interruption.

---

#### REQ-1.02.2 — Parcel Information Submission

**User Story:** As a Citizen, I want to provide all required information about the parcel I wish to register, so that Officers have sufficient information to review and process my application.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL require the following parcel information fields as mandatory before an application can transition from DRAFT to SUBMITTED: location description, tenure type, land use type, approximate area, claimed ownership basis, and applicant declaration.
2. THE SL-DLRBVP SHALL permit a Citizen to optionally provide GPS coordinates for the parcel location at the application stage, with formal boundary capture handled through the Survey_Module.
3. WHEN a Citizen provides a location description, THE GIS_Engine SHALL display the location on the map interface to allow the Citizen to confirm the general location before submission.
4. THE SL-DLRBVP SHALL validate all text fields against permitted character sets and maximum length constraints before accepting the submission.
5. THE SL-DLRBVP SHALL support the following tenure types: FREEHOLD, LEASEHOLD, CUSTOMARY, FAMILY, COMMUNITY, STATE_GRANT. — LEGAL_VALIDATION_REQUIRED for the complete list of legally recognized tenure types under Sierra Leonean land law

---

#### REQ-1.02.3 — Supporting Document Upload

**User Story:** As a Citizen, I want to upload supporting documents for my application, so that I can provide the evidence required to demonstrate my claim.

**Acceptance Criteria:**

1. THE Document_Store SHALL accept the following document types for land registration applications: government-issued identity documents, proof of purchase or conveyance deed, previous registration certificates, survey plans, witness declarations, community consent letters, court orders, and family tree or lineage documents. — LEGAL_VALIDATION_REQUIRED for the complete list of accepted document types under Sierra Leonean land law
2. THE Document_Store SHALL accept PDF and common image formats (JPEG, PNG, TIFF) for document uploads, with a maximum file size of 10 MB per document.
3. WHEN a document is uploaded, THE Document_Store SHALL compute a SHA-256 hash of the document immediately upon receipt and store the hash alongside the document reference.
4. THE Document_Store SHALL perform malware scanning on all uploaded files before storing them and SHALL reject and discard files that fail malware scanning.
5. WHEN a document is rejected for any reason, THE SL-DLRBVP SHALL return a clear error message indicating the reason without exposing internal implementation details.
6. WHEN a document upload succeeds, THE SL-DLRBVP SHALL return a document reference identifier that the Citizen can use to verify the upload was received.

---

#### REQ-1.02.4 — Application Submission

**User Story:** As a Citizen, I want to formally submit my completed application, so that it enters the officer review queue.

**Acceptance Criteria:**

1. WHEN a Citizen submits a completed application, THE Workflow_Engine SHALL validate that all mandatory fields are complete and at least one supporting document is attached before transitioning the state from DRAFT to SUBMITTED.
2. WHEN an application transitions to SUBMITTED, THE Workflow_Engine SHALL assign a formal submission timestamp and SHALL NOT permit the Citizen to edit the application content after submission without an Officer action returning it for revision.
3. WHEN an application is SUBMITTED, THE SL-DLRBVP SHALL notify the Citizen by in-app notification and email (where an email address is registered) confirming receipt and providing the application reference number.
4. WHEN an application transitions to SUBMITTED, THE SL-DLRBVP SHALL add it to the officer review queue for the relevant district.
5. THE SL-DLRBVP SHALL display a confirmation page summarizing the submitted application and stating the expected next steps and approximate processing timeline. — LEGAL_VALIDATION_REQUIRED for statutory processing timelines

---

#### REQ-1.02.5 — Application Tracking

**User Story:** As a Citizen, I want to track the status of my application at any time, so that I know where it is in the process and what action, if any, is required from me.

**Acceptance Criteria:**

1. WHEN an authenticated Citizen views their application list, THE SL-DLRBVP SHALL display all applications for that Citizen with their current state, reference number, submission date, and last update date.
2. THE SL-DLRBVP SHALL display the current application state using plain language descriptions, not raw state machine codes.
3. WHEN an application is in a state that requires Citizen action, THE SL-DLRBVP SHALL display a clear, actionable prompt identifying what the Citizen must do next.
4. THE SL-DLRBVP SHALL display the application state history to the Citizen, showing each state transition with date, plain language description, and any Officer notes approved for Citizen visibility.
5. THE SL-DLRBVP SHALL NOT expose internal Officer review notes, rejection deliberations, or other non-Citizen-visible information in the Citizen-facing application history.

---

#### REQ-1.02.6 — Officer Assignment and Application Review

**User Story:** As a District_Admin, I want to assign applications to Officers and monitor the review queue, so that cases are distributed appropriately and processed within target timelines.

**Acceptance Criteria:**

1. WHEN an application transitions to SUBMITTED, THE SL-DLRBVP SHALL make the application visible in the unassigned application queue for the relevant district.
2. WHEN a District_Admin assigns an application to an Officer, THE Workflow_Engine SHALL record the assignment with the Officer's account ID and assignment timestamp.
3. WHEN an Officer accepts an application for review, THE Workflow_Engine SHALL transition the application state from SUBMITTED to UNDER_REVIEW.
4. WHEN an application is assigned to an Officer, THE SL-DLRBVP SHALL notify the Officer by in-app notification.
5. THE District_Admin SHALL be able to reassign applications from one Officer to another when workload redistribution is required, with the reassignment recorded in the Audit_Log.
6. THE SL-DLRBVP SHALL display the current assignment, time in current state, and total processing time for each application in the Officer review queue.

---

#### REQ-1.02.7 — Request for Additional Information

**User Story:** As an Officer, I want to request additional information or documents from a Citizen, so that I can complete the review when the submitted documentation is insufficient.

**Acceptance Criteria:**

1. WHEN an Officer determines that additional information is required, THE Workflow_Engine SHALL permit the Officer to record a request for additional information specifying what is needed and by what date.
2. WHEN an additional information request is recorded, THE SL-DLRBVP SHALL notify the Citizen by in-app notification and email (where registered) with the specific information requested and the response deadline.
3. WHEN a Citizen responds to an additional information request, THE SL-DLRBVP SHALL notify the assigned Officer and update the application's last-action timestamp.
4. THE additional information request and all Citizen responses SHALL be recorded immutably in the application history and in the Audit_Log.
5. IF the Citizen does not respond to an additional information request by the specified deadline, THEN THE SL-DLRBVP SHALL alert the assigned Officer and District_Admin. — LEGAL_VALIDATION_REQUIRED for consequences of non-response under Sierra Leonean land administration procedure

---

#### REQ-1.02.8 — Application Approval

**User Story:** As an Officer or District_Admin, I want to approve a land registration application that meets all requirements, so that the parcel can be formally registered.

**Acceptance Criteria:**

1. WHEN an Officer approves an application in AWAITING_APPROVAL state, THE Workflow_Engine SHALL transition the application state to APPROVED.
2. WHEN an application transitions to APPROVED, THE Workflow_Engine SHALL automatically trigger: parcel registration in the Parcel_Registry, ownership registration in the Ownership_Registry, blockchain anchoring via the Blockchain_Service, and certificate generation by the Certificate_Service.
3. WHEN an application is APPROVED, THE SL-DLRBVP SHALL notify the Citizen by in-app notification, email (where registered), and push notification (where mobile device is enrolled).
4. THE Workflow_Engine SHALL enforce that an application may only transition to APPROVED from AWAITING_APPROVAL state; direct approval from other states is not permitted.
5. THE Audit_Log SHALL record the approval action with the approving Officer's account ID, role, timestamp, and the application reference.

---

#### REQ-1.02.9 — Application Rejection

**User Story:** As an Officer, I want to reject an application that cannot be approved, so that the Citizen is informed with a clear reason and can understand their options.

**Acceptance Criteria:**

1. WHEN an Officer rejects an application, THE Workflow_Engine SHALL require the Officer to provide a rejection reason before the state transition is permitted.
2. WHEN an application is REJECTED, THE Workflow_Engine SHALL transition the state to REJECTED and record the rejection reason and the rejecting Officer's account ID.
3. WHEN an application is REJECTED, THE SL-DLRBVP SHALL notify the Citizen by in-app notification and email (where registered) with the rejection reason using plain language.
4. THE Workflow_Engine SHALL allow rejection from the following states: SUBMITTED, UNDER_REVIEW, DOCUMENT_VERIFICATION, and AWAITING_APPROVAL.
5. THE Audit_Log SHALL record all rejection events with full context.
6. WHEN an application is REJECTED, THE SL-DLRBVP SHALL display information about the appeals or resubmission process to the Citizen. — LEGAL_VALIDATION_REQUIRED for the appeals procedure under Sierra Leonean land administration law

---

#### REQ-1.02.10 — Public Notice Period

**User Story:** As an Officer, I want to publish a public notice for qualifying applications, so that affected parties can object before registration is completed.

**Acceptance Criteria:**

1. WHEN an application transitions to DOCUMENT_VERIFICATION and the Officer determines that public notice is required, THE Workflow_Engine SHALL transition the application to PUBLIC_NOTICE state and publish the notice to the Verification_Portal.
2. THE public notice SHALL display only non-PII information: the parcel location description, general area, and tenure type. It SHALL NOT display the applicant's name, national ID, or contact details. — LEGAL_VALIDATION_REQUIRED for required public notice content under Sierra Leonean land law
3. THE Workflow_Engine SHALL prevent the application from transitioning from PUBLIC_NOTICE to AWAITING_APPROVAL until the legally required notice period has elapsed. — LEGAL_VALIDATION_REQUIRED for the notice period duration under Sierra Leonean land law
4. WHEN the notice period expires without objection, THE Workflow_Engine SHALL automatically transition the application to AWAITING_APPROVAL and notify the assigned Officer.
5. IF an objection is lodged during the notice period, THEN THE Workflow_Engine SHALL transition the application to OBJECTION_RECEIVED and assign the objection to the Officer for review.

---

#### REQ-1.02.11 — State Machine Enforcement

**User Story:** As the Workflow_Engine, I want to enforce the application state machine, so that applications can only transition through permitted states in the correct sequence.

**Acceptance Criteria:**

1. THE Workflow_Engine SHALL enforce the following valid application states: DRAFT, SUBMITTED, UNDER_REVIEW, SURVEY_REQUIRED, SURVEY_COMPLETED, DOCUMENT_VERIFICATION, PUBLIC_NOTICE, OBJECTION_RECEIVED, AWAITING_APPROVAL, APPROVED, REJECTED, REGISTERED, SUSPENDED, CANCELLED.
2. THE Workflow_Engine SHALL enforce that each state transition is only executable by the authorized role(s) for that transition.
3. IF an unauthorized state transition is attempted, THEN THE Workflow_Engine SHALL return error code APPLICATION_INVALID_TRANSITION with the current state and attempted transition in the response details, and SHALL log the failed attempt in the Audit_Log.
4. THE Workflow_Engine SHALL enforce that REGISTERED is a terminal state; no further transitions from REGISTERED are permitted except to SUSPENDED by District_Admin or National_Admin action. — LEGAL_VALIDATION_REQUIRED for post-registration modification procedures
5. THE Workflow_Engine SHALL enforce that REJECTED and CANCELLED are terminal states.

---

### Functional Area 3: Survey Management (REQ-1.03.x)

*(Phase 0 Traceability: Requirements 7, 25)*

---

#### REQ-1.03.1 — Survey Assignment

**User Story:** As an Officer or District_Admin, I want to assign survey tasks to Surveyors, so that qualified field officers are dispatched to capture boundary data for pending applications.

**Acceptance Criteria:**

1. WHEN an Officer transitions an application to SURVEY_REQUIRED, THE SL-DLRBVP SHALL create a survey task record linked to the application and make it available for assignment.
2. WHEN a District_Admin or Officer assigns a survey task to a Surveyor, THE SL-DLRBVP SHALL notify the Surveyor by in-app notification and push notification (where mobile device is enrolled).
3. THE survey task record SHALL contain: the application reference, parcel location description, applicant-provided location coordinates (if available), assigned Surveyor account ID, assignment timestamp, and expected completion date.
4. WHEN a survey task is assigned, THE Survey_Module SHALL make it visible in the assigned Surveyor's task list in both online and offline mode (after next sync).
5. THE District_Admin SHALL be able to reassign survey tasks between Surveyors, with the reassignment recorded in the Audit_Log.

---

#### REQ-1.03.2 — Offline GPS Coordinate Capture

**User Story:** As a Surveyor in the field, I want to capture GPS coordinates accurately without an internet connection, so that I can conduct surveys in remote locations where connectivity is unavailable.

**Acceptance Criteria:**

1. THE Survey_Module SHALL support GPS coordinate capture using the device's native GPS hardware, operating fully without network connectivity.
2. THE Survey_Module SHALL display the current GPS coordinates, estimated accuracy in metres, satellite count, and fix quality in real time during coordinate capture.
3. THE Survey_Module SHALL record GPS accuracy metadata alongside each captured coordinate point.
4. THE Survey_Module SHALL support capture of altitude readings where the GPS hardware provides them.
5. WHILE capturing GPS coordinates offline, THE Survey_Module SHALL store all captured points in the encrypted local WatermelonDB database on the device.
6. THE Survey_Module SHALL alert the Surveyor if GPS accuracy exceeds a configurable warning threshold (default: 10 metres) and SHALL prompt the Surveyor to wait for a better fix or to record the reduced-accuracy point with a warning flag.

---

#### REQ-1.03.3 — Parcel Boundary Polygon Capture

**User Story:** As a Surveyor, I want to define a parcel boundary by capturing multiple GPS boundary points, so that the parcel can be represented as a polygon for GIS registration.

**Acceptance Criteria:**

1. THE Survey_Module SHALL support the definition of a parcel boundary polygon by sequential capture of at minimum 3 GPS boundary points (plus implicit closure), with no maximum number of points.
2. THE Survey_Module SHALL display the parcel boundary polygon on the map in real time as boundary points are added.
3. WHEN all boundary points are captured, THE Survey_Module SHALL calculate and display the parcel area in square metres and perimeter in metres using the stored geometry.
4. THE Survey_Module SHALL detect and alert the Surveyor to potential self-intersections in the polygon before submission.
5. THE Survey_Module SHALL allow the Surveyor to delete, move, or re-capture individual boundary points before signing the survey.
6. WHEN a boundary polygon is completed, THE Survey_Module SHALL validate that the polygon is topologically valid (closed, no self-intersections, minimum area) before allowing the Surveyor to sign and submit.

---

#### REQ-1.03.4 — Field Evidence Capture

**User Story:** As a Surveyor, I want to capture photographs, notes, and adjacency information in the field, so that the survey record contains the complete evidential context.

**Acceptance Criteria:**

1. THE Survey_Module SHALL support capture of photographs using the device camera, storing them in the encrypted local database linked to the survey record.
2. THE Survey_Module SHALL capture and record in each photograph's metadata: timestamp, GPS coordinates at time of capture, compass heading if available, and survey task reference.
3. THE Survey_Module SHALL support recording of free-text survey notes of up to 2,000 characters per survey.
4. THE Survey_Module SHALL support recording of adjacent parcel references (by parcel number or description) and neighboring owner references (by name, without storing PII permanently on-chain).
5. THE Survey_Module SHALL support recording of survey equipment type and calibration reference. — LEGAL_VALIDATION_REQUIRED for required equipment documentation under Sierra Leonean surveying regulations
6. THE Survey_Module SHALL support recording of landmark descriptions associated with boundary points.

---

#### REQ-1.03.5 — Survey Digital Signature and Submission

**User Story:** As a Surveyor, I want to digitally sign my completed survey before submission, so that the survey data is cryptographically attributable to me as the licensed surveyor.

**Acceptance Criteria:**

1. WHEN a Surveyor completes a survey, THE Survey_Module SHALL require the Surveyor to apply a digital signature to the survey record before it can be submitted for officer review.
2. THE digital signature SHALL be computed over the survey record hash (including boundary geometry, photographs list hash, notes hash, and survey metadata) using the Surveyor's private key.
3. THE Survey_Module SHALL display a clear summary of all survey data to the Surveyor before the signing step, allowing the Surveyor to confirm the data is correct.
4. WHEN a survey is signed and submitted, THE Survey_Module SHALL queue the submission for synchronization if offline, or transmit immediately if online.
5. THE backend Survey API SHALL verify the digital signature upon receipt and SHALL reject submissions with invalid signatures with error code SURVEY_SIGNATURE_INVALID.
6. WHEN a survey submission is received and validated, THE Workflow_Engine SHALL transition the linked application from SURVEY_REQUIRED to SURVEY_COMPLETED and notify the assigned Officer.

---

#### REQ-1.03.6 — Offline Synchronization

**User Story:** As a Surveyor, I want my offline survey data to synchronize automatically when I reconnect to the network, so that submitted data reaches the backend without requiring manual intervention.

**Acceptance Criteria:**

1. WHEN the Survey_Module detects that network connectivity has been restored, THE Survey_Module SHALL automatically begin background synchronization of all pending survey submissions without requiring manual user action.
2. THE Survey_Module SHALL display the synchronization status in real time: number of items pending, sync in progress indicator, last successful sync timestamp, and sync failure alert with retry option.
3. WHEN a pending survey submission is successfully received by the backend, THE Survey_Module SHALL update the local record status to SYNCED and remove it from the pending queue.
4. IF the backend rejects a survey submission during synchronization due to a validation error, THEN THE Survey_Module SHALL mark the submission as SYNC_FAILED, display the rejection reason to the Surveyor, and retain the data locally for correction and resubmission.
5. THE Survey_Module SHALL retry failed synchronization attempts using an exponential backoff strategy with a configurable maximum retry count.
6. THE Survey_Module SHALL maintain a synchronization log recording each sync attempt, timestamp, result, and any error details.

---

#### REQ-1.03.7 — Synchronization Conflict Resolution

**User Story:** As a Surveyor, I want the system to handle synchronization conflicts gracefully, so that no survey data is silently lost or incorrectly overwritten when server-side records have changed during my offline period.

**Acceptance Criteria:**

1. WHEN a survey submission is received at the backend that conflicts with a server-side record updated during the Surveyor's offline period, THE Survey_Module backend SHALL detect the conflict and respond with a 409 Conflict response.
2. WHEN a geometry conflict is detected (the submitted boundary geometry materially overlaps or conflicts with a boundary registered while the Surveyor was offline), THE Survey_Module SHALL flag the conflict, preserve both the submitted version and the server version locally, notify the Surveyor, and route the conflict to the assigned Officer for manual resolution.
3. WHEN a non-geometry metadata conflict is detected (e.g., survey status has been updated by an Officer), THE Survey_Module SHALL apply a last-server-wins resolution, update the local record to the server state, and notify the Surveyor of the update.
4. THE conflict resolution outcome SHALL be recorded in the Audit_Log with both the submitted version reference and the server version reference.

---

#### REQ-1.03.8 — Survey Review by Officer

**User Story:** As an Officer, I want to review submitted surveys and approve or reject them, so that only validated survey data progresses in the registration workflow.

**Acceptance Criteria:**

1. WHEN a survey submission is received at the backend and passes signature validation, THE SL-DLRBVP SHALL make the survey visible in the assigned Officer's review queue.
2. WHEN an Officer reviews a survey, THE SL-DLRBVP SHALL display: the boundary polygon on the GIS map, all captured photographs, accuracy metadata, survey notes, calculated area and perimeter, and the Surveyor's digital signature status.
3. WHEN an Officer approves a survey, THE Workflow_Engine SHALL transition the application from SURVEY_COMPLETED to DOCUMENT_VERIFICATION and notify the assigned Officer and Citizen.
4. WHEN an Officer rejects a survey, THE Workflow_Engine SHALL transition the application back to SURVEY_REQUIRED, record the rejection reason, and notify the Surveyor and Citizen.
5. THE Audit_Log SHALL record all survey approval and rejection actions.

---

### Functional Area 4: GIS and Parcel Management (REQ-1.04.x)

*(Phase 0 Traceability: Requirements 6, 23)*

---

#### REQ-1.04.1 — Parcel Geometry Storage

**User Story:** As a GIS engineer, I want all parcel geometries stored in PostGIS using a defined coordinate reference system, so that spatial queries are accurate and consistent.

**Acceptance Criteria:**

1. THE GIS_Engine SHALL store all parcel boundary geometries as PostGIS `geometry(Polygon, 32629)` types using EPSG:32629 (WGS 84 / UTM Zone 29N) as the storage CRS. — LEGAL_VALIDATION_REQUIRED for official CRS adopted by the Office of the Surveyor General of Sierra Leone
2. THE GIS_Engine SHALL transform all incoming parcel geometries from EPSG:4326 (GeoJSON format from API clients) to EPSG:32629 at ingestion using `ST_Transform()`.
3. THE GIS_Engine SHALL transform all outgoing parcel geometries from EPSG:32629 to EPSG:4326 for all API responses using `ST_Transform()`.
4. THE GIS_Engine SHALL store parcel area in square metres and perimeter in metres computed in EPSG:32629 projection at the time of geometry creation or update.
5. THE GIS_Engine SHALL create and maintain GiST spatial indexes on all parcel geometry columns.
6. THE GIS_Engine SHALL enforce geometry validity as a PostgreSQL check constraint: polygon closure, absence of self-intersections, minimum 3 boundary points, minimum area of 1 square metre, and SRID = 32629.

---

#### REQ-1.04.2 — Parcel Overlap Detection

**User Story:** As an Officer, I want the system to automatically detect when a proposed parcel boundary overlaps an existing registered parcel, so that duplicate registrations and boundary conflicts are prevented.

**Acceptance Criteria:**

1. WHEN a parcel polygon is submitted for registration, THE GIS_Engine SHALL execute a spatial overlap query against all parcels with status not in (CANCELLED, REJECTED) and SHALL return a list of conflicting parcel identifiers with the overlap area in square metres for each.
2. IF a spatial overlap is detected, THEN THE GIS_Engine SHALL return error code PARCEL_OVERLAP with the conflicting `parcelIds` in the response details.
3. THE overlap detection query SHALL complete within 5 seconds for a parcel database of up to 500,000 registered parcels under normal operating load.
4. THE GIS_Engine SHALL support a configurable minimum overlap area threshold (default: 1 square metre) below which two parcels are not considered to conflict, to accommodate minor GPS accuracy tolerances.
5. THE GIS_Engine SHALL detect both full containment (one parcel entirely within another) and partial boundary overlap.

---

#### REQ-1.04.3 — Parcel Creation and Registration

**User Story:** As an Officer, I want to formally create a parcel record upon application approval, so that the parcel is permanently registered with an immutable identifier.

**Acceptance Criteria:**

1. WHEN a land registration application is APPROVED and the automated registration process executes, THE Parcel_Registry SHALL create a new parcel record with a system UUID, an Official_Parcel_Number, and a Blockchain_Identifier.
2. THE Official_Parcel_Number SHALL follow the format SL-{DISTRICT_CODE}-{SEQUENCE}-{CHECK_CHAR}, where SEQUENCE is a 7-digit zero-padded district-scoped sequence and CHECK_CHAR is a Luhn-style check character. — LEGAL_VALIDATION_REQUIRED for the official parcel numbering scheme adopted by the national land authority
3. THE Official_Parcel_Number SHALL be immutable after the parcel transitions to REGISTERED status.
4. THE Parcel_Registry SHALL store the following fields at creation: system UUID, Official_Parcel_Number, Blockchain_Identifier, boundary geometry (EPSG:32629), area_sqm, perimeter_m, tenure_type, land_use_type, status, district_id, chiefdom_id, geometry_version (initialized to 1), registered_at, registered_by, and created_at.
5. WHEN a parcel is created, THE Parcel_Registry SHALL set its status to REGISTERED and trigger blockchain anchoring via the Blockchain_Service.

---

#### REQ-1.04.4 — Parcel Boundary History

**User Story:** As an Officer, I want all boundary corrections to create a new geometry version rather than overwriting the existing geometry, so that the complete history of boundary changes is preserved.

**Acceptance Criteria:**

1. WHEN an authorized Officer corrects or updates a parcel boundary, THE GIS_Engine SHALL create a new record in the `parcel_geometry_history` table containing the previous boundary geometry, version number, change reason, changed_by, and timestamp.
2. THE Parcel_Registry SHALL increment the `geometry_version` field on the parcel record with each boundary update.
3. THE GIS_Engine SHALL perform overlap detection against the corrected boundary before accepting a boundary update, applying the same rules as for new parcel registration.
4. WHEN a parcel boundary is updated, THE Blockchain_Service SHALL anchor an UpdateParcelReference event with the new geometry hash.
5. THE complete boundary version history SHALL be accessible to Officers and Admins through the parcel detail view.

---

#### REQ-1.04.5 — Parcel Search

**User Story:** As an Officer or Citizen, I want to search for parcels by various criteria, so that I can quickly locate records without knowing the exact identifier.

**Acceptance Criteria:**

1. THE Parcel_Registry SHALL support parcel search by: Official_Parcel_Number (exact match), parcel UUID (exact match), location description (text search), district and chiefdom filter, tenure type filter, land use type filter, and spatial bounding box filter.
2. WHEN a parcel search is performed, THE SL-DLRBVP SHALL return results including: Official_Parcel_Number, status, district, chiefdom, tenure type, area, and registration date.
3. THE Parcel_Registry SHALL NOT expose owner PII in parcel search results accessible to Public_Users; owner information SHALL be accessible only to authenticated authorized roles.
4. ALL parcel search endpoints SHALL support pagination with a default page size of 20 records and a maximum page size of 100 records.
5. WHEN a parcel map is displayed, THE GIS_Engine SHALL support spatial search by bounding box, returning parcel boundaries as GeoJSON feature collections.

---

#### REQ-1.04.6 — Map Visualization

**User Story:** As an Officer or Citizen, I want to view parcels on an interactive map, so that I can visually understand the spatial context of land records.

**Acceptance Criteria:**

1. THE SL-DLRBVP web interface SHALL display an interactive map using Leaflet with OpenStreetMap base tiles.
2. THE GIS_Engine SHALL provide a GeoJSON map endpoint returning parcel boundary polygons for the current map viewport, with status-based color coding.
3. THE GIS_Engine SHALL support display of the following map layers: registered parcels, pending application boundaries (Officers only), district boundaries, chiefdom boundaries, and administrative boundaries.
4. WHEN a user clicks a parcel on the map, THE SL-DLRBVP SHALL display the parcel's Official_Parcel_Number, status, tenure type, area, and registration date — without displaying owner PII to Public_Users.
5. THE GIS_Engine map endpoints SHALL support tile-based loading to maintain map performance at national scale.
6. THE Survey_Module mobile map SHALL use a React Native compatible mapping library and SHALL support display of cached offline map tiles for the assigned survey area.

---

### Functional Area 5: Ownership Registration (REQ-1.05.x)

*(Phase 0 Traceability: Requirement 8)*

---

#### REQ-1.05.1 — Single Owner Registration

**User Story:** As an Officer, I want to register a single individual or entity as the sole owner of a parcel, so that ownership is formally recorded in the registry.

**Acceptance Criteria:**

1. WHEN a parcel registration is approved, THE Ownership_Registry SHALL create an ownership interest record for the registered owner with: ownership_type = SOLE, interest_percentage = 100.0, tenure_type matching the application, effective_date set to the registration date, legal_basis derived from the application documents, and registered_by set to the approving Officer.
2. THE Ownership_Registry SHALL link the ownership interest record to the Person record of the registered owner.
3. THE sum of `interest_percentage` values for all active (non-ended) ownership records for a parcel SHALL equal 100.0 at all times after registration.
4. THE Audit_Log SHALL record all ownership registration events with the registering Officer's ID, timestamp, parcel reference, and owner Person reference.

---

#### REQ-1.05.2 — Joint Ownership Registration

**User Story:** As an Officer, I want to register multiple individuals as joint owners of a parcel with defined percentage interests, so that shared ownership is accurately reflected.

**Acceptance Criteria:**

1. THE Ownership_Registry SHALL support ownership_type values of: SOLE, JOINT, FAMILY, INSTITUTIONAL, and COMMUNITY.
2. WHEN joint ownership is registered, THE Ownership_Registry SHALL create one ownership interest record per co-owner, with the sum of all `interest_percentage` values equaling exactly 100.0.
3. IF the submitted ownership interests do not sum to 100.0, THEN THE Ownership_Registry SHALL reject the registration with error code OWNERSHIP_INTEREST_EXCEEDS_100 (or OWNERSHIP_INTEREST_BELOW_100 as applicable).
4. THE Ownership_Registry SHALL record each co-owner's full name reference, Person ID, interest percentage, and ownership type.
5. WHEN joint ownership is registered, THE Blockchain_Service SHALL anchor an ownership registration event with the parcel identifier, a hash of the combined ownership record, and the registration timestamp.

---

#### REQ-1.05.3 — Ownership History View

**User Story:** As an authorized Officer or the registered Citizen-owner, I want to view the complete ownership history of a parcel, so that the full chain of title is transparent and verifiable.

**Acceptance Criteria:**

1. THE Ownership_Registry SHALL maintain an immutable historical record of all past and present ownership interests for every parcel.
2. WHEN an Officer views a parcel record, THE SL-DLRBVP SHALL display the complete ownership history including: each owner's Person reference, ownership type, interest percentage, effective date, end date, legal basis, and registering Officer reference.
3. WHEN a Citizen views their own parcel, THE SL-DLRBVP SHALL display their own ownership history but SHALL NOT display PII for other previous owners beyond what is legally permissible. — LEGAL_VALIDATION_REQUIRED
4. THE Ownership_Registry SHALL NEVER delete or overwrite historical ownership records; all closed records SHALL remain permanently accessible to authorized users.
5. THE Ownership_Registry SHALL expose the Fabric transaction ID for each anchored ownership event, enabling cross-validation against the blockchain ledger.

---

### Functional Area 6: Ownership Transfer (REQ-1.06.x)

*(Phase 0 Traceability: Requirements 8, 10)*

---

#### REQ-1.06.1 — Transfer Request Initiation

**User Story:** As a Citizen who is the registered owner, I want to initiate an ownership transfer to a named buyer, so that I can formally begin the process of selling or transferring my land.

**Acceptance Criteria:**

1. WHEN an authenticated Citizen initiates a transfer for a parcel on which they are the registered sole owner or a registered co-owner, THE Workflow_Engine SHALL create a transfer request record in DRAFT state.
2. THE transfer request record SHALL capture: the parcel reference, the initiating Citizen's account ID, the intended recipient (buyer) information, the declared transfer type (sale, gift, inheritance, partition), and the transfer request timestamp.
3. WHEN a transfer request is initiated, THE Workflow_Engine SHALL automatically run the encumbrance check and dispute check as described in business rules BR-002 and BR-003 before the transfer request can progress.
4. IF the encumbrance check or dispute check returns a blocking result, THEN THE Workflow_Engine SHALL display the specific blocking reason to the initiating Citizen and SHALL NOT create the transfer record. — LEGAL_VALIDATION_REQUIRED for whether disputes legally block or merely flag transfers
5. THE Workflow_Engine SHALL display a clear confirmation of the transfer details and consequences to the Citizen before the transfer request is formally submitted.

---

#### REQ-1.06.2 — Buyer Information and Consent

**User Story:** As an Officer, I want to capture and verify buyer information and ensure all parties have consented, so that the transfer is legally sound.

**Acceptance Criteria:**

1. THE transfer workflow SHALL capture buyer identity information including full name, national ID reference (encrypted), contact information (encrypted), and authorization documentation.
2. WHEN the transfer involves joint ownership or family ownership, THE Workflow_Engine SHALL require consent from all co-owners or legally required family members before the transfer can progress to Officer review. — LEGAL_VALIDATION_REQUIRED for the consent requirements under Sierra Leonean property law
3. WHEN a Community_Authority consent is required for customary land transfers, THE Workflow_Engine SHALL route a consent request to the appropriate Community_Authority before progression. — LEGAL_VALIDATION_REQUIRED
4. THE consent records (who consented, when, and how) SHALL be stored in the operational database and SHALL be accessible to the reviewing Officer.
5. WHEN all required consents are collected, THE Workflow_Engine SHALL notify the assigned Officer that the transfer is ready for review.

---

#### REQ-1.06.3 — Transfer Approval and Execution

**User Story:** As a District_Admin, I want to approve an ownership transfer after all checks are satisfied, so that ownership formally passes from seller to buyer.

**Acceptance Criteria:**

1. WHEN a District_Admin approves a transfer, THE Workflow_Engine SHALL execute the following steps atomically: close the previous ownership record(s) with an end_date, create the new ownership record(s) for the buyer, trigger a Blockchain_Service TransferOwnership event, revoke the previous certificate and mark it SUPERSEDED, and issue a new certificate for the new owner.
2. THE Ownership_Registry SHALL close the previous ownership record by setting `end_date` to the transfer approval date; the record SHALL remain permanently in the ownership history.
3. THE Blockchain_Service SHALL anchor a TransferOwnership event containing: parcel identifier, hash of the previous ownership record, hash of the new ownership record, transfer event type, approving Officer reference, and timestamp.
4. IF any step in the atomically executed transfer process fails, THEN THE Workflow_Engine SHALL roll back all partial changes and alert the approving Officer and National_Admin; no partial transfer state SHALL persist.
5. WHEN a transfer is executed, THE SL-DLRBVP SHALL notify both the seller and buyer by in-app notification and email (where registered).

---

#### REQ-1.06.4 — Transfer Block Enforcement

**User Story:** As the Workflow_Engine, I want to block transfers that would violate encumbrance or dispute constraints, so that legal protections are enforced automatically.

**Acceptance Criteria:**

1. WHEN a transfer workflow reaches the Officer review stage, THE Workflow_Engine SHALL re-run the encumbrance check and dispute check to ensure no new blocking conditions have arisen since the transfer was initiated.
2. IF a mortgage encumbrance that legally prohibits transfer is active on the parcel, THEN THE Workflow_Engine SHALL block progression to APPROVED and notify the Officer with error code OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE. — LEGAL_VALIDATION_REQUIRED
3. IF an open dispute on the parcel has been flagged as transfer-blocking, THEN THE Workflow_Engine SHALL flag the transfer for mandatory Officer review before progression. — LEGAL_VALIDATION_REQUIRED
4. THE Audit_Log SHALL record every blocked transfer attempt with the blocking reason, parcel reference, and requesting Officer.


---

### Functional Area 7: Digital Certificates and QR Verification (REQ-1.07.x)

*(Phase 0 Traceability: Requirements 11, 13)*

---

#### REQ-1.07.1 — Certificate Generation

**User Story:** As the Certificate_Service, I want to generate a cryptographically signed PDF certificate when a parcel is registered, so that the owner has a verifiable, tamper-evident proof of ownership.

**Acceptance Criteria:**

1. WHEN a land registration application transitions to REGISTERED, THE Certificate_Service SHALL automatically generate a PDF certificate containing: certificate number, Official_Parcel_Number, permitted owner information, property location description, area in square metres, registration date, issuing authority name and seal, QR code, and validity statement.
2. THE Certificate_Service SHALL generate the certificate as a digitally signed PDF using the platform's signing certificate. — LEGAL_VALIDATION_REQUIRED for the legally recognized digital signature standard under Sierra Leonean law
3. THE Certificate_Service SHALL compute a SHA-256 hash of the generated PDF immediately after generation and store the hash in the `certificates` table.
4. WHEN a certificate is generated, THE Certificate_Service SHALL generate a unique, cryptographically random 32-character URL-safe Verification_Token and store it in the `certificates.qr_token` column.
5. THE QR code embedded in the certificate SHALL encode the URL `https://verify.sl-dlr.gov.sl/v/{qr_token}` where `{qr_token}` is the stored Verification_Token; the QR code SHALL NOT encode any PII directly.
6. THE Certificate_Service SHALL trigger blockchain anchoring of the certificate hash via the Blockchain_Service upon certificate generation.
7. THE Certificate_Service SHALL notify the registered owner by in-app notification, email (where registered), and push notification (where mobile enrolled) when the certificate is ready for download.

---

#### REQ-1.07.2 — Certificate Download

**User Story:** As a Citizen who is the registered owner, I want to download my certificate, so that I have a copy of my official proof of ownership.

**Acceptance Criteria:**

1. WHEN an authenticated Citizen requests download of their certificate, THE Certificate_Service SHALL verify that the requesting Citizen is the registered owner of the certificate before returning the file.
2. THE Certificate_Service SHALL serve the certificate PDF via a pre-signed, time-limited download URL resolved through the backend API; direct object storage URLs SHALL NOT be exposed to clients.
3. THE Certificate_Service SHALL verify the SHA-256 hash of the PDF at download time and SHALL alert the National_Admin and log a tamper detection event if the hash does not match the stored value.
4. WHEN a certificate is downloaded, THE Audit_Log SHALL record the download event with the Citizen's account ID, certificate number, and timestamp.
5. THE Certificate_Service SHALL allow a Citizen to download their certificate multiple times; there is no limit on download frequency for the registered owner.

---

#### REQ-1.07.3 — Certificate Verification (Public)

**User Story:** As a Public_User, I want to verify a certificate by QR code or certificate number, so that I can confirm the authenticity of a land certificate presented to me.

**Acceptance Criteria:**

1. THE Verification_Portal SHALL accept certificate verification requests by: QR code scan (resolving the Verification_Token), direct entry of the certificate number, or direct entry of the Verification_Token URL.
2. WHEN a verification request is received, THE Certificate_Service SHALL: look up the certificate record, verify the blockchain anchor, check revocation status, verify the certificate hash, and return one of: VALID, REVOKED, SUPERSEDED, INVALID, or SUSPENDED.
3. WHEN a certificate is VALID, THE Verification_Portal SHALL display: certificate number, parcel Official_Parcel_Number, parcel location description (not full address), area, registration date, and validity status — WITHOUT displaying owner names, national IDs, or contact details.
4. IF a certificate hash verification fails, THEN THE Certificate_Service SHALL return INVALID status, log a tamper detection alert in the Audit_Log with severity CRITICAL, and notify the National_Admin.
5. THE Verification_Portal SHALL complete a verification request within 3 seconds under normal operating load.
6. THE Verification_Portal SHALL apply rate limiting of 60 verification requests per minute per IP address.

---

#### REQ-1.07.4 — Certificate Revocation and Supersession

**User Story:** As a District_Admin, I want to revoke a certificate when the legal basis for it no longer holds, so that invalid certificates cannot be used to misrepresent ownership.

**Acceptance Criteria:**

1. WHEN a District_Admin revokes a certificate, THE Certificate_Service SHALL require a documented revocation reason before completing the revocation.
2. WHEN a certificate is revoked, THE Certificate_Service SHALL: set the certificate status to REVOKED, record the revocation reason and revoking Officer ID, anchor a revocation event to the Blockchain_Service, and notify the registered owner.
3. WHEN a new certificate is issued for the same parcel and owner relationship as part of a valid update (boundary correction, name correction where legally permitted), THE Certificate_Service SHALL automatically mark the previous certificate status as SUPERSEDED before issuing the new certificate.
4. WHEN a transfer is completed and a new certificate is issued for the new owner, THE Certificate_Service SHALL automatically mark the previous owner's certificate as SUPERSEDED.
5. WHEN the Verification_Portal returns REVOKED or SUPERSEDED status, THE SL-DLRBVP SHALL display an explanation appropriate to the status without disclosing confidential revocation details to Public_Users.
6. THE revocation status SHALL be idempotent: once a certificate is marked REVOKED or SUPERSEDED, subsequent verification requests SHALL always return the same status.

---

### Functional Area 8: Encumbrances and Mortgages (REQ-1.08.x)

*(Phase 0 Traceability: Requirement 9, 12)*

---

#### REQ-1.08.1 — Encumbrance Registration

**User Story:** As a Financial_Institution or Officer, I want to register an encumbrance against a parcel, so that the legal claim is formally recorded and enforced in transfer checks.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL support the following encumbrance types: MORTGAGE, LEASE, COURT_RESTRICTION, CAVEAT, GOVERNMENT_RESTRICTION, DEVELOPMENT_RESTRICTION, and OTHER_LEGAL_ENCUMBRANCE. — LEGAL_VALIDATION_REQUIRED for the complete list of recognized encumbrance types under Sierra Leonean law
2. WHEN an encumbrance is registered, THE SL-DLRBVP SHALL record: encumbrance type, parcel reference, holder entity reference (Financial_Institution or government authority), legal reference number, registration date, registered_by, and any expiry date. — LEGAL_VALIDATION_REQUIRED
3. WHEN an encumbrance is registered, THE Blockchain_Service SHALL anchor an encumbrance registration event containing: parcel identifier, encumbrance type, holder entity reference (not holder's PII), registration date hash, and the registering authority reference.
4. WHEN a mortgage encumbrance is registered by a Financial_Institution, THE SL-DLRBVP SHALL require confirmation that owner consent has been obtained and recorded before completing the registration. — LEGAL_VALIDATION_REQUIRED for consent documentation requirements under Sierra Leonean law
5. THE SL-DLRBVP SHALL notify the registered parcel owner when an encumbrance is registered against their parcel, by in-app notification and email (where registered).
6. THE Audit_Log SHALL record all encumbrance registration actions with full context.

---

#### REQ-1.08.2 — Encumbrance Discharge

**User Story:** As a Financial_Institution or Officer, I want to discharge a mortgage encumbrance when it is satisfied, so that the parcel is no longer blocked from transfer by a paid-off mortgage.

**Acceptance Criteria:**

1. WHEN a Financial_Institution or authorized Officer discharges an encumbrance, THE SL-DLRBVP SHALL require supporting discharge documentation or authorization reference before completing the discharge.
2. WHEN an encumbrance is discharged, THE SL-DLRBVP SHALL set the `discharge_date` on the encumbrance record rather than deleting the record; the encumbrance history SHALL remain permanently accessible.
3. WHEN an encumbrance is discharged, THE Blockchain_Service SHALL anchor a discharge event containing: parcel identifier, encumbrance reference, discharge timestamp, and the discharging authority reference.
4. WHEN an encumbrance is discharged, THE SL-DLRBVP SHALL notify the registered parcel owner.
5. THE Audit_Log SHALL record all encumbrance discharge actions.

---

#### REQ-1.08.3 — Active Encumbrance Query

**User Story:** As an Officer, Financial_Institution, or Citizen-owner, I want to query all active encumbrances on a parcel, so that I can understand the full legal status of the parcel before a transaction.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL provide an endpoint for querying all active (non-discharged) encumbrances on a parcel for authorized roles.
2. WHEN an encumbrance query is returned to an authorized Officer, THE SL-DLRBVP SHALL display: encumbrance type, holder entity name, registration date, legal reference, and discharge status for each encumbrance.
3. WHEN an encumbrance query is returned to a Citizen-owner, THE SL-DLRBVP SHALL display encumbrance type, registration date, and status but SHALL apply privacy rules to holder PII details. — LEGAL_VALIDATION_REQUIRED
4. THE SL-DLRBVP SHALL expose the Fabric transaction ID for each anchored encumbrance event, enabling independent blockchain verification.

---

### Functional Area 9: Dispute Management (REQ-1.09.x)

*(Phase 0 Traceability: Requirement 10)*

---

#### REQ-1.09.1 — Dispute Submission

**User Story:** As a Citizen or Community_Authority, I want to submit a land dispute against a parcel, so that the dispute is formally recorded and the parcel is flagged for review.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL support the following dispute types: BOUNDARY_DISPUTE, OWNERSHIP_DISPUTE, DUPLICATE_SALE, ILLEGAL_TRANSFER, ENCROACHMENT, FORGED_DOCUMENTS, FAMILY_OWNERSHIP_DISPUTE, CUSTOMARY_LAND_DISPUTE, and COMMUNITY_LAND_DISPUTE.
2. WHEN a Citizen or Community_Authority submits a dispute, THE Workflow_Engine SHALL create a dispute record with a unique dispute reference number in OPEN state, linked to the disputed parcel.
3. WHEN a dispute record is created, THE Workflow_Engine SHALL flag the parcel as DISPUTED and SHALL enforce transfer checks as defined in REQ-1.06.4.
4. WHEN a dispute is submitted, THE Workflow_Engine SHALL assign it to an Officer review queue and notify the assigned Officer.
5. THE SL-DLRBVP SHALL accept evidence uploads (documents, photographs) for dispute submissions, applying the same document validation rules as REQ-1.02.3.
6. WHEN a dispute is submitted, THE Blockchain_Service SHALL anchor a RecordDisputeOpened event containing: dispute reference, parcel identifier, dispute type, opening timestamp, and submitting authority reference (not PII).

---

#### REQ-1.09.2 — Dispute State Management

**User Story:** As an Officer, I want to manage the lifecycle of a dispute through defined states, so that disputes are processed systematically and parties are kept informed.

**Acceptance Criteria:**

1. THE Workflow_Engine SHALL enforce the following valid dispute states: OPEN, UNDER_REVIEW, MEDIATION, INVESTIGATION, HEARING, DECISION_PENDING, RESOLVED, APPEALED, CLOSED.
2. WHEN a dispute state changes, THE SL-DLRBVP SHALL notify all named dispute parties by in-app notification and email (where registered).
3. WHEN a dispute state changes, THE Audit_Log SHALL record the transition with the Officer's account ID, previous state, new state, and timestamp.
4. THE Workflow_Engine SHALL NOT permit the dispute state to be changed by automated processes; all dispute state transitions SHALL require an authorized human Officer action.
5. IF a dispute is in APPEALED state, THEN THE Workflow_Engine SHALL require District_Admin or National_Admin authorization to transition it to CLOSED. — LEGAL_VALIDATION_REQUIRED for appeals procedures under Sierra Leonean law

---

#### REQ-1.09.3 — Dispute Resolution and Blockchain Recording

**User Story:** As a District_Admin, I want to record a formal dispute resolution decision, so that the outcome is permanently captured and the parcel's disputed status is updated accordingly.

**Acceptance Criteria:**

1. WHEN a District_Admin records a dispute resolution, THE Workflow_Engine SHALL require a resolution decision, the legal basis for the decision, and the authorizing official's reference before transitioning the dispute to RESOLVED.
2. WHEN a dispute is RESOLVED, THE Workflow_Engine SHALL clear the DISPUTED flag on the parcel and re-enable transfer workflows (subject to other checks).
3. WHEN a dispute resolution is recorded, THE Blockchain_Service SHALL anchor a RecordDisputeResolution event containing: dispute reference, parcel identifier, a hash of the resolution decision document, resolution date, and deciding authority reference — without anchoring the full dispute narrative or parties' PII.
4. THE SL-DLRBVP SHALL NEVER permit automated resolution of disputes by any system component; all dispute decisions require authorized human action.
5. THE complete dispute record including all evidence, statements, and decisions SHALL remain permanently accessible to authorized Officers and Admins.

---

### Functional Area 10: Public Verification (REQ-1.10.x)

*(Phase 0 Traceability: Requirements 11, 14)*

---

#### REQ-1.10.1 — Certificate Verification by QR Code

**User Story:** As a Public_User, I want to verify a land certificate by scanning its QR code, so that I can instantly confirm whether the certificate is genuine without needing an account.

**Acceptance Criteria:**

1. WHEN a Public_User scans a QR code from a certificate or navigates to the verification URL embedded in the QR code, THE Verification_Portal SHALL resolve the Verification_Token to the certificate record without requiring authentication.
2. THE Verification_Portal SHALL return the verification status and display permitted public information within 3 seconds.
3. THE Verification_Portal SHALL accept Verification_Token requests via the endpoint `/api/v1/verifications/{token}` and SHALL NOT require any session or authentication header.
4. THE Verification_Portal SHALL return a user-friendly plain language result appropriate to each certificate status (VALID, REVOKED, SUPERSEDED, INVALID, SUSPENDED) without exposing technical codes to Public_Users.

---

#### REQ-1.10.2 — Certificate Verification by Certificate Number

**User Story:** As a Public_User, I want to verify a certificate using its certificate number, so that I can confirm authenticity even without a QR code.

**Acceptance Criteria:**

1. THE Verification_Portal SHALL provide a certificate number search field accepting the certificate number format used by the platform.
2. WHEN a certificate number search returns a result, THE Verification_Portal SHALL display the same public verification information as defined in REQ-1.07.3.
3. THE certificate number search SHALL be rate-limited to 60 requests per minute per IP address to prevent enumeration attacks.
4. IF a certificate number is not found, THE Verification_Portal SHALL return a "certificate not found" message without revealing whether the number format is valid or invalid.

---

#### REQ-1.10.3 — Parcel Status Check

**User Story:** As a Public_User, I want to check whether a parcel is registered and see its basic public information, so that I can verify a parcel's status before entering into a transaction.

**Acceptance Criteria:**

1. THE Verification_Portal SHALL provide a parcel identifier search field accepting the Official_Parcel_Number format.
2. WHEN a parcel status check returns a result, THE Verification_Portal SHALL display: Official_Parcel_Number, registration status, district, area, tenure type, and whether any publicly disclosable disputes or restrictions exist. — LEGAL_VALIDATION_REQUIRED for what parcel information is legally permitted to be publicly disclosed
3. THE Verification_Portal SHALL NOT display owner names, national IDs, contact details, or any other PII in parcel status check results.
4. THE parcel status check endpoint SHALL be rate-limited to 60 requests per minute per IP address.

---

#### REQ-1.10.4 — Public Map View

**User Story:** As a Public_User, I want to view registered parcel boundaries on a public map, so that I can locate and identify parcels by their geographic position.

**Acceptance Criteria:**

1. THE Verification_Portal SHALL provide a public map displaying registered parcel boundaries, district boundaries, chiefdom boundaries, and OpenStreetMap base tiles.
2. WHEN a Public_User clicks a parcel on the public map, THE Verification_Portal SHALL display the parcel's Official_Parcel_Number, tenure type, area, and registration status — without displaying owner information.
3. THE public map tiles SHALL be served from a tile cache with a weekly refresh interval to reduce database load.
4. THE public map endpoint SHALL be rate-limited and SHALL NOT require authentication.

---

### Functional Area 11: Notifications (REQ-1.11.x)

*(Phase 0 Traceability: Requirement 15)*

---

#### REQ-1.11.1 — Notification Event Coverage

**User Story:** As a user of the platform, I want to receive timely notifications about events relevant to my land records, so that I can take action promptly without polling the system.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL generate notifications for the following events: application submitted, survey assigned, survey completed, documents requested, additional information requested, application approved, application rejected, objection received, transfer initiated, transfer completed, certificate issued, dispute opened, dispute state changed, dispute resolved, encumbrance registered, encumbrance discharged, public notice published, and objection period expired.
2. WHEN a notification event is triggered, THE Notification_Service SHALL dispatch notifications asynchronously via the Celery worker service, without blocking the API response.
3. THE SL-DLRBVP SHALL allow authenticated users to configure notification preferences per event type and per channel (in-app, email, push).
4. IF a notification delivery attempt fails, THE Notification_Service SHALL retry with exponential backoff for a configurable maximum of 3 attempts per notification, logging failed deliveries to the Audit_Log.

---

#### REQ-1.11.2 — In-App Notification Center

**User Story:** As a Citizen, I want to view all my notifications in the platform, so that I have a complete record of all platform communications without relying solely on email.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL maintain an in-app notification store in the `notifications` table, recording all notifications sent to a user.
2. WHEN an authenticated user accesses the notification center, THE SL-DLRBVP SHALL display all notifications for that user in reverse chronological order, indicating read/unread status.
3. THE SL-DLRBVP SHALL display an unread notification count badge on the notification center icon.
4. WHEN a user marks a notification as read, THE SL-DLRBVP SHALL update the `is_read` flag immediately.
5. THE SL-DLRBVP SHALL allow users to delete their own in-app notifications; deletion of in-app notifications SHALL NOT delete the underlying Audit_Log entry.

---

#### REQ-1.11.3 — Email Notifications

**User Story:** As a Citizen, I want to receive email notifications for important events, so that I am informed even when I am not actively using the platform.

**Acceptance Criteria:**

1. THE Notification_Service SHALL send email notifications via the configured SMTP/transactional email adapter for events classified as high-priority in the notification configuration.
2. Email notifications SHALL use Jinja2-based templates in the appropriate language. — LEGAL_VALIDATION_REQUIRED for official language(s) for government communications in Sierra Leone
3. Email notifications SHALL NOT contain PII beyond what is necessary to identify the event (e.g., application reference number, parcel number) and SHALL NOT contain full ownership details.
4. THE Notification_Service SHALL include an unsubscribe link in all marketing-category emails; transactional notifications (application status, certificate issuance) SHALL always be delivered regardless of preferences. — LEGAL_VALIDATION_REQUIRED for applicable data protection regulations

---

#### REQ-1.11.4 — Push Notifications (Mobile)

**User Story:** As a mobile user, I want to receive push notifications on my device, so that I am alerted to important events immediately.

**Acceptance Criteria:**

1. THE Notification_Service SHALL support push notification delivery via Firebase Cloud Messaging (FCM) for Android devices.
2. WHEN a user installs the mobile application and grants notification permissions, THE Survey_Module or Citizen mobile application SHALL register the device push token with the backend and associate it with the user's account.
3. THE Notification_Service SHALL send push notifications for the events defined in REQ-1.11.1 where push is included in the user's notification preferences.
4. THE push notification payload SHALL NOT contain PII in the notification title or body; the notification SHALL direct the user to open the application to view details.
5. WHEN a device push token becomes invalid (e.g., app reinstalled), THE Survey_Module SHALL re-register the new token and the backend SHALL deactivate the old token.

---

### Functional Area 12: Administrative Functions (REQ-1.12.x)

*(Phase 0 Traceability: Requirements 4, 17, 22)*

---

#### REQ-1.12.1 — User Management

**User Story:** As a National_Admin, I want to create, manage, and deactivate user accounts, so that the user directory reflects current authorized personnel.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL allow National_Admin to create, view, edit, deactivate, and delete user accounts for all roles.
2. THE SL-DLRBVP SHALL allow District_Admin to create and manage Officer and Surveyor accounts within the assigned district.
3. WHEN a user account is deactivated, THE IAM_Service SHALL immediately invalidate all active sessions for that account.
4. WHEN a user account is deactivated, THE SL-DLRBVP SHALL retain all historical records associated with that account, including Audit_Log entries, application approvals, and survey submissions.
5. THE SL-DLRBVP SHALL enforce that role assignments are recorded in the Audit_Log with the assigning admin's account ID and timestamp.

---

#### REQ-1.12.2 — Audit Log Access and Management

**User Story:** As a National_Admin with audit authority, I want to query and export the audit log, so that I can investigate incidents and satisfy legal reporting requirements.

**Acceptance Criteria:**

1. THE Audit_Log SHALL be queryable by: time range, user account ID, user role, action type, resource type, resource identifier, and IP address.
2. WHEN a National_Admin exports audit log records, THE SL-DLRBVP SHALL generate a signed export file in CSV or PDF format.
3. THE Audit_Log interface SHALL enforce that only National_Admin accounts with the explicit `audit_manager` role can access the audit management interface; standard Officers and District_Admins can view only their own case-related audit records.
4. THE SL-DLRBVP SHALL NEVER permit modification or deletion of audit log records through any application-level interface.
5. THE Audit_Log table SHALL be enforced as append-only at the database level: the application user role SHALL have INSERT and SELECT permissions only; no UPDATE or DELETE is granted.

---

#### REQ-1.12.3 — Suspicious Activity Monitoring

**User Story:** As a District_Admin, I want the system to flag suspicious activity patterns, so that I can investigate potential fraud before it causes harm.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL flag the following patterns as suspicious and generate an alert to the relevant District_Admin or National_Admin: rapid sequential transfers of the same parcel (more than 2 transfers within 30 days), high volumes of applications from a single user (more than 10 within 7 days), repeated duplicate parcel registration attempts, and failed authentication attempts exceeding the lockout threshold.
2. WHEN a suspicious activity alert is generated, THE SL-DLRBVP SHALL record it in the Audit_Log and deliver an in-app notification to the relevant administrator.
3. Suspicious activity alerts SHALL NOT automatically block accounts or transactions; they SHALL require a human administrator to review and take action.
4. THE SL-DLRBVP SHALL NOT apply AI-based fraud scoring in the MVP; rule-based pattern detection as described in REQ-1.12.3.1 is the MVP approach; AI-assisted anomaly detection is deferred to Phase 24.

---

#### REQ-1.12.4 — Workflow Configuration

**User Story:** As a National_Admin, I want to configure workflow parameters without code changes, so that the platform can adapt to legal and procedural changes.

**Acceptance Criteria:**

1. THE Workflow_Engine SHALL support the following configurable parameters: public notice period duration, minimum document count per application type, account lockout threshold, session inactivity timeout per role, notification retry count, and suspicious activity thresholds.
2. WHEN a workflow configuration parameter is changed, THE Audit_Log SHALL record the change with the National_Admin's account ID, the parameter name, the old value, the new value, and the timestamp.
3. THE Workflow_Engine SHALL NOT permit configuration of parameters that would bypass security controls, skip mandatory approval steps, or remove required business rule checks.

---

#### REQ-1.12.5 — System Health Monitoring

**User Story:** As a National_Admin, I want to monitor system health indicators, so that I can identify and respond to infrastructure issues before they affect users.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL expose a `/api/v1/health` endpoint returning: overall status, database connectivity, Redis connectivity, MinIO connectivity, Keycloak connectivity, Fabric peer connectivity, and background worker queue depth.
2. THE SL-DLRBVP SHALL expose a Prometheus metrics endpoint at `/metrics` providing: API request rate, request latency distribution, error rate by endpoint, database query latency, background worker queue depth, and Fabric transaction success/failure rate.
3. THE SL-DLRBVP SHALL configure Grafana dashboards covering all metrics defined in REQ-1.12.5.2.
4. THE SL-DLRBVP SHALL configure alerting rules to notify National_Admin when: API error rate exceeds 1% for 5 minutes, blockchain anchor failure count exceeds 5 in 10 minutes, database connection pool is exhausted, and certificate hash mismatch is detected.

---

#### REQ-1.12.6 — Blockchain Node Management

**User Story:** As a National_Admin, I want to manage Hyperledger Fabric organizational nodes and monitor network health, so that the blockchain audit layer remains operational and correctly configured.

**Acceptance Criteria:**

1. THE SL-DLRBVP admin interface SHALL display the status of all Hyperledger Fabric peers, orderers, and certificate authorities in the network.
2. THE SL-DLRBVP SHALL alert National_Admin when a Fabric peer becomes unreachable or falls behind on block height.
3. THE SL-DLRBVP SHALL support the administration of chaincode lifecycle events (install, approve, commit) through the admin interface or CLI scripts, executed by authorized National_Admin personnel.
4. THE SL-DLRBVP SHALL maintain a configurable blockchain anchor retry queue, with National_Admin able to view all FAILED anchor events, retry them manually, or escalate for investigation.

---

### Functional Area 13: Reporting and Analytics (REQ-1.13.x)

*(Phase 0 Traceability: Requirement 16)*

---

#### REQ-1.13.1 — District-Level Dashboards

**User Story:** As a District_Admin, I want access to a district dashboard showing key registration metrics, so that I can monitor operations and identify bottlenecks.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL provide a district dashboard accessible to District_Admin and Officer roles (Officers see only their own case statistics) displaying: total applications by state, average processing time per state, survey tasks by Surveyor status, active encumbrances, open disputes, and certificates issued in the current period.
2. THE district dashboard SHALL be restricted to data within the District_Admin's assigned district.
3. THE district dashboard SHALL support filtering by date range and application type.

---

#### REQ-1.13.2 — National Dashboard

**User Story:** As a National_Admin, I want a national-level dashboard, so that I can monitor overall platform performance and land registration activity across all districts.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL provide a national dashboard accessible only to National_Admin displaying: total registered parcels, total applications by state across all districts, average processing time nationally, dispute statistics by district, blockchain anchoring success rate, and system health summary.
2. THE national dashboard SHALL support breakdown by district, tenure type, and time period.
3. THE national dashboard SHALL display the Hyperledger Fabric network health summary from the blockchain node management interface.

---

#### REQ-1.13.3 — Report Generation and Export

**User Story:** As a District_Admin or National_Admin, I want to generate and export detailed reports, so that I can fulfill statutory reporting requirements and conduct audits.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL support generation of the following report types: registered parcels report (by district, tenure type, period), pending applications report, transfer history report, dispute summary report, survey workload report, and certificate issuance report.
2. THE SL-DLRBVP SHALL support export of reports in PDF and CSV formats.
3. WHEN a report is generated, THE SL-DLRBVP SHALL include: report generation timestamp, generating user reference, filter criteria applied, and total record count.
4. THE SL-DLRBVP SHALL restrict access to reports containing PII to authorized Officer, District_Admin, and National_Admin roles, and SHALL apply privacy filtering for any report fields that would expose PII to unauthorized roles.
5. ALL report generation actions SHALL be recorded in the Audit_Log.


---

### Functional Area 14: Customary and Community Land (REQ-1.14.x)

*(Phase 0 Traceability: Requirements 3, 4, 8)*

---

#### REQ-1.14.1 — Customary Tenure Registration

**User Story:** As an Officer, I want to register customary land tenure with appropriate community evidence, so that traditional land rights are formally captured in the registry.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL support the following customary and community tenure types as distinct values in the tenure type reference: CUSTOMARY_FREEHOLD, CUSTOMARY_LEASEHOLD, FAMILY_LAND, COMMUNITY_LAND, CHIEFDOM_LAND, and STATE_LAND. — LEGAL_VALIDATION_REQUIRED for the legally recognized tenure classifications under the Sierra Leone Land Commission Act and relevant customary law
2. WHEN a land registration application declares a customary tenure type, THE Workflow_Engine SHALL route the application through the community consent step before AWAITING_APPROVAL can be reached.
3. THE SL-DLRBVP SHALL support recording of multiple community evidence types: witness declarations, community meeting minutes, chiefdom authority letters, family head consents, and court-recognized customary documents. — LEGAL_VALIDATION_REQUIRED
4. THE SL-DLRBVP data model SHALL support multiple simultaneous ownership interest holders for family and community land, with percentage interests or undivided share representation. — LEGAL_VALIDATION_REQUIRED for legal representation of undivided shares

---

#### REQ-1.14.2 — Community Consent Workflow

**User Story:** As a Community_Authority, I want to record my formal consent for a customary land registration within my jurisdiction, so that the registration carries the traditional authority's endorsement.

**Acceptance Criteria:**

1. WHEN an application for customary land requires community consent, THE Workflow_Engine SHALL create a community consent request routed to the Community_Authority account(s) with jurisdiction over the parcel location.
2. WHEN a Community_Authority records consent, THE SL-DLRBVP SHALL capture: the authority's account ID, the type of authority (chiefdom, community, family), the consent decision, date, and any conditions attached to the consent.
3. WHEN consent is recorded, THE SL-DLRBVP SHALL notify the assigned Officer and update the application record.
4. IF a Community_Authority withholds consent, THEN THE Workflow_Engine SHALL notify the assigned Officer and Citizen and SHALL require Officer action (request for additional evidence or rejection) before the application can proceed.
5. THE community consent record SHALL be stored in the operational database and SHALL be presented to the reviewing Officer as part of the application evidence. — LEGAL_VALIDATION_REQUIRED for the legal weight of community authority consent

---

#### REQ-1.14.3 — Traditional Authority Witness Recording

**User Story:** As an Officer, I want to record the witness declaration of a traditional authority in the application record, so that the chain of customary evidence is preserved.

**Acceptance Criteria:**

1. THE SL-DLRBVP SHALL support recording of witness declarations linked to a land registration application, including: witness identity (name, role, chiefdom or community affiliation), declaration date, and declaration content reference.
2. WHEN a witness declaration document is uploaded, THE Document_Store SHALL process it through the standard document hashing and malware scanning pipeline.
3. THE witness declaration records SHALL be permanently retained as part of the immutable application history.

---

### Functional Area 15: Offline Mobile Architecture (REQ-1.15.x)

*(Phase 0 Traceability: Requirement 25)*

---

#### REQ-1.15.1 — Offline Authentication

**User Story:** As a Surveyor in the field without connectivity, I want to log in to the mobile application using cached credentials, so that I can access my assigned work without a network connection.

**Acceptance Criteria:**

1. WHEN a Surveyor successfully authenticates online, THE Survey_Module SHALL cache an encrypted session credential on the device, protected by the device's biometric or PIN lock, with a maximum offline validity period of 24 hours.
2. WHILE the Survey_Module is offline and the cached credential has not expired, THE Survey_Module SHALL permit the Surveyor to log in using biometric unlock or PIN without a network request.
3. WHEN the cached credential TTL expires, THE Survey_Module SHALL require the Surveyor to reconnect to the network and re-authenticate before accessing any new survey tasks or submitting data.
4. THE offline credential cache SHALL be encrypted using AES-256 with a device-bound key managed by the Android Keystore.
5. WHEN a National_Admin revokes a Surveyor's session remotely, THE Survey_Module SHALL detect the revocation at next network connection and invalidate the local credential cache, requiring re-authentication.

---

#### REQ-1.15.2 — Offline Data Storage

**User Story:** As a Surveyor, I want all field-captured data stored securely on my device when offline, so that no data is lost due to connectivity interruption and no unauthorized access is possible from a lost device.

**Acceptance Criteria:**

1. THE Survey_Module SHALL use WatermelonDB as the local offline database on the mobile device, backed by SQLCipher for AES-256 encryption.
2. THE Survey_Module SHALL store the following data types in the encrypted local database: assigned survey tasks, captured GPS boundary points, survey notes, photograph file references, calculated area and perimeter, digital signature data, sync status flags, and cached parcel boundaries for the assigned area.
3. WHEN a device is lost or reported stolen, THE National_Admin SHALL be able to trigger a remote session revocation that invalidates the local credential cache at next network connection.
4. THE Survey_Module SHALL detect root and jailbreak conditions using available device security APIs and SHALL display a warning to the Surveyor and log the detection event to the backend (at next sync) if such a condition is detected.

---

#### REQ-1.15.3 — Offline Map Tile Caching

**User Story:** As a Surveyor, I want to pre-download map tiles for my assigned survey area, so that I can view the map in the field without an internet connection.

**Acceptance Criteria:**

1. THE Survey_Module SHALL support downloading and caching map tiles for a defined bounding box before going into the field.
2. WHEN offline, THE Survey_Module SHALL render the cached map tiles for the assigned survey area without a network request.
3. THE Survey_Module SHALL display a clear indicator showing which areas have cached map coverage and which areas require network access for map display.
4. THE Survey_Module SHALL support rendering of the cached parcel boundary GeoJSON layer over the offline map tiles.
5. THE Survey_Module SHALL enforce a configurable maximum offline tile cache size to prevent excessive device storage consumption.

---

#### REQ-1.15.4 — Background Synchronization

**User Story:** As a Surveyor, I want the mobile application to synchronize data in the background, so that I do not need to manually trigger each sync.

**Acceptance Criteria:**

1. WHEN network connectivity is restored, THE Survey_Module SHALL initiate background synchronization of all pending local data without requiring the application to be in the foreground, on supported Android versions.
2. THE Survey_Module SHALL display a persistent sync status indicator: SYNCED (all data synchronized), PENDING_SYNC (n items awaiting sync), SYNCING (sync in progress), and SYNC_FAILED (sync failed — tap to retry).
3. WHEN background synchronization completes successfully, THE Survey_Module SHALL update the local sync status and display a confirmation notification.
4. THE Survey_Module SHALL use the WatermelonDB `synchronize()` API with the platform's push/pull sync endpoint `/api/v1/surveys/sync`.

---

### Functional Area 16: Document Management (REQ-1.16.x)

*(Phase 0 Traceability: Requirement 13)*

---

#### REQ-1.16.1 — Document Upload and Validation

**User Story:** As a Citizen or Officer, I want to upload documents to the platform securely, so that supporting evidence is available for application review.

**Acceptance Criteria:**

1. THE Document_Store SHALL validate all uploaded files for: permitted MIME type (validated by magic bytes, not file extension), maximum file size of 10 MB per document, maximum total document count per application (configurable, default: 20).
2. THE Document_Store SHALL perform malware scanning using ClamAV on all uploaded files before storage.
3. WHEN a file fails validation or malware scanning, THE Document_Store SHALL return a descriptive error and SHALL NOT store the file; the failed upload attempt SHALL be logged to the Audit_Log.
4. WHEN a file passes all validation, THE Document_Store SHALL: compute SHA-256 hash, encrypt the file, store the encrypted object in MinIO, and create a document record in the operational database.
5. THE MinIO object key for each document SHALL follow the structure: `{entity_type}/{entity_id}/{document_id}_{version}.{ext}`, where entity_type is `applications`, `surveys`, `parcels`, etc.

---

#### REQ-1.16.2 — Document Version History

**User Story:** As an Officer, I want to see all versions of a document that have been uploaded for an application, so that I can track changes and confirm the most current version.

**Acceptance Criteria:**

1. WHEN a document is replaced or updated, THE Document_Store SHALL create a new document record with an incremented `version_number` rather than overwriting the existing record.
2. THE Document_Store SHALL retain all previous document versions permanently; no document version may be deleted through any application-level interface.
3. WHEN an Officer views an application's documents, THE SL-DLRBVP SHALL display all versions of each document type, with the version number, upload timestamp, uploader reference, and SHA-256 hash.
4. THE Document_Store SHALL allow authorized Officers to view and download any version of a document.
5. THE Document_Store SHALL NEVER silently replace a document's stored hash; if a document is updated, a new version with a new hash is created.

---

#### REQ-1.16.3 — Document Integrity Verification

**User Story:** As a National_Admin, I want to verify the integrity of stored documents at any time, so that I can detect unauthorized tampering with uploaded evidence.

**Acceptance Criteria:**

1. THE Document_Store SHALL provide an integrity verification function that retrieves a document from MinIO, computes its SHA-256 hash, and compares the result with the stored hash in the database.
2. IF a hash mismatch is detected during integrity verification, THEN THE Document_Store SHALL: return a DOCUMENT_HASH_MISMATCH error, log a tamper detection alert in the Audit_Log with severity CRITICAL, and notify the National_Admin immediately.
3. THE Document_Store SHALL log the result of every integrity verification check in the Audit_Log.
4. THE SL-DLRBVP SHALL support scheduled automated integrity verification of all documents uploaded within a configurable time window. — LEGAL_VALIDATION_REQUIRED for mandated integrity verification frequency

---

#### REQ-1.16.4 — Blockchain Hash Anchoring for Critical Documents

**User Story:** As the platform, I want to anchor the SHA-256 hash of critical documents to the blockchain, so that the existence and content of those documents at registration time can be independently verified.

**Acceptance Criteria:**

1. THE Document_Store SHALL identify the following document types as "critical" for blockchain hash anchoring: conveyance deeds, survey approval documents, community consent documents, court orders affecting parcels, and issued certificates.
2. WHEN a critical document is uploaded and passes all validation, THE Document_Store SHALL enqueue a blockchain hash anchor task via the Celery worker service.
3. THE Blockchain_Service SHALL submit a DocumentHashAnchor transaction to the Fabric ledger containing: document hash (SHA-256), document type reference, parcel or application reference, upload timestamp, and uploader reference — without the document content.
4. WHEN the blockchain anchor is confirmed, THE Document_Store SHALL update the document record with the Fabric transaction ID.

---

### Functional Area 17: Blockchain Anchoring (REQ-1.17.x)

*(Phase 0 Traceability: Requirement 12, 24)*

---

#### REQ-1.17.1 — Event Anchoring Coverage

**User Story:** As the national land authority, I want all critical system events anchored to the blockchain, so that the audit trail is tamper-evident and verifiable by multiple independent parties.

**Acceptance Criteria:**

1. THE Blockchain_Service SHALL anchor the following event types to Hyperledger Fabric: ParcelRegistered, OwnershipRegistered, OwnershipTransferred, CertificateIssued, CertificateRevoked, CertificateSuperseeded, EncumbranceRegistered, EncumbranceDischarged, DisputeOpened, DisputeResolved, and DocumentHashAnchored.
2. THE Blockchain_Service SHALL store the following on-chain for each event: parcel identifier, event type, cryptographic hash of the relevant off-chain record, timestamp, approving Officer or authority reference (UUID only), and previous-state hash where applicable.
3. THE Blockchain_Service SHALL NEVER store on-chain: full citizen names, national IDs, phone numbers, email addresses, residential addresses, uploaded document content, financial amounts, or dispute narrative text.
4. WHEN the Blockchain_Service successfully submits a transaction, THE Blockchain_Service SHALL record the Fabric transaction ID in the `blockchain_tx_id` column of the relevant operational database record.
5. THE SL-DLRBVP SHALL NOT require a Fabric ledger query for ordinary read operations; the operational database is the primary read source for all non-verification use cases.

---

#### REQ-1.17.2 — Fail-Safe Blockchain Integration

**User Story:** As the platform, I want blockchain anchor failures to be handled gracefully without blocking off-chain operations, so that a blockchain network issue does not prevent legitimate land registrations from completing.

**Acceptance Criteria:**

1. IF the Blockchain_Service fails to submit a transaction, THEN the Blockchain_Service SHALL log the failure in the `blockchain_events` table with status FAILED, retry according to a configurable exponential backoff policy (default: 3 retries with 1-minute, 5-minute, 15-minute intervals), and alert the National_Admin after exhausting retries.
2. THE completion of the off-chain land registration, ownership registration, or certificate issuance SHALL NOT be blocked by a blockchain anchor failure; the off-chain record is authoritative.
3. THE `blockchain_events` table SHALL record all anchor attempts with: event type, parcel reference, payload hash, status, retry count, anchored_at (if successful), and created_at.
4. THE National_Admin SHALL be able to view all FAILED blockchain anchor events, retry them manually, or export them for manual investigation.


---

## Section 3: Business Rules

*(Phase 0 Traceability: Requirements 1–34 Business Rules section)*

The following business rules govern the platform. All rules are enforced at the application service layer and, where applicable, at the database constraint level and blockchain chaincode level.

| Rule ID | Rule Statement | Legal Status | Enforcement Layer |
|---------|---------------|--------------|-------------------|
| BR-001 | A parcel cannot be registered if its boundary geometry overlaps any existing registered parcel beyond the configurable tolerance threshold. | LEGAL_VALIDATION_REQUIRED (tolerance definition) | GIS_Engine, Workflow_Engine, chaincode |
| BR-002 | An ownership transfer cannot proceed to APPROVED if an open dispute on the parcel has been flagged as transfer-blocking by an Officer or District_Admin. | LEGAL_VALIDATION_REQUIRED (whether disputes legally block or merely flag transfers) | Workflow_Engine |
| BR-003 | An ownership transfer cannot proceed to APPROVED if there is an active undischarged mortgage or legal restriction that legally prohibits transfer under applicable law. | LEGAL_VALIDATION_REQUIRED (which encumbrance types legally block transfer) | Workflow_Engine, chaincode (EncumbranceContract) |
| BR-004 | A certificate is automatically superseded when a new certificate is issued for the same parcel as part of a valid ownership transfer or correction; the previous certificate status transitions to SUPERSEDED and cannot revert to VALID. | N/A | Certificate_Service |
| BR-005 | Every application state transition, ownership change, certificate action, encumbrance action, dispute action, and administrative configuration change must be recorded in the Audit_Log with full context. | N/A | Audit_Service (all modules) |
| BR-006 | PII (names, national IDs, phone numbers, email addresses, addresses, identity documents, photographs of individuals) must never be stored on the Hyperledger Fabric blockchain under any circumstances. | N/A | Blockchain_Service (enforced by design and chaincode validation) |
| BR-007 | Blockchain anchor failure must not block the completion of off-chain registration, transfer, or certificate operations; failed anchor events must be queued for retry and flagged for National_Admin attention. | N/A | Blockchain_Service, Celery workers |
| BR-008 | Only Officers, District_Admins, and National_Admins are authorized to approve land registration applications; Citizens, Surveyors, Community_Authorities, and Financial_Institutions cannot approve applications. | N/A | Workflow_Engine, RBAC |
| BR-009 | The land registration state machine must enforce defined valid transitions; any attempt to execute an invalid transition must be rejected with APPLICATION_INVALID_TRANSITION and logged. | N/A | Workflow_Engine |
| BR-010 | A parcel's Official_Parcel_Number is immutable after the parcel status transitions to REGISTERED; no user or admin action may change it after registration. | N/A | Parcel_Registry (database constraint) |
| BR-011 | Historical ownership records must never be overwritten or deleted; all closed ownership interests must remain permanently in the ownership history. | N/A | Ownership_Registry (database constraints, no DELETE permission on ownership_interests) |
| BR-012 | Document hashes must never be silently replaced; if a document is updated, a new version record with a new hash is created; the previous version record is permanently retained. | N/A | Document_Store |
| BR-013 | QR codes embedded in certificates must encode only a verification URL or token; they must not embed owner names, national IDs, or any other PII directly. | N/A | Certificate_Service |
| BR-014 | The Audit_Log table is append-only; no update or delete operation is permitted on audit log records through any application-level interface; database permissions enforce this at the PostgreSQL level. | N/A | Database (permissions), Audit_Service |
| BR-015 | A survey submission must carry a valid digital signature from the submitting Surveyor; the backend must verify the signature and reject submissions with invalid or missing signatures. | LEGAL_VALIDATION_REQUIRED (legal standing of digital signatures under Sierra Leonean law) | Survey_Module backend, Survey API |
| BR-016 | Parcel overlap detection must execute and return a clean result before any land registration application can progress to AWAITING_APPROVAL state; this check cannot be bypassed by any role. | N/A | GIS_Engine, Workflow_Engine |
| BR-017 | Community or customary authority consent must be recorded and confirmed before a customary land registration application can transition to AWAITING_APPROVAL. | LEGAL_VALIDATION_REQUIRED | Workflow_Engine |
| BR-018 | An application that has reached REGISTERED state cannot be moved back to any pre-REGISTERED state through any application workflow; only the special SUSPENDED transition is available post-registration, and it requires District_Admin or National_Admin authority. | LEGAL_VALIDATION_REQUIRED | Workflow_Engine |
| BR-019 | A Financial_Institution may only register a mortgage encumbrance on a parcel where the registered owner has provided documented consent; the consent reference must be recorded at registration. | LEGAL_VALIDATION_REQUIRED | Ownership_Registry, Encumbrance module |
| BR-020 | Ownership transfers create new ownership records; they do not overwrite existing records; the previous ownership record is closed with an end_date and remains permanently in the ownership history. | N/A | Ownership_Registry |
| BR-021 | The system must not determine the legal outcome of any dispute automatically; dispute resolution decisions require authorized human action by an Officer, District_Admin, or National_Admin. | N/A | Workflow_Engine, dispute module |
| BR-022 | A blockchain anchor event must reference only non-PII data: parcel identifiers, event types, cryptographic hashes, timestamps, and Officer/authority UUIDs. | N/A | Blockchain_Service |
| BR-023 | Document integrity verification (hash recomputation and comparison) must be performed at download time for all critical documents and must alert the National_Admin immediately on any mismatch. | N/A | Certificate_Service, Document_Store |
| BR-024 | All authentication events (successful login, failed login, logout, MFA failure, account lockout) must be recorded in the Audit_Log. | N/A | IAM_Service, backend auth middleware |
| BR-025 | Rate limiting must be applied to all public-facing endpoints; the Verification_Portal must enforce 60 requests per minute per IP address. | N/A | Nginx ingress, backend API middleware |
| BR-026 | Survey GPS accuracy metadata must be recorded alongside every captured coordinate point; surveys where all points exceed the warning threshold must be flagged for Officer review. | LEGAL_VALIDATION_REQUIRED (minimum accuracy standards under Sierra Leonean surveying regulations) | Survey_Module |
| BR-027 | The sum of active ownership interest percentages for any parcel must equal exactly 100.0% at all times following any completed ownership registration or transfer; the system must reject registrations that would violate this invariant. | N/A | Ownership_Registry |
| BR-028 | All public notice periods must enforce the legally required minimum duration; the system must not permit early progression from PUBLIC_NOTICE to AWAITING_APPROVAL regardless of officer action. | LEGAL_VALIDATION_REQUIRED | Workflow_Engine |
| BR-029 | Certificate PDF generation must compute and store the SHA-256 hash immediately after generation; the hash must be anchored to the blockchain before the certificate is marked available for download. | N/A | Certificate_Service, Blockchain_Service |
| BR-030 | No stack traces, database error messages, or internal implementation details may appear in API responses in production environments; all errors must be returned in the standard error response format. | N/A | FastAPI exception handlers |

---

## Section 4: System Workflows

### Workflow 1: Complete Land Registration Workflow

The following describes the full lifecycle of a land registration application from citizen initiation to parcel registration and certificate issuance.

| Step | State Entry | Action | Responsible Role | Possible Exit States |
|------|------------|--------|-----------------|----------------------|
| 1 | — | Citizen initiates application | Citizen | → DRAFT |
| 2 | DRAFT | Citizen completes parcel information, uploads documents, declares ownership basis | Citizen | → DRAFT (saved), → SUBMITTED |
| 3 | DRAFT | Citizen reviews and confirms submission declaration | Citizen | → SUBMITTED, → CANCELLED |
| 4 | SUBMITTED | System validates completeness; notifies officer queue | System | → SUBMITTED (pending assignment) |
| 5 | SUBMITTED | District_Admin or Officer assigns application | District_Admin, Officer | → UNDER_REVIEW |
| 6 | UNDER_REVIEW | Officer reviews application, documents, and declared ownership | Officer | → SURVEY_REQUIRED, → DOCUMENT_VERIFICATION, → REJECTED, → SUSPENDED |
| 7 | SURVEY_REQUIRED | Officer assigns survey task to Surveyor | Officer, District_Admin | → SURVEY_REQUIRED (assigned) |
| 8 | SURVEY_REQUIRED | Surveyor completes field survey (offline), captures GPS, photographs, signs, submits | Surveyor | → SURVEY_COMPLETED (on backend receipt) |
| 9 | SURVEY_COMPLETED | Officer reviews survey data, GIS overlap check, photographs | Officer | → DOCUMENT_VERIFICATION (survey accepted), → UNDER_REVIEW (survey rejected) |
| 10 | DOCUMENT_VERIFICATION | Officer conducts document verification, ownership search, duplicate check | Officer | → PUBLIC_NOTICE, → AWAITING_APPROVAL (no notice required), → UNDER_REVIEW (additional docs needed), → REJECTED |
| 11 | PUBLIC_NOTICE | System publishes non-PII notice; notice period timer starts | System (Workflow_Engine) | → OBJECTION_RECEIVED (if objection), → AWAITING_APPROVAL (period expires cleanly) |
| 12 | OBJECTION_RECEIVED | Officer reviews objection, contacts parties if needed | Officer | → UNDER_REVIEW, → AWAITING_APPROVAL (objection dismissed) |
| 13 | AWAITING_APPROVAL | Officer or District_Admin conducts final review | Officer, District_Admin | → APPROVED, → REJECTED |
| 14 | APPROVED | System automatically triggers parcel registration, ownership registration, blockchain anchoring, certificate generation | System | → REGISTERED |
| 15 | REGISTERED | System issues certificate, generates QR code, notifies Citizen | System | — (terminal state) |

**State Transition Authorization Matrix:**

| Transition | Authorized Roles |
|-----------|-----------------|
| DRAFT → SUBMITTED | Citizen |
| DRAFT → CANCELLED | Citizen |
| SUBMITTED → UNDER_REVIEW | Officer, District_Admin |
| SUBMITTED → REJECTED | Officer, District_Admin |
| UNDER_REVIEW → SURVEY_REQUIRED | Officer, District_Admin |
| UNDER_REVIEW → DOCUMENT_VERIFICATION | Officer |
| UNDER_REVIEW → REJECTED | Officer, District_Admin |
| UNDER_REVIEW → SUSPENDED | District_Admin, National_Admin |
| SURVEY_REQUIRED → SURVEY_COMPLETED | System (on backend survey receipt) |
| SURVEY_COMPLETED → DOCUMENT_VERIFICATION | Officer (survey approved) |
| SURVEY_COMPLETED → UNDER_REVIEW | Officer (survey rejected) |
| DOCUMENT_VERIFICATION → PUBLIC_NOTICE | Officer |
| DOCUMENT_VERIFICATION → AWAITING_APPROVAL | Officer |
| DOCUMENT_VERIFICATION → UNDER_REVIEW | Officer |
| DOCUMENT_VERIFICATION → REJECTED | Officer, District_Admin |
| PUBLIC_NOTICE → OBJECTION_RECEIVED | System (on objection receipt) |
| PUBLIC_NOTICE → AWAITING_APPROVAL | System (notice period expires) |
| OBJECTION_RECEIVED → UNDER_REVIEW | Officer |
| OBJECTION_RECEIVED → AWAITING_APPROVAL | Officer (objection dismissed) |
| AWAITING_APPROVAL → APPROVED | Officer, District_Admin |
| AWAITING_APPROVAL → REJECTED | Officer, District_Admin |
| APPROVED → REGISTERED | System |
| REGISTERED → SUSPENDED | District_Admin, National_Admin |
| SUSPENDED → UNDER_REVIEW | District_Admin, National_Admin |
| SUSPENDED → CANCELLED | District_Admin, National_Admin |

---

### Workflow 2: Ownership Transfer Workflow

| Step | Action | Responsible Role | Entry Condition | Exit Condition |
|------|--------|-----------------|----------------|---------------|
| 1 | Seller authenticates and initiates transfer request | Citizen (seller) | Seller is registered owner | Transfer request DRAFT created |
| 2 | System runs automatic encumbrance and dispute checks | System | Transfer request created | Blocking check → request blocked with reason; clean → proceed |
| 3 | Seller enters buyer information | Citizen (seller) | No blocking encumbrances | Buyer information recorded |
| 4 | Transfer documents submitted by seller | Citizen (seller) | Buyer information captured | Documents uploaded and hashed |
| 5 | Multi-party consent collected (joint/family ownership) | Co-owners, Community_Authority (where applicable) | Transfer initiated | All required consents recorded |
| 6 | Transfer routed to Officer for review | System | Consents complete | Officer review queue |
| 7 | Officer reviews transfer documentation | Officer | In Officer queue | Officer decision |
| 8 | System re-runs encumbrance and dispute checks at review | System | Officer begins review | Clean → proceed; blocked → Officer notified |
| 9 | Tax/payment verification (where applicable) | System, Officer | Documents verified | LEGAL_VALIDATION_REQUIRED |
| 10 | District_Admin final approval | District_Admin | Officer recommends approval | Approved or Rejected |
| 11 | System closes previous ownership record with end_date | System | District_Admin approves | Previous ownership record closed |
| 12 | System creates new ownership record for buyer | System | Previous record closed | New ownership record active |
| 13 | Blockchain TransferOwnership event anchored | Blockchain_Service | New record created | Fabric transaction ID recorded |
| 14 | Previous certificate marked SUPERSEDED | Certificate_Service | Blockchain anchor confirmed | Previous cert SUPERSEDED |
| 15 | New certificate generated for new owner | Certificate_Service | Previous cert superseded | New certificate ACTIVE |
| 16 | New certificate hash anchored to blockchain | Blockchain_Service | New cert generated | Cert hash anchored |
| 17 | Seller and buyer notified | Notification_Service | Transfer complete | Parties notified |
| 18 | Audit_Log entries completed | Audit_Service | All steps complete | Full audit trail recorded |

**Atomicity requirement:** Steps 11–16 must execute atomically. If any step fails, all partial changes must be rolled back and the District_Admin alerted.

---

### Workflow 3: Survey Workflow

| Step | Action | Responsible Role | Notes |
|------|--------|-----------------|-------|
| 1 | Officer transitions application to SURVEY_REQUIRED | Officer | Creates survey task record |
| 2 | Survey task assigned to Surveyor | District_Admin, Officer | Surveyor notified |
| 3 | Surveyor views assigned task (online or offline) | Surveyor | Task available on device after sync |
| 4 | Surveyor travels to site (may lose connectivity) | Surveyor | Offline mode activates |
| 5 | Surveyor captures GPS boundary points one by one | Surveyor | All stored in WatermelonDB |
| 6 | Survey_Module calculates polygon, displays area/perimeter | System | Real-time calculation |
| 7 | Surveyor captures photographs, notes, adjacency info | Surveyor | Stored encrypted locally |
| 8 | Survey_Module validates polygon (closure, self-intersections) | System | Alerts Surveyor to issues |
| 9 | Surveyor reviews and confirms survey summary | Surveyor | Final check before signing |
| 10 | Surveyor digitally signs survey | Surveyor | Signature over survey hash |
| 11 | Survey_Module queues submission (or submits immediately if online) | System | Background sync on reconnect |
| 12 | Backend receives submission, verifies digital signature | Backend Survey API | Rejects if invalid signature |
| 13 | Backend runs GIS validation and overlap detection | GIS_Engine | Flags conflicts |
| 14 | Application transitions SURVEY_REQUIRED → SURVEY_COMPLETED | Workflow_Engine | Officer notified |
| 15 | Officer reviews survey in web portal | Officer | Full GIS map, photos, notes |
| 16 | Officer approves or rejects survey | Officer | Approve → DOCUMENT_VERIFICATION; Reject → UNDER_REVIEW |

---

### Workflow 4: Dispute Management Workflow

| Step | State | Action | Responsible Role |
|------|-------|--------|-----------------|
| 1 | OPEN | Citizen or Community_Authority submits dispute with evidence | Citizen, Community_Authority |
| 2 | OPEN | System creates dispute record, flags parcel, notifies Officer queue | System |
| 3 | OPEN → UNDER_REVIEW | Officer accepts dispute for review | Officer |
| 4 | UNDER_REVIEW | Officer reviews evidence, contacts parties if needed | Officer |
| 5 | UNDER_REVIEW → MEDIATION | Officer determines mediation appropriate | Officer, District_Admin |
| 6 | MEDIATION | Mediation process conducted (outside platform; outcome recorded) | District_Admin |
| 7 | MEDIATION → INVESTIGATION | Investigation required | District_Admin |
| 8 | INVESTIGATION → HEARING | Formal hearing required | District_Admin |
| 9 | HEARING → DECISION_PENDING | Hearing complete, decision being formalized | District_Admin |
| 10 | DECISION_PENDING → RESOLVED | District_Admin records formal resolution with decision hash | District_Admin |
| 11 | RESOLVED | Blockchain anchors dispute resolution event | Blockchain_Service |
| 12 | RESOLVED | Parcel DISPUTED flag cleared if no other open disputes | System |
| 13 | RESOLVED → APPEALED | Party lodges appeal | Citizen, Community_Authority |
| 14 | APPEALED → CLOSED | Appeal resolved; National_Admin closes | National_Admin |

---

### Workflow 5: Certificate Issuance and Verification Workflow

| Step | Action | Component |
|------|--------|-----------|
| 1 | Application transitions to APPROVED | Workflow_Engine |
| 2 | Certificate_Service generates PDF certificate with all required fields | Certificate_Service |
| 3 | Certificate_Service signs PDF with platform signing key | Certificate_Service |
| 4 | Certificate_Service computes SHA-256 hash of PDF | Certificate_Service |
| 5 | Certificate_Service generates 32-character random Verification_Token | Certificate_Service |
| 6 | Certificate_Service embeds QR code with verification URL | Certificate_Service |
| 7 | Certificate record saved: certificate_number, parcel_id, sha256_hash, qr_token, issued_by, issued_at | Parcel_Registry |
| 8 | Blockchain_Service anchors IssueCertificate event with cert hash | Blockchain_Service |
| 9 | Owner notified; certificate available for download | Notification_Service |
| 10 | Public verification: QR scan resolves Verification_Token → lookup → status check | Verification_Portal |
| 11 | Certificate_Service verifies: DB record, hash integrity, blockchain anchor, revocation status | Certificate_Service |
| 12 | Verification result returned: VALID / REVOKED / SUPERSEDED / INVALID / SUSPENDED | Verification_Portal |

---

### Workflow 6: Mortgage/Encumbrance Registration Workflow

| Step | Action | Responsible Role |
|------|--------|-----------------|
| 1 | Financial_Institution or Officer initiates encumbrance registration | Financial_Institution, Officer |
| 2 | Owner consent confirmation provided and recorded | Financial_Institution, Officer |
| 3 | Encumbrance record created: type, holder, legal reference, registration date | System |
| 4 | Blockchain_Service anchors RegisterEncumbrance event | Blockchain_Service |
| 5 | Owner notified of encumbrance registration | Notification_Service |
| 6 | Transfer checks now include this encumbrance for all subsequent transfer requests | Workflow_Engine |
| 7 | Financial_Institution submits discharge request with documentation | Financial_Institution |
| 8 | Officer verifies discharge documentation | Officer |
| 9 | Encumbrance record updated: discharge_date set | System |
| 10 | Blockchain_Service anchors DischargeEncumbrance event | Blockchain_Service |
| 11 | Owner notified of encumbrance discharge | Notification_Service |

---

### Workflow 7: Public Verification Workflow

| Step | Action |
|------|--------|
| 1 | Public_User scans QR code on certificate or navigates to verification URL |
| 2 | Verification_Portal resolves Verification_Token from URL path |
| 3 | Certificate_Service looks up certificate record by qr_token |
| 4 | Certificate_Service verifies certificate SHA-256 hash by recomputing from stored PDF |
| 5 | Certificate_Service queries Blockchain_Service for on-chain certificate status |
| 6 | Certificate_Service checks revocation and supersession status |
| 7 | Verification_Portal returns result: VALID / REVOKED / SUPERSEDED / INVALID / SUSPENDED |
| 8 | For VALID: display certificate number, parcel number, location, area, registration date — no PII |
| 9 | Rate limiting enforced: 60 requests/min/IP |
| 10 | Audit_Log records verification request with token reference and result |

---

### Workflow 8: Offline Synchronization Workflow (Surveyor Mobile)

| Step | Phase | Action |
|------|-------|--------|
| 1 | Online — before field work | Surveyor syncs assigned tasks from backend: GET /api/v1/surveys/sync/pull |
| 2 | Online — before field work | Surveyor downloads map tiles for assigned survey bounding box |
| 3 | Offline | Network connectivity lost — Survey_Module operates fully offline |
| 4 | Offline | Surveyor captures GPS points, photos, notes; all stored in WatermelonDB (encrypted) |
| 5 | Offline | Survey completed, signed; marked as PENDING_SYNC in local DB |
| 6 | Reconnect | Survey_Module detects network restored |
| 7 | Syncing | Survey_Module initiates WatermelonDB synchronize(): push pending records |
| 8 | Syncing | POST /api/v1/surveys/sync/push — sends pending survey records |
| 9 | Conflict check | Backend checks for geometry conflicts with records updated during offline period |
| 10 | No conflict | Backend accepts; returns 200 OK; Survey_Module marks records SYNCED |
| 11 | Conflict | Backend returns 409; Survey_Module flags conflict; preserves both versions; notifies Surveyor |
| 12 | Pull | GET /api/v1/surveys/sync/pull?last_pulled_at={ts} — receives new assignments and status updates |
| 13 | Complete | Survey_Module updates sync status indicator to SYNCED; displays confirmation |


---

## Section 5: Non-Functional Requirements

*(Phase 0 Traceability: Requirements 17–22)*

---

### NFR-1: Performance

| Requirement ID | Requirement | Target |
|---------------|------------|--------|
| NFR-1.1 | Public certificate verification response time | ≤ 3 seconds under normal operating load |
| NFR-1.2 | Parcel spatial overlap query execution time | ≤ 5 seconds for up to 500,000 registered parcels |
| NFR-1.3 | Standard API response time (non-spatial) | ≤ 500 ms at the 95th percentile under normal load |
| NFR-1.4 | Map tile loading time (GeoJSON parcel layer, viewport) | ≤ 2 seconds for a viewport of up to 1,000 parcels |
| NFR-1.5 | Blockchain anchor transaction submission latency | ≤ 30 seconds for successful endorsement and commit; asynchronous — does not block API response |
| NFR-1.6 | Concurrent authenticated users (MVP pilot) | Platform must support ≥ 500 concurrent users without response time degradation exceeding 150% of baseline |
| NFR-1.7 | Certificate PDF generation time | ≤ 10 seconds per certificate under normal load |
| NFR-1.8 | Report generation time | ≤ 60 seconds for reports covering up to 100,000 records; large reports generated asynchronously |
| NFR-1.9 | Mobile sync round-trip time (10 pending survey records) | ≤ 30 seconds on a stable 3G connection |
| NFR-1.10 | Document upload processing time (10 MB file) | ≤ 30 seconds including malware scan |

---

### NFR-2: Scalability

| Requirement ID | Requirement |
|---------------|------------|
| NFR-2.1 | The platform must support horizontal scaling of the FastAPI backend from a minimum of 3 pods (pilot) to at least 20 pods (national scale) without architectural changes. |
| NFR-2.2 | The PostgreSQL/PostGIS database must support read replicas for scaling of read-heavy operations (map tiles, reports, verifications). |
| NFR-2.3 | The GIS_Engine spatial queries must maintain NFR-1.2 performance as parcel count grows from pilot (approx. 10,000) to national scale (approx. 2,000,000). |
| NFR-2.4 | The Hyperledger Fabric network must support addition of new district peer organizations without requiring existing channel participants to restart. |
| NFR-2.5 | The system architecture must be designed as a modular monolith in the MVP, with domain boundaries defined to permit future service extraction without a full rewrite. |
| NFR-2.6 | The MinIO object store must support distributed mode with at least 4 nodes in production for data redundancy and throughput. |

---

### NFR-3: Availability

| Requirement ID | Requirement | Target |
|---------------|------------|--------|
| NFR-3.1 | Web application and API availability (pilot phase) | ≥ 99% monthly uptime — LEGAL_VALIDATION_REQUIRED for any government-mandated SLA |
| NFR-3.2 | Verification_Portal availability | ≥ 99.5% monthly uptime (highest availability requirement — public service) |
| NFR-3.3 | Blockchain anchor operations availability | Best-effort; degraded operation (no anchoring) must not affect off-chain availability |
| NFR-3.4 | Recovery Point Objective (RPO) | ≤ 4 hours (target daily backup with point-in-time recovery) — LEGAL_VALIDATION_REQUIRED for government mandates |
| NFR-3.5 | Recovery Time Objective (RTO) | ≤ 8 hours for full system restore from backup — LEGAL_VALIDATION_REQUIRED |
| NFR-3.6 | Health check endpoints must be operational for all services to enable automated infrastructure monitoring. | Continuous |

---

### NFR-4: Security

| Requirement ID | Requirement |
|---------------|------------|
| NFR-4.1 | MFA (TOTP or FIDO2) is mandatory for all Officer, District_Admin, National_Admin, and Financial_Institution accounts. |
| NFR-4.2 | All data in transit must be encrypted using TLS 1.2 minimum; TLS 1.3 preferred. |
| NFR-4.3 | All data at rest must be encrypted: database (LUKS AES-256), MinIO (SSE-S3 AES-256), mobile local DB (SQLCipher AES-256). |
| NFR-4.4 | JWT tokens must be signed with RS256; token TTL for access tokens is 15 minutes; refresh token TTL is role-configurable. |
| NFR-4.5 | All API endpoints must apply input validation using Pydantic v2 strict models; no raw user input may pass to database queries. |
| NFR-4.6 | All database queries must use parameterized queries (SQLAlchemy ORM); raw SQL with user-supplied values is prohibited. |
| NFR-4.7 | OWASP Top 10 and OWASP API Security Top 10 controls must be implemented as defined in the Phase 0 design. |
| NFR-4.8 | Rate limiting must be applied at Nginx ingress: public endpoints 60 req/min/IP; auth endpoints 10 req/min/IP; authenticated API endpoints 300 req/min/user. |
| NFR-4.9 | Account lockout must be enforced after 5 consecutive failed authentication attempts within a 10-minute window. |
| NFR-4.10 | All secrets (database passwords, Fabric keys, MinIO credentials, Keycloak secrets) must be managed via Kubernetes Secrets backed by an external secrets manager (HashiCorp Vault or AWS Secrets Manager) in production; no secrets may be committed to version control. |
| NFR-4.11 | File uploads must be validated by MIME type magic bytes, size limits, and ClamAV malware scanning before storage. |
| NFR-4.12 | Certificate pinning must be implemented in the mobile application for the backend API TLS certificate. |
| NFR-4.13 | Root and jailbreak detection must be implemented in the mobile application; detected conditions must be logged to the backend at next sync. |
| NFR-4.14 | A security review covering threat modelling, OWASP assessment, and penetration testing planning must be completed before pilot deployment (Phase 20). |

---

### NFR-5: Privacy

| Requirement ID | Requirement |
|---------------|------------|
| NFR-5.1 | The platform must implement privacy by design: collect only the minimum PII necessary for each function. |
| NFR-5.2 | PII must never be stored on the Hyperledger Fabric blockchain under any circumstances. |
| NFR-5.3 | Public-facing endpoints must expose only approved non-PII fields; owner names, national IDs, contact details, and addresses must not be accessible to Public_Users. |
| NFR-5.4 | PII access must be scoped by role and resource ownership: Citizens can access only their own PII; Officers can access PII only for parcels/applications within their assigned district scope. |
| NFR-5.5 | Unrestricted owner-name public searching is prohibited — LEGAL_VALIDATION_REQUIRED for permissible public search scope. |
| NFR-5.6 | A data retention policy defining retention periods for each data category must be established before production deployment — LEGAL_VALIDATION_REQUIRED for statutory retention requirements. |
| NFR-5.7 | All PII at rest must be encrypted with AES-256; all PII in transit must be protected by TLS. |

---

### NFR-6: Usability and Accessibility

| Requirement ID | Requirement |
|---------------|------------|
| NFR-6.1 | The web interface must be responsive and function correctly on mobile browsers (minimum viewport 320px), tablets, and desktop browsers. |
| NFR-6.2 | All text and interactive elements in citizen-facing and public interfaces must meet WCAG 2.1 Level AA color contrast requirements. Full WCAG compliance requires manual testing with assistive technologies. |
| NFR-6.3 | Citizen-facing and public interfaces must use plain language; blockchain technical terminology must not appear in Citizen or Public_User views. |
| NFR-6.4 | Multi-step workflows (registration applications, transfer requests) must include visible progress indicators. |
| NFR-6.5 | Application drafts must be auto-saved at minimum 60-second intervals. |
| NFR-6.6 | All error messages must be actionable: they must state what went wrong and what the user should do next. |
| NFR-6.7 | All destructive or irreversible actions (application submission, transfer initiation, certificate revocation) must require explicit user confirmation before execution. |
| NFR-6.8 | The mobile application must provide a clear sync status indicator in all views accessible to Surveyors. |

---

### NFR-7: Interoperability

| Requirement ID | Requirement |
|---------------|------------|
| NFR-7.1 | All external APIs must use REST with JSON request/response bodies and versioned URL paths (/api/v1/). |
| NFR-7.2 | The API must be fully documented using OpenAPI 3.0 specification, available via Swagger UI in non-production environments. |
| NFR-7.3 | Parcel geometries must be exchanged in GeoJSON format in all API interfaces. |
| NFR-7.4 | Adapter interfaces must be defined for future integrations: national identity system, payment/tax system, court management system, SMS gateway. These adapters must have stub implementations in the MVP. |
| NFR-7.5 | The WatermelonDB sync protocol used by the mobile application requires the backend to implement the standardized push/pull sync endpoint at /api/v1/surveys/sync. |

---

### NFR-8: Auditability

| Requirement ID | Requirement |
|---------------|------------|
| NFR-8.1 | Every sensitive action must be recorded in the Audit_Log with: user ID, role, action type, timestamp, resource type, resource ID, previous state, new state, IP address, session ID, and blockchain transaction reference where applicable. |
| NFR-8.2 | The Audit_Log must be append-only at both the application layer (INSERT + SELECT only for the application database user) and the database layer (trigger-enforced rejection of UPDATE or DELETE). |
| NFR-8.3 | Audit log entries must be partitioned by month for query performance and retained for the legally required duration — LEGAL_VALIDATION_REQUIRED. |
| NFR-8.4 | The Blockchain_Service provides a secondary tamper-evident audit record for critical events, enabling cross-validation of the operational Audit_Log. |
| NFR-8.5 | A correlation ID must be generated for every API request, propagated through all downstream service calls, and included in every response and log entry. |

---

### NFR-9: Reliability and Data Integrity

| Requirement ID | Requirement |
|---------------|------------|
| NFR-9.1 | Automated daily database backups with encrypted storage must be configured before the staging environment is active. |
| NFR-9.2 | Automated replication of MinIO objects to a secondary storage location must be configured before pilot deployment. |
| NFR-9.3 | Point-in-time recovery must be enabled on the PostgreSQL primary database. |
| NFR-9.4 | Document SHA-256 hashes must be stored at upload time; retroactive hash computation or hash replacement is prohibited. |
| NFR-9.5 | Ownership transfers must execute atomically; partial transfer states must not persist on failure. |
| NFR-9.6 | The Hyperledger Fabric network must use a minimum 3-node Raft ordering service to maintain consensus availability with one orderer offline. |

---

### NFR-10: Maintainability

| Requirement ID | Requirement |
|---------------|------------|
| NFR-10.1 | All code must follow the coding conventions defined in the master prompt: snake_case for database fields/tables, camelCase for TypeScript identifiers, kebab-case for package names. |
| NFR-10.2 | All dependencies must be pinned to exact versions in package.json, pyproject.toml, and go.mod; open version ranges are prohibited. |
| NFR-10.3 | Minimum test coverage targets must be met before each phase release: domain services ≥ 85% line coverage, workflow engine ≥ 90% branch coverage. |
| NFR-10.4 | README files, environment variable documentation (.env.example), and API documentation must be updated in the same phase as the implementation they document. |
| NFR-10.5 | Architecture Decision Records (ADRs) must be created for any significant technology or design choice, stored in docs/architecture/. |

---

## Section 6: System Boundaries

### 6.1 What the System Includes

The SL-DLRBVP includes:

- Web application (Next.js) for citizens, officers, district/national admins, and public verification
- Mobile application (bare React Native) for surveyors and citizens
- Backend API (Python FastAPI) — modular monolith serving all domain modules
- PostgreSQL/PostGIS operational database as the authoritative system of record
- MinIO object store for all binary assets
- Keycloak IAM server for authentication and authorization
- Hyperledger Fabric permissioned blockchain network for tamper-evident event anchoring
- Redis for task queue and session cache
- Celery background workers for async processing
- Prometheus + Grafana + Loki observability stack
- Docker Compose local development environment and Kubernetes production infrastructure

### 6.2 What the System Excludes (MVP)

- Direct integration with the Sierra Leone National Identity Database (adapter stub only)
- Direct integration with a tax or payment system (adapter stub only)
- Direct integration with a court case management system (adapter stub only)
- Live SMS delivery (SMS gateway adapter defined but stub implementation only)
- AI-assisted fraud detection or anomaly scoring
- Historical paper record digitization tooling (Phase 24)
- Multi-district Hyperledger Fabric organization expansion (Phase 24)
- iOS mobile application (Android primary; iOS deferred to Phase 24)
- Automated legal determination of any kind

### 6.3 External System Interfaces

| External System | Interface Type | MVP Status | Notes |
|----------------|---------------|-----------|-------|
| Keycloak IAM | HTTPS/OIDC | Active | OAuth 2.0 + OIDC token management |
| Hyperledger Fabric | gRPC/TLS | Active | Permissioned ledger for event anchoring |
| MinIO | S3 API/HTTPS | Active | Object storage for documents and certificates |
| Email service (SMTP) | SMTP/TLS | Active | Transactional notifications |
| OpenStreetMap | HTTPS (tiles) | Active | Base map tiles for web and mobile |
| FCM (Firebase Cloud Messaging) | HTTPS | Active | Android push notifications |
| National Identity System | HTTPS adapter | Stub only | Future integration |
| Tax / Payment System | HTTPS adapter | Stub only | Future integration |
| Court System | HTTPS adapter | Stub only | Future integration |
| SMS Gateway | HTTPS adapter | Stub only | Live gateway in Phase 24 |
| APNs (Apple Push Notifications) | HTTPS | Not in MVP | iOS deferred to Phase 24 |

### 6.4 Data Ownership and Custodianship

- The **National Land Authority / Ministry of Lands, Agriculture, Forestry and Food Security (MLAFF)** is the data custodian for all land registry records.
- Citizens are data subjects with respect to their personal information.
- The **SL-DLRBVP platform** is a data processor on behalf of the data custodian.
- The **operational PostgreSQL database** is the authoritative system of record for all current land registry data.
- The **Hyperledger Fabric ledger** holds a tamper-evident secondary record of critical event hashes; it is not the system of record for full data queries.
- The **MinIO object store** holds encrypted binary assets (documents, photos, certificates); the operational database holds all metadata and references.

### 6.5 Legal System Boundary

The SL-DLRBVP is a tool that supports and digitizes legally authorized land administration processes. It does not:

- Autonomously determine legal ownership of any parcel
- Resolve land disputes without authorized human decision
- Override or supersede Sierra Leonean land law, customary law, or court decisions
- Generate legally binding rights without the requisite human approvals

All legally significant determinations (registration approval, transfer approval, dispute resolution, certificate revocation) require authorized human action by Officers, District_Admins, National_Admins, or authorized judicial/legal authorities.

Where requirements are marked LEGAL_VALIDATION_REQUIRED, the system design is technically sound but the specific legal parameter must be validated with the appropriate Sierra Leonean legal or regulatory authority before implementation.

---

## Section 7: Correctness Properties

*(Phase 0 Traceability: Requirement 34)*

Correctness properties are formal invariants, round-trip properties, and behavioral guarantees that must hold across all valid inputs and executions. These properties are the basis for property-based tests using `hypothesis` (Python backend), `fast-check` (TypeScript frontend and mobile), and `gopter` (Go chaincode).

Each property includes: the property statement, the testing approach, the EARS acceptance criterion where applicable, and the functional requirements it validates.

---

### CP-01: Blockchain Anchor Round-Trip Integrity

**Property:** FOR ALL parcel registration events submitted to the Blockchain_Service via `RegisterParcel`, calling `GetParcelHistory` for the same parcel identifier SHALL return a record containing the identical parcel identifier and event hash that was submitted.

**Type:** Round-Trip (submit → retrieve → verify identity)

**Testing Approach:** Property-based test generating valid parcel identifiers and event hashes, submitting via blockchain client, retrieving via `GetParcelHistory`, asserting equality.

**EARS Criterion:**
WHEN a parcel registration event is submitted to the Blockchain_Service, THE Blockchain_Service SHALL store the event such that subsequent retrieval via GetParcelHistory returns the same parcel identifier and event hash.

**Validates:** REQ-1.17.1, REQ-1.04.3

---

### CP-02: Certificate Hash Integrity Invariant

**Property:** FOR ALL certificates generated by the Certificate_Service, computing SHA-256 over the bytes of the stored PDF certificate SHALL produce the same value as: (a) the `sha256_hash` stored in the `certificates` database table, and (b) the hash anchored to the Blockchain_Service at issuance time.

**Type:** Invariant (document hash consistency across three stores)

**Testing Approach:** Integration test: generate certificate, fetch PDF from MinIO, recompute SHA-256, compare against DB record and blockchain anchor.

**EARS Criterion:**
THE Certificate_Service SHALL maintain the invariant that SHA-256(stored_pdf_bytes) == certificates.sha256_hash == on_chain_cert_hash for all issued certificates.

**Validates:** REQ-1.07.1, REQ-1.07.3

---

### CP-03: Ownership Interest Sum Invariant

**Property:** FOR ALL parcels with at least one active ownership interest record, the sum of `interest_percentage` values across all active (non-ended) ownership records for that parcel SHALL equal exactly 100.0 at all times following any completed ownership registration or transfer operation.

**Type:** Invariant (mathematical sum preserved under all operations)

**Testing Approach:** PBT generating valid combinations of ownership splits summing to 100, executing registration and transfer operations in arbitrary order, asserting invariant holds after each operation.

**EARS Criterion:**
WHILE any ownership registration or transfer operation is not in progress, THE Ownership_Registry SHALL maintain the invariant that sum(active_ownership_interests.interest_percentage) == 100.0 for every parcel.

**Validates:** REQ-1.05.1, REQ-1.05.2, REQ-1.06.3

---

### CP-04: Application State Machine Determinism

**Property:** FOR ALL land registration applications, applying the same authorized state transition from the same current state SHALL always produce the same result state, regardless of the order in which unrelated concurrent state changes occur on other applications.

**Type:** Confluence (order-independence of independent operations)

**Testing Approach:** PBT generating sequences of concurrent operations on distinct applications, verifying that transitions on application A produce the same result regardless of concurrent operations on application B.

**EARS Criterion:**
THE Workflow_Engine SHALL ensure that for any application in state S, applying authorized transition T SHALL always produce state S' regardless of concurrent workflow operations on other applications.

**Validates:** REQ-1.02.11, BR-009

---

### CP-05: Spatial Overlap Symmetry

**Property:** FOR ALL pairs of registered parcels A and B, if the spatial overlap detection query for parcel A reports an overlap with parcel B, then the same query executed for parcel B SHALL also report an overlap with parcel A.

**Type:** Metamorphic (symmetric relation)

**Testing Approach:** PBT generating pairs of known-overlapping polygons, inserting both, querying overlaps from each parcel's perspective, asserting bidirectional overlap detection.

**EARS Criterion:**
WHEN the GIS_Engine detects that parcel A overlaps parcel B, THE GIS_Engine SHALL also detect that parcel B overlaps parcel A when queried from parcel B's perspective.

**Validates:** REQ-1.04.2

---

### CP-06: GeoJSON Parse–Serialize Round-Trip

**Property:** FOR ALL valid parcel boundary geometries, parsing the submitted GeoJSON into a PostGIS geometry via `ST_GeomFromGeoJSON()`, serializing it back to GeoJSON via `ST_AsGeoJSON()`, and parsing the result again SHALL produce a geometry that is spatially equivalent to the original within floating-point tolerance (1e-6 degrees).

**Type:** Round-Trip (parse → serialize → parse → assert equivalence)

**Testing Approach:** PBT using `hypothesis` strategies generating valid Sierra Leone polygon GeoJSON; comparing `ST_Equals` result of double-round-tripped geometry against original.

**EARS Criterion:**
FOR ALL valid parcel boundary geometries submitted to the GIS_Engine, the round-trip ST_GeomFromGeoJSON(ST_AsGeoJSON(ST_GeomFromGeoJSON(input))) SHALL be spatially equal to ST_GeomFromGeoJSON(input).

**Validates:** REQ-1.04.1, REQ-1.03.3

---

### CP-07: Certificate Revocation Idempotence

**Property:** FOR ALL certificates that have been marked REVOKED by the Certificate_Service, calling the certificate verification endpoint any number of subsequent times SHALL consistently return REVOKED status, regardless of how many times the endpoint is called or in what order.

**Type:** Idempotence (repeated operations produce the same result)

**Testing Approach:** Integration test: revoke a certificate, then call verification endpoint N times (N generated by PBT), assert all responses return REVOKED.

**EARS Criterion:**
WHEN a certificate has been marked REVOKED, THE Certificate_Service SHALL return REVOKED status for ALL subsequent verification requests for that certificate, regardless of frequency or order.

**Validates:** REQ-1.07.4

---

### CP-08: RBAC Consistency

**Property:** FOR ALL users assigned a given role R, a permission check for any action A that is explicitly authorized for role R SHALL return AUTHORIZED, regardless of the sequence in which role assignments were made, the number of other roles simultaneously held, or the order in which permission checks are executed.

**Type:** Invariant (role-permission relationship consistency)

**Testing Approach:** PBT generating valid role assignment sequences, running permission checks in arbitrary order, asserting no spurious UNAUTHORIZED results for actions permitted by held roles.

**EARS Criterion:**
THE IAM_Service SHALL maintain the invariant that a user assigned role R can perform all actions authorized for R, regardless of assignment order or concurrent role changes to other users.

**Validates:** REQ-1.01.6, NFR-4.7

---

### CP-09: Parcel Area Consistency Invariant

**Property:** FOR ALL parcel polygons stored in the GIS_Engine with EPSG:32629 projection, re-computing `ST_Area(boundary_geom)` from the stored geometry SHALL return a value that matches the `area_sqm` column value within 0.01 square metres.

**Type:** Invariant (computed value consistency)

**Testing Approach:** PBT generating valid polygons with known areas, storing them, querying the stored area from the column and re-computing from geometry, asserting equality within tolerance.

**EARS Criterion:**
THE GIS_Engine SHALL maintain the invariant that abs(ST_Area(stored_boundary_geom) - stored_area_sqm) < 0.01 for all registered parcels.

**Validates:** REQ-1.04.1, REQ-1.03.3

---

### CP-10: Transfer Atomicity

**Property:** FOR ALL ownership transfer operations, if the transfer process fails at any step after initiation (steps 11–16 of Workflow 2), then no partial state changes SHALL persist in the operational database; the ownership records, certificate statuses, and blockchain anchor events SHALL all be either fully committed or fully rolled back.

**Type:** Atomicity (all-or-nothing execution)

**Testing Approach:** Integration test: inject failures at each step in the transfer execution sequence, assert that the database state before and after the failed transfer is identical (ownership records, certificate statuses unchanged).

**EARS Criterion:**
IF the ownership transfer execution process fails at any step, THEN THE Workflow_Engine SHALL roll back all partial database changes such that the parcel, ownership, and certificate records return to the state before the transfer was initiated.

**Validates:** REQ-1.06.3

---

### CP-11: Audit Log Append-Only Invariant

**Property:** FOR ALL audit log records inserted into the `audit_log` table, no UPDATE or DELETE operation on any audit log record SHALL succeed through any application-level interface, API endpoint, or database role granted to the application user.

**Type:** Invariant (immutability)

**Testing Approach:** Integration test: insert audit log records, attempt UPDATE and DELETE via the application database user role, assert that both operations raise exceptions and that the records remain unchanged.

**EARS Criterion:**
THE Audit_Log SHALL reject all UPDATE and DELETE operations on audit log records attempted by the application database user role sl_dlr_app, returning an error for each such attempt.

**Validates:** BR-014, NFR-8.2

---

### CP-12: Parcel ID Immutability After Registration

**Property:** FOR ALL parcels that have been assigned an Official_Parcel_Number and transitioned to REGISTERED status, no subsequent application-layer operation SHALL change the Official_Parcel_Number of that parcel.

**Type:** Invariant (immutability after state transition)

**Testing Approach:** Integration test: register a parcel, assert Official_Parcel_Number is set, attempt all available parcel update operations, assert Official_Parcel_Number is unchanged across all operations.

**EARS Criterion:**
WHEN a parcel has transitioned to REGISTERED status, THE Parcel_Registry SHALL reject all requests to modify the Official_Parcel_Number for that parcel.

**Validates:** BR-010, REQ-1.04.3

---

### CP-13: Encumbrance Check Before Transfer

**Property:** FOR ALL ownership transfer workflows, the encumbrance check must have been executed and returned a non-blocking result immediately before the transfer can reach APPROVED state; a transfer that would have been blocked at the most recent encumbrance check SHALL NOT reach APPROVED state regardless of how much time passes between check and approval.

**Type:** Invariant (pre-condition enforcement)

**Testing Approach:** Integration test: initiate transfer, register a blocking encumbrance after initiation but before approval, attempt approval, assert that the system re-runs the encumbrance check and blocks the approval.

**EARS Criterion:**
WHEN a District_Admin attempts to approve an ownership transfer, THE Workflow_Engine SHALL re-execute the encumbrance check and SHALL reject the approval if a blocking encumbrance is active, even if no blocking encumbrance existed at transfer initiation.

**Validates:** REQ-1.06.4, BR-003

---

### CP-14: Dispute Block Enforcement Invariant

**Property:** FOR ALL parcels flagged as DISPUTED with a transfer-blocking dispute, no ownership transfer for that parcel SHALL progress to APPROVED state while the dispute remains open and transfer-blocking, regardless of the sequence of operations attempted.

**Type:** Invariant (state-based constraint)

**Testing Approach:** PBT generating arbitrary sequences of transfer initiation and approval operations while a transfer-blocking dispute is active, asserting that no transfer reaches APPROVED state.

**EARS Criterion:**
WHILE a parcel has an active transfer-blocking dispute, THE Workflow_Engine SHALL reject all attempts to transition an ownership transfer for that parcel to APPROVED state.

**Validates:** REQ-1.06.4, BR-002

---

### CP-15: Offline Sync Idempotence

**Property:** FOR ALL survey records submitted via the offline synchronization endpoint, submitting the same survey record twice (e.g., due to a network failure causing a retry after the first submission was received) SHALL produce the same state as submitting it once; no duplicate survey records SHALL be created by duplicate submissions.

**Type:** Idempotence (repeat operations produce identical result to single operation)

**Testing Approach:** Integration test: submit a survey, then submit the identical survey again (same record ID, same hash), assert that the backend returns success for the second submission but creates no duplicate record.

**EARS Criterion:**
WHEN the Survey_Module submits a survey record that has already been successfully received (identified by record ID), THE Survey_Module backend SHALL return success without creating a duplicate survey record.

**Validates:** REQ-1.03.6, REQ-1.15.4

---

### CP-16: Document Hash Round-Trip Integrity

**Property:** FOR ALL documents uploaded to the Document_Store, uploading a document, then retrieving the document bytes from MinIO, then computing SHA-256 over the retrieved bytes SHALL produce the same hash as was recorded in the `documents.sha256_hash` column at upload time.

**Type:** Round-Trip (upload → retrieve → hash → compare)

**Testing Approach:** PBT generating arbitrary byte payloads (representing documents), uploading them, retrieving them, recomputing hash, asserting equality.

**EARS Criterion:**
FOR ALL documents stored in the Document_Store, SHA-256(MinIO.retrieve(document.storage_key)) SHALL equal document.sha256_hash.

**Validates:** REQ-1.16.1, BR-023

---

### CP-17: Ownership History Completeness

**Property:** FOR ALL parcels, at any point in time, the union of all ownership interest records (active and closed) for that parcel represents the complete chain of title from the initial registration to the present; no ownership transition SHALL leave a gap in the chain.

**Type:** Invariant (completeness of historical record)

**Testing Approach:** PBT generating sequences of ownership registrations and transfers, asserting that for every transfer, the end_date of the closed record equals the effective_date of the new record, and that no active ownership period for the parcel is uncovered.

**EARS Criterion:**
THE Ownership_Registry SHALL maintain the invariant that for any parcel, the ownership history chain has no temporal gaps: for all consecutive ownership records, record[n].end_date == record[n+1].effective_date.

**Validates:** REQ-1.05.3, BR-011, BR-020

---

### CP-18: Certificate Status Monotonicity

**Property:** FOR ALL certificates, the status transition from VALID to REVOKED or SUPERSEDED is one-directional and irreversible; no operation SHALL transition a certificate from REVOKED or SUPERSEDED back to VALID.

**Type:** Invariant (monotonic state progression)

**Testing Approach:** Integration test: revoke a certificate, attempt all available certificate operations including re-issue, re-verify, and admin operations, assert that REVOKED status never transitions back to VALID.

**EARS Criterion:**
WHEN a certificate status has been set to REVOKED or SUPERSEDED, THE Certificate_Service SHALL reject all requests to change that certificate's status back to VALID or any less-terminal status.

**Validates:** REQ-1.07.4, CP-07

---

### CP-19: Survey Digital Signature Verification

**Property:** FOR ALL survey submissions received by the backend, the backend SHALL verify the digital signature over the survey record hash; the verification result SHALL be deterministic: the same valid signature over the same survey hash SHALL always verify successfully, and any modification of the survey content (even a single byte) SHALL cause signature verification to fail.

**Type:** Round-Trip (sign → verify) and Error Condition (tampered data fails verification)

**Testing Approach:** PBT: (a) generate valid survey records, sign them, verify — assert always passes; (b) generate valid signed surveys, modify one field, verify — assert always fails.

**EARS Criterion:**
WHEN a valid digital signature is verified against an unmodified survey record, THE Survey_Module backend SHALL return VALID. WHEN a digital signature is verified against a modified survey record, THE Survey_Module backend SHALL return INVALID.

**Validates:** REQ-1.03.5, BR-015

---

### CP-20: Parcel Geometry Validity Constraint

**Property:** FOR ALL polygon geometries accepted and stored by the GIS_Engine, every stored geometry SHALL satisfy all of the following simultaneously: ST_IsValid() = true, ST_NPoints() >= 4, ST_Area() >= 1.0 (square metres), and ST_SRID() = 32629.

**Type:** Invariant (structural validity constraint)

**Testing Approach:** PBT generating arbitrary polygon GeoJSON inputs (including invalid ones), submitting to the parcel creation API, asserting that only geometries meeting all constraints are accepted and that invalid geometries are rejected with appropriate error codes.

**EARS Criterion:**
THE GIS_Engine SHALL accept a parcel geometry if and only if ST_IsValid(geom) AND ST_NPoints(geom) >= 4 AND ST_Area(geom) >= 1.0 AND ST_SRID(geom) = 32629. Any geometry failing any condition SHALL be rejected with error code GIS_INVALID_GEOMETRY.

**Validates:** REQ-1.04.1, REQ-1.03.3

---

## Section 8: Requirement Traceability Matrix (Summary)

| Phase 1 Requirement Area | Phase 0 Requirement(s) |
|--------------------------|----------------------|
| REQ-1.01.x Authentication & Identity | Ph0-Req 4, 17, 26 |
| REQ-1.02.x Land Registration Application | Ph0-Req 5, 8, 9 |
| REQ-1.03.x Survey Management | Ph0-Req 7, 25 |
| REQ-1.04.x GIS and Parcel Management | Ph0-Req 6, 23 |
| REQ-1.05.x Ownership Registration | Ph0-Req 8 |
| REQ-1.06.x Ownership Transfer | Ph0-Req 8, 10 |
| REQ-1.07.x Digital Certificates | Ph0-Req 11, 13 |
| REQ-1.08.x Encumbrances and Mortgages | Ph0-Req 9, 12 |
| REQ-1.09.x Dispute Management | Ph0-Req 10 |
| REQ-1.10.x Public Verification | Ph0-Req 11, 14 |
| REQ-1.11.x Notifications | Ph0-Req 15 |
| REQ-1.12.x Administrative Functions | Ph0-Req 4, 17, 22 |
| REQ-1.13.x Reporting and Analytics | Ph0-Req 16 |
| REQ-1.14.x Customary and Community Land | Ph0-Req 3, 4, 8 |
| REQ-1.15.x Offline Mobile Architecture | Ph0-Req 25 |
| REQ-1.16.x Document Management | Ph0-Req 13 |
| REQ-1.17.x Blockchain Anchoring | Ph0-Req 12, 24 |
| Business Rules BR-001–BR-030 | Ph0-Req Business Rules section |
| Non-Functional Requirements NFR-1–NFR-10 | Ph0-Req 17–22, 26 |
| System Boundaries | Ph0-Req 3, 25 |
| Correctness Properties CP-01–CP-20 | Ph0-Req 34 |

---

## Section 9: Phase 2 Prerequisites

Upon approval of this Phase 1 SRS, the following deliverables define the entry conditions for Phase 2 (Architecture):

1. All LEGAL_VALIDATION_REQUIRED items must have been flagged and tracked in a legal validation register
2. The Phase 1 SRS must be reviewed and signed off by the national land authority representative
3. A security requirements review must confirm that NFR-4 requirements are complete and actionable
4. The correctness properties CP-01 through CP-20 must be confirmed as the test basis for property-based testing in the relevant implementation phases
5. The Phase 2 deliverables to produce are: C4 Level 1 context diagram, C4 Level 2 container architecture, C4 Level 3 component architecture, deployment architecture, security architecture, blockchain network architecture, GIS architecture, and offline mobile architecture (Phase 2 design document — the Phase 0 design document provides the approved baseline for all of these)

