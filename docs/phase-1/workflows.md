# SL-DLRBVP — Workflow requirements

Phase 1, version 1.0, 2026-09-22. Parent: [SRS](software-requirements-specification.md). Names below describe required behavior for architecture design, not installed enums or a database schema. Apply [business rules](business-rules-and-legal-validation.md) and [permissions](roles-and-permissions.md) to every edge.

## Common transition contract

A transition requires the authenticated actor and delegated capacity, affected record/rights scope, command and idempotency identity, expected source version, applicable policy version, evidence manifest, decision/reason and server recording time. Keep legally effective time separate and supported by evidence. A client timestamp cannot decide authority or overwrite precedence.

Validate guards again when committing material state changes; a prior successful check is not a reservation. Reject stale versions and changed payloads under a reused operation key. Retain the failed attempt safely, preserve accepted history and return an actionable category. Critical audit/history and follow-up intent must be durable with the operational decision.

Material changes to parties, rights, boundaries, documents, consents or restrictions invalidate affected review/approval evidence. Policy versions cannot be switched to bypass a failed check. Final actions require fresh authorization and independence checks even when initiated by a background process.

## WF-01 — Registration and approval

Actors: applicant/representative, assisted operator, surveyor, case reviewer, authorized approver. Prerequisites: enabled tenure/case policy, representation and identity requirements, authorized district, evidence/notice/survey rules. Unknown required policy blocks progression, not draft capture.

| From / trigger | Required guards and action | Outcome |
| --- | --- | --- |
| New / create | Attribute applicant and operator; select supported case policy | DRAFT |
| DRAFT / submit | Required identity/representation, application fields and finalized evidence present; one immutable submission version | SUBMITTED |
| SUBMITTED / assign and triage | Authorized assignment, preliminary registry/evidence checks | UNDER_REVIEW |
| UNDER_REVIEW / survey needed | Record assignment and evidence requirements | SURVEY_REQUIRED |
| SURVEY_REQUIRED / accepted survey available | WF-02 acceptance, approved CRS/accuracy and final signed manifest | SURVEY_COMPLETED, then DOCUMENT_VERIFICATION |
| UNDER_REVIEW / existing survey supplied | Existing evidence passes the same acceptance policy; no automatic bypass | DOCUMENT_VERIFICATION |
| Any pre-approval review / correction required | Specific reason, affected requirements and preserved prior versions | CORRECTION_REQUIRED; resubmission returns to affected review stage |
| DOCUMENT_VERIFICATION / notice required | Verified evidence/consents and authorized notice content | PUBLIC_NOTICE with publication proof and policy-based timing |
| PUBLIC_NOTICE / objection received | Record private objection, review/referral and any authorized hold | OBJECTION_RECEIVED; no automatic approval or dispute judgment |
| OBJECTION_RECEIVED / authorized outcome | All required decisions recorded; renewed publication if policy requires | Required prior review/notice stage, or eligible final review |
| DOCUMENT_VERIFICATION / notice not required | Explicit policy determination recorded, not a discretionary skip | AWAITING_APPROVAL when all other checks pass |
| PUBLIC_NOTICE / period completed | Proven timing, all objections handled under policy, current checks | AWAITING_APPROVAL |
| AWAITING_APPROVAL / approve | Verified legal authority and independent review; current evidence, consents, GIS and restrictions | APPROVED with signed/attributed decision evidence |
| APPROVED / register | Recheck versions and concurrent spatial/rights eligibility; approved LV-06 effect policy | REGISTERED with official number, rights/history/audit and durable follow-up intent |
| Eligible pre-registration state / reject or withdraw | Proper authority/representation, recorded reason and policy-permitted route | REJECTED or CANCELLED; evidence retained |
| Eligible review state / suspend | Record hold reason and authorized resumption conditions | SUSPENDED with previous state; resume only after fresh guards |

REGISTERED is terminal for the original application. Subsequent record suspension, correction or legally authorized reversal uses a linked process and preserves the registered application. A material post-approval change returns the case for renewed review; it cannot be attached invisibly to the approval.

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> SUBMITTED: Valid submission
    SUBMITTED --> UNDER_REVIEW: Assigned
    UNDER_REVIEW --> SURVEY_REQUIRED
    SURVEY_REQUIRED --> SURVEY_COMPLETED: Accepted survey
    SURVEY_COMPLETED --> DOCUMENT_VERIFICATION
    UNDER_REVIEW --> DOCUMENT_VERIFICATION: Accepted existing survey
    DOCUMENT_VERIFICATION --> CORRECTION_REQUIRED
    CORRECTION_REQUIRED --> UNDER_REVIEW: New version
    DOCUMENT_VERIFICATION --> PUBLIC_NOTICE: Required by policy
    PUBLIC_NOTICE --> OBJECTION_RECEIVED
    OBJECTION_RECEIVED --> UNDER_REVIEW: Authorized outcome and renewed checks
    PUBLIC_NOTICE --> AWAITING_APPROVAL: Timing and objections cleared
    DOCUMENT_VERIFICATION --> AWAITING_APPROVAL: Notice inapplicable by policy
    AWAITING_APPROVAL --> APPROVED: Authorized decision
    APPROVED --> REGISTERED: Fresh commit checks
    AWAITING_APPROVAL --> REJECTED
```

The diagram shows the principal path; the transition table additionally governs cancellation, suspension and correction paths. A failed anchor preserves truthful pending status; it cannot establish legal effect without the validated policy.

## WF-02 — Survey capture and acceptance

ASSIGNED → IN_PROGRESS → READY_TO_SUBMIT → SUBMITTED → UNDER_REVIEW → ACCEPTED or CORRECTION_REQUIRED/REJECTED. The survey record also has separate synchronization state from WF-08.

Assignment provides the allowed area and case version. Capture raw points, methods/accuracy, notes and attachments durably. Locally computed geometry/area remains provisional. Before submission, complete the manifest and signature over the exact evidence version. Server intake rechecks identity, assignment, key/signature policy, complete attachments and source/base versions.

An independent qualified reviewer evaluates geometry, control/accuracy, plan and evidence; only accepted survey versions can satisfy registration. Changing a signed or accepted survey creates a new version and requires renewed signature/review. A reviewer cannot repair the geometry silently. Conflicting submissions remain available for review.

## WF-03 — Transfer

DRAFT → SUBMITTED → UNDER_REVIEW → AWAITING_CONSENT or BLOCKED or AWAITING_APPROVAL → APPROVED → COMPLETED. Correction returns to review with new evidence. Rejection/cancellation is allowed only before completion under policy. BLOCKED preserves the request and reason; authorized evidence of clearance returns it to review, not directly to completion.

At initiation, check the initiator's entitlement/representation to the affected interest and capture recipients/transaction type. At review, verify relevant rights, consents, restrictions, disputes and required external searches/payment evidence. Unavailable mandatory clearance is unresolved, not a successful check.

At approval and immediately before completion, verify current rights/version, all active restrictions and required consent again under concurrency protection. Exactly one conflicting transfer of the same interest may complete. The operational commit closes affected interests, creates successors, retains unaffected rights, appends history/audit, marks affected old certificates non-current, and persists anchoring/issuance/notification intent.

Database, ledger, signature service and object store are not one atomic transaction. Their later failures leave explicit pending work and reconciliation, not a false rollback of a legally recorded event. Any required legal reversal is a separate authorized event. Where law requires proof confirmation before legal effectiveness, the validated policy must define the pending-effect state and completion guard before implementation.

## WF-04 — Certificate lifecycle and issuance

Generation stages: AUTHORIZED → PREPARING → PENDING_PROOF → ready for publication. Lifecycle after successful issuance: VALID, SUSPENDED, REVOKED or SUPERSEDED. INVALID is a verification outcome for failed integrity/authenticity, not a way to erase an official lifecycle event.

1. Authorize issuance against a specific current right/record version and approved template/signature policy.
2. Allocate an opaque verification reference, create and sign final document bytes, and retain immutable object version and fingerprint.
3. Request the necessary certificate commitment. A transaction submission identifier alone is not confirmation.
4. Recheck current rights, lifecycle, authorization, document integrity/signature and confirmed proof before publication. A concurrent transfer/revocation blocks publication of a stale version.
5. Publish the issued artifact only after all required checks pass and notify the entitled recipients.

An authorized suspension immediately prevents VALID results, even if its ledger event is pending. Reinstatement requires evidence and renewed current-record/signature/proof checks. REVOKED and SUPERSEDED never transition back to VALID; issue a new version if legally authorized. Historical copies remain controlled and clearly labeled.

Supersession applies to certificates covering the affected rights/version, not indiscriminately to every certificate sharing a parcel. A completed rights-version supersession marks the affected issued certificate SUPERSEDED even if its replacement is not yet ready. Do not embed a hash or receipt into the same final bytes that the hash must cover; keep proof receipts associated separately.

## WF-05 — Restrictions and encumbrances

REQUESTED → UNDER_REVIEW → ACTIVE or REJECTED. An ACTIVE restriction may become RELEASED/EXPIRED only with the applicable authority/evidence or validated expiry rule; extend/correct using versioned history.

Capture type, source authority, affected parcel/right, temporal effect, evidence, transfer-blocking assessment and review reason. A provisional unresolved eligibility assessment blocks relevant completion pending authorized determination. A financial institution may request registration/discharge; its identity does not authorize the authoritative mutation.

Releasing one hold does not release another. Backdated legal evidence preserves its claimed effective interval and actual recording time and triggers impact review; it never changes past audit timestamps. The MVP supports this safety lifecycle; full mortgage servicing and bank self-service remain backlog.

## WF-06 — Dispute intake and referral

OPEN → UNDER_REVIEW → REFERRED / DECISION_PENDING → RESOLVED → CLOSED, with APPEALED when the validated process requires it. MEDIATION, INVESTIGATION and HEARING are later detailed processes or required external referrals, not automated adjudication.

Record parties, allegation and private evidence without declaring the allegation true. An authorized assessor determines required holds under WF-05. Record competent-authority decisions and procedural references; a resolved dispute does not itself discharge a hold unless its release is explicitly authorized. Appeals trigger policy-based reassessment. Confidential dispute narratives stay off-chain and out of public notifications.

## WF-07 — Public verification

Receive an exact approved reference → apply disclosure/abuse policy → obtain current permitted record and proof status → return the approved minimal result. Public users do not connect to the ledger or object store directly.

| Situation | Required response meaning |
| --- | --- |
| Current issued certificate, eligible rights and all required checks confirmed | VALID, with approved checked-at/freshness information |
| Known suspension, revocation or supersession | Corresponding lifecycle status; never masked by a temporarily unavailable ledger |
| Covered rights version superseded, replacement certificate still pending | SUPERSEDED for the prior issued certificate; pending replacement does not restore its validity |
| Missing proof confirmation | PENDING_VERIFICATION; no claim that registration is legally invalid |
| Dependency/freshness insufficient for a conclusion | VERIFICATION_UNAVAILABLE; retain known adverse lifecycle status if trustworthy |
| Demonstrated altered bytes or failed authenticity | INVALID, with safe reason and incident handling |
| Unknown or non-disclosable reference | Generic not-found/not-disclosed policy response, avoiding an existence oracle |

The implementation may encode lifecycle and verification confidence as separate fields. Their meaning must preserve these distinctions. QR lookup validates the referenced record only; exact document authenticity requires comparison with the issued bytes/signature. No owner PII or private document URL follows from QR possession.

## WF-08 — Offline synchronization

Local states: LOCAL_DRAFT → QUEUED → UPLOADING → SERVER_VALIDATING → ACCEPTED, with PARTIAL, RETRY_REQUIRED, CONFLICT or AUTHORIZATION_REQUIRED as explicit outcomes. An ACK for attachment upload is not an accepted survey or official registration.

Authenticate online before provisioning assigned work. During the approved offline window, persist records, encrypted attachments, base versions and operation identifiers before confirming save. If unlock authority expires, lock protected access and preserve evidence pending reauthentication/recovery.

On reconnect, authenticate and obtain current assignment/grants. Upload/resume required evidence and verify checksums; finalize only a complete manifest. Same-caller/same-operation/same-payload replay returns the original outcome. Changed payload, different principal or incompatible base version is rejected/conflicted. Preserve both versions of conflicting geometry/evidence for human resolution.

Reassigned/revoked-device work enters a protected recovery/review route, not automatic acceptance or silent deletion. Foreground retry must work when the OS delays background jobs. Cache cleanup must never remove pending evidence; logout and multi-user access follow a tested protected-queue policy.

## WF-09 — Identity, grants and assurance

Account creation → contact/channel verification if required → evidence-based identity assessment → scoped active account. These dimensions remain separate from land rights. Privileged use requires MFA and explicit grants; secure recovery cannot self-grant approval rights.

Grant creation/change requires independent review, scope, effective interval and audit. Suspend/revoke sessions and grants with a measured online propagation bound. Critical protected writes check current authority at execution. Offline devices detect revocation on reconnect, while local protection limits access before then. A disabled identity cannot bypass this boundary through a cached notification link.

## WF-10 — Document intake and integrity

UPLOADING → QUARANTINED → VALIDATING → AVAILABLE or REJECTED; later detected corruption marks the version unavailable for trusted release and raises an incident. Failed/incomplete objects must not satisfy a required-evidence check.

Validate type/content, size/quota and malware policy; hash accepted bytes and finalize their object-version/record link with recoverable orphan handling. Replacements create new versions. Authorization and integrity checks precede critical release. Retention/legal-hold actions follow LV-07; preserve evidence of disposition without permanently retaining every personal byte by assumption.

## WF-11 — Anchoring and reconciliation

PENDING → SUBMITTED → CONFIRMED; failures branch to RETRY_REQUIRED, RECONCILIATION_REQUIRED or REJECTED. A timeout after submission is ambiguous, not proof of failure.

Persist the approved event and follow-up intent atomically with the operational event. Submit only a permitted versioned commitment. Check ledger validation/commit status and matching event/version/hash before marking CONFIRMED. Reconcile uncertain outcomes using stable identities before retrying. Prevent duplicate logical event effects on both sides. A conflicting existing hash raises investigation, never overwrites the original proof.

Retry authority permits resubmitting the same approved intent, not editing its content. Exhausted or permanently rejected events remain visible for resolution; no administrator can mark them confirmed without evidence. Keep dependent certificate publication blocked when required proof is unresolved.

## WF-12 — Configuration, notification, reports and operations

Configuration follows DRAFT → REVIEWED → ACTIVE → RETIRED with effective version and explicit case-migration policy. Notifications follow PENDING → SENT/DELIVERED where provider evidence supports it, or RETRY_REQUIRED/FAILED; queued is not delivered. Recipient policy is checked at delivery, and failure cannot change the registry outcome.

Reports follow REQUESTED → PROCESSING → READY/FAILED; results are bounded, scoped and access-controlled at retrieval. Operations include alert triage, investigation, authorized repair and recovery evidence. A service-health dashboard cannot declare legal or certificate validity merely because dependencies are reachable.

These requirements stop at behavior and guards. Phase 2 defines component interactions, contracts, state representation and failure-recovery architecture; Phase 3 defines corresponding constraints and migrations.
