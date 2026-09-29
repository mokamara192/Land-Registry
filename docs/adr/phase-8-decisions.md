# Phase 8 registration decisions

2026-09-27. User authorized Phase 8 Land Registration. ADR-001–ADR-028 remain the baseline. Implementation and synthetic development validation are complete; no institutional policy is approved by these decisions.

## ADR-029 — Versioned registration orchestration

Use the existing cases/applications/application_versions, tasks, notices, objections, decisions, surveys, boundaries and rights entities. Add a private registration coordination root linking one case to its provisional parcel and applicant account, immutable submission details, review/objection-resolution records, policy profiles and command receipts. Document these additions separately from the frozen Phase 3 catalogue. Every material submission creates a new immutable application version; review and approval bind that exact version. Corrections invalidate downstream checks. Registered applications remain terminal.

Implement assisted intake, applicant submission, review/survey assignment, independent survey review, document/evidence review, policy-controlled notice and objection handling, correction, readiness, independent approval, registration, rejection/withdrawal and suspension/resumption. Case history, audit, receipts and private follow-up jobs commit together. Use explicit request schemas and exact state/version preconditions. Unknown required policy blocks submission/final progression, while authorized draft capture can continue.

Migration impact: reviewed forward migrations 0009–0011 and separately catalogued tables, guarded workflow functions and a NOLOGIN registration function owner. Do not rewrite applied 0001–0008. Extend Phase 7's linked-parcel guard before case creation is enabled. Existing links permanently block informal preparation edits; further change is through the case's versioned evidence workflow. No destructive downgrade.

## ADR-030 — Explicit development policy and evidence gates

Every registration mutation retains the existing development/test context-key and fresh live MFA gates. Registration profiles are immutable, deployment-controlled, SYNTHETIC_ONLY engineering fixtures; normal development migration seeds no profile, legal rule, person, grant or evidence. Profiles explicitly select supported tenure/interest models, projected analysis/storage CRS, control/transformation references, accuracy, evidence freshness, notice requirements and recording/effect behavior. No notice duration, cadastral SRID, numbering rule or legal effect is inferred for Sierra Leone. Those choices remain LEGAL VALIDATION REQUIRED.

Consume exact existing immutable evidence and professional survey versions. Check sealed manifests/collections, latest availability/integrity/type/malware/hold observations, required current external checks, attributed signature/device references, source points, geometry equivalence, current qualified authority and independent canonical humans. Metadata checks and synthetic fixtures are not cryptographic object-provider/signature verification. Real provider custody/byte verification, survey qualification/control evidence and institutional acceptance remain explicit production gates; no API may supply a trusted “verified” boolean or remove the development gate.

New sealed role revision 3 adds explicit registration powers without expanding existing grants. Applicant access is bound to the attributed active account/canonical person, while assisted staff and reviewers need current scope. Approval compares canonical Person identities across preparation, submission, document review and survey capture/review. Clients cannot select their own legal authority, trusted audit time or effective date.

## ADR-031 — Atomic registration and deferred external outcomes

Final registration takes the global transaction advisory mutex `dlrbvp:cadastral:accepted:v1`, then ordered principal, parcel and case/survey locks. Re-read a fresh complete accepted-boundary candidate set in the profile's approved common analysis frame; fail closed on missing/unsupported transformations or timeouts. The Phase 7 bounded preview is never final clearance. Register one parcel per command and check all current candidates across jurisdictions. A future batch writer must also validate every intra-batch pair under the same mutex. Recheck current evidence, approval, restrictions, expected versions and policy after lock waits.

Within the development profile only, allocate an unmistakably synthetic stable official reference, append accepted boundary and complete sealed holder snapshots, and retain separate recorded/operative rights pointers and effect events. Preserve fractional rational arithmetic without rounded sums or parcel-wide percentage assumptions. Real numbering and legal-effect activation require a future reviewed institutional migration.

Append ParcelRegistered and OwnershipRegistered with durable proof-preparation, certificate-eligibility and notification handoff jobs. These jobs do not claim Fabric confirmation, issued certificates or delivered notifications. Implementing their external consumers belongs to the already sequenced later phases. Keep proof/private preimage generation and lifecycle publication rules unchanged; never send raw file hashes or personal data to Fabric. Public disclosure, transfers, later client UIs and offline survey intake are outside this phase.

Validation follow-up: 0009 was preserved after its first retained test application. Forward 0010 qualifies an ambiguous task-column reference; 0011 adds schema visibility for the already read-only proof-stream link guard. Neither expands runtime role membership or grants proof writes. The complete 133-test suite and live Keycloak/HTTP registration workflow passed; see the Phase 8 validation record for remaining gates.
