# Requirements Document

## Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP)
### Phase 0 — Project Discovery and Foundation

---

## Introduction

The Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP) is a production-grade national digital infrastructure system designed to modernize, secure, and make transparent the administration of land rights in Sierra Leone. The platform will support land registration, parcel management, cadastral mapping, ownership verification, ownership transfer, digital certificate issuance, land dispute management, mortgage and encumbrance tracking, transaction history, field surveying, public verification, and blockchain-backed auditability.

The platform recognizes that blockchain technology does not independently create legal land ownership. The system digitizes and supports legally authorized land-registration processes and provides tamper-evident verification, transaction integrity, ownership history, and auditability. The platform is not a cryptocurrency application, does not treat land as speculative NFTs, and does not place sensitive personal information on a public blockchain.

This Phase 0 document establishes the complete project discovery and foundation: the problem statement, vision, objectives, scope, stakeholder analysis, functional and non-functional requirements, business rules, constraints, risks, privacy and security requirements, GIS requirements, blockchain requirements, mobile offline requirements, MVP scope, proposed architecture, and development roadmap.

---

## Glossary

- **SL-DLRBVP**: Sierra Leone Digital Land Registry & Blockchain Verification Platform
- **Parcel**: A legally defined unit of land with a boundary, identifier, and associated ownership record
- **Parcel_Registry**: The authoritative database component responsible for storing and managing parcel records
- **Ownership_Registry**: The component responsible for recording and managing legal ownership interests
- **Certificate_Service**: The component responsible for generating, issuing, and verifying digital land certificates
- **Blockchain_Service**: The Hyperledger Fabric-based component responsible for anchoring cryptographic proofs and state transitions
- **Survey_Module**: The mobile and backend component responsible for field survey data capture, processing, and validation
- **GIS_Engine**: The PostGIS-powered spatial processing component
- **IAM_Service**: The Keycloak-based Identity and Access Management component
- **Document_Store**: The MinIO-based object storage component for scanned documents, photographs, and certificates
- **Verification_Portal**: The public-facing web interface for certificate and parcel verification
- **Workflow_Engine**: The configurable state-machine component managing application lifecycle
- **Audit_Log**: An append-only record of system actions, not editable by ordinary administrators
- **Blockchain_Anchor**: A cryptographic hash or reference stored on the Hyperledger Fabric ledger pointing to an off-chain record
- **On-chain**: Information stored directly on the Hyperledger Fabric distributed ledger
- **Off-chain**: Information stored in the operational PostgreSQL database or object storage
- **CRS**: Coordinate Reference System — the mathematical system defining how coordinates map to Earth's surface
- **PostGIS**: A spatial extension to PostgreSQL enabling geographic data storage and queries
- **Chaincode**: Smart contract code executing on Hyperledger Fabric peers
- **Encumbrance**: A legal claim, lien, or restriction on a parcel (mortgage, caveat, court order, etc.)
- **Land_Right**: A legally recognized interest in land (freehold, leasehold, customary right, etc.)
- **Tenure_Type**: The legal classification of how land is held (freehold, leasehold, customary, family, community, state)
- **MVP**: Minimum Viable Product — the first deployable version of the system
- **PII**: Personally Identifiable Information
- **RBAC**: Role-Based Access Control
- **MFA**: Multi-Factor Authentication
- **QR_Code**: A machine-readable two-dimensional barcode used for certificate verification
- **Officer**: A Land Registration Officer authorized to review, approve, and process applications
- **District_Admin**: A District Land Administrator overseeing operations within a district
- **National_Admin**: A National Administrator with system-wide configuration authority
- **Surveyor**: A licensed field officer capturing GPS coordinates, boundary points, and survey evidence
- **Citizen**: A registered member of the public with ownership or application interests in the system
- **Public_User**: An unauthenticated or lightly authenticated member of the public accessing permitted public information
- **Community_Authority**: A customary or community authority involved in traditional land governance
- **Financial_Institution**: A bank or authorized institution with restricted access for mortgage and encumbrance operations
- **LEGAL_VALIDATION_REQUIRED**: A marker indicating a requirement that depends on Sierra Leonean law and must be validated with legal experts before implementation

---

## Requirements

---

### Requirement 1: Executive Project Overview and Problem Statement

**User Story:** As a project stakeholder, I want a clear articulation of the problem being solved, so that all contributors understand the justification and purpose of the platform.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL address the documented failure modes of Sierra Leone's current land administration system, including multiple sales of the same parcel, forged documents, unauthorized record modification, poor ownership verification, duplicate registrations, boundary disputes, parcel overlaps, weak cadastral management, fraudulent transfers, and fragmented customary land records.
2. THE SL-DLRBVP SHALL establish a single authoritative, tamper-evident digital record of land ownership, parcel boundaries, and transaction history for Sierra Leone.
3. THE SL-DLRBVP SHALL support legally authorized land-registration processes and shall not autonomously determine legal ownership without authorized human approval.
4. THE SL-DLRBVP SHALL treat blockchain as a tamper-evident audit and verification layer, not as a legal authority, a financial instrument, or a speculative asset platform.
5. THE SL-DLRBVP SHALL maintain full separation between technical verification of records and legal determination of ownership.

---

### Requirement 2: Project Vision and Objectives

**User Story:** As the national land authority, I want clearly defined objectives for the platform, so that development efforts are aligned with institutional and legal goals.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL pursue the general objective of creating a secure, scalable, auditable, GIS-enabled, and blockchain-backed land administration platform for Sierra Leone.
2. THE SL-DLRBVP SHALL pursue the specific objective of eliminating duplicate and fraudulent parcel registrations through overlap detection, uniqueness constraints, and blockchain-anchored ownership records.
3. THE SL-DLRBVP SHALL pursue the specific objective of enabling authorized citizens to register land, track applications, and receive digital certificates through a mobile and web interface.
4. THE SL-DLRBVP SHALL pursue the specific objective of enabling licensed surveyors to capture, validate, and submit parcel boundary data from the field, including in offline conditions.
5. THE SL-DLRBVP SHALL pursue the specific objective of providing a public verification portal allowing any person to confirm certificate authenticity and parcel registration status without accessing confidential information.
6. THE SL-DLRBVP SHALL pursue the specific objective of maintaining a complete, immutable ownership history such that all past ownership interests, transfers, and encumbrances remain permanently accessible to authorized parties.
7. THE SL-DLRBVP SHALL pursue the specific objective of supporting customary, family, community, and institutional land tenure types so that diverse Sierra Leonean land ownership models are represented.
8. THE SL-DLRBVP SHALL pursue the specific objective of providing audit trails sufficient to detect, investigate, and prosecute land fraud.

---

### Requirement 3: Project Scope

**User Story:** As the development team, I want a clearly bounded scope, so that we build what is needed and avoid uncontrolled expansion.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL include land registration application workflows, parcel and GIS management, surveyor field workflows, ownership registration, ownership transfers, encumbrance management, dispute management, digital certificates, blockchain anchoring, public verification, audit logging, role-based access control, and reporting.
2. THE SL-DLRBVP SHALL include a web portal for government officers, citizens, and district/national administrators.
3. THE SL-DLRBVP SHALL include a mobile application for surveyors and citizens.
4. THE SL-DLRBVP SHALL include a Hyperledger Fabric permissioned blockchain network for event anchoring and tamper-evident verification.
5. THE SL-DLRBVP SHALL exclude direct integration with tax payment systems, court case management systems, and national identity systems from the MVP scope; these shall be addressed through defined adapter interfaces in later phases. — LEGAL_VALIDATION_REQUIRED for specific system integration mandates
6. THE SL-DLRBVP SHALL exclude cryptocurrency, token issuance, NFT creation, and speculative asset functionality from all phases.
7. THE SL-DLRBVP SHALL exclude AI-driven autonomous legal determination of ownership in all phases.

---

### Requirement 4: Stakeholder and User Category Definition

**User Story:** As a system designer, I want all user categories and their access levels documented, so that role-based access control is correctly implemented.

#### Acceptance Criteria

1. THE IAM_Service SHALL support the following user categories: Public_User, Citizen, Surveyor, Officer, District_Admin, National_Admin, Community_Authority, and Financial_Institution.
2. WHEN a Public_User accesses the Verification_Portal, THE SL-DLRBVP SHALL permit access to publicly approved parcel status, certificate verification results, and map information, and SHALL deny access to PII, confidential ownership details, and restricted records.
3. WHEN a Citizen is authenticated, THE SL-DLRBVP SHALL permit access to the Citizen's own applications, owned parcels, owned certificates, dispute submissions, and notifications, and SHALL deny access to other citizens' confidential information.
4. WHEN a Surveyor is authenticated, THE SL-DLRBVP SHALL permit access to assigned survey tasks, GPS capture tools, boundary submission tools, offline synchronization, and completed survey history, and SHALL deny access to administrative configuration, approvals, and ownership management.
5. WHEN an Officer is authenticated, THE SL-DLRBVP SHALL permit access to application review queues, parcel GIS management, ownership registration, certificate issuance, encumbrance registration, dispute escalation, and audit log review for assigned cases.
6. WHEN a District_Admin is authenticated, THE SL-DLRBVP SHALL permit access to district-level operations management, case assignment, survey management, transfer review, district reporting, and audit log review for the district.
7. WHEN a National_Admin is authenticated, THE SL-DLRBVP SHALL permit access to system-wide configuration, user management, role management, blockchain node management, integration configuration, master reference data, and national audit logs.
8. WHEN a Community_Authority is authenticated, THE SL-DLRBVP SHALL permit access to workflows requiring customary consent, community land records relevant to the authority's jurisdiction, and witness verification workflows. — LEGAL_VALIDATION_REQUIRED for exact jurisdiction boundaries
9. WHEN a Financial_Institution is authenticated, THE SL-DLRBVP SHALL permit access to parcel ownership verification, mortgage registration requests, encumbrance registration, mortgage discharge requests, and restriction verification for parcels relevant to active lending relationships.
10. THE IAM_Service SHALL enforce the principle of least privilege for all user categories.

---

### Requirement 5: Functional Requirements — Land Registration

**User Story:** As a Citizen, I want to submit a land registration application and track its progress, so that I can legally register my land ownership through an official digital process.

#### Acceptance Criteria

1. WHEN a Citizen initiates a land registration application, THE Workflow_Engine SHALL create an application record in DRAFT state and assign a unique application reference number.
2. WHEN a Citizen submits a completed application, THE Workflow_Engine SHALL transition the application state to SUBMITTED and notify the assigned Officer queue.
3. THE Workflow_Engine SHALL support the following application states: DRAFT, SUBMITTED, UNDER_REVIEW, SURVEY_REQUIRED, SURVEY_COMPLETED, DOCUMENT_VERIFICATION, PUBLIC_NOTICE, OBJECTION_RECEIVED, AWAITING_APPROVAL, APPROVED, REJECTED, REGISTERED, SUSPENDED, CANCELLED.
4. WHEN an Officer requests additional information from a Citizen, THE SL-DLRBVP SHALL notify the Citizen and transition the application state to UNDER_REVIEW with a pending action flag.
5. WHEN an Officer approves a land registration application, THE Workflow_Engine SHALL transition the application state to APPROVED, initiate parcel registration, initiate ownership registration, trigger blockchain anchoring, and trigger certificate generation.
6. WHEN an Officer rejects a land registration application, THE Workflow_Engine SHALL transition the application state to REJECTED, record the rejection reason, and notify the Citizen.
7. IF a parcel geometry overlap is detected during application review, THEN THE GIS_Engine SHALL flag the application and prevent progression to APPROVED state until the overlap is resolved by an authorized Officer.
8. THE Parcel_Registry SHALL enforce uniqueness of registered parcel boundaries such that no two registered parcels may have overlapping geometries beyond a configurable tolerance threshold.
9. WHEN public notice is required, THE Workflow_Engine SHALL transition the application state to PUBLIC_NOTICE, publish the notice to the public portal for the legally required period, and prevent progression to AWAITING_APPROVAL until the notice period expires. — LEGAL_VALIDATION_REQUIRED for notice period duration under Sierra Leonean law
10. IF an objection is received during the public notice period, THEN THE Workflow_Engine SHALL transition the application state to OBJECTION_RECEIVED and assign the objection to an Officer for review.

---

### Requirement 6: Functional Requirements — Parcel and GIS Management

**User Story:** As an Officer, I want to create, view, and validate parcel geometries, so that all registered parcels have accurate, non-overlapping GIS representations.

#### Acceptance Criteria

1. THE GIS_Engine SHALL store all parcel geometries as PostGIS geometry types and SHALL NOT store geometries as plain text strings.
2. THE GIS_Engine SHALL use a coordinate reference system appropriate for Sierra Leone cadastral mapping, specifically EPSG:32629 (WGS 84 / UTM Zone 29N) for storage, with transformation to WGS84 (EPSG:4326) for display. — LEGAL_VALIDATION_REQUIRED for official CRS adopted by Sierra Leone surveying authorities
3. WHEN a parcel polygon is submitted, THE GIS_Engine SHALL validate the polygon for self-intersection, minimum area, and coordinate validity before accepting it.
4. WHEN a parcel polygon is submitted, THE GIS_Engine SHALL execute a spatial overlap query against all existing registered parcels and SHALL return a detailed overlap report identifying conflicting parcel identifiers.
5. THE GIS_Engine SHALL calculate parcel area and perimeter in square metres and metres respectively using the storage CRS.
6. THE GIS_Engine SHALL support detection of adjacent parcels, containment of one parcel within another, and partial boundary overlap.
7. THE Parcel_Registry SHALL assign each registered parcel a system UUID, an official Parcel Number in a format agreed with the national land authority, and a blockchain identifier. — LEGAL_VALIDATION_REQUIRED for official Sierra Leone parcel numbering format
8. THE GIS_Engine SHALL support map layers including registered parcels, pending application boundaries, district boundaries, chiefdom boundaries, and administrative boundaries.
9. WHEN a Surveyor submits a survey, THE GIS_Engine SHALL validate the submitted geometry against the application's declared location before accepting it.
10. THE Parcel_Registry SHALL maintain immutable historical versions of all parcel geometries such that boundary corrections create a new version rather than overwriting the previous geometry.

---

### Requirement 7: Functional Requirements — Surveyor Workflow

**User Story:** As a Surveyor, I want to capture GPS coordinates, boundary points, and field evidence on a mobile device, including when I have no internet connection, so that I can complete field surveys in remote locations and synchronize data when connectivity is restored.

#### Acceptance Criteria

1. THE Survey_Module SHALL operate in offline mode, enabling GPS coordinate capture, parcel boundary polygon creation, photograph capture, and note recording without network connectivity.
2. WHEN the Survey_Module is offline, THE Survey_Module SHALL store all captured data in an encrypted local database on the mobile device.
3. WHEN network connectivity is restored, THE Survey_Module SHALL automatically queue pending survey submissions for synchronization and SHALL notify the Surveyor of synchronization status.
4. THE Survey_Module SHALL detect potential parcel overlaps against cached parcel data on the device and SHALL alert the Surveyor to potential conflicts.
5. WHEN a Surveyor digitally signs a survey submission, THE Survey_Module SHALL attach the Surveyor's digital signature to the submission before transmission.
6. THE Survey_Module SHALL calculate parcel area and perimeter from captured boundary points before submission.
7. IF a synchronization conflict is detected between an offline submission and a record updated on the server during the offline period, THEN THE Survey_Module SHALL flag the conflict, preserve both versions, and route the conflict to an Officer for manual resolution.
8. THE Survey_Module SHALL support capture of GPS coordinates with accuracy metadata, altitude where available, and survey equipment reference where applicable.
9. WHILE a Surveyor is in the field without connectivity, THE Survey_Module SHALL provide access to cached map data for the assigned survey area.
10. THE Survey_Module SHALL maintain a synchronization log recording each sync attempt, result, and any conflicts for audit purposes.

---

### Requirement 8: Functional Requirements — Ownership Registration and Transfer

**User Story:** As an Officer, I want to register ownership interests and process transfers, so that all legal ownership changes are recorded accurately and immutably.

#### Acceptance Criteria

1. THE Ownership_Registry SHALL support sole ownership, joint ownership, family ownership, institutional ownership, and community ownership, with percentage interests where legally applicable.
2. THE Ownership_Registry SHALL record the effective date, legal basis, and registering Officer for every ownership interest created.
3. WHEN ownership is transferred, THE Ownership_Registry SHALL close the previous ownership record with an end date rather than overwriting it, and SHALL create a new ownership record for the new owner.
4. THE Ownership_Registry SHALL maintain a complete, immutable ownership history for every parcel such that all past ownership interests remain permanently accessible to authorized parties.
5. WHEN a transfer workflow is initiated, THE Workflow_Engine SHALL check for active encumbrances, active mortgages, active restrictions, active disputes, and active caveats before permitting progression to Officer review.
6. IF an active unresolved encumbrance prohibits transfer under applicable law, THEN THE Workflow_Engine SHALL block the transfer and notify the initiating party of the specific encumbrance preventing it. — LEGAL_VALIDATION_REQUIRED for which encumbrance types legally prohibit transfer under Sierra Leonean law
7. WHEN an ownership transfer is approved and registered, THE Blockchain_Service SHALL record a transfer event on the Hyperledger Fabric ledger containing the parcel identifier, a hash of the new ownership record, the transaction timestamp, and the approving Officer reference.
8. WHEN a transfer is completed, THE Certificate_Service SHALL revoke the previous certificate, mark it as SUPERSEDED, and issue a new certificate to the new owner.
9. THE Ownership_Registry SHALL require multi-party consent for joint ownership transfers, with the number of consenting parties configurable per legal requirement. — LEGAL_VALIDATION_REQUIRED for consent rules under Sierra Leonean property law

---

### Requirement 9: Functional Requirements — Encumbrances and Restrictions

**User Story:** As a Financial_Institution, I want to register a mortgage against a parcel and have that encumbrance checked during any subsequent transfer, so that lending institutions have legal protection against unauthorized disposal of mortgaged property.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL support the following encumbrance types: mortgage, lease, court restriction, caveat, government restriction, development restriction, and other legal encumbrance.
2. WHEN an encumbrance is registered, THE Blockchain_Service SHALL anchor an encumbrance registration event containing the parcel identifier, encumbrance type, a hash of the encumbrance record, registration date, and registering authority.
3. WHEN an encumbrance is discharged, THE Blockchain_Service SHALL anchor a discharge event, and THE Ownership_Registry SHALL close the encumbrance record with a discharge date rather than deleting it.
4. WHILE a mortgage encumbrance is active, THE Workflow_Engine SHALL prevent an ownership transfer from reaching APPROVED state unless authorized discharge documentation is provided and verified. — LEGAL_VALIDATION_REQUIRED
5. THE SL-DLRBVP SHALL retain all historical encumbrance records permanently, including discharged encumbrances, for audit and legal reference purposes.

---

### Requirement 10: Functional Requirements — Dispute Management

**User Story:** As a Citizen, I want to submit a land dispute and track its resolution, so that boundary and ownership conflicts can be officially recorded and resolved through the platform.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL support the following dispute types: boundary dispute, ownership dispute, duplicate sale, illegal transfer, encroachment, forged documents, family ownership dispute, customary land dispute, and community land dispute.
2. THE SL-DLRBVP SHALL support the following dispute states: OPEN, UNDER_REVIEW, MEDIATION, INVESTIGATION, HEARING, DECISION_PENDING, RESOLVED, APPEALED, CLOSED.
3. WHEN a dispute is opened against a parcel, THE Workflow_Engine SHALL flag the parcel as disputed and SHALL prevent new ownership transfers on the disputed parcel from reaching APPROVED state until the dispute is RESOLVED or CLOSED. — LEGAL_VALIDATION_REQUIRED
4. WHEN an authorized Officer records a dispute decision, THE Blockchain_Service SHALL anchor a dispute resolution event containing the dispute reference, parcel identifier, decision outcome hash, decision date, and deciding authority reference.
5. THE SL-DLRBVP SHALL NOT permit the Blockchain_Service to autonomously determine the legal outcome of a dispute; all dispute decisions SHALL require an authorized human Officer or administrator action.
6. THE SL-DLRBVP SHALL maintain all dispute evidence, statements, and decisions as immutable historical records accessible to authorized parties.

---

### Requirement 11: Functional Requirements — Digital Certificates and QR Verification

**User Story:** As a Citizen, I want to receive a digital land certificate with a QR code, so that I can present verifiable proof of my land ownership to third parties.

#### Acceptance Criteria

1. WHEN a land registration is REGISTERED, THE Certificate_Service SHALL generate a digital certificate containing: certificate number, parcel identifier, permitted owner information, property location, area, registration date, issuing authority, QR code, and a digital verification reference.
2. THE Certificate_Service SHALL NOT embed sensitive PII directly in the QR code; the QR code SHALL encode a secure verification URL or token referencing the certificate record.
3. WHEN a certificate verification request is received, THE Certificate_Service SHALL check the certificate database record, revocation status, current ownership state, certificate hash integrity, blockchain anchor, and digital signature, and SHALL return one of: VALID, REVOKED, SUPERSEDED, INVALID, or SUSPENDED.
4. THE Certificate_Service SHALL generate a SHA-256 hash of each issued certificate and anchor that hash to the Blockchain_Service at the time of issuance.
5. WHEN a certificate is revoked or superseded, THE Certificate_Service SHALL update the certificate status, record the reason and authorizing Officer, anchor a revocation event to the Blockchain_Service, and notify the registered owner.
6. THE Certificate_Service SHALL generate certificates as cryptographically signed PDF documents with embedded verification metadata.
7. IF a certificate hash verification fails during a verification request, THEN THE Certificate_Service SHALL return INVALID status and log a tamper-detection alert to the Audit_Log.

---

### Requirement 12: Functional Requirements — Blockchain Anchoring

**User Story:** As the national land authority, I want critical land events anchored to the Hyperledger Fabric blockchain, so that there is a tamper-evident audit trail that cannot be silently altered by any single party.

#### Acceptance Criteria

1. THE Blockchain_Service SHALL anchor the following event types to Hyperledger Fabric: parcel registration, ownership registration, ownership transfer, certificate issuance, certificate revocation, encumbrance registration, encumbrance discharge, dispute opened, dispute resolved, and document hash registration.
2. THE Blockchain_Service SHALL store on-chain only: parcel identifiers, event types, cryptographic hashes, timestamps, transaction identifiers, officer or authority references, and previous-state hashes where applicable.
3. THE Blockchain_Service SHALL NOT store on the ledger: full citizen names, national identification numbers, phone numbers, email addresses, residential addresses, uploaded documents, photographs, financial amounts, dispute narrative statements, or any other PII.
4. THE Blockchain_Service SHALL use Hyperledger Fabric Private Data Collections for any on-chain data that must remain confidential between specific organizations. — LEGAL_VALIDATION_REQUIRED for which organizations participate
5. WHEN the Blockchain_Service submits a transaction, THE Blockchain_Service SHALL record the Fabric transaction ID in the operational database against the corresponding off-chain record.
6. THE Blockchain_Service SHALL implement endorsement policies requiring approval from at least two participating Fabric organizations for registration and transfer events. — LEGAL_VALIDATION_REQUIRED for exact policy configuration based on Fabric network participants
7. IF a blockchain anchoring operation fails, THEN THE Blockchain_Service SHALL log the failure, retry according to a configurable retry policy, and alert a National_Admin without blocking the off-chain registration from completing.
8. THE SL-DLRBVP SHALL NOT require a blockchain query for ordinary read operations such as application status checks, parcel searches, or map display; the operational database SHALL be the primary read source.

---

### Requirement 13: Functional Requirements — Document Management

**User Story:** As a Citizen, I want to upload supporting documents for my land registration application, so that Officers can review the evidence required to process my application.

#### Acceptance Criteria

1. THE Document_Store SHALL store all uploaded documents, photographs, scanned deeds, survey plans, and certificates as objects in MinIO-compatible object storage, with the operational database storing references rather than binary content.
2. WHEN a document is uploaded, THE SL-DLRBVP SHALL compute and store a SHA-256 hash of the document at the time of upload.
3. WHEN an important document hash is anchored to blockchain, THE Blockchain_Service SHALL store the document hash, document type reference, parcel or application reference, and timestamp, and SHALL NOT store the document content.
4. IF a document stored in the Document_Store does not match its registered SHA-256 hash at verification time, THEN THE SL-DLRBVP SHALL flag the document as potentially tampered, log a tamper alert to the Audit_Log, and notify a National_Admin.
5. WHEN a document is updated or replaced, THE Document_Store SHALL create a new version record rather than overwriting the existing document version, preserving the complete document version history.
6. THE Document_Store SHALL encrypt all stored documents at rest using AES-256 or equivalent.
7. THE SL-DLRBVP SHALL validate all uploaded files for permitted content types, maximum file size, and SHALL perform malware scanning before storing the file. — LEGAL_VALIDATION_REQUIRED for permitted document types under Sierra Leonean law

---

### Requirement 14: Functional Requirements — Public Verification Portal

**User Story:** As a Public_User, I want to verify a land certificate or check whether a parcel is registered without needing an account, so that any member of the public can confirm land registration status through a simple interface.

#### Acceptance Criteria

1. THE Verification_Portal SHALL permit Public_Users to verify a certificate using a certificate number, QR code scan, or verification token without requiring authentication.
2. THE Verification_Portal SHALL permit Public_Users to check parcel registration status using a parcel identifier or QR code without requiring authentication.
3. THE Verification_Portal SHALL permit Public_Users to view publicly approved map information and parcel boundaries without requiring authentication.
4. THE Verification_Portal SHALL NOT expose full owner names, national IDs, contact details, or any PII to Public_Users.
5. THE Verification_Portal SHALL display whether a parcel has a dispute or restriction where legally permissible to disclose. — LEGAL_VALIDATION_REQUIRED for public disclosure rules under Sierra Leonean law
6. THE Verification_Portal SHALL apply rate limiting to all public verification endpoints to prevent abuse and enumeration attacks.

---

### Requirement 15: Functional Requirements — Notifications

**User Story:** As a Citizen, I want to receive notifications about important events on my applications and parcels, so that I am kept informed without needing to log in to check for updates.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL generate notifications for the following events: application submitted, survey scheduled, documents requested, application approved, application rejected, objection received, transfer initiated, transfer completed, certificate issued, dispute updated, and mortgage registered.
2. THE SL-DLRBVP SHALL support in-app notifications and push notifications for mobile application users.
3. THE SL-DLRBVP SHALL support email notifications where a verified email address is available.
4. THE SL-DLRBVP SHALL provide an SMS integration adapter architecture to support SMS notifications via a configurable SMS gateway, though direct SMS delivery is not required in the MVP.
5. THE SL-DLRBVP SHALL allow authenticated users to configure notification preferences for each notification type.

---

### Requirement 16: Functional Requirements — Reporting and Analytics

**User Story:** As a District_Admin or National_Admin, I want access to dashboards and reports, so that I can monitor land registration activity, identify backlogs, and detect suspicious patterns.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL provide administrative dashboards displaying: total registered parcels, pending applications, active transfers, active disputes, survey workload by Surveyor, average application processing time, applications by district, land tenure type distribution, active encumbrances, rejected applications, overlap alerts, and system usage statistics.
2. THE SL-DLRBVP SHALL restrict district-level reporting to District_Admin and Officer roles within the relevant district.
3. THE SL-DLRBVP SHALL restrict national-level reporting to National_Admin and authorized central authority roles.
4. THE SL-DLRBVP SHALL allow report export in standard formats such as PDF and CSV for authorized administrators.
5. THE SL-DLRBVP SHALL flag suspicious activity patterns such as rapid sequential transfers of the same parcel, high volumes of applications from a single user within a short period, and repeated duplicate registration attempts, and SHALL log these to the Audit_Log for Officer review.

---

### Requirement 17: Non-Functional Requirements — Security

**User Story:** As the national land authority, I want the platform to meet government-grade security standards, so that citizen data, land records, and blockchain transactions are protected against unauthorized access and tampering.

#### Acceptance Criteria

1. THE IAM_Service SHALL enforce Multi-Factor Authentication for all Officer, District_Admin, National_Admin, and Financial_Institution accounts.
2. THE IAM_Service SHALL enforce strong password policies including minimum length of 12 characters, complexity requirements, and prevention of recent password reuse.
3. THE IAM_Service SHALL implement Role-Based Access Control enforced at both the API gateway and application service layers.
4. THE SL-DLRBVP SHALL apply OWASP Top 10 and OWASP API Security Top 10 protections including parameterized queries, input validation, output encoding, CSRF protection, and SSRF prevention.
5. THE SL-DLRBVP SHALL implement rate limiting and brute-force protection on all authentication endpoints.
6. THE SL-DLRBVP SHALL encrypt all data in transit using TLS 1.2 or higher.
7. THE SL-DLRBVP SHALL encrypt all data at rest using AES-256 or equivalent for the database, object storage, and mobile local database.
8. THE Audit_Log SHALL be append-only and SHALL NOT permit modification or deletion by ordinary administrators; only National_Admin-level roles with explicit audit authority may access the audit management interface.
9. THE SL-DLRBVP SHALL implement account lockout controls after a configurable number of consecutive failed authentication attempts.
10. THE SL-DLRBVP SHALL implement API request correlation IDs for all requests to enable security investigation and incident response.
11. THE Survey_Module SHALL implement secure local storage using encryption on the mobile device and SHALL assess root and jailbreak detection risks before storing sensitive locally cached data.
12. THE SL-DLRBVP SHALL implement secrets management using environment-based configuration and SHALL NOT commit secrets to version control.

---

### Requirement 18: Non-Functional Requirements — Privacy

**User Story:** As a data protection officer, I want the platform to apply data minimization and privacy-by-design principles, so that citizen PII is not unnecessarily exposed or retained.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL implement privacy by design, minimizing the collection, storage, and processing of PII to what is strictly necessary for each function.
2. THE SL-DLRBVP SHALL NOT store on the Hyperledger Fabric blockchain any PII including citizen names, national IDs, phone numbers, email addresses, residential addresses, identity documents, or financial information.
3. THE Verification_Portal SHALL expose only approved public fields and SHALL NOT expose owner names, contact details, national IDs, or other PII to unauthenticated or unauthorized users.
4. THE SL-DLRBVP SHALL implement access controls ensuring that a Citizen can access only their own PII, and that Officers can access PII only for parcels and applications within their assigned scope.
5. THE SL-DLRBVP SHALL NOT implement unrestricted owner-name public searching. — LEGAL_VALIDATION_REQUIRED for permissible public search fields under Sierra Leonean law and data protection regulations
6. THE SL-DLRBVP SHALL implement a data retention policy defining retention periods for each data category. — LEGAL_VALIDATION_REQUIRED for statutory retention requirements under Sierra Leonean law

---

### Requirement 19: Non-Functional Requirements — Performance and Scalability

**User Story:** As a system architect, I want the platform to meet defined performance targets under realistic load, so that the system remains responsive as adoption grows.

#### Acceptance Criteria

1. WHEN a public certificate verification request is received, THE Verification_Portal SHALL return a verification result within 3 seconds under normal operating load.
2. WHEN a parcel spatial overlap query is executed, THE GIS_Engine SHALL return results within 5 seconds for a parcel database of up to 500,000 registered parcels.
3. THE SL-DLRBVP SHALL support at least 500 concurrent authenticated users in the MVP deployment without degradation of response times beyond 150% of baseline.
4. THE SL-DLRBVP SHALL implement database connection pooling, spatial indexing, and query optimization to maintain performance targets.
5. THE SL-DLRBVP SHALL implement pagination on all list endpoints returning more than 20 records.
6. THE SL-DLRBVP SHALL NOT execute a Hyperledger Fabric query for ordinary UI read operations; the operational database SHALL be the authoritative read source for non-verification use cases.
7. THE SL-DLRBVP SHALL be designed as a modular monolith in the MVP phase, with service boundaries designed to permit future extraction into independent services if scaling requirements justify it.

---

### Requirement 20: Non-Functional Requirements — Reliability and Availability

**User Story:** As the national land authority, I want the platform to be reliable and recoverable, so that critical land records are never lost and services can be restored quickly after an incident.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL implement automated daily database backups with encrypted backup storage.
2. THE SL-DLRBVP SHALL implement automated replication of Document_Store objects to a secondary storage location.
3. THE SL-DLRBVP SHALL support point-in-time recovery for the operational database.
4. THE SL-DLRBVP SHALL define and document Recovery Point Objective (RPO) and Recovery Time Objective (RTO) targets before production deployment. — LEGAL_VALIDATION_REQUIRED for any government-mandated availability SLAs
5. THE SL-DLRBVP SHALL implement health check endpoints for all backend services, enabling automated infrastructure monitoring.
6. THE SL-DLRBVP SHALL implement centralized structured logging using a format compatible with OpenTelemetry or ELK-compatible tooling.

---

### Requirement 21: Non-Functional Requirements — Usability and Accessibility

**User Story:** As a Citizen with limited technical experience, I want a clear, simple interface, so that I can complete land registration tasks without needing technical training.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL provide a responsive web interface functioning correctly on mobile browsers, tablets, and desktop browsers.
2. THE SL-DLRBVP SHALL apply WCAG 2.1 Level AA color contrast requirements for all text and interactive elements. Note: full WCAG compliance requires manual testing with assistive technologies and expert accessibility review.
3. THE SL-DLRBVP SHALL use plain language in all citizen-facing interfaces and SHALL NOT expose blockchain technical terminology to Citizen or Public_User interfaces.
4. THE SL-DLRBVP SHALL provide step-by-step forms with progress indicators for multi-step workflows such as land registration applications.
5. THE SL-DLRBVP SHALL save application drafts automatically at regular intervals so that Citizens do not lose progress due to connectivity interruptions.
6. THE SL-DLRBVP SHALL display clear, actionable error messages that explain what went wrong and what the user should do next.
7. THE SL-DLRBVP SHALL request confirmation before any action that cannot be easily reversed, such as application submission or transfer initiation.

---

### Requirement 22: Non-Functional Requirements — Auditability

**User Story:** As a national auditor, I want a complete, tamper-evident audit trail of all system actions, so that any suspicious activity can be investigated and evidence preserved for legal proceedings.

#### Acceptance Criteria

1. THE Audit_Log SHALL record the following fields for every sensitive action: user ID, role, action type, timestamp, resource type, resource identifier, previous state, new state, IP address where legally appropriate, device or session reference, and blockchain transaction reference where applicable.
2. THE Audit_Log SHALL be implemented as an append-only store with no update or delete capability exposed to application-level users or ordinary administrators.
3. THE SL-DLRBVP SHALL audit all of the following action types: authentication events, application state transitions, parcel registrations, ownership registrations, ownership transfers, certificate issuances, certificate revocations, encumbrance registrations, encumbrance discharges, dispute creations, dispute state changes, document uploads, administrative configuration changes, and user management actions.
4. THE Audit_Log SHALL be searchable and filterable by authorized audit-level administrators using time range, user, action type, and resource identifier.
5. THE Blockchain_Service SHALL provide a secondary tamper-evident audit record for the most critical events, enabling cross-validation of the operational Audit_Log.

---

### Requirement 23: GIS Requirements

**User Story:** As a GIS engineer, I want a well-defined spatial data architecture, so that all parcel geometries are stored correctly, queried efficiently, and displayed accurately.

#### Acceptance Criteria

1. THE GIS_Engine SHALL use PostGIS as the spatial extension to PostgreSQL for all geometry storage and spatial query operations.
2. THE GIS_Engine SHALL use EPSG:32629 (WGS 84 / UTM Zone 29N) as the primary storage CRS for Sierra Leone cadastral data, transforming to EPSG:4326 for external display and API responses. — LEGAL_VALIDATION_REQUIRED
3. THE GIS_Engine SHALL create GiST spatial indexes on all parcel geometry columns to support efficient overlap detection and spatial searches.
4. THE GIS_Engine SHALL validate incoming polygons for: closure (first point equals last point), absence of self-intersections, minimum three boundary points, and coordinates within the geographic extent of Sierra Leone.
5. THE GIS_Engine SHALL support the following spatial operations: overlap detection, containment checking, adjacent parcel identification, area calculation, perimeter calculation, centroid calculation, and spatial search by bounding box or point.
6. THE SL-DLRBVP SHALL use GeoJSON as the standard format for parcel geometry exchange in API responses and requests.
7. THE Survey_Module SHALL support GPS coordinate capture with sub-metre accuracy targets where survey equipment allows, recording accuracy metadata alongside each captured point.
8. THE GIS_Engine SHALL support the following map layers: registered parcels, application boundaries, district boundaries, chiefdom boundaries, administrative boundaries, and base map tiles.
9. THE GIS_Engine SHALL support integration of OpenStreetMap base maps for the web interface and React Native compatible mapping libraries for the mobile application.
10. FOR ALL parcel polygons stored in the system, re-computing area from the stored geometry SHALL produce a result matching the recorded area within 0.01 square metres. (round-trip correctness property)

---

### Requirement 24: Blockchain Architecture Requirements

**User Story:** As the blockchain architect, I want a well-designed Hyperledger Fabric network, so that the permissioned ledger is secure, maintainable, and correctly scoped to its role as an audit layer.

#### Acceptance Criteria

1. THE Blockchain_Service SHALL use Hyperledger Fabric as the permissioned distributed ledger platform.
2. THE Blockchain_Service SHALL define at minimum the following Fabric chaincode modules: LandRegistryContract (parcel registration events), OwnershipContract (ownership and transfer events), CertificateContract (certificate issuance, revocation, verification), EncumbranceContract (encumbrance registration and discharge), and DisputeAuditContract (dispute event recording).
3. THE Blockchain_Service SHALL implement authorization within each chaincode module to prevent unauthorized state transitions, with endorsement policies requiring multi-organizational approval for high-value events.
4. THE Blockchain_Service SHALL configure Membership Service Providers (MSPs) for each participating Fabric organization.
5. THE Blockchain_Service SHALL implement a channel strategy separating public land registry events from sensitive inter-organizational communications where appropriate.
6. THE Blockchain_Service SHALL use Private Data Collections for any on-chain information that must remain confidential to a subset of network participants.
7. WHEN a parcel is registered, THE Blockchain_Service SHALL execute the RegisterParcel function anchoring: parcel identifier, registration event type, officer reference, timestamp, and parcel record hash.
8. WHEN ownership is transferred, THE Blockchain_Service SHALL execute the TransferOwnership function anchoring: parcel identifier, previous ownership record hash, new ownership record hash, transfer event type, officer reference, and timestamp.
9. THE Blockchain_Service SHALL provide a GetParcelHistory function enabling retrieval of the complete on-chain event history for any parcel identifier.
10. FOR ALL parcel registration events anchored to the blockchain, retrieving the event via GetParcelHistory SHALL return the same parcel identifier and event hash that was submitted. (round-trip correctness property)

---

### Requirement 25: Mobile Offline-First Architecture Requirements

**User Story:** As a Surveyor working in a remote area without internet connectivity, I want the mobile application to function fully offline so that I can complete field surveys and synchronize data when I return to connectivity.

#### Acceptance Criteria

1. THE Survey_Module SHALL implement an offline-first architecture using an encrypted local database on the mobile device, with WatermelonDB as the preferred local database technology due to its React Native compatibility, performance, and sync capabilities.
2. THE Survey_Module SHALL support offline authentication using securely cached credentials with a defined session duration, ensuring that Surveyors can access their assigned work without live network access.
3. WHILE the Survey_Module is offline, THE Survey_Module SHALL provide access to the Surveyor's assigned survey tasks, parcel boundary templates, cached map tiles for the assigned area, and previously submitted completed surveys.
4. WHEN the Survey_Module detects network connectivity restored, THE Survey_Module SHALL begin background synchronization of queued submissions without requiring manual user action.
5. THE Survey_Module SHALL implement synchronization conflict resolution using a last-server-wins policy for non-spatial metadata and a manual-review-required policy for geometry conflicts.
6. THE Survey_Module SHALL encrypt all locally stored survey data, photographs, and cached credentials using AES-256 with a device-bound key.
7. THE Survey_Module SHALL assess root and jailbreak detection and SHALL notify the user if the device appears to be rooted or jailbroken, as this may compromise local data security.
8. THE Survey_Module SHALL support background synchronization and push notification receipt even when the application is not in the foreground on supported platforms.
9. THE Survey_Module SHALL display a clear sync status indicator showing: fully synchronized, pending sync items count, sync in progress, and sync failed with retry option.
10. THE Survey_Module SHALL use bare React Native rather than Expo-managed workflow to accommodate the GPS, camera, offline database, background sync, and native GIS library requirements that exceed Expo's managed workflow capabilities.

---

### Requirement 26: Technology Stack Requirements

**User Story:** As the development team, I want the technology stack formally documented, so that all architectural decisions are recorded and consistent across all development phases.

#### Acceptance Criteria

1. THE SL-DLRBVP web frontend SHALL be implemented using Next.js with React and TypeScript.
2. THE SL-DLRBVP mobile application SHALL be implemented using bare React Native with TypeScript.
3. THE SL-DLRBVP backend API SHALL be implemented using Python FastAPI with Pydantic validation, Alembic database migrations, and an OpenAPI specification.
4. THE SL-DLRBVP primary database SHALL be PostgreSQL with the PostGIS extension; geometries SHALL be stored as PostGIS geometry types.
5. THE SL-DLRBVP blockchain layer SHALL use Hyperledger Fabric as a permissioned distributed ledger.
6. THE IAM_Service SHALL use Keycloak supporting OAuth 2.0, OpenID Connect, RBAC, and MFA.
7. THE Document_Store SHALL use MinIO or an S3-compatible object storage service.
8. THE SL-DLRBVP SHALL use Docker and Docker Compose for development environment configuration and Kubernetes for production deployments.
9. THE SL-DLRBVP SHALL use GitHub Actions for CI/CD pipeline automation.
10. THE SL-DLRBVP SHALL use Prometheus and Grafana for metrics collection and visualization, and OpenTelemetry-compatible structured logging for observability.

---

### Requirement 27: Repository and Project Structure Requirements

**User Story:** As a developer, I want a well-organized monorepo structure, so that all components are consistently organized and code sharing between packages is straightforward.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL use a monorepo strategy with the following top-level structure: apps/ (web, mobile, api), blockchain/ (network, chaincode, scripts), packages/ (shared-types, validation, ui), infrastructure/ (docker, kubernetes, nginx), docs/, scripts/, and README.md.
2. THE SL-DLRBVP SHALL use consistent naming conventions across all packages: snake_case for database fields and tables, camelCase for TypeScript identifiers, kebab-case for package names and file names.
3. THE SL-DLRBVP SHALL maintain separate environment configurations for local, development, testing, staging, and production environments.
4. THE SL-DLRBVP SHALL provide a .env.example file in each application directory documenting all required environment variables without committing actual secret values.
5. THE SL-DLRBVP SHALL pin all dependency versions to exact versions rather than open ranges to ensure reproducible builds.

---

### Requirement 28: API Design Requirements

**User Story:** As a developer, I want a consistently designed versioned REST API, so that integrations are predictable and the API can evolve without breaking existing clients.

#### Acceptance Criteria

1. THE SL-DLRBVP backend API SHALL use versioned URL prefixes following the pattern /api/v1/{resource} for all endpoints.
2. THE SL-DLRBVP backend API SHALL return consistent response structures with success flag, data payload, pagination metadata where applicable, and error details following the format: { "success": false, "error": { "code": "ERROR_CODE", "message": "Human-readable message", "correlationId": "..." } }.
3. THE SL-DLRBVP backend API SHALL support pagination, filtering, sorting, and search on all collection endpoints.
4. THE SL-DLRBVP backend API SHALL include a correlation ID in every request and response for traceability.
5. THE SL-DLRBVP backend API SHALL be fully documented using OpenAPI 3.0 specifications, accessible via a Swagger UI in non-production environments.
6. THE SL-DLRBVP backend API SHALL implement the following resource groups: /api/v1/auth, /api/v1/users, /api/v1/parcels, /api/v1/surveys, /api/v1/applications, /api/v1/ownership, /api/v1/transfers, /api/v1/certificates, /api/v1/encumbrances, /api/v1/disputes, /api/v1/documents, /api/v1/verifications, /api/v1/maps, and /api/v1/admin.

---

### Requirement 29: Error Handling Requirements

**User Story:** As a developer, I want consistent error handling throughout the platform, so that errors are informative to authorized users while not exposing internal implementation details in production.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL NEVER return raw stack traces, database error messages, or internal implementation details in API responses in production environments.
2. WHEN an error occurs, THE SL-DLRBVP SHALL return a structured error response containing a standardized error code, a human-readable message, and a correlation ID.
3. THE SL-DLRBVP SHALL log detailed internal error information including stack traces, query details, and context to the centralized logging system for authorized investigation.
4. THE SL-DLRBVP SHALL distinguish between client errors (4xx), server errors (5xx), and blockchain-layer errors in its error code taxonomy.
5. IF a spatial overlap is detected, THEN THE GIS_Engine SHALL return error code PARCEL_OVERLAP with a message identifying the conflicting parcel identifiers.

---

### Requirement 30: MVP Scope and Success Definition

**User Story:** As the project sponsor, I want a clearly defined MVP scope and measurable success criteria, so that we can assess readiness for the pilot deployment.

#### Acceptance Criteria

1. THE MVP SHALL implement the following capabilities as the minimum viable set: user authentication with RBAC, land registration application workflow, parcel GIS management with overlap detection, surveyor field workflow with offline support, ownership registration, blockchain anchoring for registration and transfer events, digital certificate generation, QR code verification, ownership history, ownership transfer workflow, and audit logging.
2. THE MVP SHALL be deployed as a pilot in a single controlled district before national rollout, with the pilot district to be determined by the national land authority. — LEGAL_VALIDATION_REQUIRED
3. THE SL-DLRBVP MVP SHALL be considered successful when: at least one complete land registration workflow from application to certificate issuance has been executed end-to-end, at least one complete ownership transfer workflow has been executed, at least one certificate has been verified via the public verification portal, at least one survey has been completed offline and successfully synchronized, and all blockchain anchoring events are verifiable on the Fabric ledger.
4. THE SL-DLRBVP SHALL be considered ready for national rollout consideration only after pilot evaluation, stakeholder review, security audit, and national land authority approval.
5. THE SL-DLRBVP SHALL defer the following features to post-MVP phases: AI-assisted anomaly detection, full multi-district Fabric organization expansion, direct tax system integration, court system integration, national identity system integration, advanced reporting analytics, data migration tooling for historical records, and SMS direct delivery.

---

### Requirement 31: Data Migration Strategy Requirements

**User Story:** As the national land authority, I want a defined migration strategy for historical land records, so that existing paper and digital records can be incorporated into the new system without compromising data integrity.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL provide a data migration module supporting the following pipeline: digitization → OCR or manual capture → validation → deduplication → ownership verification → georeferencing → parcel reconstruction → legal approval → database import → blockchain anchoring.
2. THE SL-DLRBVP SHALL treat data migration as a distinct authorized workflow requiring Officer and District_Admin approval for each migrated record batch.
3. THE SL-DLRBVP SHALL NEVER perform a bulk silent import of historical records without individual record validation and authorized approval.
4. THE SL-DLRBVP SHALL flag all migrated records with a migration origin marker distinguishing them from natively registered parcels.
5. IF a migrated parcel boundary overlaps an existing registered parcel, THEN THE GIS_Engine SHALL flag the conflict and route it to an Officer for resolution before completing the import.

---

### Requirement 32: Integration Architecture Requirements

**User Story:** As the systems architect, I want adapter interfaces for future system integrations, so that the platform can connect to national identity, tax, court, and banking systems without requiring architectural rework.

#### Acceptance Criteria

1. THE SL-DLRBVP SHALL implement adapter interfaces for the following potential future integrations: national identity verification system, payment and tax systems, banking and mortgage systems, court case management systems, SMS gateway services, email delivery services, and existing legacy land information systems.
2. THE SL-DLRBVP SHALL NOT hardcode dependencies on any external system in the MVP; all external integrations SHALL be invoked through defined adapter interfaces with stub implementations where the real system is not yet available.
3. WHEN an integration adapter is unavailable or returns an error, THE SL-DLRBVP SHALL degrade gracefully, completing the internal workflow and flagging the external integration step for manual follow-up rather than failing the entire transaction.

---

### Requirement 33: Development Methodology and Milestone Requirements

**User Story:** As the project manager, I want a defined development methodology and milestone roadmap, so that progress can be tracked and delivery is phased appropriately.

#### Acceptance Criteria

1. THE SL-DLRBVP development team SHALL follow an iterative delivery methodology with defined phases corresponding to the 24 development phases specified in the master requirements, delivering working tested software at the end of each phase.
2. THE SL-DLRBVP SHALL maintain phase-by-phase documentation including architecture decisions, API changes, database changes, security review notes, and test results as part of each phase deliverable.
3. THE SL-DLRBVP development SHALL follow the phase order: Phase 0 (Discovery), Phase 1 (Requirements), Phase 2 (Architecture), Phase 3 (Database), Phase 4 (Fabric Network), Phase 5 (Backend Foundation), Phase 6 (IAM), Phase 7 (GIS Module), Phase 8 (Registration), Phase 9 (Surveyor Mobile), Phase 10 (Citizen Mobile), Phase 11 (Government Web Portal), Phase 12 (Blockchain Integration), Phase 13 (Transfers), Phase 14 (Encumbrances), Phase 15 (Disputes), Phase 16 (Certificates), Phase 17 (Public Portal), Phase 18 (Notifications), Phase 19 (Reporting), Phase 20 (Security Hardening), Phase 21 (Testing), Phase 22 (DevOps), Phase 23 (Pilot), Phase 24 (National Scale).
4. THE SL-DLRBVP SHALL complete a security review at the end of Phase 20 before pilot deployment, including threat modelling, penetration testing planning, and OWASP assessment.
5. WHEN Phase 23 pilot deployment is initiated, THE SL-DLRBVP SHALL have completed Phases 5 through 22 and SHALL have obtained sign-off from the national land authority on pilot readiness criteria.

---

### Requirement 34: Correctness Properties for Property-Based Testing

**User Story:** As a QA engineer, I want formal correctness properties defined for the most critical system behaviors, so that property-based tests can verify that the system maintains invariants across a wide range of inputs.

#### Acceptance Criteria

1. FOR ALL parcel registration events anchored to the Blockchain_Service, retrieving the event record SHALL return a parcel identifier and hash identical to those submitted at registration time. (round-trip: blockchain anchor → blockchain retrieval)
2. FOR ALL certificate documents generated by the Certificate_Service, computing the SHA-256 hash of the stored certificate document SHALL match the hash stored in the certificate database record and anchored to the Blockchain_Service. (invariant: document hash integrity)
3. FOR ALL valid parcel polygon geometries stored in the GIS_Engine, re-computing the area from the stored geometry SHALL return a value matching the stored area within 0.01 square metres. (invariant: geometric area consistency)
4. FOR ALL ownership transfer operations, the sum of ownership interest percentages for active ownership records on a parcel SHALL equal 100 at all times after a completed transfer. (invariant: ownership interest completeness)
5. FOR ALL application state transitions, applying the same transition to the same state SHALL produce the same result state regardless of the order in which unrelated concurrent operations occurred. (confluence: state machine determinism)
6. FOR ALL documents uploaded to the Document_Store, uploading a document, retrieving it, and computing its SHA-256 hash SHALL produce the same hash as was recorded at upload time. (round-trip: document storage integrity)
7. FOR ALL survey geometry submissions, parsing the submitted GeoJSON, serializing it back to GeoJSON, and parsing it again SHALL produce a geometry equivalent to the original within floating-point tolerance. (round-trip: GeoJSON parse → serialize → parse)
8. FOR ALL users assigned a role, applying a permission check for an action permitted by that role SHALL return authorized, regardless of the sequence in which roles were assigned. (invariant: RBAC consistency)
9. FOR ALL parcel overlap detection queries, if parcel A overlaps parcel B, then the overlap query for parcel B SHALL also detect parcel A. (metamorphic: spatial overlap symmetry)
10. WHEN a certificate is marked REVOKED in the Certificate_Service, subsequent verification requests for that certificate SHALL consistently return REVOKED status regardless of how many times the verification is called. (idempotence: certificate revocation status)

---

## Business Rules

1. Blockchain does not determine legal land ownership; authorized human Officers and administrators must approve all legally significant actions.
2. Sensitive PII must never be stored on the Hyperledger Fabric blockchain under any circumstances.
3. Historical ownership records, certificates, survey versions, document versions, dispute decisions, and blockchain transaction references must never be overwritten; immutable versioning is mandatory.
4. A parcel transfer must be blocked while an active mortgage or legal restriction prohibits the transfer under applicable law. — LEGAL_VALIDATION_REQUIRED
5. A parcel transfer must be reviewed when an active dispute is open against the parcel. — LEGAL_VALIDATION_REQUIRED for whether disputes legally block or merely flag transfers
6. Certificate QR codes must encode verification tokens or URLs, not sensitive data.
7. Every application state transition must be recorded in the Audit_Log.
8. No duplicate parcel geometries may be registered; overlap detection is mandatory before registration.
9. Document hashes must be computed and stored at upload time; retroactive hash computation after document modification is not permitted.
10. All survey submissions must bear a digital signature from the submitting Surveyor.
11. Data migration of historical records requires individual record validation and authorized Officer approval; bulk silent imports are prohibited.
12. Rate limiting must be applied to all public-facing endpoints.
13. The system must support multiple ownership interest types: sole, joint, family, institutional, community, with percentage interests where applicable.
14. Blockchain anchoring failures must not block the completion of off-chain registration workflows; failed anchor operations must be queued for retry and flagged for administrator attention.
15. AI assistance is permitted for anomaly detection, document classification, duplicate detection, and data quality checks; AI must not autonomously determine legal ownership or resolve disputes.

---

## Major Assumptions

1. Sierra Leone's national land authority will designate at least two institutional Fabric organizations to participate in the permissioned blockchain network.
2. Licensed surveyors operating in the field will have access to GPS-capable Android mobile devices.
3. The national land authority will provide legal validation for items marked LEGAL_VALIDATION_REQUIRED before those requirements are implemented.
4. Sierra Leone has or will establish a legal framework for digital land certificates, electronic signatures, and digital land registration processes before the platform goes live. — LEGAL_VALIDATION_REQUIRED
5. An appropriate coordinate reference system will be confirmed by Sierra Leone surveying authorities; the architecture assumes EPSG:32629 pending official confirmation.
6. Internet connectivity, while variable, is sufficient for background synchronization when surveyors return from field work.
7. The pilot district will have sufficient existing parcel data and Officer capacity to conduct a meaningful pilot evaluation.
8. The Ministry or agency responsible for land will provide administrative and budget support for cloud infrastructure or on-premise server hosting.

---

## Major Constraints

1. Blockchain must be Hyperledger Fabric; no other blockchain platform is permitted.
2. Mobile application must be React Native; Flutter is not permitted.
3. Backend API must use Python FastAPI unless a compelling architectural justification is documented.
4. Database must use PostgreSQL with PostGIS; no alternative spatial database is permitted.
5. The system must not become a cryptocurrency, token, or NFT platform under any circumstances.
6. PII must not be stored on-chain under any circumstances.
7. Production deployment must not begin without security review and national land authority sign-off.
8. Sensitive government land records require data residency within Sierra Leone or an approved hosting jurisdiction. — LEGAL_VALIDATION_REQUIRED

---

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Legal framework for digital land registration not yet established | High | Critical | Mark all legally dependent requirements as LEGAL_VALIDATION_REQUIRED; proceed with technical implementation in parallel while legal framework is developed |
| Variable internet connectivity limiting mobile functionality | High | High | Offline-first architecture mandatory; background sync; conflict resolution |
| Resistance to system adoption by existing officers | Medium | High | Phased rollout; training programs; simple UX; pilot before national rollout |
| Parcel boundary data quality for historical records | High | High | Mandatory validation pipeline for migration; no bulk silent imports |
| Hyperledger Fabric operational complexity | Medium | Medium | Dedicated blockchain phase; detailed Fabric setup documentation; development network first |
| Security breach of land records | Low | Critical | OWASP controls; MFA; audit logs; encryption; penetration testing before go-live |
| Surveyor device loss with cached sensitive data | Medium | High | Local encryption; remote wipe capability; cached credential session limits |
| Overlap between customary and formally registered parcels | High | High | GIS overlap detection; dispute workflow; LEGAL_VALIDATION_REQUIRED for customary tenure |
| Scope creep from integrations | Medium | Medium | Adapter interfaces with stubs; integrations deferred post-MVP |
| Performance degradation with large parcel datasets | Medium | Medium | Spatial indexing; query optimization; performance testing before pilot |

---

## Privacy Requirements Summary

- Data minimization: collect only what is strictly required for each function.
- PII stored off-chain only: names, IDs, contacts, addresses, documents.
- Public verification exposes only approved non-PII fields.
- Role-scoped access to PII enforced at API and application layers.
- Unrestricted public owner-name searching is not permitted. — LEGAL_VALIDATION_REQUIRED
- Data retention policy required before production. — LEGAL_VALIDATION_REQUIRED
- Encrypted storage for all PII at rest (AES-256).
- Encrypted transit for all data (TLS 1.2+).

---

## Preliminary Technology Decision Record

| Decision | Choice | Rationale |
|----------|--------|-----------|
| Web frontend framework | Next.js + React + TypeScript | Server-side rendering for SEO, strong TypeScript support, established ecosystem |
| Mobile framework | Bare React Native + TypeScript | Required for native GPS, camera, offline DB, background sync; Expo managed workflow insufficient for these requirements |
| Backend API | Python FastAPI | High performance, native async support, Pydantic validation, automatic OpenAPI generation, no compelling reason to use NestJS |
| Primary database | PostgreSQL + PostGIS | Mandatory spatial support; PostGIS is the production standard for cadastral data |
| Blockchain | Hyperledger Fabric | Permissioned network; no public ledger; organizational MSPs; private data collections; mandated by project requirements |
| IAM | Keycloak | Open-source, OAuth2/OIDC, RBAC, MFA, government deployable |
| Object storage | MinIO | S3-compatible, self-hostable, suitable for on-premise or cloud deployment in Sierra Leone |
| Mobile local DB | WatermelonDB | React Native native performance, lazy loading, built-in sync adapter framework |
| Storage CRS | EPSG:32629 (UTM Zone 29N) | Metre-based projection appropriate for Sierra Leone; pending legal validation |
| Container orchestration | Docker Compose (dev) / Kubernetes (prod) | Industry standard; enables cloud and on-premise deployment |
| CI/CD | GitHub Actions | Integrated with source control; no additional tooling required |
| Observability | Prometheus + Grafana + OpenTelemetry | Open-source; self-hostable; compatible with cloud-native environments |
| Architecture style | Modular monolith (MVP) | Avoids premature microservices complexity; boundaries designed for future extraction |

---

## Phase 1 Deliverables

Upon completion of Phase 0, the following Phase 1 deliverables must be produced:

1. Software Requirements Specification (SRS) — a formal document expanding each functional requirement into detailed specification
2. Complete user role definitions with permission matrices
3. Detailed user stories with acceptance criteria for each user category
4. Business rules catalogue with legal validation status
5. Workflow diagrams for land registration, ownership transfer, and dispute management
6. System boundary definition and context diagram (C4 Level 1)
7. Data flow diagrams for the primary system flows
8. Non-functional requirements specification with measurable targets
9. Preliminary data model sketch identifying core entities and relationships
10. Risk register with mitigation plans and owners
