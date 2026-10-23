"""Allow non-capture survey metadata updates while retaining M5 capture version integrity."""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0007_m5_capture_guard_fix"
down_revision: str | None = "0006_m5_surveyor_workflow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = """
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
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError("M5 survey capture history must not be downgraded.")
