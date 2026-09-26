# Design Document

## Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP)
### Phase 0 — System Architecture and Design

---

## Overview

The SL-DLRBVP is a production-grade national digital infrastructure platform for Sierra Leone, combining a GIS-enabled land registry, permissioned blockchain audit layer, mobile offline surveying capability, and a public verification portal into a single cohesive system. This document describes the full system architecture for Phase 0 — establishing the foundational design decisions that all subsequent implementation phases will follow.

The platform is built on a **modular monolith** architecture in the MVP phase. Domain boundaries are defined clearly enough that individual modules can be extracted into independent services in later phases without requiring a full architectural rewrite. The three primary runtime deployables are: the **web frontend** (Next.js), the **mobile application** (bare React Native), and the **backend API** (Python FastAPI). These communicate with a shared **PostgreSQL/PostGIS** database, a **MinIO** object store, a **Keycloak** identity server, and a **Hyperledger Fabric** permissioned blockchain network.

### Design Principles

1. **Blockchain is an audit layer, not the system of record.** The operational PostgreSQL database is the authoritative read source for all ordinary application operations. The Fabric ledger provides tamper-evident anchoring for critical state transitions.
2. **Privacy by design.** PII never touches the blockchain. Public interfaces expose only approved non-PII fields.
3. **Offline-first mobile.** The Surveyor workflow must function without network connectivity. Architecture decisions cascade from this constraint.
4. **Human oversight of legal determinations.** No automated system autonomously approves legal ownership. Officers and administrators are always in the approval path.
5. **Modular, not over-engineered.** The MVP avoids unnecessary Kafka, microservices overhead, or distributed tracing complexity. Clean domain separation allows later extraction.
6. **Fail-safe blockchain integration.** A Fabric anchoring failure must not block off-chain registration completion. Retry queues and administrator alerts handle failures asynchronously.

---

## Architecture

### C4 Level 1 — System Context

The following diagram shows the SL-DLRBVP and all external actors and systems it interacts with.

```mermaid
C4Context
    title SL-DLRBVP System Context

    Person(citizen, "Citizen / Landowner", "Submits applications, tracks parcels, downloads certificates via web or mobile")
    Person(surveyor, "Surveyor / Field Officer", "Captures GPS boundaries offline via mobile application")
    Person(officer, "Land Registration Officer", "Reviews applications, registers parcels, issues certificates via web portal")
    Person(districtAdmin, "District Administrator", "Manages district operations, assigns cases, reviews transfers")
    Person(nationalAdmin, "National Administrator", "System-wide configuration, user management, blockchain node management")
    Person(publicUser, "Public User", "Verifies certificates and parcel status without authentication")
    Person(communityAuth, "Community / Customary Authority", "Participates in customary land workflows")
    Person(financialInst, "Financial Institution", "Registers mortgages and verifies encumbrances")

    System(slDlrbvp, "SL-DLRBVP Platform", "National land registry with GIS management, blockchain anchoring, offline surveying, and public verification")

    System_Ext(fabric, "Hyperledger Fabric Network", "Permissioned blockchain for tamper-evident event anchoring")
    System_Ext(keycloak, "Keycloak IAM", "OAuth 2.0 / OIDC identity and access management")
    System_Ext(minio, "MinIO Object Storage", "Encrypted document, photo, and certificate storage")
    System_Ext(sms, "SMS Gateway (Future)", "SMS notifications via adapter — not in MVP")
    System_Ext(email, "Email Service", "SMTP/transactional email for notifications")
    System_Ext(osm, "OpenStreetMap", "Base map tiles for web and mobile mapping")
    System_Ext(nationalId, "National Identity System (Future)", "Identity verification adapter — not in MVP")
    System_Ext(taxSystem, "Tax / Payment System (Future)", "Tax verification adapter — not in MVP")

    Rel(citizen, slDlrbvp, "Submits applications, tracks status, downloads certificates", "HTTPS")
    Rel(surveyor, slDlrbvp, "Captures survey data offline, synchronizes via HTTPS")
    Rel(officer, slDlrbvp, "Reviews, approves, registers parcels", "HTTPS")
    Rel(districtAdmin, slDlrbvp, "Manages district operations", "HTTPS")
    Rel(nationalAdmin, slDlrbvp, "Configures system, manages users", "HTTPS")
    Rel(publicUser, slDlrbvp, "Verifies certificates, checks parcel status", "HTTPS")
    Rel(communityAuth, slDlrbvp, "Participates in customary workflows", "HTTPS")
    Rel(financialInst, slDlrbvp, "Registers mortgages, verifies encumbrances", "HTTPS")

    Rel(slDlrbvp, fabric, "Anchors cryptographic proofs and state transitions", "gRPC/TLS")
    Rel(slDlrbvp, keycloak, "Authenticates users, validates JWT tokens", "HTTPS/OIDC")
    Rel(slDlrbvp, minio, "Stores and retrieves encrypted documents", "S3 API/HTTPS")
    Rel(slDlrbvp, email, "Sends notification emails", "SMTP/TLS")
    Rel(slDlrbvp, osm, "Loads base map tiles", "HTTPS")
    Rel(slDlrbvp, sms, "SMS notifications (future)", "HTTPS/adapter")
    Rel(slDlrbvp, nationalId, "Identity verification (future)", "HTTPS/adapter")
    Rel(slDlrbvp, taxSystem, "Tax verification (future)", "HTTPS/adapter")
```

### C4 Level 2 — Container Architecture

```mermaid
C4Container
    title SL-DLRBVP Container Architecture

    Person(user, "Users", "All roles: Citizens, Surveyors, Officers, Admins, Public")

    System_Boundary(platform, "SL-DLRBVP Platform") {
        Container(webApp, "Web Application", "Next.js / React / TypeScript", "Server-side rendered web portal for citizens, officers, admins, and public verification")
        Container(mobileApp, "Mobile Application", "Bare React Native / TypeScript", "Offline-first app for surveyors and citizens; GPS, camera, WatermelonDB local store")
        Container(apiGateway, "API Gateway / Reverse Proxy", "Nginx", "TLS termination, routing, rate limiting, CORS enforcement")
        Container(backendApi, "Backend API", "Python FastAPI", "Modular monolith: auth, parcels, surveys, applications, ownership, transfers, certificates, encumbrances, disputes, documents, notifications, admin")
        Container(workerService, "Background Worker", "Python / Celery + Redis", "Async tasks: blockchain anchoring, document hashing, notifications, sync processing, report generation")
        Container(db, "Operational Database", "PostgreSQL 15 + PostGIS 3", "Primary system of record: parcels, ownership, surveys, applications, certificates, disputes, audit log")
        Container(redis, "Cache / Queue", "Redis", "Task queue for Celery workers, session cache, rate-limit counters")
        Container(fabricClient, "Fabric Client Service", "Python / fabric-sdk-py", "Submits transactions to Hyperledger Fabric; isolated within backend monolith as a service module")
        Container(keycloakServer, "Keycloak IAM Server", "Keycloak 24+", "OAuth 2.0 / OIDC, RBAC, MFA, token management")
        Container(minioServer, "Object Storage", "MinIO", "Encrypted document storage: deeds, photos, survey files, certificates")
        Container(fabricNetwork, "Hyperledger Fabric Network", "Fabric 2.5", "Permissioned ledger: parcel, ownership, certificate, encumbrance, dispute chaincode")
        Container(prometheusStack, "Observability Stack", "Prometheus + Grafana + Loki", "Metrics, dashboards, structured log aggregation")
    }

    Rel(user, webApp, "Accesses via browser", "HTTPS")
    Rel(user, mobileApp, "Accesses via Android / iOS", "HTTPS / Offline")
    Rel(webApp, apiGateway, "API requests", "HTTPS")
    Rel(mobileApp, apiGateway, "API requests when online", "HTTPS")
    Rel(apiGateway, backendApi, "Proxied requests", "HTTP")
    Rel(backendApi, db, "Reads / writes domain data", "TCP/PostgreSQL")
    Rel(backendApi, redis, "Enqueues async tasks, session cache", "TCP/Redis")
    Rel(backendApi, minioServer, "Stores / retrieves documents", "S3 API")
    Rel(backendApi, keycloakServer, "JWKS token validation, user provisioning", "HTTPS/OIDC")
    Rel(workerService, db, "Reads tasks, writes results", "TCP/PostgreSQL")
    Rel(workerService, fabricClient, "Submits blockchain transactions", "In-process call")
    Rel(workerService, minioServer, "Reads documents for hashing", "S3 API")
    Rel(fabricClient, fabricNetwork, "Submit / query transactions", "gRPC/TLS")
    Rel(backendApi, prometheusStack, "Exposes /metrics endpoint", "HTTP")
    Rel(workerService, prometheusStack, "Worker metrics", "HTTP")
```

### C4 Level 3 — Key Components (Backend API)

```mermaid
C4Component
    title Backend API — Key Internal Components

    Container_Boundary(api, "Backend API (FastAPI Modular Monolith)") {
        Component(authModule, "Auth Module", "FastAPI Router + Keycloak middleware", "JWT validation, token introspection, role extraction, session handling")
        Component(parcelModule, "Parcel Module", "FastAPI Router + Service + Repository", "Parcel CRUD, GIS geometry validation, spatial overlap detection, parcel ID assignment")
        Component(surveyModule, "Survey Module", "FastAPI Router + Service + Repository", "Survey intake, geometry validation, digital signature verification, conflict detection")
        Component(applicationModule, "Application Module", "FastAPI Router + Service + Repository + Workflow Engine", "Registration application lifecycle, state machine transitions, document attachment, notification triggers")
        Component(ownershipModule, "Ownership Module", "FastAPI Router + Service + Repository", "Ownership registration, transfer processing, multi-party consent, history management")
        Component(certificateModule, "Certificate Module", "FastAPI Router + Service + Repository", "Certificate generation (PDF), SHA-256 hashing, QR token creation, revocation, verification")
        Component(encumbranceModule, "Encumbrance Module", "FastAPI Router + Service + Repository", "Mortgage, lease, caveat, restriction lifecycle — checks on transfer path")
        Component(disputeModule, "Dispute Module", "FastAPI Router + Service + Repository", "Dispute creation, state transitions, evidence management, resolution recording")
        Component(documentModule, "Document Module", "FastAPI Router + Service + Repository", "File upload, SHA-256 hash computation, MinIO storage, malware scan integration, version history")
        Component(notificationModule, "Notification Module", "Service + Template Engine", "In-app, email, push notification dispatch — triggered by domain events")
        Component(adminModule, "Admin Module", "FastAPI Router + Service", "User management, role assignment, district configuration, system settings, audit log query")
        Component(verificationModule, "Verification Module", "FastAPI Router + Service", "Public certificate verification, QR token resolution, parcel status check")
        Component(gisService, "GIS Service", "PostGIS Spatial Queries + Shapely", "Geometry validation, overlap detection, CRS transformation, area/perimeter calculation, map layer queries")
        Component(blockchainService, "Blockchain Service", "fabric-sdk-py client", "Transaction building, endorsement submission, result recording — consumed by background worker")
        Component(auditService, "Audit Service", "Append-only log writer", "Records every sensitive action; consumed by all modules; no update/delete API")
        Component(workflowEngine, "Workflow Engine", "State machine library (transitions)", "Enforces application and transfer state machines; validates role-based transition authorization")
    }

    Rel(authModule, parcelModule, "Provides authenticated identity context")
    Rel(applicationModule, workflowEngine, "Delegates state transitions")
    Rel(applicationModule, gisService, "Requests overlap detection before approval")
    Rel(applicationModule, blockchainService, "Queues registration anchor on approval")
    Rel(ownershipModule, encumbranceModule, "Checks active encumbrances before transfer")
    Rel(ownershipModule, disputeModule, "Checks open disputes before transfer")
    Rel(certificateModule, blockchainService, "Queues certificate hash anchor on issuance")
    Rel(documentModule, gisService, "Validates survey geometry submissions")
    Rel(applicationModule, notificationModule, "Fires state-change notification events")
    Rel(parcelModule, auditService, "Logs all parcel modifications")
    Rel(ownershipModule, auditService, "Logs all ownership changes")
    Rel(blockchainService, auditService, "Logs anchoring success/failure")
```

### Deployment Architecture

```mermaid
graph TB
    subgraph Internet["Internet / CDN"]
        Browser["Browser Client"]
        MobileDevice["Android / iOS Device"]
    end

    subgraph DMZ["DMZ / Ingress Layer"]
        Nginx["Nginx Ingress Controller<br/>(TLS Termination, Rate Limiting)"]
        CF["Cloudflare / CDN (Optional)"]
    end

    subgraph AppLayer["Application Layer (Kubernetes)"]
        WebPod["Web App Pods<br/>(Next.js)"]
        ApiPod["API Pods<br/>(FastAPI × 3+)"]
        WorkerPod["Worker Pods<br/>(Celery × 2+)"]
        KeycloakPod["Keycloak Pod<br/>(HA mode)"]
    end

    subgraph DataLayer["Data Layer"]
        PG["PostgreSQL Primary<br/>+ PostGIS + Replica"]
        Redis["Redis Sentinel Cluster"]
        MinIO["MinIO Distributed<br/>(Multi-node)"]
    end

    subgraph BlockchainLayer["Hyperledger Fabric Network"]
        NLAPeer1["NLA Peer 1"]
        NLAPeer2["NLA Peer 2"]
        DistPeer1["District Peer 1"]
        Orderer1["Orderer 1 (Raft)"]
        Orderer2["Orderer 2 (Raft)"]
        Orderer3["Orderer 3 (Raft)"]
        NLACA["NLA Certificate Authority"]
        DistCA["District CA"]
    end

    subgraph Observability["Observability"]
        Prometheus["Prometheus"]
        Grafana["Grafana"]
        Loki["Loki (Logs)"]
        Sentry["Sentry (Errors)"]
    end

    Browser --> CF --> Nginx
    MobileDevice --> Nginx
    Nginx --> WebPod
    Nginx --> ApiPod
    Nginx --> KeycloakPod
    WebPod --> ApiPod
    ApiPod --> PG
    ApiPod --> Redis
    ApiPod --> MinIO
    ApiPod --> KeycloakPod
    WorkerPod --> PG
    WorkerPod --> Redis
    WorkerPod --> NLAPeer1
    NLAPeer1 --- NLAPeer2
    NLAPeer1 --- DistPeer1
    NLAPeer1 --> Orderer1
    Orderer1 --- Orderer2 --- Orderer3
    NLACA --> NLAPeer1
    DistCA --> DistPeer1
    ApiPod --> Prometheus
    WorkerPod --> Prometheus
    Prometheus --> Grafana
    ApiPod --> Loki
    ApiPod --> Sentry
```

---

## Components and Interfaces

### Technology Stack Decisions

#### Web Frontend — Next.js + React + TypeScript

Next.js is chosen over a pure SPA (Vite/CRA) because the public verification portal and citizen-facing pages benefit from server-side rendering for performance on low-bandwidth connections. App Router (Next.js 14+) enables granular React Server Components for data-heavy dashboard pages.

**Component library:** [Shadcn/ui](https://ui.shadcn.com/) built on Radix UI primitives and Tailwind CSS. Rationale: headless accessibility primitives satisfy WCAG 2.1 AA requirements; Tailwind avoids heavy CSS-in-JS runtime overhead; components ship as source files so they can be customized without fighting an upstream library's design decisions. Alternative (Ant Design, MUI) would introduce a heavier dependency and make accessibility customization harder.

**Mapping:** Leaflet with `react-leaflet` for parcel map display. OpenStreetMap tiles as the base layer. GeoJSON parcel overlays loaded from `/api/v1/maps`.

#### Mobile Application — Bare React Native (not Expo Managed)

**Decision: Bare React Native workflow.**

The Expo Managed workflow would prevent or complicate use of the following mandatory capabilities:

| Capability | Issue with Expo Managed |
|---|---|
| Native GPS accuracy APIs | Expo Location is fine, but custom GPS hardware integration requires bare workflow |
| WatermelonDB | Requires native JSI bridge — not compatible with Expo Go; needs bare workflow or Expo Dev Client |
| Background sync (BGTask) | Requires custom native modules on Android |
| SQLCipher encryption | Native module — not available in managed workflow |
| Root / jailbreak detection | Requires native modules |
| Custom camera with metadata | Expo Camera is limited for survey metadata capture |

Bare React Native with EAS Build is the correct choice. It adds initial setup overhead but is mandatory for the feature set.

**Mapping on mobile:** `react-native-maps` (Google Maps on Android, Apple Maps on iOS) for the base map with GeoJSON overlay rendering. `react-native-mapbox-gl` is an alternative offering better offline tile caching for field use — recommended for evaluation in Phase 9.

#### Backend API — Python FastAPI (Modular Monolith)

FastAPI with Python 3.12 using the following architectural patterns:
- **Service layer**: Business logic isolated from HTTP concerns
- **Repository pattern**: Database access abstracted behind repository interfaces, enabling unit testing without a live database
- **Dependency injection**: FastAPI's native `Depends()` system used for database sessions, auth context, and service instances
- **Async I/O**: All database and HTTP calls use `asyncpg` and `httpx` to avoid blocking the event loop
- **Pydantic v2**: Request/response schema validation with strict mode enabled

The monolith is organized as Python packages by domain (`app/domains/parcel/`, `app/domains/ownership/`, etc.), not by layer. Each domain package contains its router, service, repository, and schema files. Shared infrastructure (database, auth middleware, audit service) lives in `app/core/`.

#### Database — PostgreSQL 15 + PostGIS 3

PostgreSQL is the operational system of record. PostGIS provides spatial geometry storage, spatial indexing, and spatial query functions required for overlap detection, area calculation, and map layer queries.

**CRS Strategy for Sierra Leone Cadastral Mapping:**

| Context | CRS | EPSG | Rationale |
|---|---|---|---|
| Storage | WGS 84 / UTM Zone 29N | EPSG:32629 | Metre-based Cartesian projection covering Sierra Leone; enables accurate area/perimeter calculations in square metres |
| Display / API Exchange | WGS 84 (geographic) | EPSG:4326 | Standard for web maps, GeoJSON, and all external API responses |
| Survey Capture | WGS 84 (geographic) | EPSG:4326 | GPS devices output latitude/longitude in WGS84; transformed to EPSG:32629 at ingestion |
| Transformation | PostGIS `ST_Transform()` | — | Applied automatically at API ingestion (4326→32629) and API response serialization (32629→4326) |

**Note — LEGAL_VALIDATION_REQUIRED:** EPSG:32629 is architecturally correct for UTM Zone 29N, which covers Sierra Leone's longitude range (~-13° to -10°W). Official confirmation from the Office of the Surveyor General of Sierra Leone is required before production deployment.

Sierra Leone spans approximately 10°N–9°W to 13°N–9°W. The majority of the country lies within UTM Zone 29N. A small eastern portion may approach Zone 29/30 boundary. For cadastral purposes, a single zone (29N) is appropriate and consistent with neighboring countries' GIS practice for this region.

**Spatial Indexes:** GiST indexes on all `geometry` columns. BRIN indexes on `created_at` for time-range audit queries. B-tree indexes on UUIDs and parcel numbers.

#### Hyperledger Fabric — Permissioned Blockchain

See the dedicated Fabric Network Design section below.

#### IAM — Keycloak 24+

Keycloak handles all authentication and issues JWTs consumed by the FastAPI backend. The FastAPI auth middleware validates tokens using Keycloak's JWKS endpoint (cached with a 5-minute TTL) — no round-trip to Keycloak is needed per request. Role claims are extracted from `realm_access.roles` in the JWT payload.

The `python-keycloak` library handles admin-plane operations: user provisioning, role assignment, and group management from the backend admin module.

#### Object Storage — MinIO

MinIO runs in distributed mode (4+ nodes in production) providing S3-compatible API. All objects are encrypted at rest using server-side encryption. Bucket policies enforce that no object is publicly accessible; all access is via pre-signed URLs or server-mediated download through the backend API.

**Bucket structure:**
```
sl-dlrbvp-documents/
  applications/{application_id}/{document_id}
  surveys/{survey_id}/{filename}
sl-dlrbvp-certificates/
  {certificate_id}/{certificate_id}.pdf
sl-dlrbvp-photos/
  surveys/{survey_id}/{photo_id}
  parcels/{parcel_id}/{photo_id}
sl-dlrbvp-identity/
  users/{user_id}/identity-documents/{doc_id}
```

#### DevOps

- **Docker Compose** for local development: all services (API, DB, MinIO, Keycloak, Redis, Fabric dev network) launched with a single command
- **Kubernetes** for staging and production: Helm charts per service, HPA for API and Worker pods
- **GitHub Actions**: CI pipeline runs lint, type checks, unit tests, integration tests, and Docker image build on every PR; CD pipeline deploys to staging on merge to `main`
- **Nginx Ingress Controller**: TLS termination, rate limiting, CORS headers, request size limits for file uploads

### API Interface Conventions

**Base URL:** `/api/v1/{resource}`

**Standard success response:**
```json
{
  "success": true,
  "data": { ... },
  "pagination": {
    "page": 1,
    "pageSize": 20,
    "totalItems": 450,
    "totalPages": 23
  },
  "correlationId": "c8f3a1b2-..."
}
```

**Standard error response:**
```json
{
  "success": false,
  "error": {
    "code": "PARCEL_OVERLAP",
    "message": "The proposed parcel boundary overlaps parcel SL-WA-0024371.",
    "details": { "conflictingParcelIds": ["SL-WA-0024371"] },
    "correlationId": "c8f3a1b2-..."
  }
}
```

**API resource groups:**

| Prefix | Description |
|---|---|
| `/api/v1/auth` | Token exchange, refresh, logout |
| `/api/v1/users` | User profile management |
| `/api/v1/parcels` | Parcel CRUD, GIS operations, map layers |
| `/api/v1/surveys` | Survey submissions, assignments, sync |
| `/api/v1/applications` | Land registration application lifecycle |
| `/api/v1/ownership` | Ownership registration and history |
| `/api/v1/transfers` | Ownership transfer workflow |
| `/api/v1/certificates` | Certificate issuance, download, verification |
| `/api/v1/encumbrances` | Mortgage, caveat, restriction lifecycle |
| `/api/v1/disputes` | Dispute management and evidence |
| `/api/v1/documents` | Document upload, download, integrity check |
| `/api/v1/verifications` | Public certificate and parcel verification |
| `/api/v1/maps` | GeoJSON tile and layer endpoints |
| `/api/v1/admin` | User management, system configuration, reports |
| `/api/v1/notifications` | Notification preferences and history |
| `/api/v1/health` | Health check and readiness probes |

**Pagination, filtering, sorting** are supported on all collection endpoints via query parameters: `?page=1&pageSize=20&sortBy=created_at&sortDir=desc&filter[status]=SUBMITTED`.

**Correlation IDs** are generated by the Nginx ingress if not present in the incoming `X-Correlation-ID` header, then propagated through all downstream service calls and included in every response.

---

## Data Models

### Core Entity Relationships

```mermaid
erDiagram
    USER {
        uuid id PK
        uuid keycloak_id UK
        string email UK
        string role
        uuid person_id FK
        timestamp created_at
        timestamp updated_at
    }
    PERSON {
        uuid id PK
        string full_name
        string national_id_ref
        string phone_encrypted
        string address_encrypted
        timestamp created_at
    }
    PARCEL {
        uuid id PK
        string official_parcel_number UK
        string blockchain_identifier
        geometry boundary_geom
        float area_sqm
        float perimeter_m
        string tenure_type
        string land_use_type
        string status
        uuid district_id FK
        uuid chiefdom_id FK
        int geometry_version
        timestamp registered_at
        uuid registered_by FK
        timestamp created_at
    }
    PARCEL_GEOMETRY_HISTORY {
        uuid id PK
        uuid parcel_id FK
        geometry boundary_geom
        int version_number
        string change_reason
        uuid changed_by FK
        timestamp created_at
    }
    OWNERSHIP_INTEREST {
        uuid id PK
        uuid parcel_id FK
        uuid person_id FK
        string ownership_type
        float interest_percentage
        string tenure_type
        string legal_basis
        date effective_date
        date end_date
        uuid registered_by FK
        timestamp created_at
    }
    LAND_REGISTRATION_APPLICATION {
        uuid id PK
        string reference_number UK
        uuid applicant_id FK
        uuid parcel_id FK
        string status
        string rejection_reason
        timestamp submitted_at
        uuid assigned_officer_id FK
        timestamp created_at
        timestamp updated_at
    }
    APPLICATION_STATE_HISTORY {
        uuid id PK
        uuid application_id FK
        string from_state
        string to_state
        uuid transitioned_by FK
        string notes
        timestamp created_at
    }
    SURVEY {
        uuid id PK
        uuid application_id FK
        uuid assigned_surveyor_id FK
        geometry captured_geom
        float captured_area_sqm
        float accuracy_metres
        string status
        string digital_signature
        timestamp field_date
        timestamp submitted_at
        timestamp created_at
    }
    CERTIFICATE {
        uuid id PK
        string certificate_number UK
        uuid parcel_id FK
        uuid ownership_interest_id FK
        string status
        string sha256_hash
        string blockchain_tx_id
        string qr_token UK
        uuid issued_by FK
        timestamp issued_at
        uuid revoked_by FK
        timestamp revoked_at
        string revocation_reason
        timestamp created_at
    }
    ENCUMBRANCE {
        uuid id PK
        uuid parcel_id FK
        string encumbrance_type
        uuid holder_id FK
        string legal_reference
        date registration_date
        date discharge_date
        string blockchain_tx_id
        uuid registered_by FK
        timestamp created_at
    }
    DISPUTE {
        uuid id PK
        string reference_number UK
        uuid parcel_id FK
        string dispute_type
        string status
        uuid opened_by FK
        uuid assigned_officer_id FK
        string blockchain_tx_id
        timestamp opened_at
        timestamp resolved_at
        timestamp created_at
    }
    DOCUMENT {
        uuid id PK
        uuid owner_entity_id
        string owner_entity_type
        string document_type
        string storage_bucket
        string storage_key
        string sha256_hash
        string blockchain_tx_id
        int version_number
        uuid uploaded_by FK
        timestamp uploaded_at
        timestamp created_at
    }
    BLOCKCHAIN_EVENT {
        uuid id PK
        string fabric_tx_id UK
        string event_type
        string parcel_id_ref
        string payload_hash
        string status
        int retry_count
        timestamp anchored_at
        timestamp created_at
    }
    AUDIT_LOG {
        uuid id PK
        uuid user_id FK
        string user_role
        string action_type
        string resource_type
        uuid resource_id
        jsonb previous_state
        jsonb new_state
        string ip_address
        string session_id
        string blockchain_tx_id
        timestamp created_at
    }
    DISTRICT {
        uuid id PK
        string name
        string code UK
        geometry boundary_geom
        timestamp created_at
    }
    CHIEFDOM {
        uuid id PK
        uuid district_id FK
        string name
        geometry boundary_geom
        timestamp created_at
    }
    NOTIFICATION {
        uuid id PK
        uuid user_id FK
        string event_type
        string title
        string body
        boolean is_read
        string channel
        timestamp sent_at
        timestamp created_at
    }

    USER ||--o| PERSON : "has profile"
    PARCEL ||--o{ OWNERSHIP_INTEREST : "has interests"
    PARCEL ||--o{ PARCEL_GEOMETRY_HISTORY : "has versions"
    PARCEL ||--o{ LAND_REGISTRATION_APPLICATION : "subject of"
    PARCEL ||--o{ CERTIFICATE : "has certificates"
    PARCEL ||--o{ ENCUMBRANCE : "has encumbrances"
    PARCEL ||--o{ DISPUTE : "has disputes"
    PARCEL }|--|| DISTRICT : "within"
    PARCEL }|--o| CHIEFDOM : "within"
    LAND_REGISTRATION_APPLICATION ||--o{ APPLICATION_STATE_HISTORY : "has transitions"
    LAND_REGISTRATION_APPLICATION ||--o{ SURVEY : "requires"
    LAND_REGISTRATION_APPLICATION ||--o{ DOCUMENT : "has documents"
    OWNERSHIP_INTEREST }|--|| PERSON : "held by"
    CERTIFICATE }|--|| OWNERSHIP_INTEREST : "issued for"
    DISTRICT ||--o{ CHIEFDOM : "contains"
    USER ||--o{ NOTIFICATION : "receives"
    USER ||--o{ AUDIT_LOG : "generates"
```

### Parcel Identification Scheme

Every parcel has three distinct identifiers serving different purposes:

| Identifier | Example | Purpose | Immutability |
|---|---|---|---|
| **Database UUID** | `a3f7e291-8b4c-...` | Internal joins and foreign keys | Immutable after creation |
| **Official Parcel Number** | `SL-WA-0024371-C` | Human-readable official reference, QR codes, certificates | Immutable after registration |
| **Blockchain Identifier** | `SL-BC-a3f7e291` | On-chain reference — UUID prefix for disambiguation | Immutable after anchoring |

**Official Parcel Number format: `SL-{DISTRICT_CODE}-{SEQUENCE}-{CHECK}`**

- `SL` — Sierra Leone country prefix
- `{DISTRICT_CODE}` — 2-character uppercase district code (e.g., `WA` for Western Area, `BO` for Bo District, `KE` for Kono, etc.) — defined in the `districts` reference table
- `{SEQUENCE}` — 7-digit zero-padded sequence number within the district, generated from a PostgreSQL sequence per district
- `{CHECK}` — single uppercase character computed as a Luhn-style check character over the sequence digits, providing a basic error-detection mechanism for manual transcription

Example: `SL-WA-0024371-C`

**QR Code strategy:** The QR code encodes a verification URL, never raw data. Format: `https://verify.sl-dlr.gov.sl/v/{qr_token}` where `qr_token` is a cryptographically random 32-character URL-safe token stored in the `certificates.qr_token` column. The verification endpoint resolves the token to the certificate record and returns the public verification result.

### On-Chain vs Off-Chain Data Architecture

The separation between on-chain and off-chain data is fundamental to privacy compliance and system performance.

```mermaid
flowchart LR
    subgraph OffChain["Off-Chain — PostgreSQL + MinIO"]
        PII["PII Data\n(Names, IDs, Contacts,\nAddresses)"]
        Docs["Documents\n(Deeds, Photos,\nSurvey Plans, Certificates)"]
        FullRecords["Full Records\n(Applications, Survey details,\nDispute statements, Payments)"]
        AuditLog["Operational Audit Log\n(Full action history)"]
    end

    subgraph OnChain["On-Chain — Hyperledger Fabric"]
        ParcelEvents["Parcel Events\n(Parcel ID, Registration,\nTimestamp, Officer ref)"]
        OwnershipEvents["Ownership Events\n(Transfer hash, Previous\nstate hash, Timestamp)"]
        CertHashes["Certificate Hashes\n(SHA-256, Issue/revoke\nevents)"]
        DocHashes["Document Hashes\n(SHA-256 of critical docs)"]
        EncEvents["Encumbrance Events\n(Register/discharge,\nEncumbrance type)"]
        DisputeEvents["Dispute Events\n(Opened/resolved state,\nDecision outcome hash)"]
    end

    OffChain <-->|"Hash anchoring\n(Worker service)"| OnChain
    OffChain <-->|"Cross-validation\n(Verification endpoint)"| OnChain
```

**What goes on-chain and why:**

| Data | Justification |
|---|---|
| Parcel identifier | Non-sensitive identifier; required to anchor the correct parcel record |
| Registration / transfer event type | Event classification; no PII; required for audit trail |
| Cryptographic hashes of ownership records | Tamper-detection; hash reveals nothing about the content |
| Certificate SHA-256 hash | Enables independent verification of certificate authenticity |
| Document SHA-256 hashes (critical docs) | Enables proof that a specific deed existed at registration time |
| Timestamps | Required for ordering of immutable events |
| Officer/authority reference (UUID only) | Accountability; UUID does not expose PII |
| Previous state hash | Enables chain-of-custody verification |
| Fabric transaction ID | Cross-reference from operational database to ledger |

**What stays off-chain and why:**

| Data | Justification |
|---|---|
| Citizen names, national IDs, contacts | PII — immutable public ledger would make it impossible to comply with data deletion obligations |
| Identity documents, photographs | Binary data on a distributed ledger is impractical; MinIO with hash anchoring is the correct pattern |
| Full survey files | Same as above |
| Detailed dispute statements | Sensitive legal statements; may contain third-party PII |
| Payment and financial amounts | Financial PII; not appropriate on a shared ledger |
| Confidential government notes | Not appropriate for multi-organization distribution |

---

## Hyperledger Fabric Network Design

### Network Topology

```mermaid
graph TB
    subgraph Consortium["SL Land Registry Consortium"]
        subgraph NLA["National Land Authority Org (MLAFF)"]
            NLAPeer1["NLA Peer 1\n(anchor peer)"]
            NLAPeer2["NLA Peer 2\n(endorsing peer)"]
            NLACA["NLA Certificate Authority\n(Fabric CA)"]
            NLAOrderer1["NLA Orderer 1\n(Raft leader)"]
        end

        subgraph DistrictOrg["Representative District Authority Org"]
            DistPeer1["District Peer 1\n(anchor peer)"]
            DistCA["District Certificate Authority\n(Fabric CA)"]
            DistOrderer1["District Orderer 1\n(Raft follower)"]
        end

        subgraph Ordering["Raft Ordering Service (3-node minimum)"]
            NLAOrderer1
            DistOrderer1
            Orderer3["Tie-breaker Orderer 3\n(NLA or neutral)"]
        end
    end

    subgraph Channel["land-registry-channel"]
        CC1["LandRegistryContract\n(chaincode)"]
        CC2["OwnershipContract\n(chaincode)"]
        CC3["CertificateContract\n(chaincode)"]
        CC4["EncumbranceContract\n(chaincode)"]
        CC5["DisputeAuditContract\n(chaincode)"]
    end

    NLAPeer1 --> Channel
    NLAPeer2 --> Channel
    DistPeer1 --> Channel
    NLAOrderer1 --> Channel
    DistOrderer1 --> Channel
    Orderer3 --> Channel
    NLACA -.-> NLAPeer1
    NLACA -.-> NLAPeer2
    DistCA -.-> DistPeer1
```

### Organizations

**National Land Authority (NLA) / Ministry of Lands, Agriculture, Forestry and Food Security (MLAFF):**
- 2 peers (1 anchor + 1 endorsing)
- Dedicated Fabric CA
- Manages chaincode lifecycle
- Holds system-wide administrative MSP

**Representative District Authority:**
- 1 peer per participating district (anchor peer)
- Dedicated Fabric CA per district organization
- In the MVP, 1 district organization participates alongside NLA
- Additional district organizations join in Phase 24 (national scale)

**Ordering Service:**
- 3-node Raft configuration: 2 NLA orderers + 1 district orderer (ensures quorum even if one NLA orderer is unavailable)
- Raft consensus chosen over BFT (BFT available in Fabric 3.x) because Raft is battle-tested, simpler to operate, and appropriate for a two-organization consortium where the trust model does not require Byzantine fault tolerance
- All orderer communication uses mutual TLS

### Channel Strategy

A single **`land-registry-channel`** is used in the MVP. All chaincode modules are deployed on this channel. This simplifies operations, administration, and troubleshooting. Multi-channel architecture (e.g., separating sensitive inter-agency data) is deferred to Phase 24 when additional organizations join.

### Private Data Collections

Private Data Collections are configured for data that should only be visible to a subset of channel participants:

| Collection | Participants | Purpose |
|---|---|---|
| `nla-internal-notes` | NLA peers only | Internal officer notes on disputed registrations — not distributed to district peers |
| `inter-org-transfer-docs` | NLA + specific district | Cross-district transfer evidence not suitable for all organizations |

### Endorsement Policies

| Transaction Type | Endorsement Policy |
|---|---|
| RegisterParcel | `AND('NLA.peer', 'District.peer')` — requires both organizations |
| TransferOwnership | `AND('NLA.peer', 'District.peer')` — requires both organizations |
| IssueCertificate | `AND('NLA.peer', 'District.peer')` |
| RevokeCertificate | `AND('NLA.peer', 'District.peer')` |
| RegisterEncumbrance | `OR('NLA.peer', 'District.peer')` — either org can register |
| DischargeEncumbrance | `AND('NLA.peer', 'District.peer')` — discharge requires both |
| RecordDisputeOpened | `OR('NLA.peer', 'District.peer')` |
| RecordDisputeResolution | `AND('NLA.peer', 'District.peer')` — resolution requires both |
| DocumentHashAnchor | `OR('NLA.peer', 'District.peer')` |

### Chaincode Modules

**LandRegistryContract:**
```
RegisterParcel(parcelId, registrationEvent, officerRef, timestamp, parcelHash) → TxID
UpdateParcelReference(parcelId, newHash, officerRef, timestamp) → TxID
GetParcel(parcelId) → ParcelRecord
VerifyParcel(parcelId, hash) → bool
GetParcelHistory(parcelId) → []HistoryRecord
```

**OwnershipContract:**
```
RegisterOwnership(parcelId, ownershipHash, officerRef, timestamp) → TxID
TransferOwnership(parcelId, prevOwnershipHash, newOwnershipHash, officerRef, timestamp) → TxID
GetCurrentOwnership(parcelId) → OwnershipRecord
GetOwnershipHistory(parcelId) → []OwnershipRecord
VerifyOwnership(parcelId, ownershipHash) → bool
```

**CertificateContract:**
```
IssueCertificate(parcelId, certificateId, certHash, officerRef, timestamp) → TxID
RevokeCertificate(certificateId, reason, officerRef, timestamp) → TxID
SupersedeCertificate(oldCertId, newCertId, certHash, officerRef, timestamp) → TxID
VerifyCertificate(certificateId) → CertificateStatus
```

**EncumbranceContract:**
```
RegisterEncumbrance(parcelId, encumbranceId, encType, holderRef, registrationHash, timestamp) → TxID
DischargeEncumbrance(encumbranceId, dischargeHash, officerRef, timestamp) → TxID
GetActiveEncumbrances(parcelId) → []EncumbranceRecord
```

**DisputeAuditContract:**
```
RecordDisputeOpened(disputeId, parcelId, disputeType, officerRef, timestamp) → TxID
RecordDisputeStatus(disputeId, newStatus, officerRef, timestamp) → TxID
RecordDisputeResolution(disputeId, decisionHash, officerRef, timestamp) → TxID
```

All chaincode functions validate caller identity via MSP and enforce that the calling organization is authorized for the requested operation. State transitions that would violate the permitted sequence (e.g., discharging an already-discharged encumbrance) are rejected at the chaincode level.

---

## Security Architecture

### Authentication Flow

```mermaid
sequenceDiagram
    participant User as User (Browser/Mobile)
    participant Keycloak as Keycloak IAM
    participant API as FastAPI Backend
    participant JWKS as Keycloak JWKS Endpoint

    User->>Keycloak: 1. Login (username + password + MFA TOTP)
    Keycloak-->>User: 2. Authorization Code
    User->>Keycloak: 3. Exchange code for tokens
    Keycloak-->>User: 4. Access Token (JWT) + Refresh Token
    User->>API: 5. API request with Bearer {access_token}
    API->>JWKS: 6. Fetch public keys (cached 5 min TTL)
    JWKS-->>API: 7. RSA public key
    API->>API: 8. Validate JWT signature + claims (exp, iss, aud)
    API->>API: 9. Extract roles from realm_access.roles
    API->>API: 10. Enforce RBAC — check permission for endpoint
    API-->>User: 11. Response (authorized) or 401/403 (rejected)
    Note over User,API: Token refresh: User sends refresh_token to /api/v1/auth/refresh
    Note over User,API: Logout: Backend calls Keycloak logout endpoint to revoke session
```

### RBAC Permission Matrix

| Permission | Public User | Citizen | Surveyor | Officer | District Admin | National Admin | Financial Institution | Community Authority |
|---|---|---|---|---|---|---|---|---|
| Verify certificate (public) | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| View own applications | — | ✅ | — | — | — | — | — | — |
| Submit application | — | ✅ | — | — | — | — | — | — |
| View assigned surveys | — | — | ✅ | — | — | — | — | — |
| Submit survey | — | — | ✅ | — | — | — | — | — |
| Review applications | — | — | — | ✅ | ✅ | ✅ | — | — |
| Register parcel | — | — | — | ✅ | — | ✅ | — | — |
| Approve application | — | — | — | ✅ | ✅ | ✅ | — | — |
| Issue certificate | — | — | — | ✅ | — | ✅ | — | — |
| Revoke certificate | — | — | — | — | ✅ | ✅ | — | — |
| Register encumbrance | — | — | — | ✅ | ✅ | ✅ | ✅ | — |
| Discharge encumbrance | — | — | — | ✅ | ✅ | ✅ | ✅ | — |
| Open dispute | — | ✅ | — | ✅ | ✅ | ✅ | — | ✅ |
| Resolve dispute | — | — | — | — | ✅ | ✅ | — | — |
| Manage users | — | — | — | — | ✅ (district) | ✅ (all) | — | — |
| View audit logs | — | — | — | ✅ (own cases) | ✅ (district) | ✅ (all) | — | — |
| System configuration | — | — | — | — | — | ✅ | — | — |

### MFA Strategy

- **Officers, District Admins, National Admins, Financial Institutions:** TOTP (Time-based One-Time Password) via authenticator app is **mandatory**. Keycloak enforces this via realm policy — the user cannot complete login without configuring TOTP. Hardware FIDO2 keys are supported as an alternative for high-assurance accounts.
- **Citizens and Surveyors:** TOTP is **optional** but strongly encouraged. Citizens managing high-value parcels should be advised to enable it. Keycloak UI flow guides opt-in enrollment.
- **Public Users:** No authentication required.

### API Security

- **JWT validation** on all authenticated endpoints via `fastapi-authlib-keycloak` middleware
- **Rate limiting**: Nginx applies per-IP rate limits; Redis stores counters. Public verification endpoints: 60 req/min. Authentication endpoints: 10 req/min (brute-force protection). Authenticated API endpoints: 300 req/min per user.
- **CORS**: Strict allow-list of frontend origins. No wildcard `*` in production.
- **Request size limits**: 10 MB for document uploads; 1 MB for standard API requests — enforced at Nginx.
- **Input validation**: All request bodies validated by Pydantic v2 strict models. No raw user input passes to database queries.
- **SQL injection prevention**: All database queries use SQLAlchemy ORM with parameterized queries. Raw SQL with user input is prohibited.
- **SSRF protection**: All outgoing HTTP calls from the backend use an allow-listed set of destination hosts. The MinIO and Keycloak URLs are environment-configured, not user-supplied.
- **File upload security**: MIME type validation by magic bytes (not just extension), maximum file size, and ClamAV integration for malware scanning before MinIO storage.

### Data Encryption

| Context | Algorithm | Key Management |
|---|---|---|
| Database at rest | PostgreSQL + LUKS disk encryption (AES-256) | Cloud provider / HSM managed disk keys |
| MinIO object storage | SSE-S3 (AES-256) | MinIO KMS integration |
| Mobile local database | SQLCipher (AES-256) | Device-bound key derived from biometric/PIN |
| Transit (all) | TLS 1.2 minimum, TLS 1.3 preferred | Nginx-managed certificates (Let's Encrypt or government CA) |
| Fabric communication | Mutual TLS | Fabric CA managed certificates |
| JWT tokens | RS256 signed | Keycloak RSA key pair |

### Secrets Management

- **Development:** `.env` files (`.env.example` committed, real `.env` gitignored)
- **Staging/Production:** Kubernetes Secrets backed by an external secrets manager (HashiCorp Vault or AWS Secrets Manager). The External Secrets Operator syncs Vault/AWS secrets into Kubernetes Secrets. No secrets in container images or Git history.

### Audit Log Architecture

The audit log is an **append-only PostgreSQL table** with the following enforcement:

1. The `audit_log` table has no `UPDATE` trigger and no `DELETE` trigger accessible to the application user role.
2. The application database user (`sl_dlr_app`) is granted `INSERT` and `SELECT` on `audit_log`, but not `UPDATE` or `DELETE`.
3. A database-level trigger on `audit_log` raises an exception if an `UPDATE` or `DELETE` is attempted (defense-in-depth).
4. The `audit_log` table is partitioned by month for query performance.
5. For the most critical events, the `blockchain_tx_id` column links to the corresponding Fabric event, enabling independent cross-validation.
6. Only a `National_Admin` user with explicit `audit_manager` role can query the audit management API — viewing and exporting logs. No user can delete or modify log entries.

### Mobile Security

- **WatermelonDB local store** encrypted with SQLCipher using a device-bound AES-256 key
- **Biometric unlock**: The local encryption key is protected by Android Keystore / iOS Secure Enclave
- **Root / jailbreak detection**: `react-native-device-info` checks combined with `jail-monkey` library. The application warns the user and limits cached credential functionality on rooted/jailbroken devices.
- **Cached credential session**: Offline login uses a securely cached session token with a 24-hour TTL. After 24 hours offline, the Surveyor must reconnect to refresh.
- **Remote wipe capability**: On device loss, a National Admin can revoke the device's cached session via the admin module, preventing use of locally cached data at next sync attempt.
- **Certificate pinning**: The mobile application pins the API's TLS certificate to prevent MITM on untrusted networks. Certificate rotation process documented in the operations guide.

### OWASP Top 10 and API Security Top 10 Mitigations

| OWASP Item | Mitigation |
|---|---|
| A01 Broken Access Control | RBAC at API gateway and service layer; unit-tested permission matrix |
| A02 Cryptographic Failures | AES-256 at rest, TLS 1.3 in transit, SHA-256 hashing, RS256 JWT signing |
| A03 Injection | Pydantic validation; SQLAlchemy parameterized queries; no raw SQL with user input |
| A04 Insecure Design | Threat modeling per domain; security review gate before pilot |
| A05 Security Misconfiguration | Helm chart security contexts; secrets manager; no debug in production |
| A06 Vulnerable Components | Pinned dependency versions; Dependabot / Renovate automated scanning |
| A07 Auth Failures | Keycloak MFA; rate limiting; account lockout; refresh token rotation |
| A08 Software Integrity | Signed Docker images; SBOM generation in CI; chaincode on immutable ledger |
| A09 Logging Failures | Centralized structured logging; tamper-evident audit log; security alert triggers |
| A10 SSRF | Allow-listed outbound destinations; no user-controlled URL fetching |
| API1 Broken Object Level Auth | Resource ownership checked per request; no guessable IDs exposed to users |
| API2 Broken Authentication | Keycloak OIDC; short-lived access tokens (15 min); refresh token rotation |
| API3 Broken Object Property Auth | Pydantic response schemas never expose internal fields; explicit field inclusion |
| API4 Unrestricted Resource Consumption | Rate limiting; pagination mandatory; file size limits; async processing for heavy ops |
| API5 Broken Function Level Auth | RBAC enforced per endpoint in FastAPI dependency chain |
| API6 Unrestricted Access to Sensitive Flows | Workflow engine enforces state transition authorization |
| API7 SSRF | (Same as A10 above) |
| API8 Security Misconfiguration | OpenAPI Swagger UI disabled in production; CORS strict |
| API9 Improper Inventory Management | API versioning; deprecated endpoint sunset policy |
| API10 Unsafe Consumption of APIs | Adapter interfaces for external integrations with timeout and error handling |

---

## Offline-First Mobile Architecture

### Local Database: WatermelonDB

**Decision rationale:** WatermelonDB is chosen over plain SQLite (via `op-sqlite`) for the following reasons:

| Criterion | WatermelonDB | op-sqlite (raw SQLite) |
|---|---|---|
| React Native integration | Native JSI, reactive observables | Native JSI, synchronous |
| Built-in sync adapter | Yes — `synchronize()` API maps to server push/pull | Manual implementation required |
| Multi-table sync | Declarative schema with relationship support | Manual join and sync logic |
| Encryption | SQLCipher integration | SQLCipher available but manual setup |
| Performance | Lazy loading, native thread | Fastest raw SQLite access |
| Complex sync logic | Sync adapter handles conflict protocol | Would require full sync engine from scratch |

The sync adapter framework in WatermelonDB significantly reduces the implementation burden for the complex multi-table offline sync required for survey submissions. The performance penalty vs raw SQLite is negligible for this use case.

**Drawback acknowledged:** WatermelonDB expects the backend to implement a specific `push`/`pull` sync protocol. The backend must implement a `/api/v1/surveys/sync` endpoint following this protocol. This is explicitly designed into the Survey Module API.

### Offline Sync Architecture

```mermaid
sequenceDiagram
    participant Device as Surveyor Device (Offline)
    participant WatermelonDB as WatermelonDB (Local)
    participant Queue as Sync Queue
    participant API as Backend API

    Note over Device,API: Offline Phase
    Device->>WatermelonDB: Capture GPS boundary points
    Device->>WatermelonDB: Record survey notes + photos
    Device->>WatermelonDB: Create local survey record (pending)
    Device->>WatermelonDB: Attach digital signature

    Note over Device,API: Connectivity Restored
    Device->>Queue: Network reconnect triggers sync
    Queue->>API: POST /api/v1/surveys/sync/push (pending survey records)
    API->>API: Validate geometry, check server state
    API->>API: Detect conflicts against updated server records
    alt No conflict
        API-->>Queue: 200 OK — records accepted
        Queue->>WatermelonDB: Mark records as synced
    else Geometry conflict detected
        API-->>Queue: 409 Conflict — returns server version
        Queue->>WatermelonDB: Flag conflict, preserve both versions
        Device->>Device: Show conflict notification to Surveyor
        Note over Device,API: Officer resolves conflict manually via web portal
    end
    Queue->>API: GET /api/v1/surveys/sync/pull (changes since last_pulled_at)
    API-->>Queue: Updated assignments, status changes, officer notes
    Queue->>WatermelonDB: Apply pulled changes
    Device->>Device: Update sync status indicator: ✅ Synced
```

### Conflict Resolution Strategy

| Data Type | Strategy | Rationale |
|---|---|---|
| Survey metadata (notes, status) | Last-server-wins | Metadata conflicts are low-stakes; server is authoritative |
| Parcel geometry (boundary) | Manual review required | Geometry conflicts are high-stakes; automated resolution risks creating legal errors |
| Photo attachments | Append (no conflict) | Photos are additive; both server and local versions are kept |
| Assignment status | Server wins | Assignments are controlled by officers; device cannot override |

### Offline Capabilities Matrix

| Capability | Available Offline | Notes |
|---|---|---|
| Login | Yes (cached credentials, 24h TTL) | Biometric unlock required |
| View assigned surveys | Yes (cached) | Last sync up to device |
| Capture GPS points | Yes | Native GPS; no network required |
| Create parcel polygon | Yes | Drawn from GPS points |
| Record survey notes | Yes | Stored in WatermelonDB |
| Capture photos | Yes | Stored in device encrypted storage |
| View cached map tiles | Yes | Pre-downloaded for assigned area |
| Submit survey | Queue (sync on reconnect) | Queued until connectivity |
| View completed surveys | Yes (cached) | |
| Receive new assignments | No | Requires sync |

---

## Land Registration Workflow State Machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Citizen creates application

    DRAFT --> SUBMITTED : Citizen submits (all required fields complete)
    DRAFT --> CANCELLED : Citizen cancels draft

    SUBMITTED --> UNDER_REVIEW : Officer accepts application for review
    SUBMITTED --> REJECTED : Officer rejects at intake (invalid application)

    UNDER_REVIEW --> SURVEY_REQUIRED : Officer determines survey needed
    UNDER_REVIEW --> DOCUMENT_VERIFICATION : Survey waived / survey on file
    UNDER_REVIEW --> REJECTED : Officer rejects (insufficient documentation)
    UNDER_REVIEW --> SUSPENDED : Administrative hold placed

    SURVEY_REQUIRED --> SURVEY_COMPLETED : Surveyor submits approved survey
    SURVEY_REQUIRED --> SUSPENDED : Administrative hold

    SURVEY_COMPLETED --> DOCUMENT_VERIFICATION : Survey accepted, documents under review
    SURVEY_COMPLETED --> UNDER_REVIEW : Survey rejected, returned for revision

    DOCUMENT_VERIFICATION --> PUBLIC_NOTICE : Documents verified; public notice required
    DOCUMENT_VERIFICATION --> AWAITING_APPROVAL : Public notice not required (expedited)
    DOCUMENT_VERIFICATION --> UNDER_REVIEW : Additional documents requested
    DOCUMENT_VERIFICATION --> REJECTED : Documents insufficient / fraudulent

    PUBLIC_NOTICE --> OBJECTION_RECEIVED : Objection lodged during notice period
    PUBLIC_NOTICE --> AWAITING_APPROVAL : Notice period expires without objection

    OBJECTION_RECEIVED --> UNDER_REVIEW : Officer reviews objection
    OBJECTION_RECEIVED --> AWAITING_APPROVAL : Objection dismissed

    AWAITING_APPROVAL --> APPROVED : District Admin / Officer approves
    AWAITING_APPROVAL --> REJECTED : Approval denied

    APPROVED --> REGISTERED : Parcel registered + ownership registered + blockchain anchored + certificate issued
    REGISTERED --> SUSPENDED : Post-registration administrative hold (court order etc.)
    SUSPENDED --> UNDER_REVIEW : Hold lifted, returned to review
    SUSPENDED --> CANCELLED : Hold results in cancellation

    REJECTED --> [*]
    CANCELLED --> [*]
    REGISTERED --> [*]
```

**Authorized transitions by role:**

| Transition | Authorized Roles |
|---|---|
| DRAFT → SUBMITTED | Citizen |
| SUBMITTED → UNDER_REVIEW | Officer, District Admin |
| UNDER_REVIEW → SURVEY_REQUIRED | Officer, District Admin |
| SURVEY_REQUIRED → SURVEY_COMPLETED | Officer (on survey acceptance) |
| Any state → SUSPENDED | District Admin, National Admin |
| AWAITING_APPROVAL → APPROVED | Officer (district), District Admin |
| APPROVED → REGISTERED | System (automated on approval, Officer-triggered) |
| Any state → REJECTED | Officer, District Admin |
| DRAFT → CANCELLED | Citizen |

---

## Ownership Transfer Workflow

```mermaid
flowchart TD
    A([Seller initiates transfer request]) --> B[Authenticate both parties]
    B --> C[Verify parcel ownership — seller is current registered owner]
    C --> D{Active encumbrances?}
    D -->|Blocking mortgage/restriction| E[Block transfer — notify initiating party of encumbrance]
    D -->|No blocking encumbrances| F{Active disputes?}
    F -->|Open dispute| G[Flag for Officer review — dispute check required]
    F -->|No open disputes| H[Buyer information captured and verified]
    G --> H
    H --> I[Transfer documentation submitted]
    I --> J[Officer review]
    J --> K{Consent sufficient?}
    K -->|Missing consents for joint/family| L[Request missing consents]
    L --> J
    K -->|All consents obtained| M[Tax / payment verification\n— LEGAL_VALIDATION_REQUIRED]
    M --> N[District Admin final approval]
    N -->|Rejected| O([Transfer rejected — notify parties])
    N -->|Approved| P[Close previous ownership record with end_date]
    P --> Q[Create new ownership record]
    Q --> R[Blockchain: TransferOwnership event anchored]
    R --> S[Previous certificate marked SUPERSEDED]
    S --> T[New certificate issued and SHA-256 hash anchored]
    T --> U[Notify buyer and seller]
    U --> V([Transfer complete])
```

---

## Document Hashing Architecture

```mermaid
flowchart LR
    A([User uploads document]) --> B[FastAPI receives multipart/form-data]
    B --> C[Pydantic validates file type + size]
    C --> D[ClamAV malware scan]
    D -->|Infected| E([Reject upload — alert admin])
    D -->|Clean| F[Compute SHA-256 hash of raw bytes]
    F --> G[Encrypt document for storage]
    G --> H[Store encrypted object in MinIO\n— bucket/application-id/doc-id]
    H --> I[Persist document record in PostgreSQL\n— sha256_hash, storage_key, version = 1]
    I --> J{Critical document?}
    J -->|Yes — deeds, survey approvals, certificates| K[Enqueue blockchain hash anchor via Celery]
    J -->|No| L([Upload complete — return document reference])
    K --> M[Worker: BlockchainService.DocumentHashAnchor\n— doc_hash, doc_type, parcel_ref, timestamp]
    M --> N[Record Fabric tx_id in document record]
    N --> L

    subgraph Versioning["Document Versioning"]
        V1[Version 1 — original] -.->|Never overwritten| V2[Version 2 — replacement]
        V2 -.->|Never overwritten| V3[Version 3 — correction]
    end
```

Document versioning: when a document is updated or replaced, a new row is inserted in the `documents` table with `version_number + 1`. The old row is retained permanently. The storage object key includes the version number: `applications/{id}/deed_v2.pdf`. The blockchain anchor for Version 1 remains valid and independently verifiable — retroactive hash replacement is prohibited.

---

## GIS Architecture Detail

### Spatial Query Design

**Overlap detection query (PostGIS):**
```sql
SELECT p.official_parcel_number, p.id,
       ST_AsGeoJSON(p.boundary_geom) AS boundary,
       ST_Area(ST_Intersection(p.boundary_geom, ST_Transform(
           ST_GeomFromGeoJSON(:incoming_geojson), 32629
       ))) AS overlap_area_sqm
FROM parcels p
WHERE p.status NOT IN ('CANCELLED', 'REJECTED')
  AND ST_Intersects(
    p.boundary_geom,
    ST_Transform(ST_GeomFromGeoJSON(:incoming_geojson), 32629)
  )
  AND p.id != :current_parcel_id;
```

The incoming GeoJSON (from the API, EPSG:4326) is transformed to EPSG:32629 using `ST_Transform()` before the spatial intersection query. GiST index on `boundary_geom` makes this efficient even with 500,000+ parcels.

**Geometry validation on insert:**
```sql
-- Enforced as a PostgreSQL check constraint + application-layer validation
CHECK (
    ST_IsValid(boundary_geom) AND
    ST_NPoints(boundary_geom) >= 4 AND  -- minimum 3 points + closure
    ST_Area(boundary_geom) >= 1.0 AND   -- minimum 1 square metre
    ST_SRID(boundary_geom) = 32629
)
```

### Coordinate Transformation Pipeline

```
GPS Device (field) → EPSG:4326 lat/lon
  ↓ API ingestion: ST_Transform(geom, 32629)
  ↓ Storage: EPSG:32629 (UTM Zone 29N) — metres
  ↓ Area/perimeter calculations in metres
  ↓ API response: ST_Transform(geom, 4326) → GeoJSON
  ↓ Web browser: Leaflet renders WGS84 GeoJSON
  ↓ Mobile app: react-native-maps renders WGS84 GeoJSON
```

### Map Layers

| Layer | Source | Visibility | Update Frequency |
|---|---|---|---|
| Base map tiles | OpenStreetMap (via Tile server) | Public | Tile cache (weekly refresh) |
| Registered parcels | PostGIS — `parcels` table | Public (boundary only) | Real-time |
| Application boundaries | PostGIS — `applications` + `surveys` | Officers only | Real-time |
| District boundaries | PostGIS — `districts` table | Public | Static reference |
| Chiefdom boundaries | PostGIS — `chiefdoms` table | Public | Static reference |
| Administrative boundaries | PostGIS — `administrative_areas` table | Public | Static reference |

---

## Notification Architecture

```mermaid
flowchart LR
    subgraph DomainEvents["Domain Events (FastAPI)"]
        E1[ApplicationSubmitted]
        E2[SurveyScheduled]
        E3[ApplicationApproved]
        E4[CertificateIssued]
        E5[TransferCompleted]
        E6[DisputeUpdated]
    end

    subgraph NotificationService["Notification Service"]
        Router["Event Router\n(maps event → template + channels)"]
        Templates["Template Engine\n(Jinja2 — per-language templates)"]
        Prefs["User Preferences\n(DB lookup: email/push/in-app)"]
    end

    subgraph Channels["Delivery Channels"]
        InApp["In-App Store\n(notifications table)"]
        Push["Push Service\n(FCM for Android,\nAPNs for iOS)"]
        Email["Email\n(SMTP via SendGrid adapter)"]
        SMS["SMS Adapter\n(stub in MVP,\nreal gateway in Phase 18)"]
    end

    E1 & E2 & E3 & E4 & E5 & E6 --> Router
    Router --> Templates
    Templates --> Prefs
    Prefs --> InApp
    Prefs --> Push
    Prefs --> Email
    Prefs --> SMS
```

All notification dispatch is handled by the Celery worker service to avoid blocking the API response. The domain layer fires an event; the worker handles delivery asynchronously. If an email delivery fails, the worker retries with exponential backoff (max 3 attempts). Failed notifications are logged to the audit trail.

---

## Observability Stack

| Component | Tool | Purpose |
|---|---|---|
| Application metrics | Prometheus + `prometheus_fastapi_instrumentator` | Request rate, latency, error rate, queue depth |
| Dashboards | Grafana | Visual dashboards for all metrics |
| Structured logging | Python `structlog` → stdout (JSON) → Loki | Searchable structured logs with correlation IDs |
| Distributed tracing | OpenTelemetry SDK → Tempo (or Jaeger) | Request spans across API + Worker + DB |
| Error tracking | Sentry (self-hosted) | Exception capture with stack traces |
| Uptime monitoring | Grafana OnCall or UptimeRobot | External probe of public endpoints |
| Blockchain metrics | Custom Prometheus exporter for Fabric peer metrics | Block height, endorsement latency, failed TXs |

**Alerting rules:**
- API error rate > 1% for 5 minutes → PagerDuty / on-call alert
- Blockchain anchor failure count > 5 in 10 minutes → National Admin email + Slack
- Database connection pool exhaustion → immediate alert
- Certificate tamper detection (hash mismatch) → critical security alert
- Failed login attempts > 50/minute per IP → automatic IP block + security alert

---

## Development Environment Strategy

### Environment Separation

| Environment | Purpose | Configuration |
|---|---|---|
| **Local** | Developer laptop — all services in Docker Compose | `.env.local` — local secrets, dev Fabric network |
| **Development** | Shared dev server — automated deployment on PR merge | `.env.development` — dev Fabric network, shared DB |
| **Testing** | CI pipeline — ephemeral per run | `.env.test` — in-memory or test containers |
| **Staging** | Pre-production — mirrors production topology | `.env.staging` — staging Fabric network, real Keycloak |
| **Production** | Live system — pilot district | `.env.production` — managed secrets, production Fabric |

### Local Development Setup

```yaml
# docker-compose.local.yml (simplified)
services:
  api:         # FastAPI — hot reload
  worker:      # Celery — hot reload
  db:          # PostgreSQL + PostGIS
  redis:       # Redis
  minio:       # MinIO single-node
  keycloak:    # Keycloak with pre-seeded realm
  fabric-peer: # Single peer dev network
  fabric-ca:   # Dev CA
  orderer:     # Single orderer dev node
  prometheus:  # Metrics
  grafana:     # Dashboards
```

All environment variables documented in `apps/api/.env.example`, `apps/web/.env.example`, `apps/mobile/.env.example`. Real values never committed. CI checks for accidental secret commits using `gitleaks`.

### Monorepo Structure (Final Design)

```
sl-land-registry/
│
├── apps/
│   ├── web/                        # Next.js 14 app (App Router)
│   │   ├── app/                    # App Router pages and layouts
│   │   ├── components/             # Shared UI components
│   │   ├── lib/                    # API client, utilities
│   │   ├── public/                 # Static assets
│   │   ├── .env.example
│   │   └── package.json
│   │
│   ├── mobile/                     # Bare React Native
│   │   ├── src/
│   │   │   ├── screens/            # Screen components by role
│   │   │   ├── navigation/         # React Navigation config
│   │   │   ├── database/           # WatermelonDB schema + models
│   │   │   ├── sync/               # WatermelonDB sync adapter
│   │   │   ├── gps/                # GPS capture utilities
│   │   │   ├── offline/            # Offline queue management
│   │   │   └── api/                # API client (when online)
│   │   ├── android/
│   │   ├── ios/
│   │   ├── .env.example
│   │   └── package.json
│   │
│   └── api/                        # Python FastAPI modular monolith
│       ├── app/
│       │   ├── core/               # Config, database, auth middleware, audit service
│       │   ├── domains/
│       │   │   ├── parcel/         # router, service, repository, schemas
│       │   │   ├── survey/
│       │   │   ├── application/    # includes workflow_engine.py
│       │   │   ├── ownership/
│       │   │   ├── certificate/
│       │   │   ├── encumbrance/
│       │   │   ├── dispute/
│       │   │   ├── document/
│       │   │   ├── notification/
│       │   │   ├── verification/
│       │   │   └── admin/
│       │   ├── integrations/
│       │   │   ├── blockchain/     # Fabric client service
│       │   │   ├── minio/          # Object storage client
│       │   │   ├── gis/            # PostGIS spatial service
│       │   │   └── adapters/       # Stubs: SMS, national_id, tax
│       │   ├── workers/            # Celery task definitions
│       │   └── main.py
│       ├── migrations/             # Alembic migrations
│       ├── tests/
│       │   ├── unit/
│       │   ├── integration/
│       │   └── e2e/
│       ├── .env.example
│       ├── pyproject.toml
│       └── Dockerfile
│
├── blockchain/
│   ├── network/
│   │   ├── docker/                 # Docker Compose for dev Fabric network
│   │   ├── config/                 # configtx.yaml, crypto-config.yaml
│   │   └── channel-artifacts/      # genesis block, channel tx files
│   ├── chaincode/
│   │   ├── land-registry/          # LandRegistryContract (Go)
│   │   ├── ownership/              # OwnershipContract (Go)
│   │   ├── certificate/            # CertificateContract (Go)
│   │   ├── encumbrance/            # EncumbranceContract (Go)
│   │   └── dispute-audit/          # DisputeAuditContract (Go)
│   └── scripts/
│       ├── start-network.sh
│       ├── deploy-chaincode.sh
│       └── create-channel.sh
│
├── packages/
│   ├── shared-types/               # TypeScript type definitions shared between web and mobile
│   │   └── src/
│   │       ├── parcel.ts
│   │       ├── application.ts
│   │       ├── certificate.ts
│   │       └── index.ts
│   ├── validation/                 # Shared Zod validation schemas (web + mobile)
│   │   └── src/
│   └── ui/                         # Shared React/React Native UI components (where feasible)
│       └── src/
│
├── infrastructure/
│   ├── docker/
│   │   ├── docker-compose.local.yml
│   │   ├── docker-compose.staging.yml
│   │   └── dockerfiles/            # Per-service Dockerfiles
│   ├── kubernetes/
│   │   ├── base/                   # Kustomize base configs
│   │   ├── overlays/
│   │   │   ├── staging/
│   │   │   └── production/
│   │   └── helm/                   # Helm charts for complex services
│   ├── nginx/
│   │   └── nginx.conf
│   └── observability/
│       ├── prometheus/
│       ├── grafana/
│       └── loki/
│
├── docs/
│   ├── architecture/               # ADRs (Architecture Decision Records)
│   ├── api/                        # OpenAPI specs
│   ├── database/                   # Schema documentation
│   ├── blockchain/                 # Fabric network docs
│   ├── deployment/
│   └── guides/                     # Admin, surveyor, citizen guides
│
├── scripts/
│   ├── setup-dev.sh
│   ├── seed-database.sh
│   └── generate-parcel-ids.py
│
├── .github/
│   └── workflows/
│       ├── ci.yml
│       └── cd.yml
│
├── .gitignore
├── .env.example                    # Root-level env vars (rare — prefer per-app)
└── README.md
```

**Structural improvements over the master prompt baseline:**
1. `integrations/` sub-package within `api/app/` for Fabric, MinIO, GIS, and adapter stubs — cleanly separates infrastructure clients from domain logic
2. `domains/` organized by domain not by layer — each domain package is self-contained
3. `blockchain/chaincode/` organized by contract, not as a monorepo — each chaincode is independently versioned and deployed
4. `infrastructure/observability/` for monitoring configuration as code
5. `packages/validation/` uses Zod (TypeScript) for web/mobile shared validation; Python Pydantic handles server-side validation independently

---

## MVP Scope Design Boundaries

### In MVP Scope (Phases 0–22)

| Capability | Phase |
|---|---|
| User authentication + RBAC (Keycloak, OAuth2, MFA) | Phase 5–6 |
| Land registration application workflow (full state machine) | Phase 8 |
| Parcel GIS management (PostGIS, overlap detection, CRS) | Phase 7 |
| Surveyor mobile app (offline, GPS, sync) | Phase 9 |
| Ownership registration + history | Phase 8 |
| Blockchain anchoring (parcel, ownership, certificate events) | Phase 12 |
| Digital certificate generation (PDF, SHA-256, QR) | Phase 16 |
| QR code public verification portal | Phase 17 |
| Ownership transfer workflow | Phase 13 |
| Encumbrance + mortgage management | Phase 14 |
| Dispute management | Phase 15 |
| Audit logging (append-only) | Phase 5 |
| Citizen mobile app (basic) | Phase 10 |
| Government web portal | Phase 11 |
| Notifications (in-app, email, push) | Phase 18 |
| Admin dashboards + reporting | Phase 19 |
| Security hardening + OWASP review | Phase 20 |
| DevOps (Docker, Kubernetes, CI/CD) | Phase 22 |
| Pilot deployment (single district) | Phase 23 |

### Deferred to Post-MVP Phases

| Capability | Reason |
|---|---|
| AI anomaly detection / fraud scoring | Phase 24+ — requires sufficient historical data |
| Multi-district Fabric organization expansion | Phase 24 — after pilot validation |
| National identity system integration | Phase 24 — requires LEGAL_VALIDATION_REQUIRED + external system readiness |
| Court system integration | Phase 24 |
| Tax / payment system integration | Phase 24 |
| SMS direct delivery | Phase 18 has adapter stub; real gateway in Phase 24 |
| Advanced multi-district analytics | Phase 24 |
| Historical records migration tooling | Phase 24 — dedicated migration workflow |
| Multi-channel Fabric architecture | Phase 24 — when additional organizations join |
| iOS mobile application | Phase 24 — Android first for MVP |
| Data retention automation | Post-MVP — requires LEGAL_VALIDATION_REQUIRED on retention periods |

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: GeoJSON parse–serialize round-trip

*For any* valid parcel boundary geometry, parsing the submitted GeoJSON into a PostGIS geometry, serializing that geometry back to GeoJSON, and parsing the result again SHALL produce a geometry that is spatially equivalent to the original within floating-point tolerance.

**Validates: Requirements 23.6, 34.7**

### Property 2: Geometric area consistency

*For any* parcel polygon geometry stored in PostGIS with EPSG:32629, re-computing `ST_Area(boundary_geom)` from the stored geometry SHALL return a value that matches the `area_sqm` column value within 0.01 square metres.

**Validates: Requirements 6.5, 23.5, 34.3**

### Property 3: Blockchain anchor round-trip

*For any* parcel registration event submitted to the Hyperledger Fabric ledger via `RegisterParcel`, calling `GetParcelHistory` for that parcel identifier SHALL return a record containing the same parcel identifier and event hash that was submitted.

**Validates: Requirements 12.1, 24.9, 34.1**

### Property 4: Ownership interest sum invariant

*For any* parcel with at least one active ownership interest record, the sum of `interest_percentage` across all active (non-ended) ownership records for that parcel SHALL equal 100.0 at all times after any completed ownership registration or transfer.

**Validates: Requirements 8.1, 34.4**

### Property 5: Document storage integrity round-trip

*For any* document uploaded to MinIO, retrieving the document bytes and computing SHA-256 over them SHALL produce the same hash value as the `sha256_hash` stored in the `documents` table at upload time.

**Validates: Requirements 13.2, 13.4, 34.6**

### Property 6: Certificate revocation idempotence

*For any* certificate that has been marked `REVOKED`, calling the certificate verification endpoint any number of subsequent times SHALL consistently return `REVOKED` status regardless of the order or number of invocations.

**Validates: Requirements 11.3, 11.5, 34.10**

### Property 7: Spatial overlap symmetry

*For any* two registered parcels A and B, if the spatial overlap detection query reports that parcel A overlaps parcel B, then the same query run for parcel B SHALL also report an overlap with parcel A.

**Validates: Requirements 6.4, 23.5, 34.9**

### Property 8: Application state machine determinism

*For any* land registration application, applying the same authorized state transition from the same current state SHALL always produce the same result state, regardless of the order in which unrelated concurrent application state changes occur on other applications.

**Validates: Requirements 5.3, 34.5**

### Property 9: RBAC consistency

*For any* user assigned a given role, a permission check for any action that is authorized for that role SHALL return authorized, regardless of the sequence in which role assignments were made or the number of other roles simultaneously held.

**Validates: Requirements 4.10, 17.3, 34.8**

### Property 10: Certificate hash integrity invariant

*For any* issued certificate document, computing SHA-256 over the stored PDF bytes SHALL produce the same hash as: (a) the `sha256_hash` in the `certificates` table, and (b) the hash anchored to the Blockchain_Service at issuance time.

**Validates: Requirements 11.4, 34.2**

---

## Error Handling

### Error Taxonomy

| Code Range | Category | Example |
|---|---|---|
| `AUTH_*` | Authentication / authorization errors | `AUTH_TOKEN_EXPIRED`, `AUTH_INSUFFICIENT_ROLE` |
| `PARCEL_*` | Parcel domain errors | `PARCEL_OVERLAP`, `PARCEL_NOT_FOUND`, `PARCEL_INVALID_GEOMETRY` |
| `SURVEY_*` | Survey domain errors | `SURVEY_CONFLICT`, `SURVEY_SIGNATURE_INVALID` |
| `APPLICATION_*` | Application workflow errors | `APPLICATION_INVALID_TRANSITION`, `APPLICATION_NOT_FOUND` |
| `OWNERSHIP_*` | Ownership domain errors | `OWNERSHIP_INTEREST_EXCEEDS_100`, `OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE` |
| `CERTIFICATE_*` | Certificate errors | `CERTIFICATE_REVOKED`, `CERTIFICATE_HASH_MISMATCH`, `CERTIFICATE_NOT_FOUND` |
| `ENCUMBRANCE_*` | Encumbrance errors | `ENCUMBRANCE_BLOCKS_TRANSFER`, `ENCUMBRANCE_ALREADY_DISCHARGED` |
| `DISPUTE_*` | Dispute errors | `DISPUTE_BLOCKS_TRANSFER` |
| `DOCUMENT_*` | Document errors | `DOCUMENT_MALWARE_DETECTED`, `DOCUMENT_HASH_MISMATCH`, `DOCUMENT_TYPE_NOT_PERMITTED` |
| `BLOCKCHAIN_*` | Fabric integration errors | `BLOCKCHAIN_ANCHOR_FAILED`, `BLOCKCHAIN_ENDORSEMENT_REJECTED` |
| `GIS_*` | Spatial errors | `GIS_SELF_INTERSECTION`, `GIS_OUTSIDE_BOUNDS`, `GIS_MINIMUM_AREA_VIOLATION` |
| `VALIDATION_*` | Request validation errors | `VALIDATION_REQUIRED_FIELD`, `VALIDATION_INVALID_FORMAT` |
| `SERVER_*` | Internal server errors | `SERVER_DATABASE_UNAVAILABLE`, `SERVER_UNEXPECTED_ERROR` |

### Error Handling Principles

1. **No stack traces in production.** FastAPI exception handlers catch all unhandled exceptions and return a structured `SERVER_UNEXPECTED_ERROR` response. Internal details are logged to Loki + Sentry.
2. **Correlate everything.** Every error response includes the `correlationId` generated at the request entry point. This ID links the response to the structured log entry and the Sentry event.
3. **Blockchain failures are non-blocking.** If the Fabric anchoring worker fails after exhausting retries, the off-chain record is fully valid. A `BLOCKCHAIN_ANCHOR_FAILED` alert is sent to the National Admin. The worker marks the `blockchain_events` record as `FAILED` for manual investigation or retry. The application and certificate workflows do not fail because of this.
4. **Spatial conflict responses include identifiers.** When `PARCEL_OVERLAP` is returned, the `details` field always includes the conflicting `parcelIds` so the officer can investigate specific conflicts without additional queries.
5. **Workflow engine transition failures.** If an unauthorized state transition is attempted, the workflow engine raises `APPLICATION_INVALID_TRANSITION` with the current state and the attempted transition in the details. The audit log records the failed attempt.

### Graceful Degradation

| Service Failure | Behavior |
|---|---|
| Keycloak unavailable | API returns 503 on authenticated endpoints; public verification remains available with cached public keys for up to 5 minutes |
| MinIO unavailable | Document upload returns 503; existing operations that don't require document fetch continue normally |
| Redis unavailable | Celery worker tasks fail; synchronous fallback for critical notification dispatch; rate limiting degrades to in-process counters |
| Fabric network unavailable | All blockchain anchor operations queue in `blockchain_events` with status `PENDING`; off-chain operations continue normally |
| PostGIS unavailable | API returns 503; all operations requiring spatial queries unavailable; read-only map tile cache may remain available |

---

## Testing Strategy

### Dual Testing Approach

This system uses both property-based tests (for universal invariants identified in the Correctness Properties section) and conventional unit/integration/e2e tests (for specific behaviors, workflows, and edge cases).

**Property-based testing library selection by component:**

| Component | Language | PBT Library |
|---|---|---|
| FastAPI backend | Python | `hypothesis` with `hypothesis-jsonschema` and custom strategies |
| React / Next.js frontend | TypeScript | `fast-check` |
| React Native mobile | TypeScript | `fast-check` |
| Chaincode (Go) | Go | `gopter` (Go Property Testing framework) |

Each property test runs a minimum of 100 iterations. Tests are tagged with the property they validate using the format:
```
# Feature: sl-dlrbvp-phase0, Property 1: GeoJSON parse-serialize round-trip
```

### Test Types and Scope

| Test Type | Scope | Tools |
|---|---|---|
| Unit tests | Individual service functions, repository methods, workflow engine, GIS utilities | pytest, pytest-asyncio, factory_boy |
| Property tests | Correctness properties 1–10 (see above) | hypothesis (Python), fast-check (TypeScript) |
| Integration tests | API endpoints with real PostgreSQL/PostGIS + PostGIS overlap detection + MinIO | pytest + testcontainers |
| Chaincode tests | Each chaincode function with mock ledger state | Fabric contract test framework (Go) |
| Spatial tests | PostGIS query accuracy, CRS transformations, area calculations | pytest with PostGIS test database |
| Component tests | React components, Next.js pages | Jest + React Testing Library |
| Mobile tests | React Native components, WatermelonDB sync logic | Jest + React Native Testing Library |
| E2E tests | Full workflow: registration → survey → approval → certificate → verification | Playwright (web), Detox (mobile) |
| Security tests | OWASP Top 10 scenarios, role escalation attempts, SQL injection probes | OWASP ZAP, custom pytest security tests |
| Fraud scenario tests | Duplicate parcel, overlapping parcel, forged certificate, replay attack | Custom pytest integration tests |
| Load tests | 500 concurrent users, spatial query performance at 500k parcels | Locust |
| Offline sync tests | WatermelonDB sync under conflict scenarios | Jest with simulated network interruption |

### Property Test Implementation Notes

**Property 1 (GeoJSON round-trip) — `hypothesis` strategy:**
```python
# Feature: sl-dlrbvp-phase0, Property 1: GeoJSON parse-serialize round-trip
@given(valid_polygon_geojson())   # custom hypothesis strategy generating valid Sierra Leone polygons
def test_geojson_round_trip(geojson):
    geom = ST_GeomFromGeoJSON(geojson)  # parse via PostGIS
    serialized = ST_AsGeoJSON(geom)     # serialize back
    geom2 = ST_GeomFromGeoJSON(serialized)
    assert ST_Equals(geom, geom2)  # spatial equivalence
```

**Property 4 (Ownership sum invariant) — `hypothesis` strategy:**
```python
# Feature: sl-dlrbvp-phase0, Property 4: Ownership interest sum invariant
@given(valid_ownership_splits())  # generates valid percentage combinations summing to 100
def test_ownership_sum_invariant(ownership_records):
    for record in ownership_records:
        ownership_service.register(record)
    active = ownership_repo.get_active(parcel_id)
    assert abs(sum(r.interest_percentage for r in active) - 100.0) < 0.001
```

**Property 7 (Spatial overlap symmetry) — integration test with PostGIS:**
```python
# Feature: sl-dlrbvp-phase0, Property 7: Spatial overlap symmetry
@given(overlapping_polygon_pair())  # generates two known-overlapping polygons
def test_overlap_symmetry(parcel_a_geojson, parcel_b_geojson):
    overlaps_a = gis_service.detect_overlaps(parcel_a_geojson, exclude_id=parcel_b_id)
    overlaps_b = gis_service.detect_overlaps(parcel_b_geojson, exclude_id=parcel_a_id)
    assert parcel_b_id in [o.id for o in overlaps_a]
    assert parcel_a_id in [o.id for o in overlaps_b]
```

### Test Coverage Targets

| Component | Minimum Line Coverage | Minimum Branch Coverage |
|---|---|---|
| Domain services (Python) | 85% | 80% |
| Repository layer (Python) | 80% | 75% |
| Workflow engine (Python) | 90% | 90% |
| GIS service (Python) | 85% | 80% |
| Chaincode (Go) | 80% | 75% |
| React components | 75% | 70% |

Coverage is enforced in the CI pipeline. PRs failing coverage thresholds are blocked from merge.
