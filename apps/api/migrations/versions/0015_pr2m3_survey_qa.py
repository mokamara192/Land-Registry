"""PR2-M3 increment 1: survey QA gate and registered-parcel status protection.

Revision ID: 0015_pr2m3_survey_qa
Revises: 0014_pr2m2_land_rights

ADR-0022 (Accepted, Option A) clarifications implemented here:

* C-4 QA gate. Survey states gain QA_IN_REVIEW, QA_RETURNED and QA_APPROVED. A survey
  reaches ACCEPTED only from QA_APPROVED, and only when an APPROVED QA review exists for
  its current capture_version (survey guard). QA reviews live in the append-only
  ``survey_qa_reviews`` table. Their insert guard refuses a reviewer whose subject equals
  ``surveys.assigned_surveyor_subject`` (SoD-2), so the rule does not depend on the UI.
* C-4 / OI-4 legacy marker (additive). The cut-over instant of this migration is
  recorded in ``survey_qa_gate_cutovers``. ``survey_legacy_qa_classifications`` holds
  one append-only ``PR1_PRE_QA`` row per survey that passes L-1..L-4:
    L-1 an ACCEPTED ``survey_reviews`` row exists for the survey;
    L-2 its ``survey_capture_version`` equals the survey's ``capture_version``;
    L-3 its ``accepted_geometry`` is not null;
    L-4 its ``decided_at`` is earlier than the recorded cut-over.
  No survey row is updated and no ``survey_reviews`` row is touched. ``PR1_PRE_QA``
  never means "passed QA" and is never stored as a QA review.
* Registration (defence in depth). An APPROVED ``registration_decisions`` row needs its
  survey to have an APPROVED QA review for its capture_version or a PR1_PRE_QA marker.
* C-5 / OI-6. ``sl_parcels_guard`` now refuses any stored-status change away from
  REGISTERED, whether the registration anchor is confirmed or still pending. The reshape
  refusal is unchanged and no bypass exists (C-2).

Not in this migration (later PR2-M3 increments): field-evidence tables, parcel status
history, boundary-correction proposals. ``parcel_geometry_versions`` is not changed.

Downgrade is refused, as for 0009-0014: QA history is evidence.

PROTOTYPE: synthetic data. Who may QA or certify a survey, QA tolerances and the legal
effect of a parcel state or survey acceptance: LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0015_pr2m3_survey_qa"
down_revision: str | None = "0014_pr2m2_land_rights"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
-- ---------------------------------------------------------------------------
-- 1. Cut-over of the QA gate (OI-4): the instant this migration ran.
-- ---------------------------------------------------------------------------
CREATE TABLE survey_qa_gate_cutovers (
    revision        text PRIMARY KEY,
    cutover_at      timestamptz NOT NULL,
    recorded_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT survey_qa_gate_cutovers_revision CHECK (revision = '0015_pr2m3_survey_qa')
);
CREATE TRIGGER survey_qa_gate_cutovers_append_only
    BEFORE UPDATE OR DELETE ON survey_qa_gate_cutovers
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
INSERT INTO survey_qa_gate_cutovers (revision, cutover_at)
VALUES ('0015_pr2m3_survey_qa', clock_timestamp());
COMMENT ON TABLE survey_qa_gate_cutovers IS
    'PR2-M3: when the survey QA gate started. Used by the PR1_PRE_QA test L-4.';

-- ---------------------------------------------------------------------------
-- 2. Survey states and the QA review record.
-- ---------------------------------------------------------------------------
ALTER TABLE surveys DROP CONSTRAINT surveys_status;
ALTER TABLE surveys ADD CONSTRAINT surveys_status CHECK (
    status IN (
        'ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'SUBMITTED', 'SUBMITTED_FOR_REVIEW',
        'QA_IN_REVIEW', 'QA_RETURNED', 'QA_APPROVED',
        'ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED', 'SUPERSEDED'
    )
);
ALTER TABLE surveys ADD CONSTRAINT surveys_qa_has_submission CHECK (
    status NOT IN ('QA_IN_REVIEW', 'QA_RETURNED', 'QA_APPROVED') OR submitted_at IS NOT NULL
);

CREATE TABLE survey_qa_reviews (
    id                          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id                   uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    survey_capture_version      integer NOT NULL,
    survey_revision             integer NOT NULL,
    decision                    text NOT NULL,
    certified                   boolean NOT NULL DEFAULT false,
    checks                      jsonb NOT NULL,
    -- SHA-256/EWKB-NDR/SRID4326 of the geometry that was reviewed (set by the guard).
    reviewed_geometry_sha256    char(64) NOT NULL,
    reason                      text,
    reviewer_comment            text,
    successor_survey_id         uuid REFERENCES surveys (id) ON DELETE RESTRICT,
    reviewed_by_subject         text NOT NULL,
    reviewed_at                 timestamptz NOT NULL DEFAULT clock_timestamp(),
    idempotency_key             text NOT NULL,
    request_sha256              char(64) NOT NULL,
    CONSTRAINT survey_qa_reviews_one_per_capture UNIQUE (survey_id, survey_capture_version),
    CONSTRAINT survey_qa_reviews_successor_key UNIQUE (successor_survey_id),
    CONSTRAINT survey_qa_reviews_decision CHECK (decision IN ('APPROVED', 'RETURNED')),
    CONSTRAINT survey_qa_reviews_versions_positive CHECK (
        survey_capture_version >= 1 AND survey_revision >= 1),
    CONSTRAINT survey_qa_reviews_certified_only_approved CHECK (NOT certified OR decision = 'APPROVED'),
    CONSTRAINT survey_qa_reviews_reason_for_return CHECK (
        decision = 'APPROVED' OR (reason IS NOT NULL AND length(btrim(reason)) > 0)),
    CONSTRAINT survey_qa_reviews_successor_for_return CHECK (
        (decision = 'RETURNED') = (successor_survey_id IS NOT NULL)),
    CONSTRAINT survey_qa_reviews_text_lengths CHECK (
        (reason IS NULL OR length(reason) <= 2000)
        AND (reviewer_comment IS NULL OR length(reviewer_comment) <= 2000)),
    CONSTRAINT survey_qa_reviews_subject_not_blank CHECK (length(btrim(reviewed_by_subject)) > 0),
    CONSTRAINT survey_qa_reviews_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT survey_qa_reviews_sha256_shape CHECK (
        request_sha256 ~ '^[0-9a-f]{64}$' AND reviewed_geometry_sha256 ~ '^[0-9a-f]{64}$')
);
CREATE INDEX survey_qa_reviews_survey_idx ON survey_qa_reviews (survey_id, reviewed_at);
CREATE TRIGGER survey_qa_reviews_append_only BEFORE UPDATE OR DELETE ON survey_qa_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
COMMENT ON TABLE survey_qa_reviews IS
    'PR2-M3 technical survey QA (append-only). Not a maker-checker approval. '
    'Authority to QA or certify: LEGAL VALIDATION REQUIRED.';

-- The persistence boundary of SoD-2 and of the QA states.
CREATE OR REPLACE FUNCTION sl_survey_qa_reviews_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    s record;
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
    IF NEW.survey_capture_version <> s.capture_version OR NEW.survey_revision <> s.version THEN
        RAISE EXCEPTION 'QA review must name the current survey capture version'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF s.draft_geometry IS NULL THEN
        RAISE EXCEPTION 'a survey without a boundary cannot be QA reviewed'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF s.status <> 'QA_IN_REVIEW' THEN
        RAISE EXCEPTION 'only a survey in QA review can take a QA decision (status %)', s.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.reviewed_geometry_sha256 := encode(sha256(ST_AsEWKB(s.draft_geometry, 'NDR')), 'hex');
    NEW.reviewed_at := clock_timestamp();
    RETURN NEW;
END $$;
CREATE TRIGGER survey_qa_reviews_guard BEFORE INSERT ON survey_qa_reviews
    FOR EACH ROW EXECUTE FUNCTION sl_survey_qa_reviews_guard();

-- ---------------------------------------------------------------------------
-- 3. PR1_PRE_QA legacy classification (additive, append-only, L-1..L-4 enforced).
-- ---------------------------------------------------------------------------
CREATE TABLE survey_legacy_qa_classifications (
    survey_id           uuid PRIMARY KEY REFERENCES surveys (id) ON DELETE RESTRICT,
    classification      text NOT NULL,
    survey_review_id    uuid NOT NULL REFERENCES survey_reviews (id) ON DELETE RESTRICT,
    cutover_revision    text NOT NULL REFERENCES survey_qa_gate_cutovers (revision)
                            ON DELETE RESTRICT,
    recorded_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT survey_legacy_qa_classifications_value CHECK (classification = 'PR1_PRE_QA'),
    CONSTRAINT survey_legacy_qa_classifications_review_key UNIQUE (survey_review_id)
);
CREATE TRIGGER survey_legacy_qa_classifications_append_only
    BEFORE UPDATE OR DELETE ON survey_legacy_qa_classifications
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();
COMMENT ON TABLE survey_legacy_qa_classifications IS
    'PR2-M3: "Accepted under PR1 (pre-QA)". Never a QA approval.';

CREATE OR REPLACE FUNCTION sl_survey_legacy_qa_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM survey_reviews r
          JOIN surveys s ON s.id = r.survey_id
          JOIN survey_qa_gate_cutovers c ON c.revision = NEW.cutover_revision
         WHERE r.id = NEW.survey_review_id
           AND r.survey_id = NEW.survey_id
           AND s.status = 'ACCEPTED'
           AND r.decision = 'ACCEPTED'                         -- L-1
           AND r.survey_capture_version = s.capture_version    -- L-2
           AND r.accepted_geometry IS NOT NULL                  -- L-3
           AND r.decided_at < c.cutover_at                      -- L-4
    ) THEN
        RAISE EXCEPTION 'survey does not pass the PR1_PRE_QA legacy test (L-1..L-4)'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER survey_legacy_qa_classifications_guard
    BEFORE INSERT ON survey_legacy_qa_classifications
    FOR EACH ROW EXECUTE FUNCTION sl_survey_legacy_qa_guard();

INSERT INTO survey_legacy_qa_classifications (survey_id, classification, survey_review_id,
                                              cutover_revision)
SELECT s.id, 'PR1_PRE_QA', r.id, c.revision
  FROM surveys s
  JOIN survey_reviews r ON r.survey_id = s.id
  CROSS JOIN survey_qa_gate_cutovers c
 WHERE c.revision = '0015_pr2m3_survey_qa'
   AND s.status = 'ACCEPTED'
   AND r.decision = 'ACCEPTED'
   AND r.survey_capture_version = s.capture_version
   AND r.accepted_geometry IS NOT NULL
   AND r.decided_at < c.cutover_at;

-- ---------------------------------------------------------------------------
-- 4. Survey guard: the QA gate.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sl_surveys_m5_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED', 'QA_RETURNED') THEN
        RAISE EXCEPTION 'survey decision % is final', OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('SUBMITTED_FOR_REVIEW', 'QA_IN_REVIEW', 'QA_APPROVED') THEN
        IF (to_jsonb(NEW) - 'status' - 'updated_at' - 'draft_geometry')
                  IS DISTINCT FROM (to_jsonb(OLD) - 'status' - 'updated_at' - 'draft_geometry')
           OR (NEW.draft_geometry IS NULL) <> (OLD.draft_geometry IS NULL)
           OR (NEW.draft_geometry IS NOT NULL
               AND NOT ST_OrderingEquals(NEW.draft_geometry, OLD.draft_geometry)) THEN
            RAISE EXCEPTION 'submitted survey is immutable'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        IF OLD.status = 'SUBMITTED_FOR_REVIEW' AND NEW.status = 'QA_IN_REVIEW' THEN
            NULL;
        ELSIF OLD.status = 'QA_IN_REVIEW' AND NEW.status IN ('QA_APPROVED', 'QA_RETURNED') THEN
            IF NOT EXISTS (
                SELECT 1 FROM survey_qa_reviews q
                 WHERE q.survey_id = NEW.id
                   AND q.survey_capture_version = OLD.capture_version
                   AND q.decision = CASE NEW.status WHEN 'QA_APPROVED' THEN 'APPROVED'
                                                    ELSE 'RETURNED' END
            ) THEN
                RAISE EXCEPTION 'a QA decision requires a matching QA review record'
                    USING ERRCODE = 'object_not_in_prerequisite_state';
            END IF;
        ELSIF NEW.status = 'ACCEPTED' AND OLD.status <> 'QA_APPROVED' THEN
            RAISE EXCEPTION 'a survey can be accepted only after an approved QA review'
                USING ERRCODE = 'object_not_in_prerequisite_state';
        ELSIF OLD.status IN ('SUBMITTED_FOR_REVIEW', 'QA_APPROVED')
              AND NEW.status IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED') THEN
            IF NOT EXISTS (
                SELECT 1 FROM survey_reviews r
                 WHERE r.survey_id = NEW.id AND r.decision = NEW.status
                   AND r.survey_capture_version = OLD.capture_version
            ) THEN
                RAISE EXCEPTION 'a survey decision requires a matching review record'
                    USING ERRCODE = 'object_not_in_prerequisite_state';
            END IF;
            IF NEW.status = 'ACCEPTED' AND NOT EXISTS (
                SELECT 1 FROM survey_qa_reviews q
                 WHERE q.survey_id = NEW.id AND q.decision = 'APPROVED'
                   AND q.survey_capture_version = OLD.capture_version
            ) THEN
                RAISE EXCEPTION 'a survey can be accepted only after an approved QA review'
                    USING ERRCODE = 'object_not_in_prerequisite_state';
            END IF;
        ELSE
            RAISE EXCEPTION 'invalid survey lifecycle transition from % to %', OLD.status, NEW.status
                USING ERRCODE = 'object_not_in_prerequisite_state';
        END IF;
        NEW.updated_at := now();
        RETURN NEW;
    END IF;
    IF NEW.status IN ('ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED',
                      'QA_IN_REVIEW', 'QA_RETURNED', 'QA_APPROVED') THEN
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

-- Evidence of a survey under QA, decided or superseded is immutable.
CREATE OR REPLACE FUNCTION sl_survey_photo_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_status text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'survey photo metadata is retained'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT status INTO parent_status FROM surveys WHERE id = COALESCE(NEW.survey_id, OLD.survey_id);
    IF parent_status IN ('SUBMITTED_FOR_REVIEW', 'QA_IN_REVIEW', 'QA_RETURNED', 'QA_APPROVED',
                         'ACCEPTED', 'REJECTED', 'CORRECTION_REQUESTED', 'SUPERSEDED') THEN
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
-- 5. Registration needs a QA basis (defence in depth for the service check).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sl_registration_decisions_qa_basis() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.decision = 'APPROVED' AND NOT EXISTS (
        SELECT 1 FROM surveys s
         WHERE s.id = NEW.survey_id
           AND (EXISTS (SELECT 1 FROM survey_qa_reviews q
                         WHERE q.survey_id = s.id AND q.decision = 'APPROVED'
                           AND q.survey_capture_version = s.capture_version)
                OR EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l
                            WHERE l.survey_id = s.id))
    ) THEN
        RAISE EXCEPTION 'registration requires a QA-approved or PR1_PRE_QA survey'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER registration_decisions_qa_basis BEFORE INSERT ON registration_decisions
    FOR EACH ROW EXECUTE FUNCTION sl_registration_decisions_qa_basis();

-- ---------------------------------------------------------------------------
-- 6. Parcel guard (ADR-0022 C-5): no status change away from REGISTERED.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION sl_parcels_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id OR NEW.parcel_ref IS DISTINCT FROM OLD.parcel_ref THEN
        RAISE EXCEPTION 'parcel identity is immutable (%)', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status IN ('SUPERSEDED', 'RETIRED') THEN
        RAISE EXCEPTION 'parcel % is % and can no longer change', OLD.parcel_ref, OLD.status
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'REGISTERED' AND (
        NOT ST_OrderingEquals(NEW.geometry, OLD.geometry)
        OR NEW.district_id IS DISTINCT FROM OLD.district_id
        OR NEW.measurement_srid IS DISTINCT FROM OLD.measurement_srid
    ) THEN
        RAISE EXCEPTION 'registered parcel % cannot be re-shaped in place; supersede it', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'REGISTERED' AND NEW.status = 'PROVISIONAL' THEN
        RAISE EXCEPTION 'parcel % cannot return from REGISTERED to PROVISIONAL', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'REGISTERED' AND NEW.status IS DISTINCT FROM OLD.status THEN
        RAISE EXCEPTION 'registered parcel % cannot change status (ADR-0022 C-5)', OLD.parcel_ref
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.created_at := OLD.created_at;
    NEW.created_by_subject := OLD.created_by_subject;
    NEW.data_origin := OLD.data_origin;
    NEW.updated_at := now();
    RETURN NEW;
END
$$;

-- ---------------------------------------------------------------------------
-- 7. Audit resource type for QA decisions.
-- ---------------------------------------------------------------------------
ALTER TABLE audit_events DROP CONSTRAINT audit_events_resource_type;
ALTER TABLE audit_events ADD CONSTRAINT audit_events_resource_type CHECK (
    resource_type IN ('APPLICATION', 'SURVEY', 'PARCEL', 'OWNERSHIP', 'REVIEW_QUEUE',
                      'DOCUMENT', 'SURVEY_PHOTO', 'REGISTRATION_ANCHOR', 'BLOCKCHAIN',
                      'CERTIFICATE', 'OWNERSHIP_TRANSFER', 'USER_ACCOUNT', 'USER_MEMBERSHIP',
                      'MEMBERSHIP_SCOPE', 'PERMISSION_GRANT', 'ORGANIZATION', 'AUDIT_LOG',
                      'REPORT', 'LANDHOLDING_GROUP', 'GROUP_MEMBER', 'GROUP_REPRESENTATIVE',
                      'GROUP_CONSENT', 'LAND_RIGHT', 'RESTRICTION', 'PARCEL_CLASSIFICATION',
                      'SURVEY_QA')
);

-- ---------------------------------------------------------------------------
-- 8. Migration report (also available as `python -m app.ops.survey_qa_report`).
-- ---------------------------------------------------------------------------
DO $$
DECLARE
    passing integer;
    accepted integer;
    pending integer;
BEGIN
    SELECT count(*) INTO passing FROM survey_legacy_qa_classifications;
    SELECT count(*) INTO accepted FROM surveys WHERE status = 'ACCEPTED';
    SELECT count(*) INTO pending FROM surveys WHERE status = 'SUBMITTED_FOR_REVIEW';
    RAISE NOTICE 'PR2-M3 QA gate: % ACCEPTED, % PR1_PRE_QA, % failing L-1..L-4, % awaiting QA',
        accepted, passing, accepted - passing, pending;
END $$;
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "PR2-M3 intentionally refuses downgrade: survey QA reviews, the QA gate cut-over and "
        "the PR1_PRE_QA markers are evidence and must be retained."
    )
