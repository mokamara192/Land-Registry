"""Qualify PostGIS operators and distinguish draft measurements from accepted records."""

from migrations.support import asset, refuse_downgrade

revision = "0008_parcel_spatial_resolution"
down_revision = "0007_parcel_preparation"


def upgrade():
    asset("parcel-spatial-resolution.sql")


def downgrade():
    refuse_downgrade()
