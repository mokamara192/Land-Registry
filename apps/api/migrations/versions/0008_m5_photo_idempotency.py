"""Make M5 survey-photo evidence retries idempotent.

Revision ID: 0008_m5_photo_idempotency
Revises: 0007_m5_capture_guard_fix
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy.util import await_only

revision: str = "0008_m5_photo_idempotency"
down_revision: str | None = "0007_m5_capture_guard_fix"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL = """
ALTER TABLE survey_idempotency_records
    ADD COLUMN result_photo_id uuid REFERENCES survey_photos (id) ON DELETE RESTRICT;
ALTER TABLE survey_idempotency_records
    DROP CONSTRAINT survey_idempotency_operation;
ALTER TABLE survey_idempotency_records
    ADD CONSTRAINT survey_idempotency_operation
    CHECK (operation IN ('POINT_SYNC', 'PHOTO_UPLOAD', 'SUBMIT'));
ALTER TABLE survey_idempotency_records
    ADD CONSTRAINT survey_idempotency_photo_result_shape CHECK (
        (operation = 'PHOTO_UPLOAD' AND result_photo_id IS NOT NULL)
        OR (operation IN ('POINT_SYNC', 'SUBMIT') AND result_photo_id IS NULL)
    );
"""


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(SQL)
        return
    await_only(op.get_bind().connection.driver_connection.execute(SQL))


def downgrade() -> None:
    raise RuntimeError(
        "M5 intentionally refuses downgrade so survey evidence idempotency history is retained."
    )
