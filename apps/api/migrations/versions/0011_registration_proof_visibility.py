"""Allow the guarded registration owner to inspect existing proof links."""

from migrations.support import execute, refuse_downgrade

revision = "0011_registration_proof_read"
down_revision = "0010_registration_resolution"


def upgrade():
    # 0009 already grants read-only table access and an internal SELECT policy.
    # Schema visibility supplies no proof write privilege or API role membership.
    execute("GRANT USAGE ON SCHEMA proof TO dlrbvp_registration")


def downgrade():
    refuse_downgrade()
