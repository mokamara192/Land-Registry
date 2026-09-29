"""Bound field pages and renew preserved uploads under current authorization."""

from migrations.support import asset, refuse_downgrade

revision = "0015_field_resume_pages"
down_revision = "0014_field_submission_resolution"


def upgrade():
    asset("field-resume-pages.sql")


def downgrade():
    refuse_downgrade()
