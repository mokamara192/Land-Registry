# Phase 8 registration contracts

2026-09-27. [ADR-029–ADR-031](../adr/phase-8-decisions.md) govern this development implementation. The workflow consumes immutable evidence and survey versions. It does not confer legal authority on synthetic data. Real tenure, representation, consent, numbering, notice and effective-date rules remain LEGAL VALIDATION REQUIRED.

## HTTP contract

All routes require a live introspected access token and current local identity. They are private. Request/response models reject unknown fields; responses explicitly allowlist fields. Bodies are limited to 16 KiB before validation, application details to 14,000 bytes in PostgreSQL. IDs are UUIDs; lock versions and exact fraction components use decimal strings.

| Method and route | Contract |
| --- | --- |
| POST `/api/v1/applications` | Assisted intake: caseId, parcelId, applicantUserId, policyVersionId, expectedParcelVersion, details, operationId, expectedVersion=`"0"`, manifestId. Returns 201, including an identical authorized retry. |
| POST `/api/v1/applications/{caseId}/commands` | action, operationId, expectedVersion, manifestId and the action-specific fields below; returns the committed summary. |
| GET `/api/v1/applications/{caseId}` | Summary, current immutable submission and at most 50 recent objection references/outcomes. No third-party narratives or evidence bytes. |
| GET `/api/v1/applications/{caseId}/versions/{revision}` | Exact historical submission; current read authorization still applies. |
| GET `/api/v1/applications/{caseId}/history` | Ordered transition/action/time history; afterVersion and limit (1–50). |
| GET `/api/v1/applications` | Required jurisdictionId; UUID cursor and limit (1–50). Scoped readers see that scope, applicants only their own attributed cases. Unauthorized list scope yields no cases. |

`details.rights` contains 1–8 proposed rights. Each has rightId, rightKind, tenureTypeId, interestModel and 1–32 holders. Holders contain partyId, the exact partyVersionId, capacityCode and optional fractionNumerator/fractionDenominator. SOLE requires one holder. FRACTIONAL requires positive exact rational values totaling exactly one within that right; PostgreSQL reduces fractions without rounding. UNDIVIDED and COLLECTIVE forbid supplied fractions. The explicit synthetic profile must permit the model, tenure and right kind. References never substitute an account for a legal party.

Each result separates `state`, `recordState`, `legalEffect`, `proofStatus` and `certificateStatus`. Registered development cases return an unmistakable `SYNTHETIC-<parcel UUID>` number and `syntheticOnly:true`. Legal effect is either OPERATIVE or PENDING_EFFECT according to the explicit fixture profile. Proof status remains PENDING_PREPARATION and certificates NOT_PREPARED. These statuses are phase-local handoffs; future consumers must extend the read model when they implement actual external outcomes.

Errors use the existing safe envelope: 401 invalid/session-inactive token, 403 absent current authority, 409 stale state/version, changed operation contents or blocked prerequisites, 422 invalid command and 503 unavailable database. SQL, policy details, confidential evidence and tokens are excluded from errors and request logs. A client must refresh after a conflict; it must never reinterpret a 409 as successful acceptance.

## State and authority

```mermaid
stateDiagram-v2
    [*] --> DRAFT: assisted intake
    DRAFT --> SUBMITTED: applicant / intake officer
    SUBMITTED --> UNDER_REVIEW: assign reviewer
    UNDER_REVIEW --> SURVEY_REQUIRED: assign surveyor
    SURVEY_REQUIRED --> SURVEY_COMPLETED: independent survey review
    SURVEY_COMPLETED --> DOCUMENT_VERIFICATION: document review
    DOCUMENT_VERIFICATION --> PUBLIC_NOTICE: profile requires notice
    PUBLIC_NOTICE --> OBJECTION_RECEIVED: objection received
    OBJECTION_RECEIVED --> PUBLIC_NOTICE: independently cleared
    OBJECTION_RECEIVED --> CORRECTION_REQUIRED: correction decision
    PUBLIC_NOTICE --> AWAITING_APPROVAL: interval elapsed, all checks current
    DOCUMENT_VERIFICATION --> AWAITING_APPROVAL: no notice required, checks current
    AWAITING_APPROVAL --> APPROVED: independent approval
    APPROVED --> REGISTERED: atomic final checks and recording
    CORRECTION_REQUIRED --> DRAFT: new immutable revision
    REGISTERED --> [*]
```

| Action | Actor / additional fields / guards |
| --- | --- |
| CREATE | Current scoped registration.intake; active attributed human applicant; unlinked provisional parcel with exact version and pinned preparation snapshot. |
| REVISE, SUBMIT, WITHDRAW | Attributed applicant or scoped registration.intake. REVISE supplies details from DRAFT/CORRECTION_REQUIRED. SUBMIT snapshots another immutable version. WITHDRAW yields CANCELLED, unavailable after approval. |
| ASSIGN_REVIEWER | registration.assign; reviewerId must currently hold registration.review and be independent of preparation/submission/capture. Pre-approval assignment yields UNDER_REVIEW and invalidates document/notice/approval pointers. |
| ASSIGN_SURVEY | Current assigned registration.review officer; surveyorId must hold survey.capture. Creates an auditable survey assignment and clears affected review/approval pointers. |
| ACCEPT_SURVEY | survey.review; surveyVersionId and proposalId; independent of preparation/applicant/capture. Exact current assignment, signature/device, points and sealed evidence required. |
| VERIFY_DOCUMENTS | Current assigned registration.review officer; accepted survey review, current submission and evidence required. |
| PUBLISH_NOTICE | Current assigned reviewer; documentVersionId must belong to the fresh publication manifest. Required profile interval begins at server time. Records publication evidence, not an external publishing service. |
| RECORD_OBJECTION | Current assigned reviewer; attributed partyId and manifest. Available during notice, unresolved objection, awaiting approval or approved state; clears approval and blocks progression. Late intake is conservatively accepted. |
| RESOLVE_OBJECTION | registration.approve and canonical-human independence; objectionId, outcome CLEARED/CORRECTION_REQUIRED, private decision evidence. Unresolved objections continue blocking readiness. |
| REQUEST_CORRECTION | Current assigned reviewer; evidence manifest records requested changes. Clears approval; subsequent revision/submission clears all version-dependent review/notice/survey pointers. |
| READY_FOR_APPROVAL | Assigned reviewer; complete current survey/documents/external evidence, restrictions and required notice checked. |
| APPROVE | registration.approve, distinct canonical human from all preparation, applicant, submission, capture and review actors; pins exact submission and reason/authority evidence. |
| REGISTER | registration.register and the same independence checks, current independent approval and all final guards; APPROVED only. |
| REJECT | registration.approve and independence; preserves decision/evidence and yields terminal REJECTED. |
| SUSPEND, RESUME | registration.approve. Suspension clears approval. Resume returns earlier draft/submission/correction states as applicable; reviewed cases return UNDER_REVIEW with document/notice checks invalidated. |

REGISTERED, REJECTED and CANCELLED are terminal. Exact authorized command retries may return their retained original result; they cannot execute another transition. All other requests check expectedVersion, state and current authority. A cancelled/rejected case retains its parcel link and history; this phase does not reopen it or silently edit its original parcel draft.

Role revision 3 is sealed and separately assigned through the Phase 6 independent review API. Registration officers receive intake/read/review/approve/register capabilities, administrators receive read/assign/approve/register, and surveyors add survey.review to their earlier permissions. Possessing both review and approve capabilities does not permit approving one's own case work. Revision 1/2 and existing grants remain unchanged. JWT roles grant no registry authority.

## Transactions and evidence

Only `dlrbvp_registration`, a NOLOGIN function owner, has narrowly scoped internal table rights. Runtime roles cannot assume it, mutate tables, call internal helpers or create objects. All six additive tables force RLS; history tables reject update/delete/truncate. Public execution is revoked. API connections call only five reviewed entry points with transaction-bound signed context and READ COMMITTED isolation. Every write rechecks fresh MFA and the development/test context key.

REGISTER acquires the global `dlrbvp:cadastral:accepted:v1` transaction advisory mutex before sorted principal locks, the parcel row, case and survey rows. Other commands use sorted principal→parcel→case/survey order. The full participant set includes current/historical submitters, reviewers, surveyors, approvers and external verifiers; changed case coordination requires a fresh retry. The command receipt lock and audit lock preserve idempotency and audit ordering. Future link, evidence, device, policy and hold writers must use the relevant shared protocol before being enabled; no provider write API is introduced here.

Registration rereads every current non-retired accepted boundary across jurisdictions. Every candidate must have a supported transformation into the selected common analysis frame. No bounded preview, geographic bounding-box shortcut, jurisdiction filter or candidate truncation can grant final clearance. Interior intersection blocks registration; touching is controlled explicitly by the profile. Missing support and timeouts fail closed. This phase registers one parcel per command; future batches must check every intra-batch pair under the same mutex. PostGIS [ST_Transform](https://postgis.net/docs/manual-dev/en/ST_Transform.html) and [ST_Relate](https://www.postgis.net/docs/manual-3.5/en/ST_Relate.html) are the implementation primitives, not evidence of an approved Sierra Leone CRS or topology policy.

Evidence checks require sealed manifests and latest fresh malware/type/integrity/availability observations without an unresolved hold. Survey checks require sealed points/documents, exact source point/geometry correspondence, permitted projected metre CRS, explicit accuracy, current surveyor authority, exact assignment/version and attributed active-device/signature metadata. Required external checks bind the current application version, current policy, verified actor, observation time and expiry. Rechecks occur during readiness, approval and registration. Unknown, missing, expired or adverse prerequisites block progression.

These are metadata controls. The test administrator supplies synthetic document checks, parties, survey signatures, provider responses and policy/control references only in retained test databases. No actual object-byte verification, trusted signature validation, identity investigation, surveyor licensing or legal approval is claimed. No normal migration seeds those records or permits a request to assert a trusted `verified` boolean.

Final recording appends the accepted boundary, complete immutable right/holder snapshots, sealed holder sets and RECORDED plus BECAME_OPERATIVE/PENDING_EFFECT events. Recorded and operative pointers remain distinct. Parcel/case state, versioned histories, audit, receipt, canonical events and jobs commit together. A failed later right insert rolls back earlier boundary/parcel/event writes.

ApplicationSubmitted, ApplicationApproved, ParcelRegistered and OwnershipRegistered retain canonical names. RegistrationCaseChanged is an internal workflow notification event, not an addition to the closed ledger allowlist. Jobs target registration-notifications, registration-proof-preparation and registration-certificate-eligibility. They remain PENDING until authorized later-phase consumers implement reconciliation, privacy commitments, fencing and current lifecycle checks. No Fabric call, certificate issuance, public disclosure or message delivery occurs here.
