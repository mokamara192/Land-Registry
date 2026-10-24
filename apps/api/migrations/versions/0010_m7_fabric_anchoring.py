"""PR1-M7 Hyperledger Fabric anchoring state.

Revision ID: 0010_m7_fabric_anchoring
Revises: 0009_m6_officer_registration

Additive only; nothing created by M3-M6 is dropped or rewritten, and no row is
backfilled. Existing REGISTERED parcels stay ``NOT_ANCHORED`` until the anchor
worker (or an officer request) creates their anchoring snapshot.

* ``parcels.ledger_status`` is widened from ``NOT_ANCHORED`` to the six M7
  states. It mirrors the parcel's anchor record and a guard trigger keeps the
  two consistent; ``ANCHORED`` is terminal.
* ``registration_anchors`` holds one immutable anchoring snapshot per
  registration decision (canonical payload + SHA-256 commitments, verified by
  CHECK constraints) and the mutable delivery state: status, attempts,
  backoff, lease, and the ledger facts of the committed transaction.
* ``blockchain_transactions`` is the append-only attempt log: one row per
  reconcile or submit attempt, whose outcome is written exactly once.
* ``audit_events`` accepts the ``REGISTRATION_ANCHOR`` and ``BLOCKCHAIN``
  resource types.

PostgreSQL remains the system of record. Nothing here is written from the
ledger except the facts of a transaction this platform submitted.
PROTOTYPE: anchoring has no legal effect.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0010_m7_fabric_anchoring"
down_revision: str | None = "0009_m6_officer_registration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Anchoring snapshot and delivery state.
-- ---------------------------------------------------------------------------
CREATE TABLE registration_anchors (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Ledger business key: 'reg:v1:' || registration_decision_id.
    anchor_key                  text NOT NULL,
    anchor_schema               text NOT NULL,
    event_type                  text NOT NULL DEFAULT 'INITIAL_REGISTRATION',
    parcel_id                   uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    registration_decision_id    uuid NOT NULL REFERENCES registration_decisions (id) ON DELETE RESTRICT,
    registration_application_id uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    ownership_state_ref         text NOT NULL,
    -- Immutable snapshot (docs/blockchain/CANONICAL-PAYLOAD.md).
    canonical_payload           text NOT NULL,
    ownership_state_canonical   text NOT NULL,
    payload_sha256              char(64) NOT NULL,
    geometry_sha256             char(64) NOT NULL,
    ownership_state_sha256      char(64) NOT NULL,
    -- Exact JSON argument sent to AnchorRegistration (hashes and opaque refs only).
    ledger_input                text NOT NULL,
    channel_name                text NOT NULL,
    chaincode_name              text NOT NULL,
    chaincode_function          text NOT NULL DEFAULT 'AnchorRegistration',
    -- Delivery state.
    status                      text NOT NULL DEFAULT 'PENDING',
    attempt_count               integer NOT NULL DEFAULT 0,
    next_attempt_at             timestamptz NOT NULL DEFAULT clock_timestamp(),
    locked_until                timestamptz,
    locked_by                   text,
    -- Ledger facts, written only from a real commit status or ledger read.
    fabric_tx_id                text,
    block_number                bigint,
    ledger_tx_timestamp         text,
    submitted_at                timestamptz,
    confirmed_at                timestamptz,
    -- Diagnostics (administrators only; never shown to citizens).
    last_error_class            text,
    last_error_detail           text,
    last_error_at               timestamptz,
    correlation_id              text,
    requested_by_subject        text NOT NULL,
    created_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    version                     integer NOT NULL DEFAULT 1,
    CONSTRAINT registration_anchors_anchor_key_key UNIQUE (anchor_key),
    CONSTRAINT registration_anchors_decision_key UNIQUE (registration_decision_id),
    CONSTRAINT registration_anchors_key_derived CHECK (
        anchor_key = 'reg:v1:' || registration_decision_id::text
        AND ownership_state_ref = 'osr:v1:' || registration_decision_id::text
    ),
    CONSTRAINT registration_anchors_schema CHECK (anchor_schema = 'sl-dlrbvp/registration-anchor/v1'),
    CONSTRAINT registration_anchors_event_type CHECK (event_type = 'INITIAL_REGISTRATION'),
    CONSTRAINT registration_anchors_status CHECK (
        status IN ('PENDING', 'SUBMITTED', 'ANCHORED', 'FAILED_RETRYABLE', 'FAILED_PERMANENT')
    ),
    CONSTRAINT registration_anchors_sha256_shape CHECK (
        payload_sha256 ~ '^[0-9a-f]{64}$' AND geometry_sha256 ~ '^[0-9a-f]{64}$'
        AND ownership_state_sha256 ~ '^[0-9a-f]{64}$'
    ),
    -- The snapshot proves itself: each stored hash is the hash of its document.
    CONSTRAINT registration_anchors_payload_hash_matches CHECK (
        payload_sha256 = encode(sha256(convert_to(canonical_payload, 'UTF8')), 'hex')
    ),
    CONSTRAINT registration_anchors_ownership_hash_matches CHECK (
        ownership_state_sha256 = encode(sha256(convert_to(ownership_state_canonical, 'UTF8')), 'hex')
    ),
    CONSTRAINT registration_anchors_snapshot_bounded CHECK (
        length(canonical_payload) <= 8000 AND length(ownership_state_canonical) <= 16000
        AND length(ledger_input) <= 4096
    ),
    CONSTRAINT registration_anchors_tx_id_shape CHECK (
        fabric_tx_id IS NULL OR fabric_tx_id ~ '^[0-9a-f]{64}$'
    ),
    CONSTRAINT registration_anchors_anchored_shape CHECK (
        status <> 'ANCHORED' OR (fabric_tx_id IS NOT NULL AND confirmed_at IS NOT NULL)
    ),
    CONSTRAINT registration_anchors_block_number CHECK (block_number IS NULL OR block_number >= 0),
    CONSTRAINT registration_anchors_attempts CHECK (attempt_count >= 0),
    CONSTRAINT registration_anchors_lease_paired CHECK ((locked_until IS NULL) = (locked_by IS NULL)),
    CONSTRAINT registration_anchors_error_shape CHECK (
        (last_error_class IS NULL OR last_error_class ~ '^[A-Z][A-Z_]{2,63}$')
        AND (last_error_detail IS NULL OR length(last_error_detail) <= 500)
    ),
    CONSTRAINT registration_anchors_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
-- One initial-registration anchor per parcel (M9 transfers add other event types).
CREATE UNIQUE INDEX registration_anchors_parcel_initial_key
    ON registration_anchors (parcel_id) WHERE event_type = 'INITIAL_REGISTRATION';
CREATE INDEX registration_anchors_work_idx
    ON registration_anchors (next_attempt_at)
    WHERE status IN ('PENDING', 'SUBMITTED', 'FAILED_RETRYABLE');
CREATE INDEX registration_anchors_status_idx ON registration_anchors (status, updated_at);

COMMENT ON TABLE registration_anchors IS
    'PR1-M7 anchoring snapshots and delivery state. Hash-only ledger evidence; '
    'PostgreSQL is the system of record. Prototype, no legal effect.';

-- The snapshot is immutable; status follows the documented state machine.
CREATE OR REPLACE FUNCTION sl_registration_anchors_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.anchor_key, NEW.anchor_schema, NEW.event_type, NEW.parcel_id,
        NEW.registration_decision_id, NEW.registration_application_id, NEW.ownership_state_ref,
        NEW.canonical_payload, NEW.ownership_state_canonical, NEW.payload_sha256,
        NEW.geometry_sha256, NEW.ownership_state_sha256, NEW.ledger_input, NEW.channel_name,
        NEW.chaincode_name, NEW.chaincode_function, NEW.requested_by_subject, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.anchor_key, OLD.anchor_schema, OLD.event_type, OLD.parcel_id,
        OLD.registration_decision_id, OLD.registration_application_id, OLD.ownership_state_ref,
        OLD.canonical_payload, OLD.ownership_state_canonical, OLD.payload_sha256,
        OLD.geometry_sha256, OLD.ownership_state_sha256, OLD.ledger_input, OLD.channel_name,
        OLD.chaincode_name, OLD.chaincode_function, OLD.requested_by_subject, OLD.created_at) THEN
        RAISE EXCEPTION 'anchoring snapshot % is immutable', OLD.anchor_key
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    IF OLD.status = 'ANCHORED' THEN
        -- Terminal. Only a block number not known at confirmation may be added.
        IF NEW.status <> 'ANCHORED'
           OR NEW.fabric_tx_id IS DISTINCT FROM OLD.fabric_tx_id
           OR NEW.confirmed_at IS DISTINCT FROM OLD.confirmed_at
           OR NEW.ledger_tx_timestamp IS DISTINCT FROM OLD.ledger_tx_timestamp
           OR (OLD.block_number IS NOT NULL AND NEW.block_number IS DISTINCT FROM OLD.block_number)
           OR NEW.attempt_count <> OLD.attempt_count THEN
            RAISE EXCEPTION 'anchor % is ANCHORED and final', OLD.anchor_key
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
        RAISE EXCEPTION 'invalid anchor transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.attempt_count < OLD.attempt_count THEN
        RAISE EXCEPTION 'anchor attempt count never decreases'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.version := OLD.version + 1;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;
CREATE TRIGGER registration_anchors_guard BEFORE UPDATE ON registration_anchors
    FOR EACH ROW EXECUTE FUNCTION sl_registration_anchors_guard();
CREATE TRIGGER registration_anchors_no_delete BEFORE DELETE ON registration_anchors
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- The snapshot must describe a real approved registration of that parcel.
CREATE OR REPLACE FUNCTION sl_registration_anchors_insert_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM registration_decisions d
          JOIN parcels p ON p.id = d.parcel_id
         WHERE d.id = NEW.registration_decision_id
           AND d.decision = 'APPROVED'
           AND d.parcel_id = NEW.parcel_id
           AND d.application_id = NEW.registration_application_id
           AND p.status = 'REGISTERED'
           AND p.registered_at IS NOT NULL
    ) THEN
        RAISE EXCEPTION 'an anchor requires an approved registration of a REGISTERED parcel'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status <> 'PENDING' OR NEW.attempt_count <> 0 OR NEW.fabric_tx_id IS NOT NULL THEN
        RAISE EXCEPTION 'a new anchor starts PENDING with no attempts'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER registration_anchors_insert_guard BEFORE INSERT ON registration_anchors
    FOR EACH ROW EXECUTE FUNCTION sl_registration_anchors_insert_guard();

-- ---------------------------------------------------------------------------
-- 2. Attempt log: one row per reconcile/submit attempt, outcome written once.
-- ---------------------------------------------------------------------------
CREATE TABLE blockchain_transactions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    anchor_id           uuid NOT NULL REFERENCES registration_anchors (id) ON DELETE RESTRICT,
    attempt_no          integer NOT NULL,
    operation           text NOT NULL,
    channel_name        text NOT NULL,
    chaincode_name      text NOT NULL,
    chaincode_function  text NOT NULL,
    worker_id           text NOT NULL,
    correlation_id      text,
    started_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at         timestamptz,
    outcome             text,
    fabric_tx_id        text,
    block_number        bigint,
    validation_code     text,
    error_class         text,
    error_submitted     text,
    error_detail        text,
    CONSTRAINT blockchain_transactions_attempt_key UNIQUE (anchor_id, attempt_no, operation),
    CONSTRAINT blockchain_transactions_operation CHECK (operation IN ('RECONCILE', 'SUBMIT')),
    CONSTRAINT blockchain_transactions_outcome CHECK (
        outcome IS NULL OR outcome IN
        ('COMMITTED', 'ALREADY_ANCHORED', 'FOUND_ON_LEDGER', 'NOT_ON_LEDGER', 'CONFLICT',
         'FAILED', 'ABANDONED')
    ),
    CONSTRAINT blockchain_transactions_finished_shape CHECK ((finished_at IS NULL) = (outcome IS NULL)),
    CONSTRAINT blockchain_transactions_attempt_positive CHECK (attempt_no >= 1),
    CONSTRAINT blockchain_transactions_tx_id_shape CHECK (
        fabric_tx_id IS NULL OR fabric_tx_id ~ '^[0-9a-f]{64}$'
    ),
    CONSTRAINT blockchain_transactions_error_shape CHECK (
        (error_class IS NULL OR error_class ~ '^[A-Z][A-Z_]{2,63}$')
        AND (error_submitted IS NULL OR error_submitted IN ('NO', 'UNKNOWN', 'YES'))
        AND (error_detail IS NULL OR length(error_detail) <= 500)
        AND (outcome IS DISTINCT FROM 'FAILED' OR error_class IS NOT NULL)
    ),
    CONSTRAINT blockchain_transactions_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
CREATE INDEX blockchain_transactions_anchor_idx ON blockchain_transactions (anchor_id, started_at);
CREATE INDEX blockchain_transactions_open_idx ON blockchain_transactions (anchor_id)
    WHERE finished_at IS NULL;

CREATE OR REPLACE FUNCTION sl_blockchain_transactions_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.finished_at IS NOT NULL THEN
        RAISE EXCEPTION 'blockchain attempt % is recorded and final', OLD.id
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF (NEW.id, NEW.anchor_id, NEW.attempt_no, NEW.operation, NEW.channel_name,
        NEW.chaincode_name, NEW.chaincode_function, NEW.worker_id, NEW.correlation_id,
        NEW.started_at)
       IS DISTINCT FROM
       (OLD.id, OLD.anchor_id, OLD.attempt_no, OLD.operation, OLD.channel_name,
        OLD.chaincode_name, OLD.chaincode_function, OLD.worker_id, OLD.correlation_id,
        OLD.started_at) THEN
        RAISE EXCEPTION 'blockchain attempt identity is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER blockchain_transactions_guard BEFORE UPDATE ON blockchain_transactions
    FOR EACH ROW EXECUTE FUNCTION sl_blockchain_transactions_guard();
CREATE TRIGGER blockchain_transactions_no_delete BEFORE DELETE ON blockchain_transactions
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 3. Parcels: the six ledger states, mirrored from the anchor record.
-- ---------------------------------------------------------------------------
ALTER TABLE parcels DROP CONSTRAINT parcels_ledger_status;
ALTER TABLE parcels ADD CONSTRAINT parcels_ledger_status CHECK (
    ledger_status IN
    ('NOT_ANCHORED', 'PENDING', 'SUBMITTED', 'ANCHORED', 'FAILED_RETRYABLE', 'FAILED_PERMANENT')
);
ALTER TABLE parcels ADD CONSTRAINT parcels_ledger_requires_registration CHECK (
    ledger_status = 'NOT_ANCHORED' OR registered_at IS NOT NULL
);

CREATE OR REPLACE FUNCTION sl_parcels_ledger_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.ledger_status IS NOT DISTINCT FROM OLD.ledger_status THEN
        RETURN NEW;
    END IF;
    IF OLD.ledger_status = 'ANCHORED' THEN
        RAISE EXCEPTION 'parcel % is ANCHORED; the ledger state is final', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.ledger_status = 'NOT_ANCHORED' THEN
        RAISE EXCEPTION 'parcel % cannot return to NOT_ANCHORED', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    -- The parcel state is a mirror: the anchor record must already say so.
    IF NOT EXISTS (
        SELECT 1 FROM registration_anchors a
         WHERE a.parcel_id = NEW.id AND a.event_type = 'INITIAL_REGISTRATION'
           AND a.status = NEW.ledger_status
    ) THEN
        RAISE EXCEPTION 'parcel % ledger status % has no matching anchor record',
            OLD.parcel_ref, NEW.ledger_status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER parcels_07_ledger_guard BEFORE UPDATE OF ledger_status ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_ledger_guard();

-- ---------------------------------------------------------------------------
-- 4. Audit resource types for M7 events.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN')
);
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "M7 intentionally refuses downgrade: anchoring snapshots and the attempt log are "
        "evidence of real ledger transactions and must be retained."
    )
