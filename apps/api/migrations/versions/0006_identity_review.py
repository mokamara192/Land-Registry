"""Review reads, replay scope and a persistent session cutoff; preserve applied revisions."""

from migrations.support import asset, refuse_downgrade

revision = "0006_identity_review"
down_revision = "0005_identity_access"


def upgrade():
    asset("identity-review-boundary.sql")
    asset("identity-review-functions.sql")


def downgrade():
    refuse_downgrade()
