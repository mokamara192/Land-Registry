"""Backfill legacy M3 submissions and advance M4 reference allocation.

Revision ID: 0005_m4_legacy_reference_guard
Revises: 0004_m4_community_guard
Create Date: 2026-10-22

0003 now performs these steps for fresh upgrades. This idempotent compatibility
revision applies them to databases where an early M4 0003 had already run before
the safety hardening was added.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0005_m4_legacy_reference_guard"
down_revision: str | None = "0004_m4_community_guard"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = """
UPDATE registration_applications
   SET submitted_at = COALESCE(submitted_at, updated_at, created_at),
       submission_idempotency_key = COALESCE(submission_idempotency_key, 'legacy-m3-' || id::text),
       submitted_applicant_name = COALESCE(submitted_applicant_name, applicant_name, 'Legacy M3 synthetic applicant'),
       submitted_contact_email = COALESCE(submitted_contact_email, contact_email, 'legacy-m3@example.invalid'),
       submitted_contact_phone = COALESCE(submitted_contact_phone, contact_phone, '+000 000 000')
 WHERE status = 'SUBMITTED'
   AND (submitted_at IS NULL OR submission_idempotency_key IS NULL
        OR submitted_applicant_name IS NULL OR submitted_contact_email IS NULL
        OR submitted_contact_phone IS NULL);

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
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "M4 legacy snapshot/reference compatibility migration is intentionally irreversible."
    )
