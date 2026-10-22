"""Citizen application, document and status-history foundation (PR1-M4).

Revision ID: 0003_citizen_application_flow
Revises: 0002_adr0002_multipolygon
Create Date: 2026-10-22

Adds an additive citizen application workflow without creating a registered
parcel, ownership interest, certificate or blockchain record. The M3
registration_applications shell remains the record identity; this migration
adds the M4 fields, identity projection, documents, append-only events and a
lightweight submitted notification.

Identity boundary:
- citizen_profiles.keycloak_subject is the immutable external identity key;
- it maps to the synthetic domain person record;
- registration_applications.applicant_subject enforces BOLA directly;
- submitted snapshot columns preserve applicant/contact details even if a
  future profile changes.

Document consistency is orchestrated by the application service: object upload
precedes metadata persistence, and any DB failure triggers compensating object
delete. Deletion is a retryable ACTIVE -> REMOVE_PENDING -> REMOVED lifecycle;
objects are never overwritten.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0003_citizen_application_flow"
down_revision: str | None = "0002_adr0002_multipolygon"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = r"""
CREATE SEQUENCE application_ref_seq AS bigint START 1;
-- M3 already permitted APP-YYYY-NNNNNN references without this sequence.
-- Advance beyond every current-year legacy suffix before M4 allocates a draft.
SELECT setval(
    'application_ref_seq',
    COALESCE(
        (SELECT max((regexp_match(reference_no, '^APP-' || to_char(current_date, 'YYYY') || '-([0-9]{6})$'))[1]::bigint)
           FROM registration_applications),
        1
    ),
    EXISTS(
        SELECT 1 FROM registration_applications
         WHERE reference_no ~ ('^APP-' || to_char(current_date, 'YYYY') || '-[0-9]{6}$')
    )
);

-- Local projection, keyed only by the verified immutable Keycloak `sub`.
-- Username/email/display-name are deliberately not identity keys.
CREATE TABLE citizen_profiles (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    keycloak_subject    text NOT NULL,
    person_id           uuid NOT NULL REFERENCES persons (id) ON DELETE RESTRICT,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT citizen_profiles_subject_key UNIQUE (keycloak_subject),
    CONSTRAINT citizen_profiles_person_key UNIQUE (person_id),
    CONSTRAINT citizen_profiles_subject_not_blank CHECK (length(btrim(keycloak_subject)) > 0)
);
CREATE TRIGGER citizen_profiles_set_updated_at BEFORE UPDATE ON citizen_profiles
    FOR EACH ROW EXECUTE FUNCTION sl_set_updated_at();
CREATE OR REPLACE FUNCTION sl_citizen_profile_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.keycloak_subject IS DISTINCT FROM OLD.keycloak_subject
       OR NEW.person_id IS DISTINCT FROM OLD.person_id THEN
        RAISE EXCEPTION 'citizen identity mapping is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER citizen_profiles_guard BEFORE UPDATE ON citizen_profiles
    FOR EACH ROW EXECUTE FUNCTION sl_citizen_profile_guard();

ALTER TABLE registration_applications
    ALTER COLUMN district_id DROP NOT NULL;

ALTER TABLE registration_applications
    ADD COLUMN applicant_subject text,
    ADD COLUMN version integer NOT NULL DEFAULT 1,
    ADD COLUMN applicant_name text,
    ADD COLUMN contact_email text,
    ADD COLUMN contact_phone text,
    ADD COLUMN property_description text,
    ADD COLUMN approximate_location text,
    ADD COLUMN proposed_land_use text,
    ADD COLUMN proposed_tenure_type text,
    ADD COLUMN acquisition_basis text,
    ADD COLUMN neighbour_descriptions text,
    ADD COLUMN supporting_notes text,
    -- Citizen geometry is rough/provisional. It never creates or updates a parcel.
    ADD COLUMN provisional_geometry geometry(Polygon, 4326),
    ADD COLUMN provisional_geometry_report jsonb,
    ADD COLUMN submitted_at timestamptz,
    ADD COLUMN submission_idempotency_key text,
    ADD COLUMN submitted_applicant_name text,
    ADD COLUMN submitted_contact_email text,
    ADD COLUMN submitted_contact_phone text;

-- Preserve every pre-M4 submitted M3 row. M3 had no snapshot columns, so the
-- migration creates an explicitly synthetic legacy snapshot rather than making
-- the new invariant fail or silently reclassifying an existing submission.
UPDATE registration_applications
   SET submitted_at = COALESCE(submitted_at, updated_at, created_at),
       submission_idempotency_key = COALESCE(submission_idempotency_key, 'legacy-m3-' || id::text),
       submitted_applicant_name = COALESCE(submitted_applicant_name, applicant_name, 'Legacy M3 synthetic applicant'),
       submitted_contact_email = COALESCE(submitted_contact_email, contact_email, 'legacy-m3@example.invalid'),
       submitted_contact_phone = COALESCE(submitted_contact_phone, contact_phone, '+000 000 000')
 WHERE status = 'SUBMITTED';

ALTER TABLE registration_applications
    DROP CONSTRAINT registration_applications_status;
ALTER TABLE registration_applications
    ADD CONSTRAINT registration_applications_status CHECK (
        status IN ('DRAFT', 'READY_FOR_SUBMISSION', 'SUBMITTED')
    ),
    ADD CONSTRAINT registration_applications_version_positive CHECK (version >= 1),
    ADD CONSTRAINT registration_applications_subject_not_blank CHECK (
        applicant_subject IS NULL OR length(btrim(applicant_subject)) > 0
    ),
    ADD CONSTRAINT registration_applications_contact_email_shape CHECK (
        contact_email IS NULL OR contact_email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'
    ),
    ADD CONSTRAINT registration_applications_contact_phone_shape CHECK (
        contact_phone IS NULL OR contact_phone ~ '^[0-9+() .-]{5,40}$'
    ),
    ADD CONSTRAINT registration_applications_property_description_length CHECK (
        property_description IS NULL OR length(property_description) <= 4000
    ),
    ADD CONSTRAINT registration_applications_location_length CHECK (
        approximate_location IS NULL OR length(approximate_location) <= 1000
    ),
    ADD CONSTRAINT registration_applications_land_use CHECK (
        proposed_land_use IS NULL OR proposed_land_use IN
        ('RESIDENTIAL', 'COMMERCIAL', 'AGRICULTURAL', 'MIXED', 'INSTITUTIONAL', 'OTHER')
    ),
    -- Prototype vocabulary only. LEGAL VALIDATION REQUIRED.
    ADD CONSTRAINT registration_applications_tenure CHECK (
        proposed_tenure_type IS NULL OR proposed_tenure_type IN
        ('FREEHOLD', 'LEASEHOLD', 'CUSTOMARY', 'STATE', 'UNDETERMINED')
    ),
    ADD CONSTRAINT registration_applications_submitted_fields CHECK (
        status <> 'SUBMITTED' OR (
            submitted_at IS NOT NULL AND submission_idempotency_key IS NOT NULL
            AND submitted_applicant_name IS NOT NULL AND submitted_contact_email IS NOT NULL
            AND submitted_contact_phone IS NOT NULL
        )
    );
CREATE INDEX registration_applications_subject_status_idx
    ON registration_applications (applicant_subject, status, created_at DESC)
    WHERE applicant_subject IS NOT NULL;
CREATE UNIQUE INDEX registration_applications_submission_key
    ON registration_applications (id, submission_idempotency_key)
    WHERE submission_idempotency_key IS NOT NULL;
CREATE INDEX registration_applications_provisional_geometry_gix
    ON registration_applications USING gist (provisional_geometry);

-- Application data becomes immutable when submitted. Version/updated_at may be
-- modified only while draft/ready, by the service's optimistic-concurrency update.
CREATE OR REPLACE FUNCTION sl_application_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.id IS DISTINCT FROM OLD.id
       OR NEW.reference_no IS DISTINCT FROM OLD.reference_no
       OR NEW.applicant_person_id IS DISTINCT FROM OLD.applicant_person_id
       OR NEW.applicant_subject IS DISTINCT FROM OLD.applicant_subject THEN
        RAISE EXCEPTION 'application identity and owner are immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'SUBMITTED' THEN
        RAISE EXCEPTION 'submitted application is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'READY_FOR_SUBMISSION' AND NEW.status = 'DRAFT' THEN
        -- Allow a later draft edit to invalidate completeness, but not a
        -- submitted application to return to draft.
        NULL;
    END IF;
    IF OLD.status = 'DRAFT' AND NEW.status = 'SUBMITTED' THEN
        RAISE EXCEPTION 'application must be ready before submission'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    NEW.version := OLD.version + 1;
    NEW.updated_at := now();
    RETURN NEW;
END
$$;
CREATE TRIGGER registration_applications_guard BEFORE UPDATE ON registration_applications
    FOR EACH ROW EXECUTE FUNCTION sl_application_guard();
CREATE TRIGGER registration_applications_no_delete BEFORE DELETE ON registration_applications
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

CREATE TABLE application_documents (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id      uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    document_type       text NOT NULL,
    version_no          integer NOT NULL,
    original_filename   text NOT NULL,
    object_key          text NOT NULL,
    storage_bucket      text NOT NULL DEFAULT 'DOCUMENTS',
    content_type        text NOT NULL,
    size_bytes          integer NOT NULL,
    sha256              char(64) NOT NULL,
    storage_etag        text NOT NULL,
    status              text NOT NULL DEFAULT 'ACTIVE',
    uploaded_by_subject text NOT NULL,
    uploaded_at         timestamptz NOT NULL DEFAULT now(),
    remove_requested_at timestamptz,
    removed_at          timestamptz,
    removed_by_subject  text,
    CONSTRAINT application_documents_type CHECK (
        document_type IN ('PROOF_OF_CLAIM', 'DEED_OR_AGREEMENT', 'SURVEY_SUPPORT',
                          'IDENTITY_SUPPORT', 'CONSENT_SUPPORT', 'MISCELLANEOUS')
    ),
    CONSTRAINT application_documents_version_positive CHECK (version_no >= 1),
    CONSTRAINT application_documents_filename_not_blank CHECK (length(btrim(original_filename)) > 0),
    CONSTRAINT application_documents_key_unique UNIQUE (object_key),
    CONSTRAINT application_documents_bucket CHECK (storage_bucket = 'DOCUMENTS'),
    CONSTRAINT application_documents_content_type CHECK (
        content_type IN ('application/pdf', 'image/jpeg', 'image/png')
    ),
    CONSTRAINT application_documents_size_positive CHECK (size_bytes > 0),
    CONSTRAINT application_documents_sha256_shape CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    CONSTRAINT application_documents_status CHECK (status IN ('ACTIVE', 'REMOVE_PENDING', 'REMOVED')),
    CONSTRAINT application_documents_removed_fields CHECK (
        (status = 'ACTIVE' AND remove_requested_at IS NULL AND removed_at IS NULL
         AND removed_by_subject IS NULL)
        OR (status = 'REMOVE_PENDING' AND remove_requested_at IS NOT NULL AND removed_at IS NULL)
        OR (status = 'REMOVED' AND remove_requested_at IS NOT NULL AND removed_at IS NOT NULL
            AND removed_by_subject IS NOT NULL)
    )
);
CREATE UNIQUE INDEX application_documents_application_type_version_key
    ON application_documents (application_id, document_type, version_no);
CREATE INDEX application_documents_application_active_idx
    ON application_documents (application_id, uploaded_at DESC) WHERE status = 'ACTIVE';

CREATE OR REPLACE FUNCTION sl_application_document_guard() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'application document metadata is retained for auditability'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF NEW.application_id IS DISTINCT FROM OLD.application_id
       OR NEW.document_type IS DISTINCT FROM OLD.document_type
       OR NEW.version_no IS DISTINCT FROM OLD.version_no
       OR NEW.original_filename IS DISTINCT FROM OLD.original_filename
       OR NEW.object_key IS DISTINCT FROM OLD.object_key
       OR NEW.storage_bucket IS DISTINCT FROM OLD.storage_bucket
       OR NEW.content_type IS DISTINCT FROM OLD.content_type
       OR NEW.size_bytes IS DISTINCT FROM OLD.size_bytes
       OR NEW.sha256 IS DISTINCT FROM OLD.sha256
       OR NEW.storage_etag IS DISTINCT FROM OLD.storage_etag
       OR NEW.uploaded_by_subject IS DISTINCT FROM OLD.uploaded_by_subject
       OR NEW.uploaded_at IS DISTINCT FROM OLD.uploaded_at THEN
        RAISE EXCEPTION 'application document content metadata is immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF OLD.status = 'REMOVED' OR (OLD.status = 'REMOVE_PENDING' AND NEW.status = 'ACTIVE') THEN
        RAISE EXCEPTION 'application document cannot be restored or changed'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER application_documents_guard BEFORE UPDATE OR DELETE ON application_documents
    FOR EACH ROW EXECUTE FUNCTION sl_application_document_guard();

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
    IF application_status = 'SUBMITTED' THEN
        RAISE EXCEPTION 'submitted application documents are immutable'
            USING ERRCODE = 'object_not_in_prerequisite_state';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER application_documents_parent_guard BEFORE INSERT OR UPDATE OR DELETE
    ON application_documents FOR EACH ROW
    EXECUTE FUNCTION sl_application_document_parent_guard();

CREATE TABLE application_events (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id  uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    event_type      text NOT NULL,
    actor_subject   text NOT NULL,
    event_data      jsonb NOT NULL DEFAULT '{}'::jsonb,
    occurred_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT application_events_type CHECK (
        event_type IN ('DRAFT_CREATED', 'DRAFT_UPDATED', 'DOCUMENT_UPLOADED', 'DOCUMENT_REMOVE_REQUESTED',
                       'DOCUMENT_REMOVED', 'APPLICATION_READY', 'APPLICATION_SUBMITTED',
                       'STALE_UPDATE_REJECTED', 'ACCESS_DENIED')
    )
);
CREATE INDEX application_events_application_idx ON application_events (application_id, occurred_at);
CREATE TRIGGER application_events_append_only BEFORE UPDATE OR DELETE ON application_events
    FOR EACH ROW EXECUTE FUNCTION sl_forbid_mutation();

-- Lightweight internal acknowledgement only; delivery channels are deferred.
CREATE TABLE application_notifications (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id  uuid NOT NULL REFERENCES registration_applications (id) ON DELETE RESTRICT,
    recipient_subject text NOT NULL,
    notification_type text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
    read_at          timestamptz,
    CONSTRAINT application_notifications_type CHECK (notification_type = 'APPLICATION_SUBMITTED')
);
CREATE UNIQUE INDEX application_notifications_submission_once
    ON application_notifications (application_id, recipient_subject, notification_type);
"""


def _run_script(sql: str) -> None:
    if context.is_offline_mode():
        op.execute(sql)
        return
    await_only(op.get_bind().connection.driver_connection.execute(sql))


def upgrade() -> None:
    _run_script(SCHEMA)


def downgrade() -> None:
    """Refuse a destructive M4 downgrade.

    M4 adds private document metadata and append-only lifecycle evidence. Even
    an apparently empty database may contain M3 application shells whose M4
    columns/status constraints would need reconstruction. A future approved
    archival migration can define that data-preserving reversal; this revision
    deliberately does not pretend symmetry by dropping any historical table.
    """
    raise RuntimeError(
        "M4 downgrade is intentionally unsupported: application evidence and M3 shells must be preserved."
    )
