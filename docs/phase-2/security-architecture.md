# Security architecture and threat model

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-004, ADR-005, ADR-008–ADR-012. Requirements: NF-02–NF-04, NF-08/NF-10/NF-13; the Phase 1 permission matrix and LV-01/LV-06/LV-07 remain governing constraints.

## Identity and authorization

Keycloak owns authentication and MFA. The registry owns scoped legal/operational grants, assignments, verified party relationships and authority evidence. Link external issuer/subject to internal User without assuming an account is a Person, owner or authorized approver.

Browser login uses authorization-code/PKCE with state/nonce validation and a confidential server session boundary. Keep refresh/access tokens encrypted server-side; send an opaque Secure/HttpOnly/SameSite cookie to the browser. Validate CSRF tokens and origin on cookie-authenticated mutations; prohibit private cross-user page/response caching. Mobile uses a public OIDC client, system browser and registered redirect mechanism; never embed a client secret or collect Keycloak passwords in a custom app form.

The API validates permitted signature algorithms, trusted issuer/audience, expiry and token type. Key discovery/cache policy must handle key rotation without accepting unknown issuers. Introspection is server-to-server using a confidential client when current session assurance is required; Keycloak documents discovery, signing keys, token introspection and revocation endpoints. [Keycloak OIDC interfaces](https://www.keycloak.org/securing-apps/oidc-layers).

Before sensitive command execution, obtain fresh IAM/session assurance outside the database transaction; inside it lock/reread registry grant versions, mandate, case/parcel scope, separation of duties and evidence versions. Store the assurance observation/reference, not a token, with the decision. If assurance becomes too old while waiting for a lock, abort and renew it. All principal/assignment/hold changes obey the component lock protocol.

Registry-triggered disable/logout writes its local deny/version before completing IAM revocation; failed IAM propagation remains a retryable security task. Observe IAM logout/admin events and reconcile external session state; protected reads respect the approved T-05 freshness bound. Direct IAM administration is restricted and break-glass changes trigger immediate registry deny/reconciliation. An out-of-band IAM revocation is not atomically simultaneous with a database commit: validate the detection bound and deny sensitive commands when current assurance cannot be established. No promise of instantaneous revocation on disconnected devices is made.

## Privileged action boundary

Use capability plus scope, not broad role tests. A national administrator cannot approve ownership without a separate verified mandate and scoped grant. Enforce distinct preparer/approver and surveyor/reviewer identities even when a person has multiple roles. Grant changes and high-impact policy activation require independent review; workers execute a previously authorized immutable intent and cannot invent a new decision.

Public verification uses a dedicated projection allowlist and constant disclosure policy for unknown/non-disclosable references. Do not expose raw ledger records, document storage keys, signed URLs, names or case narratives. Known revocation/supersession takes precedence over a cached issuance proof. Keep sensitive fields out of error bodies, tracing and analytics.

## Key and signature separation

| Material | Custody and use | Rotation/recovery requirement |
| --- | --- | --- |
| OIDC/transport trust | IAM signing keys and TLS identities under their operators | Retain necessary verification keys; validate rollover and rejection of revoked/untrusted keys |
| Registry document encryption | Approved key-management boundary; envelope encryption where field/object controls require it | Separate encrypt/decrypt grants, key versions and protected recovery procedure |
| Certificate issuing key | Controlled signer with restricted issuance capability; hardware-backed/HSM service preferred if the approved signature policy requires/supports it | Preserve public trust/signature evidence and assess affected certificates on compromise; no arbitrary key deletion |
| Survey device key | Enrolled device/authorized surveyor binding using supported OS protection | Verify actual algorithm/hardware support; revoke/replace enrollment and retain signature verification context |
| Fabric enrollment/TLS keys | Organization service identities, MSP/CA governance and separate operator credentials | Controlled enrollment, certificate expiry/revocation, root/intermediate rotation and peer/orderer recovery |
| Backup recovery material | Separate authorized custody, tested restore and access audit | No single ordinary operator should silently delete both live data and recovery evidence |

Human signature evidence stays off-chain; only approved commitments/references are anchored. Hashing is not encryption and a hashed identity may still be linkable. Do not include confidential human identity details in ledger-visible certificates.

## File, browser and network controls

Private upload sessions have scoped object destinations, expiry, quotas and immutable versions. Quarantine unknown content; verify actual type/content and malware outcome. Scanner outage never means clean. Render only reviewed templates with bounded resources; block arbitrary remote image/font/URL fetches and isolate document converters from metadata services, internal networks and signing custody. Critical release verifies immutable bytes before or during a controlled delivery path that cannot publish unverified partial content as trusted.

Parameterize queries and validate geometry/input complexity. Encode output, constrain CORS, enforce CSP and secure headers, validate proxy/correlation headers and rate-limit expensive verification/search/upload operations. Restrict outbound destinations for every adapter. No browser/client network address decides registry jurisdiction or legal authority.

## Threat model and evidence

| ID | Threat / affected asset | Controls and residual risk | Acceptance evidence |
| --- | --- | --- | --- |
| TH-01 | Stolen credentials or privilege escalation | MFA, current grants, recovery controls and independent privilege approval; phishing/device compromise still require incident response | AC-01–AC-03 |
| TH-02 | Officer self-approval or collusion | Distinct actor checks, mandate evidence, scoped access and independent audit; colluding legal authorities are not solved by blockchain alone | AC-03, AC-05, AC-24/25 |
| TH-03 | Duplicate sale / restriction insertion race | Shared parcel lock, fresh temporal checks, expected versions and atomic transition | AC-16/17, CP-10/13/14 |
| TH-04 | Concurrent overlapping registration | Shared cadastral mutex plus complete exact candidate checks; future partitioning requires new evidence | AC-11/12 |
| TH-05 | Payload/role replay or changed idempotency content | Caller/operation/payload binding, authorization on replay and immutable command results | AC-03, AC-05, AC-08 |
| TH-06 | Public or cross-district private-data disclosure | Row/field/purpose control on views/counts/files/exports; approved public projection and restrictive caching | AC-03, AC-20, AC-27 |
| TH-07 | Malicious upload, parser exploit or SSRF | Quarantine, scanning, sandboxed rendering, egress denial, quotas and type validation | AC-30/31 |
| TH-08 | Forged/copy-pasted QR or changed certificate bytes | Exact version/signature/hash verification and clear record-versus-document result; copied valid QR alone proves no surrounding text | AC-18–AC-20 |
| TH-09 | Forged receipt / ledger timeout replay | Authenticated peer evidence, matching event/version/commitment and validation code, durable attempt reconciliation | AC-32/33 |
| TH-10 | Lost/rooted/offline device and stale access | Encrypted data/files, protected keys, scoped expiry, safe recovery and sync reauthorization; total unsynced device loss remains a field risk | AC-07, AC-29 |
| TH-11 | Audit tampering / privileged DB modification | Append-only application permissions, protected checkpoints/exports and separate custody; a DB superuser remains a threat to detect | AC-24, AC-35 |
| TH-12 | Signing/service-key compromise | Segregated custody, least privilege, rotation/revocation, affected-record assessment and recoverable verification evidence | AC-10, AC-18, AC-35 |
| TH-13 | Dependency/build compromise | Verified maintained releases, locked reproducible builds, scanning/inventory, reviewed artifact promotion and native compatibility gate | NF-11 implementation evidence |
| TH-14 | Resource exhaustion or provider outage | Request/geometry quotas, bounded pools/jobs, backpressure, accurate pending/unavailable status and provider budgets | AC-26, AC-30, AC-34 |
| TH-15 | Backup loss or rollback hides revocation/history | Consistent manifests, separated recovery storage, restore reconciliation and no stale public VALID after restore | AC-19, AC-35 |

An append-only API does not make the database physically immutable. Periodically produce signed audit checkpoints and store them under separately administered protection; independently reconcile selected critical event commitments. Define checkpoint interval and tolerable detection lag with the security/records team. Do not anchor personal audit payloads indiscriminately.

## Validation gates

Before real data: LV-01/LV-07, threat review, disclosure/key policies and operator roles. Before privileged workflow acceptance: measured IAM revocation/assurance, lock races, delegated identity and actor separation. Before mobile acceptance: native key/encryption/logout/expiry behavior. Before pilot: independent security assessment, no unresolved critical/high exploitable issue in scope, incident rehearsal and AC-35 restore.

These controls are architecture obligations, not a completed security audit. No security configuration or keys are created here.
