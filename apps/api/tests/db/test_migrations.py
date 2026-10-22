"""Alembic migrations against live PostgreSQL/PostGIS (PR1-M3 DoD 1-3)."""

from __future__ import annotations

import asyncio

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.db.schema import EXPECTED_SCHEMA_REVISION
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import API_ROOT, ScratchDatabase, alembic

M3_TABLES = {
    "districts",
    "administrative_areas",
    "communities",
    "persons",
    "institutions",
    "registration_applications",
    "parcels",
    "parcel_geometry_versions",
    "surveys",
    "survey_points",
    "ownership_interests",
    "ownership_history",
}
M3_REVISION = "0002_adr0002_multipolygon"


async def _scalar(url: str, sql: str) -> object:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as c:
            return (await c.execute(text(sql))).scalar()
    finally:
        await engine.dispose()


def test_code_expects_the_alembic_head() -> None:
    """Readiness compares the live revision with this constant; they must not drift."""
    script = ScriptDirectory.from_config(Config(str(API_ROOT / "alembic.ini")))
    assert script.get_current_head() == EXPECTED_SCHEMA_REVISION
    assert len(script.get_heads()) == 1, "migration history must be linear"


class TestCleanDatabase:
    async def test_upgrade_head_reached_expected_revision(self, conn: AsyncConnection) -> None:
        revision = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
        assert revision == EXPECTED_SCHEMA_REVISION

    async def test_all_m3_tables_exist(self, conn: AsyncConnection) -> None:
        rows = await conn.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        assert {r.table_name for r in rows} >= M3_TABLES

    async def test_postgis_is_operational_not_merely_installed(self, conn: AsyncConnection) -> None:
        row = (
            await conn.execute(
                text(
                    """
                    SELECT current_setting('server_version_num')::int AS pg,
                           postgis_lib_version() AS postgis,
                           ST_SRID(ST_Transform(ST_SetSRID(ST_MakePoint(-13.2, 8.48), 4326), 32628)) AS srid,
                           (SELECT count(*) FROM spatial_ref_sys WHERE srid IN (4326, 32628)) AS srids
                    """
                )
            )
        ).one()
        assert row.pg >= 160000
        assert str(row.postgis).startswith("3.")
        assert row.srid == 32628
        assert row.srids == 2

    @pytest.mark.parametrize(
        ("table", "column", "geometry_type"),
        [
            ("parcels", "geometry", "MULTIPOLYGON"),
            ("parcel_geometry_versions", "geometry", "MULTIPOLYGON"),
            ("surveys", "draft_geometry", "POLYGON"),
            ("survey_points", "point", "POINT"),
            ("districts", "boundary", "MULTIPOLYGON"),
            ("administrative_areas", "boundary", "MULTIPOLYGON"),
            ("communities", "centroid", "POINT"),
        ],
    )
    async def test_geometry_columns_are_typed_srid_4326(
        self, conn: AsyncConnection, table: str, column: str, geometry_type: str
    ) -> None:
        row = (
            await conn.execute(
                text(
                    "SELECT type, srid FROM geometry_columns "
                    "WHERE f_table_name = :t AND f_geometry_column = :c"
                ),
                {"t": table, "c": column},
            )
        ).one()
        assert (row.type, row.srid) == (geometry_type, 4326)

    @pytest.mark.parametrize(
        "index",
        [
            "parcels_geometry_gix",
            "surveys_draft_geometry_gix",
            "survey_points_point_gix",
            "districts_boundary_gix",
            "administrative_areas_boundary_gix",
            "communities_centroid_gix",
        ],
    )
    async def test_gist_indexes_exist(self, conn: AsyncConnection, index: str) -> None:
        method = (
            await conn.execute(
                text(
                    """
                    SELECT am.amname FROM pg_class i JOIN pg_am am ON am.oid = i.relam
                     WHERE i.relname = :i
                    """
                ),
                {"i": index},
            )
        ).scalar()
        assert method == "gist"

    @pytest.mark.parametrize(
        "index",
        [
            "parcels_district_idx",
            "parcels_community_idx",
            "surveys_status_idx",
            "surveys_surveyor_status_idx",
            "ownership_interests_parcel_current_idx",
            "registration_applications_status_idx",
        ],
    )
    async def test_relational_indexes_exist(self, conn: AsyncConnection, index: str) -> None:
        assert (
            await conn.execute(text("SELECT to_regclass(:i)"), {"i": index})
        ).scalar() is not None


class TestRoundTrip:
    def test_downgrade_then_upgrade_on_an_empty_database(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        up = alembic(url, "upgrade", M3_REVISION)
        assert up.returncode == 0, up.stderr[-1500:]

        down = alembic(url, "downgrade", "base")
        assert down.returncode == 0, down.stderr[-1500:]
        assert asyncio.run(_scalar(url, "SELECT to_regclass('public.parcels')")) is None
        # PostGIS is platform infrastructure: a downgrade never drops it.
        assert (
            asyncio.run(_scalar(url, "SELECT count(*) FROM pg_extension WHERE extname = 'postgis'"))
            == 1
        )

        again = alembic(url, "upgrade", M3_REVISION)
        assert again.returncode == 0, again.stderr[-1500:]
        assert asyncio.run(_scalar(url, "SELECT version_num FROM alembic_version")) == M3_REVISION

    def test_downgrade_refuses_to_destroy_data(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", M3_REVISION).returncode == 0

        async def _insert() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await c.execute(
                        text(
                            "INSERT INTO districts (code, name, boundary_source) "
                            "VALUES ('TST', 'Synthetic test district', 'SYNTHETIC')"
                        )
                    )
            finally:
                await engine.dispose()

        asyncio.run(_insert())
        refused = alembic(url, "downgrade", "base")
        assert refused.returncode != 0
        assert "Refusing to downgrade" in refused.stderr
        assert asyncio.run(_scalar(url, "SELECT count(*) FROM districts")) == 1

    def test_offline_sql_generation_is_deterministic(self, fresh_database: ScratchDatabase) -> None:
        first = alembic(fresh_database.url, "upgrade", "head", "--sql")
        second = alembic(fresh_database.url, "upgrade", "head", "--sql")
        assert first.returncode == 0, first.stderr[-1500:]
        assert first.stdout == second.stdout
        assert "CREATE TABLE parcels" in first.stdout
