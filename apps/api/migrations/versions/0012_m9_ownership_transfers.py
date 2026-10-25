"""PR1-M9 ownership transfer, historical ownership preservation and certificate supersession.

Revision ID: 0012_m9_ownership_transfers
Revises: 0011_m8_certificates

Additive only. Migrations 0001-0011 are untouched; no existing parcel,
ownership interest, ownership-history row, certificate, anchor or ledger
attempt is rewritten. The single backfill is the new opaque
``citizen_profiles.transfer_recipient_ref`` (computed by a column default, so
no row trigger fires and ``updated_at`` is unchanged).

* ``citizen_profiles.transfer_recipient_ref`` - an opaque, non-sequential
  recipient code (``RCP-XXXX-XXXX-XXXX``, 60 random bits). A citizen shares it
  out of band with the current owner; there is no people search.
* ``ownership_transfers`` - one row per transfer request: an immutable request
  snapshot (canonical JSON, hash-checked), the expected ownership state, the
  business status (SUBMITTED -> UNDER_REVIEW -> APPROVED | REJECTED, and
  CANCELLED before review) and, on approval, the closed and the new interest.
  At most one actionable transfer per parcel; at most one approved transfer per
  ownership interest.
* ``ownership_transfer_decisions`` / ``ownership_transfer_events`` - append-only
  officer decisions and transfer history.
* ``ownership_interests`` - ``transfer_id`` (the transfer that opened an
  interest), ``closed_by_transfer_id`` and ``end_reason``. Interests are still
  only ever closed, never edited, reopened or deleted; ownership history is
  still written by the M3 trigger.
* ``transfer_anchors`` - the immutable transfer anchoring snapshot and its
  ledger delivery state (same state machine as M7/M8). Ledger status is kept
  separate from the transfer's business status.
* ``blockchain_transactions`` - the attempt log now belongs to exactly one of a
  registration anchor, a certificate commitment or a transfer anchor.
* ``certificates`` - ``issuance_context`` widened with ``TRANSFER``;
  ``transfer_id`` and ``supersedes_certificate_id`` for replacement
  certificates; snapshot schema v2. ISSUED -> SUPERSEDED requires an approved
  transfer naming the certificate; the successor link on a SUPERSEDED row is
  written exactly once, when its replacement is ISSUED.
* ``audit_events`` accepts ``OWNERSHIP_TRANSFER``.

PostgreSQL remains the system of record; Fabric is integrity evidence.
PROTOTYPE: a transfer here is a prototype workflow record, not a legally binding
Sierra Leone conveyance. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0012_m9_ownership_transfers"
down_revision: str | None = "0011_m8_certificates"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Opaque transfer recipient code on the citizen profile.
-- ---------------------------------------------------------------------------
-- Crockford base32 (no I, L, O, U); 256 is a multiple of 32, so each byte maps
-- uniformly. 12 symbols = 60 random bits from pgcrypto.
CREATE OR REPLACE FUNCTION sl_new_recipient_ref() RETURNS text
LANGUAGE plpgsql VOLATILE AS $$
DECLARE
    alphabet constant text := '0123456789ABCDEFGHJKMNPQRSTVWXYZ';
    raw bytea := gen_random_bytes(12);
    body text := '';
    i integer;
BEGIN
    FOR i IN 0..11 LOOP
        body := body || substr(alphabet, (get_byte(raw, i) % 32) + 1, 1);
    END LOOP;
    RETURN 'RCP-' || substr(body, 1, 4) || '-' || substr(body, 5, 4) || '-' || substr(body, 9, 4);
END
$$;

ALTER TABLE citizen_profiles
    ADD COLUMN transfer_recipient_ref text NOT NULL DEFAULT sl_new_recipient_ref();
ALTER TABLE citizen_profiles ADD CONSTRAINT citizen_profiles_recipient_ref_key
    UNIQUE (transfer_recipient_ref);
ALTER TABLE citizen_profiles ADD CONSTRAINT citizen_profiles_recipient_ref_shape CHECK (
    transfer_recipient_ref ~ '^RCP-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$'
);

-- A separate trigger, so the verified M4 profile guard is not rewritten.
CREATE OR REPLACE FUNCTION sl_citizen_profile_recipient_ref_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.transfer_recipient_ref IS DISTINCT FROM OLD.transfer_recipient_ref THEN
        RAISE EXCEPTION 'a citizen transfer recipient code is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER citizen_profiles_recipient_ref_guard BEFORE UPDATE ON citizen_profiles
    FOR EACH ROW EXECUTE FUNCTION sl_citizen_profile_recipient_ref_guard();

-- ---------------------------------------------------------------------------
-- 2. Ownership transfer requests.
-- ---------------------------------------------------------------------------
CREATE TABLE ownership_transfers (
    id                          uuid PRIMARY KEY,
    transfer_ref                text NOT NULL,
    parcel_id                   uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    -- The ownership state the request was made against (stale-owner protection).
    from_interest_id            uuid NOT NULL REFERENCES ownership_interests (id) ON DELETE RESTRICT,
    from_person_id              uuid NOT NULL REFERENCES persons (id) ON DELETE RESTRICT,
    expected_ownership_state_ref text NOT NULL,
    -- The intended transferee, resolved server-side from an opaque recipient code.
    to_person_id                uuid NOT NULL REFERENCES persons (id) ON DELETE RESTRICT,
    to_recipient_ref            text NOT NULL,
    to_ownership_state_ref      text NOT NULL,
    -- PR1 narrow model: one current sole freehold interest -> one transferee, whole share.
    interest_type               text NOT NULL,
    share_numerator             integer NOT NULL,
    share_denominator           integer NOT NULL,
    notes                       text,
    -- Immutable request snapshot (docs/prototype/TRANSFER-CANONICAL-PAYLOAD.md).
    request_canonical           text NOT NULL,
    request_sha256              char(64) NOT NULL,
    requested_by_subject        text NOT NULL,
    requested_at                timestamptz NOT NULL,
    idempotency_key             text NOT NULL,
    request_fingerprint         char(64) NOT NULL,
    -- Business status (never the ledger status).
    status                      text NOT NULL DEFAULT 'SUBMITTED',
    review_started_at           timestamptz,
    review_started_by_subject   text,
    cancelled_at                timestamptz,
    cancelled_by_subject        text,
    -- Written once, by the approval transaction.
    approved_at                 timestamptz,
    effective_date              date,
    to_interest_id              uuid REFERENCES ownership_interests (id) ON DELETE RESTRICT,
    superseded_certificate_id   uuid REFERENCES certificates (id) ON DELETE RESTRICT,
    rejected_at                 timestamptz,
    correlation_id              text,
    created_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    version                     integer NOT NULL DEFAULT 1,
    CONSTRAINT ownership_transfers_ref_key UNIQUE (transfer_ref),
    CONSTRAINT ownership_transfers_requester_key UNIQUE (requested_by_subject, idempotency_key),
    CONSTRAINT ownership_transfers_ref_shape CHECK (
        transfer_ref ~ '^TRF-[0-9]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$'
    ),
    CONSTRAINT ownership_transfers_state_refs CHECK (
        expected_ownership_state_ref ~ '^osr:v1:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        AND to_ownership_state_ref = 'osr:v1:' || id::text
        AND expected_ownership_state_ref <> to_ownership_state_ref
    ),
    CONSTRAINT ownership_transfers_recipient_ref_shape CHECK (
        to_recipient_ref ~ '^RCP-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$'
    ),
    CONSTRAINT ownership_transfers_distinct_parties CHECK (from_person_id <> to_person_id),
    -- Placeholder vocabulary; other interest types are out of PR1 scope. LEGAL VALIDATION REQUIRED.
    CONSTRAINT ownership_transfers_interest_type CHECK (interest_type = 'FREEHOLD_SOLE'),
    CONSTRAINT ownership_transfers_whole_share CHECK (share_numerator = 1 AND share_denominator = 1),
    CONSTRAINT ownership_transfers_notes_length CHECK (notes IS NULL OR length(notes) <= 1000),
    CONSTRAINT ownership_transfers_request_hash CHECK (
        request_sha256 = encode(sha256(convert_to(request_canonical, 'UTF8')), 'hex')
    ),
    CONSTRAINT ownership_transfers_request_bounded CHECK (length(request_canonical) <= 4000),
    CONSTRAINT ownership_transfers_fingerprint_shape CHECK (request_fingerprint ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ownership_transfers_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT ownership_transfers_status CHECK (
        status IN ('SUBMITTED', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'CANCELLED')
    ),
    CONSTRAINT ownership_transfers_review_shape CHECK (
        (review_started_at IS NULL) = (review_started_by_subject IS NULL)
        AND (status NOT IN ('UNDER_REVIEW', 'APPROVED') OR review_started_at IS NOT NULL)
    ),
    CONSTRAINT ownership_transfers_cancelled_shape CHECK (
        (status = 'CANCELLED') = (cancelled_at IS NOT NULL)
        AND (cancelled_at IS NULL) = (cancelled_by_subject IS NULL)
    ),
    CONSTRAINT ownership_transfers_approved_shape CHECK (
        (status = 'APPROVED') = (approved_at IS NOT NULL)
        AND (approved_at IS NULL) = (effective_date IS NULL)
        AND (approved_at IS NULL) = (to_interest_id IS NULL)
        AND (superseded_certificate_id IS NULL OR status = 'APPROVED')
    ),
    CONSTRAINT ownership_transfers_rejected_shape CHECK ((status = 'REJECTED') = (rejected_at IS NOT NULL)),
    CONSTRAINT ownership_transfers_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
-- One actionable transfer per parcel: two concurrent requests cannot both be open.
CREATE UNIQUE INDEX ownership_transfers_one_active_per_parcel
    ON ownership_transfers (parcel_id) WHERE status IN ('SUBMITTED', 'UNDER_REVIEW');
-- An ownership interest can be transferred away at most once.
CREATE UNIQUE INDEX ownership_transfers_one_approved_per_interest
    ON ownership_transfers (from_interest_id) WHERE status = 'APPROVED';
CREATE UNIQUE INDEX ownership_transfers_to_interest_key
    ON ownership_transfers (to_interest_id) WHERE to_interest_id IS NOT NULL;
CREATE INDEX ownership_transfers_parcel_idx ON ownership_transfers (parcel_id, created_at);
CREATE INDEX ownership_transfers_queue_idx ON ownership_transfers (status, requested_at);
CREATE INDEX ownership_transfers_from_person_idx ON ownership_transfers (from_person_id);
CREATE INDEX ownership_transfers_to_person_idx ON ownership_transfers (to_person_id);

COMMENT ON TABLE ownership_transfers IS
    'PR1-M9 prototype ownership transfer requests. Synthetic data; no legal effect. '
    'LEGAL VALIDATION REQUIRED for any real conveyance formality.';

CREATE OR REPLACE FUNCTION sl_ownership_transfers_insert_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status <> 'SUBMITTED' OR NEW.version <> 1 OR NEW.review_started_at IS NOT NULL
       OR NEW.approved_at IS NOT NULL OR NEW.to_interest_id IS NOT NULL
       OR NEW.superseded_certificate_id IS NOT NULL OR NEW.rejected_at IS NOT NULL
       OR NEW.cancelled_at IS NOT NULL THEN
        RAISE EXCEPTION 'a new transfer request starts SUBMITTED with no decision facts'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NOT EXISTS (
        SELECT 1
          FROM ownership_interests oi
          JOIN parcels p ON p.id = oi.parcel_id
         WHERE oi.id = NEW.from_interest_id
           AND oi.parcel_id = NEW.parcel_id
           AND oi.person_id = NEW.from_person_id
           AND oi.is_current
           AND oi.interest_type = NEW.interest_type
           AND oi.share_numerator = oi.share_denominator
           AND p.status = 'REGISTERED'
    ) THEN
        RAISE EXCEPTION 'a transfer must start from the current sole interest of a REGISTERED parcel'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER ownership_transfers_insert_guard BEFORE INSERT ON ownership_transfers
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_transfers_insert_guard();

CREATE OR REPLACE FUNCTION sl_ownership_transfers_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    -- The submitted request is never rewritten.
    IF (NEW.id, NEW.transfer_ref, NEW.parcel_id, NEW.from_interest_id, NEW.from_person_id,
        NEW.expected_ownership_state_ref, NEW.to_person_id, NEW.to_recipient_ref,
        NEW.to_ownership_state_ref, NEW.interest_type, NEW.share_numerator,
        NEW.share_denominator, NEW.notes, NEW.request_canonical, NEW.request_sha256,
        NEW.requested_by_subject, NEW.requested_at, NEW.idempotency_key,
        NEW.request_fingerprint, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.transfer_ref, OLD.parcel_id, OLD.from_interest_id, OLD.from_person_id,
        OLD.expected_ownership_state_ref, OLD.to_person_id, OLD.to_recipient_ref,
        OLD.to_ownership_state_ref, OLD.interest_type, OLD.share_numerator,
        OLD.share_denominator, OLD.notes, OLD.request_canonical, OLD.request_sha256,
        OLD.requested_by_subject, OLD.requested_at, OLD.idempotency_key,
        OLD.request_fingerprint, OLD.created_at) THEN
        RAISE EXCEPTION 'transfer request % is immutable', OLD.transfer_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('APPROVED', 'REJECTED', 'CANCELLED') THEN
        RAISE EXCEPTION 'transfer % is % and final', OLD.transfer_ref, OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
           (OLD.status = 'SUBMITTED' AND NEW.status IN ('UNDER_REVIEW', 'REJECTED', 'CANCELLED'))
        OR (OLD.status = 'UNDER_REVIEW' AND NEW.status IN ('APPROVED', 'REJECTED'))
    ) THEN
        RAISE EXCEPTION 'invalid transfer transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.review_started_at IS NOT NULL AND (NEW.review_started_at, NEW.review_started_by_subject)
          IS DISTINCT FROM (OLD.review_started_at, OLD.review_started_by_subject) THEN
        RAISE EXCEPTION 'transfer review facts are immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status = 'APPROVED' THEN
        -- The approval transaction must already have closed the expected interest
        -- and opened the transferee's interest, both linked to this transfer.
        IF NOT EXISTS (
            SELECT 1 FROM ownership_interests oi
             WHERE oi.id = NEW.from_interest_id AND NOT oi.is_current
               AND oi.closed_by_transfer_id = NEW.id AND oi.end_reason = 'TRANSFER'
        ) OR NOT EXISTS (
            SELECT 1 FROM ownership_interests oi
             WHERE oi.id = NEW.to_interest_id AND oi.is_current AND oi.transfer_id = NEW.id
               AND oi.person_id = NEW.to_person_id AND oi.parcel_id = NEW.parcel_id
               AND oi.source_event = 'TRANSFER'
        ) OR NOT EXISTS (
            SELECT 1 FROM ownership_transfer_decisions d
             WHERE d.transfer_id = NEW.id AND d.decision = 'APPROVED'
        ) THEN
            RAISE EXCEPTION 'transfer % cannot be APPROVED without its ownership transition',
                OLD.transfer_ref USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    END IF;
    IF NEW.status = 'REJECTED' AND NOT EXISTS (
        SELECT 1 FROM ownership_transfer_decisions d
         WHERE d.transfer_id = NEW.id AND d.decision = 'REJECTED'
    ) THEN
        RAISE EXCEPTION 'transfer % cannot be REJECTED without a decision', OLD.transfer_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.version := OLD.version + 1;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;
CREATE TRIGGER ownership_transfers_guard BEFORE UPDATE ON ownership_transfers
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_transfers_guard();
CREATE TRIGGER ownership_transfers_no_delete BEFORE DELETE ON ownership_transfers
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 3. Officer decisions (one per transfer, append-only).
-- ---------------------------------------------------------------------------
CREATE TABLE ownership_transfer_decisions (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    transfer_id             uuid NOT NULL REFERENCES ownership_transfers (id) ON DELETE RESTRICT,
    decision                text NOT NULL,
    transfer_version        integer NOT NULL,
    -- Citizen-visible for a rejection; an approval note otherwise.
    reason                  text,
    internal_note           text,
    -- Integrity checks at decision time (MATCH, LEDGER_UNAVAILABLE, ...). A known
    -- MISMATCH blocks approval, so it never appears on an APPROVED decision.
    registration_check      text,
    previous_transfer_check text,
    decided_by_subject      text NOT NULL,
    decided_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    idempotency_key         text NOT NULL,
    request_sha256          char(64) NOT NULL,
    CONSTRAINT ownership_transfer_decisions_transfer_key UNIQUE (transfer_id),
    CONSTRAINT ownership_transfer_decisions_decision CHECK (decision IN ('APPROVED', 'REJECTED')),
    CONSTRAINT ownership_transfer_decisions_rejected_reason CHECK (
        decision <> 'REJECTED' OR (reason IS NOT NULL AND length(btrim(reason)) > 0)
    ),
    CONSTRAINT ownership_transfer_decisions_text_lengths CHECK (
        (reason IS NULL OR length(reason) <= 2000)
        AND (internal_note IS NULL OR length(internal_note) <= 2000)
    ),
    CONSTRAINT ownership_transfer_decisions_checks CHECK (
        (registration_check IS NULL OR registration_check ~ '^[A-Z][A-Z_]{2,63}$')
        AND (previous_transfer_check IS NULL OR previous_transfer_check ~ '^[A-Z][A-Z_]{2,63}$')
        AND (decision <> 'APPROVED' OR (
            registration_check IS NOT NULL
            AND registration_check NOT IN ('MISMATCH', 'ANCHOR_NOT_FOUND', 'NOT_ANCHORED')
            AND (previous_transfer_check IS NULL
                 OR previous_transfer_check NOT IN ('MISMATCH', 'ANCHOR_NOT_FOUND', 'NOT_ANCHORED'))
        ))
    ),
    CONSTRAINT ownership_transfer_decisions_version_positive CHECK (transfer_version >= 1),
    CONSTRAINT ownership_transfer_decisions_key_not_blank CHECK (
        length(btrim(idempotency_key)) BETWEEN 1 AND 200
    ),
    CONSTRAINT ownership_transfer_decisions_sha256_shape CHECK (request_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE TRIGGER ownership_transfer_decisions_append_only
    BEFORE UPDATE OR DELETE ON ownership_transfer_decisions
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 4. Append-only transfer history.
-- ---------------------------------------------------------------------------
CREATE TABLE ownership_transfer_events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    transfer_id     uuid NOT NULL REFERENCES ownership_transfers (id) ON DELETE RESTRICT,
    event_type      text NOT NULL,
    from_status     text,
    to_status       text,
    occurred_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject   text NOT NULL,
    correlation_id  text,
    details         jsonb NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT ownership_transfer_events_type CHECK (
        event_type IN ('SUBMITTED', 'REVIEW_STARTED', 'APPROVED', 'REJECTED', 'CANCELLED',
                       'PREVIOUS_OWNERSHIP_CLOSED', 'NEW_OWNERSHIP_CREATED',
                       'CERTIFICATE_SUPERSEDED', 'ANCHOR_REQUESTED', 'ANCHOR_RETRY_REQUESTED',
                       'ANCHORED', 'ANCHOR_FAILED', 'ANCHOR_CONFLICT', 'VERIFICATION_MISMATCH',
                       'REPLACEMENT_REQUESTED', 'REPLACEMENT_ISSUED')
    ),
    CONSTRAINT ownership_transfer_events_transition_shape CHECK ((from_status IS NULL) = (to_status IS NULL)),
    CONSTRAINT ownership_transfer_events_details_bounded CHECK (length(details::text) <= 4000),
    CONSTRAINT ownership_transfer_events_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
CREATE INDEX ownership_transfer_events_transfer_idx
    ON ownership_transfer_events (transfer_id, occurred_at);
CREATE TRIGGER ownership_transfer_events_append_only
    BEFORE UPDATE OR DELETE ON ownership_transfer_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 5. Ownership interests: the transfer that opened / closed an interest.
-- ---------------------------------------------------------------------------
ALTER TABLE ownership_interests
    ADD COLUMN transfer_id uuid REFERENCES ownership_transfers (id) ON DELETE RESTRICT,
    ADD COLUMN closed_by_transfer_id uuid REFERENCES ownership_transfers (id) ON DELETE RESTRICT,
    ADD COLUMN end_reason text;
ALTER TABLE ownership_interests ADD CONSTRAINT ownership_interests_transfer_source CHECK (
    transfer_id IS NULL OR (source_event = 'TRANSFER' AND registration_decision_id IS NULL)
);
ALTER TABLE ownership_interests ADD CONSTRAINT ownership_interests_end_reason CHECK (
    end_reason IS NULL OR end_reason IN ('TRANSFER', 'CORRECTION', 'SEED')
);
ALTER TABLE ownership_interests ADD CONSTRAINT ownership_interests_closed_by_transfer_shape CHECK (
    closed_by_transfer_id IS NULL OR (NOT is_current AND end_reason = 'TRANSFER')
);
CREATE UNIQUE INDEX ownership_interests_transfer_key
    ON ownership_interests (transfer_id) WHERE transfer_id IS NOT NULL;
CREATE UNIQUE INDEX ownership_interests_closed_by_transfer_key
    ON ownership_interests (closed_by_transfer_id) WHERE closed_by_transfer_id IS NOT NULL;

-- A separate trigger, so the verified M3/M6 interest guard is not rewritten. It
-- runs after `ownership_interests_guard` (trigger names fire in order).
CREATE OR REPLACE FUNCTION sl_ownership_interests_transfer_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.closed_by_transfer_id IS NOT NULL OR NEW.end_reason IS NOT NULL THEN
            RAISE EXCEPTION 'a new ownership interest carries no closing facts'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NEW.transfer_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM ownership_transfers t
             WHERE t.id = NEW.transfer_id AND t.status = 'UNDER_REVIEW'
               AND t.parcel_id = NEW.parcel_id AND t.to_person_id = NEW.person_id
               AND t.interest_type = NEW.interest_type
               AND t.share_numerator = NEW.share_numerator
               AND t.share_denominator = NEW.share_denominator
        ) THEN
            RAISE EXCEPTION 'a transferred interest must match its transfer under review'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.transfer_id IS DISTINCT FROM OLD.transfer_id THEN
        RAISE EXCEPTION 'the source transfer of an ownership interest is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.closed_by_transfer_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM ownership_transfers t
         WHERE t.id = NEW.closed_by_transfer_id AND t.status = 'UNDER_REVIEW'
           AND t.from_interest_id = OLD.id
    ) THEN
        RAISE EXCEPTION 'an interest can only be closed by the transfer that names it'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER ownership_interests_transfer_guard
    BEFORE INSERT OR UPDATE ON ownership_interests
    FOR EACH ROW EXECUTE FUNCTION sl_ownership_interests_transfer_guard();

-- ---------------------------------------------------------------------------
-- 6. Transfer anchoring snapshot and ledger delivery state.
-- ---------------------------------------------------------------------------
CREATE TABLE transfer_anchors (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    transfer_id                 uuid NOT NULL REFERENCES ownership_transfers (id) ON DELETE RESTRICT,
    parcel_id                   uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    -- Ledger business key: 'xfer:v1:' || transfer_id.
    anchor_key                  text NOT NULL,
    anchor_schema               text NOT NULL,
    -- Immutable snapshot (docs/prototype/TRANSFER-CANONICAL-PAYLOAD.md).
    canonical_payload           text NOT NULL,
    payload_sha256              char(64) NOT NULL,
    ownership_state_canonical   text NOT NULL,
    ownership_state_sha256      char(64) NOT NULL,
    -- Exact JSON argument sent to AnchorOwnershipTransfer (opaque refs and hashes only).
    ledger_input                text NOT NULL,
    ledger_input_sha256         char(64) NOT NULL,
    channel_name                text NOT NULL,
    chaincode_name              text NOT NULL,
    chaincode_function          text NOT NULL DEFAULT 'AnchorOwnershipTransfer',
    status                      text NOT NULL DEFAULT 'PENDING',
    attempt_count               integer NOT NULL DEFAULT 0,
    next_attempt_at             timestamptz NOT NULL DEFAULT clock_timestamp(),
    locked_until                timestamptz,
    locked_by                   text,
    fabric_tx_id                text,
    block_number                bigint,
    ledger_tx_timestamp         text,
    submitted_at                timestamptz,
    confirmed_at                timestamptz,
    last_error_class            text,
    last_error_detail           text,
    last_error_at               timestamptz,
    correlation_id              text,
    requested_by_subject        text NOT NULL,
    created_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    version                     integer NOT NULL DEFAULT 1,
    CONSTRAINT transfer_anchors_transfer_key UNIQUE (transfer_id),
    CONSTRAINT transfer_anchors_anchor_key_key UNIQUE (anchor_key),
    CONSTRAINT transfer_anchors_key_derived CHECK (anchor_key = 'xfer:v1:' || transfer_id::text),
    CONSTRAINT transfer_anchors_schema CHECK (anchor_schema = 'sl-dlrbvp/transfer-anchor/v1'),
    CONSTRAINT transfer_anchors_function CHECK (chaincode_function = 'AnchorOwnershipTransfer'),
    CONSTRAINT transfer_anchors_status CHECK (
        status IN ('PENDING', 'SUBMITTED', 'ANCHORED', 'FAILED_RETRYABLE', 'FAILED_PERMANENT')
    ),
    CONSTRAINT transfer_anchors_payload_hash CHECK (
        payload_sha256 = encode(sha256(convert_to(canonical_payload, 'UTF8')), 'hex')
    ),
    CONSTRAINT transfer_anchors_ownership_hash CHECK (
        ownership_state_sha256 = encode(sha256(convert_to(ownership_state_canonical, 'UTF8')), 'hex')
    ),
    CONSTRAINT transfer_anchors_input_hash CHECK (
        ledger_input_sha256 = encode(sha256(convert_to(ledger_input, 'UTF8')), 'hex')
    ),
    CONSTRAINT transfer_anchors_bounded CHECK (
        length(canonical_payload) <= 8000 AND length(ownership_state_canonical) <= 8000
        AND length(ledger_input) <= 4096
    ),
    CONSTRAINT transfer_anchors_tx_id_shape CHECK (fabric_tx_id IS NULL OR fabric_tx_id ~ '^[0-9a-f]{64}$'),
    CONSTRAINT transfer_anchors_anchored_shape CHECK (
        status <> 'ANCHORED' OR (fabric_tx_id IS NOT NULL AND confirmed_at IS NOT NULL)
    ),
    CONSTRAINT transfer_anchors_block_number CHECK (block_number IS NULL OR block_number >= 0),
    CONSTRAINT transfer_anchors_attempts CHECK (attempt_count >= 0),
    CONSTRAINT transfer_anchors_lease_paired CHECK ((locked_until IS NULL) = (locked_by IS NULL)),
    CONSTRAINT transfer_anchors_error_shape CHECK (
        (last_error_class IS NULL OR last_error_class ~ '^[A-Z][A-Z_]{2,63}$')
        AND (last_error_detail IS NULL OR length(last_error_detail) <= 500)
    ),
    CONSTRAINT transfer_anchors_correlation_length CHECK (
        correlation_id IS NULL OR length(correlation_id) <= 128
    )
);
CREATE INDEX transfer_anchors_work_idx ON transfer_anchors (next_attempt_at)
    WHERE status IN ('PENDING', 'SUBMITTED', 'FAILED_RETRYABLE');
CREATE INDEX transfer_anchors_status_idx ON transfer_anchors (status, updated_at);

CREATE OR REPLACE FUNCTION sl_transfer_anchors_insert_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM ownership_transfers t
         WHERE t.id = NEW.transfer_id AND t.status = 'APPROVED' AND t.parcel_id = NEW.parcel_id
    ) THEN
        RAISE EXCEPTION 'a transfer anchor requires an APPROVED transfer of that parcel'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status <> 'PENDING' OR NEW.attempt_count <> 0 OR NEW.fabric_tx_id IS NOT NULL THEN
        RAISE EXCEPTION 'a new transfer anchor starts PENDING with no attempts'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER transfer_anchors_insert_guard BEFORE INSERT ON transfer_anchors
    FOR EACH ROW EXECUTE FUNCTION sl_transfer_anchors_insert_guard();

CREATE OR REPLACE FUNCTION sl_transfer_anchors_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.transfer_id, NEW.parcel_id, NEW.anchor_key, NEW.anchor_schema,
        NEW.canonical_payload, NEW.payload_sha256, NEW.ownership_state_canonical,
        NEW.ownership_state_sha256, NEW.ledger_input, NEW.ledger_input_sha256, NEW.channel_name,
        NEW.chaincode_name, NEW.chaincode_function, NEW.requested_by_subject, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.transfer_id, OLD.parcel_id, OLD.anchor_key, OLD.anchor_schema,
        OLD.canonical_payload, OLD.payload_sha256, OLD.ownership_state_canonical,
        OLD.ownership_state_sha256, OLD.ledger_input, OLD.ledger_input_sha256, OLD.channel_name,
        OLD.chaincode_name, OLD.chaincode_function, OLD.requested_by_subject, OLD.created_at) THEN
        RAISE EXCEPTION 'transfer anchoring snapshot % is immutable', OLD.anchor_key
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'ANCHORED' THEN
        IF NEW.status <> 'ANCHORED'
           OR NEW.fabric_tx_id IS DISTINCT FROM OLD.fabric_tx_id
           OR NEW.confirmed_at IS DISTINCT FROM OLD.confirmed_at
           OR NEW.ledger_tx_timestamp IS DISTINCT FROM OLD.ledger_tx_timestamp
           OR (OLD.block_number IS NOT NULL AND NEW.block_number IS DISTINCT FROM OLD.block_number)
           OR NEW.attempt_count <> OLD.attempt_count THEN
            RAISE EXCEPTION 'transfer anchor % is ANCHORED and final', OLD.anchor_key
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
        RAISE EXCEPTION 'invalid transfer anchor transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.attempt_count < OLD.attempt_count THEN
        RAISE EXCEPTION 'transfer anchor attempt count never decreases'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.version := OLD.version + 1;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;
CREATE TRIGGER transfer_anchors_guard BEFORE UPDATE ON transfer_anchors
    FOR EACH ROW EXECUTE FUNCTION sl_transfer_anchors_guard();
CREATE TRIGGER transfer_anchors_no_delete BEFORE DELETE ON transfer_anchors
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 7. The shared attempt log gains a third subject (not a new log).
-- ---------------------------------------------------------------------------
ALTER TABLE blockchain_transactions
    ADD COLUMN transfer_anchor_id uuid REFERENCES transfer_anchors (id) ON DELETE RESTRICT;
ALTER TABLE blockchain_transactions DROP CONSTRAINT blockchain_transactions_one_subject;
ALTER TABLE blockchain_transactions ADD CONSTRAINT blockchain_transactions_one_subject CHECK (
    num_nonnulls(anchor_id, certificate_event_id, transfer_anchor_id) = 1
);
CREATE UNIQUE INDEX blockchain_transactions_transfer_attempt_key
    ON blockchain_transactions (transfer_anchor_id, attempt_no, operation)
    WHERE transfer_anchor_id IS NOT NULL;
CREATE INDEX blockchain_transactions_transfer_idx
    ON blockchain_transactions (transfer_anchor_id, started_at)
    WHERE transfer_anchor_id IS NOT NULL;

CREATE OR REPLACE FUNCTION sl_blockchain_transactions_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.finished_at IS NOT NULL THEN
        RAISE EXCEPTION 'blockchain attempt % is recorded and final', OLD.id
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF (NEW.id, NEW.anchor_id, NEW.certificate_event_id, NEW.transfer_anchor_id, NEW.attempt_no,
        NEW.operation, NEW.channel_name, NEW.chaincode_name, NEW.chaincode_function,
        NEW.worker_id, NEW.correlation_id, NEW.started_at)
       IS DISTINCT FROM
       (OLD.id, OLD.anchor_id, OLD.certificate_event_id, OLD.transfer_anchor_id, OLD.attempt_no,
        OLD.operation, OLD.channel_name, OLD.chaincode_name, OLD.chaincode_function,
        OLD.worker_id, OLD.correlation_id, OLD.started_at) THEN
        RAISE EXCEPTION 'blockchain attempt identity is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;

-- ---------------------------------------------------------------------------
-- 8. Certificates: TRANSFER issuance context, replacement link, supersession.
-- ---------------------------------------------------------------------------
ALTER TABLE certificates
    ADD COLUMN transfer_id uuid REFERENCES ownership_transfers (id) ON DELETE RESTRICT,
    ADD COLUMN supersedes_certificate_id uuid REFERENCES certificates (id) ON DELETE RESTRICT;
ALTER TABLE certificates DROP CONSTRAINT certificates_issuance_context;
ALTER TABLE certificates ADD CONSTRAINT certificates_issuance_context CHECK (
    issuance_context IN ('INITIAL_REGISTRATION', 'TRANSFER')
);
ALTER TABLE certificates ADD CONSTRAINT certificates_transfer_context CHECK (
    (issuance_context = 'TRANSFER') = (transfer_id IS NOT NULL)
    AND (supersedes_certificate_id IS NULL OR issuance_context = 'TRANSFER')
    AND (supersedes_certificate_id IS NULL OR supersedes_certificate_id <> id)
);
ALTER TABLE certificates DROP CONSTRAINT certificates_snapshot_schema;
ALTER TABLE certificates ADD CONSTRAINT certificates_snapshot_schema CHECK (
    (issuance_context = 'INITIAL_REGISTRATION' AND snapshot_schema = 'sl-dlrbvp/certificate-snapshot/v1')
    OR (issuance_context = 'TRANSFER' AND snapshot_schema = 'sl-dlrbvp/certificate-snapshot/v2')
);
-- A certificate is superseded by at most one replacement.
CREATE UNIQUE INDEX certificates_one_successor
    ON certificates (supersedes_certificate_id)
    WHERE supersedes_certificate_id IS NOT NULL AND status <> 'FAILED';
CREATE INDEX certificates_transfer_idx ON certificates (transfer_id) WHERE transfer_id IS NOT NULL;

CREATE OR REPLACE FUNCTION sl_certificates_insert_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.issuance_context = 'TRANSFER' THEN
        -- A replacement certificate describes the ownership state an anchored,
        -- approved transfer produced, and that state must still be current.
        IF NOT EXISTS (
            SELECT 1
              FROM ownership_transfers t
              JOIN transfer_anchors ta ON ta.transfer_id = t.id AND ta.status = 'ANCHORED'
              JOIN ownership_interests oi ON oi.id = t.to_interest_id AND oi.is_current
              JOIN registration_anchors a ON a.id = NEW.registration_anchor_id
              JOIN registration_decisions d ON d.id = a.registration_decision_id
              JOIN parcels p ON p.id = t.parcel_id
             WHERE t.id = NEW.transfer_id
               AND t.status = 'APPROVED'
               AND t.parcel_id = NEW.parcel_id
               AND t.to_ownership_state_ref = NEW.ownership_state_ref
               AND t.superseded_certificate_id IS NOT DISTINCT FROM NEW.supersedes_certificate_id
               AND a.status = 'ANCHORED'
               AND a.parcel_id = NEW.parcel_id
               AND a.registration_decision_id = NEW.registration_decision_id
               AND a.registration_application_id = NEW.registration_application_id
               AND d.decision = 'APPROVED'
               AND p.status = 'REGISTERED'
               AND p.ledger_status = 'ANCHORED'
        ) THEN
            RAISE EXCEPTION 'a replacement certificate requires an approved, ANCHORED transfer '
                'whose ownership is current'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    ELSIF NOT EXISTS (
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
       OR NEW.revoked_at IS NOT NULL OR NEW.superseded_at IS NOT NULL OR NEW.failed_at IS NOT NULL
       OR NEW.superseded_by_certificate_id IS NOT NULL THEN
        RAISE EXCEPTION 'a new certificate starts PREPARING with no artefact or lifecycle facts'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;

-- Redefined from 0011 (0011 itself is untouched): adds the M9 columns to the
-- immutable snapshot, requires an approved transfer for ISSUED -> SUPERSEDED,
-- and permits exactly one later change to a SUPERSEDED row: writing its
-- successor link once the replacement certificate is ISSUED.
CREATE OR REPLACE FUNCTION sl_certificates_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF (NEW.id, NEW.certificate_number, NEW.public_verification_id, NEW.certificate_schema,
        NEW.snapshot_schema, NEW.template_version, NEW.issuance_context, NEW.parcel_id,
        NEW.registration_decision_id, NEW.registration_application_id, NEW.registration_anchor_id,
        NEW.ownership_state_ref, NEW.snapshot_canonical, NEW.snapshot_sha256, NEW.generated_at,
        NEW.requested_by_subject, NEW.idempotency_key, NEW.request_sha256, NEW.created_at,
        NEW.transfer_id, NEW.supersedes_certificate_id)
       IS DISTINCT FROM
       (OLD.id, OLD.certificate_number, OLD.public_verification_id, OLD.certificate_schema,
        OLD.snapshot_schema, OLD.template_version, OLD.issuance_context, OLD.parcel_id,
        OLD.registration_decision_id, OLD.registration_application_id, OLD.registration_anchor_id,
        OLD.ownership_state_ref, OLD.snapshot_canonical, OLD.snapshot_sha256, OLD.generated_at,
        OLD.requested_by_subject, OLD.idempotency_key, OLD.request_sha256, OLD.created_at,
        OLD.transfer_id, OLD.supersedes_certificate_id) THEN
        RAISE EXCEPTION 'certificate % snapshot is immutable', OLD.certificate_number
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    -- M9 successor link: the only change ever made to a SUPERSEDED certificate.
    IF OLD.status = 'SUPERSEDED' AND NEW.status = 'SUPERSEDED'
       AND OLD.superseded_by_certificate_id IS NULL
       AND NEW.superseded_by_certificate_id IS NOT NULL THEN
        IF (to_jsonb(NEW) - 'superseded_by_certificate_id' - 'version' - 'updated_at')
               IS DISTINCT FROM
           (to_jsonb(OLD) - 'superseded_by_certificate_id' - 'version' - 'updated_at') THEN
            RAISE EXCEPTION 'certificate % may only gain its successor link', OLD.certificate_number
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM certificates s
             WHERE s.id = NEW.superseded_by_certificate_id
               AND s.supersedes_certificate_id = OLD.id
               AND s.parcel_id = OLD.parcel_id
               AND s.status = 'ISSUED'
        ) THEN
            RAISE EXCEPTION 'certificate % successor must be its ISSUED replacement',
                OLD.certificate_number USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.version := OLD.version + 1;
        NEW.updated_at := clock_timestamp();
        RETURN NEW;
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

    -- SUPERSEDED only through an approved ownership transfer that names it (M9).
    IF NEW.status = 'SUPERSEDED' AND OLD.status = 'ISSUED' AND (
        NEW.superseded_by_certificate_id IS NOT NULL OR NOT EXISTS (
            SELECT 1 FROM ownership_transfers t
             WHERE t.superseded_certificate_id = OLD.id AND t.status = 'APPROVED'
               AND t.parcel_id = OLD.parcel_id
        )
    ) THEN
        RAISE EXCEPTION 'certificate % can only be superseded by an approved ownership transfer',
            OLD.certificate_number USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;

    NEW.version := OLD.version + 1;
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;

ALTER TABLE certificate_events DROP CONSTRAINT certificate_events_type;
ALTER TABLE certificate_events ADD CONSTRAINT certificate_events_type CHECK (
    event_type IN ('PREPARED', 'PDF_GENERATED', 'ANCHOR_REQUESTED', 'ANCHOR_RETRY_REQUESTED',
                   'ISSUED', 'ISSUE_FAILED', 'VERIFICATION_MISMATCH', 'REVOKED',
                   'REVOCATION_ANCHORED', 'SUPERSEDED', 'SUCCESSOR_LINKED')
);

-- ---------------------------------------------------------------------------
-- 9. Audit resource type for M9 events.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN',
                      'CERTIFICATE', 'OWNERSHIP_TRANSFER')
);
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "M9 intentionally refuses downgrade: ownership transfers, closed and new ownership "
        "interests, transfer anchors, superseded certificates and their history must be retained."
    )
