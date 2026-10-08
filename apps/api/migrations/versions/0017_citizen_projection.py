"""Additive self-scoped citizen projections for the authorized Phase 10 workspace."""

from migrations.support import asset, refuse_downgrade

revision = "0017_citizen_projection"
down_revision = "0016_field_renewal_audit"


def upgrade():
    asset("citizen-security.sql")
    asset("citizen-functions.sql")


def downgrade():
    refuse_downgrade()
