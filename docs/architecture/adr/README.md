# Architecture Decision Records

Every architectural decision that constrains future work is recorded here. Format:
context, decision, consequences, alternatives considered.

Rules:
- Any change to the mandated technology stack, mobile architecture, API conventions,
  database naming, blockchain model, repository layout or authentication model requires a
  new ADR **before** implementation.
- ADRs are immutable once accepted. A reversal is a new ADR that supersedes the old one.
- Numbering is sequential and never reused.

An accepted ADR may carry an **Amendments** section when an approver directs a
correction. The amendment records the previous value, the new value and the reason, so the
history stays visible rather than being quietly rewritten. ADR-0002 carries one.

| ADR | Title | Status |
|---|---|---|
| [0001](ADR-0001-single-react-native-app.md) | One shared React Native app for Android and iOS | Accepted |
| [0002](ADR-0002-postgis-geometry-and-crs.md) | PostGIS geometry storage and CRS strategy | Accepted |
| [0003](ADR-0003-fabric-topology-and-anchoring.md) | Hyperledger Fabric topology and hash-only anchoring | Accepted |
| [0004](ADR-0004-mobile-offline-persistence.md) | Encrypted SQLite (SQLCipher via OP-SQLite) for offline survey data | Accepted |
| [0005](ADR-0005-authentication-model.md) | Keycloak OIDC with web BFF session and mobile PKCE | Accepted |
| [0006](ADR-0006-modular-monolith-api.md) | Modular monolith API instead of microservices | Accepted |
| [0007](ADR-0007-certificate-generation-and-hashing.md) | Certificate rendering and canonical record hashing | Accepted |
| [0008](ADR-0008-monorepo-layout.md) | Monorepo layout and tooling | Accepted |
| [0009](ADR-0009-national-cadastral-crs-strategy.md) | National cadastral CRS strategy (follow-up requirement) | Open — deferred beyond PR1 |
| [0010](ADR-0010-public-verification-data-minimisation.md) | Public verification data minimisation and owner-name masking | Accepted |
| [0011](ADR-0011-android-first-device-validation.md) | Android-first device validation with maintained iOS parity | Accepted |
| [0012](ADR-0012-object-storage.md) | S3-compatible object storage: SeaweedFS replaces MinIO | Accepted (amended: version/digest pinning + S3 compatibility gate) |
| [0013](ADR-0013-keycloak-realm-provisioning.md) | Keycloak realm provisioning: import creates, reconciliation configures | Accepted — idempotency re-verified at the PR1-M2 final sweep |
| [0014](ADR-0014-review-workflow-history-and-audit.md) | Review workflow history in `application_events`, domain audit in `audit_events` | Accepted (with the PR1-M6 registration boundaries) |
| [0015](ADR-0015-fabric-gateway-adapter.md) | Internal Fabric Gateway adapter, chaincode-as-a-service and pinned Fabric stack | Accepted (Option A, with the PR1-M7 adapter boundaries) |
| [0016](ADR-0016-prototype-certificates.md) | Prototype certificates: lifecycle, numbering, QR reference, ledger commitment and public verification | Accepted (PR1-M8, with the approved S-10 amendment) |
| [0017](ADR-0017-ownership-transfer.md) | Prototype ownership transfer, history preservation and certificate supersession | Accepted (PR1-M9, with the approved S-11 narrowing) |
| [0018](ADR-0018-pr2-authorization-model.md) | PR2 authorization model: six roles, permission catalogue and database-held grants | **Accepted** (PR2-M1 start, with acceptance clarifications) |
| [0019](ADR-0019-organizations-and-jurisdiction-scoping.md) | Organizations, memberships and server-side jurisdiction scoping | **Accepted** (PR2-M1 start, with acceptance clarifications) |
| [0020](ADR-0020-parties-and-landholding-groups.md) | Parties, landholding groups and duplicate-party review | **Accepted** (PR2-M2 start, within its acceptance boundaries); duplicate review still **Proposed** (PR2-M9) |
| [0021](ADR-0021-rights-interests-restrictions-register.md) | Rights, interests and restrictions register | **Accepted — Option A** (PR2-M2 start, with acceptance clarifications) |
| [0022](ADR-0022-parcel-lifecycle-survey-qa-boundary-versions.md) | Parcel lifecycle, survey QA gate and parcel boundary versions | **Accepted — Option A** (owner decision package 2026-10-28, with acceptance clarifications; PR2-M3 implementation authorized 2026-10-28, increment 1 implements C-4 and C-5). Applying boundary corrections to registered parcels is not accepted for PR2-M3 (needs PR2-M4 maker-checker and PR2-M10 `BOUNDARY_VERSIONED`). Implementation log L-1 … L-8 accepted with the owner's closure of PR2-M3 (2026-11-02), L-9 on 2026-10-31; OI-3 and OI-7 resolved by the PR2-M4 decision package (2026-11-02); OI-2 stays a hard deferral |
| [0023](ADR-0023-workflow-engine-tasks-sla-maker-checker.md) | Central workflow engine, cases, tasks, SLA and maker-checker | **Accepted** (PR2-M4 decision package, 2026-11-02, with clarifications A-1 … A-19 and P-1 … P-9) |
| [0024](ADR-0024-notice-objections-disputes-eligibility.md) | Public notice, objections, disputes and transaction eligibility | **Proposed** (PR2-M0; needed by PR2-M5) |
| [0025](ADR-0025-fees-payments-valuation.md) | Provider-neutral fees, payments, receipts and prototype valuation | **Proposed** (PR2-M0; needed by PR2-M6) |
| [0026](ADR-0026-document-management-v2.md) | Document management v2: case documents, verification records and sensitivity | **Accepted** for PR2-M4 (2026-11-02; storage narrowed to the DOCUMENTS bucket, prefix `case_documents/`) |
| [0027](ADR-0027-notifications-and-integration-gateway.md) | Notification engine and external integration gateway | **Partially accepted** (2026-11-02: in-app notification outbox for PR2-M4); templates, e-mail/SMS channels and the gateway still **Proposed** (PR2-M7, PR2-M9) |
| [0028](ADR-0028-blockchain-v2-and-verification-v2.md) | Blockchain v2 canonical events, verification v2 and authorized external verification | **Proposed** (PR2-M0; needed by PR2-M9, PR2-M10) |
| [0029](ADR-0029-audit-v2-and-unified-timeline.md) | Audit v2 context and the unified parcel/case timeline | **Partially accepted** (PR2-M1: audit context columns, append-only rule, scoped audit read API; PR2-M2: group / right / restriction audit slice; PR2-M3: increment-1 `SURVEY_QA` slice and increment-2 resurvey / boundary-proposal / field-evidence slice; PR2-M4: staff timeline read model and `case_id`); citizen timeline and export still **Proposed** (PR2-M7, PR2-M8) |
| [0030](ADR-0030-transfer-v2.md) | Transfer v2: recipient response, eligibility, payment and maker-checker | **Partially accepted** (2026-11-02: maker-checker part, `APPROVAL_PENDING` and `transfer.sensitive`); recipient response, eligibility and payment still **Proposed** (PR2-M5, PR2-M6, PR2-M7) |

ADRs 0018–0030 are planning records from PR2-M0. ADR-0018, ADR-0019 and the PR2-M1 part
of ADR-0029 were accepted at the start of PR2-M1; ADR-0020, ADR-0021 (Option A) and the
PR2-M2 audit slice of ADR-0029 were accepted at the start of PR2-M2; ADR-0022 (Option A,
with the PR2-M3 acceptance clarifications) was accepted on owner approval of the PR2-M3
decision package; PR2-M3 implementation was then authorized (2026-10-28). On 2026-11-02 the
owner closed PR2-M3 and accepted the PR2-M4 decision package: ADR-0023 and ADR-0026, and
the PR2-M4 parts of ADR-0027, ADR-0029 and ADR-0030. The other ADRs and parts remain
Proposed and must be accepted before the milestone that needs them. Locked decisions in
`AGENTS.md` §3 are unchanged by them.

### Recorded limitations (not ADRs)

Accepted constraints that are not architectural decisions but must not be forgotten:

| Record | Summary |
|---|---|
| [`SESSION-STORE.md`](../../security/SESSION-STORE.md) | **PR1 LIMITATION:** the web session store is process-local memory, valid only for the single-process prototype deployment. Multi-instance deployment requires a shared server-side store, and replacing it needs an ADR first |
| [`PLATFORM-VALIDATION.md`](../../../apps/mobile/docs/PLATFORM-VALIDATION.md) | Android and iOS physical/native build validation **PENDING** (`ANDROID NATIVE FIELD VALIDATION PENDING`, `IOS DEVICE VALIDATION PENDING`), non-blocking for M2–M5 under ADR-0011 |
| [`PR1-M5-WORKFLOW.md`](../../prototype/PR1-M5-WORKFLOW.md) | **PR1-M5 LIMITATION:** live in-app camera capture is deferred. VisionCamera 5 pulls the Nitro native stack, which could not be validated on both platforms and broke the Metro bundle; the photo surface takes a durable local file URI and the server verifies the bytes. Adding a camera dependency later needs two-platform validation under ADR-0011 |
