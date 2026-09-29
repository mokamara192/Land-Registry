"""Development-gated survey device, evidence and synchronization intake."""

from migrations.support import asset, refuse_downgrade

revision = "0012_field_mobile"
down_revision = "0011_registration_proof_read"


def upgrade():
    asset("field-tables.sql")
    asset("field-security.sql")
    asset("field-functions.sql")
    asset("field-commands.sql")
    asset("field-submissions.sql")


def downgrade():
    refuse_downgrade()
