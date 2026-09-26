# Entity relationships and master concept mapping

Version 1.0, 2026-09-23. [Package index](README.md). Physical names are first selected here; they do not rename an existing implementation. Master concepts remain recognizable through the explicit mapping below. Compound entities are normalized into roots, versions and relationships, and simple specializations share a kind discriminator.

## All master concepts

| Master concept | Physical representation | Cardinality / interpretation |
| --- | --- | --- |
| User | iam.users | An external issuer/subject maps to one account; HUMAN/SERVICE is explicit. Several accounts may refer to one verified Person. |
| Person | party.parties + party.persons + party.party_versions | One PERSON subtype per party; private identity history lives in manifests. |
| Organization | party.parties + party.organizations | One ORGANIZATION subtype; capacity evidence remains separate. |
| Role | iam.roles + iam.role_permissions | Immutable revision of a role template, not a legal mandate. |
| Permission | iam.permissions + iam.grants/grant_versions | Direct current capability plus concrete scope and authority evidence. |
| District | ref.administrative_units | kind DISTRICT; parent is absent under the proposed hierarchy. |
| Chiefdom | ref.administrative_units | kind CHIEFDOM with validated parent District; no official codes seeded. |
| Community | ref.administrative_units / party.parties | Geographic community and legal collective party are distinct identities; COMMUNITY kind in each context. |
| Address | party.addresses | Private address evidence belongs to an exact party revision. |
| Parcel | registry.parcels | Stable coordination root and never-reused official number. |
| ParcelBoundary | gis.boundary_versions | Many immutable accepted revisions, at most one current pointer per parcel. |
| Survey | field.surveys + field.survey_versions | Assigned work and immutable complete submissions; acceptance is separate. |
| SurveyPoint | field.survey_points | Ordered raw observations with original axes/units/time/accuracy. |
| SurveyDocument | field.survey_documents | Many-to-many exact survey revision/document revision links. |
| LandRegistrationApplication | workflow.applications + application_versions | One registration subtype per case; multiple submitted/draft snapshots. |
| LandRight | registry.land_rights + right_versions | One stable right-set per parcel/right identity, many immutable revisions. |
| OwnershipInterest | registry.ownership_interests | Many holders/capacities per right revision, with optional exact fractions. |
| OwnershipHistory | registry.right_versions + right_effect_events | Reconstruct recorded and operative history from immutable snapshots and correction/effect events. |
| LandTenureType | ref.tenure_types | Versioned classification activated only through validated policy. |
| LandUseType | ref.land_use_types | Independent versioned land-use classification. |
| Transfer | workflow.transfers + transfer_lines | One transfer case can atomically affect several rights/parcels. |
| Sale | workflow.transfers | transfer_kind SALE; consideration/consent evidence stays private; no marketplace module. |
| Lease | registry.land_rights | right_kind LEASE; terms are in the versioned legal evidence. Full lease administration is deferred. |
| Mortgage | registry.restrictions | kind MORTGAGE; minimum hold/release semantics now, servicing/financial detail remains later scope. |
| Encumbrance | registry.restrictions + restriction_versions | kind ENCUMBRANCE or a more specific validated kind; scope is parcel or affected right. |
| Restriction | registry.restrictions + restriction_versions | Shared parent parcel lock prevents insertion/release races with transfers. |
| Caveat | registry.restrictions | kind CAVEAT; legal effect and release authority are policy, not a hard-coded assumption. |
| Certificate | registry.certificates + certificate_rights + certificate_lifecycle_events | One parcel per certificate and one or more exact covered rights versions. |
| Document | evidence.documents + document_versions | Stable identity, immutable object versions and separately observed availability. |
| DocumentHash | evidence.document_versions.sha256 | Raw exact byte fingerprint; deliberately separate from proof.events.commitment. |
| VerificationRecord | registry.verification_records | Minimal observed result with policy/freshness and approved retention. |
| Dispute | workflow.disputes | One typed case root; complaint intake does not itself create a hold. |
| DisputeParty | workflow.dispute_parties | Attributed legal parties/capacities linked to the dispute. |
| DisputeEvidence | workflow.dispute_evidence | Exact document versions, access controlled through the case. |
| DisputeDecision | workflow.decisions | Decision of the dispute case; hold release is a separately scoped authorized action. |
| PublicNotice | workflow.public_notices | Approved content/publication evidence plus legally supplied interval. |
| Objection | workflow.objections | Case and optional notice association; receipt time cannot be replaced by device claims. |
| Approval | workflow.decisions | Independent named human approver, exact evidence and mandate/assurance observations. |
| WorkflowTask | workflow.tasks + case_events | Current assignment plus immutable assignment/transition history. |
| Notification | ops.notifications + notification_preferences + jobs/job_attempts | Minimal recipient view; channel delivery attempts are durable jobs. |
| AuditLog | ops.audit_entries + audit_checkpoints | Append-only records and independently protected checkpoint evidence. |
| BlockchainTransaction | proof.attempts | Many physical attempts for one logical proof, including invalid/uncertain outcomes. |
| BlockchainEvent | ops.domain_events + proof.events | Internal event versus approved minimized, ordered immutable commitment. |
| DigitalSignature | evidence.signatures | Exact signing input and signature/trust evidence; private keys are external. |
| Institution | party.institutions | An organization's evidenced capacity; it does not confer registry powers. |
| Payment where applicable | workflow.external_checks | kind PAYMENT records source/verification evidence; payment processing, fees and balances are not invented. |

## Identity, evidence and cases

```mermaid
erDiagram
    PARTIES ||--o{ PARTY_VERSIONS : snapshots
    PARTIES ||--o| PERSONS : person_subtype
    PARTIES ||--o| ORGANIZATIONS : organization_subtype
    PERSONS o|--o{ USERS : verified_mapping
    USERS ||--o{ GRANTS : receives
    GRANTS ||--o{ GRANT_VERSIONS : revisions
    PERMISSIONS ||--o{ GRANT_VERSIONS : capability
    CASES ||--o{ CASE_PARTIES : attributes
    PARTIES ||--o{ CASE_PARTIES : participates
    CASES ||--o| APPLICATIONS : registration_subtype
    APPLICATIONS ||--o{ APPLICATION_VERSIONS : preserves
    CASES ||--o{ DECISIONS : authorized_actions
    POLICY_VERSIONS ||--o{ DECISIONS : governs
    MANIFESTS ||--o{ DECISIONS : exact_evidence
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    MANIFESTS ||--o{ MANIFEST_ITEMS : contains
    DOCUMENT_VERSIONS ||--o{ MANIFEST_ITEMS : referenced_bytes
    MANIFESTS ||--o{ SIGNATURES : signed_input
```

A case root is a coordination/authorization boundary, not a universal CRUD record. REGISTRATION/TRANSFER/DISPUTE typed rows must match case.kind; other kinds may use the root plus their owning module's records. The service and required deferred subtype checks enforce kind consistency and complete typed rows. An IAM account-to-Person mapping must be verified; matching names are insufficient.

Every accepted manifest/version collection is sealed as one unit. Row immutability does not by itself prevent a later inserted manifest item or holder; collection sealing is an explicit enforcement obligation.

## Parcels, rights, surveys and transactions

```mermaid
erDiagram
    PARCELS ||--o{ BOUNDARY_VERSIONS : history
    SURVEYS ||--o{ SURVEY_VERSIONS : submissions
    SURVEY_VERSIONS ||--o{ SURVEY_POINTS : observations
    SURVEY_VERSIONS ||--o{ BOUNDARY_VERSIONS : accepted_source
    PARCELS ||--o{ LAND_RIGHTS : permits_multiple_rights
    LAND_RIGHTS ||--o{ RIGHT_VERSIONS : snapshots
    RIGHT_VERSIONS ||--o{ OWNERSHIP_INTERESTS : holders
    PARTIES ||--o{ OWNERSHIP_INTERESTS : owns_interest
    RIGHT_VERSIONS ||--o{ RIGHT_EFFECT_EVENTS : recording_and_effect
    TRANSFERS ||--o{ TRANSFER_LINES : atomic_scope
    LAND_RIGHTS ||--o{ TRANSFER_LINES : changes
    PARCELS ||--o{ RESTRICTIONS : coordinated_holds
    RESTRICTIONS ||--o{ RESTRICTION_VERSIONS : assessment_and_release
    PARCELS ||--o{ CERTIFICATES : issuance
    CERTIFICATES ||--o{ CERTIFICATE_RIGHTS : exact_coverage
    RIGHT_VERSIONS ||--o{ CERTIFICATE_RIGHTS : covered_snapshot
```

Each LandRight is attached to one parcel. An instrument affecting several parcels uses related rights and shared case/evidence, with all affected roots locked in stable order. There is no unique parcel-to-owner constraint and no parcel-wide percentage total. A right revision contains the full holder set, so a partial transfer explicitly carries forward unaffected interests. Split/merge uses new parcel identities and authorized lineage, never overwrites the prior boundary or reuses an official number.

A rights root has a record_head_id for the latest accepted recorded snapshot and an operative_version_id for the policy-established operative snapshot. Pending legal effect can leave the earlier operative pointer in place while preventing conflicting completion under the recorded pending case. Promotion is a new guarded effect event, not an inferred consequence of a Fabric receipt. Historical queries use both server recording time and authorized effective-time events; do not derive legal intervals solely by sorting device timestamps.

## Certificate publication and proofs

```mermaid
erDiagram
    CERTIFICATES ||--o{ CERTIFICATE_LIFECYCLE_EVENTS : preserves
    CERTIFICATES ||--o{ CERTIFICATE_PROOF_REQUIREMENTS : requires
    PROOF_EVENTS ||--o{ CERTIFICATE_PROOF_REQUIREMENTS : prerequisite
    DOMAIN_EVENTS ||--o| PROOF_EVENTS : selected_projection
    PROOF_STREAMS ||--o{ PROOF_EVENTS : orders
    PROOF_EVENTS ||--o{ PROOF_ATTEMPTS : retries
    PROOF_EVENTS ||--o| PROOF_CONFIRMATIONS : validated_effect
    PROOF_EVENTS ||--o| PROOF_PROCESSING : current_confidence
    DOMAIN_EVENTS ||--o{ JOBS : durable_consumers
    JOBS ||--o{ JOB_ATTEMPTS : execution_history
```

For preparation, confirm CertificateEvidencePrepared and rights prerequisites. Then append the guarded CertificateIssued lifecycle/event with publication withheld. Confirm that issuance event and recheck current authority/rights/evidence before recording published_at. The historical publication timestamp never overrides a later adverse lifecycle or stale confidence. No self-referential “proof of publication before publication” dependency is introduced.

A proof stream has exactly one concrete aggregate FK. Cross-stream dependencies are a DAG; per-stream predecessors must be the immediately preceding event. A confirmation references the same event/attempt and commitment by composite FKs. Cryptographic peer authentication and freshness still require the reconciliation service.

## Current pointers and history

Composite FKs pair parent ID with version/event ID so a parcel, grant, right, document or certificate cannot point to another parent's history. Circular root/version pointers are the only deferrable design FKs; roots begin with null pointers and acquire complete approved versions in one transaction. Draft roots may have no accepted child. Services must enforce the stronger state-specific minimum cardinalities before official transitions.

The [data dictionary](data-dictionary.md) and [schema SQL](schema-design.sql) are authoritative for physical names, nullability and constraints. These ERDs omit auxiliary fields and some technical tables to keep relationships readable.
