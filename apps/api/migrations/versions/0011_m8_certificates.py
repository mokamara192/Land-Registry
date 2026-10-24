"""PR1-M8 prototype certificates, certificate ledger events and public verification log.

Revision ID: 0011_m8_certificates
Revises: 0010_m7_fabric_anchoring

Additive only. Nothing created by M3-M7 is dropped, rewritten or backfilled;
migration 0010 is untouched. No certificate is created by this migration.

* ``certificates`` holds one immutable certificate snapshot per issuance: the
  canonical snapshot (hash-checked by a CHECK constraint), the server-generated
  certificate number and opaque public verification id, and - written exactly
  once - the stored PDF artefact (object key, size, SHA-256 of the exact bytes).
  Lifecycle: PREPARING -> PENDING_ANCHOR -> ISSUED -> REVOKED | SUPERSEDED,
  with FAILED for an unrecoverable ledger refusal. ISSUED requires a confirmed
  ledger commitment; a certificate requires an ANCHORED registration anchor.
  At most one live (PREPARING / PENDING_ANCHOR / ISSUED) certificate per
  parcel; M9 transfers will SUPERSEDE it and issue a new one.
* ``certificate_ledger_events`` holds the ledger commitments (ISSUE, REVOKE)
  and their delivery state, mirroring ``registration_anchors``.
* ``blockchain_transactions`` (the M7 attempt log) is generalised to reference
  either a registration anchor or a certificate ledger event - not duplicated.
* ``certificate_events`` is the append-only certificate history.
* ``certificate_verifications`` is the public verification log required by
  ADR-0010 (hashed client and lookup value only).
* ``audit_events`` accepts the ``CERTIFICATE`` resource type.

PROTOTYPE: a certificate is NOT A LEGALLY BINDING LAND TITLE.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0011_m8_certificates"
down_revision: str | None = "0010_m7_fabric_anchoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Certificates: immutable snapshot + write-once artefact + lifecycle.
-- ---------------------------------------------------------------------------
CREATE TABLE certificates (
    id                          uuid PRIMARY KEY,
    certificate_number          text NOT NULL,
    public_verification_id      text NOT NULL,
    certificate_schema          text NOT NULL,
    snapshot_schema             text NOT NULL,
    template_version            text NOT NULL,
    issuance_context            text NOT NULL DEFAULT 'INITIAL_REGISTRATION',
    parcel_id                   uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    registration_decision_id    uuid NOT NULL REFERENCES registration_decisions (id) ON DELETE RESTRICT,
    registration_application_id uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    registration_anchor_id      uuid NOT NULL REFERENCES registration_anchors (id) ON DELETE RESTRICT,
    ownership_state_ref         text NOT NULL,
    -- Immutable snapshot (docs/prototype/CERTIFICATE-SPECIFICATION.md).
    snapshot_canonical          text NOT NULL,
    snapshot_sha256             char(64) NOT NULL,
    -- Server UTC time the snapshot and PDF were generated (printed on the PDF).
    generated_at                timestamptz NOT NULL,
    status                      text NOT NULL DEFAULT 'PREPARING',
    -- Stored artefact: the exact PDF bytes whose SHA-256 is anchored. Write-once.
    pdf_object_key              text,
    pdf_sha256                  char(64),
    pdf_size_bytes              integer,
    pdf_etag                    text,
    pdf_stored_at               timestamptz,
    -- Lifecycle facts.
    issued_at                   timestamptz,
    revoked_at                  timestamptz,
    revoked_by_subject          text,
    revocation_reason_code      text,
    revocation_reason           text,
    superseded_at               timestamptz,
    superseded_by_certificate_id uuid REFERENCES certificates (id) ON DELETE RESTRICT,
    failed_at                   timestamptz,
    failure_class               text,
    -- Request identity.
    requested_by_subject        text NOT NULL,
    idempotency_key             text NOT NULL,
    request_sha256              char(64) NOT NULL,
    correlation_id              text,
    created_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    version                     integer NOT NULL DEFAULT 1,
    CONSTRAINT certificates_number_key UNIQUE (certificate_number),
    CONSTRAINT certificates_public_id_key UNIQUE (public_verification_id),
    CONSTRAINT certificates_parcel_idempotency_key UNIQUE (parcel_id, idempotency_key),
    CONSTRAINT certificates_number_shape CHECK (
        certificate_number ~ '^SLP-[0-9]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$'
    ),
    CONSTRAINT certificates_public_id_shape CHECK (public_verification_id ~ '^[A-Za-z0-9_-]{32}$'),
    CONSTRAINT certificates_schema CHECK (certificate_schema = 'sl-dlrbvp/certificate-anchor/v1'),
    CONSTRAINT certificates_snapshot_schema CHECK (snapshot_schema = 'sl-dlrbvp/certificate-snapshot/v1'),
    CONSTRAINT certificates_template_version CHECK (template_version ~ '^[a-z0-9][a-z0-9./-]{2,63}$'),
    -- M9 widens this vocabulary (TRANSFER) together with the chaincode.
    CONSTRAINT certificates_issuance_context CHECK (issuance_context = 'INITIAL_REGISTRATION'),
    CONSTRAINT certificates_ownership_state_ref CHECK (
        ownership_state_ref ~ '^osr:v1:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    ),
    CONSTRAINT certificates_status CHECK (
        status IN ('PREPARING', 'PENDING_ANCHOR', 'ISSUED', 'REVOKED', 'SUPERSEDED', 'FAILED')
    ),
    CONSTRAINT certificates_snapshot_hash_matches CHECK (
        snapshot_sha256 = encode(sha256(convert_to(snapshot_canonical, 'UTF8')), 'hex')
    ),
    CONSTRAINT certificates_snapshot_bounded CHECK (length(snapshot_canonical) <= 16000),
    CONSTRAINT certificates_sha256_shape CHECK (
        snapshot_sha256 ~ '^[0-9a-f]{64}$' AND (pdf_sha256 IS NULL OR pdf_sha256 ~ '^[0-9a-f]{64}$')
        AND request_sha256 ~ '^[0-9a-f]{64}$'
    ),
    -- The artefact columns are set together or not at all.
    CONSTRAINT certificates_artefact_paired CHECK (
        (pdf_object_key IS NULL) = (pdf_sha256 IS NULL)
        AND (pdf_sha256 IS NULL) = (pdf_size_bytes IS NULL)
        AND (pdf_sha256 IS NULL) = (pdf_stored_at IS NULL)
    ),
    CONSTRAINT certificates_artefact_bounded CHECK (
        pdf_size_bytes IS NULL OR (pdf_size_bytes > 0 AND pdf_size_bytes <= 5242880)
    ),
    -- Object keys are opaque: bucket area / date / uuid4.pdf. No personal data.
    CONSTRAINT certificates_object_key_shape CHECK (
        pdf_object_key IS NULL OR pdf_object_key ~ '^certificates/[0-9]{4}/[0-9]{2}/[0-9]{2}/[0-9a-f-]{36}\.pdf$'
    ),
    CONSTRAINT certificates_preparing_shape CHECK (status <> 'PREPARING' OR pdf_sha256 IS NULL),
    CONSTRAINT certificates_artefact_required CHECK (
        status IN ('PREPARING', 'FAILED') OR pdf_sha256 IS NOT NULL
    ),
    CONSTRAINT certificates_issued_shape CHECK (
        status NOT IN ('ISSUED', 'REVOKED', 'SUPERSEDED') OR issued_at IS NOT NULL
    ),
    CONSTRAINT certificates_revoked_shape CHECK (
        (status = 'REVOKED') = (revoked_at IS NOT NULL)
        AND (revoked_at IS NULL) = (revoked_by_subject IS NULL)
        AND (revoked_at IS NULL) = (revocation_reason_code IS NULL)
        AND (revoked_at IS NULL) = (revocation_reason IS NULL)
    ),
    CONSTRAINT certificates_revocation_reason CHECK (
        revocation_reason_code IS NULL OR revocation_reason_code IN
            ('ISSUED_IN_ERROR', 'DATA_CORRECTION_REQUIRED', 'FRAUD_SUSPECTED', 'SYNTHETIC_TEST')
    ),
    CONSTRAINT certificates_revocation_reason_text CHECK (
        revocation_reason IS NULL OR length(btrim(revocation_reason)) BETWEEN 1 AND 2000
    ),
    CONSTRAINT certificates_superseded_shape CHECK (
        (status = 'SUPERSEDED') = (superseded_at IS NOT NULL)
        AND (superseded_by_certificate_id IS NULL OR status = 'SUPERSEDED')
    ),
    CONSTRAINT certificates_failed_shape CHECK (
        (status = 'FAILED') = (failed_at IS NOT NULL)
        AND (failure_class IS NULL OR failure_class ~ '^[A-Z][A-Z_]{2,63}$')
    ),
    CONSTRAINT certificates_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT certificates_correlation_length CHECK (correlation_id IS NULL OR length(correlation_id) <= 128)
);
-- At most one live certificate per parcel (registration -> one certificate at a time).
CREATE UNIQUE INDEX certificates_live_per_parcel
    ON certificates (parcel_id) WHERE status IN ('PREPARING', 'PENDING_ANCHOR', 'ISSUED');
CREATE INDEX certificates_parcel_idx ON certificates (parcel_id, created_at);
CREATE INDEX certificates_status_idx ON certificates (status, updated_at);

COMMENT ON TABLE certificates IS
    'PR1-M8 prototype certificates. PROTOTYPE - NOT A LEGALLY BINDING LAND TITLE. '
    'Snapshot and artefact are immutable; status follows the documented lifecycle.';

CREATE OR REPLACE FUNCTION sl_certificates_insert_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM registration_anchors a
          JOIN registration_decisions d ON d.id = a.registration_decision_id
          JOIN parcels p ON p.id = a.parcel_id
         WHERE a.id = NEW.registration_anchor_id
           AND a.status = 'ANCHORED'
           AND a.parcel_id = NEW.parcel_id
           AND a.registration_decision_id = NEW.registration_decision_id
           AND a.registration_application_id = NEW.registration_application_id
           AND a.ownership_state_ref = NEW.ownership_state_ref
           AND d.decision = 'APPROVED'
           AND p.status = 'REGISTERED'
           AND p.ledger_status = 'ANCHORED'
    ) THEN
        RAISE EXCEPTION 'a certificate requires an ANCHORED registration of a REGISTERED parcel'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status <> 'PREPARING' OR NEW.pdf_sha256 IS NOT NULL OR NEW.issued_at IS NOT NULL
       OR NEW.revoked_at IS NOT NULL OR NEW.superseded_at IS NOT NULL OR NEW.failed_at IS NOT NULL THEN
        RAISE EXCEPTION 'a new certificate starts PREPARING with no artefact or lifecycle facts'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER certificates_insert_guard BEFORE INSERT ON certificates
    FOR EACH ROW EXECUTE FUNCTION sl_certificates_insert_guard();

CREATE OR REPLACE FUNCTION sl_certificates_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.certificate_number, NEW.public_verification_id, NEW.certificate_schema,
        NEW.snapshot_schema, NEW.template_version, NEW.issuance_context, NEW.parcel_id,
        NEW.registration_decision_id, NEW.registration_application_id, NEW.registration_anchor_id,
        NEW.ownership_state_ref, NEW.snapshot_canonical, NEW.snapshot_sha256, NEW.generated_at,
        NEW.requested_by_subject, NEW.idempotency_key, NEW.request_sha256, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.certificate_number, OLD.public_verification_id, OLD.certificate_schema,
        OLD.snapshot_schema, OLD.template_version, OLD.issuance_context, OLD.parcel_id,
        OLD.registration_decision_id, OLD.registration_application_id, OLD.registration_anchor_id,
        OLD.ownership_state_ref, OLD.snapshot_canonical, OLD.snapshot_sha256, OLD.generated_at,
        OLD.requested_by_subject, OLD.idempotency_key, OLD.request_sha256, OLD.created_at) THEN
        RAISE EXCEPTION 'certificate % snapshot is immutable', OLD.certificate_number
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    -- The artefact is written exactly once, on PREPARING -> PENDING_ANCHOR.
    IF OLD.pdf_sha256 IS NOT NULL AND (NEW.pdf_object_key, NEW.pdf_sha256, NEW.pdf_size_bytes,
            NEW.pdf_etag, NEW.pdf_stored_at)
          IS DISTINCT FROM (OLD.pdf_object_key, OLD.pdf_sha256, OLD.pdf_size_bytes,
            OLD.pdf_etag, OLD.pdf_stored_at) THEN
        RAISE EXCEPTION 'certificate % artefact is immutable', OLD.certificate_number
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.pdf_sha256 IS NULL AND NEW.pdf_sha256 IS NOT NULL
       AND NOT (OLD.status = 'PREPARING' AND NEW.status = 'PENDING_ANCHOR') THEN
        RAISE EXCEPTION 'certificate artefact may only be recorded on PREPARING -> PENDING_ANCHOR'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    -- Lifecycle facts are written once, by their own transition.
    IF (OLD.issued_at IS NOT NULL AND NEW.issued_at IS DISTINCT FROM OLD.issued_at)
       OR (OLD.revoked_at IS NOT NULL AND (NEW.revoked_at, NEW.revoked_by_subject,
              NEW.revocation_reason_code, NEW.revocation_reason)
              IS DISTINCT FROM (OLD.revoked_at, OLD.revoked_by_subject,
              OLD.revocation_reason_code, OLD.revocation_reason))
       OR (OLD.superseded_at IS NOT NULL AND (NEW.superseded_at, NEW.superseded_by_certificate_id)
              IS DISTINCT FROM (OLD.superseded_at, OLD.superseded_by_certificate_id))
       OR (OLD.failed_at IS NOT NULL AND (NEW.failed_at, NEW.failure_class)
              IS DISTINCT FROM (OLD.failed_at, OLD.failure_class)) THEN
        RAISE EXCEPTION 'certificate % lifecycle facts are immutable', OLD.certificate_number
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
           (OLD.status = 'PREPARING' AND NEW.status IN ('PENDING_ANCHOR', 'FAILED'))
        OR (OLD.status = 'PENDING_ANCHOR' AND NEW.status IN ('ISSUED', 'FAILED'))
        OR (OLD.status = 'ISSUED' AND NEW.status IN ('REVOKED', 'SUPERSEDED'))
    ) THEN
        RAISE EXCEPTION 'invalid certificate transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status IS NOT DISTINCT FROM OLD.status
       AND OLD.status IN ('REVOKED', 'SUPERSEDED', 'FAILED') AND ROW(NEW.*) IS DISTINCT FROM ROW(OLD.*) THEN
        RAISE EXCEPTION 'certificate % is % and final', OLD.certificate_number, OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    -- ISSUED only after the ledger confirmed the certificate commitment.
    IF NEW.status = 'ISSUED' AND OLD.status = 'PENDING_ANCHOR' AND NOT EXISTS (
        SELECT 1 FROM certificate_ledger_events e
         WHERE e.certificate_id = NEW.id AND e.event_kind = 'ISSUE' AND e.status = 'ANCHORED'
           AND e.fabric_tx_id IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'certificate % cannot be ISSUED before its ledger commitment is confirmed',
            OLD.certificate_number USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    NEW.version := OLD.version + 1;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;
CREATE TRIGGER certificates_guard BEFORE UPDATE ON certificates
    FOR EACH ROW EXECUTE FUNCTION sl_certificates_guard();
CREATE TRIGGER certificates_no_delete BEFORE DELETE ON certificates
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 2. Certificate ledger commitments and their delivery state.
-- ---------------------------------------------------------------------------
CREATE TABLE certificate_ledger_events (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    certificate_id      uuid NOT NULL REFERENCES certificates (id) ON DELETE RESTRICT,
    event_kind          text NOT NULL,
    -- Ledger business key: 'cert:v1:' || certificate_id.
    ledger_key          text NOT NULL,
    -- Exact JSON argument sent to IssueCertificate / RevokeCertificate.
    ledger_input        text NOT NULL,
    ledger_input_sha256 char(64) NOT NULL,
    channel_name        text NOT NULL,
    chaincode_name      text NOT NULL,
    chaincode_function  text NOT NULL,
    status              text NOT NULL DEFAULT 'PENDING',
    attempt_count       integer NOT NULL DEFAULT 0,
    next_attempt_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    locked_until        timestamptz,
    locked_by           text,
    fabric_tx_id        text,
    block_number        bigint,
    ledger_tx_timestamp text,
    submitted_at        timestamptz,
    confirmed_at        timestamptz,
    last_error_class    text,
    last_error_detail   text,
    last_error_at       timestamptz,
    correlation_id      text,
    requested_by_subject text NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    version             integer NOT NULL DEFAULT 1,
    CONSTRAINT certificate_ledger_events_kind_key UNIQUE (certificate_id, event_kind),
    CONSTRAINT certificate_ledger_events_kind CHECK (event_kind IN ('ISSUE', 'REVOKE')),
    CONSTRAINT certificate_ledger_events_function CHECK (
        (event_kind = 'ISSUE' AND chaincode_function = 'IssueCertificate')
        OR (event_kind = 'REVOKE' AND chaincode_function = 'RevokeCertificate')
    ),
    CONSTRAINT certificate_ledger_events_key_derived CHECK (
        ledger_key = 'cert:v1:' || certificate_id::text
    ),
    CONSTRAINT certificate_ledger_events_input_hash CHECK (
        ledger_input_sha256 = encode(sha256(convert_to(ledger_input, 'UTF8')), 'hex')
    ),
    CONSTRAINT certificate_ledger_events_input_bounded CHECK (length(ledger_input) <= 4096),
    CONSTRAINT certificate_ledger_events_status CHECK (
        status IN ('PENDING', 'SUBMITTED', 'ANCHORED', 'FAILED_RETRYABLE', 'FAILED_PERMANENT')
    ),
    CONSTRAINT certificate_ledger_events_tx_id_shape CHECK (
        fabric_tx_id IS NULL OR fabric_tx_id ~ '^[0-9a-f]{64}$'
    ),
    CONSTRAINT certificate_ledger_events_anchored_shape CHECK (
        status <> 'ANCHORED' OR (fabric_tx_id IS NOT NULL AND confirmed_at IS NOT NULL)
    ),
    CONSTRAINT certificate_ledger_events_block_number CHECK (block_number IS NULL OR block_number >= 0),
    CONSTRAINT certificate_ledger_events_attempts CHECK (attempt_count >= 0),
    CONSTRAINT certificate_ledger_events_lease_paired CHECK ((locked_until IS NULL) = (locked_by IS NULL)),
    CONSTRAINT certificate_ledger_events_error_shape CHECK (
        (last_error_class IS NULL OR last_error_class ~ '^[A-Z][A-Z_]{2,63}$')
        AND (last_error_detail IS NULL OR length(last_error_detail) <= 500)
    ),
    CONSTRAINT certificate_ledger_events_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
CREATE INDEX certificate_ledger_events_work_idx
    ON certificate_ledger_events (next_attempt_at)
    WHERE status IN ('PENDING', 'SUBMITTED', 'FAILED_RETRYABLE');
CREATE INDEX certificate_ledger_events_status_idx ON certificate_ledger_events (status, updated_at);

CREATE OR REPLACE FUNCTION sl_certificate_ledger_events_insert_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    cert_status text;
BEGIN
    SELECT status INTO cert_status FROM certificates WHERE id = NEW.certificate_id;
    IF NEW.event_kind = 'ISSUE' AND cert_status IS DISTINCT FROM 'PENDING_ANCHOR' THEN
        RAISE EXCEPTION 'an ISSUE commitment requires a PENDING_ANCHOR certificate'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.event_kind = 'REVOKE' AND cert_status IS DISTINCT FROM 'REVOKED' THEN
        RAISE EXCEPTION 'a REVOKE commitment requires a REVOKED certificate'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status <> 'PENDING' OR NEW.attempt_count <> 0 OR NEW.fabric_tx_id IS NOT NULL THEN
        RAISE EXCEPTION 'a new ledger commitment starts PENDING with no attempts'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER certificate_ledger_events_insert_guard BEFORE INSERT ON certificate_ledger_events
    FOR EACH ROW EXECUTE FUNCTION sl_certificate_ledger_events_insert_guard();

CREATE OR REPLACE FUNCTION sl_certificate_ledger_events_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.certificate_id, NEW.event_kind, NEW.ledger_key, NEW.ledger_input,
        NEW.ledger_input_sha256, NEW.channel_name, NEW.chaincode_name, NEW.chaincode_function,
        NEW.requested_by_subject, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.certificate_id, OLD.event_kind, OLD.ledger_key, OLD.ledger_input,
        OLD.ledger_input_sha256, OLD.channel_name, OLD.chaincode_name, OLD.chaincode_function,
        OLD.requested_by_subject, OLD.created_at) THEN
        RAISE EXCEPTION 'certificate ledger commitment % is immutable', OLD.id
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'ANCHORED' THEN
        IF NEW.status <> 'ANCHORED'
           OR NEW.fabric_tx_id IS DISTINCT FROM OLD.fabric_tx_id
           OR NEW.confirmed_at IS DISTINCT FROM OLD.confirmed_at
           OR NEW.ledger_tx_timestamp IS DISTINCT FROM OLD.ledger_tx_timestamp
           OR (OLD.block_number IS NOT NULL AND NEW.block_number IS DISTINCT FROM OLD.block_number)
           OR NEW.attempt_count <> OLD.attempt_count THEN
            RAISE EXCEPTION 'certificate ledger commitment % is ANCHORED and final', OLD.id
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    ELSIF NEW.status IS DISTINCT FROM OLD.status AND NOT (
           (OLD.status = 'PENDING' AND NEW.status IN
                ('SUBMITTED', 'ANCHORED', 'FAILED_RETRYABLE', 'FAILED_PERMANENT'))
        OR (OLD.status = 'SUBMITTED' AND NEW.status IN
                ('ANCHORED', 'FAILED_RETRYABLE', 'FAILED_PERMANENT'))
        OR (OLD.status = 'FAILED_RETRYABLE' AND NEW.status IN
                ('PENDING', 'SUBMITTED', 'ANCHORED', 'FAILED_PERMANENT'))
        OR (OLD.status = 'FAILED_PERMANENT' AND NEW.status = 'PENDING')
    ) THEN
        RAISE EXCEPTION 'invalid certificate commitment transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.attempt_count < OLD.attempt_count THEN
        RAISE EXCEPTION 'attempt count never decreases'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.version := OLD.version + 1;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;
CREATE TRIGGER certificate_ledger_events_guard BEFORE UPDATE ON certificate_ledger_events
    FOR EACH ROW EXECUTE FUNCTION sl_certificate_ledger_events_guard();
CREATE TRIGGER certificate_ledger_events_no_delete BEFORE DELETE ON certificate_ledger_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 3. The M7 attempt log, generalised: an attempt belongs to exactly one
--    registration anchor OR one certificate ledger commitment.
-- ---------------------------------------------------------------------------
ALTER TABLE blockchain_transactions ALTER COLUMN anchor_id DROP NOT NULL;
ALTER TABLE blockchain_transactions
    ADD COLUMN certificate_event_id uuid REFERENCES certificate_ledger_events (id) ON DELETE RESTRICT;
ALTER TABLE blockchain_transactions ADD CONSTRAINT blockchain_transactions_one_subject CHECK (
    num_nonnulls(anchor_id, certificate_event_id) = 1
);
CREATE UNIQUE INDEX blockchain_transactions_certificate_attempt_key
    ON blockchain_transactions (certificate_event_id, attempt_no, operation)
    WHERE certificate_event_id IS NOT NULL;
CREATE INDEX blockchain_transactions_certificate_idx
    ON blockchain_transactions (certificate_event_id, started_at)
    WHERE certificate_event_id IS NOT NULL;

CREATE OR REPLACE FUNCTION sl_blockchain_transactions_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.finished_at IS NOT NULL THEN
        RAISE EXCEPTION 'blockchain attempt % is recorded and final', OLD.id
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF (NEW.id, NEW.anchor_id, NEW.certificate_event_id, NEW.attempt_no, NEW.operation,
        NEW.channel_name, NEW.chaincode_name, NEW.chaincode_function, NEW.worker_id,
        NEW.correlation_id, NEW.started_at)
       IS DISTINCT FROM
       (OLD.id, OLD.anchor_id, OLD.certificate_event_id, OLD.attempt_no, OLD.operation,
        OLD.channel_name, OLD.chaincode_name, OLD.chaincode_function, OLD.worker_id,
        OLD.correlation_id, OLD.started_at) THEN
        RAISE EXCEPTION 'blockchain attempt identity is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;

-- ---------------------------------------------------------------------------
-- 4. Append-only certificate history.
-- ---------------------------------------------------------------------------
CREATE TABLE certificate_events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    certificate_id  uuid NOT NULL REFERENCES certificates (id) ON DELETE RESTRICT,
    event_type      text NOT NULL,
    occurred_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject   text NOT NULL,
    correlation_id  text,
    details         jsonb NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT certificate_events_type CHECK (
        event_type IN ('PREPARED', 'PDF_GENERATED', 'ANCHOR_REQUESTED', 'ANCHOR_RETRY_REQUESTED',
                       'ISSUED', 'ISSUE_FAILED', 'VERIFICATION_MISMATCH', 'REVOKED',
                       'REVOCATION_ANCHORED', 'SUPERSEDED')
    ),
    CONSTRAINT certificate_events_details_bounded CHECK (length(details::text) <= 4000),
    CONSTRAINT certificate_events_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
CREATE INDEX certificate_events_certificate_idx ON certificate_events (certificate_id, occurred_at);
CREATE TRIGGER certificate_events_append_only BEFORE UPDATE OR DELETE ON certificate_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 5. Public verification log (ADR-0010). No raw IP and no raw lookup value:
--    both are keyed HMACs whose key is not stored in the database.
-- ---------------------------------------------------------------------------
CREATE TABLE certificate_verifications (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    occurred_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    lookup_type     text NOT NULL,
    lookup_hash     char(64) NOT NULL,
    client_hash     char(64) NOT NULL,
    certificate_id  uuid REFERENCES certificates (id) ON DELETE RESTRICT,
    public_result   text NOT NULL,
    internal_result text,
    correlation_id  text,
    CONSTRAINT certificate_verifications_lookup_type CHECK (
        lookup_type IN ('PUBLIC_REFERENCE', 'CERTIFICATE_NUMBER', 'PDF_CHECK')
    ),
    CONSTRAINT certificate_verifications_hash_shape CHECK (
        lookup_hash ~ '^[0-9a-f]{64}$' AND client_hash ~ '^[0-9a-f]{64}$'
    ),
    CONSTRAINT certificate_verifications_public_result CHECK (
        public_result IN ('VALID', 'INVALID', 'REVOKED', 'SUPERSEDED', 'UNAVAILABLE',
                          'MATCH', 'MISMATCH', 'RATE_LIMITED')
    ),
    CONSTRAINT certificate_verifications_internal_result CHECK (
        internal_result IS NULL OR internal_result ~ '^[A-Z][A-Z_]{2,63}$'
    ),
    CONSTRAINT certificate_verifications_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
CREATE INDEX certificate_verifications_time_idx ON certificate_verifications (occurred_at);
CREATE INDEX certificate_verifications_certificate_idx
    ON certificate_verifications (certificate_id, occurred_at) WHERE certificate_id IS NOT NULL;
CREATE TRIGGER certificate_verifications_append_only BEFORE UPDATE OR DELETE ON certificate_verifications
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 6. Audit resource types for M8 events.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN',
                      'CERTIFICATE')
);
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "M8 intentionally refuses downgrade: issued certificates, their ledger commitments, "
        "history and the public verification log must be retained."
    )
