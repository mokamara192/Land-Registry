"""Real-PostGIS test harness (PR1-M3).

Nothing spatial is mocked. Each test session:

1. creates a uniquely named scratch database on the live PostGIS server,
2. migrates it with the real Alembic CLI (`python -m alembic upgrade head`),
   which also proves the migrations apply to a clean database,
3. runs every test inside a transaction that is rolled back afterwards,
4. drops the scratch database.

The development database is never touched. Skips cleanly when PostGIS is not
reachable (for example a host run without the stack).
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import pytest
from app.core.config import get_settings
from app.db.errors import pg_attribute
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from app.gis.validation import GisValidationService
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

API_ROOT = Path(__file__).resolve().parents[2]

PROTOTYPE_MARKER_DDL = """
CREATE TABLE prototype_marker (
    id integer PRIMARY KEY DEFAULT 1,
    is_prototype boolean NOT NULL DEFAULT true,
    environment text NOT NULL DEFAULT 'prototype',
    notice text NOT NULL,
    initialised_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT prototype_marker_single_row CHECK (id = 1),
    CONSTRAINT prototype_marker_must_be_prototype CHECK (is_prototype)
);
INSERT INTO prototype_marker (notice) VALUES ('SL-DLRBVP scratch test database. Synthetic only.');
"""


def _server_url(database: str) -> str:
    return (
        make_url(get_settings().database_url)
        .set(database=database)
        .render_as_string(hide_password=False)
    )


async def _admin(sql: str) -> None:
    engine = create_async_engine(
        _server_url("postgres"), poolclass=NullPool, isolation_level="AUTOCOMMIT"
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(text(sql))
    finally:
        await engine.dispose()


async def _execute(url: str, sql: str) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            for statement in sql.split(";\n"):
                if statement.strip():
                    await conn.execute(text(statement))
    finally:
        await engine.dispose()


def alembic(
    url: str, *args: str, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the real Alembic CLI against `url`. The URL travels by environment only."""
    env = {**os.environ, "ALEMBIC_DATABASE_URL": url, **(extra_env or {})}
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-m", "alembic", *args],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )


class ScratchDatabase:
    """A disposable database on the live server."""

    def __init__(self, label: str) -> None:
        self.name = f"sl_dlrbvp_t_{label}_{uuid.uuid4().hex[:10]}"
        self.url = _server_url(self.name)

    def create(self, *, with_marker: bool = True) -> None:
        asyncio.run(_admin(f'CREATE DATABASE "{self.name}"'))
        if with_marker:
            asyncio.run(_execute(self.url, PROTOTYPE_MARKER_DDL))

    def drop(self) -> None:
        asyncio.run(_admin(f'DROP DATABASE IF EXISTS "{self.name}" WITH (FORCE)'))


def _postgis_reachable() -> bool:
    try:
        asyncio.run(_admin("SELECT 1"))
    except Exception:
        # Any failure means "not available here", which is a skip, not a fail.
        return False
    return True


@pytest.fixture(scope="session")
def postgis_available() -> None:
    if not _postgis_reachable():
        pytest.skip("PostGIS server not reachable; real-database GIS tests skipped.")


@pytest.fixture(scope="session")
def scratch_database(postgis_available: None) -> Iterator[ScratchDatabase]:
    db = ScratchDatabase("m3")
    db.create()
    try:
        result = alembic(db.url, "upgrade", "head")
        assert result.returncode == 0, f"alembic upgrade head failed:\n{result.stderr[-2000:]}"
        yield db
    finally:
        db.drop()


@pytest.fixture
def fresh_database(postgis_available: None) -> Iterator[ScratchDatabase]:
    """An UNMIGRATED scratch database, for migration round-trip tests."""
    db = ScratchDatabase("mig")
    db.create()
    try:
        yield db
    finally:
        db.drop()


@pytest.fixture
async def conn(scratch_database: ScratchDatabase) -> AsyncIterator[AsyncConnection]:
    """A connection whose work is always rolled back: tests never see each other."""
    engine = create_async_engine(scratch_database.url, poolclass=NullPool)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                yield connection
            finally:
                await transaction.rollback()
    finally:
        await engine.dispose()


@pytest.fixture
def crs() -> MeasurementCrs:
    """The PR1 configuration, stated explicitly so the tests pin it."""
    return MeasurementCrs(
        storage_srid=4326, measurement_srid=32628, zone_min_lon=-18.0, zone_max_lon=-12.0
    )


@pytest.fixture
def gis(crs: MeasurementCrs) -> GisValidationService:
    return GisValidationService(crs, near_duplicate_iou=0.98, max_vertices=1000)


@pytest.fixture
async def seeded(conn: AsyncConnection, crs: MeasurementCrs) -> AsyncConnection:
    await seed(conn, crs)
    return conn


async def expect_db_error(
    conn: AsyncConnection, sql: str, params: dict[str, Any] | None = None
) -> DBAPIError:
    """Execute inside a savepoint and return the database error it raises."""
    savepoint = await conn.begin_nested()
    try:
        await conn.execute(text(sql), params or {})
    except DBAPIError as exc:
        await savepoint.rollback()
        return exc
    await savepoint.rollback()
    raise AssertionError("expected the database to refuse this statement")


def sqlstate(exc: DBAPIError) -> str | None:
    return pg_attribute(exc, "sqlstate") or pg_attribute(exc, "pgcode")


def constraint(exc: DBAPIError) -> str | None:
    return pg_attribute(exc, "constraint_name")
