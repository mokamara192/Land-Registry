"""PR2-M3 increment 2: legacy QA exceptions, resurvey cases, field evidence, parcel status
history and boundary-correction proposals.

Revision ID: 0016_pr2m3_resurvey_boundary
Revises: 0015_pr2m3_survey_qa

ADR-0022 (Accepted, Option A) clarifications implemented here:

* C-4 legacy QA exception. ``survey_legacy_qa_reviews`` is a separate, append-only QA
  record for an ACCEPTED survey that FAILS one or more of L-1..L-4 (so it carries no
  PR1_PRE_QA marker). Its insert guard computes the failed criteria, refuses the assigned
  surveyor (SoD-2, SQLSTATE 42501) and binds the review to the survey's current capture
  version and geometry hash. The survey row and its ``survey_reviews`` history are never
  touched. Registration accepts an APPROVED legacy QA review of the current capture
  version as a QA basis; nothing else changes.
* OI-9 resurvey case. ``resurvey_cases`` is a first-class parcel-only case for a
  REGISTERED parcel. Surveys are linked to it through the append-only
  ``resurvey_case_surveys`` table (no column is added to ``surveys``); a successor
  revision is linked by trigger. ``survey_reviews`` gains a nullable ``resurvey_case_id``,
  ``application_id`` becomes nullable and ``survey_reviews_one_parent`` requires exactly
  one parent. Every existing row keeps its application parent. No application is
  fabricated.
* Field evidence. ``field_evidence_records``: append-only metadata (kind, description,
  optional point, optional private object in the existing field-survey evidence bucket
  ``SURVEY_PHOTOS`` under a ``field_evidence/`` key prefix, with SHA-256)
  attached to exactly one of a survey (frozen once submitted), a resurvey case or a
  boundary-correction proposal. ACTIVE -> SUPERSEDED is the only change.
* C-5 parcel status history. ``parcel_status_history`` is append-only and written only by
  the parcel trigger, plus one back-fill row per existing parcel (its current status when
  0016 ran; earlier transitions were never recorded and are not invented).
* C-2 boundary-correction proposals. ``boundary_correction_proposals`` stores a PROPOSED
  boundary from a registry-accepted, QA-approved resurvey, with its own geometry hash
  (SHA-256/EWKB-NDR/SRID4326). Its states are REQUESTED, UNDER_REVIEW, REJECTED and
  WITHDRAWN only: no state means approved or applied, and nothing writes
  ``parcels.geometry`` or ``parcel_geometry_versions``.
* AC2-41 hardening. ``parcel_geometry_versions`` rows can now be written only by the
  parcel trigger (a direct INSERT is refused).

Downgrade is refused, as for 0009-0015.

PROTOTYPE: synthetic data. Who may QA, certify, request or review a correction, the
legal effect of a boundary proposal and of any parcel state: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0016_pr2m3_resurvey_boundary"
down_revision: str | None = "0015_pr2m3_survey_qa"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ===========================================================================
-- 1. Legacy QA exception route (ADR-0022 C-4).
-- ===========================================================================
CREATE TABLE survey_legacy_qa_reviews (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id                   uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    survey_capture_version      integer NOT NULL,
    survey_revision             integer NOT NULL,
    decision                    text NOT NULL,
    -- L-1..L-4 criteria the survey failed when reviewed (computed by the guard).
    failed_criteria             text[] NOT NULL,
    checks                      jsonb NOT NULL,
    reviewed_geometry_sha256    char(64) NOT NULL,
    reason                      text,
    reviewer_comment            text,
    reviewed_by_subject         text NOT NULL,
    reviewed_at                 timestamptz NOT NULL DEFAULT clock_timestamp(),
    idempotency_key             text NOT NULL,
    request_sha256              char(64) NOT NULL,
    CONSTRAINT survey_legacy_qa_reviews_one_per_capture UNIQUE (survey_id, survey_capture_version),
    CONSTRAINT survey_legacy_qa_reviews_decision CHECK (decision IN ('APPROVED', 'NOT_APPROVED')),
    CONSTRAINT survey_legacy_qa_reviews_versions_positive CHECK (
        survey_capture_version >= 1 AND survey_revision >= 1),
    CONSTRAINT survey_legacy_qa_reviews_criteria CHECK (
        cardinality(failed_criteria) >= 1
        AND failed_criteria <@ ARRAY['L-1', 'L-2', 'L-3', 'L-4']::text[]),
    CONSTRAINT survey_legacy_qa_reviews_reason CHECK (
        decision = 'APPROVED' OR (reason IS NOT NULL AND length(btrim(reason)) > 0)),
    CONSTRAINT survey_legacy_qa_reviews_text_lengths CHECK (
        (reason IS NULL OR length(reason) <= 2000)
        AND (reviewer_comment IS NULL OR length(reviewer_comment) <= 2000)),
    CONSTRAINT survey_legacy_qa_reviews_subject_not_blank CHECK (
        length(btrim(reviewed_by_subject)) > 0),
    CONSTRAINT survey_legacy_qa_reviews_key_not_blank CHECK (
        length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT survey_legacy_qa_reviews_sha256_shape CHECK (
        request_sha256 ~ '^[0-9a-f]{64}$' AND reviewed_geometry_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE TRIGGER survey_legacy_qa_reviews_append_only
    BEFORE UPDATE OR DELETE ON survey_legacy_qa_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
COMMENT ON TABLE survey_legacy_qa_reviews IS
    'PR2-M3: QA of an ACCEPTED survey that fails L-1..L-4 (append-only). The historical '
    'acceptance is unchanged; this is a later, separate QA decision.';

CREATE OR REPLACE FUNCTION sl_survey_legacy_qa_reviews_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    s record;
    r record;
    cut timestamptz;
    failed text[] := ARRAY[]::text[];
BEGIN
    SELECT id, status, capture_version, version, assigned_surveyor_subject, draft_geometry
      INTO s FROM surveys WHERE id = NEW.survey_id FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'survey not found' USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF NEW.reviewed_by_subject = s.assigned_surveyor_subject THEN
        RAISE EXCEPTION 'the assigned surveyor cannot QA their own survey (SoD-2)'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF s.status <> 'ACCEPTED' THEN
        RAISE EXCEPTION 'the legacy QA route is only for ACCEPTED surveys (status %)', s.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.survey_capture_version <> s.capture_version OR NEW.survey_revision <> s.version THEN
        RAISE EXCEPTION 'legacy QA review must name the current survey capture version'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF s.draft_geometry IS NULL THEN
        RAISE EXCEPTION 'a survey without a boundary cannot be QA reviewed'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l WHERE l.survey_id = s.id) THEN
        RAISE EXCEPTION 'survey is PR1_PRE_QA (passes L-1..L-4); no legacy QA review applies'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF EXISTS (SELECT 1 FROM survey_qa_reviews q
                WHERE q.survey_id = s.id AND q.decision = 'APPROVED'
                  AND q.survey_capture_version = s.capture_version) THEN
        RAISE EXCEPTION 'survey already has an approved QA review of its capture version'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT cutover_at INTO cut FROM survey_qa_gate_cutovers WHERE revision = '0015_pr2m3_survey_qa';
    SELECT id, survey_capture_version, accepted_geometry IS NOT NULL AS has_geometry, decided_at
      INTO r FROM survey_reviews
     WHERE survey_id = s.id AND decision = 'ACCEPTED'
     ORDER BY decided_at DESC LIMIT 1;
    IF NOT FOUND THEN
        failed := array_append(failed, 'L-1');
    ELSE
        IF r.survey_capture_version <> s.capture_version THEN
            failed := array_append(failed, 'L-2');
        END IF;
        IF NOT r.has_geometry THEN
            failed := array_append(failed, 'L-3');
        END IF;
        IF cut IS NULL OR r.decided_at >= cut THEN
            failed := array_append(failed, 'L-4');
        END IF;
    END IF;
    IF cardinality(failed) = 0 THEN
        RAISE EXCEPTION 'survey passes L-1..L-4; it qualifies for PR1_PRE_QA, not legacy QA'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.failed_criteria := failed;
    NEW.reviewed_geometry_sha256 := encode(sha256(ST_AsEWKB(s.draft_geometry, 'NDR')), 'hex');
    NEW.reviewed_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER survey_legacy_qa_reviews_guard BEFORE INSERT ON survey_legacy_qa_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_survey_legacy_qa_reviews_guard();

-- ===========================================================================
-- 2. Resurvey cases (resolves ADR-0022 OI-9).
-- ===========================================================================
CREATE SEQUENCE resurvey_case_ref_seq;
CREATE TABLE resurvey_cases (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_ref                    text NOT NULL DEFAULT (
        'RSC-' || to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY') || '-'
        || lpad(nextval('resurvey_case_ref_seq')::text, 6, '0')),
    parcel_id                   uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    status                      text NOT NULL DEFAULT 'OPEN',
    reason                      text NOT NULL,
    accepted_survey_review_id   uuid REFERENCES survey_reviews (id) ON DELETE RESTRICT,
    created_by_subject          text NOT NULL,
    created_at                  timestamptz NOT NULL DEFAULT clock_timestamp(),
    closed_at                   timestamptz,
    closed_by_subject           text,
    close_reason                text,
    version                     integer NOT NULL DEFAULT 1,
    idempotency_key             text NOT NULL,
    request_sha256              char(64) NOT NULL,
    CONSTRAINT resurvey_cases_ref_key UNIQUE (case_ref),
    CONSTRAINT resurvey_cases_ref_format CHECK (case_ref ~ '^RSC-[0-9]{4}-[0-9]{6}$'),
    CONSTRAINT resurvey_cases_status CHECK (status IN ('OPEN', 'SURVEY_ACCEPTED', 'CLOSED')),
    CONSTRAINT resurvey_cases_reason CHECK (length(btrim(reason)) BETWEEN 1 AND 2000),
    CONSTRAINT resurvey_cases_accepted_shape CHECK (
        status <> 'SURVEY_ACCEPTED' OR accepted_survey_review_id IS NOT NULL),
    CONSTRAINT resurvey_cases_closed_shape CHECK (
        (status = 'CLOSED') = (closed_at IS NOT NULL)
        AND (closed_at IS NULL) = (closed_by_subject IS NULL)
        AND (closed_at IS NULL) = (close_reason IS NULL)),
    CONSTRAINT resurvey_cases_close_reason_length CHECK (
        close_reason IS NULL OR length(btrim(close_reason)) BETWEEN 1 AND 2000),
    CONSTRAINT resurvey_cases_version_positive CHECK (version >= 1),
    CONSTRAINT resurvey_cases_key_unique UNIQUE (created_by_subject, idempotency_key),
    CONSTRAINT resurvey_cases_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT resurvey_cases_sha256_shape CHECK (request_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE UNIQUE INDEX resurvey_cases_one_open_per_parcel
    ON resurvey_cases (parcel_id) WHERE status <> 'CLOSED';
CREATE INDEX resurvey_cases_status_idx ON resurvey_cases (status, created_at DESC);
COMMENT ON TABLE resurvey_cases IS
    'PR2-M3 parcel-only resurvey case for a REGISTERED parcel (ADR-0022 OI-9). Creating or '
    'deciding it never changes the parcel, its geometry, status or registration anchor.';

-- Surveys linked to a case (no column is added to surveys).
CREATE TABLE resurvey_case_surveys (
    survey_id           uuid PRIMARY KEY REFERENCES surveys (id) ON DELETE RESTRICT,
    resurvey_case_id    uuid NOT NULL REFERENCES resurvey_cases (id) ON DELETE RESTRICT,
    linked_at           timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX resurvey_case_surveys_case_idx ON resurvey_case_surveys (resurvey_case_id);
CREATE TRIGGER resurvey_case_surveys_append_only
    BEFORE UPDATE OR DELETE ON resurvey_case_surveys
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE TABLE resurvey_case_events (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    resurvey_case_id    uuid NOT NULL REFERENCES resurvey_cases (id) ON DELETE RESTRICT,
    event_type          text NOT NULL,
    survey_id           uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    actor_subject       text NOT NULL,
    detail              text,
    recorded_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT resurvey_case_events_type CHECK (
        event_type IN ('CREATED', 'SURVEY_ASSIGNED', 'SURVEY_REVIEWED', 'SURVEY_ACCEPTED',
                       'CLOSED')),
    CONSTRAINT resurvey_case_events_detail_length CHECK (detail IS NULL OR length(detail) <= 2000)
);
CREATE INDEX resurvey_case_events_case_idx ON resurvey_case_events (resurvey_case_id, recorded_at);
CREATE TRIGGER resurvey_case_events_append_only
    BEFORE UPDATE OR DELETE ON resurvey_case_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- survey_reviews: exactly one parent (application OR resurvey case). Existing rows keep
-- their application parent; no row is updated.
ALTER TABLE survey_reviews
    ADD COLUMN resurvey_case_id uuid REFERENCES resurvey_cases (id) ON DELETE RESTRICT;
ALTER TABLE survey_reviews ALTER COLUMN application_id DROP NOT NULL;
ALTER TABLE survey_reviews ADD CONSTRAINT survey_reviews_one_parent CHECK (
    num_nonnulls(application_id, resurvey_case_id) = 1);
CREATE UNIQUE INDEX survey_reviews_one_accepted_per_resurvey_case
    ON survey_reviews (resurvey_case_id)
    WHERE decision = 'ACCEPTED' AND resurvey_case_id IS NOT NULL;
CREATE INDEX survey_reviews_resurvey_case_idx ON survey_reviews (resurvey_case_id, decided_at)
    WHERE resurvey_case_id IS NOT NULL;

CREATE OR REPLACE FUNCTION sl_survey_reviews_parent_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.application_id IS NOT NULL THEN
        IF NOT EXISTS (SELECT 1 FROM surveys s
                        WHERE s.id = NEW.survey_id
                          AND s.registration_application_id = NEW.application_id) THEN
            RAISE EXCEPTION 'survey review names an application the survey does not belong to'
                USING ERRCODE = 'check_violation', CONSTRAINT = 'survey_reviews_one_parent';
        END IF;
    ELSIF NOT EXISTS (SELECT 1 FROM resurvey_case_surveys l
                       WHERE l.survey_id = NEW.survey_id
                         AND l.resurvey_case_id = NEW.resurvey_case_id) THEN
        RAISE EXCEPTION 'survey review names a resurvey case the survey does not belong to'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'survey_reviews_one_parent';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER survey_reviews_parent_guard BEFORE INSERT ON survey_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_survey_reviews_parent_guard();

CREATE OR REPLACE FUNCTION sl_resurvey_cases_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    parcel_status text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'resurvey cases are never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        SELECT status INTO parcel_status FROM parcels WHERE id = NEW.parcel_id;
        IF parcel_status IS DISTINCT FROM 'REGISTERED' THEN
            RAISE EXCEPTION 'a resurvey case needs a REGISTERED parcel (status %)', parcel_status
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF NEW.status <> 'OPEN' OR NEW.version <> 1 OR NEW.accepted_survey_review_id IS NOT NULL
           OR NEW.closed_at IS NOT NULL THEN
            RAISE EXCEPTION 'a resurvey case starts OPEN'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.created_at := clock_timestamp();
        RETURN NEW;
    END IF;
    IF (NEW.id, NEW.case_ref, NEW.parcel_id, NEW.reason, NEW.created_by_subject, NEW.created_at,
        NEW.idempotency_key, NEW.request_sha256)
       IS DISTINCT FROM
       (OLD.id, OLD.case_ref, OLD.parcel_id, OLD.reason, OLD.created_by_subject, OLD.created_at,
        OLD.idempotency_key, OLD.request_sha256) THEN
        RAISE EXCEPTION 'resurvey case identity is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'CLOSED' THEN
        RAISE EXCEPTION 'resurvey case % is closed', OLD.case_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.version <> OLD.version + 1 THEN
        RAISE EXCEPTION 'resurvey case version must increment by one'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'SURVEY_ACCEPTED'
       AND NEW.accepted_survey_review_id IS DISTINCT FROM OLD.accepted_survey_review_id THEN
        RAISE EXCEPTION 'the accepted resurvey of a case is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'OPEN' AND NEW.status = 'SURVEY_ACCEPTED' THEN
        IF NOT EXISTS (SELECT 1 FROM survey_reviews r
                        WHERE r.id = NEW.accepted_survey_review_id
                          AND r.resurvey_case_id = NEW.id AND r.decision = 'ACCEPTED') THEN
            RAISE EXCEPTION 'SURVEY_ACCEPTED needs an ACCEPTED review of a survey of this case'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    ELSIF NEW.status = 'CLOSED' AND OLD.status IN ('OPEN', 'SURVEY_ACCEPTED') THEN
        IF EXISTS (SELECT 1 FROM resurvey_case_surveys l JOIN surveys s ON s.id = l.survey_id
                    WHERE l.resurvey_case_id = NEW.id
                      AND s.status IN ('ASSIGNED', 'IN_PROGRESS', 'SUBMITTED_FOR_REVIEW',
                                       'QA_IN_REVIEW', 'QA_APPROVED')) THEN
            RAISE EXCEPTION 'a resurvey case with an open survey cannot be closed'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF EXISTS (SELECT 1 FROM boundary_correction_proposals b
                    WHERE b.resurvey_case_id = NEW.id
                      AND b.status IN ('REQUESTED', 'UNDER_REVIEW')) THEN
            RAISE EXCEPTION 'a resurvey case with an open boundary proposal cannot be closed'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.closed_at := clock_timestamp();
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        RAISE EXCEPTION 'invalid resurvey case transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END $$;

CREATE OR REPLACE FUNCTION sl_resurvey_cases_record_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO resurvey_case_events (resurvey_case_id, event_type, actor_subject, detail)
        VALUES (NEW.id, 'CREATED', NEW.created_by_subject, NEW.reason);
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        IF NEW.status = 'SURVEY_ACCEPTED' THEN
            INSERT INTO resurvey_case_events
                (resurvey_case_id, event_type, survey_id, actor_subject)
            SELECT NEW.id, 'SURVEY_ACCEPTED', r.survey_id, r.decided_by_subject
              FROM survey_reviews r WHERE r.id = NEW.accepted_survey_review_id;
        ELSIF NEW.status = 'CLOSED' THEN
            INSERT INTO resurvey_case_events (resurvey_case_id, event_type, actor_subject, detail)
            VALUES (NEW.id, 'CLOSED', NEW.closed_by_subject, NEW.close_reason);
        END IF;
    END IF;
    RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION sl_resurvey_case_surveys_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    s record;
    c record;
BEGIN
    SELECT id, status, survey_purpose, parcel_id, registration_application_id,
           supersedes_survey_id
      INTO s FROM surveys WHERE id = NEW.survey_id;
    SELECT id, status, parcel_id INTO c FROM resurvey_cases WHERE id = NEW.resurvey_case_id
       FOR UPDATE;
    IF s.id IS NULL OR c.id IS NULL THEN
        RAISE EXCEPTION 'survey or resurvey case not found' USING ERRCODE = 'foreign_key_violation';
    END IF;
    IF c.status <> 'OPEN' THEN
        RAISE EXCEPTION 'surveys can be added only to an OPEN resurvey case (status %)', c.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF s.survey_purpose <> 'RESURVEY' OR s.registration_application_id IS NOT NULL
       OR s.parcel_id IS DISTINCT FROM c.parcel_id OR s.status <> 'ASSIGNED' THEN
        RAISE EXCEPTION 'a resurvey case survey is a new parcel-only RESURVEY of the case parcel'
            USING ERRCODE = 'check_violation', CONSTRAINT = 'resurvey_case_surveys_shape';
    END IF;
    IF EXISTS (SELECT 1 FROM resurvey_case_surveys l JOIN surveys o ON o.id = l.survey_id
                WHERE l.resurvey_case_id = NEW.resurvey_case_id
                  AND o.status IN ('ASSIGNED', 'IN_PROGRESS', 'SUBMITTED_FOR_REVIEW',
                                   'QA_IN_REVIEW', 'QA_APPROVED')
                  AND o.id IS DISTINCT FROM s.supersedes_survey_id) THEN
        RAISE EXCEPTION 'this resurvey case already has an open survey'
            USING ERRCODE = 'unique_violation', CONSTRAINT = 'resurvey_case_one_open_survey';
    END IF;
    NEW.linked_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER resurvey_case_surveys_guard BEFORE INSERT ON resurvey_case_surveys
    FOR EACH ROW EXECUTE FUNCTION sl_resurvey_case_surveys_guard();

CREATE OR REPLACE FUNCTION sl_resurvey_case_surveys_record_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO resurvey_case_events (resurvey_case_id, event_type, survey_id, actor_subject, detail)
    SELECT NEW.resurvey_case_id, 'SURVEY_ASSIGNED', s.id, s.assigned_by_subject,
           'Revision ' || s.version
      FROM surveys s WHERE s.id = NEW.survey_id;
    RETURN NULL;
END $$;
CREATE TRIGGER resurvey_case_surveys_record_event AFTER INSERT ON resurvey_case_surveys
    FOR EACH ROW EXECUTE FUNCTION sl_resurvey_case_surveys_record_event();

-- A successor revision of a case survey (QA return or correction request) stays in the case.
CREATE OR REPLACE FUNCTION sl_surveys_link_resurvey_successor() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.supersedes_survey_id IS NOT NULL THEN
        INSERT INTO resurvey_case_surveys (survey_id, resurvey_case_id)
        SELECT NEW.id, l.resurvey_case_id
          FROM resurvey_case_surveys l WHERE l.survey_id = NEW.supersedes_survey_id;
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER surveys_95_link_resurvey_successor AFTER INSERT ON surveys
    FOR EACH ROW EXECUTE FUNCTION sl_surveys_link_resurvey_successor();

CREATE OR REPLACE FUNCTION sl_survey_reviews_record_case_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.resurvey_case_id IS NOT NULL THEN
        INSERT INTO resurvey_case_events
            (resurvey_case_id, event_type, survey_id, actor_subject, detail)
        VALUES (NEW.resurvey_case_id, 'SURVEY_REVIEWED', NEW.survey_id, NEW.decided_by_subject,
                NEW.decision);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER survey_reviews_record_case_event AFTER INSERT ON survey_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_survey_reviews_record_case_event();

-- ===========================================================================
-- 3. Boundary-correction proposals (ADR-0022 C-2): proposed only, never applied.
-- ===========================================================================
CREATE SEQUENCE boundary_correction_ref_seq;
CREATE TABLE boundary_correction_proposals (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_ref                text NOT NULL DEFAULT (
        'BCP-' || to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY') || '-'
        || lpad(nextval('boundary_correction_ref_seq')::text, 6, '0')),
    parcel_id                   uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    resurvey_case_id            uuid NOT NULL REFERENCES resurvey_cases (id) ON DELETE RESTRICT,
    source_survey_id            uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    source_survey_review_id     uuid NOT NULL REFERENCES survey_reviews (id) ON DELETE RESTRICT,
    source_qa_review_id         uuid NOT NULL REFERENCES survey_qa_reviews (id) ON DELETE RESTRICT,
    source_capture_version      integer NOT NULL,
    -- The authoritative version the proposal would replace, and its hash (set by guard).
    current_geometry_version_id uuid NOT NULL
                                    REFERENCES parcel_geometry_versions (id) ON DELETE RESTRICT,
    current_geometry_sha256     char(64) NOT NULL,
    -- The PROPOSED boundary (copied by the guard from the accepted resurvey geometry).
    proposed_geometry           geometry(MultiPolygon, 4326) NOT NULL,
    proposed_geometry_sha256    char(64) NOT NULL,
    proposed_area_sqm           numeric(14, 2) NOT NULL,
    proposed_perimeter_m        numeric(12, 2) NOT NULL,
    measurement_srid            integer NOT NULL,
    validation_report           jsonb NOT NULL,
    reason                      text NOT NULL,
    status                      text NOT NULL DEFAULT 'REQUESTED',
    requested_by_subject        text NOT NULL,
    requested_at                timestamptz NOT NULL DEFAULT clock_timestamp(),
    review_started_by_subject   text,
    review_started_at           timestamptz,
    decided_by_subject          text,
    decided_at                  timestamptz,
    decision_reason             text,
    withdrawn_by_subject        text,
    withdrawn_at                timestamptz,
    withdraw_reason             text,
    version                     integer NOT NULL DEFAULT 1,
    idempotency_key             text NOT NULL,
    request_sha256              char(64) NOT NULL,
    CONSTRAINT boundary_correction_proposals_ref_key UNIQUE (proposal_ref),
    CONSTRAINT boundary_correction_proposals_ref_format CHECK (proposal_ref ~ '^BCP-[0-9]{4}-[0-9]{6}$'),
    -- No approved or applied state exists (ADR-0022 C-2): applying a correction needs
    -- PR2-M4 maker-checker and PR2-M10 BOUNDARY_VERSIONED.
    CONSTRAINT boundary_correction_proposals_status CHECK (
        status IN ('REQUESTED', 'UNDER_REVIEW', 'REJECTED', 'WITHDRAWN')),
    CONSTRAINT boundary_correction_proposals_reason CHECK (length(btrim(reason)) BETWEEN 1 AND 2000),
    CONSTRAINT boundary_correction_proposals_review_shape CHECK (
        (review_started_at IS NULL) = (review_started_by_subject IS NULL)
        AND (status <> 'UNDER_REVIEW' OR review_started_at IS NOT NULL)),
    CONSTRAINT boundary_correction_proposals_rejected_shape CHECK (
        (status = 'REJECTED') = (decided_at IS NOT NULL)
        AND (decided_at IS NULL) = (decided_by_subject IS NULL)
        AND (decided_at IS NULL) = (decision_reason IS NULL)),
    CONSTRAINT boundary_correction_proposals_withdrawn_shape CHECK (
        (status = 'WITHDRAWN') = (withdrawn_at IS NOT NULL)
        AND (withdrawn_at IS NULL) = (withdrawn_by_subject IS NULL)
        AND (withdrawn_at IS NULL) = (withdraw_reason IS NULL)),
    CONSTRAINT boundary_correction_proposals_text_lengths CHECK (
        (decision_reason IS NULL OR length(btrim(decision_reason)) BETWEEN 1 AND 2000)
        AND (withdraw_reason IS NULL OR length(btrim(withdraw_reason)) BETWEEN 1 AND 2000)),
    CONSTRAINT boundary_correction_proposals_geometry_valid CHECK (
        ST_IsValid(proposed_geometry) AND NOT ST_IsEmpty(proposed_geometry)),
    CONSTRAINT boundary_correction_proposals_version_positive CHECK (version >= 1),
    CONSTRAINT boundary_correction_proposals_key_unique UNIQUE (requested_by_subject, idempotency_key),
    CONSTRAINT boundary_correction_proposals_key_not_blank CHECK (
        length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT boundary_correction_proposals_sha256_shape CHECK (
        request_sha256 ~ '^[0-9a-f]{64}$' AND current_geometry_sha256 ~ '^[0-9a-f]{64}$'
        AND proposed_geometry_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE UNIQUE INDEX boundary_correction_proposals_one_open_per_parcel
    ON boundary_correction_proposals (parcel_id) WHERE status IN ('REQUESTED', 'UNDER_REVIEW');
CREATE INDEX boundary_correction_proposals_status_idx
    ON boundary_correction_proposals (status, requested_at DESC);
COMMENT ON TABLE boundary_correction_proposals IS
    'PR2-M3 PROPOSED boundary corrections. Proposed - not applied; the registered boundary is '
    'unchanged. Never written to parcels.geometry or parcel_geometry_versions (ADR-0022 C-2).';

CREATE TABLE boundary_correction_events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    proposal_id     uuid NOT NULL REFERENCES boundary_correction_proposals (id) ON DELETE RESTRICT,
    event_type      text NOT NULL,
    actor_subject   text NOT NULL,
    note            text,
    recorded_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT boundary_correction_events_type CHECK (
        event_type IN ('REQUESTED', 'REVIEW_STARTED', 'REVIEW_NOTE', 'REJECTED', 'WITHDRAWN')),
    CONSTRAINT boundary_correction_events_note CHECK (
        (event_type <> 'REVIEW_NOTE' OR (note IS NOT NULL AND length(btrim(note)) > 0))
        AND (note IS NULL OR length(note) <= 2000))
);
CREATE INDEX boundary_correction_events_proposal_idx
    ON boundary_correction_events (proposal_id, recorded_at);
CREATE TRIGGER boundary_correction_events_append_only
    BEFORE UPDATE OR DELETE ON boundary_correction_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE OR REPLACE FUNCTION sl_boundary_correction_proposals_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    c record;
    r record;
    p record;
    v record;
    surveyor text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'boundary-correction proposals are never deleted'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'INSERT' THEN
        SELECT id, status, parcel_id, accepted_survey_review_id INTO c
          FROM resurvey_cases WHERE id = NEW.resurvey_case_id FOR UPDATE;
        IF c.id IS NULL OR c.parcel_id IS DISTINCT FROM NEW.parcel_id THEN
            RAISE EXCEPTION 'the resurvey case does not belong to this parcel'
                USING ERRCODE = 'check_violation', CONSTRAINT = 'boundary_correction_source';
        END IF;
        IF c.status <> 'SURVEY_ACCEPTED'
           OR c.accepted_survey_review_id IS DISTINCT FROM NEW.source_survey_review_id THEN
            RAISE EXCEPTION 'a proposal needs the accepted resurvey of a SURVEY_ACCEPTED case'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        SELECT id, survey_id, survey_capture_version, accepted_geometry INTO r
          FROM survey_reviews
         WHERE id = NEW.source_survey_review_id AND decision = 'ACCEPTED'
           AND resurvey_case_id = NEW.resurvey_case_id;
        IF r.id IS NULL OR r.survey_id IS DISTINCT FROM NEW.source_survey_id
           OR r.accepted_geometry IS NULL THEN
            RAISE EXCEPTION 'the source is not the accepted resurvey of this case'
                USING ERRCODE = 'check_violation', CONSTRAINT = 'boundary_correction_source';
        END IF;
        IF NOT EXISTS (SELECT 1 FROM survey_qa_reviews q
                        WHERE q.id = NEW.source_qa_review_id AND q.survey_id = r.survey_id
                          AND q.decision = 'APPROVED'
                          AND q.survey_capture_version = r.survey_capture_version) THEN
            RAISE EXCEPTION 'the source survey has no approved QA review of the accepted capture'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        SELECT id, status, measurement_srid INTO p FROM parcels WHERE id = NEW.parcel_id;
        IF p.status <> 'REGISTERED' THEN
            RAISE EXCEPTION 'a boundary proposal needs a REGISTERED parcel'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        SELECT id, encode(sha256(ST_AsEWKB(geometry, 'NDR')), 'hex') AS sha INTO v
          FROM parcel_geometry_versions WHERE parcel_id = NEW.parcel_id
         ORDER BY version_no DESC LIMIT 1;
        IF v.id IS NULL THEN
            RAISE EXCEPTION 'the parcel has no recorded geometry version'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.source_capture_version := r.survey_capture_version;
        NEW.current_geometry_version_id := v.id;
        NEW.current_geometry_sha256 := v.sha;
        NEW.proposed_geometry := ST_Multi(r.accepted_geometry);
        NEW.proposed_geometry_sha256 :=
            encode(sha256(ST_AsEWKB(ST_Multi(r.accepted_geometry), 'NDR')), 'hex');
        NEW.measurement_srid := p.measurement_srid;
        NEW.proposed_area_sqm := round(ST_Area(ST_Transform(r.accepted_geometry, p.measurement_srid))::numeric, 2);
        NEW.proposed_perimeter_m :=
            round(ST_Perimeter(ST_Transform(r.accepted_geometry, p.measurement_srid))::numeric, 2);
        NEW.status := 'REQUESTED';
        NEW.version := 1;
        NEW.requested_at := clock_timestamp();
        NEW.review_started_by_subject := NULL;
        NEW.review_started_at := NULL;
        NEW.decided_by_subject := NULL;
        NEW.decided_at := NULL;
        NEW.decision_reason := NULL;
        NEW.withdrawn_by_subject := NULL;
        NEW.withdrawn_at := NULL;
        NEW.withdraw_reason := NULL;
        RETURN NEW;
    END IF;
    IF (to_jsonb(NEW) - ARRAY['status', 'version', 'review_started_by_subject',
                              'review_started_at', 'decided_by_subject', 'decided_at',
                              'decision_reason', 'withdrawn_by_subject', 'withdrawn_at',
                              'withdraw_reason'])
       IS DISTINCT FROM
       (to_jsonb(OLD) - ARRAY['status', 'version', 'review_started_by_subject',
                              'review_started_at', 'decided_by_subject', 'decided_at',
                              'decision_reason', 'withdrawn_by_subject', 'withdrawn_at',
                              'withdraw_reason']) THEN
        RAISE EXCEPTION 'a boundary proposal''s geometry and sources are immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('REJECTED', 'WITHDRAWN') THEN
        RAISE EXCEPTION 'boundary proposal % is %', OLD.proposal_ref, OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.version <> OLD.version + 1 THEN
        RAISE EXCEPTION 'boundary proposal version must increment by one'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT assigned_surveyor_subject INTO surveyor FROM surveys WHERE id = OLD.source_survey_id;
    IF OLD.status = 'REQUESTED' AND NEW.status = 'UNDER_REVIEW' THEN
        IF NEW.review_started_by_subject IN (OLD.requested_by_subject, surveyor) THEN
            RAISE EXCEPTION 'the requester or the resurvey surveyor cannot review the proposal'
                USING ERRCODE = 'insufficient_privilege';
        END IF;
        NEW.review_started_at := clock_timestamp();
    ELSIF OLD.status = 'UNDER_REVIEW' AND NEW.status = 'REJECTED' THEN
        IF NEW.decided_by_subject IN (OLD.requested_by_subject, surveyor) THEN
            RAISE EXCEPTION 'the requester or the resurvey surveyor cannot decide the proposal'
                USING ERRCODE = 'insufficient_privilege';
        END IF;
        IF (NEW.review_started_by_subject, NEW.review_started_at)
           IS DISTINCT FROM (OLD.review_started_by_subject, OLD.review_started_at) THEN
            RAISE EXCEPTION 'review start facts are immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.decided_at := clock_timestamp();
    ELSIF OLD.status IN ('REQUESTED', 'UNDER_REVIEW') AND NEW.status = 'WITHDRAWN' THEN
        IF (NEW.review_started_by_subject, NEW.review_started_at)
           IS DISTINCT FROM (OLD.review_started_by_subject, OLD.review_started_at) THEN
            RAISE EXCEPTION 'review start facts are immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.withdrawn_at := clock_timestamp();
    ELSE
        RAISE EXCEPTION 'invalid boundary proposal transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER boundary_correction_proposals_05_guard
    BEFORE INSERT OR UPDATE OR DELETE ON boundary_correction_proposals
    FOR EACH ROW EXECUTE FUNCTION sl_boundary_correction_proposals_guard();

CREATE OR REPLACE FUNCTION sl_boundary_correction_proposals_record_event() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO boundary_correction_events (proposal_id, event_type, actor_subject, note)
        VALUES (NEW.id, 'REQUESTED', NEW.requested_by_subject, NEW.reason);
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO boundary_correction_events (proposal_id, event_type, actor_subject, note)
        VALUES (
            NEW.id,
            CASE NEW.status WHEN 'UNDER_REVIEW' THEN 'REVIEW_STARTED' ELSE NEW.status END,
            CASE NEW.status
                WHEN 'UNDER_REVIEW' THEN NEW.review_started_by_subject
                WHEN 'REJECTED' THEN NEW.decided_by_subject
                ELSE NEW.withdrawn_by_subject END,
            CASE NEW.status
                WHEN 'REJECTED' THEN NEW.decision_reason
                WHEN 'WITHDRAWN' THEN NEW.withdraw_reason END);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER boundary_correction_proposals_90_record_event
    AFTER INSERT OR UPDATE ON boundary_correction_proposals
    FOR EACH ROW EXECUTE FUNCTION sl_boundary_correction_proposals_record_event();

CREATE OR REPLACE FUNCTION sl_boundary_correction_notes_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.event_type = 'REVIEW_NOTE' AND NOT EXISTS (
        SELECT 1 FROM boundary_correction_proposals b
         WHERE b.id = NEW.proposal_id AND b.status IN ('REQUESTED', 'UNDER_REVIEW')) THEN
        RAISE EXCEPTION 'notes can be added only to an open boundary proposal'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.recorded_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER boundary_correction_events_guard BEFORE INSERT ON boundary_correction_events
    FOR EACH ROW EXECUTE FUNCTION sl_boundary_correction_notes_guard();

-- The case guard references boundary_correction_proposals; both now exist.
CREATE TRIGGER resurvey_cases_05_guard BEFORE INSERT OR UPDATE OR DELETE ON resurvey_cases
    FOR EACH ROW EXECUTE FUNCTION sl_resurvey_cases_guard();
CREATE TRIGGER resurvey_cases_90_record_event AFTER INSERT OR UPDATE ON resurvey_cases
    FOR EACH ROW EXECUTE FUNCTION sl_resurvey_cases_record_event();

-- ===========================================================================
-- 4. Field evidence (append-only metadata; files in the private field-survey evidence
--    bucket SURVEY_PHOTOS, key prefix field_evidence/).
-- ===========================================================================
CREATE TABLE field_evidence_records (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id               uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    survey_capture_version  integer,
    resurvey_case_id        uuid REFERENCES resurvey_cases (id) ON DELETE RESTRICT,
    boundary_correction_id  uuid REFERENCES boundary_correction_proposals (id) ON DELETE RESTRICT,
    kind                    text NOT NULL,
    description             text NOT NULL,
    -- A role, never a name (e.g. "neighbour, north boundary"). Synthetic data only.
    party_role              text,
    acknowledgement         text,
    location                geometry(Point, 4326),
    object_key              text,
    storage_bucket          text,
    content_type            text,
    size_bytes              bigint,
    sha256                  char(64),
    storage_etag            text,
    status                  text NOT NULL DEFAULT 'ACTIVE',
    superseded_by_subject   text,
    superseded_at           timestamptz,
    supersede_reason        text,
    recorded_by_subject     text NOT NULL,
    recorded_at             timestamptz NOT NULL DEFAULT clock_timestamp(),
    idempotency_key         text NOT NULL,
    request_sha256          char(64) NOT NULL,
    CONSTRAINT field_evidence_records_one_parent CHECK (
        num_nonnulls(survey_id, resurvey_case_id, boundary_correction_id) = 1),
    CONSTRAINT field_evidence_records_capture_version CHECK (
        (survey_id IS NULL) = (survey_capture_version IS NULL)
        AND (survey_capture_version IS NULL OR survey_capture_version >= 1)),
    CONSTRAINT field_evidence_records_kind CHECK (
        kind IN ('BOUNDARY_MARKER', 'WITNESS_STATEMENT', 'NEIGHBOUR_ACKNOWLEDGEMENT',
                 'SITE_PHOTO', 'SURVEY_DOCUMENT', 'OTHER')),
    CONSTRAINT field_evidence_records_description CHECK (
        length(btrim(description)) BETWEEN 1 AND 2000),
    CONSTRAINT field_evidence_records_party_role CHECK (
        party_role IS NULL OR length(btrim(party_role)) BETWEEN 1 AND 120),
    CONSTRAINT field_evidence_records_acknowledgement CHECK (
        acknowledgement IS NULL OR acknowledgement IN ('ACKNOWLEDGED', 'OBJECTED', 'NOT_AVAILABLE')),
    CONSTRAINT field_evidence_records_location_valid CHECK (
        location IS NULL OR (ST_IsValid(location) AND NOT ST_IsEmpty(location))),
    CONSTRAINT field_evidence_records_file_shape CHECK (
        (object_key IS NULL) = (storage_bucket IS NULL)
        AND (object_key IS NULL) = (content_type IS NULL)
        AND (object_key IS NULL) = (size_bytes IS NULL)
        AND (object_key IS NULL) = (sha256 IS NULL)
        AND (object_key IS NULL) = (storage_etag IS NULL)),
    CONSTRAINT field_evidence_records_file_values CHECK (
        object_key IS NULL OR (storage_bucket = 'SURVEY_PHOTOS'
            AND content_type IN ('application/pdf', 'image/jpeg', 'image/png')
            AND size_bytes > 0 AND sha256 ~ '^[0-9a-f]{64}$')),
    CONSTRAINT field_evidence_records_object_key UNIQUE (object_key),
    CONSTRAINT field_evidence_records_status CHECK (status IN ('ACTIVE', 'SUPERSEDED')),
    CONSTRAINT field_evidence_records_superseded_shape CHECK (
        (status = 'SUPERSEDED') = (superseded_at IS NOT NULL)
        AND (superseded_at IS NULL) = (superseded_by_subject IS NULL)
        AND (superseded_at IS NULL) = (supersede_reason IS NULL)),
    CONSTRAINT field_evidence_records_reason_length CHECK (
        supersede_reason IS NULL OR length(btrim(supersede_reason)) BETWEEN 1 AND 2000),
    CONSTRAINT field_evidence_records_key_unique UNIQUE (recorded_by_subject, idempotency_key),
    CONSTRAINT field_evidence_records_key_not_blank CHECK (
        length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT field_evidence_records_sha256_shape CHECK (request_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE INDEX field_evidence_records_survey_idx ON field_evidence_records (survey_id)
    WHERE survey_id IS NOT NULL;
CREATE INDEX field_evidence_records_case_idx ON field_evidence_records (resurvey_case_id)
    WHERE resurvey_case_id IS NOT NULL;
CREATE INDEX field_evidence_records_proposal_idx ON field_evidence_records (boundary_correction_id)
    WHERE boundary_correction_id IS NOT NULL;
COMMENT ON TABLE field_evidence_records IS
    'PR2-M3 field evidence metadata (append-only except ACTIVE -> SUPERSEDED). File contents '
    'live in private object storage; only metadata and a SHA-256 are stored here, never on-chain.';

CREATE OR REPLACE FUNCTION sl_field_evidence_records_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    parent_status text;
    parent_version integer;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'field evidence metadata is retained'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.survey_id IS NOT NULL THEN
        SELECT status, capture_version INTO parent_status, parent_version
          FROM surveys WHERE id = NEW.survey_id;
        IF parent_status NOT IN ('ASSIGNED', 'IN_PROGRESS') THEN
            RAISE EXCEPTION 'evidence of a submitted, reviewed or superseded survey is immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF TG_OP = 'INSERT' AND NEW.survey_capture_version <> parent_version THEN
            RAISE EXCEPTION 'survey evidence must name the current capture version'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    ELSIF NEW.resurvey_case_id IS NOT NULL THEN
        SELECT status INTO parent_status FROM resurvey_cases WHERE id = NEW.resurvey_case_id;
        IF parent_status = 'CLOSED' THEN
            RAISE EXCEPTION 'evidence of a closed resurvey case is immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    ELSE
        SELECT status INTO parent_status FROM boundary_correction_proposals
         WHERE id = NEW.boundary_correction_id;
        IF parent_status NOT IN ('REQUESTED', 'UNDER_REVIEW') THEN
            RAISE EXCEPTION 'evidence of a closed boundary proposal is immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
    END IF;
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'ACTIVE' THEN
            RAISE EXCEPTION 'field evidence starts ACTIVE'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.recorded_at := clock_timestamp();
        RETURN NEW;
    END IF;
    IF NOT (OLD.status = 'ACTIVE' AND NEW.status = 'SUPERSEDED')
       OR (to_jsonb(NEW) - ARRAY['status', 'superseded_by_subject', 'superseded_at',
                                 'supersede_reason'])
          IS DISTINCT FROM
          (to_jsonb(OLD) - ARRAY['status', 'superseded_by_subject', 'superseded_at',
                                 'supersede_reason']) THEN
        RAISE EXCEPTION 'field evidence can only be superseded, never edited'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.superseded_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER field_evidence_records_guard
    BEFORE INSERT OR UPDATE OR DELETE ON field_evidence_records
    FOR EACH ROW EXECUTE FUNCTION sl_field_evidence_records_guard();

-- ===========================================================================
-- 5. Parcel status history (ADR-0022 C-5): append-only, written by the database.
-- ===========================================================================
CREATE TABLE parcel_status_history (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    parcel_id       uuid NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    from_status     text,
    to_status       text NOT NULL,
    -- When the status took effect, if known. NULL for a back-filled status whose time
    -- was never recorded (it is not invented).
    effective_at    timestamptz,
    recorded_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor_subject   text NOT NULL,
    origin          text NOT NULL,
    note            text,
    CONSTRAINT parcel_status_history_statuses CHECK (
        to_status IN ('PROVISIONAL', 'REGISTERED', 'SUPERSEDED', 'RETIRED')
        AND (from_status IS NULL OR from_status IN ('PROVISIONAL', 'REGISTERED', 'SUPERSEDED',
                                                    'RETIRED'))),
    CONSTRAINT parcel_status_history_origin CHECK (origin IN ('BACKFILL_0016', 'PARCEL_TRIGGER')),
    CONSTRAINT parcel_status_history_backfill_shape CHECK (
        origin <> 'BACKFILL_0016' OR from_status IS NULL),
    CONSTRAINT parcel_status_history_note_length CHECK (note IS NULL OR length(note) <= 500)
);
CREATE INDEX parcel_status_history_parcel_idx ON parcel_status_history (parcel_id, recorded_at);
CREATE TRIGGER parcel_status_history_append_only
    BEFORE UPDATE OR DELETE ON parcel_status_history
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
COMMENT ON TABLE parcel_status_history IS
    'PR2-M3 append-only parcel status history. A row records a transition the parcel guard '
    'already permitted; it never authorises a status, geometry or anchor change.';

INSERT INTO parcel_status_history
    (parcel_id, from_status, to_status, effective_at, actor_subject, origin, note)
SELECT p.id, NULL, p.status,
       CASE p.status WHEN 'REGISTERED' THEN p.registered_at
                     WHEN 'PROVISIONAL' THEN p.created_at END,
       COALESCE(p.registered_by_subject, p.created_by_subject),
       'BACKFILL_0016',
       'Status when migration 0016 ran; earlier transitions were not recorded.'
  FROM parcels p
 ORDER BY p.created_at, p.id;

CREATE OR REPLACE FUNCTION sl_parcels_record_status() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.status IS NOT DISTINCT FROM OLD.status THEN
        RETURN NULL;
    END IF;
    INSERT INTO parcel_status_history
        (parcel_id, from_status, to_status, effective_at, actor_subject, origin)
    VALUES (
        NEW.id,
        CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END,
        NEW.status,
        clock_timestamp(),
        CASE
            WHEN TG_OP = 'INSERT' THEN COALESCE(NEW.registered_by_subject, NEW.created_by_subject)
            WHEN NEW.status = 'REGISTERED' AND NEW.registered_by_subject IS NOT NULL
                THEN NEW.registered_by_subject
            ELSE COALESCE(NULLIF(current_setting('sl_dlrbvp.actor_subject', true), ''), 'database')
        END,
        'PARCEL_TRIGGER');
    RETURN NULL;
END $$;
CREATE TRIGGER parcels_80_record_status AFTER INSERT OR UPDATE OF status ON parcels
    FOR EACH ROW EXECUTE FUNCTION sl_parcels_record_status();

-- AC2-41 hardening: geometry versions are written only by the parcel trigger.
CREATE OR REPLACE FUNCTION sl_parcel_geometry_versions_writer() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'parcel geometry versions are written only by the parcel trigger'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER parcel_geometry_versions_writer BEFORE INSERT ON parcel_geometry_versions
    FOR EACH ROW EXECUTE FUNCTION sl_parcel_geometry_versions_writer();

-- ===========================================================================
-- 6. Registration: legacy QA approval is a QA basis; a resurvey never registers.
-- ===========================================================================
CREATE OR REPLACE FUNCTION sl_registration_decisions_qa_basis() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.decision = 'APPROVED' AND EXISTS (
        SELECT 1 FROM resurvey_case_surveys l WHERE l.survey_id = NEW.survey_id) THEN
        RAISE EXCEPTION 'a resurvey case survey is never a registration basis'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.decision = 'APPROVED' AND NOT EXISTS (
        SELECT 1 FROM surveys s
         WHERE s.id = NEW.survey_id
           AND (EXISTS (SELECT 1 FROM survey_qa_reviews q
                         WHERE q.survey_id = s.id AND q.decision = 'APPROVED'
                           AND q.survey_capture_version = s.capture_version)
                OR EXISTS (SELECT 1 FROM survey_legacy_qa_reviews g
                            WHERE g.survey_id = s.id AND g.decision = 'APPROVED'
                              AND g.survey_capture_version = s.capture_version)
                OR EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l
                            WHERE l.survey_id = s.id))
    ) THEN
        RAISE EXCEPTION 'registration requires a QA-approved or PR1_PRE_QA survey'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END $$;

-- ===========================================================================
-- 7. Audit resource types.
-- ===========================================================================
ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN',
                      'CERTIFICATE', 'OWNERSHIP_TRANSFER', 'USER_ACCOUNT', 'USER_MEMBERSHIP',
                      'MEMBERSHIP_SCOPE', 'PERMISSION_GRANT', 'ORGANIZATION', 'AUDIT_LOG',
                      'REPORT', 'LANDHOLDING_GROUP', 'GROUP_MEMBER', 'GROUP_REPRESENTATIVE',
                      'GROUP_CONSENT', 'LAND_RIGHT', 'RESTRICTION', 'PARCEL_CLASSIFICATION',
                      'SURVEY_QA', 'RESURVEY_CASE', 'BOUNDARY_CORRECTION', 'FIELD_EVIDENCE')
);

DO $$
DECLARE
    backfilled integer;
BEGIN
    SELECT count(*) INTO backfilled FROM parcel_status_history;
    RAISE NOTICE 'PR2-M3 0016: % parcel status rows back-filled; no existing row changed',
        backfilled;
END $$;
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "PR2-M3 intentionally refuses downgrade: resurvey cases, legacy QA reviews, field "
        "evidence, parcel status history and boundary proposals are evidence and must be "
        "retained."
    )
