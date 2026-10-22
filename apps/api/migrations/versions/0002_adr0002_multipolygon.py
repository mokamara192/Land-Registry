"""Preserve ADR-0002 MultiPolygon parcel storage.

Revision ID: 0002_adr0002_multipolygon
Revises: 0001_m3_core_schema
Create Date: 2026-10-21

The first M3 draft was applied to a development database while the working
migration still used Polygon. ADR-0002 is a locked decision: parcels must use
geometry(MultiPolygon,4326). This revision safely promotes any pre-existing
single-part Polygon values with ST_Multi. On a fresh database, revision 0001
already creates MultiPolygon columns, so this is intentionally a no-op.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import context, op
from sqlalchemy import text

revision: str = "0002_adr0002_multipolygon"
down_revision: str | None = "0001_m3_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_GEOMETRY_COLUMNS = (("parcels", "geometry"), ("parcel_geometry_versions", "geometry"))

# These triggers reference parcels.geometry. PostgreSQL correctly refuses an
# ALTER TYPE while they exist; conversion drops and restores precisely this
# fixed set in the same migration transaction.
_PARCEL_TRIGGER_DDL = (
    "CREATE TRIGGER parcels_05_guard BEFORE UPDATE ON parcels "
    "FOR EACH ROW EXECUTE FUNCTION sl_parcels_guard()",
    "CREATE TRIGGER parcels_10_measure BEFORE INSERT OR UPDATE OF geometry, measurement_srid ON parcels "
    "FOR EACH ROW EXECUTE FUNCTION sl_parcels_measure()",
    "CREATE TRIGGER parcels_20_no_interior_overlap BEFORE INSERT OR UPDATE OF geometry, status ON parcels "
    "FOR EACH ROW EXECUTE FUNCTION sl_parcels_no_interior_overlap()",
    "CREATE TRIGGER parcels_90_record_geometry_version AFTER INSERT OR UPDATE OF geometry, measurement_srid ON parcels "
    "FOR EACH ROW EXECUTE FUNCTION sl_parcels_record_geometry_version()",
)


def _drop_parcel_geometry_triggers() -> None:
    for name in (
        "parcels_05_guard",
        "parcels_10_measure",
        "parcels_20_no_interior_overlap",
        "parcels_90_record_geometry_version",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {name} ON parcels")


def _restore_parcel_geometry_triggers() -> None:
    for statement in _PARCEL_TRIGGER_DDL:
        op.execute(statement)


def _geometry_type(table: str, column: str) -> str | None:
    return (
        op.get_bind()
        .execute(
            text(
                """
            SELECT type FROM geometry_columns
             WHERE f_table_schema = 'public' AND f_table_name = :table AND f_geometry_column = :column
            """
            ),
            {"table": table, "column": column},
        )
        .scalar_one_or_none()
    )


def upgrade() -> None:
    # Offline SQL cannot ask geometry_columns what a pre-existing database
    # contains. Revision 0001's fresh-schema SQL already creates MultiPolygon,
    # so this data-preserving compatibility conversion intentionally emits no
    # extra DDL in `alembic upgrade head --sql`. Apply the normal online upgrade
    # to an existing early-M3 Polygon database.
    if context.is_offline_mode():
        return
    if _geometry_type("parcels", "geometry") != "POLYGON":
        return
    _drop_parcel_geometry_triggers()
    for table, column in _GEOMETRY_COLUMNS:
        # Table/column names are from the fixed tuple above, never input.
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE geometry(MultiPolygon,4326) "
            f"USING ST_Multi({column})"
        )
    _restore_parcel_geometry_triggers()


def downgrade() -> None:
    """Do not discard multi-part data to create a superficial symmetric downgrade."""
    _drop_parcel_geometry_triggers()
    for table, column in _GEOMETRY_COLUMNS:
        multi_parts = (
            op.get_bind()
            .execute(
                text(f"SELECT count(*) FROM {table} WHERE ST_NumGeometries({column}) > 1")  # noqa: S608
            )
            .scalar_one()
        )
        if multi_parts:
            raise RuntimeError(
                f"Refusing downgrade: {table}.{column} has {multi_parts} multi-part geometry value(s)."
            )
        # This normally runs only on a disposable DB. It remains deliberately
        # conservative: a later revision may rely on the locked ADR-0002 type.
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN {column} TYPE geometry(Polygon,4326) "
            f"USING ST_GeometryN({column}, 1)"
        )
    _restore_parcel_geometry_triggers()
