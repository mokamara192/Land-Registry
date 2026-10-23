"""Surveyor capture, evidence and submit-for-review workflow (PR1-M5)."""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0006_m5_surveyor_workflow"
down_revision: str | None = "0005_m4_legacy_reference_guard"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = r"""
ALTER TABLE surveys ADD COLUMN assignment_instructions text;
ALTER TABLE surveys ADD COLUMN capture_version integer NOT NULL DEFAULT 1;
ALTER TABLE surveys ADD COLUMN submission_idempotency_key text;
ALTER TABLE surveys ADD CONSTRAINT surveys_assignment_instructions_length
    CHECK (assignment_instructions IS NULL OR length(assignment_instructions) <= 2000);
ALTER TABLE surveys ADD CONSTRAINT surveys_capture_version_positive CHECK (capture_version >= 1);
ALTER TABLE surveys DROP CONSTRAINT surveys_status;
ALTER TABLE surveys ADD CONSTRAINT surveys_status CHECK (
    status IN (
        'ASSIGNED', 'IN_PROGRESS', 'COMPLETED', 'SUBMITTED', 'SUBMITTED_FOR_REVIEW',
        'ACCEPTED', 'REJECTED', 'SUPERSEDED'
    )
);
ALTER TABLE surveys DROP CONSTRAINT surveys_submitted_status_has_timestamp;
ALTER TABLE surveys ADD CONSTRAINT surveys_submitted_review_timestamp CHECK (
    status <> 'SUBMITTED_FOR_REVIEW' OR (submitted_at IS NOT NULL AND completed_at IS NOT NULL)
);
CREATE UNIQUE INDEX surveys_submission_idempotency_key ON surveys (id, submission_idempotency_key)
    WHERE submission_idempotency_key IS NOT NULL;

ALTER TABLE survey_points ADD COLUMN client_point_uuid uuid;
CREATE UNIQUE INDEX survey_points_client_uuid_key ON survey_points (survey_id, client_point_uuid)
    WHERE client_point_uuid IS NOT NULL;

CREATE TABLE survey_idempotency_records (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    operation text NOT NULL,
    idempotency_key text NOT NULL,
    request_sha256 char(64) NOT NULL,
    result_capture_version integer NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT survey_idempotency_operation CHECK (operation IN ('POINT_SYNC', 'SUBMIT')),
    CONSTRAINT survey_idempotency_key_not_blank CHECK (length(btrim(idempotency_key)) BETWEEN 1 AND 200),
    CONSTRAINT survey_idempotency_sha256_shape CHECK (request_sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT survey_idempotency_result_version_positive CHECK (result_capture_version >= 1),
    CONSTRAINT survey_idempotency_unique UNIQUE (survey_id, operation, idempotency_key)
);
CREATE INDEX survey_idempotency_survey_idx ON survey_idempotency_records (survey_id, created_at DESC);
CREATE TRIGGER survey_idempotency_append_only BEFORE UPDATE OR DELETE ON survey_idempotency_records
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE TABLE survey_photos (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    survey_id uuid NOT NULL REFERENCES surveys (id) ON DELETE RESTRICT,
    object_key text NOT NULL UNIQUE,
    storage_bucket text NOT NULL DEFAULT 'SURVEY_PHOTOS',
    content_type text NOT NULL,
    size_bytes integer NOT NULL,
    sha256 char(64) NOT NULL,
    storage_etag text NOT NULL,
    status text NOT NULL DEFAULT 'ACTIVE',
    uploaded_by_subject text NOT NULL,
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    remove_requested_at timestamptz,
    removed_at timestamptz,
    removed_by_subject text,
    CONSTRAINT survey_photos_bucket CHECK (storage_bucket = 'SURVEY_PHOTOS'),
    CONSTRAINT survey_photos_content_type CHECK (content_type IN ('image/jpeg', 'image/png')),
    CONSTRAINT survey_photos_size_positive CHECK (size_bytes > 0),
    CONSTRAINT survey_photos_sha256_shape CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT survey_photos_status CHECK (status IN ('ACTIVE', 'REMOVE_PENDING', 'REMOVED')),
    CONSTRAINT survey_photos_removed_fields CHECK (
        (
            status = 'ACTIVE' AND remove_requested_at IS NULL
            AND removed_at IS NULL AND removed_by_subject IS NULL
        )
        OR (
            status = 'REMOVE_PENDING' AND remove_requested_at IS NOT NULL AND removed_at IS NULL
        )
        OR (
            status = 'REMOVED' AND remove_requested_at IS NOT NULL
            AND removed_at IS NOT NULL AND removed_by_subject IS NOT NULL
        )
    )
);
CREATE INDEX survey_photos_active_idx ON survey_photos (survey_id, uploaded_at DESC)
    WHERE status = 'ACTIVE';

CREATE OR REPLACE FUNCTION sl_surveys_m5_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = 'SUBMITTED_FOR_REVIEW' THEN
        RAISE EXCEPTION 'submitted survey is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.assigned_surveyor_subject IS DISTINCT FROM OLD.assigned_surveyor_subject
       OR NEW.assigned_by_subject IS DISTINCT FROM OLD.assigned_by_subject
       OR NEW.survey_purpose IS DISTINCT FROM OLD.survey_purpose
       OR NEW.parcel_id IS DISTINCT FROM OLD.parcel_id
       OR NEW.registration_application_id IS DISTINCT FROM OLD.registration_application_id THEN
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
CREATE TRIGGER surveys_m5_guard BEFORE UPDATE ON surveys
    FOR EACH ROW EXECUTE FUNCTION sl_surveys_m5_guard();

CREATE OR REPLACE FUNCTION sl_survey_photo_guard() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_status text;
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'survey photo metadata is retained'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    SELECT status INTO parent_status FROM surveys WHERE id = COALESCE(NEW.survey_id, OLD.survey_id);
    IF parent_status = 'SUBMITTED_FOR_REVIEW' THEN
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
CREATE TRIGGER survey_photos_guard BEFORE INSERT OR UPDATE OR DELETE ON survey_photos
    FOR EACH ROW EXECUTE FUNCTION sl_survey_photo_guard();
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError("M5 survey evidence and submission history must be retained.")
