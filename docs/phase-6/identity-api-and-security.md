# Phase 6 identity, API and security boundary

2026-09-26. [Decisions](../adr/phase-6-decisions.md), [runbook](development-runbook.md), [schema](data-dictionary.md). Implementation is the FastAPI identity module, dedicated Keycloak realm, and narrowly granted PostgreSQL entry points. Legal/institutional identity, mandate and recovery policy remain **LEGAL VALIDATION REQUIRED**.

## Authentication and sessions

The confidential web and public mobile clients use authorization code with PKCE S256. Exact development redirects are `http://localhost:3000/api/auth/callback` and `http://127.0.0.1:8765/callback`. The latter is a protocol-test callback, not an approved Android deep link. Direct password and implicit grants are disabled. Keycloak hosts login and OTP enrollment; the registry never receives a user's password. TOTP is mandatory for this synthetic profile. Signing and encryption keys are persisted by Keycloak in its separate database.

Validate fixed issuer/audience, RS256 signature, permitted key/type, time, approved `azp` and session ID. Every protected request introspects the current issuer session using the separate API client. No positive introspection cache exists. Unavailable or malformed assurance fails closed with 503; inactive sessions return 401. Server-signed `amr`, `auth_time`, `sid` and current observation time enter the existing transaction-bound HMAC database context. Role strings in JWTs never grant registry permission.

Development access tokens last 120 seconds; session idle/max limits are 900/3600 seconds; refresh tokens rotate with reuse limit zero. Sensitive identity commands require OTP authentication within 300 seconds and an assurance observation within 60 seconds, rechecked after locks. These are engineering defaults, not approved T-05 or institutional SLAs. Use `prompt=login`/`max_age=0` to acquire fresh assurance; refreshing a token does not refresh authentication time. OTP enrollment alone is not evidence of a successful OTP authenticator execution. The live test performs a subsequent password+OTP login before privileged calls. The [Keycloak authentication guide](https://www.keycloak.org/docs/latest/server_admin/index.html) describes AMR from authenticator execution and the distinction between enrollment and authentication.

Phase 11 must implement the Next.js encrypted cookie BFF, state/nonce storage, callback CSRF binding, refresh serialization and logout. Phase 9 must implement system-browser authorization and native key-backed storage, callback ownership, encrypted offline data and synchronization reauthorization. Their product interfaces are not implemented by the protocol harness. No browser localStorage token strategy or FastAPI cookie-session substitute is introduced.

## Current authority and human review

Keycloak authenticates an issuer/subject. Registry `iam.users` maps it to a canonical `party.persons` record; current grant versions and activated policy authorize it. Multiple accounts linked to one Person cannot act as independent reviewers. Both requester and approver must be active humans with current applicable authority. Neither can request/approve a change for their own canonical Person. Role permission collections, mandate and policy manifests must be sealed; proposal content is immutable and expires for approval after 15 minutes.

The existing Phase 3 role model now has nine fixed revision-1 engineering templates. Public has no account grant; citizen, customary/community and external-institution scope associations remain reserved for their feature workflows. The enabled assignment templates are:

| Role | Scope | Explicit permissions |
| --- | --- | --- |
| SURVEYOR | Exact jurisdiction | `survey.capture`, `survey.read` |
| LAND_REGISTRATION_OFFICER | Exact jurisdiction | `case.review`, `document.review` |
| DISTRICT_LAND_ADMINISTRATOR | Exact jurisdiction | `case.assign`, `survey.assign`, `reports.read` |
| REGISTRATION_APPROVER | Exact jurisdiction | `registration.approve` |
| NATIONAL_ADMINISTRATOR | Administration | `iam.users.manage`, `iam.grants.manage`, `system.health.read` |

Templates do not implement future domain endpoints or establish legal officer powers. Keycloak category roles are labels only. Jurisdiction grant managers cannot delegate administration powers or another jurisdiction. `iam.users.manage` is required for provisioning/disable/enable; `iam.grants.manage` is required for role grants/revocations. Global administration authority requires a globally applicable policy. A disabled target cannot receive a new role. Revocation appends a new version; no previous grant row is overwritten.

All mutations additionally require a development/test database context key until real identity/mandate/private evidence verification and institutional approvals exist. Removing this restriction needs a reviewed forward migration. The application has no migration/owner/mutator role membership or direct table-write privileges. Service jobs cannot approve a human change.

## HTTP contracts

All routes use `/api/v1`, bearer authentication, no-store responses and safe envelopes with `correlationId`. Body limit is 16 KiB. JSON proposal payloads are limited to 8 KiB by the database. UUIDs are strings; authorization/expected versions are decimal strings.

| Endpoint | Result/authority |
| --- | --- |
| `GET /auth/me` | Own active mapped principal and authorization version |
| `GET /auth/grants` | Own current effective grant IDs, permission, scope, jurisdiction and expiry; not a reusable authorization decision |
| `POST /identity/change-requests` | 201 immutable proposal; current authority and fresh MFA |
| `GET /identity/change-requests/{operation}` | Stored action, target, requester, payload, policy/evidence references, timestamps and any result; scoped current review authority and fresh MFA |
| `POST /identity/change-requests/{operation}/approve` | Independent review and atomic mutation; same authorized approver may replay an existing result |

Proposal fields: `operationId`, `action`, `targetId`, `payload`, `policyVersionId`, `manifestId`. Extra top-level and action-specific payload fields are rejected. Required payload fields are:

| Action | Payload |
| --- | --- |
| PROVISION_USER | `issuer`, `subject`, `personId`, `expectedVersion: "0"`; existing canonical Person, configured issuer, unique prospective local user/issuer-subject mapping |
| GRANT_ROLE | `roleId`, `scope`, `jurisdictionId` (null for administration), `validUntil` (future timestamp), `mandateManifestId`, `expectedVersion` |
| REVOKE_GRANT | `grantId`, `expectedVersion`; scope is derived from the target's actual grant |
| DISABLE_USER / ENABLE_USER | `expectedVersion` |

Responses distinguish 401 invalid/inactive authentication, 403 current authority/MFA/mapping denial, 409 replay/version/approval conflict, 413 oversized body, 422 invalid structure/payload, and 503 dependency failure. Unknown proposal IDs do not disclose existence to unauthorized callers. A changed replay cannot change the original command. Successful changes increment the target authorization version; provisioning starts at 1. Changed proposal content requires a new operation UUID.

## Transactions, audit and revocation

An operation advisory lock serializes request/result replay. Principal rows are locked in UUID order; both actors and target are reread under the shared protocol. Grant versions, policy applicability, canonical separation, expected version and fresh assurance are checked in the same transaction as mutation, decision and append-only `ops.audit_entries`. The `iam.access` audit stream uses serialized sequence/digest chaining. These internal PostgreSQL digest bytes are not ADR-009 commitments or Fabric proofs.

Disable commits local denial, advances `session_cutoff_at`, and records an `IdentityAccessChanged` operational event plus a `keycloak-session-revoker` job. This technical event is private and never blockchain-anchored. The dedicated worker claims a generation-fenced 30-second lease, commits, contacts Keycloak outside database locks, then records its outcome under a fresh transaction. Failure preserves denial and schedules reconciliation. Enable is blocked until all previous logout jobs have succeeded. Enable also advances the session cutoff, requiring authentication strictly after reactivation; refresh of an older session cannot restore access. Polling live introspection detects external logout without waiting for JWT expiry. Concurrent IAM/database actions are not claimed to be globally atomic.

Later policy, canonical identity, assignment and legal workflow writers must obey the same locking/revalidation contracts. Current identity-only tests do not close parcel, rights, certificate, survey or Fabric DBI gates. Self-service factor reset, unattended user creation, email delivery, identity proofing providers and emergency privilege overrides are not enabled.

## Recovery and deployment gates

Lost-factor handling must first deny registry access and revoke sessions; verify the claimant's canonical identity independently, obtain distinct authorized approval, preserve incident/decision evidence, enroll a new factor, require fresh authentication and explicitly review restoration of grants. No automatic recovery email or silent factor removal is configured. Institutionally approved phishing-resistant WebAuthn/security-key requirements, recovery custody and canonical identity verification remain gates before real government use.

Production additionally requires TLS/reverse-proxy hardening, fine-grained service custody/rotation, audit retention/export, worker monitoring, backup restore, HA/load/outage tests, vulnerability/provenance acceptance and measured revocation bounds. The live development checks do not constitute these approvals.
