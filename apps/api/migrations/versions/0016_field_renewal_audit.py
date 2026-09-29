"""Retain a non-null device enrollment evidence reference on lease renewal."""

from migrations.support import asset, refuse_downgrade

revision = "0016_field_renewal_audit"
down_revision = "0015_field_resume_pages"


def upgrade():
    asset("field-renewal-audit.sql")


def downgrade():
    refuse_downgrade()
