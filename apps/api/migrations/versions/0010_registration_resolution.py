"""Resolve the reviewed task-column reference without rewriting applied 0009."""

from migrations.support import asset, refuse_downgrade

revision = "0010_registration_resolution"
down_revision = "0009_registration"


def upgrade():
    asset("registration-task-resolution.sql")


def downgrade():
    refuse_downgrade()
