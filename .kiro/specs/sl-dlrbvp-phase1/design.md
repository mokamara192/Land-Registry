
# Design Document

## Sierra Leone Digital Land Registry & Blockchain Verification Platform (SL-DLRBVP)
### Phase 1 — Implementation Design

---

## Overview

This document provides the implementation-level design for all 17 functional areas specified in the Phase 1 Software Requirements Specification (SRS). The Phase 0 design established the system architecture — macro-level decisions including the modular monolith pattern, technology stack, deployment topology, Hyperledger Fabric network design, data model ERD, and security architecture. This document expands every functional area to the level of detail needed to begin implementation: entity schemas, state machine definitions, sequence flows, API contracts, and component interaction designs.

### Relationship to Phase 0

Phase 0 design decisions carried forward without change:

| Decision | Value |
|---|---|
| Backend framework | Python FastAPI — modular monolith |
| Database | PostgreSQL 15 + PostGIS 3 (primary system of record) |
| Storage CRS | EPSG:32629 (WGS 84 / UTM Zone 29N) |
| Display/API CRS | EPSG:4326 |
| IAM | Keycloak 24+ (OAuth 2.0 / OIDC) |
| Object storage | MinIO (S3-compatible) |
| Blockchain | Hyperledger Fabric 2.5 (permissioned, audit layer only) |
| Mobile | Bare React Native + WatermelonDB + SQLCipher |
| Web | Next.js 14 (App Router) + Shadcn/ui + Leaflet |
| Async tasks | Celery + Redis |
| Observability | Prometheus + Grafana + Loki + Sentry |

### New Design Decisions in Phase 1

| Decision | Choice | Rationale |
|---|---|---|
| PDF certificate generation | WeasyPrint (Python) | HTML/CSS → PDF pipeline; easier template maintenance than ReportLab's programmatic API; supports Arabic/non-Latin characters for future localisation |
| QR code library | `qrcode` (Python) + `Pillow` | Standard library; generates PNG embedded in WeasyPrint certificate HTML |
| Digital signature for surveys | Ed25519 keypair per device, private key in Android Keystore | Ed25519 is fast, compact signature size, native Android Keystore support |
| Workflow state machine library | `transitions` (Python) | Clean DSL for defining states/transitions; supports callbacks and guards; well-maintained |
| Application reference number format | `SL-APP-{YEAR}-{DISTRICT_CODE}-{SEQUENCE}` | District-scoped, year-scoped, human-readable |
| Mobile area calculation | Turf.js (client-side) + PostGIS confirmation (server-side) | Immediate field feedback; server canonical value |
| Malware scanning | ClamAV via `pyclamd` | Open-source; runs as a sidecar container; industry standard |
| Report generation | WeasyPrint for PDF; Python `csv` module for CSV | Consistent PDF toolchain; no additional dependency for CSV |
| Mobile offline map | react-native-mapbox-gl (offline tile caching) | Better offline tile cache management than react-native-maps |
| Notification email adapter | SendGrid (SMTP relay) with Jinja2 templates | Transactional email with delivery tracking; adapter interface allows replacement |
| Push notifications | Firebase Cloud Messaging (FCM) for Android | MVP Android-first; APNs adaptor stubbed for Phase 24 iOS |

### Design Principles

All Phase 0 design principles apply. Additional Phase 1 principles:

1. **Atomic ownership mutations.** Every database operation that changes ownership state (registration, transfer) executes within a single PostgreSQL transaction. Partial states must never persist.
2. **Blockchain anchoring is fire-and-forget from the domain layer.** The domain service completes its off-chain operation and enqueues a Celery task. The domain service never awaits blockchain confirmation.
3. **Idempotent sync endpoints.** Survey sync push endpoint must be idempotent: re-submitting the same record (same `id`) returns 200 without creating a duplicate.
4. **Zero PII in notification payloads.** Push notification payloads contain only references (application number, parcel number) — no names, IDs, or contact details.
5. **Correctness properties as design constraints.** The 20 correctness properties in the Phase 1 SRS (CP-01 through CP-20) are design constraints, not afterthoughts. Each design decision in this document must not violate any of them.


---

## Architecture

The Phase 1 architecture is identical to the Phase 0 container/component architecture. All C4 diagrams, deployment diagrams, and technology stack decisions from Phase 0 are the reference baseline. This section describes the additional inter-component interaction sequences that Phase 1 introduces.

### Component Interaction Overview

```mermaid
graph TD
    subgraph Web["Web Application (Next.js)"]
        WebForms["Application Forms"]
        MapUI["Leaflet GIS Map"]
        OfficerPortal["Officer Review Portal"]
        VerifPortal["Public Verification Portal"]
    end

    subgraph Mobile["Mobile App (React Native)"]
        SurveyApp["Surveyor Module"]
        CitizenApp["Citizen Module"]
        WatermelonDB["WatermelonDB (SQLCipher)"]
    end

    subgraph API["Backend API (FastAPI)"]
        AuthMW["Auth Middleware (JWT)"]
        AppDomain["Application Domain"]
        ParcelDomain["Parcel/GIS Domain"]
        OwnershipDomain["Ownership Domain"]
        CertDomain["Certificate Domain"]
        SurveyDomain["Survey Domain"]
        EncDomain["Encumbrance Domain"]
        DispDomain["Dispute Domain"]
        DocDomain["Document Domain"]
        NotifService["Notification Service"]
        AuditService["Audit Service"]
        VerifDomain["Verification Domain"]
    end

    subgraph Workers["Celery Workers"]
        BlockchainTask["anchor_event tasks"]
        NotifTask["send_notification tasks"]
        DocHashTask["anchor_document_hash tasks"]
        ReportTask["generate_report tasks"]
    end

    subgraph Infra["Infrastructure"]
        PG[("PostgreSQL/PostGIS")]
        MinIO[("MinIO")]
        Redis[("Redis")]
        Keycloak["Keycloak IAM"]
        Fabric["Hyperledger Fabric"]
        ClamAV["ClamAV"]
        FCM["Firebase FCM"]
        Email["SMTP/SendGrid"]
    end

    Web --> API
    Mobile --> API
    API --> PG
    API --> MinIO
    API --> Keycloak
    API --> Redis
    API --> ClamAV
    Workers --> Fabric
    Workers --> Email
    Workers --> FCM
    Workers --> MinIO
    Workers --> PG
    API --> Redis
```

### Request Lifecycle

Every authenticated API request follows this lifecycle:

1. **Nginx ingress**: TLS termination → rate limit check → forward with `X-Correlation-ID` header
2. **FastAPI auth middleware**: extract Bearer token → validate JWT signature (JWKS cache) → extract `realm_access.roles` → attach `AuthContext` to request state
3. **Route handler**: validate request body (Pydantic v2) → call service layer
4. **Service layer**: business logic → repository calls → audit log write → domain event enqueue
5. **Repository layer**: parameterized SQLAlchemy ORM query → return domain entities
6. **Response**: Pydantic response schema serialization → standard envelope → return

---

## Components and Interfaces

### 1. Authentication and Identity Design

#### 1.1 Keycloak Realm Configuration

**Realm name:** `sl-dlr`

**Clients:**

| Client ID | Type | Flow | Notes |
|---|---|---|---|
| `sl-dlr-web` | Confidential | Authorization Code + PKCE | Next.js server-side rendering; `client_secret` in server environment only |
| `sl-dlr-mobile` | Public | Authorization Code + PKCE | Bare React Native; no secret possible in mobile app |
| `sl-dlr-api` | Bearer-only | — | FastAPI JWT validation; no login flow |
| `sl-dlr-institutional` | Confidential | Client Credentials | Financial institutions; machine-to-machine |

**Realm roles (mapped to JWT `realm_access.roles`):**

```
PUBLIC_USER        - unauthenticated / no role needed
CITIZEN            - registered citizen / landowner
SURVEYOR           - field officer
OFFICER            - land registration officer
DISTRICT_ADMIN     - district land administrator
NATIONAL_ADMIN     - national administrator
COMMUNITY_AUTH     - customary / community authority
FINANCIAL_INST     - financial institution / external institution
AUDIT_MANAGER      - national admin with audit log export access (additive)
```

**Token configuration:**
- Access token TTL: 900 seconds (15 minutes)
- Refresh token TTL: role-based (configurable in Keycloak)
  - CITIZEN, SURVEYOR: 7 days
  - OFFICER, DISTRICT_ADMIN: 8 hours
  - NATIONAL_ADMIN, FINANCIAL_INST: 4 hours
- Token signing algorithm: RS256
- JWKS endpoint: `https://{keycloak_host}/realms/sl-dlr/protocol/openid-connect/certs`

**JWT payload structure:**

```json
{
  "iss": "https://iam.sl-dlr.gov.sl/realms/sl-dlr",
  "sub": "a3f7e291-8b4c-4c72-bf4e-1234567890ab",
  "aud": ["sl-dlr-api"],
  "exp": 1700000000,
  "iat": 1699999100,
  "jti": "unique-token-id",
  "realm_access": {
    "roles": ["OFFICER"]
  },
  "resource_access": {},
  "preferred_username": "j.koroma@nla.gov.sl",
  "email": "j.koroma@nla.gov.sl",
  "email_verified": true,
  "name": "Joseph Koroma",
  "sl_dlr_user_id": "a3f7e291-8b4c-4c72-bf4e-1234567890ab",
  "sl_dlr_district_id": "district-uuid-here",
  "mfa_authenticated": true,
  "session_state": "session-uuid"
}
```

Custom claims `sl_dlr_user_id` and `sl_dlr_district_id` are added via a Keycloak mapper that reads from the user's attributes. `mfa_authenticated` is set by the Keycloak OTP required action on the OFFICER/DISTRICT_ADMIN/NATIONAL_ADMIN flow.

#### 1.2 FastAPI Auth Middleware

`app/core/auth.py`:

```python
# Dependency injected into all authenticated routes
async def get_auth_context(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    jwks_client: JWKSClient = Depends(get_jwks_client),
) -> AuthContext:
    token = credentials.credentials
    payload = jwks_client.decode(token)  # validates sig, exp, iss, aud
    roles = payload.get("realm_access", {}).get("roles", [])
    return AuthContext(
        user_id=payload["sl_dlr_user_id"],
        keycloak_id=payload["sub"],
        roles=roles,
        district_id=payload.get("sl_dlr_district_id"),
        mfa_authenticated=payload.get("mfa_authenticated", False),
        correlation_id=request.headers.get("X-Correlation-ID"),
    )
```

JWKS public keys are cached in Redis with a 5-minute TTL. Cache miss triggers a synchronous fetch from Keycloak. The cache uses the key `jwks:{kid}` where `kid` is the JWT header's key ID.

**RBAC permission checks** are implemented as FastAPI dependency functions:

```python
def require_role(*required_roles: str):
    async def _check(auth: AuthContext = Depends(get_auth_context)):
        if not any(r in auth.roles for r in required_roles):
            raise HTTPException(status_code=403, detail="AUTH_INSUFFICIENT_ROLE")
        return auth
    return _check

# Usage on route:
@router.post("/applications/{id}/approve")
async def approve_application(
    id: UUID,
    auth: AuthContext = Depends(require_role("OFFICER", "DISTRICT_ADMIN")),
    ...
):
```

#### 1.3 MFA Enforcement Design

Keycloak Authentication Flows:

- **Browser flow for OFFICER/DISTRICT_ADMIN/NATIONAL_ADMIN/FINANCIAL_INST:**
  1. Username + Password form
  2. OTP Required action (TOTP via Google Authenticator / Authy) — REQUIRED
  3. Session established → token issued with `mfa_authenticated: true`

- **Browser flow for CITIZEN/SURVEYOR:**
  1. Username + Password form
  2. OTP conditional action — OPTIONAL (user prompted to configure but can skip)
  3. Session established

- **MFA enforcement gate in FastAPI:**
  For endpoints designated as high-security (approval, revocation, admin operations), the middleware checks `mfa_authenticated: true` in the JWT. If false for a role that requires MFA, the request is rejected with `AUTH_MFA_REQUIRED`.

**MFA lockout:** Keycloak enforces 5 failed OTP attempts → account locked for configurable duration. Lock event is consumed by the audit log via Keycloak event listener configured to POST to `/api/v1/admin/auth-events`.

#### 1.4 Password Policy (Keycloak Realm Configuration)

```
Minimum length: 12
Uppercase required: 1
Lowercase required: 1
Digit required: 1
Special character required: 1
Password history: 10 previous passwords
Minimum age: 1 day (prevents rapid cycling)
Maximum age: 90 days for officers; 365 days for citizens
Brute force: 5 failures in 10 minutes → 30-minute lockout
```

#### 1.5 Offline Authentication Design (Mobile)

```mermaid
sequenceDiagram
    participant Surveyor
    participant MobileApp as React Native App
    participant Keystore as Android Keystore
    participant Backend as FastAPI API
    participant Keycloak

    Note over Surveyor,Keycloak: Initial Online Authentication
    Surveyor->>MobileApp: Enter username + password + TOTP
    MobileApp->>Keycloak: Authorization Code + PKCE flow
    Keycloak-->>MobileApp: access_token (15min) + refresh_token (7d)
    MobileApp->>Keystore: Store encrypted session bundle\n{access_token, refresh_token, user_id,\ndistrict_id, roles, cached_until: now+24h}
    MobileApp->>Backend: GET /api/v1/surveys/sync/pull
    Backend-->>MobileApp: assigned tasks, parcel cache, map tile list
    
    Note over Surveyor,Keystore: Going Offline
    Surveyor->>MobileApp: Open app (offline)
    MobileApp->>Keystore: Decrypt session bundle using biometric/PIN
    Keystore-->>MobileApp: session bundle
    MobileApp->>MobileApp: Check cached_until > now
    MobileApp-->>Surveyor: Logged in (offline mode)

    Note over Surveyor,Keystore: TTL Expired
    Surveyor->>MobileApp: Open app (offline, >24h since last sync)
    MobileApp->>MobileApp: cached_until < now
    MobileApp-->>Surveyor: Session expired — reconnect required
```

The session bundle is encrypted using AES-256-GCM. The AES key is managed by the Android Keystore, bound to the device's biometric/PIN lock. The key is never exported from the Keystore. Access to the key requires biometric confirmation.

Session bundle schema:
```json
{
  "access_token": "...",
  "refresh_token": "...",
  "user_id": "uuid",
  "keycloak_id": "uuid",
  "roles": ["SURVEYOR"],
  "district_id": "uuid",
  "cached_until": 1700085600,
  "device_id": "uuid"
}
```

Remote revocation: Backend maintains a `revoked_device_sessions` table with `user_id`, `device_id`, `revoked_at`. When the mobile app reconnects, it sends `device_id` in the `X-Device-ID` header. The auth middleware checks this table. If the device is revoked, the response is 401 with `AUTH_DEVICE_REVOKED`, and the mobile app clears the local session bundle.

#### 1.6 Rate Limiting Configuration (Nginx)

```nginx
# /etc/nginx/conf.d/rate_limits.conf

# Zones
limit_req_zone $binary_remote_addr zone=public_verify:10m rate=60r/m;
limit_req_zone $binary_remote_addr zone=auth_endpoints:10m rate=10r/m;
limit_req_zone $http_x_user_id zone=authenticated_api:10m rate=300r/m;

# Applied per location block:
# /api/v1/verifications       → limit_req zone=public_verify burst=20 nodelay;
# /api/v1/auth                → limit_req zone=auth_endpoints burst=5 nodelay;
# /api/v1/* (authenticated)   → limit_req zone=authenticated_api burst=50 nodelay;
```

Rate limit exceeded responses return HTTP 429 with body `{"success": false, "error": {"code": "RATE_LIMIT_EXCEEDED", ...}}`.


---

### 2. Land Registration Application Design

#### 2.1 Application Domain Model

**`land_registration_applications` table** (extends Phase 0 ERD):

```sql
CREATE TABLE land_registration_applications (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_number        VARCHAR(40) NOT NULL UNIQUE,  -- SL-APP-2024-WA-0001234
    applicant_id            UUID NOT NULL REFERENCES users(id),
    parcel_id               UUID REFERENCES parcels(id),  -- NULL until parcel registered
    tenure_type             VARCHAR(30) NOT NULL,
    land_use_type           VARCHAR(30) NOT NULL,
    location_description    TEXT NOT NULL,
    approximate_area_sqm    NUMERIC(12,2),
    ownership_basis         TEXT NOT NULL,
    applicant_declaration   BOOLEAN NOT NULL DEFAULT false,
    status                  VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    rejection_reason        TEXT,
    suspension_reason       TEXT,
    submitted_at            TIMESTAMPTZ,
    assigned_officer_id     UUID REFERENCES users(id),
    assigned_at             TIMESTAMPTZ,
    district_id             UUID NOT NULL REFERENCES districts(id),
    chiefdom_id             UUID REFERENCES chiefdoms(id),
    last_autosave_at        TIMESTAMPTZ,
    application_type        VARCHAR(30) NOT NULL DEFAULT 'FIRST_REGISTRATION',
    public_notice_published_at  TIMESTAMPTZ,
    public_notice_expires_at    TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes
CREATE INDEX idx_applications_applicant ON land_registration_applications(applicant_id);
CREATE INDEX idx_applications_status ON land_registration_applications(status);
CREATE INDEX idx_applications_district ON land_registration_applications(district_id);
CREATE INDEX idx_applications_officer ON land_registration_applications(assigned_officer_id);
CREATE INDEX idx_applications_submitted_at ON land_registration_applications(submitted_at DESC);
```

**`application_state_history` table:**

```sql
CREATE TABLE application_state_history (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id    UUID NOT NULL REFERENCES land_registration_applications(id),
    from_state        VARCHAR(30),
    to_state          VARCHAR(30) NOT NULL,
    transitioned_by   UUID REFERENCES users(id),
    transition_role   VARCHAR(30),
    notes             TEXT,
    officer_only      BOOLEAN NOT NULL DEFAULT false,  -- if true, not shown to citizen
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_app_history_application ON application_state_history(application_id);
```

**`additional_info_requests` table:**

```sql
CREATE TABLE additional_info_requests (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id    UUID NOT NULL REFERENCES land_registration_applications(id),
    requested_by      UUID NOT NULL REFERENCES users(id),
    description       TEXT NOT NULL,
    deadline          DATE NOT NULL,
    response_received_at TIMESTAMPTZ,
    response_notes    TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 2.2 Application Reference Number Generation

Format: `SL-APP-{YEAR}-{DISTRICT_CODE}-{SEQUENCE}`

Example: `SL-APP-2024-WA-0001234`

Implementation: PostgreSQL sequence per `(year, district_id)` combination, created on first application submission for that combination.

```sql
-- Sequence name pattern: app_seq_{year}_{district_code}
-- Created dynamically if not exists:
CREATE SEQUENCE IF NOT EXISTS app_seq_2024_WA START 1;

-- Reference number generation (in Python service):
sequence_number = await db.fetchval(
    f"SELECT nextval('app_seq_{year}_{district_code}')"
)
reference_number = f"SL-APP-{year}-{district_code}-{sequence_number:07d}"
```

#### 2.3 Workflow Engine Design

The `transitions` Python library is used to implement the application state machine. Each state machine instance is attached to an `Application` domain model object.

**State machine definition (`app/domains/application/workflow_engine.py`):**

```python
from transitions import Machine

APPLICATION_STATES = [
    'DRAFT', 'SUBMITTED', 'UNDER_REVIEW',
    'SURVEY_REQUIRED', 'SURVEY_COMPLETED',
    'DOCUMENT_VERIFICATION', 'PUBLIC_NOTICE', 'OBJECTION_RECEIVED',
    'AWAITING_APPROVAL', 'APPROVED', 'REJECTED',
    'REGISTERED', 'SUSPENDED', 'CANCELLED'
]

APPLICATION_TRANSITIONS = [
    # (trigger, source, dest, conditions, unless, roles)
    {'trigger': 'submit',          'source': 'DRAFT',               'dest': 'SUBMITTED',             'conditions': ['is_complete', 'identity_verified']},
    {'trigger': 'cancel',          'source': 'DRAFT',               'dest': 'CANCELLED'},
    {'trigger': 'accept_review',   'source': 'SUBMITTED',           'dest': 'UNDER_REVIEW'},
    {'trigger': 'reject',          'source': ['SUBMITTED','UNDER_REVIEW','DOCUMENT_VERIFICATION','AWAITING_APPROVAL'], 'dest': 'REJECTED', 'conditions': ['has_rejection_reason']},
    {'trigger': 'require_survey',  'source': 'UNDER_REVIEW',        'dest': 'SURVEY_REQUIRED'},
    {'trigger': 'skip_to_docs',    'source': 'UNDER_REVIEW',        'dest': 'DOCUMENT_VERIFICATION'},
    {'trigger': 'suspend',         'source': ['UNDER_REVIEW','SURVEY_REQUIRED','SURVEY_COMPLETED','DOCUMENT_VERIFICATION','AWAITING_APPROVAL','REGISTERED'], 'dest': 'SUSPENDED'},
    {'trigger': 'survey_received', 'source': 'SURVEY_REQUIRED',     'dest': 'SURVEY_COMPLETED'},
    {'trigger': 'approve_survey',  'source': 'SURVEY_COMPLETED',    'dest': 'DOCUMENT_VERIFICATION'},
    {'trigger': 'reject_survey',   'source': 'SURVEY_COMPLETED',    'dest': 'UNDER_REVIEW'},
    {'trigger': 'publish_notice',  'source': 'DOCUMENT_VERIFICATION','dest': 'PUBLIC_NOTICE'},
    {'trigger': 'skip_notice',     'source': 'DOCUMENT_VERIFICATION','dest': 'AWAITING_APPROVAL'},
    {'trigger': 'request_more_docs','source': 'DOCUMENT_VERIFICATION','dest': 'UNDER_REVIEW'},
    {'trigger': 'receive_objection','source': 'PUBLIC_NOTICE',       'dest': 'OBJECTION_RECEIVED'},
    {'trigger': 'notice_expired',  'source': 'PUBLIC_NOTICE',       'dest': 'AWAITING_APPROVAL'},
    {'trigger': 'review_objection','source': 'OBJECTION_RECEIVED',  'dest': 'UNDER_REVIEW'},
    {'trigger': 'dismiss_objection','source': 'OBJECTION_RECEIVED', 'dest': 'AWAITING_APPROVAL'},
    {'trigger': 'approve',         'source': 'AWAITING_APPROVAL',   'dest': 'APPROVED'},
    {'trigger': 'register',        'source': 'APPROVED',            'dest': 'REGISTERED'},
    {'trigger': 'lift_suspension', 'source': 'SUSPENDED',           'dest': 'UNDER_REVIEW'},
    {'trigger': 'cancel_suspended','source': 'SUSPENDED',           'dest': 'CANCELLED'},
]
```

**Role authorization per transition** is enforced in the service layer before calling the machine trigger:

```python
TRANSITION_AUTHORIZED_ROLES = {
    'submit':           {'CITIZEN'},
    'cancel':           {'CITIZEN'},
    'accept_review':    {'OFFICER', 'DISTRICT_ADMIN'},
    'reject':           {'OFFICER', 'DISTRICT_ADMIN'},
    'require_survey':   {'OFFICER', 'DISTRICT_ADMIN'},
    'skip_to_docs':     {'OFFICER'},
    'suspend':          {'DISTRICT_ADMIN', 'NATIONAL_ADMIN'},
    'approve_survey':   {'OFFICER'},
    'reject_survey':    {'OFFICER'},
    'publish_notice':   {'OFFICER'},
    'skip_notice':      {'OFFICER'},
    'request_more_docs':{'OFFICER'},
    'receive_objection':{'SYSTEM'},
    'notice_expired':   {'SYSTEM'},
    'review_objection': {'OFFICER'},
    'dismiss_objection':{'OFFICER'},
    'approve':          {'OFFICER', 'DISTRICT_ADMIN'},
    'register':         {'SYSTEM'},
    'lift_suspension':  {'DISTRICT_ADMIN', 'NATIONAL_ADMIN'},
    'cancel_suspended': {'DISTRICT_ADMIN', 'NATIONAL_ADMIN'},
}
```

#### 2.4 Land Registration Lifecycle Sequence

```mermaid
sequenceDiagram
    participant Citizen
    participant WebApp as Next.js Web App
    participant API as FastAPI API
    participant WorkflowEngine as Workflow Engine
    participant DB as PostgreSQL
    participant Worker as Celery Worker
    participant Fabric as Hyperledger Fabric
    participant Notify as Notification Service

    Citizen->>WebApp: Initiate application
    WebApp->>API: POST /api/v1/applications
    API->>WorkflowEngine: create(state=DRAFT)
    API->>DB: INSERT application (DRAFT)
    API-->>WebApp: application_id, reference_number

    Citizen->>WebApp: Upload documents
    WebApp->>API: POST /api/v1/documents (multipart)
    API->>API: ClamAV scan + SHA-256 hash
    API->>DB: INSERT document record
    API-->>WebApp: document_id

    Citizen->>WebApp: Submit application
    WebApp->>API: POST /api/v1/applications/{id}/submit
    API->>WorkflowEngine: check is_complete(), identity_verified()
    WorkflowEngine->>DB: UPDATE status=SUBMITTED
    API->>DB: INSERT application_state_history
    API->>Notify: enqueue notify_citizen(SUBMITTED)
    API-->>WebApp: 200 OK

    Note over API,DB: Officer Review Phase
    API->>DB: INSERT into officer queue (district_id match)
    API->>Notify: enqueue notify_officers(NEW_SUBMISSION)

    Note over API,Worker: On Application APPROVED
    API->>WorkflowEngine: approve()
    WorkflowEngine->>DB: UPDATE status=APPROVED (transaction begins)
    API->>DB: INSERT parcel record
    API->>DB: INSERT ownership_interest record
    API->>DB: UPDATE status=REGISTERED
    DB-->>API: transaction committed
    API->>Worker: enqueue anchor_event(PARCEL_REGISTERED, parcel_id, payload_hash)
    API->>Worker: enqueue anchor_event(OWNERSHIP_REGISTERED, ...)
    API->>Worker: enqueue generate_certificate(application_id)
    Worker->>Fabric: LandRegistryContract.RegisterParcel(...)
    Worker->>Fabric: OwnershipContract.RegisterOwnership(...)
```

#### 2.5 Auto-Save Mechanism

**Frontend (Next.js):** React state in the application form is debounced (1-second debounce) and triggers a `PATCH /api/v1/applications/{id}/draft` call. The API updates the application record's draft fields and `last_autosave_at` timestamp. No state transition occurs on draft save.

**Backend endpoint:** `PATCH /api/v1/applications/{id}/draft` — accepts partial application fields, validates each provided field, persists to DB. Returns 200 with updated `last_autosave_at`.

**Conflict prevention:** The draft save endpoint uses an optimistic lock on `updated_at`. If the server's `updated_at` differs from the client's `updated_at` sent in the `X-Client-Updated-At` header, a 409 is returned to the client.


---

### 3. Survey Module Design

#### 3.1 Survey Entity Model

```sql
CREATE TABLE surveys (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id          UUID NOT NULL REFERENCES land_registration_applications(id),
    assigned_surveyor_id    UUID REFERENCES users(id),
    assigned_at             TIMESTAMPTZ,
    expected_completion_date DATE,
    status                  VARCHAR(30) NOT NULL DEFAULT 'ASSIGNED',
    -- captured geometry (set on submission)
    captured_geom           GEOMETRY(POLYGON, 32629),
    captured_area_sqm       NUMERIC(12,2),
    captured_perimeter_m    NUMERIC(10,2),
    accuracy_metres         NUMERIC(6,2),
    min_accuracy_metres     NUMERIC(6,2),
    max_accuracy_metres     NUMERIC(6,2),
    point_count             INTEGER,
    -- field evidence
    survey_notes            TEXT,
    field_date              DATE,
    equipment_type          VARCHAR(100),
    equipment_calibration_ref VARCHAR(100),
    -- signature
    digital_signature       TEXT,    -- base64-encoded Ed25519 signature
    signature_public_key    TEXT,    -- base64-encoded public key (device-bound)
    survey_record_hash      TEXT,    -- SHA-256 of signed survey content
    -- rejection
    rejection_reason        TEXT,
    -- sync metadata
    device_id               UUID,
    local_survey_id         UUID,    -- WatermelonDB local record ID (idempotency key)
    submitted_at            TIMESTAMPTZ,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_surveys_application ON surveys(application_id);
CREATE INDEX idx_surveys_surveyor ON surveys(assigned_surveyor_id);
CREATE INDEX idx_surveys_status ON surveys(status);
CREATE INDEX idx_surveys_local_id ON surveys(local_survey_id);
CREATE UNIQUE INDEX uq_surveys_local_id ON surveys(local_survey_id) WHERE local_survey_id IS NOT NULL;

CREATE TABLE survey_points (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id       UUID NOT NULL REFERENCES surveys(id),
    sequence_no     INTEGER NOT NULL,
    longitude       NUMERIC(11,8) NOT NULL,  -- WGS84
    latitude        NUMERIC(10,8) NOT NULL,   -- WGS84
    altitude_m      NUMERIC(8,2),
    accuracy_m      NUMERIC(6,2) NOT NULL,
    satellite_count INTEGER,
    fix_quality     VARCHAR(10),
    low_accuracy_flag BOOLEAN NOT NULL DEFAULT false,
    landmark_desc   TEXT,
    captured_at     TIMESTAMPTZ NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(survey_id, sequence_no)
);

CREATE TABLE survey_photos (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id       UUID NOT NULL REFERENCES surveys(id),
    storage_bucket  VARCHAR(100) NOT NULL,
    storage_key     TEXT NOT NULL,
    sha256_hash     TEXT NOT NULL,
    file_size_bytes INTEGER,
    mime_type       VARCHAR(50) NOT NULL DEFAULT 'image/jpeg',
    gps_latitude    NUMERIC(10,8),
    gps_longitude   NUMERIC(11,8),
    compass_heading NUMERIC(5,2),
    captured_at     TIMESTAMPTZ NOT NULL,
    description     TEXT,
    uploaded_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE survey_adjacencies (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id           UUID NOT NULL REFERENCES surveys(id),
    adjacent_parcel_ref VARCHAR(40),
    neighbor_desc       TEXT,
    direction           VARCHAR(20),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 3.2 WatermelonDB Schema (Mobile)

```javascript
// apps/mobile/src/database/schema.ts
import { appSchema, tableSchema } from '@nozbe/watermelondb';

export const surveySchema = appSchema({
  version: 1,
  tables: [
    tableSchema({
      name: 'survey_tasks',
      columns: [
        { name: 'server_id', type: 'string', isOptional: true },
        { name: 'application_id', type: 'string' },
        { name: 'application_reference', type: 'string' },
        { name: 'location_description', type: 'string' },
        { name: 'status', type: 'string' },
        { name: 'assigned_at', type: 'number' },
        { name: 'expected_completion_date', type: 'string', isOptional: true },
        { name: 'hint_latitude', type: 'number', isOptional: true },
        { name: 'hint_longitude', type: 'number', isOptional: true },
        { name: 'sync_status', type: 'string' },  // SYNCED | PENDING_SYNC | CONFLICT
        { name: 'created_at', type: 'number' },
        { name: 'updated_at', type: 'number' },
      ],
    }),
    tableSchema({
      name: 'survey_drafts',
      columns: [
        { name: 'server_id', type: 'string', isOptional: true },
        { name: 'task_id', type: 'string' },
        { name: 'field_date', type: 'string' },
        { name: 'survey_notes', type: 'string', isOptional: true },
        { name: 'equipment_type', type: 'string', isOptional: true },
        { name: 'equipment_calibration_ref', type: 'string', isOptional: true },
        { name: 'polygon_geojson', type: 'string', isOptional: true },  // GeoJSON string
        { name: 'area_sqm', type: 'number', isOptional: true },
        { name: 'perimeter_m', type: 'number', isOptional: true },
        { name: 'digital_signature', type: 'string', isOptional: true },
        { name: 'survey_record_hash', type: 'string', isOptional: true },
        { name: 'sync_status', type: 'string' },
        { name: 'rejection_reason', type: 'string', isOptional: true },
        { name: 'created_at', type: 'number' },
        { name: 'updated_at', type: 'number' },
      ],
    }),
    tableSchema({
      name: 'survey_points',
      columns: [
        { name: 'survey_draft_id', type: 'string' },
        { name: 'sequence_no', type: 'number' },
        { name: 'longitude', type: 'number' },
        { name: 'latitude', type: 'number' },
        { name: 'altitude_m', type: 'number', isOptional: true },
        { name: 'accuracy_m', type: 'number' },
        { name: 'satellite_count', type: 'number', isOptional: true },
        { name: 'fix_quality', type: 'string', isOptional: true },
        { name: 'low_accuracy_flag', type: 'boolean' },
        { name: 'landmark_desc', type: 'string', isOptional: true },
        { name: 'captured_at', type: 'number' },
        { name: 'created_at', type: 'number' },
        { name: 'updated_at', type: 'number' },
      ],
    }),
    tableSchema({
      name: 'survey_photos',
      columns: [
        { name: 'survey_draft_id', type: 'string' },
        { name: 'local_path', type: 'string' },  // encrypted local file path
        { name: 'file_size_bytes', type: 'number' },
        { name: 'sha256_hash', type: 'string', isOptional: true },
        { name: 'gps_latitude', type: 'number', isOptional: true },
        { name: 'gps_longitude', type: 'number', isOptional: true },
        { name: 'compass_heading', type: 'number', isOptional: true },
        { name: 'description', type: 'string', isOptional: true },
        { name: 'captured_at', type: 'number' },
        { name: 'uploaded', type: 'boolean' },
        { name: 'upload_key', type: 'string', isOptional: true },  // MinIO key after upload
        { name: 'created_at', type: 'number' },
        { name: 'updated_at', type: 'number' },
      ],
    }),
  ],
});
```

#### 3.3 GPS Capture Pipeline

```mermaid
sequenceDiagram
    participant GPS as Device GPS Hardware
    participant RNLocation as react-native location
    participant SurveyScreen as Survey Capture Screen
    participant Turf as Turf.js
    participant WatermelonDB as Local DB (WatermelonDB)

    SurveyScreen->>RNLocation: startObserving({accuracy: HIGH, interval: 1000})
    RNLocation-->>SurveyScreen: stream of position updates
    SurveyScreen->>SurveyScreen: Display live coords + accuracy + satellite count

    Surveyor->>SurveyScreen: Tap "Capture Point"
    SurveyScreen->>SurveyScreen: Check accuracy <= warning_threshold (10m default)
    alt accuracy > threshold
        SurveyScreen-->>Surveyor: Warning: low accuracy — confirm or wait
    end
    SurveyScreen->>WatermelonDB: INSERT survey_point {lat, lon, accuracy, ...}
    SurveyScreen->>Turf: polygon([...capturedPoints])
    Turf-->>SurveyScreen: area (sqm), perimeter (m), isValid
    SurveyScreen-->>Surveyor: Display updated polygon + area/perimeter
```

Area calculation uses `turf.area()` which computes spherical surface area. The server recalculates using PostGIS `ST_Area(ST_Transform(geom, 32629))` in metric metres as the canonical value.

#### 3.4 Digital Signature Design

Survey record hash computation before signing:

```python
# Deterministic serialization of survey content for signing
def compute_survey_hash(survey_data: dict) -> str:
    canonical = {
        "local_survey_id": survey_data["local_survey_id"],
        "task_id": survey_data["task_id"],
        "field_date": survey_data["field_date"],
        "polygon_geojson": survey_data["polygon_geojson"],  # canonical GeoJSON
        "area_sqm": round(survey_data["area_sqm"], 4),
        "perimeter_m": round(survey_data["perimeter_m"], 4),
        "survey_notes": survey_data.get("survey_notes", ""),
        "photo_hashes": sorted(survey_data.get("photo_hashes", [])),
        "point_count": survey_data["point_count"],
    }
    serialized = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()
```

On mobile (React Native / Android), the Ed25519 private key is stored in Android Keystore (`KeyPairGenerator.getInstance("Ed25519", "AndroidKeyStore")`). The public key is registered with the backend when the Surveyor first authenticates. The survey hash is signed using `Signature.getInstance("Ed25519").sign(survey_hash_bytes)`.

Backend verification:
```python
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_der_public_key

def verify_survey_signature(survey_hash: str, signature_b64: str, public_key_b64: str) -> bool:
    try:
        pub_key_bytes = base64.b64decode(public_key_b64)
        public_key = Ed25519PublicKey.from_public_bytes(pub_key_bytes)
        sig_bytes = base64.b64decode(signature_b64)
        public_key.verify(sig_bytes, bytes.fromhex(survey_hash))
        return True
    except Exception:
        return False
```

#### 3.5 Offline Sync Protocol

```mermaid
sequenceDiagram
    participant Mobile as Survey App (WatermelonDB)
    participant SyncEngine as WatermelonDB Sync
    participant API as POST /api/v1/surveys/sync

    Mobile->>SyncEngine: database.write(() => synchronize({...}))
    
    Note over SyncEngine,API: Push Phase
    SyncEngine->>API: POST /api/v1/surveys/sync/push\n{changes: {survey_drafts: {created: [...], updated: [...]}}}
    API->>API: Validate signatures on each survey_draft
    API->>API: Check idempotency (local_survey_id UNIQUE constraint)
    API->>API: Run GIS overlap detection on submitted geometries
    alt No conflicts
        API-->>SyncEngine: 200 {success: true}
    else Geometry conflict
        API-->>SyncEngine: 200 {success: true, conflicts: [{local_id: "...", reason: "..."}]}
        SyncEngine->>Mobile: Mark conflicted records with sync_status=CONFLICT
    end

    Note over SyncEngine,API: Pull Phase
    SyncEngine->>API: GET /api/v1/surveys/sync/pull?last_pulled_at={ts}
    API-->>SyncEngine: {changes: {survey_tasks: {created: [...], updated: [...]}}}
    SyncEngine->>Mobile: Apply pulled changes to WatermelonDB
    SyncEngine->>Mobile: Update sync timestamp
```

The `last_pulled_at` timestamp is stored in WatermelonDB's sync metadata. The server-side pull endpoint returns all records for the authenticated surveyor modified since `last_pulled_at` (using `updated_at > last_pulled_at`).

**Idempotency enforcement:** The `uq_surveys_local_id` unique index on `surveys(local_survey_id)` ensures that a re-submitted survey with the same `local_survey_id` results in an `ON CONFLICT DO NOTHING` upsert, returning 200 without creating a duplicate.


---

### 4. GIS and Parcel Management Design

#### 4.1 PostGIS Geometry Types

| Entity | Geometry Type | SRID | Notes |
|---|---|---|---|
| Parcel boundary | `GEOMETRY(POLYGON, 32629)` | EPSG:32629 | All cadastral parcel polygons |
| Parcel geometry history | `GEOMETRY(POLYGON, 32629)` | EPSG:32629 | Previous boundary versions |
| Survey captured geometry | `GEOMETRY(POLYGON, 32629)` | EPSG:32629 | Stored after server-side transform |
| District boundary | `GEOMETRY(MULTIPOLYGON, 32629)` | EPSG:32629 | Districts may be non-contiguous |
| Chiefdom boundary | `GEOMETRY(MULTIPOLYGON, 32629)` | EPSG:32629 | |
| Survey hint point | `GEOMETRY(POINT, 4326)` | EPSG:4326 | Approximate location from citizen application; stored as WGS84 for display |

#### 4.2 GeoJSON Ingestion Pipeline

```mermaid
flowchart LR
    A([Client submits GeoJSON polygon\nEPSG:4326]) --> B[Pydantic validates\nGeoJSON structure]
    B -->|Invalid| E1([Return VALIDATION_INVALID_GEOJSON])
    B -->|Valid| C[ST_GeomFromGeoJSON\nCreate PostGIS geometry]
    C --> D[ST_IsValid check]
    D -->|Invalid| E2([Return GIS_SELF_INTERSECTION])
    D -->|Valid| F[ST_NPoints >= 4 check]
    F -->|Fail| E3([Return GIS_INSUFFICIENT_POINTS])
    F -->|Pass| G[ST_Transform to EPSG:32629]
    G --> H[ST_Area >= 1.0 sqm check]
    H -->|Fail| E4([Return GIS_MINIMUM_AREA_VIOLATION])
    H -->|Pass| I[Overlap detection\nST_Intersects against active parcels]
    I -->|Overlap found| E5([Return PARCEL_OVERLAP\nwith conflicting IDs])
    I -->|Clean| J[Compute area_sqm and perimeter_m]
    J --> K([Accept geometry — insert to DB])
```

#### 4.3 Overlap Detection Query

```sql
-- Parameterized overlap detection query
-- :incoming_geojson = GeoJSON string from API client
-- :current_parcel_id = NULL for new parcels, UUID for boundary corrections
SELECT
    p.id,
    p.official_parcel_number,
    ST_AsGeoJSON(ST_Transform(p.boundary_geom, 4326)) AS boundary_geojson,
    ST_Area(
        ST_Intersection(
            p.boundary_geom,
            ST_Transform(ST_GeomFromGeoJSON(:incoming_geojson), 32629)
        )
    ) AS overlap_area_sqm
FROM parcels p
WHERE
    p.status NOT IN ('CANCELLED', 'REJECTED')
    AND (:current_parcel_id IS NULL OR p.id != :current_parcel_id)
    AND ST_Intersects(
        p.boundary_geom,
        ST_Transform(ST_GeomFromGeoJSON(:incoming_geojson), 32629)
    )
    AND ST_Area(
        ST_Intersection(
            p.boundary_geom,
            ST_Transform(ST_GeomFromGeoJSON(:incoming_geojson), 32629)
        )
    ) > :min_overlap_sqm;  -- configurable, default 1.0
```

The GiST index on `parcels.boundary_geom` ensures this query uses a spatial index for the `ST_Intersects` predicate, scaling to 500,000+ parcels.

#### 4.4 Parcel Map Tile API

The `/api/v1/maps/parcels` endpoint returns GeoJSON FeatureCollections for the current map viewport (bounding box parameter). For web display, parcels are colour-coded by status:

| Status | Colour |
|---|---|
| REGISTERED | `#22c55e` (green) |
| SUSPENDED | `#f59e0b` (amber) |
| DISPUTED | `#ef4444` (red) |
| APPLICATION_PENDING (informal) | `#3b82f6` (blue) |

The endpoint uses a bbox query with the GiST index:

```sql
SELECT p.id, p.official_parcel_number, p.status, p.tenure_type,
       ROUND(p.area_sqm::numeric, 2) AS area_sqm,
       ST_AsGeoJSON(ST_Transform(p.boundary_geom, 4326)) AS geometry
FROM parcels p
WHERE p.status NOT IN ('CANCELLED', 'REJECTED')
  AND ST_Intersects(
    p.boundary_geom,
    ST_Transform(
        ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326),
        32629
    )
  )
LIMIT :page_size OFFSET :offset;
```

For large viewports (> 1000 parcels), the endpoint automatically simplifies geometries using `ST_SimplifyPreserveTopology(geom, 10)` (10 metre tolerance) to reduce response payload size.

#### 4.5 Additional Parcel Schema Fields

```sql
-- Extended parcels table (building on Phase 0 ERD)
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS disputed BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE parcels ADD COLUMN IF NOT EXISTS disputed_since TIMESTAMPTZ;
CREATE INDEX idx_parcels_geom ON parcels USING GIST(boundary_geom);
CREATE INDEX idx_parcels_status ON parcels(status);
CREATE INDEX idx_parcels_district ON parcels(district_id);
CREATE INDEX idx_parcels_official_number ON parcels(official_parcel_number);
```


---

### 5. Ownership Registration and Transfer Design

#### 5.1 Ownership Interest Entity Model

Building on the Phase 0 ERD, additional constraints and fields:

```sql
CREATE TABLE ownership_interests (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id               UUID NOT NULL REFERENCES parcels(id),
    person_id               UUID NOT NULL REFERENCES persons(id),
    ownership_type          VARCHAR(30) NOT NULL,  -- SOLE|JOINT|FAMILY|INSTITUTIONAL|COMMUNITY
    tenure_type             VARCHAR(30) NOT NULL,
    interest_percentage     NUMERIC(6,3) NOT NULL,
    legal_basis             TEXT,
    legal_reference         VARCHAR(200),
    effective_date          DATE NOT NULL,
    end_date                DATE,                  -- NULL = currently active
    closed_by_transfer_id   UUID REFERENCES ownership_transfers(id),
    registered_by           UUID NOT NULL REFERENCES users(id),
    blockchain_tx_id        VARCHAR(200),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Partial index ensures 100% sum constraint is enforced efficiently
    CONSTRAINT interest_percentage_positive CHECK (interest_percentage > 0 AND interest_percentage <= 100)
);

CREATE INDEX idx_ownership_parcel_active ON ownership_interests(parcel_id) WHERE end_date IS NULL;
CREATE INDEX idx_ownership_person ON ownership_interests(person_id);
CREATE INDEX idx_ownership_parcel ON ownership_interests(parcel_id);

-- Function enforcing the 100% sum invariant (CP-03)
CREATE OR REPLACE FUNCTION check_ownership_sum()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE
    total NUMERIC;
BEGIN
    SELECT COALESCE(SUM(interest_percentage), 0) INTO total
    FROM ownership_interests
    WHERE parcel_id = NEW.parcel_id AND end_date IS NULL;
    
    IF ABS(total - 100.0) > 0.001 THEN
        RAISE EXCEPTION 'OWNERSHIP_INTEREST_SUM_VIOLATION: parcel % active interests sum to % not 100',
            NEW.parcel_id, total;
    END IF;
    RETURN NEW;
END;
$$;

-- Trigger fires AFTER each INSERT or UPDATE on ownership_interests
-- Note: this trigger fires after the full batch within a transaction,
-- so multi-owner registration works correctly within one transaction.
-- The application layer also validates before committing.
```

The application-layer ownership sum validation runs before the database write:

```python
async def validate_ownership_sum(parcel_id: UUID, new_interests: list[OwnershipInterest], db) -> None:
    """Validates CP-03: sum of active interests must equal 100.0"""
    existing_active = await ownership_repo.get_active_interests(parcel_id, db)
    # Exclude any interests being closed by this operation
    total = sum(i.interest_percentage for i in new_interests)
    if abs(total - 100.0) > 0.001:
        raise DomainException("OWNERSHIP_INTEREST_SUM_VIOLATION",
            f"Interests sum to {total}, must equal 100.0")
```

#### 5.2 Ownership Transfer Entity Model

```sql
CREATE TABLE ownership_transfers (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_number        VARCHAR(40) NOT NULL UNIQUE,
    parcel_id               UUID NOT NULL REFERENCES parcels(id),
    initiator_id            UUID NOT NULL REFERENCES users(id),
    transfer_type           VARCHAR(30) NOT NULL,  -- SALE|GIFT|INHERITANCE|PARTITION
    status                  VARCHAR(30) NOT NULL DEFAULT 'DRAFT',
    rejection_reason        TEXT,
    encumbrance_check_at    TIMESTAMPTZ,
    encumbrance_check_result VARCHAR(20),
    dispute_check_at        TIMESTAMPTZ,
    dispute_check_result    VARCHAR(20),
    officer_recommendation  TEXT,
    assigned_officer_id     UUID REFERENCES users(id),
    approved_by             UUID REFERENCES users(id),
    approved_at             TIMESTAMPTZ,
    blockchain_tx_id        VARCHAR(200),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE transfer_parties (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transfer_id         UUID NOT NULL REFERENCES ownership_transfers(id),
    party_role          VARCHAR(20) NOT NULL,  -- SELLER|BUYER
    person_id           UUID NOT NULL REFERENCES persons(id),
    interest_percentage NUMERIC(6,3) NOT NULL,
    consent_recorded_at TIMESTAMPTZ,
    consent_by          UUID REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 5.3 Transfer Workflow State Machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT : Seller initiates transfer

    DRAFT --> CHECKS_PENDING : Seller submits buyer info
    CHECKS_PENDING --> BLOCKED : Active blocking encumbrance or restriction
    CHECKS_PENDING --> CONSENTS_REQUIRED : Clean checks — collect consents
    CONSENTS_REQUIRED --> OFFICER_REVIEW : All consents collected
    OFFICER_REVIEW --> AWAITING_DISTRICT_APPROVAL : Officer recommends
    OFFICER_REVIEW --> REJECTED : Officer rejects
    AWAITING_DISTRICT_APPROVAL --> RE_CHECKING : District Admin begins final review
    RE_CHECKING --> BLOCKED : New encumbrance or dispute detected
    RE_CHECKING --> APPROVED : Clean re-check — District Admin approves
    APPROVED --> EXECUTED : System executes atomically
    EXECUTED --> [*]
    BLOCKED --> [*]
    REJECTED --> [*]
```

#### 5.4 Transfer Atomicity Design

The critical transfer execution (steps 11–16 of Workflow 2) is wrapped in a single PostgreSQL transaction:

```python
async def execute_transfer(transfer_id: UUID, db: AsyncSession) -> None:
    """
    Atomic execution of ownership transfer.
    Implements CP-10: all-or-nothing atomicity.
    """
    async with db.begin():  # single transaction
        transfer = await transfer_repo.get_locked(transfer_id, db)  # SELECT FOR UPDATE
        
        # Re-run encumbrance check (CP-13: must check at approval time)
        encumbrances = await encumbrance_repo.get_active_blocking(transfer.parcel_id, db)
        if encumbrances:
            raise DomainException("OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE",
                f"Active blocking encumbrances: {[e.id for e in encumbrances]}")
        
        # Re-run dispute check (CP-14)
        disputes = await dispute_repo.get_transfer_blocking(transfer.parcel_id, db)
        if disputes:
            raise DomainException("OWNERSHIP_TRANSFER_BLOCKED_DISPUTE",
                f"Transfer-blocking disputes: {[d.id for d in disputes]}")
        
        # Step 1: Close previous ownership records
        await ownership_repo.close_all_active(transfer.parcel_id, db,
            end_date=date.today(), closed_by_transfer_id=transfer_id)
        
        # Step 2: Create new ownership records
        new_interests = build_new_interests(transfer)
        await ownership_repo.create_batch(new_interests, db)
        
        # Step 3: Validate sum invariant (CP-03)
        await validate_ownership_sum(transfer.parcel_id, new_interests, db)
        
        # Step 4: Mark old certificate SUPERSEDED (CP-18: irreversible)
        await certificate_repo.supersede_active(transfer.parcel_id, db,
            superseded_by=None)  # new cert ID set after generation
        
        # Step 5: Update transfer status
        await transfer_repo.mark_executed(transfer_id, db)
        
        # Transaction commits here — if any step raises, full rollback
    
    # Post-transaction: enqueue async tasks (outside transaction — fire-and-forget)
    await celery_app.send_task("anchor_event", args=["OWNERSHIP_TRANSFERRED", ...])
    await celery_app.send_task("generate_certificate", args=[transfer.parcel_id, ...])
    await celery_app.send_task("send_notification", args=["TRANSFER_COMPLETED", ...])
```


---

### 6. Digital Certificate Design

#### 6.1 Certificate Generation Pipeline

```mermaid
sequenceDiagram
    participant WorkflowEngine as Workflow Engine
    participant CertService as Certificate Service
    participant DB as PostgreSQL
    participant MinIO as MinIO Object Store
    participant Celery as Celery Worker
    participant Fabric as Hyperledger Fabric
    participant Notify as Notification Service

    WorkflowEngine->>CertService: generate_certificate(application_id, parcel_id, owner_id)
    CertService->>DB: Fetch parcel, ownership_interest, person records
    CertService->>CertService: Render HTML certificate template (Jinja2)
    CertService->>CertService: WeasyPrint: HTML → PDF bytes
    CertService->>CertService: Compute SHA-256(pdf_bytes) → cert_hash
    CertService->>CertService: Generate 32-char URL-safe random qr_token
    CertService->>CertService: Generate QR code PNG (qrcode library)\nURL: https://verify.sl-dlr.gov.sl/v/{qr_token}
    CertService->>CertService: Embed QR PNG into PDF (re-render with QR)
    CertService->>CertService: Recompute SHA-256(final_pdf_bytes) → final_cert_hash
    CertService->>MinIO: PUT sl-dlrbvp-certificates/{cert_id}/{cert_id}.pdf
    CertService->>DB: INSERT certificate {cert_number, parcel_id, ownership_interest_id,\nsha256_hash=final_cert_hash, qr_token, status=ACTIVE}
    CertService->>Celery: enqueue anchor_event(CERTIFICATE_ISSUED, cert_id, final_cert_hash)
    CertService->>Notify: enqueue notify(CERTIFICATE_ISSUED, owner_id)
    Celery->>Fabric: CertificateContract.IssueCertificate(parcelId, certId, certHash, ...)
    Fabric-->>Celery: fabric_tx_id
    Celery->>DB: UPDATE certificates SET blockchain_tx_id = fabric_tx_id
```

#### 6.2 Certificate Number Format

`SL-CERT-{YEAR}-{DISTRICT_CODE}-{SEQUENCE}`

Example: `SL-CERT-2024-WA-0001234`

Generated using a per-(year, district) PostgreSQL sequence, same mechanism as application reference numbers.

#### 6.3 WeasyPrint Certificate Template

The certificate HTML template (`app/domains/certificate/templates/certificate.html`) uses Jinja2 and is rendered with WeasyPrint:

**Required template fields:**
- Certificate number
- Official Parcel Number
- Owner name (as legally authorized — `person.full_name`)
- Parcel location description
- District and Chiefdom
- Area in square metres (formatted: `1,234.56 m²`)
- Registration date
- Issuing authority: "National Land Authority, Republic of Sierra Leone"
- NLA official seal (PNG image, embedded as base64)
- QR code PNG (embedded as base64 data URI)
- Statement: "This certificate is issued under the authority of the National Land Authority"
- LEGAL_VALIDATION_REQUIRED for exact statutory language on certificates

CSS uses print-specific media queries (`@media print`). WeasyPrint renders at A4 size (210mm × 297mm).

#### 6.4 Certificate Verification Flow

```mermaid
sequenceDiagram
    participant PublicUser as Public User / Browser
    participant VerifPortal as Verification Portal
    participant API as GET /api/v1/verifications/certificate/{token}
    participant CertService as Certificate Service
    participant DB as PostgreSQL
    participant MinIO as MinIO
    participant Fabric as Hyperledger Fabric

    PublicUser->>VerifPortal: Scan QR code / enter certificate number
    VerifPortal->>API: GET /api/v1/verifications/certificate/{qr_token}
    API->>CertService: verify_certificate(qr_token)
    CertService->>DB: SELECT certificate WHERE qr_token = {token}
    DB-->>CertService: certificate record
    
    alt Certificate not found
        CertService-->>API: status=INVALID, reason=NOT_FOUND
    else Certificate found
        CertService->>MinIO: GET {cert_id}.pdf bytes
        CertService->>CertService: Compute SHA-256(retrieved_pdf_bytes)
        CertService->>CertService: Compare hash to certificates.sha256_hash
        alt Hash mismatch (CP-10)
            CertService->>DB: INSERT audit_log (CRITICAL: CERT_HASH_MISMATCH)
            CertService->>CertService: Trigger admin alert
            CertService-->>API: status=INVALID, reason=HASH_MISMATCH
        else Hash OK
            CertService->>Fabric: CertificateContract.VerifyCertificate(certId)
            Fabric-->>CertService: on-chain status
            CertService->>CertService: Resolve final status:\nDB status + hash check + chain status → unified result
            CertService-->>API: {status, certificate_number, parcel_number,\nparcel_location, area, registration_date}
        end
    end
    API-->>VerifPortal: verification result (no PII)
    VerifPortal-->>PublicUser: Display plain-language result
```

#### 6.5 Certificate Status Machine

```mermaid
stateDiagram-v2
    [*] --> ACTIVE : Certificate issued

    ACTIVE --> REVOKED : District Admin revokes (with reason)
    ACTIVE --> SUPERSEDED : New certificate issued for same parcel/owner (correction)\nor transfer executed

    REVOKED --> [*]
    SUPERSEDED --> [*]
```

Status transitions are monotonic (CP-18): `REVOKED` and `SUPERSEDED` are terminal states. The service layer enforces:

```python
CERTIFICATE_TERMINAL_STATES = {"REVOKED", "SUPERSEDED"}

def revoke_certificate(cert: Certificate, reason: str, revoking_officer: UUID) -> Certificate:
    if cert.status in CERTIFICATE_TERMINAL_STATES:
        raise DomainException("CERTIFICATE_ALREADY_TERMINAL",
            f"Certificate {cert.id} is already {cert.status}")
    cert.status = "REVOKED"
    cert.revocation_reason = reason
    cert.revoked_by = revoking_officer
    cert.revoked_at = datetime.utcnow()
    return cert
```

#### 6.6 Certificate Download Security

Certificate download is controlled; the PDF is never served as a direct MinIO URL. The flow:

1. `GET /api/v1/certificates/{id}/download` — authenticated, ownership check
2. Backend verifies requesting user is the registered owner (or Officer/Admin)
3. Backend verifies SHA-256 hash at download time (integrity check per CP-10)
4. Backend generates a MinIO pre-signed URL with 5-minute TTL
5. Backend returns the pre-signed URL to the client
6. Client fetches directly from MinIO using the time-limited URL
7. Download event recorded in Audit_Log


---

### 7. Encumbrance and Mortgage Design

#### 7.1 Encumbrance Entity Model

```sql
CREATE TABLE encumbrances (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id           UUID NOT NULL REFERENCES parcels(id),
    encumbrance_type    VARCHAR(40) NOT NULL,
    -- MORTGAGE | LEASE | COURT_RESTRICTION | CAVEAT |
    -- GOVERNMENT_RESTRICTION | DEVELOPMENT_RESTRICTION | OTHER_LEGAL_ENCUMBRANCE
    holder_id           UUID REFERENCES persons(id),         -- individual holder
    holder_institution_id UUID REFERENCES institutions(id),  -- institution holder (financial inst)
    legal_reference     VARCHAR(200),
    registration_date   DATE NOT NULL,
    expiry_date         DATE,
    discharge_date      DATE,
    is_transfer_blocking BOOLEAN NOT NULL DEFAULT false,
    -- LEGAL_VALIDATION_REQUIRED: which types are always transfer-blocking
    consent_reference   TEXT,           -- owner consent documentation reference
    registered_by       UUID NOT NULL REFERENCES users(id),
    discharged_by       UUID REFERENCES users(id),
    blockchain_tx_id    VARCHAR(200),
    discharge_blockchain_tx_id VARCHAR(200),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_encumbrances_parcel ON encumbrances(parcel_id);
CREATE INDEX idx_encumbrances_active ON encumbrances(parcel_id) WHERE discharge_date IS NULL;
CREATE INDEX idx_encumbrances_blocking ON encumbrances(parcel_id)
    WHERE discharge_date IS NULL AND is_transfer_blocking = true;

CREATE TABLE institutions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            VARCHAR(200) NOT NULL,
    institution_type VARCHAR(50) NOT NULL,  -- BANK | GOVERNMENT | COURT | OTHER
    registration_ref VARCHAR(100),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 7.2 Active Encumbrance Check

The transfer pre-check query (runs twice: at initiation and at approval — CP-13):

```sql
SELECT COUNT(*) FROM encumbrances
WHERE parcel_id = :parcel_id
  AND discharge_date IS NULL
  AND is_transfer_blocking = true;
```

Returns count. If count > 0, transfer is blocked with `OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE`.

The full encumbrance detail query for Officers:

```sql
SELECT e.id, e.encumbrance_type, e.legal_reference, e.registration_date,
       e.discharge_date, e.is_transfer_blocking, e.expiry_date,
       e.blockchain_tx_id,
       COALESCE(p.full_name, i.name) AS holder_name,
       COALESCE('PERSON', 'INSTITUTION') AS holder_type
FROM encumbrances e
LEFT JOIN persons p ON e.holder_id = p.id
LEFT JOIN institutions i ON e.holder_institution_id = i.id
WHERE e.parcel_id = :parcel_id
ORDER BY e.registration_date DESC;
```

#### 7.3 Encumbrance Registration Workflow

```mermaid
sequenceDiagram
    participant FinInst as Financial Institution / Officer
    participant API as POST /api/v1/encumbrances
    participant EncService as Encumbrance Service
    participant DB as PostgreSQL
    participant Celery as Celery Worker
    participant Notify as Notification Service

    FinInst->>API: POST /api/v1/encumbrances\n{parcel_id, type=MORTGAGE, holder, legal_ref, consent_ref}
    API->>EncService: register_encumbrance(...)
    EncService->>DB: Verify parcel exists and is REGISTERED
    EncService->>DB: Verify owner consent reference (LEGAL_VALIDATION_REQUIRED)
    EncService->>DB: INSERT encumbrance {type, holder, legal_ref, registered_by}
    DB-->>EncService: encumbrance_id
    EncService->>Celery: enqueue anchor_event(ENCUMBRANCE_REGISTERED, encumbrance_id)
    EncService->>Notify: enqueue notify(ENCUMBRANCE_REGISTERED, parcel_owner_id)
    EncService-->>API: {encumbrance_id, status: ACTIVE}
    API-->>FinInst: 201 Created
```


---

### 8. Dispute Management Design

#### 8.1 Dispute Entity Model

```sql
CREATE TABLE disputes (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reference_number    VARCHAR(40) NOT NULL UNIQUE,
    parcel_id           UUID NOT NULL REFERENCES parcels(id),
    dispute_type        VARCHAR(40) NOT NULL,
    -- BOUNDARY_DISPUTE | OWNERSHIP_DISPUTE | DUPLICATE_SALE | ILLEGAL_TRANSFER |
    -- ENCROACHMENT | FORGED_DOCUMENTS | FAMILY_OWNERSHIP_DISPUTE |
    -- CUSTOMARY_LAND_DISPUTE | COMMUNITY_LAND_DISPUTE
    status              VARCHAR(30) NOT NULL DEFAULT 'OPEN',
    is_transfer_blocking BOOLEAN NOT NULL DEFAULT true,
    opened_by           UUID NOT NULL REFERENCES users(id),
    opened_by_role      VARCHAR(30) NOT NULL,
    assigned_officer_id UUID REFERENCES users(id),
    description         TEXT NOT NULL,
    resolution_decision TEXT,
    resolution_legal_basis TEXT,
    resolution_authority_ref VARCHAR(200),
    resolved_by         UUID REFERENCES users(id),
    resolved_at         TIMESTAMPTZ,
    blockchain_open_tx_id VARCHAR(200),
    blockchain_resolution_tx_id VARCHAR(200),
    opened_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_disputes_parcel ON disputes(parcel_id);
CREATE INDEX idx_disputes_status ON disputes(status);
CREATE INDEX idx_disputes_blocking ON disputes(parcel_id)
    WHERE status NOT IN ('RESOLVED', 'CLOSED') AND is_transfer_blocking = true;

CREATE TABLE dispute_state_history (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dispute_id      UUID NOT NULL REFERENCES disputes(id),
    from_state      VARCHAR(30),
    to_state        VARCHAR(30) NOT NULL,
    changed_by      UUID NOT NULL REFERENCES users(id),
    notes           TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE dispute_evidence (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dispute_id      UUID NOT NULL REFERENCES disputes(id),
    document_type   VARCHAR(50) NOT NULL,
    storage_bucket  VARCHAR(100) NOT NULL,
    storage_key     TEXT NOT NULL,
    sha256_hash     TEXT NOT NULL,
    blockchain_tx_id VARCHAR(200),
    uploaded_by     UUID NOT NULL REFERENCES users(id),
    description     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 8.2 Dispute State Machine

```mermaid
stateDiagram-v2
    [*] --> OPEN : Citizen / Authority submits dispute

    OPEN --> UNDER_REVIEW : Officer accepts
    UNDER_REVIEW --> MEDIATION : Officer routes to mediation
    UNDER_REVIEW --> INVESTIGATION : Officer routes to investigation
    UNDER_REVIEW --> RESOLVED : Officer resolves directly (minor disputes)
    MEDIATION --> INVESTIGATION : Mediation fails
    MEDIATION --> DECISION_PENDING : Mediation outcome being formalized
    INVESTIGATION --> HEARING : Formal hearing required
    HEARING --> DECISION_PENDING : Hearing complete
    DECISION_PENDING --> RESOLVED : District Admin records resolution
    RESOLVED --> APPEALED : Party lodges appeal
    APPEALED --> CLOSED : National Admin closes appeal
    RESOLVED --> CLOSED : No appeal — District Admin closes
```

**Enforcement rules:**
- All state transitions require an authorized human action (no automated transitions) per BR-021
- `RESOLVED → APPEALED` requires Citizen or Community_Authority action
- `APPEALED → CLOSED` requires `NATIONAL_ADMIN` or `DISTRICT_ADMIN`
- When dispute transitions to `RESOLVED`: parcel's `disputed` flag is cleared if no other open disputes remain

**Transfer-blocking check query (CP-14):**

```sql
SELECT COUNT(*) FROM disputes
WHERE parcel_id = :parcel_id
  AND status NOT IN ('RESOLVED', 'CLOSED')
  AND is_transfer_blocking = true;
```

#### 8.3 Dispute Reference Number

Format: `SL-DISP-{YEAR}-{DISTRICT_CODE}-{SEQUENCE}`

Example: `SL-DISP-2024-WA-0000089`


---

### 9. Public Verification Design

#### 9.1 Verification Endpoint Design

The Verification Portal requires no authentication. All endpoints are read-only, rate-limited at Nginx (60 req/min per IP), and return only approved non-PII fields.

**Certificate verification endpoint:**

`GET /api/v1/verifications/certificate/{token}`

No `Authorization` header required. The `token` path parameter accepts either:
- The 32-character `qr_token` (from QR code URL)
- The certificate number (format: `SL-CERT-YYYY-XX-NNNNNNN`) — resolved to the certificate record

**Response schema (VALID):**

```json
{
  "success": true,
  "data": {
    "status": "VALID",
    "certificate_number": "SL-CERT-2024-WA-0001234",
    "official_parcel_number": "SL-WA-0024371-C",
    "parcel_location_description": "Northern boundary of 15 Wilberforce Street, Freetown, Western Area",
    "district": "Western Area",
    "chiefdom": "Mountain Rural District",
    "area_sqm": 2456.78,
    "registration_date": "2024-03-15",
    "issuing_authority": "National Land Authority, Republic of Sierra Leone",
    "blockchain_anchored": true,
    "verification_timestamp": "2024-11-01T10:30:00Z"
  }
}
```

**Response schema (REVOKED/SUPERSEDED):**

```json
{
  "success": true,
  "data": {
    "status": "REVOKED",
    "certificate_number": "SL-CERT-2024-WA-0001234",
    "revocation_message": "This certificate has been revoked by the National Land Authority.",
    "verification_timestamp": "2024-11-01T10:30:00Z"
  }
}
```

No revocation reason details are exposed to Public_Users.

**Parcel status endpoint:**

`GET /api/v1/verifications/parcel/{official_parcel_number}`

```json
{
  "success": true,
  "data": {
    "official_parcel_number": "SL-WA-0024371-C",
    "status": "REGISTERED",
    "district": "Western Area",
    "tenure_type": "FREEHOLD",
    "area_sqm": 2456.78,
    "registration_date": "2024-03-15",
    "has_open_disputes": false,
    "has_restrictions": false
  }
}
```

`has_open_disputes` and `has_restrictions` are boolean flags only — no details exposed — LEGAL_VALIDATION_REQUIRED for exact public disclosure rules.

#### 9.2 QR Code Scan Flow (Mobile)

```
1. User opens Verification Portal in mobile browser or native in-app browser
2. User taps "Scan QR Code" → React Native camera with QR decoder (react-native-vision-camera + MLKit)
3. QR decoder extracts URL: https://verify.sl-dlr.gov.sl/v/{qr_token}
4. App opens URL in in-app browser (react-native-inappbrowser-reborn) OR navigates to verification screen
5. Verification screen: GET /api/v1/verifications/certificate/{qr_token}
6. Display result with plain language and status icon
```


---

### 10. Notification Design

#### 10.1 Notification Architecture

```mermaid
flowchart LR
    subgraph DomainServices["Domain Service Layer"]
        AppService["Application Service"]
        CertService["Certificate Service"]
        TransferService["Transfer Service"]
        DisputeService["Dispute Service"]
        EncService["Encumbrance Service"]
    end

    subgraph NotifWorker["Celery Worker: send_notification task"]
        Router["Event Router\n(maps event_type → template + recipients + channels)"]
        Jinja2["Jinja2 Template Engine\n(per-channel, per-language templates)"]
        PrefLookup["User Preference Lookup\n(DB: user_notification_prefs)"]
    end

    subgraph Channels["Delivery Channels"]
        InApp["In-App DB Record\n(notifications table)"]
        Email["Email\nSendGrid SMTP Adapter"]
        Push["Push\nFCM (Android)\nAPNs stub (iOS)"]
    end

    DomainServices -->|enqueue send_notification\n(event_type, user_ids, context)| NotifWorker
    Router --> Jinja2
    Jinja2 --> PrefLookup
    PrefLookup --> InApp
    PrefLookup --> Email
    PrefLookup --> Push
```

All notification dispatch is **asynchronous via Celery**. Domain services never wait for notification delivery. Failed deliveries are retried with exponential backoff (3 attempts: 1min, 5min, 15min). Exhausted retries are logged to `audit_log` with action_type `NOTIFICATION_DELIVERY_FAILED`.

#### 10.2 Notification Database Schema

```sql
CREATE TABLE notifications (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    event_type      VARCHAR(60) NOT NULL,
    title           VARCHAR(200) NOT NULL,
    body            TEXT NOT NULL,
    reference_type  VARCHAR(40),  -- APPLICATION | PARCEL | CERTIFICATE | DISPUTE | TRANSFER
    reference_id    UUID,
    channel         VARCHAR(20) NOT NULL,  -- IN_APP | EMAIL | PUSH
    is_read         BOOLEAN NOT NULL DEFAULT false,
    sent_at         TIMESTAMPTZ,
    failed          BOOLEAN NOT NULL DEFAULT false,
    retry_count     INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_notifications_user ON notifications(user_id);
CREATE INDEX idx_notifications_unread ON notifications(user_id) WHERE is_read = false;

CREATE TABLE user_notification_prefs (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id),
    event_type  VARCHAR(60) NOT NULL,
    channel     VARCHAR(20) NOT NULL,
    enabled     BOOLEAN NOT NULL DEFAULT true,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE(user_id, event_type, channel)
);

CREATE TABLE user_devices (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         UUID NOT NULL REFERENCES users(id),
    device_id       UUID NOT NULL UNIQUE,
    device_platform VARCHAR(20) NOT NULL,  -- ANDROID | IOS
    push_token      TEXT NOT NULL,
    push_token_valid BOOLEAN NOT NULL DEFAULT true,
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at    TIMESTAMPTZ
);
CREATE INDEX idx_user_devices_user ON user_devices(user_id);
```

#### 10.3 Notification Event Mapping Table

| Event Type | Recipients | In-App | Email | Push | Priority | Notes |
|---|---|---|---|---|---|---|
| `APPLICATION_SUBMITTED` | Citizen | ✅ | ✅ | ✅ | High | Transactional — cannot opt out |
| `APPLICATION_ASSIGNED` | Officer | ✅ | ✅ | ❌ | Medium | |
| `SURVEY_ASSIGNED` | Surveyor | ✅ | ✅ | ✅ | High | |
| `SURVEY_SUBMITTED` | Officer | ✅ | ❌ | ❌ | Medium | |
| `ADDITIONAL_INFO_REQUESTED` | Citizen | ✅ | ✅ | ✅ | High | |
| `APPLICATION_APPROVED` | Citizen | ✅ | ✅ | ✅ | High | |
| `APPLICATION_REJECTED` | Citizen | ✅ | ✅ | ✅ | High | |
| `OBJECTION_RECEIVED` | Officer, Citizen | ✅ | ✅ | ✅ | High | |
| `OBJECTION_PERIOD_EXPIRED` | Officer | ✅ | ✅ | ❌ | Medium | |
| `TRANSFER_INITIATED` | Seller, Buyer, Officer | ✅ | ✅ | ✅ | High | |
| `TRANSFER_COMPLETED` | Seller, Buyer | ✅ | ✅ | ✅ | High | |
| `CERTIFICATE_ISSUED` | Owner | ✅ | ✅ | ✅ | High | |
| `CERTIFICATE_REVOKED` | Owner | ✅ | ✅ | ✅ | Critical | |
| `DISPUTE_OPENED` | Officer, Parties | ✅ | ✅ | ✅ | High | |
| `DISPUTE_STATE_CHANGED` | Parties | ✅ | ✅ | ❌ | Medium | |
| `DISPUTE_RESOLVED` | Parties | ✅ | ✅ | ✅ | High | |
| `ENCUMBRANCE_REGISTERED` | Owner | ✅ | ✅ | ✅ | High | |
| `ENCUMBRANCE_DISCHARGED` | Owner | ✅ | ✅ | ✅ | High | |
| `BLOCKCHAIN_ANCHOR_FAILED` | National Admin | ✅ | ✅ | ❌ | Critical | Admin only |
| `CERT_HASH_MISMATCH` | National Admin | ✅ | ✅ | ❌ | Critical | Security alert |
| `SUSPICIOUS_ACTIVITY` | District Admin | ✅ | ✅ | ❌ | High | Admin only |

**Transactional notifications** (`APPLICATION_SUBMITTED`, `APPLICATION_APPROVED`, `APPLICATION_REJECTED`, `CERTIFICATE_ISSUED`, `CERTIFICATE_REVOKED`, `TRANSFER_COMPLETED`) are always delivered regardless of user preference settings, as they constitute official government correspondence.

#### 10.4 Push Notification Payload Design

Push payloads never contain PII (per design principle 4):

```json
{
  "notification": {
    "title": "Application Update",
    "body": "Your land registration application has been approved."
  },
  "data": {
    "event_type": "APPLICATION_APPROVED",
    "reference_type": "APPLICATION",
    "reference_id": "SL-APP-2024-WA-0001234",
    "timestamp": "2024-11-01T10:30:00Z"
  }
}
```

The `data` payload allows the mobile app to deep-link to the relevant screen.


---

### 11. Administrative Functions Design

#### 11.1 User Management via Keycloak Admin API

User management uses the `python-keycloak` library for all IAM operations:

```python
# app/integrations/keycloak/admin_client.py
from python_keycloak import KeycloakAdmin

class KeycloakAdminClient:
    async def create_user(self, user_data: CreateUserRequest) -> str:
        """Returns Keycloak user ID (UUID)."""
        payload = {
            "username": user_data.email,
            "email": user_data.email,
            "firstName": user_data.first_name,
            "lastName": user_data.last_name,
            "enabled": True,
            "attributes": {
                "sl_dlr_district_id": [str(user_data.district_id)]
                if user_data.district_id else [],
            },
        }
        keycloak_id = await self._admin.create_user(payload)
        await self._admin.assign_realm_roles(
            user_id=keycloak_id,
            roles=[{"name": user_data.role}]
        )
        return keycloak_id

    async def deactivate_user(self, keycloak_id: str) -> None:
        await self._admin.update_user(keycloak_id, {"enabled": False})
        # Force-revoke all active sessions
        await self._admin.user_logout(keycloak_id)
```

The local `users` table mirrors the Keycloak user directory via `keycloak_id` foreign key. The local record stores `district_id`, `person_id`, and role for efficient queries without Keycloak round-trips.

#### 11.2 Audit Log Query API

Audit log is append-only (CP-11, BR-014). The query API is read-only, paginated, and access-controlled:

```
GET /api/v1/admin/audit-log
  ?user_id={uuid}
  &action_type={string}
  &resource_type={string}
  &resource_id={uuid}
  &from_date={ISO8601}
  &to_date={ISO8601}
  &ip_address={string}
  &page=1
  &page_size=50
```

Access: `NATIONAL_ADMIN` with `AUDIT_MANAGER` role can query all records. `DISTRICT_ADMIN` can query only records where `district_id = their district`. `OFFICER` can query only records for their own actions and their assigned cases.

The audit log table is partitioned by month (`PARTITION BY RANGE (created_at)`) with monthly partition creation automated:

```sql
CREATE TABLE audit_log (
    id              UUID DEFAULT gen_random_uuid(),
    user_id         UUID REFERENCES users(id),
    user_role       VARCHAR(30),
    action_type     VARCHAR(60) NOT NULL,
    resource_type   VARCHAR(40),
    resource_id     UUID,
    district_id     UUID REFERENCES districts(id),
    previous_state  JSONB,
    new_state       JSONB,
    ip_address      INET,
    session_id      VARCHAR(100),
    correlation_id  VARCHAR(100),
    blockchain_tx_id VARCHAR(200),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
) PARTITION BY RANGE (created_at);

-- Application user permissions (enforces CP-11)
GRANT INSERT, SELECT ON audit_log TO sl_dlr_app;
REVOKE UPDATE, DELETE ON audit_log FROM sl_dlr_app;

-- Database-level defense in depth (BR-014)
CREATE OR REPLACE FUNCTION prevent_audit_modification()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit log records cannot be modified or deleted';
END;
$$;
CREATE TRIGGER audit_log_immutable
    BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_modification();
```

#### 11.3 Suspicious Activity Detection

Rule-based detection runs as a Celery beat task every 5 minutes, evaluating configurable thresholds stored in `system_config`:

| Rule ID | Pattern | Default Threshold | Alert To |
|---|---|---|---|
| `RAPID_TRANSFERS` | Same parcel, > N transfers in 30 days | N = 2 | District Admin |
| `HIGH_VOLUME_APPLICATIONS` | Single user, > N applications in 7 days | N = 10 | District Admin |
| `REPEATED_OVERLAP_ATTEMPTS` | Same parcel target, > N rejected overlap attempts | N = 3 | District Admin |
| `AUTH_BRUTE_FORCE` | > N failed logins in 10 minutes (per IP) | N = 5 | National Admin |
| `BULK_OFFICER_APPROVALS` | Single officer, > N approvals in 1 hour | N = 10 | National Admin |

Detection logic (Python Celery beat task `check_suspicious_activity`):

```python
# Queries audit_log for each rule pattern
# If threshold exceeded: INSERT into suspicious_activity_alerts
# Enqueue send_notification(SUSPICIOUS_ACTIVITY, admin_ids)
# Does NOT block any transactions (BR from SRS)
```

```sql
CREATE TABLE suspicious_activity_alerts (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_id         VARCHAR(50) NOT NULL,
    details         JSONB NOT NULL,
    resource_type   VARCHAR(40),
    resource_id     UUID,
    user_id         UUID,
    district_id     UUID,
    reviewed        BOOLEAN NOT NULL DEFAULT false,
    reviewed_by     UUID REFERENCES users(id),
    reviewed_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 11.4 Report Generation Design

Small reports (< 10,000 rows): generated synchronously, returned as streamed response.
Large reports (≥ 10,000 rows or time-intensive): generated as a Celery task, stored in MinIO, download link returned.

```python
# Celery task: generate_report
@celery_app.task(name="generate_report", bind=True)
def generate_report(self, report_type: str, filters: dict, format: str, requested_by: UUID):
    data = report_queries[report_type](filters)
    if format == "pdf":
        pdf_bytes = render_report_pdf(data, report_type)
        key = f"reports/{requested_by}/{report_type}_{datetime.utcnow().isoformat()}.pdf"
        minio_client.put_object("sl-dlrbvp-reports", key, pdf_bytes)
    elif format == "csv":
        csv_bytes = render_report_csv(data)
        key = f"reports/{requested_by}/{report_type}_{datetime.utcnow().isoformat()}.csv"
        minio_client.put_object("sl-dlrbvp-reports", key, csv_bytes)
    # Notify requesting user that report is ready
    notify_report_ready(requested_by, key)
```

Report types supported: `registered_parcels`, `pending_applications`, `transfer_history`, `dispute_summary`, `survey_workload`, `certificate_issuance`, `encumbrance_summary`, `audit_export`.


---

### 12. Customary and Community Land Design

#### 12.1 Customary Consent Entity Model

```sql
CREATE TABLE customary_consents (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id      UUID NOT NULL REFERENCES land_registration_applications(id),
    authority_user_id   UUID NOT NULL REFERENCES users(id),
    authority_type      VARCHAR(40) NOT NULL,
    -- CHIEFDOM_AUTHORITY | COMMUNITY_LEADER | FAMILY_HEAD | TRADITIONAL_COUNCIL
    jurisdiction_area   VARCHAR(200),
    consent_decision    VARCHAR(20) NOT NULL,  -- GRANTED | WITHHELD | CONDITIONAL
    conditions_text     TEXT,
    recorded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_customary_consents_application ON customary_consents(application_id);

CREATE TABLE witness_declarations (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id      UUID NOT NULL REFERENCES land_registration_applications(id),
    witness_name        VARCHAR(200) NOT NULL,
    witness_role        VARCHAR(100),
    witness_community   VARCHAR(200),
    declaration_date    DATE NOT NULL,
    declaration_doc_id  UUID REFERENCES documents(id),
    recorded_by         UUID NOT NULL REFERENCES users(id),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

#### 12.2 Community Consent Workflow

The `COMMUNITY_REVIEW` sub-phase is embedded within the application's `DOCUMENT_VERIFICATION` state. When an application declares a customary tenure type, the workflow enforces that at least one `customary_consent` record with `consent_decision = GRANTED` exists before `skip_notice` or `publish_notice` is callable.

```python
# Guard condition added to workflow transitions for customary tenure
def customary_consent_satisfied(application: Application) -> bool:
    if application.tenure_type not in CUSTOMARY_TENURE_TYPES:
        return True  # non-customary: no consent required
    consents = application.customary_consents
    granted = [c for c in consents if c.consent_decision == "GRANTED"]
    return len(granted) > 0

# Added to publish_notice and skip_notice transitions:
{'trigger': 'publish_notice', ..., 'conditions': ['customary_consent_satisfied']}
```

**LEGAL_VALIDATION_REQUIRED** markers in the customary module:
- Which tenure types require community authority consent
- Legal weight and binding nature of chiefdom authority consent
- Whether family land requires all family members' consent or only the family head
- Minimum number of witnesses for customary conveyances
- Customary tenure type classifications under Sierra Leone Land Commission Act

#### 12.3 Family Ownership Data Model

Family land is represented via multiple `OwnershipInterest` records with `ownership_type = FAMILY`:

```python
# Example: 4 family members sharing undivided family land equally
ownership_interests = [
    OwnershipInterest(person_id=member1_id, ownership_type="FAMILY",
        interest_percentage=25.0, tenure_type="FAMILY_LAND"),
    OwnershipInterest(person_id=member2_id, ownership_type="FAMILY",
        interest_percentage=25.0, tenure_type="FAMILY_LAND"),
    OwnershipInterest(person_id=member3_id, ownership_type="FAMILY",
        interest_percentage=25.0, tenure_type="FAMILY_LAND"),
    OwnershipInterest(person_id=member4_id, ownership_type="FAMILY",
        interest_percentage=25.0, tenure_type="FAMILY_LAND"),
]
# Sum = 100.0 ✓ (CP-03 maintained)
```

For truly undivided interests where percentage is legally indeterminate, the system supports a configurable `undivided_share` flag with equal percentage split, pending LEGAL_VALIDATION_REQUIRED confirmation.


---

### 13. Offline Mobile Architecture Design

#### 13.1 SQLCipher Key Management

The WatermelonDB database file is encrypted with SQLCipher using AES-256-CBC. Key derivation and management:

```
1. On first authenticated login:
   - Generate random 256-bit database key (crypto.randomBytes(32))
   - Store database key in Android Keystore / iOS Secure Enclave
     as a symmetric key, protected by user biometric/PIN
   - Open SQLCipher with the stored key

2. On subsequent logins (online):
   - Unlock Android Keystore with biometric/PIN
   - Retrieve database key
   - Open SQLCipher database

3. On offline login (within 24h TTL):
   - Biometric/PIN prompt → unlock Keystore → retrieve key
   - Open SQLCipher database
   - Session bundle decoded from encrypted AsyncStorage
```

The database key is never stored in plaintext in the application bundle, AsyncStorage, or SharedPreferences. It exists only in the Android Keystore / iOS Secure Enclave.

#### 13.2 Photo Compression and Encryption Pipeline

```
1. Surveyor takes photo → React Native Camera → raw JPEG bytes
2. Compress: react-native-image-resizer → max 1920×1440px, JPEG quality 85 → compressed bytes
3. Generate UUID photo ID
4. Compute SHA-256(compressed_bytes) → store hash in WatermelonDB survey_photos record
5. Write encrypted file:
   - Generate 256-bit file encryption key from database key + photo_id (HKDF)
   - AES-256-GCM encrypt compressed_bytes
   - Write to: {DocumentDirectoryPath}/surveys/{survey_id}/photos/{photo_id}.enc
6. Store local_path in survey_photos record
7. On sync: read encrypted file → decrypt → upload to MinIO as survey/{survey_id}/{photo_id}.jpg
8. After confirmed upload: store upload_key (MinIO path) in survey_photos, mark uploaded=true
```

#### 13.3 Offline Map Tiles

Using `react-native-mapbox-gl` offline manager:

```typescript
// Pre-download tiles for survey area
const offlineManager = MapboxGL.offlineManager;
await offlineManager.createPack({
  name: `survey_area_${surveyTaskId}`,
  styleURL: MapboxGL.StyleURL.Outdoors,
  bounds: [
    [minLongitude, minLatitude],
    [maxLongitude, maxLatitude]
  ],
  minZoom: 10,
  maxZoom: 17,
  metadata: { surveyTaskId, downloadedAt: Date.now() }
});
```

Maximum offline tile cache: configurable in `system_config` (default: 1000 tiles per survey area, ~50MB). Surveyor is warned when cache approaches limit. Old survey area tile packs (surveys completed and synced > 30 days ago) are automatically pruned by a background cleanup job.

#### 13.4 Sync Status State Machine

```mermaid
stateDiagram-v2
    [*] --> SYNCED : Initial state after pull
    SYNCED --> PENDING_SYNC : Local change made (offline capture)
    PENDING_SYNC --> SYNCING : Network detected + sync initiated
    SYNCING --> SYNCED : Sync completed successfully
    SYNCING --> SYNC_FAILED : Network error / server rejection
    SYNCING --> CONFLICT : Server returns conflict (geometry overlap)
    SYNC_FAILED --> SYNCING : Retry (exponential backoff)
    CONFLICT --> PENDING_RESOLUTION : Preserve both versions, notify surveyor
    PENDING_RESOLUTION --> SYNCED : Officer resolves conflict, pull applies resolution
```

The sync status indicator is displayed persistently at the top of all Surveyor screens:
- 🟢 **Synced** — all data synchronized
- 🟡 **Pending Sync** (N items) — items waiting to sync
- 🔄 **Syncing...** — sync in progress
- 🔴 **Sync Failed** — tap to retry
- ⚠️ **Conflict** — resolution required


---

### 14. Document Management Design

#### 14.1 Document Upload Pipeline

```mermaid
flowchart LR
    A([Client: multipart POST\n/api/v1/documents]) --> B[FastAPI: receive multipart stream]
    B --> C[Pydantic: validate metadata\nfile_type, entity_type, entity_id]
    C --> D[MIME magic bytes check\nPDF/JPEG/PNG/TIFF]
    D -->|Invalid MIME| E1([Return DOCUMENT_TYPE_NOT_PERMITTED])
    D -->|Valid| F[File size check ≤ 20MB]
    F -->|Too large| E2([Return DOCUMENT_TOO_LARGE])
    F -->|OK| G[ClamAV scan via pyclamd]
    G -->|Infected| E3([Return DOCUMENT_MALWARE_DETECTED\nAlert admin])
    G -->|Clean| H[SHA-256 hash of file bytes]
    H --> I[Determine MinIO key:\n{entity_type}/{entity_id}/{doc_id}_v{n}.{ext}]
    I --> J[PUT to MinIO\nsl-dlrbvp-documents bucket]
    J --> K[INSERT documents record\n{sha256_hash, storage_key, version}]
    K --> L{Critical document type?}
    L -->|Yes| M[enqueue anchor_document_hash\nCelery task]
    L -->|No| N([Return document_id])
    M --> N
```

**Critical document types** (anchored to blockchain):
- `CONVEYANCE_DEED`
- `SURVEY_APPROVAL`
- `COMMUNITY_CONSENT`
- `COURT_ORDER`
- `ISSUED_CERTIFICATE`
- `TITLE_DEED`

#### 14.2 MinIO Bucket Structure and Key Scheme

| Bucket | Key Pattern | Content |
|---|---|---|
| `sl-dlrbvp-documents` | `applications/{app_id}/{doc_id}_v{n}.{ext}` | Application supporting documents |
| `sl-dlrbvp-documents` | `disputes/{dispute_id}/{doc_id}_v{n}.{ext}` | Dispute evidence |
| `sl-dlrbvp-documents` | `transfers/{transfer_id}/{doc_id}_v{n}.{ext}` | Transfer documents |
| `sl-dlrbvp-certificates` | `certificates/{cert_id}/{cert_id}_v{n}.pdf` | Issued certificates |
| `sl-dlrbvp-photos` | `surveys/{survey_id}/{photo_id}.jpg` | Survey photographs |
| `sl-dlrbvp-photos` | `parcels/{parcel_id}/{photo_id}.jpg` | Parcel photographs |
| `sl-dlrbvp-reports` | `reports/{user_id}/{report_name}_{ts}.{ext}` | Generated reports |
| `sl-dlrbvp-identity` | `users/{user_id}/identity/{doc_id}_v{n}.{ext}` | Identity verification docs |

All buckets: server-side encryption (SSE-S3, AES-256). No public bucket policies. All access via pre-signed URLs (5-minute TTL) or server-mediated download.

#### 14.3 Document Version History

When an existing document is replaced:

```python
async def upload_document_version(
    entity_type: str, entity_id: UUID, document_type: str,
    file_bytes: bytes, mime_type: str, uploaded_by: UUID, db
) -> Document:
    # Find latest version for this entity + document_type combination
    latest = await document_repo.get_latest_version(entity_type, entity_id, document_type, db)
    new_version = (latest.version_number + 1) if latest else 1
    
    doc_id = uuid4()
    ext = MIME_TO_EXT[mime_type]
    storage_key = f"{entity_type}/{entity_id}/{doc_id}_v{new_version}.{ext}"
    sha256_hash = hashlib.sha256(file_bytes).hexdigest()
    
    # Store in MinIO
    minio_client.put_object("sl-dlrbvp-documents", storage_key, file_bytes, len(file_bytes))
    
    # Insert new version record (old record untouched — BR-012)
    new_doc = Document(
        id=doc_id, owner_entity_id=entity_id, owner_entity_type=entity_type,
        document_type=document_type, storage_bucket="sl-dlrbvp-documents",
        storage_key=storage_key, sha256_hash=sha256_hash,
        version_number=new_version, uploaded_by=uploaded_by
    )
    await document_repo.create(new_doc, db)
    return new_doc
```

The previous version record is never updated or deleted (BR-012). Both records remain permanently accessible.

#### 14.4 Document Integrity Verification

Integrity check (runs at download time for critical documents, and as a scheduled job):

```python
async def verify_document_integrity(doc_id: UUID, db) -> IntegrityResult:
    doc = await document_repo.get(doc_id, db)
    # Retrieve bytes from MinIO
    file_bytes = minio_client.get_object(doc.storage_bucket, doc.storage_key).read()
    # Recompute hash (CP-16: round-trip hash integrity)
    computed_hash = hashlib.sha256(file_bytes).hexdigest()
    
    if computed_hash != doc.sha256_hash:
        # CP-16 violation detected
        await audit_service.log(
            action_type="DOCUMENT_HASH_MISMATCH",
            resource_type="DOCUMENT",
            resource_id=doc_id,
            severity="CRITICAL",
            details={"stored_hash": doc.sha256_hash, "computed_hash": computed_hash}
        )
        await notify_national_admin("CERT_HASH_MISMATCH", doc_id)
        raise IntegrityException("DOCUMENT_HASH_MISMATCH", doc_id)
    
    return IntegrityResult(valid=True, hash=computed_hash)
```


---

### 15. Blockchain Anchoring Design

#### 15.1 Anchor Event Definitions

All blockchain anchor events are submitted by Celery workers, never inline in the API request path. The `blockchain_events` table queues all pending and completed anchor events:

```sql
CREATE TABLE blockchain_events (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_type          VARCHAR(60) NOT NULL,
    parcel_id_ref       VARCHAR(100),       -- official_parcel_number or UUID
    entity_type         VARCHAR(40),
    entity_id           UUID,
    payload_hash        TEXT NOT NULL,      -- SHA-256 of the off-chain record
    previous_state_hash TEXT,
    officer_ref         UUID,               -- officer UUID (non-PII)
    fabric_tx_id        VARCHAR(200),
    status              VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    -- PENDING | SUBMITTED | CONFIRMED | FAILED
    retry_count         INTEGER NOT NULL DEFAULT 0,
    last_error          TEXT,
    anchored_at         TIMESTAMPTZ,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_blockchain_events_status ON blockchain_events(status);
CREATE INDEX idx_blockchain_events_entity ON blockchain_events(entity_type, entity_id);
```

#### 15.2 Anchor Event to Chaincode Mapping

| Event Type | Chaincode Contract | Function | On-Chain Payload |
|---|---|---|---|
| `PARCEL_REGISTERED` | `LandRegistryContract` | `RegisterParcel` | `{parcelId, parcelHash, officerRef, timestamp}` |
| `PARCEL_BOUNDARY_UPDATED` | `LandRegistryContract` | `UpdateParcelReference` | `{parcelId, newHash, previousHash, officerRef, timestamp}` |
| `OWNERSHIP_REGISTERED` | `OwnershipContract` | `RegisterOwnership` | `{parcelId, ownershipHash, officerRef, timestamp}` |
| `OWNERSHIP_TRANSFERRED` | `OwnershipContract` | `TransferOwnership` | `{parcelId, prevOwnershipHash, newOwnershipHash, officerRef, transferType, timestamp}` |
| `CERTIFICATE_ISSUED` | `CertificateContract` | `IssueCertificate` | `{parcelId, certId, certHash, officerRef, timestamp}` |
| `CERTIFICATE_REVOKED` | `CertificateContract` | `RevokeCertificate` | `{certId, officerRef, timestamp}` |
| `CERTIFICATE_SUPERSEDED` | `CertificateContract` | `SupersedeCertificate` | `{oldCertId, newCertId, newCertHash, officerRef, timestamp}` |
| `ENCUMBRANCE_REGISTERED` | `EncumbranceContract` | `RegisterEncumbrance` | `{parcelId, encumbranceId, encType, holderRef, regHash, timestamp}` |
| `ENCUMBRANCE_DISCHARGED` | `EncumbranceContract` | `DischargeEncumbrance` | `{encumbranceId, dischargeHash, officerRef, timestamp}` |
| `DISPUTE_OPENED` | `DisputeAuditContract` | `RecordDisputeOpened` | `{disputeId, parcelId, disputeType, officerRef, timestamp}` |
| `DISPUTE_STATUS_CHANGED` | `DisputeAuditContract` | `RecordDisputeStatus` | `{disputeId, newStatus, officerRef, timestamp}` |
| `DISPUTE_RESOLVED` | `DisputeAuditContract` | `RecordDisputeResolution` | `{disputeId, parcelId, decisionHash, officerRef, timestamp}` |
| `DOCUMENT_HASH_ANCHORED` | `LandRegistryContract` | `AnchorDocumentHash` | `{parcelRef, docType, docHash, uploaderRef, timestamp}` |

**PII enforcement:** No entry in the payload column of any anchor event may contain citizen names, national IDs, phone numbers, email addresses, or financial amounts. The service layer validates this before calling the Celery task.

#### 15.3 Celery Anchor Task Design

```python
# app/workers/tasks/anchor_event.py

@celery_app.task(
    name="anchor_event",
    bind=True,
    max_retries=5,
    default_retry_delay=60,  # seconds; doubles each retry
)
def anchor_event(
    self,
    event_type: str,
    entity_type: str,
    entity_id: str,
    payload_hash: str,
    parcel_id_ref: str | None = None,
    previous_state_hash: str | None = None,
    officer_ref: str | None = None,
):
    try:
        # Load blockchain event record
        with get_db_sync() as db:
            event = blockchain_event_repo.get_by_entity(entity_type, entity_id, event_type, db)
            if event.status == "CONFIRMED":
                return  # Already anchored — idempotent
            
            # Build Fabric transaction arguments
            chaincode, function_name = CHAINCODE_MAPPING[event_type]
            args = build_chaincode_args(event_type, {
                "parcelId": parcel_id_ref,
                "payloadHash": payload_hash,
                "previousStateHash": previous_state_hash,
                "officerRef": officer_ref,
                "timestamp": datetime.utcnow().isoformat(),
            })
            
            # Submit to Fabric
            fabric_tx_id = fabric_client.submit_transaction(
                channel="land-registry-channel",
                chaincode=chaincode,
                function=function_name,
                args=args,
            )
            
            # Update record
            blockchain_event_repo.update_confirmed(event.id, fabric_tx_id, db)
    
    except Exception as exc:
        retry_number = self.request.retries
        delay = 60 * (2 ** retry_number)  # 60s, 120s, 240s, 480s, 960s
        
        with get_db_sync() as db:
            blockchain_event_repo.update_retry(entity_type, entity_id, event_type,
                error=str(exc), retry_count=retry_number + 1, db=db)
        
        if retry_number >= self.max_retries:
            # Alert National Admin
            celery_app.send_task("send_notification", args=[
                "BLOCKCHAIN_ANCHOR_FAILED",
                {"event_type": event_type, "entity_id": entity_id, "error": str(exc)}
            ])
            return  # Give up — off-chain record is still authoritative
        
        raise self.retry(exc=exc, countdown=delay)
```

#### 15.4 Payload Hash Computation

The `payload_hash` anchored on-chain is the SHA-256 of a deterministic JSON serialization of the non-PII fields of the off-chain record:

```python
def compute_parcel_payload_hash(parcel: Parcel) -> str:
    canonical = {
        "id": str(parcel.id),
        "official_parcel_number": parcel.official_parcel_number,
        "status": parcel.status,
        "tenure_type": parcel.tenure_type,
        "area_sqm": float(parcel.area_sqm),
        "geometry_version": parcel.geometry_version,
        "registered_at": parcel.registered_at.isoformat(),
        "district_id": str(parcel.district_id),
    }
    serialized = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()
```

Similar canonical hash functions exist for `OwnershipInterest`, `Certificate`, `Encumbrance`, and `Dispute` entities. These functions are deterministic — the same entity state always produces the same hash.


---

## Data Models

### Additional Database Indexes (Phase 1 additions)

Supplementing Phase 0 indexes:

```sql
-- Applications
CREATE INDEX idx_applications_public_notice ON land_registration_applications(status, public_notice_expires_at)
    WHERE status = 'PUBLIC_NOTICE';

-- Surveys
CREATE INDEX idx_surveys_pending_submission ON surveys(status, submitted_at)
    WHERE status IN ('ASSIGNED', 'IN_PROGRESS');

-- Ownership Interests
CREATE INDEX idx_ownership_active_sum ON ownership_interests(parcel_id, interest_percentage)
    WHERE end_date IS NULL;

-- Documents
CREATE INDEX idx_documents_entity ON documents(owner_entity_type, owner_entity_id);
CREATE INDEX idx_documents_critical ON documents(document_type)
    WHERE document_type IN ('CONVEYANCE_DEED', 'SURVEY_APPROVAL', 'COMMUNITY_CONSENT',
                            'COURT_ORDER', 'ISSUED_CERTIFICATE', 'TITLE_DEED');

-- Notifications
CREATE INDEX idx_notifications_user_channel ON notifications(user_id, channel, created_at DESC);

-- Blockchain Events
CREATE INDEX idx_blockchain_pending ON blockchain_events(status, created_at)
    WHERE status IN ('PENDING', 'FAILED');

-- Audit Log (partitioned table)
CREATE INDEX idx_audit_user_action ON audit_log(user_id, action_type, created_at DESC);
CREATE INDEX idx_audit_resource ON audit_log(resource_type, resource_id, created_at DESC);
CREATE INDEX idx_audit_district ON audit_log(district_id, created_at DESC);

-- Customary consents
CREATE INDEX idx_customary_consents_pending ON customary_consents(application_id)
    WHERE consent_decision IS NULL OR consent_decision = 'CONDITIONAL';
```

### Celery Task Definitions

| Task Name | Queue | Retry Policy | Triggered By |
|---|---|---|---|
| `anchor_event` | `blockchain` | Max 5, exponential backoff (60s, 120s, 240s, 480s, 960s) | Domain service on critical state transitions |
| `anchor_document_hash` | `blockchain` | Max 5, exponential backoff | Document upload (critical document types) |
| `generate_certificate` | `certificates` | Max 3, 60s backoff | Application APPROVED event |
| `send_notification` | `notifications` | Max 3, 30s backoff | All domain events producing notifications |
| `generate_report` | `reports` | Max 1, no retry | Report request from admin |
| `check_suspicious_activity` | `monitoring` | Beat schedule: every 5 min | Celery beat scheduler |
| `expire_public_notice` | `workflows` | Max 3, 60s backoff | Celery beat: scans PUBLIC_NOTICE applications |
| `verify_document_integrity` | `integrity` | Max 1, no retry | Scheduled beat: configurable window |
| `cleanup_expired_tile_packs` | `mobile` | Max 1, no retry | Daily beat schedule |
| `retry_failed_blockchain_events` | `blockchain` | Max 1 (inner retry) | Hourly beat schedule |

**Celery queues** are backed by Redis. Workers are assigned to queues:
- `blockchain_worker`: processes `blockchain` queue — dedicated for Fabric transactions
- `cert_worker`: processes `certificates` queue
- `general_worker`: processes `notifications`, `reports`, `workflows`, `monitoring`, `integrity`, `mobile`


---

### 16. Complete API Endpoint Catalogue

All endpoints follow the standard envelope format. Authenticated endpoints require `Authorization: Bearer {access_token}`. `correlationId` is always present in responses.

#### Auth (`/api/v1/auth`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| POST | `/api/v1/auth/token` | No | — | Exchange Keycloak code for tokens (proxy endpoint) |
| POST | `/api/v1/auth/refresh` | No | — | Refresh access token |
| POST | `/api/v1/auth/logout` | Bearer | Any | Revoke session + refresh token |
| POST | `/api/v1/auth/register` | No | — | Register new citizen account |
| POST | `/api/v1/auth/verify-email` | No | — | Verify email address with token |
| POST | `/api/v1/auth/forgot-password` | No | — | Request password reset email |
| POST | `/api/v1/auth/reset-password` | No | — | Complete password reset |
| POST | `/api/v1/auth/register-device` | Bearer | Any | Register push token + device ID |

#### Applications (`/api/v1/applications`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| POST | `/api/v1/applications` | Bearer | CITIZEN | Create application (DRAFT) |
| GET | `/api/v1/applications` | Bearer | CITIZEN, OFFICER, DISTRICT_ADMIN, NATIONAL_ADMIN | List applications (scoped by role) |
| GET | `/api/v1/applications/{id}` | Bearer | Owner, OFFICER, DISTRICT_ADMIN, NATIONAL_ADMIN | Get application detail |
| PATCH | `/api/v1/applications/{id}/draft` | Bearer | CITIZEN (owner) | Auto-save draft fields |
| POST | `/api/v1/applications/{id}/submit` | Bearer | CITIZEN (owner) | Submit application |
| POST | `/api/v1/applications/{id}/cancel` | Bearer | CITIZEN (owner) | Cancel DRAFT application |
| POST | `/api/v1/applications/{id}/accept` | Bearer | OFFICER, DISTRICT_ADMIN | Accept for review (→UNDER_REVIEW) |
| POST | `/api/v1/applications/{id}/assign` | Bearer | DISTRICT_ADMIN | Assign to officer |
| POST | `/api/v1/applications/{id}/require-survey` | Bearer | OFFICER, DISTRICT_ADMIN | Transition →SURVEY_REQUIRED |
| POST | `/api/v1/applications/{id}/skip-to-docs` | Bearer | OFFICER | Transition →DOCUMENT_VERIFICATION |
| POST | `/api/v1/applications/{id}/approve-survey` | Bearer | OFFICER | Approve survey →DOCUMENT_VERIFICATION |
| POST | `/api/v1/applications/{id}/reject-survey` | Bearer | OFFICER | Reject survey →UNDER_REVIEW |
| POST | `/api/v1/applications/{id}/publish-notice` | Bearer | OFFICER | Publish public notice →PUBLIC_NOTICE |
| POST | `/api/v1/applications/{id}/skip-notice` | Bearer | OFFICER | Skip notice →AWAITING_APPROVAL |
| POST | `/api/v1/applications/{id}/dismiss-objection` | Bearer | OFFICER | Dismiss objection →AWAITING_APPROVAL |
| POST | `/api/v1/applications/{id}/approve` | Bearer | OFFICER, DISTRICT_ADMIN | Approve →APPROVED |
| POST | `/api/v1/applications/{id}/reject` | Bearer | OFFICER, DISTRICT_ADMIN | Reject application |
| POST | `/api/v1/applications/{id}/suspend` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Suspend application |
| POST | `/api/v1/applications/{id}/lift-suspension` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Lift suspension |
| POST | `/api/v1/applications/{id}/request-info` | Bearer | OFFICER | Request additional information |
| POST | `/api/v1/applications/{id}/info-response` | Bearer | CITIZEN (owner) | Respond to info request |
| GET | `/api/v1/applications/{id}/history` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | Get state history |
| GET | `/api/v1/applications/{id}/documents` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | List attached documents |

#### Parcels (`/api/v1/parcels`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/parcels` | Bearer | Any auth | Search parcels (paginated) |
| GET | `/api/v1/parcels/{id}` | Bearer | Any auth | Get parcel detail |
| GET | `/api/v1/parcels/{id}/history` | Bearer | OFFICER, DISTRICT_ADMIN | Get boundary version history |
| GET | `/api/v1/parcels/{id}/ownership` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | Get ownership history |
| GET | `/api/v1/parcels/{id}/certificates` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | List certificates |
| GET | `/api/v1/parcels/{id}/encumbrances` | Bearer | Owner, OFFICER, DISTRICT_ADMIN, FINANCIAL_INST | List encumbrances |
| GET | `/api/v1/parcels/{id}/disputes` | Bearer | OFFICER, DISTRICT_ADMIN | List disputes |
| PATCH | `/api/v1/parcels/{id}/boundary` | Bearer | OFFICER, DISTRICT_ADMIN | Correct boundary (creates version) |

#### Maps (`/api/v1/maps`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/maps/parcels` | No | Public | GeoJSON parcels by bbox |
| GET | `/api/v1/maps/districts` | No | Public | GeoJSON district boundaries |
| GET | `/api/v1/maps/chiefdoms` | No | Public | GeoJSON chiefdom boundaries |
| GET | `/api/v1/maps/applications` | Bearer | OFFICER, DISTRICT_ADMIN | Application boundaries (officers only) |

#### Surveys (`/api/v1/surveys`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/surveys` | Bearer | SURVEYOR, OFFICER, DISTRICT_ADMIN | List surveys (scoped) |
| GET | `/api/v1/surveys/{id}` | Bearer | Assigned SURVEYOR, OFFICER | Survey detail |
| POST | `/api/v1/surveys/sync/push` | Bearer | SURVEYOR | WatermelonDB sync push |
| GET | `/api/v1/surveys/sync/pull` | Bearer | SURVEYOR | WatermelonDB sync pull |

#### Ownership (`/api/v1/ownership`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/ownership/parcel/{parcel_id}` | Bearer | OFFICER, DISTRICT_ADMIN, Owner | Ownership history for parcel |
| POST | `/api/v1/ownership/parcel/{parcel_id}` | Bearer | OFFICER | Register ownership (post-approval) |

#### Transfers (`/api/v1/transfers`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| POST | `/api/v1/transfers` | Bearer | CITIZEN (owner) | Initiate transfer |
| GET | `/api/v1/transfers/{id}` | Bearer | Parties, OFFICER, DISTRICT_ADMIN | Transfer detail |
| POST | `/api/v1/transfers/{id}/submit` | Bearer | CITIZEN (owner) | Submit transfer (buyer info complete) |
| POST | `/api/v1/transfers/{id}/record-consent` | Bearer | OFFICER, COMMUNITY_AUTH | Record co-owner / community consent |
| POST | `/api/v1/transfers/{id}/recommend` | Bearer | OFFICER | Officer recommends approval |
| POST | `/api/v1/transfers/{id}/approve` | Bearer | DISTRICT_ADMIN | Final approval |
| POST | `/api/v1/transfers/{id}/reject` | Bearer | OFFICER, DISTRICT_ADMIN | Reject transfer |

#### Certificates (`/api/v1/certificates`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/certificates/{id}` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | Certificate detail |
| GET | `/api/v1/certificates/{id}/download` | Bearer | Owner, OFFICER | Pre-signed download URL |
| POST | `/api/v1/certificates/{id}/revoke` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Revoke certificate |

#### Verifications (`/api/v1/verifications`) — No auth required

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/verifications/certificate/{token}` | No | Public | Verify certificate by token or number |
| GET | `/api/v1/verifications/parcel/{official_parcel_number}` | No | Public | Parcel status check |

#### Encumbrances (`/api/v1/encumbrances`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| POST | `/api/v1/encumbrances` | Bearer | OFFICER, FINANCIAL_INST | Register encumbrance |
| GET | `/api/v1/encumbrances/{id}` | Bearer | OFFICER, DISTRICT_ADMIN, Owner, FINANCIAL_INST | Encumbrance detail |
| POST | `/api/v1/encumbrances/{id}/discharge` | Bearer | OFFICER, FINANCIAL_INST | Discharge encumbrance |
| GET | `/api/v1/encumbrances/parcel/{parcel_id}` | Bearer | OFFICER, DISTRICT_ADMIN, Owner, FINANCIAL_INST | Active encumbrances for parcel |

#### Disputes (`/api/v1/disputes`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| POST | `/api/v1/disputes` | Bearer | CITIZEN, COMMUNITY_AUTH, OFFICER | Submit dispute |
| GET | `/api/v1/disputes/{id}` | Bearer | Parties, OFFICER, DISTRICT_ADMIN | Dispute detail |
| POST | `/api/v1/disputes/{id}/transition` | Bearer | OFFICER, DISTRICT_ADMIN, NATIONAL_ADMIN | Change dispute state |
| POST | `/api/v1/disputes/{id}/resolve` | Bearer | DISTRICT_ADMIN | Record resolution |
| POST | `/api/v1/disputes/{id}/appeal` | Bearer | CITIZEN, COMMUNITY_AUTH | Lodge appeal |
| POST | `/api/v1/disputes/{id}/close` | Bearer | NATIONAL_ADMIN, DISTRICT_ADMIN | Close dispute |
| POST | `/api/v1/disputes/{id}/evidence` | Bearer | Parties, OFFICER | Upload evidence |
| GET | `/api/v1/disputes/{id}/evidence` | Bearer | Parties, OFFICER, DISTRICT_ADMIN | List evidence |

#### Documents (`/api/v1/documents`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| POST | `/api/v1/documents` | Bearer | Any auth | Upload document |
| GET | `/api/v1/documents/{id}` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | Document metadata |
| GET | `/api/v1/documents/{id}/download` | Bearer | Owner, OFFICER, DISTRICT_ADMIN | Pre-signed download URL |
| GET | `/api/v1/documents/{id}/verify-integrity` | Bearer | OFFICER, NATIONAL_ADMIN | Integrity check |
| GET | `/api/v1/documents/entity/{entity_type}/{entity_id}` | Bearer | Owner, OFFICER | All documents for entity |

#### Notifications (`/api/v1/notifications`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/notifications` | Bearer | Any auth | List in-app notifications |
| POST | `/api/v1/notifications/{id}/read` | Bearer | Owner | Mark as read |
| DELETE | `/api/v1/notifications/{id}` | Bearer | Owner | Delete in-app notification |
| GET | `/api/v1/notifications/preferences` | Bearer | Any auth | Get notification preferences |
| PUT | `/api/v1/notifications/preferences` | Bearer | Any auth | Update notification preferences |

#### Admin (`/api/v1/admin`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/admin/users` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | List users |
| POST | `/api/v1/admin/users` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Create user |
| GET | `/api/v1/admin/users/{id}` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | User detail |
| PATCH | `/api/v1/admin/users/{id}` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Update user |
| POST | `/api/v1/admin/users/{id}/deactivate` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Deactivate user |
| POST | `/api/v1/admin/users/{id}/revoke-device/{device_id}` | Bearer | NATIONAL_ADMIN | Revoke device session |
| GET | `/api/v1/admin/audit-log` | Bearer | OFFICER+, DISTRICT_ADMIN, NATIONAL_ADMIN | Query audit log |
| POST | `/api/v1/admin/audit-log/export` | Bearer | NATIONAL_ADMIN (AUDIT_MANAGER) | Export audit log |
| GET | `/api/v1/admin/suspicious-activity` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | List suspicious activity alerts |
| POST | `/api/v1/admin/suspicious-activity/{id}/review` | Bearer | DISTRICT_ADMIN, NATIONAL_ADMIN | Mark alert reviewed |
| GET | `/api/v1/admin/blockchain/events` | Bearer | NATIONAL_ADMIN | List blockchain events |
| POST | `/api/v1/admin/blockchain/events/{id}/retry` | Bearer | NATIONAL_ADMIN | Retry failed anchor event |
| GET | `/api/v1/admin/reports` | Bearer | OFFICER, DISTRICT_ADMIN, NATIONAL_ADMIN | List available reports |
| POST | `/api/v1/admin/reports/generate` | Bearer | OFFICER, DISTRICT_ADMIN, NATIONAL_ADMIN | Generate report |
| GET | `/api/v1/admin/config` | Bearer | NATIONAL_ADMIN | Get system configuration |
| PATCH | `/api/v1/admin/config` | Bearer | NATIONAL_ADMIN | Update system configuration |
| POST | `/api/v1/admin/auth-events` | No (internal) | — | Keycloak webhook: auth events |

#### Health (`/api/v1/health`)

| Method | Path | Auth | Roles | Description |
|---|---|---|---|---|
| GET | `/api/v1/health` | No | — | System health check |
| GET | `/api/v1/health/ready` | No | — | Kubernetes readiness probe |
| GET | `/api/v1/health/live` | No | — | Kubernetes liveness probe |
| GET | `/metrics` | No (internal network) | — | Prometheus metrics |

#### Standard Error Codes

| Code | HTTP Status | Description |
|---|---|---|
| `AUTH_TOKEN_EXPIRED` | 401 | Access token has expired |
| `AUTH_TOKEN_INVALID` | 401 | Token signature or format invalid |
| `AUTH_INSUFFICIENT_ROLE` | 403 | User lacks required role for action |
| `AUTH_MFA_REQUIRED` | 403 | MFA required but not authenticated |
| `AUTH_DEVICE_REVOKED` | 401 | Device session has been revoked |
| `AUTH_ACCOUNT_LOCKED` | 403 | Account temporarily locked after failed attempts |
| `PARCEL_NOT_FOUND` | 404 | Parcel record not found |
| `PARCEL_OVERLAP` | 409 | Proposed boundary overlaps existing parcel(s) |
| `PARCEL_INVALID_GEOMETRY` | 422 | Geometry fails validity checks |
| `APPLICATION_NOT_FOUND` | 404 | Application record not found |
| `APPLICATION_INVALID_TRANSITION` | 409 | State machine transition not permitted from current state |
| `APPLICATION_INCOMPLETE` | 422 | Required fields missing for submission |
| `SURVEY_NOT_FOUND` | 404 | Survey record not found |
| `SURVEY_SIGNATURE_INVALID` | 422 | Survey digital signature verification failed |
| `SURVEY_CONFLICT` | 409 | Geometry conflict with server-side record |
| `OWNERSHIP_INTEREST_SUM_VIOLATION` | 422 | Interests do not sum to 100.0% |
| `OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE` | 409 | Active blocking encumbrance prevents transfer |
| `OWNERSHIP_TRANSFER_BLOCKED_DISPUTE` | 409 | Active blocking dispute prevents transfer |
| `CERTIFICATE_NOT_FOUND` | 404 | Certificate record not found |
| `CERTIFICATE_REVOKED` | 410 | Certificate has been revoked |
| `CERTIFICATE_ALREADY_TERMINAL` | 409 | Certificate is already REVOKED or SUPERSEDED |
| `CERTIFICATE_HASH_MISMATCH` | 500 | Certificate PDF hash does not match stored value |
| `ENCUMBRANCE_NOT_FOUND` | 404 | Encumbrance record not found |
| `ENCUMBRANCE_ALREADY_DISCHARGED` | 409 | Encumbrance has already been discharged |
| `DISPUTE_NOT_FOUND` | 404 | Dispute record not found |
| `DISPUTE_INVALID_TRANSITION` | 409 | Invalid dispute state transition |
| `DOCUMENT_NOT_FOUND` | 404 | Document record not found |
| `DOCUMENT_TYPE_NOT_PERMITTED` | 422 | File MIME type not allowed |
| `DOCUMENT_TOO_LARGE` | 413 | File exceeds maximum size limit |
| `DOCUMENT_MALWARE_DETECTED` | 422 | Malware detected in uploaded file |
| `DOCUMENT_HASH_MISMATCH` | 500 | Document hash does not match stored value |
| `BLOCKCHAIN_ANCHOR_FAILED` | 503 | Blockchain anchor could not be submitted |
| `GIS_SELF_INTERSECTION` | 422 | Polygon has self-intersections |
| `GIS_INSUFFICIENT_POINTS` | 422 | Polygon has fewer than 4 points |
| `GIS_MINIMUM_AREA_VIOLATION` | 422 | Polygon area is below minimum threshold |
| `GIS_OUTSIDE_BOUNDS` | 422 | Geometry falls outside Sierra Leone administrative boundary |
| `VALIDATION_REQUIRED_FIELD` | 422 | Required field is missing |
| `VALIDATION_INVALID_FORMAT` | 422 | Field value does not match expected format |
| `RATE_LIMIT_EXCEEDED` | 429 | Too many requests; rate limit hit |
| `CONFLICT` | 409 | Optimistic lock conflict (concurrent edit) |
| `SERVER_DATABASE_UNAVAILABLE` | 503 | Database connectivity failure |
| `SERVER_UNEXPECTED_ERROR` | 500 | Unhandled internal server error |


---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property Reflection

Before listing properties, the following redundancies and consolidations from the Phase 1 SRS CP-01 through CP-20 were identified:

- **CP-02 (Certificate Hash Integrity) and CP-16 (Document Hash Round-Trip)** share the same underlying hash integrity pattern. They are kept distinct because they target different components: CP-02 targets the Certificate_Service + blockchain anchor triple-consistency, while CP-16 targets the Document_Store MinIO retrieval round-trip. Both are retained.
- **CP-07 (Revocation Idempotence) and CP-18 (Certificate Status Monotonicity)** overlap but are complementary: CP-07 tests idempotence of repeated verification calls; CP-18 tests that the status transition itself is irreversible across all operations. Both are retained as they test different aspects of the certificate lifecycle.
- **CP-11 (Audit Log Append-Only) and BR-014** are the same constraint. CP-11 is the testable property form of BR-014. Retained.
- **CP-13 (Encumbrance Check Before Transfer) and CP-14 (Dispute Block Enforcement)** are both pre-condition invariants for transfer approval. They test different blocking conditions and are retained separately.
- All 20 properties represent distinct validation concerns. No further consolidation is warranted.

---

### Property 1: Blockchain Anchor Round-Trip Integrity

*For any* valid parcel identifier and registration event payload hash submitted to the Blockchain_Service via `LandRegistryContract.RegisterParcel`, calling `LandRegistryContract.GetParcelHistory` for that parcel identifier SHALL return a record containing the identical parcel identifier and event payload hash that was submitted.

**Validates: REQ-1.17.1, REQ-1.04.3 (CP-01)**

---

### Property 2: Certificate Hash Three-Way Consistency

*For any* certificate generated by the Certificate_Service, computing SHA-256 over the retrieved PDF bytes from MinIO SHALL produce a value equal to both: (a) the `sha256_hash` column in the `certificates` table, and (b) the `payload_hash` recorded in the `blockchain_events` table for the corresponding `CERTIFICATE_ISSUED` event.

**Validates: REQ-1.07.1, REQ-1.07.3 (CP-02)**

---

### Property 3: Ownership Interest Sum Invariant

*For any* parcel with at least one active ownership interest record, the sum of `interest_percentage` across all ownership interest records where `end_date IS NULL` for that parcel SHALL equal exactly 100.0, immediately following the completion of any ownership registration, transfer, or correction operation.

**Validates: REQ-1.05.1, REQ-1.05.2, REQ-1.06.3 (CP-03)**

---

### Property 4: Application State Machine Determinism and Confluence

*For any* land registration application in state S, applying the same authorized transition T (by the same authorized role) SHALL always produce the same result state S', regardless of the order in which authorized transitions on other, independent applications are executed concurrently.

**Validates: REQ-1.02.11, BR-009 (CP-04)**

---

### Property 5: Spatial Overlap Symmetry

*For any* two registered parcels A and B, if the GIS_Engine overlap detection query reports that parcel A overlaps parcel B with overlap area greater than the minimum threshold, then the same query executed from parcel B's perspective SHALL also report an overlap with parcel A with overlap area greater than the minimum threshold.

**Validates: REQ-1.04.2 (CP-05)**

---

### Property 6: GeoJSON Parse–Serialize Round-Trip

*For any* valid parcel boundary polygon submitted as GeoJSON in EPSG:4326, parsing via `ST_GeomFromGeoJSON()`, serializing via `ST_AsGeoJSON()`, and parsing the result again SHALL produce a geometry that is spatially equal to the original (evaluated by `ST_Equals()`) within floating-point coordinate precision.

**Validates: REQ-1.04.1, REQ-1.03.3 (CP-06)**

---

### Property 7: Certificate Revocation Idempotence

*For any* certificate that has been set to REVOKED status, calling the certificate verification endpoint any number of times (N ≥ 1) SHALL consistently return REVOKED status for every call, regardless of frequency, timing, or the order of verification calls.

**Validates: REQ-1.07.4 (CP-07)**

---

### Property 8: RBAC Permission Consistency

*For any* user assigned role R, a permission check for any action A that is explicitly authorized for role R in `TRANSITION_AUTHORIZED_ROLES` SHALL return AUTHORIZED, regardless of the sequence in which that user's role assignment was made, the number of other roles simultaneously held by that user, or concurrent role changes for other users.

**Validates: REQ-1.01.6, NFR-4.7 (CP-08)**

---

### Property 9: Parcel Area Storage Consistency

*For any* parcel polygon stored in the database with SRID = 32629, re-executing `ST_Area(boundary_geom)` against the stored geometry SHALL return a value within 0.01 square metres of the value stored in the `area_sqm` column at the time of registration or boundary update.

**Validates: REQ-1.04.1, REQ-1.03.3 (CP-09)**

---

### Property 10: Transfer Execution Atomicity

*For any* ownership transfer execution that raises an exception at any step between closing the previous ownership record and anchoring the new certificate hash (inclusive), the database state of parcel ownership records, certificate statuses, and transfer status SHALL be identical to the state immediately before the transfer execution began — no partial transfer state shall persist.

**Validates: REQ-1.06.3 (CP-10)**

---

### Property 11: Audit Log Append-Only Invariant

*For any* audit log record inserted into the `audit_log` table, executing `UPDATE` or `DELETE` against that record using the application database role `sl_dlr_app` SHALL raise a database exception, and the record SHALL remain unchanged in the database after the attempted mutation.

**Validates: BR-014, NFR-8.2 (CP-11)**

---

### Property 12: Parcel Official Number Immutability After Registration

*For any* parcel whose status has been set to REGISTERED and which has been assigned an Official_Parcel_Number, applying any available parcel update operation (boundary correction, status change, administrative update) through any application API endpoint SHALL leave the `official_parcel_number` column value unchanged.

**Validates: BR-010, REQ-1.04.3 (CP-12)**

---

### Property 13: Encumbrance Re-Check at Transfer Approval

*For any* ownership transfer that reaches the District_Admin approval step, if a blocking encumbrance was registered on the parcel at any time after the transfer was initiated (even if no blocking encumbrance existed at initiation), the approval attempt SHALL be rejected with `OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE`, preventing the transfer from reaching APPROVED state.

**Validates: REQ-1.06.4, BR-003 (CP-13)**

---

### Property 14: Dispute Transfer Block Enforcement

*For any* parcel with at least one active transfer-blocking dispute (status NOT IN `RESOLVED`, `CLOSED`), no ownership transfer approval attempt for that parcel SHALL succeed — the Workflow_Engine SHALL reject the approval with `OWNERSHIP_TRANSFER_BLOCKED_DISPUTE` regardless of how many approval attempts are made or in what order other operations on unrelated parcels are performed.

**Validates: REQ-1.06.4, BR-002 (CP-14)**

---

### Property 15: Survey Sync Idempotence

*For any* survey record submitted to `POST /api/v1/surveys/sync/push` with a given `local_survey_id`, submitting the identical record a second time (same `local_survey_id`, same content) SHALL produce a 200 response without creating a duplicate survey record in the `surveys` table — the database SHALL contain exactly one survey record with that `local_survey_id` after any number of identical submissions.

**Validates: REQ-1.03.6, REQ-1.15.4 (CP-15)**

---

### Property 16: Document Storage Hash Round-Trip

*For any* binary payload uploaded to the Document_Store, retrieving the object bytes from MinIO using the `storage_key` recorded in the `documents` table and computing SHA-256 over those bytes SHALL produce a value equal to the `sha256_hash` column stored at upload time.

**Validates: REQ-1.16.1, BR-023 (CP-16)**

---

### Property 17: Ownership History Chain Completeness

*For any* parcel that has undergone one or more ownership transfers, the ordered sequence of all `ownership_interests` records for that parcel (sorted by `effective_date`) SHALL form a complete, gap-free chain of title: for every consecutive pair of records (closed record R_n and active or next record R_{n+1}), R_n.end_date SHALL equal R_{n+1}.effective_date, and no date interval in the ownership period from initial registration to present SHALL be uncovered by at least one ownership interest record.

**Validates: REQ-1.05.3, BR-011, BR-020 (CP-17)**

---

### Property 18: Certificate Status Monotonicity

*For any* certificate whose status has been set to REVOKED or SUPERSEDED, applying any available certificate operation (re-issue attempt, verification call, admin update, download attempt, blockchain re-anchor) SHALL leave the certificate status as REVOKED or SUPERSEDED — the status SHALL never transition from a terminal state back to ACTIVE or any less-terminal state.

**Validates: REQ-1.07.4 (CP-18)**

---

### Property 19: Survey Digital Signature Correctness

*For any* survey record and its Ed25519 digital signature computed over the survey content hash: (a) verifying the original unmodified signature against the original survey hash SHALL always return a successful verification result; and (b) modifying any field in the survey record (even a single character in any field), recomputing the survey content hash, and verifying the original signature against the new hash SHALL always return a failed verification result with error `SURVEY_SIGNATURE_INVALID`.

**Validates: REQ-1.03.5, BR-015 (CP-19)**

---

### Property 20: Parcel Geometry Validity Enforcement

*For any* polygon geometry submitted to the parcel creation or boundary update API: the geometry SHALL be accepted if and only if it simultaneously satisfies `ST_IsValid(geom) = true`, `ST_NPoints(geom) >= 4`, `ST_Area(ST_Transform(geom, 32629)) >= 1.0`, and `ST_SRID(geom) = 32629`; any geometry failing any of these conditions SHALL be rejected with a specific error code identifying the failing constraint.

**Validates: REQ-1.04.1, REQ-1.03.3 (CP-20)**


---

## Error Handling

### Error Handling Architecture

All unhandled exceptions are caught by FastAPI exception handlers registered in `app/main.py`. No stack traces ever reach the API response in production (BR-030).

```python
# app/core/exception_handlers.py

@app.exception_handler(DomainException)
async def domain_exception_handler(request: Request, exc: DomainException):
    # Log full context to Loki + Sentry
    logger.error("domain_exception", code=exc.code, details=exc.details,
                 correlation_id=request.state.correlation_id)
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
                "correlationId": request.state.correlation_id
            }
        }
    )

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    # Full exception captured in Sentry with stack trace
    sentry_sdk.capture_exception(exc)
    logger.error("unhandled_exception", exc=str(exc),
                 correlation_id=request.state.correlation_id)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": {
                "code": "SERVER_UNEXPECTED_ERROR",
                "message": "An unexpected error occurred. Please try again or contact support.",
                "correlationId": request.state.correlation_id
            }
        }
    )
```

### Domain Exception Design

```python
# app/core/exceptions.py

class DomainException(Exception):
    def __init__(self, code: str, message: str,
                 details: dict | None = None, http_status: int = 422):
        self.code = code
        self.message = message
        self.details = details or {}
        self.http_status = http_status
        super().__init__(message)

# Domain-specific subclasses for clear categorization:
class AuthException(DomainException):
    def __init__(self, code: str, message: str, http_status: int = 401): ...

class GISException(DomainException):
    def __init__(self, code: str, message: str, conflicting_parcels: list = None): ...
    # conflicting_parcels: [{id, official_parcel_number, overlap_area_sqm}]

class WorkflowException(DomainException):
    def __init__(self, code: str, message: str,
                 current_state: str, attempted_transition: str): ...

class IntegrityException(DomainException):
    def __init__(self, code: str, resource_id: UUID): ...
```

### Correlation ID Propagation

Every request receives a correlation ID:

1. **Nginx ingress**: Generates `X-Correlation-ID` UUID if not present in the incoming request
2. **FastAPI middleware**: Extracts `X-Correlation-ID`, stores in `request.state.correlation_id`
3. **All log entries**: Include `correlation_id` field in structured JSON logs
4. **All API responses**: Include `correlationId` in response envelope
5. **Celery tasks**: Receive `correlation_id` as a task header, propagate to task logs
6. **Sentry**: `correlation_id` set as Sentry tag on every captured exception

### Graceful Degradation

The Phase 0 graceful degradation table applies. Additional Phase 1 degradation behaviors:

| Failure | Degraded Behavior |
|---|---|
| ClamAV unavailable | Document uploads temporarily blocked; Audit_Log records ClamAV unavailable; National_Admin alerted |
| WeasyPrint certificate generation failure | Certificate generation retried via Celery (max 3 attempts); application remains APPROVED; owner notified of delay |
| SendGrid SMTP failure | Email notifications fail silently (retry); in-app notifications always succeed regardless of email failures |
| FCM unavailable | Push notifications fail silently; in-app notifications always succeed |
| Keycloak JWKS cache expired + Keycloak down | API returns 503 on authenticated endpoints for up to 5 minutes; public verification endpoints continue serving with last-good key cache |


---

## Testing Strategy

### Dual Testing Approach

The SL-DLRBVP uses property-based tests and conventional tests together. Property tests validate universal invariants; conventional tests validate specific behaviors, workflows, and edge cases.

**PBT applicability assessment for Phase 1:**

Phase 1 is heavily suitable for PBT. The core domain logic — GIS geometry operations, ownership sum invariants, state machine transitions, digital signatures, hash round-trips, blockchain anchoring, sync idempotence — all involve pure functions or clearly bounded inputs where "for all inputs X, property P(X)" statements can be meaningfully written and mechanically checked. The one exception is IaC/deployment configuration, which is handled by snapshot tests only.

**Property-based testing libraries:**

| Component | Language | PBT Library |
|---|---|---|
| FastAPI backend | Python | `hypothesis` 6.x with `hypothesis-jsonschema` and custom strategies |
| React / Next.js frontend | TypeScript | `fast-check` 3.x |
| React Native mobile | TypeScript | `fast-check` 3.x |
| Chaincode (Go) | Go | `gopter` 0.2.x |

Each property test runs a minimum of 100 iterations. Tests are tagged with the format:
```
# Feature: sl-dlrbvp-phase1, Property N: {property title}
```

### Property Test Implementations

**Property 3 (Ownership Interest Sum Invariant) — `hypothesis`:**

```python
# Feature: sl-dlrbvp-phase1, Property 3: Ownership Interest Sum Invariant
from hypothesis import given, settings
from hypothesis import strategies as st

@st.composite
def valid_ownership_splits(draw):
    """Generate a list of percentages summing to exactly 100.0."""
    n_owners = draw(st.integers(min_value=1, max_value=6))
    if n_owners == 1:
        return [100.0]
    # Generate n-1 random split points in (0, 100)
    splits = sorted(draw(st.lists(
        st.floats(min_value=0.1, max_value=99.9, allow_nan=False),
        min_size=n_owners-1, max_size=n_owners-1
    )))
    # Convert to percentages summing to 100
    percentages = [splits[0]] + [splits[i]-splits[i-1] for i in range(1, len(splits))] + [100.0-splits[-1]]
    return [round(p, 3) for p in percentages]

@given(splits=valid_ownership_splits())
@settings(max_examples=200)
async def test_ownership_sum_invariant(splits, db_session, parcel_factory):
    # Feature: sl-dlrbvp-phase1, Property 3: Ownership Interest Sum Invariant
    parcel = await parcel_factory.create(db_session)
    persons = [await person_factory.create(db_session) for _ in splits]
    interests = [
        OwnershipInterest(parcel_id=parcel.id, person_id=p.id,
                         ownership_type="JOINT", interest_percentage=pct,
                         effective_date=date.today())
        for p, pct in zip(persons, splits)
    ]
    await ownership_service.register_batch(interests, db_session)
    active = await ownership_repo.get_active(parcel.id, db_session)
    total = sum(i.interest_percentage for i in active)
    assert abs(total - 100.0) < 0.001
```

**Property 6 (GeoJSON Round-Trip) — `hypothesis` + PostGIS:**

```python
# Feature: sl-dlrbvp-phase1, Property 6: GeoJSON Parse-Serialize Round-Trip
from shapely.geometry import Polygon
import json

@st.composite
def valid_sierra_leone_polygon(draw):
    """Generate a valid convex polygon within Sierra Leone's approximate bounds."""
    # Sierra Leone approx bounds: lon -13.3 to -10.3, lat 6.9 to 10.0
    center_lon = draw(st.floats(min_value=-13.0, max_value=-10.5))
    center_lat = draw(st.floats(min_value=7.2, max_value=9.8))
    n_vertices = draw(st.integers(min_value=3, max_value=12))
    # Generate polygon using Shapely buffer on a point
    radius = draw(st.floats(min_value=0.001, max_value=0.05))
    point = shapely.geometry.Point(center_lon, center_lat)
    poly = point.buffer(radius, resolution=n_vertices)
    coords = list(poly.exterior.coords)
    return {"type": "Polygon", "coordinates": [[[c[0], c[1]] for c in coords]]}

@given(geojson=valid_sierra_leone_polygon())
@settings(max_examples=200)
async def test_geojson_round_trip(geojson, db_session):
    # Feature: sl-dlrbvp-phase1, Property 6: GeoJSON Parse-Serialize Round-Trip
    geojson_str = json.dumps(geojson)
    # Parse → serialize → parse via PostGIS
    result = await db_session.fetchval("""
        SELECT ST_AsGeoJSON(
            ST_GeomFromGeoJSON(
                ST_AsGeoJSON(
                    ST_GeomFromGeoJSON($1::json)
                )
            )
        ) = ST_AsGeoJSON(ST_GeomFromGeoJSON($1::json))
    """, geojson_str)
    assert result is True
```

**Property 15 (Sync Idempotence) — `hypothesis` + FastAPI test client:**

```python
# Feature: sl-dlrbvp-phase1, Property 15: Survey Sync Idempotence
@given(
    survey_data=st.fixed_dictionaries({
        "local_survey_id": st.uuids().map(str),
        "task_id": st.uuids().map(str),
        "field_date": st.dates(min_value=date(2024, 1, 1)).map(str),
        "polygon_geojson": valid_sierra_leone_polygon(),
        "survey_notes": st.text(max_size=200),
    })
)
@settings(max_examples=100)
async def test_sync_idempotence(survey_data, test_client, authenticated_surveyor):
    # Feature: sl-dlrbvp-phase1, Property 15: Survey Sync Idempotence
    push_payload = {"changes": {"survey_drafts": {"created": [survey_data], "updated": []}}}
    
    # First submission
    r1 = await test_client.post("/api/v1/surveys/sync/push",
        json=push_payload, headers=authenticated_surveyor)
    assert r1.status_code == 200
    
    # Second identical submission
    r2 = await test_client.post("/api/v1/surveys/sync/push",
        json=push_payload, headers=authenticated_surveyor)
    assert r2.status_code == 200
    
    # Assert exactly one record exists
    count = await db.fetchval("SELECT COUNT(*) FROM surveys WHERE local_survey_id = $1",
                               survey_data["local_survey_id"])
    assert count == 1
```

### Test Types and Coverage

| Test Type | Scope | Tools | Coverage Target |
|---|---|---|---|
| Unit tests | Service functions, repository methods, workflow engine, GIS utilities, hash functions, certificate generation | `pytest` + `pytest-asyncio` + `factory_boy` | Domain services ≥ 85% line; workflow engine ≥ 90% branch |
| Property tests | Properties 1–20 (see above) | `hypothesis` (Python), `fast-check` (TS), `gopter` (Go) | All 20 properties, min 100 iterations each |
| Integration tests | API endpoints with real PostgreSQL/PostGIS, real MinIO (testcontainers) | `pytest` + `testcontainers` | All API endpoints covered |
| Chaincode tests | Each chaincode function with mock ledger | Fabric contract test framework (Go) | ≥ 80% chaincode line coverage |
| Spatial tests | PostGIS overlap queries, CRS transforms, area calculations | `pytest` + PostGIS test container | All spatial query variants |
| Component tests | Next.js pages, React components | `Jest` + `React Testing Library` | ≥ 75% |
| Mobile unit tests | WatermelonDB sync, GPS capture, signature | `Jest` + `React Native Testing Library` | ≥ 75% |
| E2E tests | Full workflows (registration → certificate → verify) | `Playwright` (web), `Detox` (mobile) | All 8 defined workflows |
| Security tests | OWASP scenarios, role escalation, injection | `OWASP ZAP` + custom pytest security tests | OWASP Top 10 + API Top 10 |
| Fraud scenario tests | Duplicate parcel, overlapping parcel, forged cert, replay | Custom pytest integration tests | All fraud scenarios in BR |
| Load tests | 500 concurrent users, spatial queries at 500k parcels | `Locust` | NFR-1 performance targets |
| Offline sync tests | WatermelonDB sync under conflict scenarios | `Jest` with simulated network interruption | All sync edge cases |

### Key Fraud Scenario Tests

Each of the following must have a dedicated integration test:

| Scenario | Assertion |
|---|---|
| Duplicate parcel registration attempt (identical boundary) | `PARCEL_OVERLAP` returned; no duplicate created |
| Overlapping parcel registration (partial overlap) | `PARCEL_OVERLAP` with conflicting IDs; no parcel created |
| Transfer with active mortgage | `OWNERSHIP_TRANSFER_BLOCKED_ENCUMBRANCE`; transfer remains DRAFT |
| Transfer with open blocking dispute | `OWNERSHIP_TRANSFER_BLOCKED_DISPUTE`; transfer blocked |
| Certificate QR token enumeration attempt | Rate limit triggers; no PII returned for any valid token |
| Surveyor submits survey with tampered signature | `SURVEY_SIGNATURE_INVALID`; survey rejected |
| Officer attempts to delete audit log record | `DatabaseError`; record unchanged |
| Citizen role attempts officer action (approve application) | `AUTH_INSUFFICIENT_ROLE` 403 |
| Replay of blockchain transaction | Chaincode state validation rejects duplicate anchor |
| User accesses another user's certificate download | 403 Forbidden; download URL not issued |
| Document with malware uploaded | `DOCUMENT_MALWARE_DETECTED`; file not stored |
| Admin attempts to change Official_Parcel_Number on REGISTERED parcel | Error raised; number unchanged |

### Test Configuration Notes

- Property tests use `@settings(max_examples=200, deadline=timedelta(seconds=30))` for complex integration properties
- Database tests use `testcontainers-python` to spin up a real PostgreSQL/PostGIS container per test session
- All tests clean up their own data; no shared global test state
- CI pipeline runs all tests except load tests on every PR; load tests run nightly on the development environment
- Minimum coverage thresholds enforced via `pytest-cov` in CI; PRs below thresholds are blocked

