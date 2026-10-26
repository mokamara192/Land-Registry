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
import json
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import patch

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


_PR2_AUDIT_FIELDS = (
    "actor_user_id",
    "actor_organization_id",
    "actor_permission",
    "jurisdiction_district_id",
    "previous_state",
    "new_state",
)


@contextmanager
def pre_pr2_audit_schema() -> Iterator[None]:
    """Write audit rows with the PR1 column set while populating a pre-0013 database.

    Upgrade tests populate an OLD revision with the CURRENT service code, then migrate.
    Migration 0013 added nullable audit context columns, which an older schema lacks, so
    during that population only the PR1 columns are written. Refuses (rather than
    silently drops) a PR2 value, so nothing a test asserts is lost.
    """
    from app.repositories import audit as audit_repo

    async def _pr1_insert(session: Any, **fields: Any) -> None:
        extra = {k: fields.pop(k, None) for k in _PR2_AUDIT_FIELDS}
        if any(v is not None for v in extra.values()):
            raise AssertionError(f"PR2 audit context written to a pre-0013 schema: {extra}")
        await session.execute(
            text(
                """
                INSERT INTO audit_events
                    (correlation_id, actor_subject, actor_roles, action, outcome, resource_type,
                     resource_id, application_id, details)
                VALUES (:correlation, :actor, CAST(:roles AS text[]), :action, :outcome, :rtype,
                        CAST(:rid AS uuid), CAST(:app AS uuid), CAST(:details AS jsonb))
                """
            ),
            {
                "correlation": fields["correlation_id"],
                "actor": fields["actor_subject"],
                "roles": fields["actor_roles"],
                "action": fields["action"],
                "outcome": fields["outcome"],
                "rtype": fields["resource_type"],
                "rid": None if fields["resource_id"] is None else str(fields["resource_id"]),
                "app": None if fields["application_id"] is None else str(fields["application_id"]),
                "details": json.dumps(fields["details"], default=str),
            },
        )

    with patch.object(audit_repo, "insert_audit_event", _pr1_insert):
        yield
