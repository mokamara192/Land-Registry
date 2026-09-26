-- SL-DLRBVP Phase 3 schema design, 2026-09-23.
-- REVIEW REFERENCE ONLY: not an applied or production-ready migration.
-- See migration-plan.md and constraints-and-transactions.md before deriving migrations.
-- PostGIS must be installed in public by an authorized extension administrator.
-- No roles, live policies, credentials or registry data are provisioned here.
BEGIN;
SET LOCAL search_path = pg_catalog, public;
CREATE SCHEMA ref;
CREATE SCHEMA iam;
CREATE SCHEMA party;
CREATE SCHEMA evidence;
CREATE SCHEMA workflow;
CREATE SCHEMA registry;
CREATE SCHEMA field;
CREATE SCHEMA gis;
CREATE SCHEMA proof;
CREATE SCHEMA ops;

-- CMP-12; versioned-reference. District, Chiefdom and Community hierarchy; official codes require validation.
CREATE TABLE ref.administrative_units (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    kind text NOT NULL CHECK (kind IN ('DISTRICT','CHIEFDOM','COMMUNITY')),
    parent_id uuid,
    code text NOT NULL,
    name text NOT NULL,
    source_document_version_id uuid,
    retired_at timestamptz,
    revision integer NOT NULL CHECK (revision > 0),
    CHECK (parent_id IS NULL OR parent_id <> id),
    UNIQUE (code, revision)
);

-- CMP-12; versioned-reference. Named tenure classification; availability comes from an approved workflow policy.
CREATE TABLE ref.tenure_types (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    code text NOT NULL,
    label text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    UNIQUE (code, revision)
);

-- CMP-12; versioned-reference. Versioned permitted land-use vocabulary; classification is not title evidence.
CREATE TABLE ref.land_use_types (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    code text NOT NULL,
    label text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    UNIQUE (code, revision)
);

-- CMP-01; mutable-root. Account identity and stable principal coordination row; never a legal party by inference.
CREATE TABLE iam.users (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    issuer text NOT NULL,
    principal_kind text NOT NULL CHECK (principal_kind IN ('HUMAN','SERVICE')),
    subject text NOT NULL,
    person_id uuid,
    state text NOT NULL CHECK (state IN ('ACTIVE','DISABLED','RECOVERY_REQUIRED')),
    authorization_version bigint NOT NULL CHECK (authorization_version > 0),
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (issuer, subject),
    CHECK (principal_kind <> 'SERVICE' OR person_id IS NULL)
);

-- CMP-01; versioned-reference. Role labels with versioned capability templates; no automatic legal mandate.
CREATE TABLE iam.roles (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    code text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    label text NOT NULL,
    UNIQUE (code, revision)
);

-- CMP-01; versioned-reference. Explicit action catalogue.
CREATE TABLE iam.permissions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    code text NOT NULL UNIQUE,
    description text NOT NULL
);

-- CMP-01; immutable. Capability membership of an immutable role revision.
CREATE TABLE iam.role_permissions (
    role_id uuid NOT NULL,
    permission_id uuid NOT NULL,
    PRIMARY KEY (role_id, permission_id)
);

-- CMP-01; mutable-root. Scoped grant root; user and grant roots coordinate privilege changes with commands.
CREATE TABLE iam.grants (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    user_id uuid NOT NULL,
    current_version_id uuid,
    lock_version bigint NOT NULL CHECK (lock_version > 0)
);

-- CMP-01; immutable. Approved capability, scope, validity and revocation snapshot.
CREATE TABLE iam.grant_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    grant_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    permission_id uuid NOT NULL,
    source_role_id uuid,
    scope_kind text NOT NULL CHECK (scope_kind IN ('JURISDICTION','CASE','PARCEL','PARTY','ADMINISTRATION')),
    jurisdiction_id uuid,
    case_id uuid,
    parcel_id uuid,
    party_id uuid,
    state text NOT NULL CHECK (state IN ('ACTIVE','REVOKED')),
    valid_from timestamptz NOT NULL,
    valid_until timestamptz NOT NULL,
    mandate_manifest_id uuid,
    approved_by uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    UNIQUE (grant_id, revision),
    UNIQUE (grant_id, id),
    CHECK (valid_until > valid_from),
    CHECK ((scope_kind = 'JURISDICTION' AND jurisdiction_id IS NOT NULL AND case_id IS NULL AND parcel_id IS NULL AND party_id IS NULL) OR (scope_kind = 'CASE' AND case_id IS NOT NULL AND jurisdiction_id IS NULL AND parcel_id IS NULL AND party_id IS NULL) OR (scope_kind = 'PARCEL' AND parcel_id IS NOT NULL AND jurisdiction_id IS NULL AND case_id IS NULL AND party_id IS NULL) OR (scope_kind = 'PARTY' AND party_id IS NOT NULL AND jurisdiction_id IS NULL AND case_id IS NULL AND parcel_id IS NULL) OR (scope_kind = 'ADMINISTRATION' AND jurisdiction_id IS NULL AND case_id IS NULL AND parcel_id IS NULL AND party_id IS NULL))
);

-- CMP-05; mutable-root. Stable legal party independent of login; family/community representation stays explicit.
CREATE TABLE party.parties (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    kind text NOT NULL CHECK (kind IN ('PERSON','ORGANIZATION','FAMILY','COMMUNITY')),
    current_version_id uuid,
    lock_version bigint NOT NULL CHECK (lock_version > 0)
);

-- CMP-05; immutable. Private identity snapshot through encrypted evidence; no assumed universal national identifier.
CREATE TABLE party.party_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    party_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    private_manifest_id uuid NOT NULL,
    recorded_by uuid NOT NULL,
    UNIQUE (party_id, revision),
    UNIQUE (party_id, id)
);

-- CMP-05; immutable. Person subtype; private attributes are in party versions.
CREATE TABLE party.persons (
    party_id uuid PRIMARY KEY
);

-- CMP-05; immutable. Organization subtype; registration evidence retained privately.
CREATE TABLE party.organizations (
    party_id uuid PRIMARY KEY
);

-- CMP-05; immutable. An organization's recorded institutional capacity; never an automatic statutory mandate.
CREATE TABLE party.institutions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    organization_id uuid NOT NULL,
    capacity_code text NOT NULL,
    mandate_manifest_id uuid NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_until timestamptz,
    CHECK (valid_until IS NULL OR valid_until > valid_from)
);

-- CMP-05; immutable. Address version recorded as private encrypted evidence, with separately permitted geography.
CREATE TABLE party.addresses (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    party_version_id uuid NOT NULL,
    address_kind text NOT NULL,
    private_manifest_id uuid NOT NULL,
    jurisdiction_id uuid
);

-- CMP-05; immutable. Versioned representative capacity and evidence; a withdrawal is a new linked record.
CREATE TABLE party.representations (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    represented_party_id uuid NOT NULL,
    representative_party_id uuid NOT NULL,
    predecessor_id uuid,
    capacity_code text NOT NULL,
    state text NOT NULL CHECK (state IN ('GRANTED','WITHDRAWN')),
    valid_from timestamptz NOT NULL,
    valid_until timestamptz,
    manifest_id uuid NOT NULL,
    recorded_by uuid NOT NULL,
    CHECK (represented_party_id <> representative_party_id),
    CHECK (valid_until IS NULL OR valid_until > valid_from)
);

-- CMP-07; mutable-root. Stable document identity and classification; no bytes in relational columns.
CREATE TABLE evidence.documents (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    classification text NOT NULL CHECK (classification IN ('PRIVATE','RESTRICTED','APPROVED_PUBLIC')),
    retention_policy_id uuid,
    current_version_id uuid,
    created_by uuid NOT NULL
);

-- CMP-07; immutable. Exact immutable object locator, fingerprint and metadata after successful finalization.
CREATE TABLE evidence.document_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    document_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    provider_code text NOT NULL,
    bucket_ref text NOT NULL,
    object_key text NOT NULL,
    object_version text NOT NULL,
    byte_length bigint NOT NULL CHECK (byte_length > 0),
    media_type text NOT NULL,
    sha256 bytea NOT NULL CHECK (octet_length(sha256) = 32),
    encryption_key_ref text NOT NULL,
    finalized_by uuid NOT NULL,
    UNIQUE (document_id, revision),
    UNIQUE (document_id, id),
    UNIQUE (provider_code, bucket_ref, object_key, object_version)
);

-- CMP-07; immutable. Append-only scan/integrity/availability observations; an old clean scan does not override a new hold.
CREATE TABLE evidence.document_checks (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    document_version_id uuid NOT NULL,
    check_kind text NOT NULL CHECK (check_kind IN ('MALWARE','TYPE','INTEGRITY','AVAILABILITY','INCIDENT_HOLD','HOLD_RELEASE')),
    outcome text NOT NULL CHECK (outcome IN ('PASS','FAIL','UNAVAILABLE','HELD','RELEASED')),
    tool_version text NOT NULL,
    result_manifest_id uuid,
    observed_at timestamptz NOT NULL
);

-- CMP-07; mutable-technical. Quarantine upload lease and resumable offsets; not accepted evidence.
CREATE TABLE evidence.upload_sessions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    document_id uuid NOT NULL,
    principal_id uuid NOT NULL,
    client_operation_id uuid NOT NULL,
    staging_locator_ref text NOT NULL,
    provider_upload_ref text,
    state text NOT NULL CHECK (state IN ('UPLOADING','QUARANTINED','VALIDATING','FINALIZED','REJECTED','EXPIRED')),
    expected_length bigint NOT NULL CHECK (expected_length > 0),
    expected_sha256 bytea NOT NULL CHECK (octet_length(expected_sha256) = 32),
    completed_length bigint NOT NULL DEFAULT 0,
    expires_at timestamptz NOT NULL,
    final_version_id uuid,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    CHECK (completed_length BETWEEN 0 AND expected_length),
    CHECK ((state = 'FINALIZED') = (final_version_id IS NOT NULL))
);

-- CMP-07; immutable. Frozen private manifest bytes stored as an encrypted object version; exact canonicalization and digest.
CREATE TABLE evidence.manifests (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    manifest_document_version_id uuid NOT NULL,
    schema_code text NOT NULL,
    canonicalization_code text NOT NULL,
    sha256 bytea NOT NULL CHECK (octet_length(sha256) = 32),
    created_by uuid NOT NULL
);

-- CMP-07; immutable. Ordered immutable membership in a complete evidence manifest.
CREATE TABLE evidence.manifest_items (
    manifest_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal > 0),
    document_version_id uuid NOT NULL,
    purpose_code text NOT NULL,
    PRIMARY KEY (manifest_id, ordinal),
    UNIQUE (manifest_id, document_version_id, purpose_code)
);

-- CMP-07; immutable. DigitalSignature evidence over exact inputs and protected trust context; no signing private key.
CREATE TABLE evidence.signatures (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    manifest_id uuid NOT NULL,
    signed_document_version_id uuid,
    signature_evidence_version_id uuid NOT NULL,
    signer_user_id uuid,
    signer_party_id uuid,
    key_ref text NOT NULL,
    algorithm_code text NOT NULL,
    input_sha256 bytea NOT NULL CHECK (octet_length(input_sha256) = 32),
    policy_version_id uuid NOT NULL,
    claimed_signed_at timestamptz,
    verified_at timestamptz NOT NULL
);

-- CMP-07; immutable. Authorized retention hold/release events independent of an ordinary delete request.
CREATE TABLE evidence.retention_holds (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    document_id uuid NOT NULL,
    predecessor_id uuid,
    kind text NOT NULL CHECK (kind IN ('HOLD','RELEASE','DISPOSITION_AUTHORIZED','DISPOSITION_COMPLETED')),
    decision_id uuid NOT NULL,
    manifest_id uuid NOT NULL
);

-- CMP-02; immutable. Versioned policy interpretation; requires a separately reviewed activation.
CREATE TABLE workflow.policy_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    code text NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    scope_jurisdiction_id uuid,
    tenure_type_id uuid,
    private_manifest_id uuid NOT NULL,
    validation_status text NOT NULL CHECK (validation_status IN ('SYNTHETIC_ONLY','LEGAL_VALIDATION_REQUIRED','VALIDATED')),
    recorded_by uuid NOT NULL,
    UNIQUE (code, revision)
);

-- CMP-02; immutable. Reviewed enable/disable decisions with effective dates; no seeded live policy.
CREATE TABLE workflow.policy_activations (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    policy_version_id uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('ENABLED','DISABLED')),
    effective_at timestamptz NOT NULL,
    approved_by uuid NOT NULL,
    approval_manifest_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    UNIQUE (policy_version_id, sequence)
);

-- CMP-02; mutable-root. Shared case coordination/authorization root; typed details stay in owning tables.
CREATE TABLE workflow.cases (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    kind text NOT NULL CHECK (kind IN ('REGISTRATION','TRANSFER','DISPUTE','RESTRICTION','CORRECTION','CERTIFICATE','ADMINISTRATION')),
    jurisdiction_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    state_code text NOT NULL,
    lock_version bigint NOT NULL CHECK (lock_version > 0),
    prepared_by uuid NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
);

-- CMP-02; immutable. Attributed applicant/operator/witness/consent/representation evidence by version.
CREATE TABLE workflow.case_parties (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    party_id uuid NOT NULL,
    party_version_id uuid NOT NULL,
    capacity_code text NOT NULL,
    representation_id uuid,
    manifest_id uuid NOT NULL,
    UNIQUE (case_id, party_id, capacity_code, manifest_id)
);

-- CMP-02; mutable-root. LandRegistrationApplication root; draft/proposed parcels do not reserve land.
CREATE TABLE workflow.applications (
    case_id uuid PRIMARY KEY,
    reference text NOT NULL UNIQUE,
    applicant_party_id uuid NOT NULL,
    current_version_id uuid
);

-- CMP-02; immutable. Frozen application revisions and proposal evidence; later edits append.
CREATE TABLE workflow.application_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    application_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    manifest_id uuid NOT NULL,
    submitted_by uuid NOT NULL,
    submitted_at timestamptz,
    requested_tenure_type_id uuid NOT NULL,
    UNIQUE (application_id, revision),
    UNIQUE (application_id, id)
);

-- CMP-02; mutable-root. Assigned workflow work and stable reassignment coordination.
CREATE TABLE workflow.tasks (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    assigned_user_id uuid NOT NULL,
    action_code text NOT NULL,
    state text NOT NULL CHECK (state IN ('OPEN','COMPLETED','CANCELLED','REASSIGNED')),
    assignment_version bigint NOT NULL CHECK (assignment_version > 0),
    due_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
);

-- CMP-02; immutable. Attributable transitions, assignments and corrections; case.state_code is a rebuildable head.
CREATE TABLE workflow.case_events (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    from_state text,
    to_state text NOT NULL,
    action_code text NOT NULL,
    actor_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    UNIQUE (case_id, sequence)
);

-- CMP-02; immutable. Approval and reasoned human decision bound to exact evidence, authority and policy.
CREATE TABLE workflow.decisions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    decision_kind text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('APPROVE','REJECT','CORRECTION_REQUIRED','SUSPEND','REVOKE','REINSTATE','RELEASE')),
    preparer_id uuid NOT NULL,
    approver_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    authority_manifest_id uuid NOT NULL,
    assurance_observed_at timestamptz NOT NULL,
    claimed_effective_at timestamptz,
    reason_document_version_id uuid NOT NULL,
    CHECK (preparer_id <> approver_id)
);

-- CMP-02; immutable. PublicNotice evidence and legally specified interval; publication policy must be validated.
CREATE TABLE workflow.public_notices (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    approved_document_version_id uuid NOT NULL,
    publication_manifest_id uuid NOT NULL,
    opens_at timestamptz NOT NULL,
    closes_at timestamptz NOT NULL,
    policy_version_id uuid NOT NULL,
    CHECK (closes_at > opens_at)
);

-- CMP-02; immutable. Private objection intake tied to notice/case; outcome uses an authorized decision.
CREATE TABLE workflow.objections (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    notice_id uuid,
    party_id uuid,
    manifest_id uuid NOT NULL,
    received_at timestamptz NOT NULL
);

-- CMP-02; immutable. External/manual evidence including Payment where applicable; no adapter response is presumed clearance.
CREATE TABLE workflow.external_checks (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('IDENTITY','COURT','TAX','PAYMENT','ENCUMBRANCE','OTHER')),
    source_code text NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('VERIFIED','ADVERSE','UNKNOWN','UNAVAILABLE')),
    observed_at timestamptz NOT NULL,
    expires_at timestamptz,
    manifest_id uuid NOT NULL,
    verified_by uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    CHECK (expires_at IS NULL OR expires_at > observed_at)
);

-- CMP-03; mutable-root. Stable Parcel identity and shared exclusive coordination row; pointers are derived current state.
CREATE TABLE registry.parcels (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    official_number text UNIQUE,
    jurisdiction_id uuid NOT NULL,
    land_use_type_id uuid,
    record_state text NOT NULL CHECK (record_state IN ('PROVISIONAL','REGISTERED','RETIRED','INCIDENT_HELD')),
    current_boundary_id uuid,
    lock_version bigint NOT NULL CHECK (lock_version > 0),
    registered_decision_id uuid,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    CHECK (record_state <> 'REGISTERED' OR (official_number IS NOT NULL AND current_boundary_id IS NOT NULL AND registered_decision_id IS NOT NULL))
);

-- CMP-03; immutable. Authorized split, merge and correction relationships without reusing official numbers.
CREATE TABLE registry.parcel_lineage (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    predecessor_parcel_id uuid NOT NULL,
    successor_parcel_id uuid NOT NULL,
    kind text NOT NULL CHECK (kind IN ('SPLIT','MERGE','CORRECTION')),
    decision_id uuid NOT NULL,
    CHECK (predecessor_parcel_id <> successor_parcel_id),
    UNIQUE (predecessor_parcel_id, successor_parcel_id, decision_id)
);

-- CMP-05; mutable-root. Stable right/right-set on one parcel; multiple layered rights may coexist.
CREATE TABLE registry.land_rights (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    parcel_id uuid NOT NULL,
    right_kind text NOT NULL CHECK (right_kind IN ('OWNERSHIP','LEASE','OTHER_VALIDATED_RIGHT')),
    record_head_id uuid,
    operative_version_id uuid,
    lock_version bigint NOT NULL CHECK (lock_version > 0),
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (parcel_id, id)
);

-- CMP-05; immutable. Complete approved rights snapshot; pending recording and operative legal effect remain distinct.
CREATE TABLE registry.right_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    right_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    predecessor_id uuid,
    tenure_type_id uuid NOT NULL,
    interest_model text NOT NULL CHECK (interest_model IN ('SOLE','FRACTIONAL','UNDIVIDED','COLLECTIVE')),
    right_state text NOT NULL CHECK (right_state IN ('ACTIVE','CLOSED','SUSPENDED')),
    claimed_valid_from timestamptz NOT NULL,
    claimed_valid_until timestamptz,
    decision_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    UNIQUE (right_id, revision),
    UNIQUE (right_id, id),
    CHECK ((revision = 1 AND predecessor_id IS NULL) OR (revision > 1 AND predecessor_id IS NOT NULL)),
    CHECK (claimed_valid_until IS NULL OR claimed_valid_until > claimed_valid_from)
);

-- CMP-05; immutable. OwnershipInterest in a precise right version; exact fractions only where applicable.
CREATE TABLE registry.ownership_interests (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    right_version_id uuid NOT NULL,
    party_id uuid NOT NULL,
    party_version_id uuid NOT NULL,
    capacity_code text NOT NULL,
    fraction_numerator numeric(38,0),
    fraction_denominator numeric(38,0),
    manifest_id uuid NOT NULL,
    UNIQUE (right_version_id, party_id, capacity_code),
    CHECK ((fraction_numerator IS NULL AND fraction_denominator IS NULL) OR (fraction_numerator IS NOT NULL AND fraction_denominator IS NOT NULL AND fraction_numerator > 0 AND fraction_denominator > 0 AND fraction_numerator <= fraction_denominator AND fraction_numerator <> 'NaN'::numeric AND fraction_denominator <> 'NaN'::numeric))
);

-- CMP-05; immutable. OwnershipHistory/legal-effect events; changing effect appends instead of overwriting an old interval.
CREATE TABLE registry.right_effect_events (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    right_id uuid NOT NULL,
    right_version_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    kind text NOT NULL CHECK (kind IN ('RECORDED','PENDING_EFFECT','BECAME_OPERATIVE','ENDED','SUSPENDED','REVERSED','CORRECTED')),
    effective_at timestamptz NOT NULL,
    decision_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    supersedes_event_id uuid,
    UNIQUE (right_id, sequence),
    UNIQUE (right_id, id)
);

-- CMP-05; mutable-root. Transfer/Sale proposal; all affected line outcomes commit atomically under sorted parcel locks.
CREATE TABLE workflow.transfers (
    case_id uuid PRIMARY KEY,
    transfer_kind text NOT NULL CHECK (transfer_kind IN ('SALE','GIFT','SUCCESSION','OTHER_VALIDATED_TRANSFER')),
    manifest_id uuid NOT NULL,
    completion_decision_id uuid,
    completed_at timestamptz,
    CHECK ((completed_at IS NULL) = (completion_decision_id IS NULL))
);

-- CMP-05; immutable. Expected source snapshot and approved target of each transferred right; unchanged holders remain in target snapshot.
CREATE TABLE workflow.transfer_lines (
    transfer_id uuid NOT NULL,
    right_id uuid NOT NULL,
    source_version_id uuid NOT NULL,
    target_version_id uuid NOT NULL,
    PRIMARY KEY (transfer_id, right_id),
    CHECK (source_version_id <> target_version_id)
);

-- CMP-06; mutable-root. Common root for Restriction, Encumbrance, Mortgage and Caveat; covers parcel or specific right.
CREATE TABLE registry.restrictions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    parcel_id uuid NOT NULL,
    right_id uuid,
    kind text NOT NULL CHECK (kind IN ('RESTRICTION','ENCUMBRANCE','MORTGAGE','CAVEAT','DISPUTE_HOLD')),
    case_id uuid NOT NULL,
    current_version_id uuid,
    lock_version bigint NOT NULL CHECK (lock_version > 0)
);

-- CMP-06; immutable. Authorized hold assessment/effect/release, with complete predecessor evidence.
CREATE TABLE registry.restriction_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    restriction_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    predecessor_id uuid,
    state text NOT NULL CHECK (state IN ('ASSESSMENT_REQUIRED','ACTIVE','RELEASED','REJECTED')),
    blocks_transfer boolean NOT NULL,
    valid_from timestamptz NOT NULL,
    valid_until timestamptz,
    decision_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    UNIQUE (restriction_id, revision),
    UNIQUE (restriction_id, id),
    CHECK ((revision = 1 AND predecessor_id IS NULL) OR (revision > 1 AND predecessor_id IS NOT NULL)),
    CHECK (valid_until IS NULL OR valid_until > valid_from),
    CHECK (state <> 'ASSESSMENT_REQUIRED' OR blocks_transfer),
    CHECK (state NOT IN ('RELEASED','REJECTED') OR NOT blocks_transfer)
);

-- CMP-06; mutable-root. Dispute intake/referral root; complaint alone is not a legal hold.
CREATE TABLE workflow.disputes (
    case_id uuid PRIMARY KEY,
    parcel_id uuid NOT NULL,
    right_id uuid,
    intake_manifest_id uuid NOT NULL,
    received_at timestamptz NOT NULL
);

-- CMP-06; immutable. DisputeParty attribution with capacity and exact identity evidence.
CREATE TABLE workflow.dispute_parties (
    dispute_id uuid NOT NULL,
    party_id uuid NOT NULL,
    capacity_code text NOT NULL,
    manifest_id uuid NOT NULL,
    PRIMARY KEY (dispute_id, party_id, capacity_code)
);

-- CMP-06; immutable. DisputeEvidence typed link; decisions are shared case-bound workflow.decisions.
CREATE TABLE workflow.dispute_evidence (
    dispute_id uuid NOT NULL,
    document_version_id uuid NOT NULL,
    submitted_by uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (dispute_id, document_version_id)
);

-- CMP-04; mutable-root. Enrolled device identity and key reference; no private device key.
CREATE TABLE field.devices (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    user_id uuid NOT NULL,
    public_key_evidence_id uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('ACTIVE','REVOKED','RECOVERY_REQUIRED')),
    key_version bigint NOT NULL CHECK (key_version > 0),
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp()
);

-- CMP-04; mutable-root. Survey work root linked to a registration/correction case and optional existing parcel.
CREATE TABLE field.surveys (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    case_id uuid NOT NULL,
    parcel_id uuid,
    assigned_user_id uuid NOT NULL,
    assignment_version bigint NOT NULL CHECK (assignment_version > 0),
    state text NOT NULL CHECK (state IN ('ASSIGNED','IN_PROGRESS','SUBMITTED','UNDER_REVIEW','ACCEPTED','CORRECTION_REQUIRED','REJECTED')),
    accepted_version_id uuid,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    sync_sequence bigint NOT NULL DEFAULT 0 CHECK (sync_sequence >= 0)
);

-- CMP-04; immutable. Complete signed evidence submission; receipt is not qualified survey acceptance.
CREATE TABLE field.survey_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    survey_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    base_version_id uuid,
    device_id uuid NOT NULL,
    surveyed_by uuid NOT NULL,
    assignment_version bigint NOT NULL CHECK (assignment_version > 0),
    manifest_id uuid NOT NULL,
    signature_id uuid NOT NULL,
    capture_started_at timestamptz NOT NULL,
    capture_ended_at timestamptz NOT NULL,
    server_received_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (survey_id, revision),
    UNIQUE (survey_id, id),
    CHECK (capture_ended_at >= capture_started_at)
);

-- CMP-04; immutable. Original numeric observations with source axes/datum/units; unknown CRS remains evidence but cannot be accepted.
CREATE TABLE field.survey_points (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    survey_version_id uuid NOT NULL,
    ordinal integer NOT NULL CHECK (ordinal > 0),
    source_x numeric NOT NULL,
    source_y numeric NOT NULL,
    source_z numeric,
    source_crs_description text NOT NULL,
    source_srid integer,
    axis_order text NOT NULL,
    unit_code text NOT NULL,
    vertical_datum text,
    observed_at timestamptz NOT NULL,
    horizontal_accuracy_m numeric,
    instrument_method text NOT NULL,
    source_manifest_id uuid NOT NULL,
    UNIQUE (survey_version_id, ordinal),
    CHECK (source_x NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric) AND source_y NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric)),
    CHECK (source_z IS NULL OR source_z NOT IN ('NaN'::numeric, 'Infinity'::numeric, '-Infinity'::numeric)),
    CHECK (horizontal_accuracy_m IS NULL OR (horizontal_accuracy_m >= 0 AND horizontal_accuracy_m NOT IN ('NaN'::numeric, 'Infinity'::numeric)))
);

-- CMP-04; immutable. SurveyDocument typed attachment to the exact submitted survey revision.
CREATE TABLE field.survey_documents (
    survey_version_id uuid NOT NULL,
    document_version_id uuid NOT NULL,
    purpose_code text NOT NULL,
    PRIMARY KEY (survey_version_id, document_version_id, purpose_code)
);

-- CMP-04; immutable. Signed bounded offline scope and assignment revision; expiry is not a deletion instruction.
CREATE TABLE field.offline_grants (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    device_id uuid NOT NULL,
    user_id uuid NOT NULL,
    survey_id uuid NOT NULL,
    assignment_version bigint NOT NULL CHECK (assignment_version > 0),
    policy_version_id uuid NOT NULL,
    issued_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    signed_manifest_id uuid NOT NULL,
    CHECK (expires_at > issued_at)
);

-- CMP-04; mutable-technical. Durable principal/operation/payload binding, accepted submission receipt and reviewable conflict.
CREATE TABLE field.sync_operations (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    principal_id uuid NOT NULL,
    client_operation_id uuid NOT NULL,
    device_id uuid NOT NULL,
    survey_id uuid NOT NULL,
    payload_sha256 bytea NOT NULL CHECK (octet_length(payload_sha256) = 32),
    base_version_id uuid,
    submitted_manifest_id uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('SERVER_VALIDATING','ACCEPTED','PARTIAL','RETRY_REQUIRED','CONFLICT','AUTHORIZATION_REQUIRED')),
    accepted_version_id uuid,
    receipt_manifest_id uuid,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (principal_id, client_operation_id),
    CHECK (state <> 'ACCEPTED' OR (accepted_version_id IS NOT NULL AND receipt_manifest_id IS NOT NULL))
);

-- CMP-04; immutable. Preserved base/submitted/server evidence and separately authorized resolution.
CREATE TABLE field.sync_conflicts (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    operation_id uuid NOT NULL,
    base_manifest_id uuid,
    submitted_manifest_id uuid NOT NULL,
    server_manifest_id uuid NOT NULL,
    resolution_decision_id uuid,
    supersedes_conflict_id uuid
);

-- CMP-04; mutable-technical. Opaque server cursor scoped to subject/device/assignment and consistent delta watermark.
CREATE TABLE field.sync_cursors (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    user_id uuid NOT NULL,
    device_id uuid NOT NULL,
    survey_id uuid NOT NULL,
    assignment_version bigint NOT NULL CHECK (assignment_version > 0),
    policy_version_id uuid NOT NULL,
    watermark bigint NOT NULL CHECK (watermark >= 0),
    expires_at timestamptz NOT NULL
);

-- CMP-03; versioned-reference. Reviewed reference-system interpretation; SRID existence alone is not survey acceptance.
CREATE TABLE gis.crs_definitions (
    srid integer PRIMARY KEY,
    is_projected boolean NOT NULL,
    linear_unit_code text NOT NULL,
    authority_definition text NOT NULL,
    control_manifest_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
);

-- CMP-03; immutable. Exact CRS operation, grid and software provenance for reproducible accepted measurement.
CREATE TABLE gis.transformations (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    source_srid integer NOT NULL,
    target_srid integer NOT NULL,
    operation_definition text NOT NULL,
    proj_version text NOT NULL,
    postgis_version text NOT NULL,
    grid_manifest_id uuid NOT NULL,
    control_manifest_id uuid NOT NULL,
    policy_version_id uuid NOT NULL
);

-- CMP-03; immutable. Native proposed geometry may be invalid; rejected/raw evidence remains preserved.
CREATE TABLE gis.proposed_geometries (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    survey_version_id uuid NOT NULL,
    source_geom public.geometry,
    source_srid integer,
    validation_manifest_id uuid NOT NULL,
    CHECK ((source_geom IS NULL) = (source_srid IS NULL)),
    CHECK (source_geom IS NULL OR public.ST_SRID(source_geom) = source_srid)
);

-- CMP-03; immutable. Accepted ParcelBoundary with source lineage, approved projected geometry and derived common search geometry.
CREATE TABLE gis.boundary_versions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    parcel_id uuid NOT NULL,
    revision integer NOT NULL CHECK (revision > 0),
    predecessor_id uuid,
    survey_version_id uuid NOT NULL,
    srid integer NOT NULL,
    geom public.geometry NOT NULL,
    search_geom public.geometry(Geometry,4326) NOT NULL,
    analysis_transformation_id uuid NOT NULL,
    search_transformation_id uuid NOT NULL,
    area_m2 numeric(24,6) NOT NULL,
    perimeter_m numeric(24,6) NOT NULL,
    measurement_method text NOT NULL,
    decision_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    UNIQUE (parcel_id, revision),
    UNIQUE (parcel_id, id),
    CHECK ((revision = 1 AND predecessor_id IS NULL) OR (revision > 1 AND predecessor_id IS NOT NULL)),
    CHECK (public.ST_SRID(geom) = srid AND public.ST_NDims(geom) = 2 AND public.GeometryType(geom) IN ('POLYGON','MULTIPOLYGON') AND NOT public.ST_IsEmpty(geom) AND public.ST_IsValid(geom)),
    CHECK (public.ST_NDims(search_geom) = 2 AND public.GeometryType(search_geom) IN ('POLYGON','MULTIPOLYGON') AND NOT public.ST_IsEmpty(search_geom) AND public.ST_IsValid(search_geom)),
    CHECK (area_m2 > 0 AND area_m2 <> 'NaN'::numeric AND perimeter_m > 0 AND perimeter_m <> 'NaN'::numeric)
);

-- CMP-04; immutable. Licensed offline pack manifest/version with coverage, digest and expiry.
CREATE TABLE gis.map_packs (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    provider_code text NOT NULL,
    license_manifest_id uuid NOT NULL,
    pack_document_version_id uuid NOT NULL,
    coverage public.geometry(Geometry,4326) NOT NULL,
    expires_at timestamptz,
    classification text NOT NULL CHECK (classification IN ('BASEMAP','PRIVATE_OVERLAY')),
    CHECK (public.ST_IsValid(coverage) AND NOT public.ST_IsEmpty(coverage) AND public.GeometryType(coverage) IN ('POLYGON','MULTIPOLYGON'))
);

-- CMP-08; mutable-root. Issuance coordination and publication root; lifecycle and proof processing are independent.
CREATE TABLE registry.certificates (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    parcel_id uuid NOT NULL,
    case_id uuid NOT NULL,
    verification_reference uuid NOT NULL UNIQUE,
    official_number text UNIQUE,
    predecessor_certificate_id uuid,
    preparation_state text NOT NULL CHECK (preparation_state IN ('AUTHORIZED','PREPARING','PENDING_PROOF','PREPARED','FAILED','INELIGIBLE')),
    issued_at timestamptz,
    published_at timestamptz,
    current_lifecycle_event_id uuid,
    signed_document_version_id uuid,
    signature_id uuid,
    template_document_version_id uuid NOT NULL,
    issuance_decision_id uuid NOT NULL,
    lock_version bigint NOT NULL CHECK (lock_version > 0),
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (parcel_id, id),
    CHECK (predecessor_certificate_id IS NULL OR predecessor_certificate_id <> id),
    CHECK (issued_at IS NULL OR (signed_document_version_id IS NOT NULL AND signature_id IS NOT NULL AND current_lifecycle_event_id IS NOT NULL)),
    CHECK (published_at IS NULL OR (issued_at IS NOT NULL AND published_at >= issued_at))
);

-- CMP-08; immutable. Exact covered rights versions; one certificate can cover several compatible rights on its parcel.
CREATE TABLE registry.certificate_rights (
    certificate_id uuid NOT NULL,
    parcel_id uuid NOT NULL,
    right_id uuid NOT NULL,
    right_version_id uuid NOT NULL,
    PRIMARY KEY (certificate_id, right_id)
);

-- CMP-08; immutable. Issued/adverse/reinstatement record; delayed proof cannot override a later adverse event.
CREATE TABLE registry.certificate_lifecycle_events (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    certificate_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    predecessor_id uuid,
    kind text NOT NULL CHECK (kind IN ('CertificateIssued','CertificateSuspended','CertificateReinstated','CertificateRevoked','CertificateSuperseded')),
    resulting_state text NOT NULL CHECK (resulting_state IN ('VALID','SUSPENDED','REVOKED','SUPERSEDED')),
    decision_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    effective_at timestamptz NOT NULL,
    UNIQUE (certificate_id, sequence),
    UNIQUE (certificate_id, id),
    CHECK ((sequence = 1 AND predecessor_id IS NULL AND kind = 'CertificateIssued') OR (sequence > 1 AND predecessor_id IS NOT NULL AND kind <> 'CertificateIssued')),
    CHECK ((kind IN ('CertificateIssued','CertificateReinstated') AND resulting_state = 'VALID') OR (kind = 'CertificateSuspended' AND resulting_state = 'SUSPENDED') OR (kind = 'CertificateRevoked' AND resulting_state = 'REVOKED') OR (kind = 'CertificateSuperseded' AND resulting_state = 'SUPERSEDED'))
);

-- CMP-08; immutable. Specific prerequisite proofs for preparation, issuance, rights and current lifecycle.
CREATE TABLE registry.certificate_proof_requirements (
    certificate_id uuid NOT NULL,
    proof_event_id uuid NOT NULL,
    purpose text NOT NULL CHECK (purpose IN ('EVIDENCE','ISSUANCE','RIGHTS','LIFECYCLE')),
    lifecycle_event_id uuid,
    PRIMARY KEY (certificate_id, proof_event_id, purpose),
    CHECK (purpose NOT IN ('ISSUANCE','LIFECYCLE') OR lifecycle_event_id IS NOT NULL)
);

-- CMP-08; append-retained. Minimal VerificationRecord with observed lifecycle/confidence and approved retention; no public name search log.
CREATE TABLE registry.verification_records (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    certificate_id uuid,
    requester_id uuid,
    outcome text NOT NULL CHECK (outcome IN ('VERIFIED','ADVERSE','PENDING','UNAVAILABLE','INTEGRITY_FAILED','NOT_DISCLOSED')),
    observed_lifecycle_event_id uuid,
    policy_version_id uuid NOT NULL,
    proof_checked_at timestamptz,
    correlation_id uuid NOT NULL,
    expires_at timestamptz NOT NULL,
    CHECK (observed_lifecycle_event_id IS NULL OR certificate_id IS NOT NULL)
);

-- CMP-09; mutable-root. One ordered opaque proof stream for a concrete registry/evidence aggregate.
CREATE TABLE proof.streams (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    public_reference uuid NOT NULL UNIQUE,
    parcel_id uuid,
    right_id uuid,
    certificate_id uuid,
    document_version_id uuid,
    case_id uuid,
    last_allocated_sequence bigint NOT NULL DEFAULT 0 CHECK (last_allocated_sequence >= 0),
    CHECK (num_nonnulls(parcel_id, right_id, certificate_id, document_version_id, case_id) = 1),
    UNIQUE (parcel_id),
    UNIQUE (right_id),
    UNIQUE (certificate_id),
    UNIQUE (document_version_id),
    UNIQUE (case_id)
);

-- CMP-09; immutable. Committed internal semantic event and private snapshot; ledger projection is separate.
CREATE TABLE ops.domain_events (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    event_name text NOT NULL,
    event_version integer NOT NULL CHECK (event_version > 0),
    aggregate_kind text NOT NULL,
    aggregate_id uuid NOT NULL,
    aggregate_version bigint NOT NULL CHECK (aggregate_version > 0),
    actor_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    manifest_id uuid NOT NULL,
    correlation_id uuid NOT NULL,
    causation_id uuid,
    UNIQUE (id, event_name, event_version)
);

-- CMP-09; immutable. BlockchainEvent logical identity with frozen private preimage and nonce; never reconstructed from mutable records.
CREATE TABLE proof.events (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    domain_event_id uuid NOT NULL UNIQUE,
    stream_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    predecessor_event_id uuid,
    schema_code text NOT NULL CHECK (schema_code = 'proof-schema-v1'),
    event_name text NOT NULL,
    event_version integer NOT NULL CHECK (event_version > 0),
    preimage_document_version_id uuid NOT NULL,
    nonce_ciphertext bytea NOT NULL,
    nonce_key_ref text NOT NULL,
    commitment_algorithm text NOT NULL CHECK (commitment_algorithm = 'SHA-256'),
    commitment bytea NOT NULL CHECK (octet_length(commitment) = 32),
    policy_version_id uuid NOT NULL,
    UNIQUE (stream_id, sequence),
    UNIQUE (stream_id, id),
    UNIQUE (id, commitment),
    CHECK ((sequence = 1 AND predecessor_event_id IS NULL) OR (sequence > 1 AND predecessor_event_id IS NOT NULL)),
    CHECK (octet_length(nonce_ciphertext) > 0)
);

-- CMP-09; immutable. Cross-stream proof prerequisites; cycles require service/transaction validation.
CREATE TABLE proof.dependencies (
    event_id uuid NOT NULL,
    prerequisite_event_id uuid NOT NULL,
    PRIMARY KEY (event_id, prerequisite_event_id),
    CHECK (event_id <> prerequisite_event_id)
);

-- CMP-09; mutable-technical. BlockchainTransaction submission attempt identity recorded before remote submission, with uncertain outcome visible.
CREATE TABLE proof.attempts (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    event_id uuid NOT NULL,
    attempt_number integer NOT NULL CHECK (attempt_number > 0),
    organization_ref text NOT NULL,
    channel_name text NOT NULL,
    chaincode_name text NOT NULL,
    chaincode_definition_sequence bigint NOT NULL CHECK (chaincode_definition_sequence > 0),
    transaction_id text,
    state text NOT NULL CHECK (state IN ('PREPARED','SUBMITTED','VALIDATED','INVALID','UNKNOWN')),
    submitted_at timestamptz,
    validation_code integer,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (event_id, attempt_number),
    UNIQUE (event_id, id),
    UNIQUE (channel_name, transaction_id),
    CHECK (state = 'PREPARED' OR transaction_id IS NOT NULL),
    CHECK (state <> 'VALIDATED' OR (validation_code IS NOT NULL AND validation_code = 0)),
    CHECK (state <> 'INVALID' OR (validation_code IS NOT NULL AND validation_code <> 0))
);

-- CMP-09; immutable. One validated matching receipt per logical event, with externally authenticated commit evidence.
CREATE TABLE proof.confirmations (
    event_id uuid PRIMARY KEY,
    attempt_id uuid NOT NULL,
    commitment bytea NOT NULL CHECK (octet_length(commitment) = 32),
    validation_code integer NOT NULL CHECK (validation_code = 0),
    block_number bigint NOT NULL CHECK (block_number >= 0),
    transaction_index integer NOT NULL CHECK (transaction_index >= 0),
    receipt_document_version_id uuid NOT NULL,
    confirmed_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp()
);

-- CMP-09; mutable-technical. Reconciliation status/freshness independent of immutable logical proof and attempts.
CREATE TABLE proof.processing (
    event_id uuid PRIMARY KEY,
    state text NOT NULL CHECK (state IN ('PENDING','SUBMITTED','CONFIRMED','RETRY_REQUIRED','RECONCILIATION_REQUIRED','REJECTED')),
    confirmed_event_id uuid,
    last_reconciled_at timestamptz,
    next_attempt_at timestamptz,
    safe_error_code text,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    CHECK (confirmed_event_id IS NULL OR confirmed_event_id = event_id),
    CHECK ((state = 'CONFIRMED') = (confirmed_event_id IS NOT NULL))
);

-- CMP-02; immutable. Durable successful official command identity and semantic digest; conflict is not a new command.
CREATE TABLE ops.command_results (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    principal_id uuid NOT NULL,
    client_operation_id uuid NOT NULL,
    action_code text NOT NULL,
    target_id uuid NOT NULL,
    payload_sha256 bytea NOT NULL CHECK (octet_length(payload_sha256) = 32),
    result_manifest_id uuid NOT NULL,
    policy_version_id uuid NOT NULL,
    correlation_id uuid NOT NULL,
    UNIQUE (principal_id, client_operation_id)
);

-- CMP-09; mutable-technical. Outbox-derived durable delivery with leases, generations, bounded retries and preserved dependencies.
CREATE TABLE ops.jobs (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    domain_event_id uuid NOT NULL,
    consumer_code text NOT NULL,
    job_kind text NOT NULL,
    state text NOT NULL CHECK (state IN ('PENDING','LEASED','SUCCEEDED','RETRY_REQUIRED','RECONCILIATION_REQUIRED','REJECTED')),
    lease_owner_ref text,
    lease_generation bigint NOT NULL DEFAULT 0 CHECK (lease_generation >= 0),
    lease_until timestamptz,
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    next_attempt_at timestamptz NOT NULL,
    safe_error_code text,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (domain_event_id, consumer_code),
    CHECK ((state = 'LEASED') = (lease_owner_ref IS NOT NULL AND lease_until IS NOT NULL)),
    CHECK ((lease_owner_ref IS NULL) = (lease_until IS NULL))
);

-- CMP-09; immutable. Attributable worker result; leases permit duplicates so effect identity remains stable.
CREATE TABLE ops.job_attempts (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    job_id uuid NOT NULL,
    lease_generation bigint NOT NULL CHECK (lease_generation > 0),
    started_at timestamptz NOT NULL,
    ended_at timestamptz NOT NULL,
    outcome_code text NOT NULL,
    result_manifest_id uuid,
    UNIQUE (job_id, lease_generation),
    CHECK (ended_at >= started_at)
);

-- CMP-11; mutable-technical. Notification receipt and delivery status; payload contains only approved minimal template context.
CREATE TABLE ops.notifications (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    domain_event_id uuid NOT NULL,
    recipient_id uuid NOT NULL,
    channel text NOT NULL CHECK (channel IN ('IN_APP','EMAIL','PUSH','SMS')),
    template_code text NOT NULL,
    private_manifest_id uuid NOT NULL,
    state text NOT NULL CHECK (state IN ('PENDING','DELIVERED','FAILED','SUPPRESSED')),
    read_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    delivery_job_id uuid,
    UNIQUE (domain_event_id, recipient_id, channel, template_code)
);

-- CMP-11; mutable-root. Versioned channel consent and protected destination/device evidence.
CREATE TABLE ops.notification_preferences (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    user_id uuid NOT NULL,
    channel text NOT NULL CHECK (channel IN ('IN_APP','EMAIL','PUSH','SMS')),
    revision bigint NOT NULL CHECK (revision > 0),
    enabled boolean NOT NULL,
    private_manifest_id uuid NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    UNIQUE (user_id, channel)
);

-- CMP-10; immutable. AuditLog append-only decision/access evidence; checkpoints protect against privileged tampering.
CREATE TABLE ops.audit_entries (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    stream_ref text NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    actor_id uuid,
    action_code text NOT NULL,
    resource_kind text NOT NULL,
    resource_id uuid,
    correlation_id uuid NOT NULL,
    private_manifest_id uuid NOT NULL,
    previous_digest bytea,
    entry_digest bytea NOT NULL CHECK (octet_length(entry_digest) = 32),
    UNIQUE (stream_ref, sequence),
    CHECK ((sequence = 1 AND previous_digest IS NULL) OR (sequence > 1 AND previous_digest IS NOT NULL AND octet_length(previous_digest) = 32))
);

-- CMP-10; immutable. Signed independent audit checkpoint with external protected-copy receipt.
CREATE TABLE ops.audit_checkpoints (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    stream_ref text NOT NULL,
    through_sequence bigint NOT NULL CHECK (through_sequence > 0),
    manifest_id uuid NOT NULL,
    signature_id uuid NOT NULL,
    external_copy_receipt_id uuid NOT NULL,
    UNIQUE (stream_ref, through_sequence)
);

-- CMP-12; immutable. Consistent DB/object/key/proof backup-set manifest and separately recorded restore result.
CREATE TABLE ops.recovery_checkpoints (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    kind text NOT NULL CHECK (kind IN ('BACKUP_SET','RESTORE_ASSESSMENT')),
    predecessor_id uuid,
    environment_code text NOT NULL,
    release_ref text NOT NULL,
    schema_revision text NOT NULL,
    database_lsn pg_lsn NOT NULL,
    manifest_id uuid NOT NULL,
    operator_id uuid NOT NULL,
    assessment text NOT NULL CHECK (assessment IN ('RECORDED','VERIFIED','INCOMPLETE','FAILED'))
);

-- CMP-01; mutable-technical. Opaque cookie lookup digest and encrypted server-side token material; no browser bearer storage.
CREATE TABLE iam.browser_sessions (
    id uuid PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    user_id uuid NOT NULL,
    cookie_digest bytea NOT NULL UNIQUE CHECK (octet_length(cookie_digest) = 32),
    token_ciphertext bytea NOT NULL,
    encryption_key_ref text NOT NULL,
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    updated_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    CHECK (octet_length(token_ciphertext) > 0)
);

-- CMP-04; immutable. Per-survey delta log; allocate sequence under survey root lock so cursor advancement cannot skip uncommitted rows.
CREATE TABLE field.sync_changes (
    survey_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence > 0),
    change_kind text NOT NULL CHECK (change_kind IN ('SNAPSHOT','ASSIGNMENT','REVOCATION','TOMBSTONE','CONFLICT','RECEIPT')),
    manifest_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT transaction_timestamp(),
    PRIMARY KEY (survey_id, sequence)
);

-- FK additions follow all tables to resolve reviewed root/version cycles.
ALTER TABLE ref.administrative_units ADD CONSTRAINT fk_001
    FOREIGN KEY (parent_id) REFERENCES ref.administrative_units (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.role_permissions ADD CONSTRAINT fk_002
    FOREIGN KEY (role_id) REFERENCES iam.roles (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.role_permissions ADD CONSTRAINT fk_003
    FOREIGN KEY (permission_id) REFERENCES iam.permissions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grants ADD CONSTRAINT fk_004
    FOREIGN KEY (user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_005
    FOREIGN KEY (grant_id) REFERENCES iam.grants (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_006
    FOREIGN KEY (permission_id) REFERENCES iam.permissions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_007
    FOREIGN KEY (source_role_id) REFERENCES iam.roles (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_008
    FOREIGN KEY (approved_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_009
    FOREIGN KEY (jurisdiction_id) REFERENCES ref.administrative_units (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grants ADD CONSTRAINT fk_010
    FOREIGN KEY (id, current_version_id) REFERENCES iam.grant_versions (grant_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE party.party_versions ADD CONSTRAINT fk_011
    FOREIGN KEY (party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.party_versions ADD CONSTRAINT fk_012
    FOREIGN KEY (recorded_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.parties ADD CONSTRAINT fk_013
    FOREIGN KEY (id, current_version_id) REFERENCES party.party_versions (party_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE party.persons ADD CONSTRAINT fk_014
    FOREIGN KEY (party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.users ADD CONSTRAINT fk_015
    FOREIGN KEY (person_id) REFERENCES party.persons (party_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.organizations ADD CONSTRAINT fk_016
    FOREIGN KEY (party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.institutions ADD CONSTRAINT fk_017
    FOREIGN KEY (organization_id) REFERENCES party.organizations (party_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.addresses ADD CONSTRAINT fk_018
    FOREIGN KEY (party_version_id) REFERENCES party.party_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.addresses ADD CONSTRAINT fk_019
    FOREIGN KEY (jurisdiction_id) REFERENCES ref.administrative_units (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.representations ADD CONSTRAINT fk_020
    FOREIGN KEY (represented_party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.representations ADD CONSTRAINT fk_021
    FOREIGN KEY (representative_party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.representations ADD CONSTRAINT fk_022
    FOREIGN KEY (predecessor_id) REFERENCES party.representations (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.representations ADD CONSTRAINT fk_023
    FOREIGN KEY (recorded_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.documents ADD CONSTRAINT fk_024
    FOREIGN KEY (created_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.document_versions ADD CONSTRAINT fk_025
    FOREIGN KEY (document_id) REFERENCES evidence.documents (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.document_versions ADD CONSTRAINT fk_026
    FOREIGN KEY (finalized_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.documents ADD CONSTRAINT fk_027
    FOREIGN KEY (id, current_version_id) REFERENCES evidence.document_versions (document_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE evidence.document_checks ADD CONSTRAINT fk_028
    FOREIGN KEY (document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.upload_sessions ADD CONSTRAINT fk_029
    FOREIGN KEY (document_id) REFERENCES evidence.documents (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.upload_sessions ADD CONSTRAINT fk_030
    FOREIGN KEY (principal_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.upload_sessions ADD CONSTRAINT fk_031
    FOREIGN KEY (document_id, final_version_id) REFERENCES evidence.document_versions (document_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.manifests ADD CONSTRAINT fk_032
    FOREIGN KEY (manifest_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.manifests ADD CONSTRAINT fk_033
    FOREIGN KEY (created_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.manifest_items ADD CONSTRAINT fk_034
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.manifest_items ADD CONSTRAINT fk_035
    FOREIGN KEY (document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.signatures ADD CONSTRAINT fk_036
    FOREIGN KEY (signed_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.signatures ADD CONSTRAINT fk_037
    FOREIGN KEY (signature_evidence_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.signatures ADD CONSTRAINT fk_038
    FOREIGN KEY (signer_user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.signatures ADD CONSTRAINT fk_039
    FOREIGN KEY (signer_party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.retention_holds ADD CONSTRAINT fk_040
    FOREIGN KEY (document_id) REFERENCES evidence.documents (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.retention_holds ADD CONSTRAINT fk_041
    FOREIGN KEY (predecessor_id) REFERENCES evidence.retention_holds (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_versions ADD CONSTRAINT fk_042
    FOREIGN KEY (scope_jurisdiction_id) REFERENCES ref.administrative_units (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_versions ADD CONSTRAINT fk_043
    FOREIGN KEY (tenure_type_id) REFERENCES ref.tenure_types (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_versions ADD CONSTRAINT fk_044
    FOREIGN KEY (recorded_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_activations ADD CONSTRAINT fk_045
    FOREIGN KEY (approved_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.cases ADD CONSTRAINT fk_046
    FOREIGN KEY (jurisdiction_id) REFERENCES ref.administrative_units (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.cases ADD CONSTRAINT fk_047
    FOREIGN KEY (prepared_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_parties ADD CONSTRAINT fk_048
    FOREIGN KEY (party_id, party_version_id) REFERENCES party.party_versions (party_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_parties ADD CONSTRAINT fk_049
    FOREIGN KEY (representation_id) REFERENCES party.representations (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.applications ADD CONSTRAINT fk_050
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.applications ADD CONSTRAINT fk_051
    FOREIGN KEY (applicant_party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.application_versions ADD CONSTRAINT fk_052
    FOREIGN KEY (application_id) REFERENCES workflow.applications (case_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.application_versions ADD CONSTRAINT fk_053
    FOREIGN KEY (submitted_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.application_versions ADD CONSTRAINT fk_054
    FOREIGN KEY (requested_tenure_type_id) REFERENCES ref.tenure_types (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.applications ADD CONSTRAINT fk_055
    FOREIGN KEY (case_id, current_version_id) REFERENCES workflow.application_versions (application_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE workflow.tasks ADD CONSTRAINT fk_056
    FOREIGN KEY (assigned_user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_events ADD CONSTRAINT fk_057
    FOREIGN KEY (actor_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_058
    FOREIGN KEY (preparer_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_059
    FOREIGN KEY (approver_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_060
    FOREIGN KEY (reason_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.public_notices ADD CONSTRAINT fk_061
    FOREIGN KEY (approved_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.objections ADD CONSTRAINT fk_062
    FOREIGN KEY (notice_id) REFERENCES workflow.public_notices (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.objections ADD CONSTRAINT fk_063
    FOREIGN KEY (party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.external_checks ADD CONSTRAINT fk_064
    FOREIGN KEY (verified_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcels ADD CONSTRAINT fk_065
    FOREIGN KEY (jurisdiction_id) REFERENCES ref.administrative_units (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcels ADD CONSTRAINT fk_066
    FOREIGN KEY (land_use_type_id) REFERENCES ref.land_use_types (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcels ADD CONSTRAINT fk_067
    FOREIGN KEY (registered_decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcel_lineage ADD CONSTRAINT fk_068
    FOREIGN KEY (predecessor_parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcel_lineage ADD CONSTRAINT fk_069
    FOREIGN KEY (successor_parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_versions ADD CONSTRAINT fk_070
    FOREIGN KEY (right_id) REFERENCES registry.land_rights (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_versions ADD CONSTRAINT fk_071
    FOREIGN KEY (right_id, predecessor_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_versions ADD CONSTRAINT fk_072
    FOREIGN KEY (tenure_type_id) REFERENCES ref.tenure_types (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.land_rights ADD CONSTRAINT fk_073
    FOREIGN KEY (id, record_head_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE registry.land_rights ADD CONSTRAINT fk_074
    FOREIGN KEY (id, operative_version_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE registry.ownership_interests ADD CONSTRAINT fk_075
    FOREIGN KEY (right_version_id) REFERENCES registry.right_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.ownership_interests ADD CONSTRAINT fk_076
    FOREIGN KEY (party_id, party_version_id) REFERENCES party.party_versions (party_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_effect_events ADD CONSTRAINT fk_077
    FOREIGN KEY (right_id, right_version_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_effect_events ADD CONSTRAINT fk_078
    FOREIGN KEY (right_id, supersedes_event_id) REFERENCES registry.right_effect_events (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.transfers ADD CONSTRAINT fk_079
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.transfers ADD CONSTRAINT fk_080
    FOREIGN KEY (completion_decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.transfer_lines ADD CONSTRAINT fk_081
    FOREIGN KEY (transfer_id) REFERENCES workflow.transfers (case_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.transfer_lines ADD CONSTRAINT fk_082
    FOREIGN KEY (right_id, source_version_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.transfer_lines ADD CONSTRAINT fk_083
    FOREIGN KEY (right_id, target_version_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restrictions ADD CONSTRAINT fk_084
    FOREIGN KEY (parcel_id, right_id) REFERENCES registry.land_rights (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restriction_versions ADD CONSTRAINT fk_085
    FOREIGN KEY (restriction_id) REFERENCES registry.restrictions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restriction_versions ADD CONSTRAINT fk_086
    FOREIGN KEY (restriction_id, predecessor_id) REFERENCES registry.restriction_versions (restriction_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restrictions ADD CONSTRAINT fk_087
    FOREIGN KEY (id, current_version_id) REFERENCES registry.restriction_versions (restriction_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE workflow.disputes ADD CONSTRAINT fk_088
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.disputes ADD CONSTRAINT fk_089
    FOREIGN KEY (parcel_id, right_id) REFERENCES registry.land_rights (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.dispute_parties ADD CONSTRAINT fk_090
    FOREIGN KEY (dispute_id) REFERENCES workflow.disputes (case_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.dispute_parties ADD CONSTRAINT fk_091
    FOREIGN KEY (party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.dispute_evidence ADD CONSTRAINT fk_092
    FOREIGN KEY (dispute_id) REFERENCES workflow.disputes (case_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.dispute_evidence ADD CONSTRAINT fk_093
    FOREIGN KEY (submitted_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.devices ADD CONSTRAINT fk_094
    FOREIGN KEY (user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.devices ADD CONSTRAINT fk_095
    FOREIGN KEY (public_key_evidence_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.surveys ADD CONSTRAINT fk_096
    FOREIGN KEY (assigned_user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_versions ADD CONSTRAINT fk_097
    FOREIGN KEY (survey_id) REFERENCES field.surveys (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_versions ADD CONSTRAINT fk_098
    FOREIGN KEY (survey_id, base_version_id) REFERENCES field.survey_versions (survey_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_versions ADD CONSTRAINT fk_099
    FOREIGN KEY (device_id) REFERENCES field.devices (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_versions ADD CONSTRAINT fk_100
    FOREIGN KEY (surveyed_by) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_versions ADD CONSTRAINT fk_101
    FOREIGN KEY (signature_id) REFERENCES evidence.signatures (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.surveys ADD CONSTRAINT fk_102
    FOREIGN KEY (id, accepted_version_id) REFERENCES field.survey_versions (survey_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE field.survey_points ADD CONSTRAINT fk_103
    FOREIGN KEY (survey_version_id) REFERENCES field.survey_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_documents ADD CONSTRAINT fk_104
    FOREIGN KEY (survey_version_id) REFERENCES field.survey_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.offline_grants ADD CONSTRAINT fk_105
    FOREIGN KEY (device_id) REFERENCES field.devices (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.offline_grants ADD CONSTRAINT fk_106
    FOREIGN KEY (user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.offline_grants ADD CONSTRAINT fk_107
    FOREIGN KEY (survey_id) REFERENCES field.surveys (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_108
    FOREIGN KEY (principal_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_109
    FOREIGN KEY (device_id) REFERENCES field.devices (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_110
    FOREIGN KEY (survey_id) REFERENCES field.surveys (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_111
    FOREIGN KEY (survey_id, base_version_id) REFERENCES field.survey_versions (survey_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_112
    FOREIGN KEY (survey_id, accepted_version_id) REFERENCES field.survey_versions (survey_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_conflicts ADD CONSTRAINT fk_113
    FOREIGN KEY (operation_id) REFERENCES field.sync_operations (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_conflicts ADD CONSTRAINT fk_114
    FOREIGN KEY (resolution_decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_conflicts ADD CONSTRAINT fk_115
    FOREIGN KEY (supersedes_conflict_id) REFERENCES field.sync_conflicts (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_cursors ADD CONSTRAINT fk_116
    FOREIGN KEY (user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_cursors ADD CONSTRAINT fk_117
    FOREIGN KEY (device_id) REFERENCES field.devices (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_cursors ADD CONSTRAINT fk_118
    FOREIGN KEY (survey_id) REFERENCES field.surveys (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.crs_definitions ADD CONSTRAINT fk_119
    FOREIGN KEY (srid) REFERENCES public.spatial_ref_sys (srid)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.transformations ADD CONSTRAINT fk_120
    FOREIGN KEY (source_srid) REFERENCES gis.crs_definitions (srid)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.transformations ADD CONSTRAINT fk_121
    FOREIGN KEY (target_srid) REFERENCES gis.crs_definitions (srid)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.proposed_geometries ADD CONSTRAINT fk_122
    FOREIGN KEY (survey_version_id) REFERENCES field.survey_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_123
    FOREIGN KEY (survey_version_id) REFERENCES field.survey_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_124
    FOREIGN KEY (srid) REFERENCES gis.crs_definitions (srid)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_125
    FOREIGN KEY (analysis_transformation_id) REFERENCES gis.transformations (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_126
    FOREIGN KEY (search_transformation_id) REFERENCES gis.transformations (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_127
    FOREIGN KEY (parcel_id, predecessor_id) REFERENCES gis.boundary_versions (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcels ADD CONSTRAINT fk_128
    FOREIGN KEY (id, current_boundary_id) REFERENCES gis.boundary_versions (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE gis.map_packs ADD CONSTRAINT fk_129
    FOREIGN KEY (pack_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_130
    FOREIGN KEY (parcel_id, predecessor_certificate_id) REFERENCES registry.certificates (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_131
    FOREIGN KEY (signed_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_132
    FOREIGN KEY (template_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_133
    FOREIGN KEY (signature_id) REFERENCES evidence.signatures (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_134
    FOREIGN KEY (issuance_decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_rights ADD CONSTRAINT fk_135
    FOREIGN KEY (parcel_id, certificate_id) REFERENCES registry.certificates (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_rights ADD CONSTRAINT fk_136
    FOREIGN KEY (parcel_id, right_id) REFERENCES registry.land_rights (parcel_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_rights ADD CONSTRAINT fk_137
    FOREIGN KEY (right_id, right_version_id) REFERENCES registry.right_versions (right_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_lifecycle_events ADD CONSTRAINT fk_138
    FOREIGN KEY (certificate_id) REFERENCES registry.certificates (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_lifecycle_events ADD CONSTRAINT fk_139
    FOREIGN KEY (certificate_id, predecessor_id) REFERENCES registry.certificate_lifecycle_events (certificate_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_140
    FOREIGN KEY (id, current_lifecycle_event_id) REFERENCES registry.certificate_lifecycle_events (certificate_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION DEFERRABLE INITIALLY DEFERRED;
ALTER TABLE registry.certificate_proof_requirements ADD CONSTRAINT fk_141
    FOREIGN KEY (certificate_id) REFERENCES registry.certificates (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_proof_requirements ADD CONSTRAINT fk_142
    FOREIGN KEY (certificate_id, lifecycle_event_id) REFERENCES registry.certificate_lifecycle_events (certificate_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_proof_requirements ADD CONSTRAINT fk_143
    FOREIGN KEY (proof_event_id) REFERENCES proof.events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.verification_records ADD CONSTRAINT fk_144
    FOREIGN KEY (certificate_id) REFERENCES registry.certificates (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.verification_records ADD CONSTRAINT fk_145
    FOREIGN KEY (requester_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.verification_records ADD CONSTRAINT fk_146
    FOREIGN KEY (certificate_id, observed_lifecycle_event_id) REFERENCES registry.certificate_lifecycle_events (certificate_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.streams ADD CONSTRAINT fk_147
    FOREIGN KEY (right_id) REFERENCES registry.land_rights (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.streams ADD CONSTRAINT fk_148
    FOREIGN KEY (certificate_id) REFERENCES registry.certificates (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.domain_events ADD CONSTRAINT fk_149
    FOREIGN KEY (actor_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.domain_events ADD CONSTRAINT fk_150
    FOREIGN KEY (causation_id) REFERENCES ops.domain_events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.events ADD CONSTRAINT fk_151
    FOREIGN KEY (domain_event_id) REFERENCES ops.domain_events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.events ADD CONSTRAINT fk_152
    FOREIGN KEY (stream_id) REFERENCES proof.streams (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.events ADD CONSTRAINT fk_153
    FOREIGN KEY (stream_id, predecessor_event_id) REFERENCES proof.events (stream_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.events ADD CONSTRAINT fk_154
    FOREIGN KEY (preimage_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.dependencies ADD CONSTRAINT fk_155
    FOREIGN KEY (event_id) REFERENCES proof.events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.dependencies ADD CONSTRAINT fk_156
    FOREIGN KEY (prerequisite_event_id) REFERENCES proof.events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.attempts ADD CONSTRAINT fk_157
    FOREIGN KEY (event_id) REFERENCES proof.events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.confirmations ADD CONSTRAINT fk_158
    FOREIGN KEY (event_id, attempt_id) REFERENCES proof.attempts (event_id, id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.confirmations ADD CONSTRAINT fk_159
    FOREIGN KEY (event_id, commitment) REFERENCES proof.events (id, commitment)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.confirmations ADD CONSTRAINT fk_160
    FOREIGN KEY (receipt_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.processing ADD CONSTRAINT fk_161
    FOREIGN KEY (event_id) REFERENCES proof.events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.processing ADD CONSTRAINT fk_162
    FOREIGN KEY (confirmed_event_id) REFERENCES proof.confirmations (event_id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.command_results ADD CONSTRAINT fk_163
    FOREIGN KEY (principal_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.jobs ADD CONSTRAINT fk_164
    FOREIGN KEY (domain_event_id) REFERENCES ops.domain_events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.job_attempts ADD CONSTRAINT fk_165
    FOREIGN KEY (job_id) REFERENCES ops.jobs (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.notifications ADD CONSTRAINT fk_166
    FOREIGN KEY (domain_event_id) REFERENCES ops.domain_events (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.notifications ADD CONSTRAINT fk_167
    FOREIGN KEY (recipient_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.notification_preferences ADD CONSTRAINT fk_168
    FOREIGN KEY (user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.audit_entries ADD CONSTRAINT fk_169
    FOREIGN KEY (actor_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.audit_checkpoints ADD CONSTRAINT fk_170
    FOREIGN KEY (signature_id) REFERENCES evidence.signatures (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.audit_checkpoints ADD CONSTRAINT fk_171
    FOREIGN KEY (external_copy_receipt_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.recovery_checkpoints ADD CONSTRAINT fk_172
    FOREIGN KEY (predecessor_id) REFERENCES ops.recovery_checkpoints (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.recovery_checkpoints ADD CONSTRAINT fk_173
    FOREIGN KEY (operator_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_174
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_175
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_176
    FOREIGN KEY (party_id) REFERENCES party.parties (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_177
    FOREIGN KEY (mandate_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.grant_versions ADD CONSTRAINT fk_178
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.party_versions ADD CONSTRAINT fk_179
    FOREIGN KEY (private_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.institutions ADD CONSTRAINT fk_180
    FOREIGN KEY (mandate_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.addresses ADD CONSTRAINT fk_181
    FOREIGN KEY (private_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE party.representations ADD CONSTRAINT fk_182
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.documents ADD CONSTRAINT fk_183
    FOREIGN KEY (retention_policy_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.document_checks ADD CONSTRAINT fk_184
    FOREIGN KEY (result_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.signatures ADD CONSTRAINT fk_185
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.signatures ADD CONSTRAINT fk_186
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.retention_holds ADD CONSTRAINT fk_187
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE evidence.retention_holds ADD CONSTRAINT fk_188
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_versions ADD CONSTRAINT fk_189
    FOREIGN KEY (private_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_activations ADD CONSTRAINT fk_190
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.policy_activations ADD CONSTRAINT fk_191
    FOREIGN KEY (approval_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.cases ADD CONSTRAINT fk_192
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_parties ADD CONSTRAINT fk_193
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_parties ADD CONSTRAINT fk_194
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.application_versions ADD CONSTRAINT fk_195
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.tasks ADD CONSTRAINT fk_196
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_events ADD CONSTRAINT fk_197
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_events ADD CONSTRAINT fk_198
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.case_events ADD CONSTRAINT fk_199
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_200
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_201
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_202
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.decisions ADD CONSTRAINT fk_203
    FOREIGN KEY (authority_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.public_notices ADD CONSTRAINT fk_204
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.public_notices ADD CONSTRAINT fk_205
    FOREIGN KEY (publication_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.public_notices ADD CONSTRAINT fk_206
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.objections ADD CONSTRAINT fk_207
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.objections ADD CONSTRAINT fk_208
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.external_checks ADD CONSTRAINT fk_209
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.external_checks ADD CONSTRAINT fk_210
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.external_checks ADD CONSTRAINT fk_211
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.parcel_lineage ADD CONSTRAINT fk_212
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.land_rights ADD CONSTRAINT fk_213
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_versions ADD CONSTRAINT fk_214
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_versions ADD CONSTRAINT fk_215
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.ownership_interests ADD CONSTRAINT fk_216
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_effect_events ADD CONSTRAINT fk_217
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.right_effect_events ADD CONSTRAINT fk_218
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.transfers ADD CONSTRAINT fk_219
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restrictions ADD CONSTRAINT fk_220
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restriction_versions ADD CONSTRAINT fk_221
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restriction_versions ADD CONSTRAINT fk_222
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.disputes ADD CONSTRAINT fk_223
    FOREIGN KEY (intake_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.dispute_parties ADD CONSTRAINT fk_224
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.dispute_evidence ADD CONSTRAINT fk_225
    FOREIGN KEY (document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.surveys ADD CONSTRAINT fk_226
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.surveys ADD CONSTRAINT fk_227
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_versions ADD CONSTRAINT fk_228
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_points ADD CONSTRAINT fk_229
    FOREIGN KEY (source_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.survey_documents ADD CONSTRAINT fk_230
    FOREIGN KEY (document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.offline_grants ADD CONSTRAINT fk_231
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.offline_grants ADD CONSTRAINT fk_232
    FOREIGN KEY (signed_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_233
    FOREIGN KEY (submitted_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_operations ADD CONSTRAINT fk_234
    FOREIGN KEY (receipt_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_conflicts ADD CONSTRAINT fk_235
    FOREIGN KEY (base_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_conflicts ADD CONSTRAINT fk_236
    FOREIGN KEY (submitted_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_conflicts ADD CONSTRAINT fk_237
    FOREIGN KEY (server_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_cursors ADD CONSTRAINT fk_238
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.crs_definitions ADD CONSTRAINT fk_239
    FOREIGN KEY (control_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.crs_definitions ADD CONSTRAINT fk_240
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.transformations ADD CONSTRAINT fk_241
    FOREIGN KEY (grid_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.transformations ADD CONSTRAINT fk_242
    FOREIGN KEY (control_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.transformations ADD CONSTRAINT fk_243
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.proposed_geometries ADD CONSTRAINT fk_244
    FOREIGN KEY (validation_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_245
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_246
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.map_packs ADD CONSTRAINT fk_247
    FOREIGN KEY (license_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_248
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_lifecycle_events ADD CONSTRAINT fk_249
    FOREIGN KEY (decision_id) REFERENCES workflow.decisions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_lifecycle_events ADD CONSTRAINT fk_250
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.verification_records ADD CONSTRAINT fk_251
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.streams ADD CONSTRAINT fk_252
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.streams ADD CONSTRAINT fk_253
    FOREIGN KEY (document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.streams ADD CONSTRAINT fk_254
    FOREIGN KEY (case_id) REFERENCES workflow.cases (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.domain_events ADD CONSTRAINT fk_255
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.domain_events ADD CONSTRAINT fk_256
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.events ADD CONSTRAINT fk_257
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.command_results ADD CONSTRAINT fk_258
    FOREIGN KEY (result_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.command_results ADD CONSTRAINT fk_259
    FOREIGN KEY (policy_version_id) REFERENCES workflow.policy_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.job_attempts ADD CONSTRAINT fk_260
    FOREIGN KEY (result_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.notifications ADD CONSTRAINT fk_261
    FOREIGN KEY (private_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.notification_preferences ADD CONSTRAINT fk_262
    FOREIGN KEY (private_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.audit_entries ADD CONSTRAINT fk_263
    FOREIGN KEY (private_manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.audit_checkpoints ADD CONSTRAINT fk_264
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.recovery_checkpoints ADD CONSTRAINT fk_265
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ref.administrative_units ADD CONSTRAINT fk_266
    FOREIGN KEY (source_document_version_id) REFERENCES evidence.document_versions (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE iam.browser_sessions ADD CONSTRAINT fk_267
    FOREIGN KEY (user_id) REFERENCES iam.users (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_changes ADD CONSTRAINT fk_268
    FOREIGN KEY (survey_id) REFERENCES field.surveys (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE field.sync_changes ADD CONSTRAINT fk_269
    FOREIGN KEY (manifest_id) REFERENCES evidence.manifests (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE ops.notifications ADD CONSTRAINT fk_270
    FOREIGN KEY (delivery_job_id) REFERENCES ops.jobs (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.restrictions ADD CONSTRAINT fk_271
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE workflow.disputes ADD CONSTRAINT fk_272
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE gis.boundary_versions ADD CONSTRAINT fk_273
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificates ADD CONSTRAINT fk_274
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE registry.certificate_rights ADD CONSTRAINT fk_275
    FOREIGN KEY (parcel_id) REFERENCES registry.parcels (id)
    ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE proof.events ADD CONSTRAINT fk_276
    FOREIGN KEY (domain_event_id, event_name, event_version) REFERENCES ops.domain_events (id, event_name, event_version)
    ON UPDATE NO ACTION ON DELETE NO ACTION;

-- Explicit access-path and child-FK indexes; validate plans against approved fixtures.
CREATE INDEX ix_cases_work_queue ON workflow.cases USING btree (jurisdiction_id, state_code, created_at, id);
CREATE INDEX ix_tasks_assigned_open ON workflow.tasks USING btree (assigned_user_id, due_at, id) WHERE state = 'OPEN';
CREATE INDEX ix_grants_user ON iam.grants USING btree (user_id, id);
CREATE INDEX ix_parcels_jurisdiction ON registry.parcels USING btree (jurisdiction_id, record_state, id);
CREATE INDEX ix_rights_parcel ON registry.land_rights USING btree (parcel_id, id);
CREATE INDEX ix_interests_party ON registry.ownership_interests USING btree (party_id, right_version_id, id);
CREATE INDEX ix_right_effect_time ON registry.right_effect_events USING btree (right_id, effective_at, created_at, id);
CREATE INDEX ix_restrictions_parcel ON registry.restrictions USING btree (parcel_id, right_id, id);
CREATE INDEX ix_documents_digest ON evidence.document_versions USING btree (sha256, id);
CREATE INDEX ix_document_checks_latest ON evidence.document_checks USING btree (document_version_id, check_kind, observed_at DESC, id);
CREATE INDEX ix_upload_expiry ON evidence.upload_sessions USING btree (expires_at, id) WHERE state IN ('UPLOADING','QUARANTINED','VALIDATING');
CREATE INDEX ix_surveys_assignee ON field.surveys USING btree (assigned_user_id, state, id);
CREATE INDEX ix_boundary_search ON gis.boundary_versions USING gist (search_geom);
CREATE INDEX ix_boundary_native ON gis.boundary_versions USING gist (geom);
CREATE INDEX ix_map_pack_coverage ON gis.map_packs USING gist (coverage);
CREATE INDEX ix_certificates_parcel ON registry.certificates USING btree (parcel_id, id);
CREATE INDEX ix_proof_due ON proof.processing USING btree (next_attempt_at, event_id) WHERE state IN ('PENDING','RETRY_REQUIRED','RECONCILIATION_REQUIRED');
CREATE INDEX ix_jobs_due ON ops.jobs USING btree (next_attempt_at, created_at, id) WHERE state IN ('PENDING','RETRY_REQUIRED');
CREATE INDEX ix_jobs_expired_leases ON ops.jobs USING btree (lease_until, id) WHERE state = 'LEASED';
CREATE INDEX ix_notifications_recipient ON ops.notifications USING btree (recipient_id, created_at DESC, id);
CREATE INDEX ix_audit_resource ON ops.audit_entries USING btree (resource_kind, resource_id, created_at, id);
CREATE INDEX ix_audit_correlation ON ops.audit_entries USING btree (correlation_id, created_at, id);
CREATE INDEX ix_sessions_expiry ON iam.browser_sessions USING btree (expires_at, id);
CREATE INDEX ix_fk_024 ON ref.administrative_units USING btree (parent_id);
CREATE INDEX ix_fk_025 ON iam.role_permissions USING btree (permission_id);
CREATE INDEX ix_fk_026 ON iam.grant_versions USING btree (permission_id);
CREATE INDEX ix_fk_027 ON iam.grant_versions USING btree (source_role_id);
CREATE INDEX ix_fk_028 ON iam.grant_versions USING btree (approved_by);
CREATE INDEX ix_fk_029 ON iam.grant_versions USING btree (jurisdiction_id);
CREATE INDEX ix_fk_030 ON iam.grants USING btree (id, current_version_id);
CREATE INDEX ix_fk_031 ON party.party_versions USING btree (recorded_by);
CREATE INDEX ix_fk_032 ON party.parties USING btree (id, current_version_id);
CREATE INDEX ix_fk_033 ON iam.users USING btree (person_id);
CREATE INDEX ix_fk_034 ON party.institutions USING btree (organization_id);
CREATE INDEX ix_fk_035 ON party.addresses USING btree (party_version_id);
CREATE INDEX ix_fk_036 ON party.addresses USING btree (jurisdiction_id);
CREATE INDEX ix_fk_037 ON party.representations USING btree (represented_party_id);
CREATE INDEX ix_fk_038 ON party.representations USING btree (representative_party_id);
CREATE INDEX ix_fk_039 ON party.representations USING btree (predecessor_id);
CREATE INDEX ix_fk_040 ON party.representations USING btree (recorded_by);
CREATE INDEX ix_fk_041 ON evidence.documents USING btree (created_by);
CREATE INDEX ix_fk_042 ON evidence.document_versions USING btree (finalized_by);
CREATE INDEX ix_fk_043 ON evidence.documents USING btree (id, current_version_id);
CREATE INDEX ix_fk_044 ON evidence.upload_sessions USING btree (document_id);
CREATE INDEX ix_fk_045 ON evidence.upload_sessions USING btree (principal_id);
CREATE INDEX ix_fk_046 ON evidence.upload_sessions USING btree (document_id, final_version_id);
CREATE INDEX ix_fk_047 ON evidence.manifests USING btree (manifest_document_version_id);
CREATE INDEX ix_fk_048 ON evidence.manifests USING btree (created_by);
CREATE INDEX ix_fk_049 ON evidence.manifest_items USING btree (document_version_id);
CREATE INDEX ix_fk_050 ON evidence.signatures USING btree (signed_document_version_id);
CREATE INDEX ix_fk_051 ON evidence.signatures USING btree (signature_evidence_version_id);
CREATE INDEX ix_fk_052 ON evidence.signatures USING btree (signer_user_id);
CREATE INDEX ix_fk_053 ON evidence.signatures USING btree (signer_party_id);
CREATE INDEX ix_fk_054 ON evidence.retention_holds USING btree (document_id);
CREATE INDEX ix_fk_055 ON evidence.retention_holds USING btree (predecessor_id);
CREATE INDEX ix_fk_056 ON workflow.policy_versions USING btree (scope_jurisdiction_id);
CREATE INDEX ix_fk_057 ON workflow.policy_versions USING btree (tenure_type_id);
CREATE INDEX ix_fk_058 ON workflow.policy_versions USING btree (recorded_by);
CREATE INDEX ix_fk_059 ON workflow.policy_activations USING btree (approved_by);
CREATE INDEX ix_fk_060 ON workflow.cases USING btree (prepared_by);
CREATE INDEX ix_fk_061 ON workflow.case_parties USING btree (party_id, party_version_id);
CREATE INDEX ix_fk_062 ON workflow.case_parties USING btree (representation_id);
CREATE INDEX ix_fk_063 ON workflow.applications USING btree (applicant_party_id);
CREATE INDEX ix_fk_064 ON workflow.application_versions USING btree (submitted_by);
CREATE INDEX ix_fk_065 ON workflow.application_versions USING btree (requested_tenure_type_id);
CREATE INDEX ix_fk_066 ON workflow.applications USING btree (case_id, current_version_id);
CREATE INDEX ix_fk_067 ON workflow.tasks USING btree (assigned_user_id);
CREATE INDEX ix_fk_068 ON workflow.case_events USING btree (actor_id);
CREATE INDEX ix_fk_069 ON workflow.decisions USING btree (preparer_id);
CREATE INDEX ix_fk_070 ON workflow.decisions USING btree (approver_id);
CREATE INDEX ix_fk_071 ON workflow.decisions USING btree (reason_document_version_id);
CREATE INDEX ix_fk_072 ON workflow.public_notices USING btree (approved_document_version_id);
CREATE INDEX ix_fk_073 ON workflow.objections USING btree (notice_id);
CREATE INDEX ix_fk_074 ON workflow.objections USING btree (party_id);
CREATE INDEX ix_fk_075 ON workflow.external_checks USING btree (verified_by);
CREATE INDEX ix_fk_076 ON registry.parcels USING btree (land_use_type_id);
CREATE INDEX ix_fk_077 ON registry.parcels USING btree (registered_decision_id);
CREATE INDEX ix_fk_078 ON registry.parcel_lineage USING btree (successor_parcel_id);
CREATE INDEX ix_fk_079 ON registry.right_versions USING btree (right_id, predecessor_id);
CREATE INDEX ix_fk_080 ON registry.right_versions USING btree (tenure_type_id);
CREATE INDEX ix_fk_081 ON registry.land_rights USING btree (id, record_head_id);
CREATE INDEX ix_fk_082 ON registry.land_rights USING btree (id, operative_version_id);
CREATE INDEX ix_fk_083 ON registry.ownership_interests USING btree (party_id, party_version_id);
CREATE INDEX ix_fk_084 ON registry.right_effect_events USING btree (right_id, right_version_id);
CREATE INDEX ix_fk_085 ON registry.right_effect_events USING btree (right_id, supersedes_event_id);
CREATE INDEX ix_fk_086 ON workflow.transfers USING btree (completion_decision_id);
CREATE INDEX ix_fk_087 ON workflow.transfer_lines USING btree (right_id, source_version_id);
CREATE INDEX ix_fk_088 ON workflow.transfer_lines USING btree (right_id, target_version_id);
CREATE INDEX ix_fk_089 ON registry.restriction_versions USING btree (restriction_id, predecessor_id);
CREATE INDEX ix_fk_090 ON registry.restrictions USING btree (id, current_version_id);
CREATE INDEX ix_fk_091 ON workflow.disputes USING btree (parcel_id, right_id);
CREATE INDEX ix_fk_092 ON workflow.dispute_parties USING btree (party_id);
CREATE INDEX ix_fk_093 ON workflow.dispute_evidence USING btree (submitted_by);
CREATE INDEX ix_fk_094 ON field.devices USING btree (user_id);
CREATE INDEX ix_fk_095 ON field.devices USING btree (public_key_evidence_id);
CREATE INDEX ix_fk_096 ON field.survey_versions USING btree (survey_id, base_version_id);
CREATE INDEX ix_fk_097 ON field.survey_versions USING btree (device_id);
CREATE INDEX ix_fk_098 ON field.survey_versions USING btree (surveyed_by);
CREATE INDEX ix_fk_099 ON field.survey_versions USING btree (signature_id);
CREATE INDEX ix_fk_100 ON field.surveys USING btree (id, accepted_version_id);
CREATE INDEX ix_fk_101 ON field.offline_grants USING btree (device_id);
CREATE INDEX ix_fk_102 ON field.offline_grants USING btree (user_id);
CREATE INDEX ix_fk_103 ON field.offline_grants USING btree (survey_id);
CREATE INDEX ix_fk_104 ON field.sync_operations USING btree (device_id);
CREATE INDEX ix_fk_105 ON field.sync_operations USING btree (survey_id);
CREATE INDEX ix_fk_106 ON field.sync_operations USING btree (survey_id, base_version_id);
CREATE INDEX ix_fk_107 ON field.sync_operations USING btree (survey_id, accepted_version_id);
CREATE INDEX ix_fk_108 ON field.sync_conflicts USING btree (operation_id);
CREATE INDEX ix_fk_109 ON field.sync_conflicts USING btree (resolution_decision_id);
CREATE INDEX ix_fk_110 ON field.sync_conflicts USING btree (supersedes_conflict_id);
CREATE INDEX ix_fk_111 ON field.sync_cursors USING btree (user_id);
CREATE INDEX ix_fk_112 ON field.sync_cursors USING btree (device_id);
CREATE INDEX ix_fk_113 ON field.sync_cursors USING btree (survey_id);
CREATE INDEX ix_fk_114 ON gis.transformations USING btree (source_srid);
CREATE INDEX ix_fk_115 ON gis.transformations USING btree (target_srid);
CREATE INDEX ix_fk_116 ON gis.proposed_geometries USING btree (survey_version_id);
CREATE INDEX ix_fk_117 ON gis.boundary_versions USING btree (survey_version_id);
CREATE INDEX ix_fk_118 ON gis.boundary_versions USING btree (srid);
CREATE INDEX ix_fk_119 ON gis.boundary_versions USING btree (analysis_transformation_id);
CREATE INDEX ix_fk_120 ON gis.boundary_versions USING btree (search_transformation_id);
CREATE INDEX ix_fk_121 ON gis.boundary_versions USING btree (parcel_id, predecessor_id);
CREATE INDEX ix_fk_122 ON registry.parcels USING btree (id, current_boundary_id);
CREATE INDEX ix_fk_123 ON gis.map_packs USING btree (pack_document_version_id);
CREATE INDEX ix_fk_124 ON registry.certificates USING btree (parcel_id, predecessor_certificate_id);
CREATE INDEX ix_fk_125 ON registry.certificates USING btree (signed_document_version_id);
CREATE INDEX ix_fk_126 ON registry.certificates USING btree (template_document_version_id);
CREATE INDEX ix_fk_127 ON registry.certificates USING btree (signature_id);
CREATE INDEX ix_fk_128 ON registry.certificates USING btree (issuance_decision_id);
CREATE INDEX ix_fk_129 ON registry.certificate_rights USING btree (parcel_id, certificate_id);
CREATE INDEX ix_fk_130 ON registry.certificate_rights USING btree (parcel_id, right_id);
CREATE INDEX ix_fk_131 ON registry.certificate_rights USING btree (right_id, right_version_id);
CREATE INDEX ix_fk_132 ON registry.certificate_lifecycle_events USING btree (certificate_id, predecessor_id);
CREATE INDEX ix_fk_133 ON registry.certificates USING btree (id, current_lifecycle_event_id);
CREATE INDEX ix_fk_134 ON registry.certificate_proof_requirements USING btree (certificate_id, lifecycle_event_id);
CREATE INDEX ix_fk_135 ON registry.certificate_proof_requirements USING btree (proof_event_id);
CREATE INDEX ix_fk_136 ON registry.verification_records USING btree (certificate_id);
CREATE INDEX ix_fk_137 ON registry.verification_records USING btree (requester_id);
CREATE INDEX ix_fk_138 ON registry.verification_records USING btree (certificate_id, observed_lifecycle_event_id);
CREATE INDEX ix_fk_139 ON ops.domain_events USING btree (actor_id);
CREATE INDEX ix_fk_140 ON ops.domain_events USING btree (causation_id);
CREATE INDEX ix_fk_141 ON proof.events USING btree (stream_id, predecessor_event_id);
CREATE INDEX ix_fk_142 ON proof.events USING btree (preimage_document_version_id);
CREATE INDEX ix_fk_143 ON proof.dependencies USING btree (prerequisite_event_id);
CREATE INDEX ix_fk_144 ON proof.confirmations USING btree (event_id, attempt_id);
CREATE INDEX ix_fk_145 ON proof.confirmations USING btree (event_id, commitment);
CREATE INDEX ix_fk_146 ON proof.confirmations USING btree (receipt_document_version_id);
CREATE INDEX ix_fk_147 ON proof.processing USING btree (confirmed_event_id);
CREATE INDEX ix_fk_148 ON ops.audit_entries USING btree (actor_id);
CREATE INDEX ix_fk_149 ON ops.audit_checkpoints USING btree (signature_id);
CREATE INDEX ix_fk_150 ON ops.audit_checkpoints USING btree (external_copy_receipt_id);
CREATE INDEX ix_fk_151 ON ops.recovery_checkpoints USING btree (predecessor_id);
CREATE INDEX ix_fk_152 ON ops.recovery_checkpoints USING btree (operator_id);
CREATE INDEX ix_fk_153 ON iam.grant_versions USING btree (case_id);
CREATE INDEX ix_fk_154 ON iam.grant_versions USING btree (parcel_id);
CREATE INDEX ix_fk_155 ON iam.grant_versions USING btree (party_id);
CREATE INDEX ix_fk_156 ON iam.grant_versions USING btree (mandate_manifest_id);
CREATE INDEX ix_fk_157 ON iam.grant_versions USING btree (policy_version_id);
CREATE INDEX ix_fk_158 ON party.party_versions USING btree (private_manifest_id);
CREATE INDEX ix_fk_159 ON party.institutions USING btree (mandate_manifest_id);
CREATE INDEX ix_fk_160 ON party.addresses USING btree (private_manifest_id);
CREATE INDEX ix_fk_161 ON party.representations USING btree (manifest_id);
CREATE INDEX ix_fk_162 ON evidence.documents USING btree (retention_policy_id);
CREATE INDEX ix_fk_163 ON evidence.document_checks USING btree (result_manifest_id);
CREATE INDEX ix_fk_164 ON evidence.signatures USING btree (manifest_id);
CREATE INDEX ix_fk_165 ON evidence.signatures USING btree (policy_version_id);
CREATE INDEX ix_fk_166 ON evidence.retention_holds USING btree (decision_id);
CREATE INDEX ix_fk_167 ON evidence.retention_holds USING btree (manifest_id);
CREATE INDEX ix_fk_168 ON workflow.policy_versions USING btree (private_manifest_id);
CREATE INDEX ix_fk_169 ON workflow.policy_activations USING btree (policy_version_id);
CREATE INDEX ix_fk_170 ON workflow.policy_activations USING btree (approval_manifest_id);
CREATE INDEX ix_fk_171 ON workflow.cases USING btree (policy_version_id);
CREATE INDEX ix_fk_172 ON workflow.case_parties USING btree (manifest_id);
CREATE INDEX ix_fk_173 ON workflow.application_versions USING btree (manifest_id);
CREATE INDEX ix_fk_174 ON workflow.tasks USING btree (case_id);
CREATE INDEX ix_fk_175 ON workflow.case_events USING btree (manifest_id);
CREATE INDEX ix_fk_176 ON workflow.case_events USING btree (policy_version_id);
CREATE INDEX ix_fk_177 ON workflow.decisions USING btree (case_id);
CREATE INDEX ix_fk_178 ON workflow.decisions USING btree (policy_version_id);
CREATE INDEX ix_fk_179 ON workflow.decisions USING btree (manifest_id);
CREATE INDEX ix_fk_180 ON workflow.decisions USING btree (authority_manifest_id);
CREATE INDEX ix_fk_181 ON workflow.public_notices USING btree (case_id);
CREATE INDEX ix_fk_182 ON workflow.public_notices USING btree (publication_manifest_id);
CREATE INDEX ix_fk_183 ON workflow.public_notices USING btree (policy_version_id);
CREATE INDEX ix_fk_184 ON workflow.objections USING btree (case_id);
CREATE INDEX ix_fk_185 ON workflow.objections USING btree (manifest_id);
CREATE INDEX ix_fk_186 ON workflow.external_checks USING btree (case_id);
CREATE INDEX ix_fk_187 ON workflow.external_checks USING btree (manifest_id);
CREATE INDEX ix_fk_188 ON workflow.external_checks USING btree (policy_version_id);
CREATE INDEX ix_fk_189 ON registry.parcel_lineage USING btree (decision_id);
CREATE INDEX ix_fk_190 ON registry.right_versions USING btree (decision_id);
CREATE INDEX ix_fk_191 ON registry.right_versions USING btree (manifest_id);
CREATE INDEX ix_fk_192 ON registry.ownership_interests USING btree (manifest_id);
CREATE INDEX ix_fk_193 ON registry.right_effect_events USING btree (decision_id);
CREATE INDEX ix_fk_194 ON registry.right_effect_events USING btree (policy_version_id);
CREATE INDEX ix_fk_195 ON workflow.transfers USING btree (manifest_id);
CREATE INDEX ix_fk_196 ON registry.restrictions USING btree (case_id);
CREATE INDEX ix_fk_197 ON registry.restriction_versions USING btree (decision_id);
CREATE INDEX ix_fk_198 ON registry.restriction_versions USING btree (manifest_id);
CREATE INDEX ix_fk_199 ON workflow.disputes USING btree (intake_manifest_id);
CREATE INDEX ix_fk_200 ON workflow.dispute_parties USING btree (manifest_id);
CREATE INDEX ix_fk_201 ON workflow.dispute_evidence USING btree (document_version_id);
CREATE INDEX ix_fk_202 ON field.surveys USING btree (case_id);
CREATE INDEX ix_fk_203 ON field.surveys USING btree (parcel_id);
CREATE INDEX ix_fk_204 ON field.survey_versions USING btree (manifest_id);
CREATE INDEX ix_fk_205 ON field.survey_points USING btree (source_manifest_id);
CREATE INDEX ix_fk_206 ON field.survey_documents USING btree (document_version_id);
CREATE INDEX ix_fk_207 ON field.offline_grants USING btree (policy_version_id);
CREATE INDEX ix_fk_208 ON field.offline_grants USING btree (signed_manifest_id);
CREATE INDEX ix_fk_209 ON field.sync_operations USING btree (submitted_manifest_id);
CREATE INDEX ix_fk_210 ON field.sync_operations USING btree (receipt_manifest_id);
CREATE INDEX ix_fk_211 ON field.sync_conflicts USING btree (base_manifest_id);
CREATE INDEX ix_fk_212 ON field.sync_conflicts USING btree (submitted_manifest_id);
CREATE INDEX ix_fk_213 ON field.sync_conflicts USING btree (server_manifest_id);
CREATE INDEX ix_fk_214 ON field.sync_cursors USING btree (policy_version_id);
CREATE INDEX ix_fk_215 ON gis.crs_definitions USING btree (control_manifest_id);
CREATE INDEX ix_fk_216 ON gis.crs_definitions USING btree (policy_version_id);
CREATE INDEX ix_fk_217 ON gis.transformations USING btree (grid_manifest_id);
CREATE INDEX ix_fk_218 ON gis.transformations USING btree (control_manifest_id);
CREATE INDEX ix_fk_219 ON gis.transformations USING btree (policy_version_id);
CREATE INDEX ix_fk_220 ON gis.proposed_geometries USING btree (validation_manifest_id);
CREATE INDEX ix_fk_221 ON gis.boundary_versions USING btree (decision_id);
CREATE INDEX ix_fk_222 ON gis.boundary_versions USING btree (manifest_id);
CREATE INDEX ix_fk_223 ON gis.map_packs USING btree (license_manifest_id);
CREATE INDEX ix_fk_224 ON registry.certificates USING btree (case_id);
CREATE INDEX ix_fk_225 ON registry.certificate_lifecycle_events USING btree (decision_id);
CREATE INDEX ix_fk_226 ON registry.certificate_lifecycle_events USING btree (manifest_id);
CREATE INDEX ix_fk_227 ON registry.verification_records USING btree (policy_version_id);
CREATE INDEX ix_fk_228 ON ops.domain_events USING btree (policy_version_id);
CREATE INDEX ix_fk_229 ON ops.domain_events USING btree (manifest_id);
CREATE INDEX ix_fk_230 ON proof.events USING btree (policy_version_id);
CREATE INDEX ix_fk_231 ON ops.command_results USING btree (result_manifest_id);
CREATE INDEX ix_fk_232 ON ops.command_results USING btree (policy_version_id);
CREATE INDEX ix_fk_233 ON ops.job_attempts USING btree (result_manifest_id);
CREATE INDEX ix_fk_234 ON ops.notifications USING btree (private_manifest_id);
CREATE INDEX ix_fk_235 ON ops.notification_preferences USING btree (private_manifest_id);
CREATE INDEX ix_fk_236 ON ops.audit_entries USING btree (private_manifest_id);
CREATE INDEX ix_fk_237 ON ops.audit_checkpoints USING btree (manifest_id);
CREATE INDEX ix_fk_238 ON ops.recovery_checkpoints USING btree (manifest_id);
CREATE INDEX ix_fk_239 ON ref.administrative_units USING btree (source_document_version_id);
CREATE INDEX ix_fk_240 ON iam.browser_sessions USING btree (user_id);
CREATE INDEX ix_fk_241 ON field.sync_changes USING btree (manifest_id);
CREATE INDEX ix_fk_242 ON ops.notifications USING btree (delivery_job_id);

-- Guard immutable rows. This does not seal child collections or enforce legal workflows.
CREATE FUNCTION ops.reject_history_mutation() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog
AS $guard$
BEGIN
    RAISE EXCEPTION 'Historical records require an authorized appended correction' USING ERRCODE = '55000';
END;
$guard$;
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ref.administrative_units
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ref.administrative_units
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ref.tenure_types
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ref.tenure_types
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ref.land_use_types
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ref.land_use_types
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON iam.roles
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON iam.roles
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON iam.permissions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON iam.permissions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON iam.role_permissions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON iam.role_permissions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON iam.grant_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON iam.grant_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON party.party_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON party.party_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON party.persons
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON party.persons
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON party.organizations
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON party.organizations
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON party.institutions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON party.institutions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON party.addresses
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON party.addresses
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON party.representations
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON party.representations
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON evidence.document_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON evidence.document_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON evidence.document_checks
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON evidence.document_checks
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON evidence.manifests
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON evidence.manifests
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON evidence.manifest_items
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON evidence.manifest_items
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON evidence.signatures
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON evidence.signatures
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON evidence.retention_holds
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON evidence.retention_holds
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.policy_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.policy_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.policy_activations
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.policy_activations
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.case_parties
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.case_parties
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.application_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.application_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.case_events
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.case_events
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.decisions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.decisions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.public_notices
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.public_notices
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.objections
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.objections
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.external_checks
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.external_checks
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.parcel_lineage
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.parcel_lineage
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.right_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.right_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.ownership_interests
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.ownership_interests
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.right_effect_events
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.right_effect_events
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.transfer_lines
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.transfer_lines
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.restriction_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.restriction_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.dispute_parties
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.dispute_parties
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON workflow.dispute_evidence
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON workflow.dispute_evidence
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.survey_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.survey_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.survey_points
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.survey_points
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.survey_documents
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.survey_documents
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.offline_grants
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.offline_grants
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.sync_conflicts
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.sync_conflicts
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON gis.crs_definitions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON gis.crs_definitions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON gis.transformations
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON gis.transformations
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON gis.proposed_geometries
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON gis.proposed_geometries
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON gis.boundary_versions
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON gis.boundary_versions
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON gis.map_packs
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON gis.map_packs
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.certificate_rights
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.certificate_rights
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.certificate_lifecycle_events
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.certificate_lifecycle_events
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON registry.certificate_proof_requirements
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON registry.certificate_proof_requirements
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ops.domain_events
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ops.domain_events
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON proof.events
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON proof.events
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON proof.dependencies
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON proof.dependencies
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON proof.confirmations
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON proof.confirmations
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ops.command_results
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ops.command_results
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ops.job_attempts
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ops.job_attempts
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ops.audit_entries
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ops.audit_entries
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ops.audit_checkpoints
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ops.audit_checkpoints
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON ops.recovery_checkpoints
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON ops.recovery_checkpoints
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history BEFORE UPDATE OR DELETE ON field.sync_changes
    FOR EACH ROW EXECUTE FUNCTION ops.reject_history_mutation();
CREATE TRIGGER protect_history_truncate BEFORE TRUNCATE ON field.sync_changes
    FOR EACH STATEMENT EXECUTE FUNCTION ops.reject_history_mutation();

-- Default-deny boundary. No runtime policies or grants are delivered in this design.
ALTER TABLE ref.administrative_units ENABLE ROW LEVEL SECURITY;
ALTER TABLE ref.administrative_units FORCE ROW LEVEL SECURITY;
ALTER TABLE ref.tenure_types ENABLE ROW LEVEL SECURITY;
ALTER TABLE ref.tenure_types FORCE ROW LEVEL SECURITY;
ALTER TABLE ref.land_use_types ENABLE ROW LEVEL SECURITY;
ALTER TABLE ref.land_use_types FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.users FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.roles FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.permissions FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.role_permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.role_permissions FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.grants FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.grant_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.grant_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE party.parties ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.parties FORCE ROW LEVEL SECURITY;
ALTER TABLE party.party_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.party_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE party.persons ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.persons FORCE ROW LEVEL SECURITY;
ALTER TABLE party.organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.organizations FORCE ROW LEVEL SECURITY;
ALTER TABLE party.institutions ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.institutions FORCE ROW LEVEL SECURITY;
ALTER TABLE party.addresses ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.addresses FORCE ROW LEVEL SECURITY;
ALTER TABLE party.representations ENABLE ROW LEVEL SECURITY;
ALTER TABLE party.representations FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.documents FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.document_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.document_checks ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.document_checks FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.upload_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.upload_sessions FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.manifests ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.manifests FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.manifest_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.manifest_items FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.signatures ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.signatures FORCE ROW LEVEL SECURITY;
ALTER TABLE evidence.retention_holds ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence.retention_holds FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.policy_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.policy_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.policy_activations ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.policy_activations FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.cases ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.cases FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.case_parties ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.case_parties FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.applications ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.applications FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.application_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.application_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.tasks FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.case_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.case_events FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.decisions ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.decisions FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.public_notices ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.public_notices FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.objections ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.objections FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.external_checks ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.external_checks FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.parcels ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.parcels FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.parcel_lineage ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.parcel_lineage FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.land_rights ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.land_rights FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.right_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.right_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.ownership_interests ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.ownership_interests FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.right_effect_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.right_effect_events FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.transfers ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.transfers FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.transfer_lines ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.transfer_lines FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.restrictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.restrictions FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.restriction_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.restriction_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.disputes ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.disputes FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.dispute_parties ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.dispute_parties FORCE ROW LEVEL SECURITY;
ALTER TABLE workflow.dispute_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE workflow.dispute_evidence FORCE ROW LEVEL SECURITY;
ALTER TABLE field.devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.devices FORCE ROW LEVEL SECURITY;
ALTER TABLE field.surveys ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.surveys FORCE ROW LEVEL SECURITY;
ALTER TABLE field.survey_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.survey_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE field.survey_points ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.survey_points FORCE ROW LEVEL SECURITY;
ALTER TABLE field.survey_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.survey_documents FORCE ROW LEVEL SECURITY;
ALTER TABLE field.offline_grants ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.offline_grants FORCE ROW LEVEL SECURITY;
ALTER TABLE field.sync_operations ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.sync_operations FORCE ROW LEVEL SECURITY;
ALTER TABLE field.sync_conflicts ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.sync_conflicts FORCE ROW LEVEL SECURITY;
ALTER TABLE field.sync_cursors ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.sync_cursors FORCE ROW LEVEL SECURITY;
ALTER TABLE gis.crs_definitions ENABLE ROW LEVEL SECURITY;
ALTER TABLE gis.crs_definitions FORCE ROW LEVEL SECURITY;
ALTER TABLE gis.transformations ENABLE ROW LEVEL SECURITY;
ALTER TABLE gis.transformations FORCE ROW LEVEL SECURITY;
ALTER TABLE gis.proposed_geometries ENABLE ROW LEVEL SECURITY;
ALTER TABLE gis.proposed_geometries FORCE ROW LEVEL SECURITY;
ALTER TABLE gis.boundary_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE gis.boundary_versions FORCE ROW LEVEL SECURITY;
ALTER TABLE gis.map_packs ENABLE ROW LEVEL SECURITY;
ALTER TABLE gis.map_packs FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.certificates ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.certificates FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.certificate_rights ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.certificate_rights FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.certificate_lifecycle_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.certificate_lifecycle_events FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.certificate_proof_requirements ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.certificate_proof_requirements FORCE ROW LEVEL SECURITY;
ALTER TABLE registry.verification_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE registry.verification_records FORCE ROW LEVEL SECURITY;
ALTER TABLE proof.streams ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof.streams FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.domain_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.domain_events FORCE ROW LEVEL SECURITY;
ALTER TABLE proof.events ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof.events FORCE ROW LEVEL SECURITY;
ALTER TABLE proof.dependencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof.dependencies FORCE ROW LEVEL SECURITY;
ALTER TABLE proof.attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof.attempts FORCE ROW LEVEL SECURITY;
ALTER TABLE proof.confirmations ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof.confirmations FORCE ROW LEVEL SECURITY;
ALTER TABLE proof.processing ENABLE ROW LEVEL SECURITY;
ALTER TABLE proof.processing FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.command_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.command_results FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.jobs FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.job_attempts ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.job_attempts FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.notifications FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.notification_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.notification_preferences FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.audit_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.audit_entries FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.audit_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.audit_checkpoints FORCE ROW LEVEL SECURITY;
ALTER TABLE ops.recovery_checkpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE ops.recovery_checkpoints FORCE ROW LEVEL SECURITY;
ALTER TABLE iam.browser_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE iam.browser_sessions FORCE ROW LEVEL SECURITY;
ALTER TABLE field.sync_changes ENABLE ROW LEVEL SECURITY;
ALTER TABLE field.sync_changes FORCE ROW LEVEL SECURITY;
REVOKE ALL ON SCHEMA ref FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA ref FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ref FROM PUBLIC;
REVOKE ALL ON SCHEMA iam FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA iam FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA iam FROM PUBLIC;
REVOKE ALL ON SCHEMA party FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA party FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA party FROM PUBLIC;
REVOKE ALL ON SCHEMA evidence FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA evidence FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA evidence FROM PUBLIC;
REVOKE ALL ON SCHEMA workflow FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA workflow FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA workflow FROM PUBLIC;
REVOKE ALL ON SCHEMA registry FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA registry FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA registry FROM PUBLIC;
REVOKE ALL ON SCHEMA field FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA field FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA field FROM PUBLIC;
REVOKE ALL ON SCHEMA gis FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA gis FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA gis FROM PUBLIC;
REVOKE ALL ON SCHEMA proof FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA proof FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA proof FROM PUBLIC;
REVOKE ALL ON SCHEMA ops FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA ops FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA ops FROM PUBLIC;
COMMIT;

-- No sample INSERTs, grants, down-migration, DROP, or infrastructure commands follow.
