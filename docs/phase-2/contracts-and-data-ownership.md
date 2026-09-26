# Interface contracts, state and data ownership

Phase 2, version 1.0, 2026-09-22. [Package index](README.md). Decisions: ADR-002–ADR-009. These are proposed v1 contract designs for later OpenAPI/schema work; no endpoints or migrations are implemented. Phase 1 IF-01–IF-11 remain the traceable logical boundaries.

## Common REST and command envelope

Use `/api/v1` for registry resources. Keep authentication protocols at the configured Keycloak discovery endpoints; any web `/auth` routes are browser session orchestration, not a replacement password grant. Resource families are applications, parcels, surveys, parties/ownership, transfers, restrictions/encumbrances, disputes, documents, certificates/verifications, maps, notifications, reports and administration.

| Contract | Fields / semantics |
| --- | --- |
| Successful read | `success`, typed `data`, `correlationId`; permitted version/ETag and current-state observation time |
| Paginated read | Above plus bounded `pageInfo` containing opaque next cursor and limit; stable ordering and authorization scope; no total count when it leaks forbidden records |
| Material command | Authenticated caller context derived server-side; `operationId`, action, target reference, expected record/related versions, policy version, evidence manifest reference, reason and permitted effective-time evidence |
| Synchronous completion | Committed result reference/version and separate legal/certificate/anchor state; HTTP success never implies all async work is finished |
| Asynchronous acceptance | HTTP 202 plus scoped operation/status reference and polling guidance; accepted means durable intent, not legal approval or issued certificate |
| Error | `success: false`, `error.code`, safe `error.message`, `correlationId`, optional permitted field errors/retryability; no raw exception or private state |

Use 401 for missing/invalid authentication; 403 for a permitted-to-disclose denial; consistent 404/not-disclosed behavior where existence is private; 409 for stale state, changed idempotency payload or policy conflict; 422 for invalid submitted data; 413 for oversized uploads; 429 with retry guidance for limits; 503 for dependency unavailability. A known revoked certificate lookup can be an HTTP-successful verification response with a revoked lifecycle; transport status and domain validity are different.

Require expected-version preconditions for material changes, returning an actionable conflict and only permitted current context. Requests cannot supply trusted role, approver, jurisdiction or audit timestamps. Validate/generate correlation IDs at ingress and propagate safely without treating them as authorization or idempotency identity.

Define idempotency by authenticated principal, action/target, immutable operation ID and canonical semantic payload digest. A same-ID/same-content retry returns the original authorized outcome; a changed payload conflicts. Authenticate and authorize receipt access before returning it. Retain official command identities/outcomes as long as the associated registry history requires; an expiring generic HTTP cache must not allow a second transfer. Survey operation retention must cover maximum offline/retry and evidence retention policies.

## Contract groups and payload ownership

| IF | Producers / consumers | Required contract fields and rules | Owning component |
| --- | --- | --- | --- |
| IF-01 | Web/mobile ↔ API | Typed resource snapshots, command envelope, expected versions, safe errors, bounded cursor views and supported contract version | CMP-01 plus target domain |
| IF-02 | Browser session/mobile/API ↔ IAM | Valid issuer/subject/audience/session, assurance evidence, authentication observation and registry grant version; never client-supplied privilege | CMP-01 |
| IF-03 | Use cases ↔ operational storage | Unit-of-work boundary, immutable decision/evidence versions, current pointers, temporal validity, locks, audit/outbox atomicity | Each domain via repositories |
| IF-04 | Uploads/workers ↔ object store/scanner | Upload ID, allowed content/size, versioned destination, chunk/whole checksum, scan result/version, immutable object ID/version and finalization receipt | CMP-07 |
| IF-05 | Proof worker ↔ Fabric adapter | Approved event/envelope schema, commitment, logical event/attempt IDs, organization, predecessor, validated receipt or uncertain status | CMP-09 |
| IF-06 | Mobile ↔ sync | Device/assignment scope, operation/base version, signed manifest, resumable uploads, per-item receipt/conflict and scoped delta cursor | CMP-04 |
| IF-07 | Map clients/GIS ↔ reference data | CRS/axes/units, layer/version/provenance, permitted bounds/precision, viewport budget, offline license and pack integrity | CMP-03/04 |
| IF-08 | Certificate worker ↔ signer | Issuance/rights version, approved template digest, exact signing input and key/policy reference, finalized signature/trust evidence | CMP-08 |
| IF-09 | Notification worker ↔ provider | Delivery ID, minimal template/context, approved recipient/channel, preference version, provider attempt/receipt | CMP-11 |
| IF-10 | Case review ↔ external/manual evidence | Source authority, evidence version, observed/effective interval, validity/freshness, reviewer and applicable fallback policy | CMP-02/05/06 |
| IF-11 | Operations ↔ telemetry/recovery | Environment/release/schema identifiers, redacted signals, manifest/object/key/ledger checkpoints, operator and recovery result | CMP-10/12 |

Large files use scoped multipart/resumable upload sessions where the chosen object service supports them; all alternative implementations must retain this contract. A storage ETag is not assumed to be a SHA-256 document fingerprint. Do not place names/identity numbers in bucket/object paths. Download authorization binds immutable object version and resource policy; critical documents use controlled verified release rather than a long-lived public/presigned link that bypasses revocation checks.

## Independent state axes

| Aggregate / axis | States and invariant |
| --- | --- |
| Application review | Phase 1 DRAFT, SUBMITTED, review/survey/document/notice/objection/correction states, AWAITING_APPROVAL, APPROVED, REGISTERED and authorized rejection/cancellation/suspension; REGISTERED application history is not reset |
| Official record legal effect | Recorded decision, pending effect if required, effective, or authorized correction/suspension/reversal reference; exact policy under LV-06, no assumed legal equivalence to ledger confirmation |
| Survey local sync | LOCAL_DRAFT, QUEUED, UPLOADING, SERVER_VALIDATING, ACCEPTED, PARTIAL, RETRY_REQUIRED, CONFLICT, AUTHORIZATION_REQUIRED |
| Survey professional review | Assigned/in-progress/submitted/under-review/accepted/correction/rejected; server upload ACK is not professional acceptance |
| Document availability | UPLOADING, QUARANTINED, VALIDATING, AVAILABLE, REJECTED and incident-held version; source history preserved |
| Certificate preparation | AUTHORIZED, PREPARING, PENDING_PROOF, ready-for-publication result or failed/retry state; no public claim of issued validity during preparation |
| Issued certificate lifecycle | VALID, SUSPENDED, REVOKED, SUPERSEDED; terminal revocation/supersession cannot be undone; suspension reinstatement is a new authorized event |
| Certificate publication | Withheld until required evidence/lifecycle proofs and current guards pass; retain released-at history separately from present release eligibility |
| Proof processing | PENDING, SUBMITTED, CONFIRMED, RETRY_REQUIRED, RECONCILIATION_REQUIRED, REJECTED; submission is not confirmation |
| Verification confidence | Verified against current permitted evidence, pending proof, unavailable/stale evidence or invalid integrity; known adverse lifecycle status retained |
| Restriction/dispute | Active legal/eligibility hold is distinct from a complaint, assessment and resolution; effect/release authority is explicit |

No single `status` column should conflate these axes. Phase 3 will choose normalized/typed representation and constraints. A completed transfer supersedes affected issued certificates even while replacement preparation is pending. A verified proof for an old certificate does not make that certificate current.

## Event envelope and vocabulary

Internal durable events include unique event ID, semantic name/version, aggregate reference/version, immutable record/evidence snapshot references, policy version, actor/delegation evidence reference, server recorded time, causation/correlation and recipient/job dependencies. Sensitive event context remains in the protected operational store. A separately validated ledger projection contains only the fields approved in the blockchain architecture.

Choose these canonical semantic names for new implementation, retaining the master vocabulary where specified:

| Event | Owner / important consumer |
| --- | --- |
| ApplicationSubmitted, ApplicationApproved | CMP-02 → audit, review jobs and notifications |
| SurveyCompleted | CMP-04 → review pipeline; means submitted complete evidence, not automatic survey acceptance |
| ParcelRegistered, OwnershipRegistered | CMP-03/05 → proof intent and eligible issuance |
| OwnershipTransferred | CMP-05 → proof, affected certificate supersession and replacement preparation |
| CertificateIssued, CertificateRevoked, CertificateSuperseded | CMP-08 → proof/lifecycle reconciliation and permitted notifications |
| CertificateEvidencePrepared | CMP-08 → proof of finalized authorized bytes; technical preparation only, not issuance or public release |
| CertificateSuspended, CertificateReinstated | CMP-08 → proof/lifecycle audit; subject to validated policy |
| EncumbranceRegistered, EncumbranceReleased | CMP-06 → eligible selected proof and notifications; exact affected-right scope retained |
| DisputeOpened, DisputeResolved | CMP-06 → internal audit/referral; only privacy-approved selected ledger projection |
| DocumentHashAnchored | CMP-09 → confirmed proof notification/reference; emitted only after validated commit, not recursively enqueued for anchoring |

Rename mapping is explicit: prior draft `CertificateSuperseeded` maps to `CertificateSuperseded`; `EncumbranceDischarged` maps to the master semantic `EncumbranceReleased`, retaining discharge as a release reason where appropriate. No runtime or ledger events exist here, so there is no present migration. If legacy external data later uses these aliases, an explicit versioned ingestion mapping and audit must preserve the original value. Do not retroactively change signed/hashed payload names.

Use an explicit acyclic issuance sequence:

1. Freeze authorized signed document bytes and the evidence preimage. Confirm the `CertificateEvidencePrepared` commitment through ProofRegistry and all required predecessor rights proofs. This technical event does not create an issued certificate.
2. In a guarded parcel/issuance transaction, recheck rights, authority, signature/integrity and those confirmed prerequisites. Record the operational issued lifecycle, append `CertificateIssued` and its outbox intent, and keep publication withheld. An issued record and permission to release it are separate fields. The legal meaning/timing of issuance remains subject to LV-06.
3. Confirm the `CertificateIssued` event through CertificateLifecycle. Re-lock and recheck the current rights, authority, lifecycle and proof set before marking the artifact publishable. This publication marker does not emit a second `CertificateIssued`. Notifications and issued downloads wait for this marker.

A transfer before step 2 invalidates preparation; after step 2 it supersedes the affected issued record even if unpublished. Its ledger lifecycle event follows the issuance event in the certificate proof stream. A delayed issuance receipt cannot override that adverse operational state. While release is withheld, verification reports pending or the known adverse lifecycle, never fully verified validity. Revocation, supersession and suspension take operational effect immediately; a reinstatement can return fully verified validity only after its new required proof confirms. Phase 4 must exercise this dependency graph, including every crash/race boundary. See [ADR-008](../adr/phase-2-decisions.md#adr-008--certificate-issuance-and-publication).

## Data ownership for Phase 3

Model immutable snapshots/versions and explicit current pointers, not destructive updates to historical facts. Distinguish valid/effective interval from server recording interval. Use full internal UUIDs and separate official numbers/opaque ledger references. Represent parties and their capacity independently of authentication. OwnershipInterest belongs to a rights set with a tenure-dependent fraction model; do not sum all rights on a parcel to 100%.

Required persistence concepts include scoped grant versions and revocation state; policy/evidence/approval versions; original and accepted spatial data; parcel coordination root; rights lineage; holds and external-evidence freshness; document/upload/scan manifests; issuance and lifecycle; immutable proof preimages/nonces and receipts; outbox/job leases and command deduplication; audit and recovery checkpoints; sync cursors/receipts/conflicts. These are logical responsibilities, not new approved table names.

## Verification evidence and contract evolution

Use typed OpenAPI schemas and generated TypeScript clients when implementation begins; server-side validation remains authoritative. Additive compatible fields may extend a version; removed fields, changed legal/event semantics, changed canonicalization or sync behavior require a new version and supported migration window. Persist original signed bytes/schema versions. Old queued mobile work must receive a supported upgrade/recovery response, never silent reinterpretation.

Public responses compose an allowlisted view from current operational lifecycle/rights and eligible immutable proof evidence. Include safe observation/freshness context and no private fingerprints or ledger actor data unless specifically approved. Ordinary reads and public status do not query the ledger per request; reconciliation supplies proof confidence without overriding current revocation state. Test contracts through AC-01–AC-36 and the specific failure paths in each architecture view.
