"""Qualify evidence observations; preserve applied 0012/0013."""

from migrations.support import asset, refuse_downgrade

revision = "0014_field_submission_resolution"
down_revision = "0013_field_resolution"


def upgrade():
    asset("field-submission-resolution.sql")


def downgrade():
    refuse_downgrade()
