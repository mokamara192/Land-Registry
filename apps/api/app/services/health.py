"""Readiness checks.

Readiness answers a specific question: can this API actually serve requests?
Each dependency is probed for real — the database is queried, Keycloak's
discovery document is fetched, object storage is listed. Nothing is assumed
from configuration alone.

A check marked `required=False` may be down without making the service
not-ready. That applies to Hyperledger Fabric (PR1-M7): the registry keeps
working during a ledger outage and anchoring catches up afterwards.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

import httpx
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.blockchain.gateway import get_gateway
from app.core.config import Settings
from app.core.logging import get_logger
from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.db.session import get_engine
from app.services.identity_readiness import probe_identity_usable
from app.services.storage import get_object_storage

logger = get_logger(__name__)

#: Per-probe ceiling. A readiness endpoint must answer quickly even when a
#: dependency is hanging.
PROBE_TIMEOUT_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class DependencyCheck:
    """Result of probing one dependency."""

    name: str
    status: str  # "up" | "down" | "degraded" | "skipped"
    latency_ms: float | None
    required: bool
    detail: str | None

    def to_payload(self) -> dict[str, object]:
        return {
            "name": self.name,
            "status": self.status,
            "latencyMs": round(self.latency_ms, 2) if self.latency_ms is not None else None,
            "required": self.required,
            "detail": self.detail,
        }


async def _timed(coro_factory, name: str, required: bool) -> DependencyCheck:
    """Run a probe with a timeout, converting any failure into a safe result."""
    started = time.perf_counter()
    try:
        detail = await asyncio.wait_for(coro_factory(), timeout=PROBE_TIMEOUT_SECONDS)
        elapsed = (time.perf_counter() - started) * 1000
        return DependencyCheck(name, "up", elapsed, required, detail)
    except TimeoutError:
        elapsed = (time.perf_counter() - started) * 1000
        logger.warning("readiness_probe_timeout", dependency=name)
        return DependencyCheck(
            name, "down", elapsed, required, f"No response within {PROBE_TIMEOUT_SECONDS:.0f}s."
        )
    except Exception as exc:
        elapsed = (time.perf_counter() - started) * 1000
        logger.warning(
            "readiness_probe_failed",
            dependency=name,
            exception_type=type(exc).__name__,
        )
        # Only the exception type is surfaced: messages can carry hosts,
        # credentials or SQL text.
        return DependencyCheck(
            name, "down", elapsed, required, f"Probe failed ({type(exc).__name__})."
        )


async def _probe_database(settings: Settings) -> str:
    """Confirm the database answers, PostGIS works, and the configured SRIDs exist.

    The SRIDs come from settings, not literals: readiness must check the CRS the
    API will actually use. A real spatial operation (a transform into the
    measurement CRS) proves PostGIS is operational, not merely installed.
    """
    engine = get_engine()
    async with engine.connect() as connection:
        try:
            row = (
                await connection.execute(
                    text(
                        """
                        SELECT current_setting('server_version') AS pg_version,
                               postgis_lib_version() AS postgis_version,
                               (SELECT count(*) FROM spatial_ref_sys
                                 WHERE srid IN (CAST(:storage AS integer), CAST(:measure AS integer)))
                                   AS srid_count,
                               ST_SRID(ST_Transform(
                                   ST_SetSRID(ST_MakePoint(-13.2, 8.48), CAST(:storage AS integer)),
                                   CAST(:measure AS integer))) AS transformed_srid
                        """
                    ),
                    {
                        "storage": settings.gis_storage_srid,
                        "measure": settings.gis_measurement_srid,
                    },
                )
            ).one()
        except SQLAlchemyError:
            # Connected, but the spatial extension is missing or broken. That is
            # a real problem for this platform, so report it rather than passing.
            raise
    if row.transformed_srid != settings.gis_measurement_srid:
        raise RuntimeError("PostGIS transform into the measurement CRS failed.")
    return (
        f"PostgreSQL {row.pg_version}; PostGIS {row.postgis_version}; "
        f"{row.srid_count}/2 required SRIDs present "
        f"(storage EPSG:{settings.gis_storage_srid}, measurement EPSG:{settings.gis_measurement_srid})."
    )


async def _probe_schema() -> str:
    """The live schema is at the revision this code expects (Alembic)."""
    engine = get_engine()
    async with engine.connect() as connection:
        exists = (
            await connection.execute(text("SELECT to_regclass('public.alembic_version')"))
        ).scalar()
        if exists is None:
            raise SchemaNotMigrated("Schema not migrated: run `alembic upgrade head`.")
        revision = (
            await connection.execute(text("SELECT version_num FROM alembic_version"))
        ).scalar()
    if revision != EXPECTED_SCHEMA_REVISION:
        raise SchemaNotMigrated(
            f"Schema at revision {revision}; this API expects {EXPECTED_SCHEMA_REVISION}."
        )
    return f"Schema at expected revision {revision}."


class SchemaNotMigrated(Exception):
    """The database schema is missing or at an unexpected Alembic revision."""


async def _probe_keycloak(settings: Settings) -> str:
    """Fetch the realm's OIDC discovery document.

    In PR1-M1 the realm does not exist yet (it is created in PR1-M2), so a
    reachable Keycloak that reports "realm not found" is treated as degraded
    rather than down. What matters at M1 is that the server is up.
    """
    async with httpx.AsyncClient(timeout=PROBE_TIMEOUT_SECONDS) as client:
        response = await client.get(settings.keycloak_health_url)
        if response.status_code == 200:
            return f"Realm '{settings.keycloak_realm}' discovery document available."
        if response.status_code in (400, 404):
            raise RealmNotConfigured(
                f"Keycloak reachable; realm '{settings.keycloak_realm}' not configured yet."
            )
        # Any other non-200 is a real fault, not a missing realm. Report the
        # status code so it is diagnosable; a status code leaks nothing.
        raise KeycloakUnhealthy(
            f"Keycloak reachable but returned HTTP {response.status_code} for the "
            f"realm discovery document."
        )


class RealmNotConfigured(Exception):
    """Keycloak is up but the SL-DLRBVP realm has not been created yet.

    Expected before PR1-M2, which is why it reports as degraded rather than
    down: what PR1-M1 requires is that Keycloak itself is reachable.
    """

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class KeycloakUnhealthy(Exception):
    """Keycloak answered, but with an error that is not a missing realm.

    Distinguished from RealmNotConfigured so a genuine fault (for example a
    stale database connection pool returning HTTP 500) is reported as down
    instead of being mistaken for the expected M1 state.
    """

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


async def _probe_identity_usable(settings: Settings) -> DependencyCheck:
    """Deep identity check: can this platform actually authorise a user?

    Keycloak answering its own health endpoint is not enough. PR1-M2 was
    blocked by a realm that was structurally healthy and functionally unusable,
    so readiness mints a real token and inspects the claims authorisation
    depends on. See app/services/identity_readiness.py.
    """
    started = time.perf_counter()
    try:
        result = await asyncio.wait_for(
            probe_identity_usable(settings), timeout=PROBE_TIMEOUT_SECONDS * 2
        )
    except TimeoutError:
        elapsed = (time.perf_counter() - started) * 1000
        return DependencyCheck(
            "identity_usable", "down", elapsed, True, "Identity probe timed out."
        )
    except Exception as exc:
        elapsed = (time.perf_counter() - started) * 1000
        logger.warning("identity_probe_failed", exception_type=type(exc).__name__)
        return DependencyCheck(
            "identity_usable",
            "down",
            elapsed,
            True,
            f"Identity probe failed ({type(exc).__name__}).",
        )

    elapsed = (time.perf_counter() - started) * 1000
    # A skipped probe must not block readiness: outside the prototype the
    # credentials it needs are deliberately absent.
    required = result.status != "skipped"
    return DependencyCheck("identity_usable", result.status, elapsed, required, result.detail)


async def _probe_keycloak_tolerant(settings: Settings) -> DependencyCheck:
    """Wrap the Keycloak probe so a missing realm reads as degraded, not down."""
    started = time.perf_counter()
    try:
        detail = await asyncio.wait_for(_probe_keycloak(settings), timeout=PROBE_TIMEOUT_SECONDS)
        elapsed = (time.perf_counter() - started) * 1000
        return DependencyCheck("keycloak", "up", elapsed, True, detail)
    except RealmNotConfigured as exc:
        elapsed = (time.perf_counter() - started) * 1000
        return DependencyCheck("keycloak", "degraded", elapsed, True, exc.message)
    except KeycloakUnhealthy as exc:
        elapsed = (time.perf_counter() - started) * 1000
        logger.warning("readiness_probe_failed", dependency="keycloak", reason="http_error")
        return DependencyCheck("keycloak", "down", elapsed, True, exc.message)
    except TimeoutError:
        elapsed = (time.perf_counter() - started) * 1000
        return DependencyCheck(
            "keycloak",
            "down",
            elapsed,
            True,
            f"No response within {PROBE_TIMEOUT_SECONDS:.0f}s.",
        )
    except Exception as exc:
        elapsed = (time.perf_counter() - started) * 1000
        logger.warning(
            "readiness_probe_failed", dependency="keycloak", exception_type=type(exc).__name__
        )
        return DependencyCheck(
            "keycloak", "down", elapsed, True, f"Probe failed ({type(exc).__name__})."
        )


async def _probe_object_storage(settings: Settings) -> str:
    """List buckets and confirm the prototype's buckets exist."""
    storage = get_object_storage()
    try:
        buckets = await storage.list_buckets()
    except (ClientError, BotoCoreError):
        raise
    expected = set(settings.managed_buckets)
    present = expected.intersection(buckets)
    if present != expected:
        missing = sorted(expected - present)
        raise RuntimeError(f"Missing buckets: {', '.join(missing)}")
    return f"{len(present)}/{len(expected)} prototype buckets present."


async def _probe_fabric(settings: Settings) -> DependencyCheck:
    """Ask the real ledger, through the adapter, for the contract's metadata.

    Not required for readiness: registration works while the ledger is down
    (anchors queue as PENDING / FAILED_RETRYABLE), so a ledger outage must not
    take the registry offline.
    """
    if not settings.fabric_enabled:
        return DependencyCheck(
            name="blockchain_fabric",
            status="skipped",
            latency_ms=None,
            required=False,
            detail="FABRIC_ENABLED is false; anchoring requests queue until it is enabled.",
        )
    started = time.perf_counter()
    try:
        health = await asyncio.wait_for(
            get_gateway(settings).health(), timeout=PROBE_TIMEOUT_SECONDS * 2
        )
    except Exception as exc:
        elapsed = (time.perf_counter() - started) * 1000
        return DependencyCheck(
            "blockchain_fabric", "down", elapsed, False, f"Probe failed ({type(exc).__name__})."
        )
    elapsed = (time.perf_counter() - started) * 1000
    if not health.ok:
        return DependencyCheck(
            "blockchain_fabric", "down", elapsed, False, f"Ledger unavailable: {health.detail}."
        )
    return DependencyCheck(
        "blockchain_fabric",
        "up",
        elapsed,
        False,
        f"Ledger reachable ({health.detail}; contract {health.contract_version}).",
    )


async def run_readiness_checks(settings: Settings) -> tuple[str, list[DependencyCheck], float]:
    """Probe every dependency concurrently and derive an overall verdict."""
    started = time.perf_counter()

    database_task = _timed(lambda: _probe_database(settings), "database", required=True)
    schema_task = _timed(_probe_schema, "database_schema", required=True)
    keycloak_task = _probe_keycloak_tolerant(settings)
    identity_task = _probe_identity_usable(settings)
    storage_task = _timed(lambda: _probe_object_storage(settings), "object_storage", required=True)
    fabric_task = _probe_fabric(settings)

    checks = list(
        await asyncio.gather(
            database_task, schema_task, keycloak_task, identity_task, storage_task, fabric_task
        )
    )
    total_latency_ms = (time.perf_counter() - started) * 1000

    # Required dependencies must be up or degraded. "degraded" is acceptable at
    # M1 only because the Keycloak realm is an M2 deliverable.
    blocking = [c for c in checks if c.required and c.status not in ("up", "degraded")]
    status = "not_ready" if blocking else "ready"

    logger.info(
        "readiness_evaluated",
        overall_status=status,
        blocking=[c.name for c in blocking],
        total_latency_ms=round(total_latency_ms, 2),
    )
    return status, checks, total_latency_ms
