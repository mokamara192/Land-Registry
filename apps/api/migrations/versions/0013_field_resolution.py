"""Resolve relation aliases without changing applied mobile intake revision 0012."""

from migrations.support import asset, refuse_downgrade

revision = "0013_field_resolution"
down_revision = "0012_field_mobile"


def upgrade():
    asset("field-command-resolution.sql")


def downgrade():
    refuse_downgrade()
