"""Durable anchoring worker (PR1-M7).

    python -m app.workers.anchor_worker            run until stopped
    python -m app.workers.anchor_worker --once     one discovery + drain pass, then exit

Durability comes from PostgreSQL, not from this process: work is the set of
`registration_anchors` rows that are due, claimed with ``FOR UPDATE SKIP
LOCKED`` and a lease. A worker that dies mid-attempt leaves the anchor
SUBMITTED (or PENDING) with an expiring lease; the next worker reconciles
against the ledger before doing anything else, so a restart can neither lose an
anchor nor write it twice.

Each pass:
  1. discovery - REGISTERED parcels with no anchoring snapshot get one (PENDING);
  2. drain     - claim due anchors one at a time and run one attempt each;
  3. PR1-M9    - claim due ownership-transfer anchors the same way;
  4. PR1-M9    - for APPROVED transfers whose anchor is ANCHORED and verifies
                 MATCH, prepare the replacement certificate (the M8 pipeline,
                 context TRANSFER: snapshot, PDF, private storage, ISSUE commitment);
  5. PR1-M8    - claim due certificate commitments (ISSUE / REVOKE) the same way.

Since M9 the worker therefore renders PDFs and writes to the private
certificates bucket (S3 credentials in its environment), but only for a
replacement certificate whose preconditions are re-checked here; it never
decides a transfer and never changes ownership.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import signal
import socket

from sqlalchemy import text

from app.blockchain.gateway import BlockchainGateway, get_gateway
from app.core.config import Settings, get_settings
from app.core.errors import DomainError
from app.core.logging import configure_logging, correlation_id_var, get_logger
from app.db import session as db
from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.repositories import anchoring as repo
from app.repositories import certificates as cert_repo
from app.repositories import transfers as transfer_repo
from app.services import anchoring, certificates, transfers
from app.services.storage import ObjectStorageService, init_object_storage

logger = get_logger(__name__)

MAX_PER_PASS = 25


def worker_id() -> str:
    return f"worker:{socket.gethostname()}:{os.getpid()}"


async def _schema_ready() -> bool:
    try:
        async with db.get_engine().connect() as conn:
            revision = (
                await conn.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar()
    except Exception as exc:  # database not up yet
        logger.info("anchor_worker_waiting_for_database", exception_type=type(exc).__name__)
        return False
    if revision != EXPECTED_SCHEMA_REVISION:
        logger.info("anchor_worker_waiting_for_schema", revision=revision)
        return False
    return True


async def discover(settings: Settings) -> int:
    """Create snapshots for REGISTERED parcels that have none (M6 parcels included)."""
    created = 0
    async with db.session_factory()() as session:
        async with session.begin():
            parcels = await repo.discover_unanchored(session, limit=MAX_PER_PASS)
        for parcel_id in parcels:
            try:
                async with session.begin():
                    _, was_created = await anchoring.ensure_snapshot(
                        session, settings, anchoring.SYSTEM_WORKER, parcel_id
                    )
                created += int(was_created)
            except DomainError as exc:
                logger.warning("anchor_discovery_skipped", parcel_id=str(parcel_id), code=exc.code)
    if created:
        logger.info("anchor_discovery_created", count=created)
    return created


async def drain(settings: Settings, gateway: BlockchainGateway, wid: str) -> int:
    processed = 0
    async with db.session_factory()() as session:
        for _ in range(MAX_PER_PASS):
            async with session.begin():
                claimed = await repo.claim(
                    session, worker_id=wid, lease_seconds=settings.anchor_lease_seconds
                )
            if claimed is None:
                break
            token = correlation_id_var.set(f"anchor-{claimed.id}-{claimed.attempt_count + 1}")
            try:
                outcome = await anchoring.process_claimed(session, settings, gateway, claimed, wid)
                logger.info(
                    "anchor_attempt_processed",
                    anchor_id=str(outcome.anchor_id),
                    status=outcome.status,
                    detail=outcome.detail,
                )
            except Exception as exc:
                # The lease expires on its own and the next attempt reconciles first.
                logger.error("anchor_attempt_crashed", exception_type=type(exc).__name__)
                if session.in_transaction():
                    await session.rollback()
            finally:
                correlation_id_var.reset(token)
            processed += 1
    return processed


async def drain_certificates(settings: Settings, gateway: BlockchainGateway, wid: str) -> int:
    """PR1-M8: deliver certificate commitments (ISSUE / REVOKE), same model as anchors.

    Certificates are created only by an officer request; the worker never
    prepares a certificate or touches object storage. It only delivers the
    commitment already recorded in PostgreSQL and reconciles before submitting.
    """
    processed = 0
    async with db.session_factory()() as session:
        for _ in range(MAX_PER_PASS):
            async with session.begin():
                claimed = await cert_repo.claim_ledger_event(
                    session, worker_id=wid, lease_seconds=settings.anchor_lease_seconds
                )
            if claimed is None:
                break
            token = correlation_id_var.set(f"cert-{claimed.id}-{claimed.attempt_count + 1}")
            try:
                outcome = await certificates.process_claimed_event(
                    session, settings, gateway, claimed, wid
                )
                logger.info(
                    "certificate_attempt_processed",
                    event_id=str(outcome.event_id),
                    status=outcome.status,
                    detail=outcome.detail,
                )
            except Exception as exc:
                logger.error("certificate_attempt_crashed", exception_type=type(exc).__name__)
                if session.in_transaction():
                    await session.rollback()
            finally:
                correlation_id_var.reset(token)
            processed += 1
    return processed


async def drain_transfers(settings: Settings, gateway: BlockchainGateway, wid: str) -> int:
    """PR1-M9: deliver ownership-transfer anchors (reconcile first, never a second submit)."""
    processed = 0
    async with db.session_factory()() as session:
        for _ in range(MAX_PER_PASS):
            async with session.begin():
                claimed = await transfer_repo.claim_anchor(
                    session, worker_id=wid, lease_seconds=settings.anchor_lease_seconds
                )
            if claimed is None:
                break
            token = correlation_id_var.set(f"xfer-{claimed.id}-{claimed.attempt_count + 1}")
            try:
                outcome = await transfers.process_claimed_anchor(
                    session, settings, gateway, claimed, wid
                )
                logger.info(
                    "transfer_attempt_processed",
                    anchor_id=str(outcome.anchor_id),
                    status=outcome.status,
                    detail=outcome.detail,
                )
            except Exception as exc:
                logger.error("transfer_attempt_crashed", exception_type=type(exc).__name__)
                if session.in_transaction():
                    await session.rollback()
            finally:
                correlation_id_var.reset(token)
            processed += 1
    return processed


async def complete_transfers(
    settings: Settings, gateway: BlockchainGateway, storage: ObjectStorageService | None
) -> int:
    """PR1-M9: prepare replacement certificates for anchored, verified transfers.

    The ISSUE commitment is then delivered by `drain_certificates`. A transfer
    that does not verify MATCH (or whose ledger is unavailable) is left for a
    later pass; nothing is issued for it.
    """
    if storage is None:
        return 0
    prepared = 0
    async with db.session_factory()() as session:
        async with session.begin():
            due = await transfer_repo.transfers_awaiting_replacement(session, MAX_PER_PASS)
        for transfer_id in due:
            token = correlation_id_var.set(f"xfer-cert-{transfer_id}")
            try:
                result = await transfers.complete_transfer(
                    session, settings, gateway, storage, anchoring.SYSTEM_WORKER, transfer_id
                )
                prepared += int(result.certificate is not None)
                logger.info(
                    "transfer_completion_processed",
                    transfer_id=str(transfer_id),
                    status=result.status,
                )
            except DomainError as exc:
                logger.warning(
                    "transfer_completion_skipped", transfer_id=str(transfer_id), code=exc.code
                )
                if session.in_transaction():
                    await session.rollback()
            except Exception as exc:
                logger.error("transfer_completion_crashed", exception_type=type(exc).__name__)
                if session.in_transaction():
                    await session.rollback()
            finally:
                correlation_id_var.reset(token)
    return prepared


async def run_once(
    settings: Settings,
    gateway: BlockchainGateway,
    wid: str,
    storage: ObjectStorageService | None = None,
) -> tuple[int, int, int, int, int]:
    return (
        await discover(settings),
        await drain(settings, gateway, wid),
        await drain_transfers(settings, gateway, wid),
        await complete_transfers(settings, gateway, storage),
        await drain_certificates(settings, gateway, wid),
    )


async def main(once: bool) -> None:
    settings = get_settings()
    configure_logging(level=settings.api_log_level, log_format=settings.api_log_format)
    # One line per adapter request is noise; outcomes are logged per attempt.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    db.init_engine(settings)
    gateway = get_gateway(settings)
    storage: ObjectStorageService | None
    try:
        storage = init_object_storage(settings)
    except Exception as exc:  # replacement certificates wait; nothing else depends on it
        logger.warning("anchor_worker_storage_unavailable", exception_type=type(exc).__name__)
        storage = None
    wid = worker_id()
    logger.info(
        "anchor_worker_started",
        worker_id=wid,
        fabric_enabled=settings.fabric_enabled,
        channel=settings.fabric_channel,
        chaincode=settings.fabric_chaincode,
        poll_seconds=settings.anchor_worker_poll_seconds,
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        # Not available on the Windows event loop; the worker runs in Linux containers.
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop.set)
    try:
        while not stop.is_set():
            if await _schema_ready():
                if not settings.fabric_enabled:
                    # Snapshots are still created so nothing is lost; nothing is
                    # submitted, and the ledger is honestly reported unavailable.
                    await discover(settings)
                else:
                    await run_once(settings, gateway, wid, storage)
            if once:
                break
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=settings.anchor_worker_poll_seconds)
    finally:
        await db.dispose_engine()
        logger.info("anchor_worker_stopped", worker_id=wid)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SL-DLRBVP anchoring worker (PR1-M7..M9)")
    parser.add_argument("--once", action="store_true", help="run one pass and exit")
    asyncio.run(main(parser.parse_args().once))
