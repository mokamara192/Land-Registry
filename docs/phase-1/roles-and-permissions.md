# SL-DLRBVP — Roles and permissions

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). Status: engineering authorization baseline; legal mandates and institutional role assignments remain **LEGAL VALIDATION REQUIRED** under LV-01.

## Authorization model

An access decision requires an authenticated principal where applicable, an active scoped grant, permitted action, resource jurisdiction/assignment/party relationship, current record and policy versions, and any required assurance or separation-of-duties condition. All conditions must pass. UI visibility is not enforcement. Deny by default, including unknown actions, unsupported case types, expired grants and inaccessible linked records.

Public access requires an approved disclosure policy instead of an authenticated role. Ownership of an account does not establish ownership of a parcel. A co-holder may see permitted shared-right information without receiving every other holder's identity documents or contact details. Listing, searching, counting, exporting and downloading must not bypass record/field controls.

## Eight user categories

| Category | Typical purpose | Required scope | Forbidden by role alone |
| --- | --- | --- | --- |
| Public user | Exact-reference verification and approved map/status discovery | Explicit public field and query allowlist | Private documents, personal data, internal workflow or ledger membership |
| Citizen / landowner | Own or represented applications/interests, requests and certificates | Verified party relationship or validated representation; record-specific rights | Another person's evidence, official approval or unilateral change to joint interests |
| Surveyor / field officer | Assigned capture, evidence and corrections | Active assignment, geography, evidence version, device/offline policy | Accepting own survey, changing registered rights or approving registration |
| Land registration officer | Assigned case review and permitted decisions | District/assignment plus explicit capability and verified legal mandate | Self-approval, arbitrary national access, privilege administration |
| District land administrator | District operations, assignments and permitted escalation | District and purpose; separate approval capability if legally authorized | Other districts, blanket personal-data access or automatic approval authority |
| National administrator | Identity/configuration/reference-data oversight | Explicit administrative grants and purpose; separately granted sensitive views | Automatic legal approval, private-key export or unrestricted audit editing |
| Customary / community authority | Applicable consent, witness and representation | Validated jurisdiction/capacity, relevant case and policy | Automatic ownership determination or approval of unrelated cases |
| Financial / authorized external institution | Purpose-limited verification and requests | Approved institutional agreement, case/interest relationship and purpose | Direct authoritative registration/discharge or general citizen directory |

Institutional/community self-service is conditional on the pilot. Assisted recording must preserve the actual attestor and the staff operator as different actors.

## Resource/action matrix

Legend: `P` approved public disclosure; `O` own/represented case; `A` assigned case; `D` district scope; `G` explicit administrative grant; `J` verified community jurisdiction; `I` approved institutional purpose; `L` additionally requires verified legal authority and independent approval policy; `—` no grant. Every entry remains conditional on the model above. `R` means request/submit evidence, never authoritative registry mutation.

| Action | Public | Citizen | Surveyor | Officer | District admin | National admin | Community | Institution |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Verify public certificate reference | P | P | P | P | P | P | P | P |
| Search approved public map/status | P | P | P | P | P | P | P | P |
| Read private case and documents | — | O | A, limited survey evidence | A | D, granted purpose | G, granted purpose | J, consent evidence only | I, permitted evidence only |
| Create/correct application | — | O | — | A, assisted | D, assisted | — | J, R if represented | I, R if represented |
| Submit/retract application before decision | — | O | — | A, evidenced representation | D, evidenced representation | — | J, evidenced representation | I, evidenced representation |
| Assign/reassign cases or surveys | — | — | — | A, explicit case-manager grant | D | G, authorized cross-district routing | — | — |
| Capture/sign survey | — | — | A | — | — | — | — | — |
| Accept/reject survey | — | — | — | A + L, qualified independent reviewer | D + L, qualified | — | — | — |
| Record identity/document review | — | — | — | A, specific verifier grant | D, specific verifier grant | G, specific verifier grant | J, attestation only | I, attestation only |
| Approve/reject registration | — | — | — | A + L | D + L | Separate L grant only | — | — |
| Request transfer / provide consent | — | O, affected interest only | — | A, assisted | D, assisted | — | J, R | I, R |
| Approve/complete transfer | — | — | — | A + L | D + L | Separate L grant only | — | — |
| Request dispute / provide evidence | — | O | A, field incident | A | D | G, referral | J | I |
| Activate/release restriction or record decision | — | — | — | A + L | D + L | Separate L grant only | — | — |
| Issue/revoke/suspend/reinstate certificate | — | — | — | A + L | D + L | Separate L grant only | — | — |
| Download private current/historical certificate | — | O | — | A | D, purpose | G, purpose | J, if entitled | I, if permitted |
| Read/export audit | — | Own permitted history only | Own work history only | A, audit grant | D, audit grant | G, audit grant | — | — |
| Edit/delete audit or historical evidence silently | — | — | — | — | — | — | — | — |
| Manage user grants or workflow configuration | — | — | — | — | D, explicitly delegated | G, independent review | — | — |
| View/export scoped reports | — | — | Own workload | A | D | G | J, if approved | I, if approved |

## Separation of duties and privileged access

- Require a different actor for preparation and final approval of a legally significant case, and for survey capture and acceptance. This is an engineering control; any exceptional staffing procedure requires a reviewed policy, compensating evidence and an explicit recorded exception, not an administrator bypass.
- A person who entered an assisted application is recorded as preparer. Using a second role or another session does not make the same person independent.
- Identity administrators cannot approve their own grant changes. Sensitive role/policy changes require review, an effective version and audit. National technical administration alone never satisfies an L condition.
- Operators diagnose services and retry approved jobs; they cannot alter case payloads during retry. Signing-key custody and Fabric membership changes use separately controlled operational identities.
- Auditors receive separately scoped read/export grants. Audit privilege does not grant access to every evidence file; exports record who received which view and for what purpose.
- Emergency access requires a predefined scope, expiry, reason, notification and retrospective independent review. It cannot remove an unresolved legal prohibition or rewrite history.

## Service and device identities

| Identity | Allowed purpose | Required limit |
| --- | --- | --- |
| API runtime | Execute currently authorized domain actions | No unrestricted historical/audit mutation; not an arbitrary legal approver |
| Background worker | Process durable, validated commands | Revalidate eligibility before publication; bind job to record and policy version |
| Ledger submitter | Submit approved commitments and reconcile receipts | Organization-specific credentials; no PII-rich human certificate in an event payload |
| Certificate signer | Sign approved immutable issuance inputs | Controlled key custody and issuance authorization; cannot approve ownership |
| Notification/report worker | Deliver permitted event views | Reapply current recipient/data policy; no inherited full operator access |
| Backup/recovery operator | Produce/restore protected recovery material | Separate custody, audit and tested recovery procedure |
| Enrolled field device | Protect cached assignments and signed submissions | Device key is not proof of current human authority; reauthorize on sync |

## Session and permission-change requirements

Require MFA for government, privileged and institutional access, with step-up for critical actions and controlled recovery. Exact assurance freshness and revocation propagation targets are policy decisions in NF-03. Protected writes must check current grant/assignment status at execution; do not rely solely on a role cached at login.

Offline work can continue only under its approved local policy. Revocation cannot reach a disconnected device instantly. On reconnect, revoke access promptly according to policy and quarantine unaccepted work for authorized recovery; never silently delete evidence or automatically accept work from a revoked identity.

Accept only approved principals, scopes and token audiences at each boundary. A payload field claiming `National_Admin`, changing an owner reference or naming another district is input data, not authorization.

Verification: AC-01–AC-03, AC-24–AC-26 and AC-29 in [acceptance scenarios](user-stories-and-acceptance.md). No IAM configuration or user accounts are created by this document.
