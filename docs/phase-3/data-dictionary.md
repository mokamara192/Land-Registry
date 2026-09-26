# PostgreSQL data dictionary

Version 1.0, 2026-09-23. [Index](README.md). Generated from the reviewed [structured schema catalogue](schema-catalog.json); [SQL](schema-design.sql) expresses the same columns and constraints. This is a design contract, not evidence that a database exists.

## Conventions and data classification

Use snake_case names and full application-generated UUID identifiers. Official numbers are separate, policy-allocated values with permanent uniqueness; public verification references are independently random opaque values. No truncated UUIDs, guessed district codes or name-based identifiers.

All timestamps are timestamptz. Server created_at is recording time; claimed/capture/effective time is separately attributed and requires validation. Mutable roots use lock_version/authorization_version/assignment_version where relevant and updated_at. They are current coordination state, not substitutes for immutable history. No deleted_at is applied to historical evidence.

UUID is the default primary key; subtype and junction keys deliberately use parent UUIDs or compound keys. Every FK uses NO ACTION on deletion/update. There is no cascade deletion of legal/evidence history. FKs ending at optional current pointers are deferrable to commit, not globally deferred.

Private names, identity numbers, family detail, addresses, reasons, consent and financial evidence live in encrypted, versioned manifests/objects. Clear relational fields are minimized operational metadata and still require scoped access. Binary document bodies are not stored in PostgreSQL; bytea fields contain small digests or encrypted nonce/token material. An object locator and a key reference are not public URLs or decryption authorization.

Exact fractions use numerator/denominator integers with arbitrary-precision application arithmetic for totals; undivided/collective interests have no fabricated percentage. Area/perimeter numeric precision is storage precision, not a survey accuracy claim.

## Mutation categories

| Category | Allowed behavior before runtime-specific grants |
| --- | --- |
| immutable | INSERT complete accepted evidence/event; ordinary UPDATE/DELETE/TRUNCATE rejected; child collection must also be sealed |
| versioned-reference | Append a new reviewed revision, never silently rename old reference interpretation |
| mutable-root | Guarded pointer/state/coordination changes plus immutable audit/event in the same transaction |
| mutable-technical | Bounded status/lease/cursor/session changes; original effect identity and frozen payload stay fixed |
| append-retained | Minimal verification observations with approved retention/disposition; retention is not decided by this design |

The supplied SQL enables FORCE ROW LEVEL SECURITY with no runtime policies. Normal access therefore defaults to denied. It does not deliver trusted application context, column grants, legal workflow functions or complete service checks. See [enforcement responsibilities](constraints-and-transactions.md).

## Physical catalogue

Each field below includes its SQL type, required/default/check clauses. Table-level constraints and FK targets are included; complete index definitions are in the SQL/catalogue.

### ref.administrative_units

Owner CMP-12; mutation category **versioned-reference**. District, Chiefdom and Community hierarchy; official codes require validation.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
kind text NOT NULL CHECK (kind IN ('DISTRICT','CHIEFDOM','COMMUNITY'))
parent_id uuid
code text NOT NULL
name text NOT NULL
source_document_version_id uuid
retired_at timestamptz
revision integer NOT NULL CHECK (revision > 0)
CHECK (parent_id IS NULL OR parent_id <> id)
UNIQUE (code, revision)
```

- (parent_id) → ref.administrative_units (id).
- (source_document_version_id) → evidence.document_versions (id).

### ref.tenure_types

Owner CMP-12; mutation category **versioned-reference**. Named tenure classification; availability comes from an approved workflow policy.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
code text NOT NULL
label text NOT NULL
revision integer NOT NULL CHECK (revision > 0)
UNIQUE (code, revision)
```

No outbound foreign keys.

### ref.land_use_types

Owner CMP-12; mutation category **versioned-reference**. Versioned permitted land-use vocabulary; classification is not title evidence.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
code text NOT NULL
label text NOT NULL
revision integer NOT NULL CHECK (revision > 0)
UNIQUE (code, revision)
```

No outbound foreign keys.

### iam.users

Owner CMP-01; mutation category **mutable-root**. Account identity and stable principal coordination row; never a legal party by inference.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
issuer text NOT NULL
principal_kind text NOT NULL CHECK (principal_kind IN ('HUMAN','SERVICE'))
subject text NOT NULL
person_id uuid
state text NOT NULL CHECK (state IN ('ACTIVE','DISABLED','RECOVERY_REQUIRED'))
authorization_version bigint NOT NULL CHECK (authorization_version > 0)
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (issuer, subject)
CHECK (principal_kind <> 'SERVICE' OR person_id IS NULL)
```

- (person_id) → party.persons (party_id).

### iam.roles

Owner CMP-01; mutation category **versioned-reference**. Role labels with versioned capability templates; no automatic legal mandate.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
code text NOT NULL
revision integer NOT NULL CHECK (revision > 0)
label text NOT NULL
UNIQUE (code, revision)
```

No outbound foreign keys.

### iam.permissions

Owner CMP-01; mutation category **versioned-reference**. Explicit action catalogue.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
code text NOT NULL UNIQUE
description text NOT NULL

```

No outbound foreign keys.

### iam.role_permissions

Owner CMP-01; mutation category **immutable**. Capability membership of an immutable role revision.

```sql
role_id uuid NOT NULL
permission_id uuid NOT NULL
PRIMARY KEY (role_id, permission_id)

```

- (role_id) → iam.roles (id).
- (permission_id) → iam.permissions (id).

### iam.grants

Owner CMP-01; mutation category **mutable-root**. Scoped grant root; user and grant roots coordinate privilege changes with commands.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
user_id uuid NOT NULL
current_version_id uuid
lock_version bigint NOT NULL CHECK (lock_version > 0)

```

- (user_id) → iam.users (id).
- (id, current_version_id) → iam.grant_versions (grant_id, id) — checked at commit.

### iam.grant_versions

Owner CMP-01; mutation category **immutable**. Approved capability, scope, validity and revocation snapshot.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
grant_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
permission_id uuid NOT NULL
source_role_id uuid
scope_kind text NOT NULL CHECK (scope_kind IN ('JURISDICTION','CASE','PARCEL','PARTY','ADMINISTRATION'))
jurisdiction_id uuid
case_id uuid
parcel_id uuid
party_id uuid
state text NOT NULL CHECK (state IN ('ACTIVE','REVOKED'))
valid_from timestamptz NOT NULL
valid_until timestamptz NOT NULL
mandate_manifest_id uuid
approved_by uuid NOT NULL
policy_version_id uuid NOT NULL
UNIQUE (grant_id, revision)
UNIQUE (grant_id, id)
CHECK (valid_until > valid_from)
CHECK ((scope_kind = 'JURISDICTION' AND jurisdiction_id IS NOT NULL AND case_id IS NULL AND parcel_id IS NULL AND party_id IS NULL) OR (scope_kind = 'CASE' AND case_id IS NOT NULL AND jurisdiction_id IS NULL AND parcel_id IS NULL AND party_id IS NULL) OR (scope_kind = 'PARCEL' AND parcel_id IS NOT NULL AND jurisdiction_id IS NULL AND case_id IS NULL AND party_id IS NULL) OR (scope_kind = 'PARTY' AND party_id IS NOT NULL AND jurisdiction_id IS NULL AND case_id IS NULL AND parcel_id IS NULL) OR (scope_kind = 'ADMINISTRATION' AND jurisdiction_id IS NULL AND case_id IS NULL AND parcel_id IS NULL AND party_id IS NULL))
```

- (grant_id) → iam.grants (id).
- (permission_id) → iam.permissions (id).
- (source_role_id) → iam.roles (id).
- (approved_by) → iam.users (id).
- (jurisdiction_id) → ref.administrative_units (id).
- (case_id) → workflow.cases (id).
- (parcel_id) → registry.parcels (id).
- (party_id) → party.parties (id).
- (mandate_manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### party.parties

Owner CMP-05; mutation category **mutable-root**. Stable legal party independent of login; family/community representation stays explicit.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
kind text NOT NULL CHECK (kind IN ('PERSON','ORGANIZATION','FAMILY','COMMUNITY'))
current_version_id uuid
lock_version bigint NOT NULL CHECK (lock_version > 0)

```

- (id, current_version_id) → party.party_versions (party_id, id) — checked at commit.

### party.party_versions

Owner CMP-05; mutation category **immutable**. Private identity snapshot through encrypted evidence; no assumed universal national identifier.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
party_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
private_manifest_id uuid NOT NULL
recorded_by uuid NOT NULL
UNIQUE (party_id, revision)
UNIQUE (party_id, id)
```

- (party_id) → party.parties (id).
- (recorded_by) → iam.users (id).
- (private_manifest_id) → evidence.manifests (id).

### party.persons

Owner CMP-05; mutation category **immutable**. Person subtype; private attributes are in party versions.

```sql
party_id uuid PRIMARY KEY

```

- (party_id) → party.parties (id).

### party.organizations

Owner CMP-05; mutation category **immutable**. Organization subtype; registration evidence retained privately.

```sql
party_id uuid PRIMARY KEY

```

- (party_id) → party.parties (id).

### party.institutions

Owner CMP-05; mutation category **immutable**. An organization's recorded institutional capacity; never an automatic statutory mandate.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
organization_id uuid NOT NULL
capacity_code text NOT NULL
mandate_manifest_id uuid NOT NULL
valid_from timestamptz NOT NULL
valid_until timestamptz
CHECK (valid_until IS NULL OR valid_until > valid_from)
```

- (organization_id) → party.organizations (party_id).
- (mandate_manifest_id) → evidence.manifests (id).

### party.addresses

Owner CMP-05; mutation category **immutable**. Address version recorded as private encrypted evidence, with separately permitted geography.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
party_version_id uuid NOT NULL
address_kind text NOT NULL
private_manifest_id uuid NOT NULL
jurisdiction_id uuid

```

- (party_version_id) → party.party_versions (id).
- (jurisdiction_id) → ref.administrative_units (id).
- (private_manifest_id) → evidence.manifests (id).

### party.representations

Owner CMP-05; mutation category **immutable**. Versioned representative capacity and evidence; a withdrawal is a new linked record.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
represented_party_id uuid NOT NULL
representative_party_id uuid NOT NULL
predecessor_id uuid
capacity_code text NOT NULL
state text NOT NULL CHECK (state IN ('GRANTED','WITHDRAWN'))
valid_from timestamptz NOT NULL
valid_until timestamptz
manifest_id uuid NOT NULL
recorded_by uuid NOT NULL
CHECK (represented_party_id <> representative_party_id)
CHECK (valid_until IS NULL OR valid_until > valid_from)
```

- (represented_party_id) → party.parties (id).
- (representative_party_id) → party.parties (id).
- (predecessor_id) → party.representations (id).
- (recorded_by) → iam.users (id).
- (manifest_id) → evidence.manifests (id).

### evidence.documents

Owner CMP-07; mutation category **mutable-root**. Stable document identity and classification; no bytes in relational columns.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
classification text NOT NULL CHECK (classification IN ('PRIVATE','RESTRICTED','APPROVED_PUBLIC'))
retention_policy_id uuid
current_version_id uuid
created_by uuid NOT NULL

```

- (created_by) → iam.users (id).
- (id, current_version_id) → evidence.document_versions (document_id, id) — checked at commit.
- (retention_policy_id) → workflow.policy_versions (id).

### evidence.document_versions

Owner CMP-07; mutation category **immutable**. Exact immutable object locator, fingerprint and metadata after successful finalization.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
document_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
provider_code text NOT NULL
bucket_ref text NOT NULL
object_key text NOT NULL
object_version text NOT NULL
byte_length bigint NOT NULL CHECK (byte_length > 0)
media_type text NOT NULL
sha256 bytea NOT NULL CHECK (octet_length(sha256) = 32)
encryption_key_ref text NOT NULL
finalized_by uuid NOT NULL
UNIQUE (document_id, revision)
UNIQUE (document_id, id)
UNIQUE (provider_code, bucket_ref, object_key, object_version)
```

- (document_id) → evidence.documents (id).
- (finalized_by) → iam.users (id).

### evidence.document_checks

Owner CMP-07; mutation category **immutable**. Append-only scan/integrity/availability observations; an old clean scan does not override a new hold.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
document_version_id uuid NOT NULL
check_kind text NOT NULL CHECK (check_kind IN ('MALWARE','TYPE','INTEGRITY','AVAILABILITY','INCIDENT_HOLD','HOLD_RELEASE'))
outcome text NOT NULL CHECK (outcome IN ('PASS','FAIL','UNAVAILABLE','HELD','RELEASED'))
tool_version text NOT NULL
result_manifest_id uuid
observed_at timestamptz NOT NULL

```

- (document_version_id) → evidence.document_versions (id).
- (result_manifest_id) → evidence.manifests (id).

### evidence.upload_sessions

Owner CMP-07; mutation category **mutable-technical**. Quarantine upload lease and resumable offsets; not accepted evidence.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
document_id uuid NOT NULL
principal_id uuid NOT NULL
client_operation_id uuid NOT NULL
staging_locator_ref text NOT NULL
provider_upload_ref text
state text NOT NULL CHECK (state IN ('UPLOADING','QUARANTINED','VALIDATING','FINALIZED','REJECTED','EXPIRED'))
expected_length bigint NOT NULL CHECK (expected_length > 0)
expected_sha256 bytea NOT NULL CHECK (octet_length(expected_sha256) = 32)
completed_length bigint NOT NULL DEFAULT 0
expires_at timestamptz NOT NULL
final_version_id uuid
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
CHECK (completed_length BETWEEN 0 AND expected_length)
CHECK ((state = 'FINALIZED') = (final_version_id IS NOT NULL))
```

- (document_id) → evidence.documents (id).
- (principal_id) → iam.users (id).
- (document_id, final_version_id) → evidence.document_versions (document_id, id).

### evidence.manifests

Owner CMP-07; mutation category **immutable**. Frozen private manifest bytes stored as an encrypted object version; exact canonicalization and digest.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
manifest_document_version_id uuid NOT NULL
schema_code text NOT NULL
canonicalization_code text NOT NULL
sha256 bytea NOT NULL CHECK (octet_length(sha256) = 32)
created_by uuid NOT NULL

```

- (manifest_document_version_id) → evidence.document_versions (id).
- (created_by) → iam.users (id).

### evidence.manifest_items

Owner CMP-07; mutation category **immutable**. Ordered immutable membership in a complete evidence manifest.

```sql
manifest_id uuid NOT NULL
ordinal integer NOT NULL CHECK (ordinal > 0)
document_version_id uuid NOT NULL
purpose_code text NOT NULL
PRIMARY KEY (manifest_id, ordinal)
UNIQUE (manifest_id, document_version_id, purpose_code)

```

- (manifest_id) → evidence.manifests (id).
- (document_version_id) → evidence.document_versions (id).

### evidence.signatures

Owner CMP-07; mutation category **immutable**. DigitalSignature evidence over exact inputs and protected trust context; no signing private key.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
manifest_id uuid NOT NULL
signed_document_version_id uuid
signature_evidence_version_id uuid NOT NULL
signer_user_id uuid
signer_party_id uuid
key_ref text NOT NULL
algorithm_code text NOT NULL
input_sha256 bytea NOT NULL CHECK (octet_length(input_sha256) = 32)
policy_version_id uuid NOT NULL
claimed_signed_at timestamptz
verified_at timestamptz NOT NULL

```

- (signed_document_version_id) → evidence.document_versions (id).
- (signature_evidence_version_id) → evidence.document_versions (id).
- (signer_user_id) → iam.users (id).
- (signer_party_id) → party.parties (id).
- (manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### evidence.retention_holds

Owner CMP-07; mutation category **immutable**. Authorized retention hold/release events independent of an ordinary delete request.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
document_id uuid NOT NULL
predecessor_id uuid
kind text NOT NULL CHECK (kind IN ('HOLD','RELEASE','DISPOSITION_AUTHORIZED','DISPOSITION_COMPLETED'))
decision_id uuid NOT NULL
manifest_id uuid NOT NULL

```

- (document_id) → evidence.documents (id).
- (predecessor_id) → evidence.retention_holds (id).
- (decision_id) → workflow.decisions (id).
- (manifest_id) → evidence.manifests (id).

### workflow.policy_versions

Owner CMP-02; mutation category **immutable**. Versioned policy interpretation; requires a separately reviewed activation.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
code text NOT NULL
revision integer NOT NULL CHECK (revision > 0)
scope_jurisdiction_id uuid
tenure_type_id uuid
private_manifest_id uuid NOT NULL
validation_status text NOT NULL CHECK (validation_status IN ('SYNTHETIC_ONLY','LEGAL_VALIDATION_REQUIRED','VALIDATED'))
recorded_by uuid NOT NULL
UNIQUE (code, revision)
```

- (scope_jurisdiction_id) → ref.administrative_units (id).
- (tenure_type_id) → ref.tenure_types (id).
- (recorded_by) → iam.users (id).
- (private_manifest_id) → evidence.manifests (id).

### workflow.policy_activations

Owner CMP-02; mutation category **immutable**. Reviewed enable/disable decisions with effective dates; no seeded live policy.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
policy_version_id uuid NOT NULL
state text NOT NULL CHECK (state IN ('ENABLED','DISABLED'))
effective_at timestamptz NOT NULL
approved_by uuid NOT NULL
approval_manifest_id uuid NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
UNIQUE (policy_version_id, sequence)
```

- (approved_by) → iam.users (id).
- (policy_version_id) → workflow.policy_versions (id).
- (approval_manifest_id) → evidence.manifests (id).

### workflow.cases

Owner CMP-02; mutation category **mutable-root**. Shared case coordination/authorization root; typed details stay in owning tables.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
kind text NOT NULL CHECK (kind IN ('REGISTRATION','TRANSFER','DISPUTE','RESTRICTION','CORRECTION','CERTIFICATE','ADMINISTRATION'))
jurisdiction_id uuid NOT NULL
policy_version_id uuid NOT NULL
state_code text NOT NULL
lock_version bigint NOT NULL CHECK (lock_version > 0)
prepared_by uuid NOT NULL
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()

```

- (jurisdiction_id) → ref.administrative_units (id).
- (prepared_by) → iam.users (id).
- (policy_version_id) → workflow.policy_versions (id).

### workflow.case_parties

Owner CMP-02; mutation category **immutable**. Attributed applicant/operator/witness/consent/representation evidence by version.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
party_id uuid NOT NULL
party_version_id uuid NOT NULL
capacity_code text NOT NULL
representation_id uuid
manifest_id uuid NOT NULL
UNIQUE (case_id, party_id, capacity_code, manifest_id)
```

- (party_id, party_version_id) → party.party_versions (party_id, id).
- (representation_id) → party.representations (id).
- (case_id) → workflow.cases (id).
- (manifest_id) → evidence.manifests (id).

### workflow.applications

Owner CMP-02; mutation category **mutable-root**. LandRegistrationApplication root; draft/proposed parcels do not reserve land.

```sql
case_id uuid PRIMARY KEY
reference text NOT NULL UNIQUE
applicant_party_id uuid NOT NULL
current_version_id uuid

```

- (case_id) → workflow.cases (id).
- (applicant_party_id) → party.parties (id).
- (case_id, current_version_id) → workflow.application_versions (application_id, id) — checked at commit.

### workflow.application_versions

Owner CMP-02; mutation category **immutable**. Frozen application revisions and proposal evidence; later edits append.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
application_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
manifest_id uuid NOT NULL
submitted_by uuid NOT NULL
submitted_at timestamptz
requested_tenure_type_id uuid NOT NULL
UNIQUE (application_id, revision)
UNIQUE (application_id, id)
```

- (application_id) → workflow.applications (case_id).
- (submitted_by) → iam.users (id).
- (requested_tenure_type_id) → ref.tenure_types (id).
- (manifest_id) → evidence.manifests (id).

### workflow.tasks

Owner CMP-02; mutation category **mutable-root**. Assigned workflow work and stable reassignment coordination.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
assigned_user_id uuid NOT NULL
action_code text NOT NULL
state text NOT NULL CHECK (state IN ('OPEN','COMPLETED','CANCELLED','REASSIGNED'))
assignment_version bigint NOT NULL CHECK (assignment_version > 0)
due_at timestamptz
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()

```

- (assigned_user_id) → iam.users (id).
- (case_id) → workflow.cases (id).

### workflow.case_events

Owner CMP-02; mutation category **immutable**. Attributable transitions, assignments and corrections; case.state_code is a rebuildable head.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
from_state text
to_state text NOT NULL
action_code text NOT NULL
actor_id uuid NOT NULL
manifest_id uuid NOT NULL
policy_version_id uuid NOT NULL
UNIQUE (case_id, sequence)
```

- (actor_id) → iam.users (id).
- (case_id) → workflow.cases (id).
- (manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### workflow.decisions

Owner CMP-02; mutation category **immutable**. Approval and reasoned human decision bound to exact evidence, authority and policy.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
decision_kind text NOT NULL
outcome text NOT NULL CHECK (outcome IN ('APPROVE','REJECT','CORRECTION_REQUIRED','SUSPEND','REVOKE','REINSTATE','RELEASE'))
preparer_id uuid NOT NULL
approver_id uuid NOT NULL
policy_version_id uuid NOT NULL
manifest_id uuid NOT NULL
authority_manifest_id uuid NOT NULL
assurance_observed_at timestamptz NOT NULL
claimed_effective_at timestamptz
reason_document_version_id uuid NOT NULL
CHECK (preparer_id <> approver_id)
```

- (preparer_id) → iam.users (id).
- (approver_id) → iam.users (id).
- (reason_document_version_id) → evidence.document_versions (id).
- (case_id) → workflow.cases (id).
- (policy_version_id) → workflow.policy_versions (id).
- (manifest_id) → evidence.manifests (id).
- (authority_manifest_id) → evidence.manifests (id).

### workflow.public_notices

Owner CMP-02; mutation category **immutable**. PublicNotice evidence and legally specified interval; publication policy must be validated.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
approved_document_version_id uuid NOT NULL
publication_manifest_id uuid NOT NULL
opens_at timestamptz NOT NULL
closes_at timestamptz NOT NULL
policy_version_id uuid NOT NULL
CHECK (closes_at > opens_at)
```

- (approved_document_version_id) → evidence.document_versions (id).
- (case_id) → workflow.cases (id).
- (publication_manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### workflow.objections

Owner CMP-02; mutation category **immutable**. Private objection intake tied to notice/case; outcome uses an authorized decision.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
notice_id uuid
party_id uuid
manifest_id uuid NOT NULL
received_at timestamptz NOT NULL

```

- (notice_id) → workflow.public_notices (id).
- (party_id) → party.parties (id).
- (case_id) → workflow.cases (id).
- (manifest_id) → evidence.manifests (id).

### workflow.external_checks

Owner CMP-02; mutation category **immutable**. External/manual evidence including Payment where applicable; no adapter response is presumed clearance.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
kind text NOT NULL CHECK (kind IN ('IDENTITY','COURT','TAX','PAYMENT','ENCUMBRANCE','OTHER'))
source_code text NOT NULL
outcome text NOT NULL CHECK (outcome IN ('VERIFIED','ADVERSE','UNKNOWN','UNAVAILABLE'))
observed_at timestamptz NOT NULL
expires_at timestamptz
manifest_id uuid NOT NULL
verified_by uuid NOT NULL
policy_version_id uuid NOT NULL
CHECK (expires_at IS NULL OR expires_at > observed_at)
```

- (verified_by) → iam.users (id).
- (case_id) → workflow.cases (id).
- (manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### registry.parcels

Owner CMP-03; mutation category **mutable-root**. Stable Parcel identity and shared exclusive coordination row; pointers are derived current state.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
official_number text UNIQUE
jurisdiction_id uuid NOT NULL
land_use_type_id uuid
record_state text NOT NULL CHECK (record_state IN ('PROVISIONAL','REGISTERED','RETIRED','INCIDENT_HELD'))
current_boundary_id uuid
lock_version bigint NOT NULL CHECK (lock_version > 0)
registered_decision_id uuid
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
CHECK (record_state <> 'REGISTERED' OR (official_number IS NOT NULL AND current_boundary_id IS NOT NULL AND registered_decision_id IS NOT NULL))
```

- (jurisdiction_id) → ref.administrative_units (id).
- (land_use_type_id) → ref.land_use_types (id).
- (registered_decision_id) → workflow.decisions (id).
- (id, current_boundary_id) → gis.boundary_versions (parcel_id, id) — checked at commit.

### registry.parcel_lineage

Owner CMP-03; mutation category **immutable**. Authorized split, merge and correction relationships without reusing official numbers.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
predecessor_parcel_id uuid NOT NULL
successor_parcel_id uuid NOT NULL
kind text NOT NULL CHECK (kind IN ('SPLIT','MERGE','CORRECTION'))
decision_id uuid NOT NULL
CHECK (predecessor_parcel_id <> successor_parcel_id)
UNIQUE (predecessor_parcel_id, successor_parcel_id, decision_id)
```

- (predecessor_parcel_id) → registry.parcels (id).
- (successor_parcel_id) → registry.parcels (id).
- (decision_id) → workflow.decisions (id).

### registry.land_rights

Owner CMP-05; mutation category **mutable-root**. Stable right/right-set on one parcel; multiple layered rights may coexist.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
parcel_id uuid NOT NULL
right_kind text NOT NULL CHECK (right_kind IN ('OWNERSHIP','LEASE','OTHER_VALIDATED_RIGHT'))
record_head_id uuid
operative_version_id uuid
lock_version bigint NOT NULL CHECK (lock_version > 0)
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (parcel_id, id)
```

- (id, record_head_id) → registry.right_versions (right_id, id) — checked at commit.
- (id, operative_version_id) → registry.right_versions (right_id, id) — checked at commit.
- (parcel_id) → registry.parcels (id).

### registry.right_versions

Owner CMP-05; mutation category **immutable**. Complete approved rights snapshot; pending recording and operative legal effect remain distinct.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
right_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
predecessor_id uuid
tenure_type_id uuid NOT NULL
interest_model text NOT NULL CHECK (interest_model IN ('SOLE','FRACTIONAL','UNDIVIDED','COLLECTIVE'))
right_state text NOT NULL CHECK (right_state IN ('ACTIVE','CLOSED','SUSPENDED'))
claimed_valid_from timestamptz NOT NULL
claimed_valid_until timestamptz
decision_id uuid NOT NULL
manifest_id uuid NOT NULL
UNIQUE (right_id, revision)
UNIQUE (right_id, id)
CHECK ((revision = 1 AND predecessor_id IS NULL) OR (revision > 1 AND predecessor_id IS NOT NULL))
CHECK (claimed_valid_until IS NULL OR claimed_valid_until > claimed_valid_from)
```

- (right_id) → registry.land_rights (id).
- (right_id, predecessor_id) → registry.right_versions (right_id, id).
- (tenure_type_id) → ref.tenure_types (id).
- (decision_id) → workflow.decisions (id).
- (manifest_id) → evidence.manifests (id).

### registry.ownership_interests

Owner CMP-05; mutation category **immutable**. OwnershipInterest in a precise right version; exact fractions only where applicable.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
right_version_id uuid NOT NULL
party_id uuid NOT NULL
party_version_id uuid NOT NULL
capacity_code text NOT NULL
fraction_numerator numeric(38,0)
fraction_denominator numeric(38,0)
manifest_id uuid NOT NULL
UNIQUE (right_version_id, party_id, capacity_code)
CHECK ((fraction_numerator IS NULL AND fraction_denominator IS NULL) OR (fraction_numerator IS NOT NULL AND fraction_denominator IS NOT NULL AND fraction_numerator > 0 AND fraction_denominator > 0 AND fraction_numerator <= fraction_denominator AND fraction_numerator <> 'NaN'::numeric AND fraction_denominator <> 'NaN'::numeric))
```

- (right_version_id) → registry.right_versions (id).
- (party_id, party_version_id) → party.party_versions (party_id, id).
- (manifest_id) → evidence.manifests (id).

### registry.right_effect_events

Owner CMP-05; mutation category **immutable**. OwnershipHistory/legal-effect events; changing effect appends instead of overwriting an old interval.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
right_id uuid NOT NULL
right_version_id uuid NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
kind text NOT NULL CHECK (kind IN ('RECORDED','PENDING_EFFECT','BECAME_OPERATIVE','ENDED','SUSPENDED','REVERSED','CORRECTED'))
effective_at timestamptz NOT NULL
decision_id uuid NOT NULL
policy_version_id uuid NOT NULL
supersedes_event_id uuid
UNIQUE (right_id, sequence)
UNIQUE (right_id, id)
```

- (right_id, right_version_id) → registry.right_versions (right_id, id).
- (right_id, supersedes_event_id) → registry.right_effect_events (right_id, id).
- (decision_id) → workflow.decisions (id).
- (policy_version_id) → workflow.policy_versions (id).

### workflow.transfers

Owner CMP-05; mutation category **mutable-root**. Transfer/Sale proposal; all affected line outcomes commit atomically under sorted parcel locks.

```sql
case_id uuid PRIMARY KEY
transfer_kind text NOT NULL CHECK (transfer_kind IN ('SALE','GIFT','SUCCESSION','OTHER_VALIDATED_TRANSFER'))
manifest_id uuid NOT NULL
completion_decision_id uuid
completed_at timestamptz
CHECK ((completed_at IS NULL) = (completion_decision_id IS NULL))
```

- (case_id) → workflow.cases (id).
- (completion_decision_id) → workflow.decisions (id).
- (manifest_id) → evidence.manifests (id).

### workflow.transfer_lines

Owner CMP-05; mutation category **immutable**. Expected source snapshot and approved target of each transferred right; unchanged holders remain in target snapshot.

```sql
transfer_id uuid NOT NULL
right_id uuid NOT NULL
source_version_id uuid NOT NULL
target_version_id uuid NOT NULL
PRIMARY KEY (transfer_id, right_id)
CHECK (source_version_id <> target_version_id)

```

- (transfer_id) → workflow.transfers (case_id).
- (right_id, source_version_id) → registry.right_versions (right_id, id).
- (right_id, target_version_id) → registry.right_versions (right_id, id).

### registry.restrictions

Owner CMP-06; mutation category **mutable-root**. Common root for Restriction, Encumbrance, Mortgage and Caveat; covers parcel or specific right.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
parcel_id uuid NOT NULL
right_id uuid
kind text NOT NULL CHECK (kind IN ('RESTRICTION','ENCUMBRANCE','MORTGAGE','CAVEAT','DISPUTE_HOLD'))
case_id uuid NOT NULL
current_version_id uuid
lock_version bigint NOT NULL CHECK (lock_version > 0)

```

- (parcel_id, right_id) → registry.land_rights (parcel_id, id).
- (id, current_version_id) → registry.restriction_versions (restriction_id, id) — checked at commit.
- (case_id) → workflow.cases (id).
- (parcel_id) → registry.parcels (id).

### registry.restriction_versions

Owner CMP-06; mutation category **immutable**. Authorized hold assessment/effect/release, with complete predecessor evidence.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
restriction_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
predecessor_id uuid
state text NOT NULL CHECK (state IN ('ASSESSMENT_REQUIRED','ACTIVE','RELEASED','REJECTED'))
blocks_transfer boolean NOT NULL
valid_from timestamptz NOT NULL
valid_until timestamptz
decision_id uuid NOT NULL
manifest_id uuid NOT NULL
UNIQUE (restriction_id, revision)
UNIQUE (restriction_id, id)
CHECK ((revision = 1 AND predecessor_id IS NULL) OR (revision > 1 AND predecessor_id IS NOT NULL))
CHECK (valid_until IS NULL OR valid_until > valid_from)
CHECK (state <> 'ASSESSMENT_REQUIRED' OR blocks_transfer)
CHECK (state NOT IN ('RELEASED','REJECTED') OR NOT blocks_transfer)
```

- (restriction_id) → registry.restrictions (id).
- (restriction_id, predecessor_id) → registry.restriction_versions (restriction_id, id).
- (decision_id) → workflow.decisions (id).
- (manifest_id) → evidence.manifests (id).

### workflow.disputes

Owner CMP-06; mutation category **mutable-root**. Dispute intake/referral root; complaint alone is not a legal hold.

```sql
case_id uuid PRIMARY KEY
parcel_id uuid NOT NULL
right_id uuid
intake_manifest_id uuid NOT NULL
received_at timestamptz NOT NULL

```

- (case_id) → workflow.cases (id).
- (parcel_id, right_id) → registry.land_rights (parcel_id, id).
- (intake_manifest_id) → evidence.manifests (id).
- (parcel_id) → registry.parcels (id).

### workflow.dispute_parties

Owner CMP-06; mutation category **immutable**. DisputeParty attribution with capacity and exact identity evidence.

```sql
dispute_id uuid NOT NULL
party_id uuid NOT NULL
capacity_code text NOT NULL
manifest_id uuid NOT NULL
PRIMARY KEY (dispute_id, party_id, capacity_code)

```

- (dispute_id) → workflow.disputes (case_id).
- (party_id) → party.parties (id).
- (manifest_id) → evidence.manifests (id).

### workflow.dispute_evidence

Owner CMP-06; mutation category **immutable**. DisputeEvidence typed link; decisions are shared case-bound workflow.decisions.

```sql
dispute_id uuid NOT NULL
document_version_id uuid NOT NULL
submitted_by uuid NOT NULL
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
PRIMARY KEY (dispute_id, document_version_id)

```

- (dispute_id) → workflow.disputes (case_id).
- (submitted_by) → iam.users (id).
- (document_version_id) → evidence.document_versions (id).

### field.devices

Owner CMP-04; mutation category **mutable-root**. Enrolled device identity and key reference; no private device key.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
user_id uuid NOT NULL
public_key_evidence_id uuid NOT NULL
state text NOT NULL CHECK (state IN ('ACTIVE','REVOKED','RECOVERY_REQUIRED'))
key_version bigint NOT NULL CHECK (key_version > 0)
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()

```

- (user_id) → iam.users (id).
- (public_key_evidence_id) → evidence.document_versions (id).

### field.surveys

Owner CMP-04; mutation category **mutable-root**. Survey work root linked to a registration/correction case and optional existing parcel.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
case_id uuid NOT NULL
parcel_id uuid
assigned_user_id uuid NOT NULL
assignment_version bigint NOT NULL CHECK (assignment_version > 0)
state text NOT NULL CHECK (state IN ('ASSIGNED','IN_PROGRESS','SUBMITTED','UNDER_REVIEW','ACCEPTED','CORRECTION_REQUIRED','REJECTED'))
accepted_version_id uuid
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
sync_sequence bigint NOT NULL DEFAULT 0 CHECK (sync_sequence >= 0)

```

- (assigned_user_id) → iam.users (id).
- (id, accepted_version_id) → field.survey_versions (survey_id, id) — checked at commit.
- (case_id) → workflow.cases (id).
- (parcel_id) → registry.parcels (id).

### field.survey_versions

Owner CMP-04; mutation category **immutable**. Complete signed evidence submission; receipt is not qualified survey acceptance.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
survey_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
base_version_id uuid
device_id uuid NOT NULL
surveyed_by uuid NOT NULL
assignment_version bigint NOT NULL CHECK (assignment_version > 0)
manifest_id uuid NOT NULL
signature_id uuid NOT NULL
capture_started_at timestamptz NOT NULL
capture_ended_at timestamptz NOT NULL
server_received_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (survey_id, revision)
UNIQUE (survey_id, id)
CHECK (capture_ended_at >= capture_started_at)
```

- (survey_id) → field.surveys (id).
- (survey_id, base_version_id) → field.survey_versions (survey_id, id).
- (device_id) → field.devices (id).
- (surveyed_by) → iam.users (id).
- (signature_id) → evidence.signatures (id).
- (manifest_id) → evidence.manifests (id).

### field.survey_points

Owner CMP-04; mutation category **immutable**. Original numeric observations with source axes/datum/units; unknown CRS remains evidence but cannot be accepted.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
survey_version_id uuid NOT NULL
ordinal integer NOT NULL CHECK (ordinal > 0)
source_x numeric NOT NULL
source_y numeric NOT NULL
source_z numeric
source_crs_description text NOT NULL
source_srid integer
axis_order text NOT NULL
unit_code text NOT NULL
vertical_datum text
observed_at timestamptz NOT NULL
horizontal_accuracy_m numeric
instrument_method text NOT NULL
source_manifest_id uuid NOT NULL
UNIQUE (survey_version_id, ordinal)
CHECK (source_x NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric) AND source_y NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric))
CHECK (source_z IS NULL OR source_z NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric))
CHECK (horizontal_accuracy_m IS NULL OR (horizontal_accuracy_m >= 0 AND horizontal_accuracy_m NOT IN ('NaN'::numeric, 'Infinity'::numeric)))
```

- (survey_version_id) → field.survey_versions (id).
- (source_manifest_id) → evidence.manifests (id).

### field.survey_documents

Owner CMP-04; mutation category **immutable**. SurveyDocument typed attachment to the exact submitted survey revision.

```sql
survey_version_id uuid NOT NULL
document_version_id uuid NOT NULL
purpose_code text NOT NULL
PRIMARY KEY (survey_version_id, document_version_id, purpose_code)

```

- (survey_version_id) → field.survey_versions (id).
- (document_version_id) → evidence.document_versions (id).

### field.offline_grants

Owner CMP-04; mutation category **immutable**. Signed bounded offline scope and assignment revision; expiry is not a deletion instruction.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
device_id uuid NOT NULL
user_id uuid NOT NULL
survey_id uuid NOT NULL
assignment_version bigint NOT NULL CHECK (assignment_version > 0)
policy_version_id uuid NOT NULL
issued_at timestamptz NOT NULL
expires_at timestamptz NOT NULL
signed_manifest_id uuid NOT NULL
CHECK (expires_at > issued_at)
```

- (device_id) → field.devices (id).
- (user_id) → iam.users (id).
- (survey_id) → field.surveys (id).
- (policy_version_id) → workflow.policy_versions (id).
- (signed_manifest_id) → evidence.manifests (id).

### field.sync_operations

Owner CMP-04; mutation category **mutable-technical**. Durable principal/operation/payload binding, accepted submission receipt and reviewable conflict.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
principal_id uuid NOT NULL
client_operation_id uuid NOT NULL
device_id uuid NOT NULL
survey_id uuid NOT NULL
payload_sha256 bytea NOT NULL CHECK (octet_length(payload_sha256) = 32)
base_version_id uuid
submitted_manifest_id uuid NOT NULL
state text NOT NULL CHECK (state IN ('SERVER_VALIDATING','ACCEPTED','PARTIAL','RETRY_REQUIRED','CONFLICT','AUTHORIZATION_REQUIRED'))
accepted_version_id uuid
receipt_manifest_id uuid
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (principal_id, client_operation_id)
CHECK (state <> 'ACCEPTED' OR (accepted_version_id IS NOT NULL AND receipt_manifest_id IS NOT NULL))
```

- (principal_id) → iam.users (id).
- (device_id) → field.devices (id).
- (survey_id) → field.surveys (id).
- (survey_id, base_version_id) → field.survey_versions (survey_id, id).
- (survey_id, accepted_version_id) → field.survey_versions (survey_id, id).
- (submitted_manifest_id) → evidence.manifests (id).
- (receipt_manifest_id) → evidence.manifests (id).

### field.sync_conflicts

Owner CMP-04; mutation category **immutable**. Preserved base/submitted/server evidence and separately authorized resolution.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
operation_id uuid NOT NULL
base_manifest_id uuid
submitted_manifest_id uuid NOT NULL
server_manifest_id uuid NOT NULL
resolution_decision_id uuid
supersedes_conflict_id uuid

```

- (operation_id) → field.sync_operations (id).
- (resolution_decision_id) → workflow.decisions (id).
- (supersedes_conflict_id) → field.sync_conflicts (id).
- (base_manifest_id) → evidence.manifests (id).
- (submitted_manifest_id) → evidence.manifests (id).
- (server_manifest_id) → evidence.manifests (id).

### field.sync_cursors

Owner CMP-04; mutation category **mutable-technical**. Opaque server cursor scoped to subject/device/assignment and consistent delta watermark.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
user_id uuid NOT NULL
device_id uuid NOT NULL
survey_id uuid NOT NULL
assignment_version bigint NOT NULL CHECK (assignment_version > 0)
policy_version_id uuid NOT NULL
watermark bigint NOT NULL CHECK (watermark >= 0)
expires_at timestamptz NOT NULL

```

- (user_id) → iam.users (id).
- (device_id) → field.devices (id).
- (survey_id) → field.surveys (id).
- (policy_version_id) → workflow.policy_versions (id).

### gis.crs_definitions

Owner CMP-03; mutation category **versioned-reference**. Reviewed reference-system interpretation; SRID existence alone is not survey acceptance.

```sql
srid integer PRIMARY KEY
is_projected boolean NOT NULL
linear_unit_code text NOT NULL
authority_definition text NOT NULL
control_manifest_id uuid NOT NULL
policy_version_id uuid NOT NULL
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()

```

- (srid) → public.spatial_ref_sys (srid).
- (control_manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### gis.transformations

Owner CMP-03; mutation category **immutable**. Exact CRS operation, grid and software provenance for reproducible accepted measurement.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
source_srid integer NOT NULL
target_srid integer NOT NULL
operation_definition text NOT NULL
proj_version text NOT NULL
postgis_version text NOT NULL
grid_manifest_id uuid NOT NULL
control_manifest_id uuid NOT NULL
policy_version_id uuid NOT NULL

```

- (source_srid) → gis.crs_definitions (srid).
- (target_srid) → gis.crs_definitions (srid).
- (grid_manifest_id) → evidence.manifests (id).
- (control_manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### gis.proposed_geometries

Owner CMP-03; mutation category **immutable**. Native proposed geometry may be invalid; rejected/raw evidence remains preserved.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
survey_version_id uuid NOT NULL
source_geom public.geometry
source_srid integer
validation_manifest_id uuid NOT NULL
CHECK ((source_geom IS NULL) = (source_srid IS NULL))
CHECK (source_geom IS NULL OR public.ST_SRID(source_geom) = source_srid)
```

- (survey_version_id) → field.survey_versions (id).
- (validation_manifest_id) → evidence.manifests (id).

### gis.boundary_versions

Owner CMP-03; mutation category **immutable**. Accepted ParcelBoundary with source lineage, approved projected geometry and derived common search geometry.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
parcel_id uuid NOT NULL
revision integer NOT NULL CHECK (revision > 0)
predecessor_id uuid
survey_version_id uuid NOT NULL
srid integer NOT NULL
geom public.geometry NOT NULL
search_geom public.geometry(Geometry,4326) NOT NULL
analysis_transformation_id uuid NOT NULL
search_transformation_id uuid NOT NULL
area_m2 numeric(24,6) NOT NULL
perimeter_m numeric(24,6) NOT NULL
measurement_method text NOT NULL
decision_id uuid NOT NULL
manifest_id uuid NOT NULL
UNIQUE (parcel_id, revision)
UNIQUE (parcel_id, id)
CHECK ((revision = 1 AND predecessor_id IS NULL) OR (revision > 1 AND predecessor_id IS NOT NULL))
CHECK (public.ST_SRID(geom) = srid AND public.ST_NDims(geom) = 2 AND public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON') AND NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom))
CHECK (public.ST_NDims(search_geom) = 2 AND public.GeometryType(search_geom) IN ('POLYGON','MULTIPOLYGON') AND NOT public.ST_IsEmpty(search_geom) AND public.ST_IsValid(search_geom))
CHECK (area_m2 > 0 AND area_m2 <> 'NaN'::numeric AND perimeter_m > 0 AND perimeter_m <> 'NaN'::numeric)
```

- (survey_version_id) → field.survey_versions (id).
- (srid) → gis.crs_definitions (srid).
- (analysis_transformation_id) → gis.transformations (id).
- (search_transformation_id) → gis.transformations (id).
- (parcel_id, predecessor_id) → gis.boundary_versions (parcel_id, id).
- (decision_id) → workflow.decisions (id).
- (manifest_id) → evidence.manifests (id).
- (parcel_id) → registry.parcels (id).

### gis.map_packs

Owner CMP-04; mutation category **immutable**. Licensed offline pack manifest/version with coverage, digest and expiry.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
provider_code text NOT NULL
license_manifest_id uuid NOT NULL
pack_document_version_id uuid NOT NULL
coverage public.geometry(Geometry,4326) NOT NULL
expires_at timestamptz
classification text NOT NULL CHECK (classification IN ('BASEMAP','PRIVATE_OVERLAY'))
CHECK (public.ST_IsValid(coverage) AND NOT public.ST_IsEmpty(coverage) AND public.GeometryType(coverage) IN ('POLYGON','MULTIPOLYGON'))
```

- (pack_document_version_id) → evidence.document_versions (id).
- (license_manifest_id) → evidence.manifests (id).

### registry.certificates

Owner CMP-08; mutation category **mutable-root**. Issuance coordination and publication root; lifecycle and proof processing are independent.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
parcel_id uuid NOT NULL
case_id uuid NOT NULL
verification_reference uuid NOT NULL UNIQUE
official_number text UNIQUE
predecessor_certificate_id uuid
preparation_state text NOT NULL CHECK (preparation_state IN ('AUTHORIZED','PREPARING','PENDING_PROOF','PREPARED','FAILED','INELIGIBLE'))
issued_at timestamptz
published_at timestamptz
current_lifecycle_event_id uuid
signed_document_version_id uuid
signature_id uuid
template_document_version_id uuid NOT NULL
issuance_decision_id uuid NOT NULL
lock_version bigint NOT NULL CHECK (lock_version > 0)
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (parcel_id, id)
CHECK (predecessor_certificate_id IS NULL OR predecessor_certificate_id <> id)
CHECK (issued_at IS NULL OR (signed_document_version_id IS NOT NULL AND signature_id IS NOT NULL AND current_lifecycle_event_id IS NOT NULL))
CHECK (published_at IS NULL OR (issued_at IS NOT NULL AND published_at >= issued_at))
```

- (parcel_id, predecessor_certificate_id) → registry.certificates (parcel_id, id).
- (signed_document_version_id) → evidence.document_versions (id).
- (template_document_version_id) → evidence.document_versions (id).
- (signature_id) → evidence.signatures (id).
- (issuance_decision_id) → workflow.decisions (id).
- (id, current_lifecycle_event_id) → registry.certificate_lifecycle_events (certificate_id, id) — checked at commit.
- (case_id) → workflow.cases (id).
- (parcel_id) → registry.parcels (id).

### registry.certificate_rights

Owner CMP-08; mutation category **immutable**. Exact covered rights versions; one certificate can cover several compatible rights on its parcel.

```sql
certificate_id uuid NOT NULL
parcel_id uuid NOT NULL
right_id uuid NOT NULL
right_version_id uuid NOT NULL
PRIMARY KEY (certificate_id, right_id)

```

- (parcel_id, certificate_id) → registry.certificates (parcel_id, id).
- (parcel_id, right_id) → registry.land_rights (parcel_id, id).
- (right_id, right_version_id) → registry.right_versions (right_id, id).
- (parcel_id) → registry.parcels (id).

### registry.certificate_lifecycle_events

Owner CMP-08; mutation category **immutable**. Issued/adverse/reinstatement record; delayed proof cannot override a later adverse event.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
certificate_id uuid NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
predecessor_id uuid
kind text NOT NULL CHECK (kind IN ('CertificateIssued','CertificateSuspended','CertificateReinstated','CertificateRevoked','CertificateSuperseded'))
resulting_state text NOT NULL CHECK (resulting_state IN ('VALID','SUSPENDED','REVOKED','SUPERSEDED'))
decision_id uuid NOT NULL
manifest_id uuid NOT NULL
effective_at timestamptz NOT NULL
UNIQUE (certificate_id, sequence)
UNIQUE (certificate_id, id)
CHECK ((sequence = 1 AND predecessor_id IS NULL AND kind = 'CertificateIssued') OR (sequence > 1 AND predecessor_id IS NOT NULL AND kind <> 'CertificateIssued'))
CHECK ((kind IN ('CertificateIssued','CertificateReinstated') AND resulting_state = 'VALID') OR (kind = 'CertificateSuspended' AND resulting_state = 'SUSPENDED') OR (kind = 'CertificateRevoked' AND resulting_state = 'REVOKED') OR (kind = 'CertificateSuperseded' AND resulting_state = 'SUPERSEDED'))
```

- (certificate_id) → registry.certificates (id).
- (certificate_id, predecessor_id) → registry.certificate_lifecycle_events (certificate_id, id).
- (decision_id) → workflow.decisions (id).
- (manifest_id) → evidence.manifests (id).

### registry.certificate_proof_requirements

Owner CMP-08; mutation category **immutable**. Specific prerequisite proofs for preparation, issuance, rights and current lifecycle.

```sql
certificate_id uuid NOT NULL
proof_event_id uuid NOT NULL
purpose text NOT NULL CHECK (purpose IN ('EVIDENCE','ISSUANCE','RIGHTS','LIFECYCLE'))
lifecycle_event_id uuid
PRIMARY KEY (certificate_id, proof_event_id, purpose)
CHECK (purpose NOT IN ('ISSUANCE','LIFECYCLE') OR lifecycle_event_id IS NOT NULL)
```

- (certificate_id) → registry.certificates (id).
- (certificate_id, lifecycle_event_id) → registry.certificate_lifecycle_events (certificate_id, id).
- (proof_event_id) → proof.events (id).

### registry.verification_records

Owner CMP-08; mutation category **append-retained**. Minimal VerificationRecord with observed lifecycle/confidence and approved retention; no public name search log.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
certificate_id uuid
requester_id uuid
outcome text NOT NULL CHECK (outcome IN ('VERIFIED','ADVERSE','PENDING','UNAVAILABLE','INTEGRITY_FAILED','NOT_DISCLOSED'))
observed_lifecycle_event_id uuid
policy_version_id uuid NOT NULL
proof_checked_at timestamptz
correlation_id uuid NOT NULL
expires_at timestamptz NOT NULL
CHECK (observed_lifecycle_event_id IS NULL OR certificate_id IS NOT NULL)
```

- (certificate_id) → registry.certificates (id).
- (requester_id) → iam.users (id).
- (certificate_id, observed_lifecycle_event_id) → registry.certificate_lifecycle_events (certificate_id, id).
- (policy_version_id) → workflow.policy_versions (id).

### proof.streams

Owner CMP-09; mutation category **mutable-root**. One ordered opaque proof stream for a concrete registry/evidence aggregate.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
public_reference uuid NOT NULL UNIQUE
parcel_id uuid
right_id uuid
certificate_id uuid
document_version_id uuid
case_id uuid
last_allocated_sequence bigint NOT NULL DEFAULT 0 CHECK (last_allocated_sequence >= 0)
CHECK (num_nonnulls(parcel_id, right_id, certificate_id, document_version_id, case_id) = 1)
UNIQUE (parcel_id)
UNIQUE (right_id)
UNIQUE (certificate_id)
UNIQUE (document_version_id)
UNIQUE (case_id)
```

- (right_id) → registry.land_rights (id).
- (certificate_id) → registry.certificates (id).
- (parcel_id) → registry.parcels (id).
- (document_version_id) → evidence.document_versions (id).
- (case_id) → workflow.cases (id).

### ops.domain_events

Owner CMP-09; mutation category **immutable**. Committed internal semantic event and private snapshot; ledger projection is separate.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
event_name text NOT NULL
event_version integer NOT NULL CHECK (event_version > 0)
aggregate_kind text NOT NULL
aggregate_id uuid NOT NULL
aggregate_version bigint NOT NULL CHECK (aggregate_version > 0)
actor_id uuid NOT NULL
policy_version_id uuid NOT NULL
manifest_id uuid NOT NULL
correlation_id uuid NOT NULL
causation_id uuid
UNIQUE (id, event_name, event_version)
```

- (actor_id) → iam.users (id).
- (causation_id) → ops.domain_events (id).
- (policy_version_id) → workflow.policy_versions (id).
- (manifest_id) → evidence.manifests (id).

### proof.events

Owner CMP-09; mutation category **immutable**. BlockchainEvent logical identity with frozen private preimage and nonce; never reconstructed from mutable records.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
domain_event_id uuid NOT NULL UNIQUE
stream_id uuid NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
predecessor_event_id uuid
schema_code text NOT NULL CHECK (schema_code = 'proof-schema-v1')
event_name text NOT NULL
event_version integer NOT NULL CHECK (event_version > 0)
preimage_document_version_id uuid NOT NULL
nonce_ciphertext bytea NOT NULL
nonce_key_ref text NOT NULL
commitment_algorithm text NOT NULL CHECK (commitment_algorithm = 'SHA-256')
commitment bytea NOT NULL CHECK (octet_length(commitment) = 32)
policy_version_id uuid NOT NULL
UNIQUE (stream_id, sequence)
UNIQUE (stream_id, id)
UNIQUE (id, commitment)
CHECK ((sequence = 1 AND predecessor_event_id IS NULL) OR (sequence > 1 AND predecessor_event_id IS NOT NULL))
CHECK (octet_length(nonce_ciphertext) > 0)
```

- (domain_event_id) → ops.domain_events (id).
- (stream_id) → proof.streams (id).
- (stream_id, predecessor_event_id) → proof.events (stream_id, id).
- (preimage_document_version_id) → evidence.document_versions (id).
- (policy_version_id) → workflow.policy_versions (id).
- (domain_event_id, event_name, event_version) → ops.domain_events (id, event_name, event_version).

### proof.dependencies

Owner CMP-09; mutation category **immutable**. Cross-stream proof prerequisites; cycles require service/transaction validation.

```sql
event_id uuid NOT NULL
prerequisite_event_id uuid NOT NULL
PRIMARY KEY (event_id, prerequisite_event_id)
CHECK (event_id <> prerequisite_event_id)

```

- (event_id) → proof.events (id).
- (prerequisite_event_id) → proof.events (id).

### proof.attempts

Owner CMP-09; mutation category **mutable-technical**. BlockchainTransaction submission attempt identity recorded before remote submission, with uncertain outcome visible.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
event_id uuid NOT NULL
attempt_number integer NOT NULL CHECK (attempt_number > 0)
organization_ref text NOT NULL
channel_name text NOT NULL
chaincode_name text NOT NULL
chaincode_definition_sequence bigint NOT NULL CHECK (chaincode_definition_sequence > 0)
transaction_id text
state text NOT NULL CHECK (state IN ('PREPARED','SUBMITTED','VALIDATED','INVALID','UNKNOWN'))
submitted_at timestamptz
validation_code integer
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (event_id, attempt_number)
UNIQUE (event_id, id)
UNIQUE (channel_name, transaction_id)
CHECK (state = 'PREPARED' OR transaction_id IS NOT NULL)
CHECK (state <> 'VALIDATED' OR (validation_code IS NOT NULL AND validation_code = 0))
CHECK (state <> 'INVALID' OR (validation_code IS NOT NULL AND validation_code <> 0))
```

- (event_id) → proof.events (id).

### proof.confirmations

Owner CMP-09; mutation category **immutable**. One validated matching receipt per logical event, with externally authenticated commit evidence.

```sql
event_id uuid PRIMARY KEY
attempt_id uuid NOT NULL
commitment bytea NOT NULL CHECK (octet_length(commitment) = 32)
validation_code integer NOT NULL CHECK (validation_code = 0)
block_number bigint NOT NULL CHECK (block_number >= 0)
transaction_index integer NOT NULL CHECK (transaction_index >= 0)
receipt_document_version_id uuid NOT NULL
confirmed_at timestamptz NOT NULL
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()

```

- (event_id, attempt_id) → proof.attempts (event_id, id).
- (event_id, commitment) → proof.events (id, commitment).
- (receipt_document_version_id) → evidence.document_versions (id).

### proof.processing

Owner CMP-09; mutation category **mutable-technical**. Reconciliation status/freshness independent of immutable logical proof and attempts.

```sql
event_id uuid PRIMARY KEY
state text NOT NULL CHECK (state IN ('PENDING','SUBMITTED','CONFIRMED','RETRY_REQUIRED','RECONCILIATION_REQUIRED','REJECTED'))
confirmed_event_id uuid
last_reconciled_at timestamptz
next_attempt_at timestamptz
safe_error_code text
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
CHECK (confirmed_event_id IS NULL OR confirmed_event_id = event_id)
CHECK ((state = 'CONFIRMED') = (confirmed_event_id IS NOT NULL))

```

- (event_id) → proof.events (id).
- (confirmed_event_id) → proof.confirmations (event_id).

### ops.command_results

Owner CMP-02; mutation category **immutable**. Durable successful official command identity and semantic digest; conflict is not a new command.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
principal_id uuid NOT NULL
client_operation_id uuid NOT NULL
action_code text NOT NULL
target_id uuid NOT NULL
payload_sha256 bytea NOT NULL CHECK (octet_length(payload_sha256) = 32)
result_manifest_id uuid NOT NULL
policy_version_id uuid NOT NULL
correlation_id uuid NOT NULL
UNIQUE (principal_id, client_operation_id)
```

- (principal_id) → iam.users (id).
- (result_manifest_id) → evidence.manifests (id).
- (policy_version_id) → workflow.policy_versions (id).

### ops.jobs

Owner CMP-09; mutation category **mutable-technical**. Outbox-derived durable delivery with leases, generations, bounded retries and preserved dependencies.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
domain_event_id uuid NOT NULL
consumer_code text NOT NULL
job_kind text NOT NULL
state text NOT NULL CHECK (state IN ('PENDING','LEASED','SUCCEEDED','RETRY_REQUIRED','RECONCILIATION_REQUIRED','REJECTED'))
lease_owner_ref text
lease_generation bigint NOT NULL DEFAULT 0 CHECK (lease_generation >= 0)
lease_until timestamptz
attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0)
next_attempt_at timestamptz NOT NULL
safe_error_code text
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (domain_event_id, consumer_code)
CHECK ((state = 'LEASED') = (lease_owner_ref IS NOT NULL AND lease_until IS NOT NULL))
CHECK ((lease_owner_ref IS NULL) = (lease_until IS NULL))
```

- (domain_event_id) → ops.domain_events (id).

### ops.job_attempts

Owner CMP-09; mutation category **immutable**. Attributable worker result; leases permit duplicates so effect identity remains stable.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
job_id uuid NOT NULL
lease_generation bigint NOT NULL CHECK (lease_generation > 0)
started_at timestamptz NOT NULL
ended_at timestamptz NOT NULL
outcome_code text NOT NULL
result_manifest_id uuid
UNIQUE (job_id, lease_generation)
CHECK (ended_at >= started_at)
```

- (job_id) → ops.jobs (id).
- (result_manifest_id) → evidence.manifests (id).

### ops.notifications

Owner CMP-11; mutation category **mutable-technical**. Notification receipt and delivery status; payload contains only approved minimal template context.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
domain_event_id uuid NOT NULL
recipient_id uuid NOT NULL
channel text NOT NULL CHECK (channel IN ('IN_APP','EMAIL','PUSH','SMS'))
template_code text NOT NULL
private_manifest_id uuid NOT NULL
state text NOT NULL CHECK (state IN ('PENDING','DELIVERED','FAILED','SUPPRESSED'))
read_at timestamptz
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
delivery_job_id uuid
UNIQUE (domain_event_id, recipient_id, channel, template_code)
```

- (domain_event_id) → ops.domain_events (id).
- (recipient_id) → iam.users (id).
- (private_manifest_id) → evidence.manifests (id).
- (delivery_job_id) → ops.jobs (id).

### ops.notification_preferences

Owner CMP-11; mutation category **mutable-root**. Versioned channel consent and protected destination/device evidence.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
user_id uuid NOT NULL
channel text NOT NULL CHECK (channel IN ('IN_APP','EMAIL','PUSH','SMS'))
revision bigint NOT NULL CHECK (revision > 0)
enabled boolean NOT NULL
private_manifest_id uuid NOT NULL
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
UNIQUE (user_id, channel)
```

- (user_id) → iam.users (id).
- (private_manifest_id) → evidence.manifests (id).

### ops.audit_entries

Owner CMP-10; mutation category **immutable**. AuditLog append-only decision/access evidence; checkpoints protect against privileged tampering.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
stream_ref text NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
actor_id uuid
action_code text NOT NULL
resource_kind text NOT NULL
resource_id uuid
correlation_id uuid NOT NULL
private_manifest_id uuid NOT NULL
previous_digest bytea
entry_digest bytea NOT NULL CHECK (octet_length(entry_digest) = 32)
UNIQUE (stream_ref, sequence)
CHECK ((sequence = 1 AND previous_digest IS NULL) OR (sequence > 1 AND previous_digest IS NOT NULL AND octet_length(previous_digest) = 32))
```

- (actor_id) → iam.users (id).
- (private_manifest_id) → evidence.manifests (id).

### ops.audit_checkpoints

Owner CMP-10; mutation category **immutable**. Signed independent audit checkpoint with external protected-copy receipt.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
stream_ref text NOT NULL
through_sequence bigint NOT NULL CHECK (through_sequence > 0)
manifest_id uuid NOT NULL
signature_id uuid NOT NULL
external_copy_receipt_id uuid NOT NULL
UNIQUE (stream_ref, through_sequence)
```

- (signature_id) → evidence.signatures (id).
- (external_copy_receipt_id) → evidence.document_versions (id).
- (manifest_id) → evidence.manifests (id).

### ops.recovery_checkpoints

Owner CMP-12; mutation category **immutable**. Consistent DB/object/key/proof backup-set manifest and separately recorded restore result.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
kind text NOT NULL CHECK (kind IN ('BACKUP_SET','RESTORE_ASSESSMENT'))
predecessor_id uuid
environment_code text NOT NULL
release_ref text NOT NULL
schema_revision text NOT NULL
database_lsn pg_lsn NOT NULL
manifest_id uuid NOT NULL
operator_id uuid NOT NULL
assessment text NOT NULL CHECK (assessment IN ('RECORDED','VERIFIED','INCOMPLETE','FAILED'))

```

- (predecessor_id) → ops.recovery_checkpoints (id).
- (operator_id) → iam.users (id).
- (manifest_id) → evidence.manifests (id).

### iam.browser_sessions

Owner CMP-01; mutation category **mutable-technical**. Opaque cookie lookup digest and encrypted server-side token material; no browser bearer storage.

```sql
id uuid PRIMARY KEY
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
user_id uuid NOT NULL
cookie_digest bytea NOT NULL UNIQUE CHECK (octet_length(cookie_digest) = 32)
token_ciphertext bytea NOT NULL
encryption_key_ref text NOT NULL
expires_at timestamptz NOT NULL
revoked_at timestamptz
updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
CHECK (octet_length(token_ciphertext) > 0)
```

- (user_id) → iam.users (id).

### field.sync_changes

Owner CMP-04; mutation category **immutable**. Per-survey delta log; allocate sequence under survey root lock so cursor advancement cannot skip uncommitted rows.

```sql
survey_id uuid NOT NULL
sequence bigint NOT NULL CHECK (sequence > 0)
change_kind text NOT NULL CHECK (change_kind IN ('SNAPSHOT','ASSIGNMENT','REVOCATION','TOMBSTONE','CONFLICT','RECEIPT'))
manifest_id uuid NOT NULL
created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
PRIMARY KEY (survey_id, sequence)

```

- (survey_id) → field.surveys (id).
- (manifest_id) → evidence.manifests (id).
