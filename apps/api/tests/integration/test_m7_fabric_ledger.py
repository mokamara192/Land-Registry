"""PR1-M7 integration against the REAL development Hyperledger Fabric network.

Runs inside the API container on the compose network, through the internal
adapter (ADR-0015) to real peers, a real orderer and the deployed landregistry
chaincode. Nothing is simulated: transaction IDs, block numbers and ledger
records come from Fabric. The only wrapper (`LosingGateway`) forwards to the
real gateway and then discards the response, to reproduce a lost reply after a
real commit.

Skips when the adapter is not reachable (Fabric profile not started). The
records written are synthetic and stay on the development ledger.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator, Iterator
from typing import Any
from uuid import UUID

import httpx
import pytest
from app.blockchain.canonical import LEDGER_INPUT_FIELDS
from app.blockchain.gateway import FabricAdapterGateway, GatewayError, SubmitResult
from app.core.config import Settings, get_settings
from app.core.security import Principal
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from app.repositories import anchoring as repo
from app.services import anchoring
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, _postgis_reachable, alembic
from tests.db.m7_helpers import register_case

CRS = MeasurementCrs(4326, 32628, -18.0, -12.0)
OFFICER = Principal(
    subject="m7-integration-officer",
    username="m7-integration-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m7-integration",
)
WORKER = "worker:m7-integration"
ALLOWED_RECORD_KEYS = set(LEDGER_INPUT_FIELDS) | {
    "docType",
    "txId",
    "txTimestamp",
    "submitterMspId",
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
_slot = iter(range(10_000))


def origin() -> tuple[float, float]:
    # A strip used only by this module's scratch database.
    return (round(-13.2900 + next(_slot) * 0.0005, 7), 8.3900)


def fabric_settings() -> Settings:
    base = get_settings()
    return base.model_copy(
        update={
            "fabric_enabled": True,
            "anchor_retry_base_seconds": 0.0,
            "anchor_retry_cap_seconds": 0.0,
        }
    )


@pytest.fixture(scope="module")
def gateway_settings() -> Settings:
    cfg = fabric_settings()
    token = cfg.fabric_adapter_token.get_secret_value()
    if len(token) < 24:
        pytest.skip("FABRIC_ADAPTER_TOKEN not configured; Fabric integration skipped.")
    try:
        r = httpx.get(
            f"{cfg.fabric_adapter_url}/v1/health",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15,
        )
    except httpx.HTTPError as exc:
        pytest.skip(f"Fabric adapter unreachable ({type(exc).__name__}); integration skipped.")
    if r.status_code != 200:
        pytest.skip(f"Fabric adapter not healthy (HTTP {r.status_code}); integration skipped.")
    return cfg


@pytest.fixture
async def gateway(gateway_settings: Settings) -> AsyncIterator[FabricAdapterGateway]:
    gw = FabricAdapterGateway(gateway_settings)
    try:
        yield gw
    finally:
        await gw.aclose()


@pytest.fixture(scope="module")
def ledger_db(gateway_settings: Settings) -> Iterator[ScratchDatabase]:
    if not _postgis_reachable():
        pytest.skip("PostGIS not reachable")
    db = ScratchDatabase("m7f")
    db.create()
    try:
        assert alembic(db.url, "upgrade", "head").returncode == 0

        async def _seed() -> None:
            engine = create_async_engine(db.url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
            finally:
                await engine.dispose()

        asyncio.run(_seed())
        yield db
    finally:
        db.drop()


@pytest.fixture
async def factory(ledger_db: ScratchDatabase) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(ledger_db.url, poolclass=NullPool)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
    finally:
        await engine.dispose()


async def new_case(factory: async_sessionmaker[AsyncSession]) -> dict[str, str]:
    async with factory() as s, s.begin():
        return await register_case(await s.connection(), origin())


async def snapshot(factory: async_sessionmaker[AsyncSession], parcel: str) -> repo.AnchorRow:
    async with factory() as s:
        return (await anchoring.request_anchor(s, fabric_settings(), OFFICER, UUID(parcel))).anchor


async def attempt(
    factory: async_sessionmaker[AsyncSession], gw: Any, parcel: str
) -> anchoring.ProcessOutcome | None:
    cfg = fabric_settings()
    async with factory() as s:
        async with s.begin():
            current = await repo.find_anchor_for_parcel(s, UUID(parcel))
            assert current is not None
            claimed = await repo.claim(s, worker_id=WORKER, lease_seconds=120, anchor_id=current.id)
        if claimed is None:
            return None
        return await anchoring.process_claimed(s, cfg, gw, claimed, WORKER)


async def anchor_of(factory: async_sessionmaker[AsyncSession], parcel: str) -> repo.AnchorRow:
    async with factory() as s, s.begin():
        anchor = await repo.find_anchor_for_parcel(s, UUID(parcel))
    assert anchor is not None
    return anchor


async def key_writes(gw: FabricAdapterGateway, parcel: str, anchor_key: str) -> int:
    history = await gw.parcel_history(parcel)
    events = [e for e in history if e.get("anchorId") == anchor_key]
    assert len(events) == 1
    return len(events[0]["keyHistory"])


class LosingGateway:
    """Forwards to the REAL gateway, then drops the reply (lost response after commit)."""

    def __init__(self, real: FabricAdapterGateway) -> None:
        self.real = real
        self.channel = real.channel
        self.chaincode = real.chaincode
        self.lose = True
        self.committed: SubmitResult | None = None

    def __getattr__(self, name: str) -> Any:
        return getattr(self.real, name)

    async def submit_anchor(self, ledger_input_json: str) -> SubmitResult:
        result = await self.real.submit_anchor(ledger_input_json)
        if self.lose:
            self.lose = False
            self.committed = result
            raise GatewayError(
                "UNKNOWN_OUTCOME",
                retryable=True,
                submitted="UNKNOWN",
                detail="response deliberately discarded after a real commit (test)",
            )
        return result


# ---------------------------------------------------------------------------
class TestRealLedger:
    async def test_adapter_health_and_contract(self, gateway: FabricAdapterGateway) -> None:
        health = await gateway.health()
        # 1.2.0 since PR1-M9 (1.1.0 added certificates in M8, 1.2.0 ownership transfers;
        # M7 behaviour unchanged).
        assert health.ok and health.contract_version == "1.2.0"

    async def test_adapter_refuses_a_wrong_token(self, gateway_settings: Settings) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.get(
                f"{gateway_settings.fabric_adapter_url}/v1/health",
                headers={"Authorization": "Bearer " + "x" * 40},
            )
        assert r.status_code == 401

    async def test_vertical_slice_anchor_confirm_verify(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        outcome = await attempt(factory, gateway, case["parcel"])
        assert outcome is not None and outcome.status == "ANCHORED", outcome
        anchor = await anchor_of(factory, case["parcel"])
        assert HEX64.match(anchor.fabric_tx_id or "")
        assert anchor.block_number is not None and anchor.block_number > 0
        # The transaction is on the ledger, VALID, in the recorded block.
        lookup = await gateway.lookup_transaction(anchor.fabric_tx_id or "")
        assert lookup.found and lookup.valid and lookup.block_number == anchor.block_number
        # The ledger record is exactly the hash-only input we sent.
        record = await gateway.get_anchor(anchor.anchor_key)
        assert record is not None
        assert record.ledger_input() == anchor.ledger_input_dict
        assert record.tx_id == anchor.fabric_tx_id and record.submitter_msp_id == "NLAMSP"
        assert await key_writes(gateway, case["parcel"], anchor.anchor_key) == 1
        async with factory() as s:
            report = await anchoring.verify_parcel(
                s, fabric_settings(), gateway, OFFICER, UUID(case["parcel"])
            )
        assert report.result == "MATCH", report.detail

    async def test_resubmission_is_idempotent_on_the_ledger(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        assert (await attempt(factory, gateway, case["parcel"])).status == "ANCHORED"  # type: ignore[union-attr]
        anchor = await anchor_of(factory, case["parcel"])
        again = await gateway.submit_anchor(json.dumps(anchor.ledger_input_dict))
        assert again.outcome == "ALREADY_ANCHORED"
        assert again.anchor.tx_id == anchor.fabric_tx_id
        assert await key_writes(gateway, case["parcel"], anchor.anchor_key) == 1

    async def test_conflicting_content_is_refused_by_the_chaincode(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        assert (await attempt(factory, gateway, case["parcel"])).status == "ANCHORED"  # type: ignore[union-attr]
        anchor = await anchor_of(factory, case["parcel"])
        forged = {**anchor.ledger_input_dict, "payloadHash": "0" * 64}
        with pytest.raises(GatewayError) as caught:
            await gateway.submit_anchor(json.dumps(forged))
        assert caught.value.classification == "ANCHOR_CONFLICT"
        record = await gateway.get_anchor(anchor.anchor_key)
        assert record is not None and record.payload_hash == anchor.payload_sha256

    async def test_unknown_outcome_after_real_commit_is_reconciled(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        losing = LosingGateway(gateway)
        first = await attempt(factory, losing, case["parcel"])
        assert first is not None and first.status == "FAILED_RETRYABLE"
        assert losing.committed is not None  # it really committed
        anchor = await anchor_of(factory, case["parcel"])
        assert anchor.last_error_class == "UNKNOWN_OUTCOME" and anchor.fabric_tx_id is None
        second = await attempt(factory, gateway, case["parcel"])
        assert second is not None and second.status == "ANCHORED"
        anchor = await anchor_of(factory, case["parcel"])
        assert anchor.fabric_tx_id == losing.committed.transaction_id
        assert anchor.block_number == losing.committed.block_number
        assert await key_writes(gateway, case["parcel"], anchor.anchor_key) == 1
        async with factory() as s, s.begin():
            attempts = await repo.list_attempts(s, anchor.id)
        assert [(a.operation, a.outcome) for a in attempts][-1] == ("RECONCILE", "FOUND_ON_LEDGER")

    async def test_concurrent_submissions_write_the_ledger_once(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        anchor = await snapshot(factory, case["parcel"])
        payload = json.dumps(anchor.ledger_input_dict)
        results = await asyncio.gather(
            gateway.submit_anchor(payload), gateway.submit_anchor(payload), return_exceptions=True
        )
        committed = [r for r in results if isinstance(r, SubmitResult)]
        failed = [r for r in results if isinstance(r, GatewayError)]
        assert committed, results
        assert all(f.classification in ("MVCC_CONFLICT", "ANCHOR_CONFLICT") for f in failed), [
            (f.classification, f.detail) for f in failed
        ]
        assert await key_writes(gateway, case["parcel"], anchor.anchor_key) == 1
        # The state machine reconciles to the single committed record.
        outcome = await attempt(factory, gateway, case["parcel"])
        assert outcome is not None and outcome.status == "ANCHORED"
        stored = await anchor_of(factory, case["parcel"])
        record = await gateway.get_anchor(anchor.anchor_key)
        assert record is not None and stored.fabric_tx_id == record.tx_id

    async def test_tampered_copy_is_a_mismatch_against_the_real_ledger(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        assert (await attempt(factory, gateway, case["parcel"])).status == "ANCHORED"  # type: ignore[union-attr]
        # Disposable scratch database only: an out-of-band edit of the record.
        async with factory() as s, s.begin():
            await s.execute(
                text("UPDATE parcels SET land_use = 'AGRICULTURAL' WHERE id = CAST(:p AS uuid)"),
                {"p": case["parcel"]},
            )
        async with factory() as s:
            report = await anchoring.verify_parcel(
                s, fabric_settings(), gateway, OFFICER, UUID(case["parcel"])
            )
        assert report.result == "MISMATCH"
        assert report.checks["liveMatchesSnapshot"] is False
        assert report.checks["ledgerMatchesSnapshot"] is True

    async def test_privacy_scan_of_every_anchor_on_the_ledger(
        self, factory, gateway: FabricAdapterGateway
    ) -> None:  # type: ignore[no-untyped-def]
        # Make sure at least one anchor from this run exists, then scan them all.
        case = await new_case(factory)
        await snapshot(factory, case["parcel"])
        await attempt(factory, gateway, case["parcel"])
        async with factory() as s, s.begin():
            names = {
                r.display_name for r in await s.execute(text("SELECT display_name FROM persons"))
            }
            contacts = {
                v
                for r in await s.execute(
                    text(
                        "SELECT submitted_contact_email, submitted_contact_phone, "
                        "submitted_applicant_name FROM registration_applications"
                    )
                )
                for v in r
                if v
            }
        scanned = 0
        bookmark = ""
        while True:
            anchors, bookmark = await gateway.list_anchors(100, bookmark)
            for a in anchors:
                scanned += 1
                assert set(a.raw) <= ALLOWED_RECORD_KEYS, sorted(set(a.raw) - ALLOWED_RECORD_KEYS)
                blob = json.dumps(a.raw)
                for value in names | contacts:
                    assert value not in blob, "personal data found on the ledger"
                assert "@" not in blob and not re.search(r"\+\d{3}", blob)
                for field in ("payloadHash", "geometryHash", "ownershipStateHash", "txId"):
                    assert HEX64.match(a.raw[field]), field
            if not anchors or not bookmark:
                break
        assert scanned >= 1
        print(f"privacy scan: {scanned} ledger anchors checked")
