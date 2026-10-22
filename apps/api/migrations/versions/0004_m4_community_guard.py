"""Require a district whenever an M4 application names a community.

Revision ID: 0004_m4_community_guard
Revises: 0003_citizen_application_flow
Create Date: 2026-10-22

A composite foreign key skips validation when any component is NULL. M4 drafts
legitimately allow a NULL district, but must not allow an orphan community. This
additive check closes that PostgreSQL NULL-semantics gap.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0004_m4_community_guard"
down_revision: str | None = "0003_citizen_application_flow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CONSTRAINT = "registration_applications_community_requires_district"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE registration_applications "
        f"ADD CONSTRAINT {CONSTRAINT} CHECK (community_id IS NULL OR district_id IS NOT NULL)"
    )


def downgrade() -> None:
    op.execute(f"ALTER TABLE registration_applications DROP CONSTRAINT {CONSTRAINT}")
