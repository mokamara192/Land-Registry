"""Protected request context, scoped reads, sealed collections and structural guards."""

from migrations.support import asset, refuse_downgrade

revision = "0004_foundation_boundary"
down_revision = "0003_integrity"


def upgrade() -> None:
    asset("foundation-tables.sql")
    asset("authorization.sql")
    asset("integrity-guards.sql")


def downgrade() -> None:
    refuse_downgrade()
