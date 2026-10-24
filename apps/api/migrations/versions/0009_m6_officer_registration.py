"""PR1-M6 officer review, survey acceptance and land registration.

Revision ID: 0009_m6_officer_registration
Revises: 0008_m5_photo_idempotency

Additive only. Nothing created by M3-M5 is dropped or rewritten:

* ``registration_applications`` gains the post-submission review states and an
  explicit link to the registered parcel. The M4 guard is replaced by one that
  keeps every citizen field and submission snapshot frozen after submission and
  admits only the transitions in the M6 matrix.
* ``surveys`` gains ``CORRECTION_REQUESTED``. A submitted survey may now move to
  exactly one officer decision, only when a matching ``survey_reviews`` row
  exists, and nothing else about it may change. Decided surveys are terminal.
* Append-only ``survey_reviews`` and ``registration_decisions`` record each
  decision. The existing M4 ``application_events`` table is extended with
  transition columns to serve as the workflow history (no parallel table).
  ``audit_events`` (ADR-0014) records security-relevant attempts, including
  denials, that have no application row to hang from.
* ``parcels`` gains registration provenance and ``ledger_status``, constrained
  to ``NOT_ANCHORED`` until PR1-M7 delivers Fabric anchoring.
* ``ownership_interests`` gains the registration decision that opened it.

PROTOTYPE: none of this registers land or issues a legally binding title.
LEGAL VALIDATION REQUIRED for every review, registration and ownership rule.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0009_m6_officer_registration"
down_revision: str | None = "0008_m5_photo_idempotency"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Parcels: registration provenance and a neutral pre-M7 ledger state.
-- ---------------------------------------------------------------------------
ALTER TABLE parcels
    ADD COLUMN registered_at timestamptz,
    ADD COLUMN registered_by_subject text,
    ADD COLUMN ledger_status text NOT NULL DEFAULT 'NOT_ANCHORED';
-- Only the neutral state exists before PR1-M7. M7 widens this with its own
-- migration once a real Fabric transaction can be recorded.
ALTER TABLE parcels ADD CONSTRAINT parcels_ledger_status CHECK (ledger_status = 'NOT_ANCHORED');
ALTER TABLE parcels ADD CONSTRAINT parcels_registration_provenance CHECK (
    (registered_at IS NULL) = (registered_by_subject IS NULL)
);
-- One registered parcel per application and per source survey.
CREATE UNIQUE INDEX parcels_registration_application_key
    ON parcels (registration_application_id) WHERE registration_application_id IS NOT NULL;
CREATE UNIQUE INDEX parcels_source_survey_key
    ON parcels (source_survey_id) WHERE source_survey_id IS NOT NULL;

-- Registration provenance is immutable once recorded. A separate trigger, so
-- the verified M3 parcel guard function is not rewritten.
CREATE OR REPLACE FUNCTION sl_parcels_registration_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.registered_at IS NOT NULL AND (
        NEW.registered_at IS DISTINCT FROM OLD.registered_at
        OR NEW.registered_by_subject IS DISTINCT FROM OLD.registered_by_subject
        OR NEW.registration_application_id IS DISTINCT FROM OLD.registration_application_id
        OR NEW.source_survey_id IS DISTINCT FROM OLD.source_survey_id
    ) THEN
        RAISE EXCEPTION 'registration provenance of parcel % is immutable', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER parcels_06_registration_guard BEFORE UPDATE ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_registration_guard();

-- ---------------------------------------------------------------------------
-- 2. Surveys: correction state, one accepted survey per application, linear
--    revision lineage.
-- ---------------------------------------------------------------------------
ALTER TABLE surveys DROP CONSTRAINT surveys_status;
ALTER TABLE surveys ADD CONSTRAINT surveys_status CHECK (
    status IN (
        'ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'SUBMITTED', 'SUBMITTED_FOR_REVIEW',
        'ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED', 'SUPERSEDED'
    )
);
ALTER TABLE surveys ADD CONSTRAINT surveys_decided_has_submission CHECK (
    status NOT IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED') OR submitted_at IS NOT NULL
);
CREATE UNIQUE INDEX surveys_one_accepted_per_application
    ON surveys (registration_application_id)
    WHERE status = 'ACCEPTED' AND registration_application_id IS NOT NULL;
CREATE UNIQUE INDEX surveys_single_successor
    ON surveys (supersedes_survey_id) WHERE supersedes_survey_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- 3. Applications: review states, registered-parcel link, frozen snapshot.
-- ---------------------------------------------------------------------------
ALTER TABLE registration_applications
    ADD COLUMN registered_parcel_id uuid REFERENCES parcels (id) ON DELETE RESTRICT;
ALTER TABLE registration_applications DROP CONSTRAINT registration_applications_status;
ALTER TABLE registration_applications ADD CONSTRAINT registration_applications_status CHECK (
    status IN (
        'DRAFT', 'READY_FOR_SUBMISSION', 'SUBMITTED', 'UNDER_REVIEW',
        'SURVEY_CORRECTION_REQUESTED', 'SURVEY_ACCEPTED', 'REGISTERED', 'REJECTED'
    )
);
-- Same constraint name as M4: every post-submission state keeps the snapshot.
ALTER TABLE registration_applications DROP CONSTRAINT registration_applications_submitted_fields;
ALTER TABLE registration_applications ADD CONSTRAINT registration_applications_submitted_fields CHECK (
    status IN ('DRAFT', 'READY_FOR_SUBMISSION') OR (
        submitted_at IS NOT NULL AND submission_idempotency_key IS NOT NULL
        AND submitted_applicant_name IS NOT NULL AND submitted_contact_email IS NOT NULL
        AND submitted_contact_phone IS NOT NULL
    )
);
ALTER TABLE registration_applications ADD CONSTRAINT registration_applications_registered_parcel CHECK (
    (status = 'REGISTERED') = (registered_parcel_id IS NOT NULL)
);
CREATE UNIQUE INDEX registration_applications_registered_parcel_key
    ON registration_applications (registered_parcel_id) WHERE registered_parcel_id IS NOT NULL;
CREATE INDEX registration_applications_review_queue_idx
    ON registration_applications (status, submitted_at DESC)
    WHERE status NOT IN ('DRAFT', 'READY_FOR_SUBMISSION');

CREATE OR REPLACE FUNCTION sl_application_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    -- The only columns an officer decision may change after submission.
    review_columns constant text[] := ARRAY['status', 'version', 'updated_at', 'registered_parcel_id'];
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.reference_no IS DISTINCT FROM OLD.reference_no
       OR NEW.applicant_person_id IS DISTINCT FROM OLD.applicant_person_id
       OR NEW.applicant_subject IS DISTINCT FROM OLD.applicant_subject THEN
        RAISE EXCEPTION 'application identity and owner are immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('REGISTERED', 'REJECTED') THEN
        RAISE EXCEPTION 'application is % and can no longer change', OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('DRAFT', 'READY_FOR_SUBMISSION') THEN
        IF OLD.status = 'DRAFT' AND NEW.status = 'SUBMITTED' THEN
            RAISE EXCEPTION 'application must be ready before submission'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NEW.status NOT IN ('DRAFT', 'READY_FOR_SUBMISSION', 'SUBMITTED') THEN
            RAISE EXCEPTION 'invalid application lifecycle transition % -> %', OLD.status, NEW.status
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NEW.registered_parcel_id IS NOT NULL THEN
            RAISE EXCEPTION 'only a registration decision links a registered parcel'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    ELSE
        -- After submission every citizen field and the submission snapshot are
        -- frozen. Geometry is compared exactly, not through its JSON rendering.
        IF (to_jsonb(NEW) - review_columns - 'provisional_geometry')
               IS DISTINCT FROM (to_jsonb(OLD) - review_columns - 'provisional_geometry')
           OR (NEW.provisional_geometry IS NULL) <> (OLD.provisional_geometry IS NULL)
           OR (NEW.provisional_geometry IS NOT NULL
               AND NOT ST_OrderingEquals(NEW.provisional_geometry, OLD.provisional_geometry)) THEN
            RAISE EXCEPTION 'submitted application is immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT (
            (OLD.status = 'SUBMITTED' AND NEW.status IN ('UNDER_REVIEW', 'REJECTED'))
            OR (OLD.status = 'UNDER_REVIEW' AND NEW.status IN
                ('UNDER_REVIEW', 'SURVEY_CORRECTION_REQUESTED', 'SURVEY_ACCEPTED', 'REJECTED'))
            OR (OLD.status = 'SURVEY_CORRECTION_REQUESTED' AND NEW.status IN
                ('SURVEY_CORRECTION_REQUESTED', 'UNDER_REVIEW', 'SURVEY_ACCEPTED', 'REJECTED'))
            OR (OLD.status = 'SURVEY_ACCEPTED' AND NEW.status IN ('REGISTERED', 'REJECTED'))
        ) THEN
            RAISE EXCEPTION 'invalid application review transition % -> %', OLD.status, NEW.status
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NEW.registered_parcel_id IS DISTINCT FROM OLD.registered_parcel_id
           AND NEW.status <> 'REGISTERED' THEN
            RAISE EXCEPTION 'only registration links a registered parcel'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    END IF;
    NEW.version := OLD.version + 1;
    NEW.updated_at := now();
    RETURN NEW;
END
$$;

-- Documents of any non-editable application are immutable (M4 checked only SUBMITTED).
CREATE OR REPLACE FUNCTION sl_application_document_parent_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    application_status text;
BEGIN
    IF TG_OP = 'INSERT' THEN
        SELECT status INTO application_status
          FROM registration_applications WHERE id = NEW.application_id;
    ELSE
        SELECT status INTO application_status
          FROM registration_applications WHERE id = OLD.application_id;
    END IF;
    IF application_status NOT IN ('DRAFT', 'READY_FOR_SUBMISSION') THEN
        RAISE EXCEPTION 'submitted application documents are immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END
$$;

ALTER TABLE application_events DROP CONSTRAINT application_events_type;
ALTER TABLE application_events ADD CONSTRAINT application_events_type CHECK (
    event_type IN (
        'DRAFT_CREATED', 'DRAFT_UPDATED', 'DOCUMENT_UPLOADED', 'DOCUMENT_REMOVE_REQUESTED',
        'DOCUMENT_REMOVED', 'APPLICATION_READY', 'APPLICATION_SUBMITTED',
        'STALE_UPDATE_REJECTED', 'ACCESS_DENIED',
        'REVIEW_STARTED', 'SURVEY_CORRECTION_REQUESTED', 'SURVEY_ACCEPTED', 'SURVEY_REJECTED',
        'REGISTRATION_APPROVED', 'REGISTRATION_REJECTED', 'PARCEL_REGISTERED',
        'OWNERSHIP_REGISTERED'
    )
);
ALTER TABLE application_notifications DROP CONSTRAINT application_notifications_type;
ALTER TABLE application_notifications ADD CONSTRAINT application_notifications_type CHECK (
    notification_type IN (
        'APPLICATION_SUBMITTED', 'SURVEY_CORRECTION_REQUESTED', 'APPLICATION_REJECTED',
        'REGISTRATION_COMPLETED'
    )
);

-- ---------------------------------------------------------------------------
-- 4. Survey review decisions (one per survey revision, append-only).
-- ---------------------------------------------------------------------------
CREATE TABLE survey_reviews (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id               uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    application_id          uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    decision                text NOT NULL,
    survey_capture_version  integer NOT NULL,
    survey_revision         integer NOT NULL,
    -- ACCEPTED only: an immutable copy of the geometry the officer accepted.
    accepted_geometry       geometry(Polygon, 4326),
    area_sqm                numeric(14, 2),
    perimeter_m             numeric(12, 2),
    measurement_srid        integer,
    validation_report       jsonb NOT NULL,
    -- Shared with the surveyor and, for rejection, shown to the citizen.
    reason                  text,
    -- Officer-only. Never returned by a citizen or surveyor endpoint.
    internal_note           text,
    successor_survey_id     uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    decided_by_subject      text NOT NULL,
    decided_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    idempotency_key         text NOT NULL,
    request_sha256          char(64) NOT NULL,
    CONSTRAINT survey_reviews_survey_key UNIQUE (survey_id),
    CONSTRAINT survey_reviews_successor_key UNIQUE (successor_survey_id),
    CONSTRAINT survey_reviews_decision CHECK (decision IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED')),
    CONSTRAINT survey_reviews_versions_positive CHECK (survey_capture_version >= 1 AND survey_revision >= 1),
    CONSTRAINT survey_reviews_accepted_geometry CHECK (
        (decision = 'ACCEPTED') = (accepted_geometry IS NOT NULL)
        AND (decision <> 'ACCEPTED' OR (area_sqm > 0 AND perimeter_m > 0 AND measurement_srid IS NOT NULL))
    ),
    CONSTRAINT survey_reviews_accepted_geometry_valid CHECK (
        accepted_geometry IS NULL OR ST_IsValid(accepted_geometry)
    ),
    CONSTRAINT survey_reviews_reason_required CHECK (
        decision = 'ACCEPTED' OR (reason IS NOT NULL AND length(btrim(reason)) > 0)
    ),
    CONSTRAINT survey_reviews_successor_only_for_correction CHECK (
        (decision = 'CORRECTION_REQUESTED') = (successor_survey_id IS NOT NULL)
    ),
    CONSTRAINT survey_reviews_text_lengths CHECK (
        (reason IS NULL OR length(reason) <= 2000)
        AND (internal_note IS NULL OR length(internal_note) <= 2000)
    ),
    CONSTRAINT survey_reviews_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT survey_reviews_sha256_shape CHECK (request_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE INDEX survey_reviews_application_idx ON survey_reviews (application_id, decided_at);
CREATE TRIGGER survey_reviews_append_only BEFORE UPDATE OR DELETE ON survey_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 5. Survey guard: a submitted survey can take exactly one recorded decision.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sl_surveys_m5_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED') THEN
        RAISE EXCEPTION 'survey review decision % is final', OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'SUBMITTED_FOR_REVIEW' THEN
        IF NEW.status NOT IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED')
           OR (to_jsonb(NEW) - 'status' - 'updated_at' - 'draft_geometry')
                  IS DISTINCT FROM (to_jsonb(OLD) - 'status' - 'updated_at' - 'draft_geometry')
           OR (NEW.draft_geometry IS NULL) <> (OLD.draft_geometry IS NULL)
           OR (NEW.draft_geometry IS NOT NULL
               AND NOT ST_OrderingEquals(NEW.draft_geometry, OLD.draft_geometry)) THEN
            RAISE EXCEPTION 'submitted survey is immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM survey_reviews r
             WHERE r.survey_id = NEW.id AND r.decision = NEW.status
               AND r.survey_capture_version = OLD.capture_version
        ) THEN
            RAISE EXCEPTION 'a survey decision requires a matching review record'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.updated_at := now();
        RETURN NEW;
    END IF;
    IF NEW.status IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED') THEN
        RAISE EXCEPTION 'only a submitted survey can be reviewed'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.assigned_surveyor_subject IS DISTINCT FROM OLD.assigned_surveyor_subject
       OR NEW.assigned_by_subject IS DISTINCT FROM OLD.assigned_by_subject
       OR NEW.survey_purpose IS DISTINCT FROM OLD.survey_purpose
       OR NEW.parcel_id IS DISTINCT FROM OLD.parcel_id
       OR NEW.registration_application_id IS DISTINCT FROM OLD.registration_application_id
       OR NEW.version IS DISTINCT FROM OLD.version
       OR NEW.supersedes_survey_id IS DISTINCT FROM OLD.supersedes_survey_id THEN
        RAISE EXCEPTION 'survey assignment identity is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'IN_PROGRESS' AND NEW.status = 'ASSIGNED' THEN
        RAISE EXCEPTION 'survey cannot return to assigned'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.status = 'SUBMITTED_FOR_REVIEW' AND OLD.status NOT IN ('ASSIGNED', 'IN_PROGRESS') THEN
        RAISE EXCEPTION 'invalid survey lifecycle transition'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.capture_version NOT IN (OLD.capture_version, OLD.capture_version + 1) THEN
        RAISE EXCEPTION 'survey capture version may only remain unchanged or increment by one'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
END $$;

-- Evidence of any submitted or decided survey is immutable.
CREATE OR REPLACE FUNCTION sl_survey_photo_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_status text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'survey photo metadata is retained'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT status INTO parent_status FROM surveys WHERE id = COALESCE(NEW.survey_id, OLD.survey_id);
    IF parent_status IN ('SUBMITTED_FOR_REVIEW', 'ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED', 'SUPERSEDED') THEN
        RAISE EXCEPTION 'submitted survey evidence is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'UPDATE' AND (
        NEW.survey_id IS DISTINCT FROM OLD.survey_id
        OR NEW.object_key IS DISTINCT FROM OLD.object_key
        OR NEW.storage_bucket IS DISTINCT FROM OLD.storage_bucket
        OR NEW.content_type IS DISTINCT FROM OLD.content_type
        OR NEW.size_bytes IS DISTINCT FROM OLD.size_bytes
        OR NEW.sha256 IS DISTINCT FROM OLD.sha256
        OR NEW.storage_etag IS DISTINCT FROM OLD.storage_etag
        OR NEW.uploaded_by_subject IS DISTINCT FROM OLD.uploaded_by_subject
        OR NEW.uploaded_at IS DISTINCT FROM OLD.uploaded_at
    ) THEN
        RAISE EXCEPTION 'survey photo metadata is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END $$;

-- ---------------------------------------------------------------------------
-- 6. Registration decisions (one per application, append-only).
-- ---------------------------------------------------------------------------
CREATE TABLE registration_decisions (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id          uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    decision                text NOT NULL,
    application_version     integer NOT NULL,
    survey_review_id        uuid REFERENCES survey_reviews (id) ON DELETE RESTRICT,
    survey_id               uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    parcel_id               uuid REFERENCES parcels (id) ON DELETE RESTRICT,
    -- Placeholder vocabulary. LEGAL VALIDATION REQUIRED.
    interest_type           text,
    final_validation_report jsonb,
    -- Citizen-visible for rejection; an approval note otherwise.
    reason                  text,
    internal_note           text,
    decided_by_subject      text NOT NULL,
    decided_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    idempotency_key         text NOT NULL,
    request_sha256          char(64) NOT NULL,
    CONSTRAINT registration_decisions_application_key UNIQUE (application_id),
    CONSTRAINT registration_decisions_parcel_key UNIQUE (parcel_id),
    CONSTRAINT registration_decisions_decision CHECK (decision IN ('APPROVED', 'REJECTED')),
    CONSTRAINT registration_decisions_approved_shape CHECK (
        decision <> 'APPROVED' OR (
            survey_review_id IS NOT NULL AND survey_id IS NOT NULL AND parcel_id IS NOT NULL
            AND interest_type IS NOT NULL AND final_validation_report IS NOT NULL
        )
    ),
    CONSTRAINT registration_decisions_rejected_shape CHECK (
        decision <> 'REJECTED' OR (
            parcel_id IS NULL AND interest_type IS NULL
            AND reason IS NOT NULL AND length(btrim(reason)) > 0
        )
    ),
    CONSTRAINT registration_decisions_interest_type CHECK (
        interest_type IS NULL OR interest_type IN ('FREEHOLD_SOLE', 'LEASEHOLD', 'CUSTOMARY')
    ),
    CONSTRAINT registration_decisions_text_lengths CHECK (
        (reason IS NULL OR length(reason) <= 2000)
        AND (internal_note IS NULL OR length(internal_note) <= 2000)
    ),
    CONSTRAINT registration_decisions_version_positive CHECK (application_version >= 1),
    CONSTRAINT registration_decisions_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT registration_decisions_sha256_shape CHECK (request_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE TRIGGER registration_decisions_append_only BEFORE UPDATE OR DELETE ON registration_decisions
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- ---------------------------------------------------------------------------
-- 7. Ownership: the decision that opened an interest, and it stays immutable.
-- ---------------------------------------------------------------------------
ALTER TABLE ownership_interests
    ADD COLUMN registration_decision_id uuid REFERENCES registration_decisions (id) ON DELETE RESTRICT;
ALTER TABLE ownership_interests ADD CONSTRAINT ownership_interests_initial_registration_decision CHECK (
    registration_decision_id IS NULL OR source_event = 'INITIAL_REGISTRATION'
);
CREATE INDEX ownership_interests_decision_idx ON ownership_interests (registration_decision_id);

CREATE OR REPLACE FUNCTION sl_ownership_interests_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'ownership interests are never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NOT OLD.is_current OR NEW.is_current
       OR (NEW.id, NEW.parcel_id, NEW.person_id, NEW.institution_id, NEW.interest_type,
           NEW.share_numerator, NEW.share_denominator, NEW.start_date, NEW.source_event,
           NEW.created_by_subject, NEW.created_at, NEW.registration_decision_id)
          IS DISTINCT FROM
          (OLD.id, OLD.parcel_id, OLD.person_id, OLD.institution_id, OLD.interest_type,
           OLD.share_numerator, OLD.share_denominator, OLD.start_date, OLD.source_event,
           OLD.created_by_subject, OLD.created_at, OLD.registration_decision_id)
    THEN
        RAISE EXCEPTION 'an ownership interest may only be closed, never edited or reopened'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.closed_at := COALESCE(NEW.closed_at, now());
    RETURN NEW;
END
$$;

-- ---------------------------------------------------------------------------
-- 8. Workflow history: the existing append-only M4 `application_events` table
--    is extended rather than duplicated. A transition event carries from/to
--    state, the capability exercised and the related survey/parcel. Every
--    post-submission status change must have one in the same transaction.
--    Existing M4 rows are untouched (all new columns are NULL for them).
-- ---------------------------------------------------------------------------
ALTER TABLE application_events
    ADD COLUMN from_status text,
    ADD COLUMN to_status text,
    ADD COLUMN actor_capability text,
    ADD COLUMN reason text,
    ADD COLUMN survey_id uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    ADD COLUMN parcel_id uuid REFERENCES parcels (id) ON DELETE RESTRICT,
    ADD COLUMN txid bigint;
-- Default only for new rows; historical rows keep NULL rather than a fake txid.
ALTER TABLE application_events ALTER COLUMN txid SET DEFAULT txid_current();
ALTER TABLE application_events ADD CONSTRAINT application_events_transition_shape CHECK (
    (from_status IS NULL) = (to_status IS NULL)
    AND (to_status IS NULL OR (actor_capability IS NOT NULL AND txid IS NOT NULL))
);
ALTER TABLE application_events ADD CONSTRAINT application_events_reason_length CHECK (
    reason IS NULL OR length(reason) <= 2000
);
CREATE INDEX application_events_transitions_idx
    ON application_events (application_id, occurred_at) WHERE to_status IS NOT NULL;

CREATE OR REPLACE FUNCTION sl_application_status_history_required() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status IS DISTINCT FROM OLD.status
       AND NEW.status NOT IN ('DRAFT', 'READY_FOR_SUBMISSION') THEN
        IF NOT EXISTS (
            SELECT 1 FROM application_events e
             WHERE e.application_id = NEW.id AND e.from_status = OLD.status
               AND e.to_status = NEW.status AND e.txid = txid_current()
        ) THEN
            RAISE EXCEPTION 'status change % -> % has no workflow history event', OLD.status, NEW.status
                USING ERRCODE = 'check_violation', CONSTRAINT = 'application_status_history_required';
        END IF;
    END IF;
    RETURN NULL;
END
$$;
CREATE CONSTRAINT TRIGGER registration_applications_history_required
    AFTER UPDATE OF status ON registration_applications
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION sl_application_status_history_required();

-- ---------------------------------------------------------------------------
-- 9. Domain audit events (ADR-0014). Append-only; no FKs so that denied
--    requests naming non-existent resources are still recorded.
-- ---------------------------------------------------------------------------
CREATE TABLE audit_events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    occurred_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    correlation_id  text,
    actor_subject   text NOT NULL,
    actor_roles     text[] NOT NULL DEFAULT '{}',
    action          text NOT NULL,
    outcome         text NOT NULL,
    resource_type   text NOT NULL,
    resource_id     uuid,
    application_id  uuid,
    details         jsonb NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT audit_events_action_shape CHECK (action ~ '^[A-Z][A-Z_]{2,63}$'),
    CONSTRAINT audit_events_outcome CHECK (
        outcome IN ('SUCCESS', 'DENIED', 'CONFLICT', 'REPLAYED', 'PRECONDITION_FAILED', 'FAILED')
    ),
    CONSTRAINT audit_events_resource_type CHECK (
        resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                          'DOCUMENT', 'SURVEY_PHOTO')
    ),
    CONSTRAINT audit_events_details_bounded CHECK (length(details::text) <= 4000),
    CONSTRAINT audit_events_correlation_length CHECK (correlation_id IS NULL OR length(correlation_id) <= 128)
);
CREATE INDEX audit_events_application_idx ON audit_events (application_id, occurred_at)
    WHERE application_id IS NOT NULL;
CREATE INDEX audit_events_resource_idx ON audit_events (resource_type, resource_id, occurred_at);
CREATE INDEX audit_events_actor_idx ON audit_events (actor_subject, occurred_at);
CREATE TRIGGER audit_events_append_only BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "M6 intentionally refuses downgrade: review decisions, registered parcels, ownership "
        "and audit history must be retained."
    )
