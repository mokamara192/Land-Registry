"""PR1-M7 outage and restart scenarios against the REAL Fabric network.

These phases need the HOST to stop and start containers between them, so they
are driven by `blockchain/scripts/fabric_scenarios.py` and skip unless
`M7_PHASE` is set. State passes between phases in a JSON file under
/test-results. All data is synthetic, in a scratch database.

Phases
  outage-before   create two registered cases while Fabric is DOWN; anchoring
                  fails as retryable, registration is untouched, verification
                  reports LEDGER_UNAVAILABLE, readiness stays ready.
  outage-after    Fabric is back; the same anchors complete with real tx IDs.
  crash-before    a worker records SUBMITTED, really submits, and the process
                  exits before recording the outcome (crash at the worst point).
  crash-after     a NEW worker process (`python -m app.workers.anchor_worker
                  --once`) runs against the same database after the lease
                  expired, reconciles from the ledger, and anchors without a
                  second ledger write.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from app.blockchain.gateway import FabricAdapterGateway
from app.core.config import get_settings
from app.core.security import Principal
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from app.repositories import anchoring as repo
from app.services import anchoring
from app.services.health import _probe_fabric
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic
from tests.db.m7_helpers import register_case

PHASE = os.environ.get("M7_PHASE", "")
STATE = Path(os.environ.get("M7_STATE_FILE", "/test-results/m7-scenario-state.json"))
CRS = MeasurementCrs(4326, 32628, -18.0, -12.0)
OFFICER = Principal(
    subject="m7-scenario-officer",
    username="m7-scenario-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m7-scenario",
)
API_ROOT = Path(__file__).resolve().parents[2]

pytestmark = pytest.mark.skipif(
    not PHASE, reason="driven by blockchain/scripts/fabric_scenarios.py"
)


def cfg(**extra: Any):  # type: ignore[no-untyped-def]
    return get_settings().model_copy(
        update={
            "fabric_enabled": True,
            "anchor_retry_base_seconds": 0.0,
            "anchor_retry_cap_seconds": 0.0,
            **extra,
        }
    )


def load() -> dict[str, Any]:
    return json.loads(STATE.read_text())


def save(data: dict[str, Any]) -> None:
    STATE.write_text(json.dumps(data, indent=2))


def factory_for(url: str):  # type: ignore[no-untyped-def]
    engine = create_async_engine(url, poolclass=NullPool)
    return engine, async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def run_attempt(factory, gw, parcel: str, worker: str):  # type: ignore[no-untyped-def]
    async with factory() as s:
        async with s.begin():
            current = await repo.find_anchor_for_parcel(s, UUID(parcel))
            claimed = await repo.claim(s, worker_id=worker, lease_seconds=120, anchor_id=current.id)
        if claimed is None:
            return None
        return await anchoring.process_claimed(s, cfg(), gw, claimed, worker)


async def anchor_of(factory, parcel: str) -> repo.AnchorRow:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        return await repo.find_anchor_for_parcel(s, UUID(parcel))  # type: ignore[return-value]


async def new_db_with_cases(label: str, n: int) -> tuple[str, list[dict[str, str]]]:
    db = ScratchDatabase(label)
    # ScratchDatabase uses asyncio.run internally; keep it off this event loop.
    await asyncio.to_thread(db.create)
    assert (await asyncio.to_thread(alembic, db.url, "upgrade", "head")).returncode == 0
    engine, factory = factory_for(db.url)
    cases = []
    try:
        async with engine.begin() as c:
            await seed(c, CRS)
        for i in range(n):
            async with factory() as s, s.begin():
                cases.append(
                    await register_case(await s.connection(), (-13.2950 + i * 0.0005, 8.3850))
                )
    finally:
        await engine.dispose()
    return db.name, cases


def url_for(name: str) -> str:
    return (
        make_url(get_settings().database_url)
        .set(database=name)
        .render_as_string(hide_password=False)
    )


# ---------------------------------------------------------------------------
@pytest.mark.skipif(PHASE != "outage-prep", reason="phase")
async def test_outage_prep() -> None:
    """Fabric UP: three registered cases; the first is anchored before the outage."""
    name, cases = await new_db_with_cases("m7out", 3)
    engine, factory = factory_for(url_for(name))
    gw = FabricAdapterGateway(cfg())
    try:
        async with factory() as s:
            await anchoring.request_anchor(s, cfg(), OFFICER, UUID(cases[0]["parcel"]))
        outcome = await run_attempt(factory, gw, cases[0]["parcel"], "worker:prep")
        assert outcome is not None and outcome.status == "ANCHORED", outcome
        save({"db": name, "anchored": cases[0], "cases": cases[1:]})
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "outage-before", reason="phase")
async def test_outage_before() -> None:
    state = load()
    cases = state["cases"]
    engine, factory = factory_for(url_for(state["db"]))
    gw = FabricAdapterGateway(cfg())
    try:
        health = await _probe_fabric(cfg())
        assert health.status == "down" and health.required is False
        async with factory() as s:
            report = await anchoring.verify_parcel(
                s, cfg(), gw, OFFICER, UUID(state["anchored"]["parcel"])
            )
        assert report.result == "LEDGER_UNAVAILABLE", report.detail
        assert (await anchor_of(factory, state["anchored"]["parcel"])).status == "ANCHORED"
        for case in cases:
            async with factory() as s:
                await anchoring.request_anchor(s, cfg(), OFFICER, UUID(case["parcel"]))
            outcome = await run_attempt(factory, gw, case["parcel"], "worker:outage")
            assert outcome is not None and outcome.status == "FAILED_RETRYABLE", outcome
            anchor = await anchor_of(factory, case["parcel"])
            assert anchor.last_error_class in (
                "NETWORK_UNAVAILABLE",
                "PEER_UNAVAILABLE",
                "ORDERER_UNAVAILABLE",
                "ENDORSEMENT_FAILURE",
                "TIMEOUT_NOT_SUBMITTED",
                "CHAINCODE_UNAVAILABLE",
                "UNKNOWN_OUTCOME",
            ), anchor.last_error_class
            async with factory() as s, s.begin():
                row = (
                    await s.execute(
                        text(
                            "SELECT p.status, a.status AS app FROM parcels p JOIN "
                            "registration_applications a ON a.registered_parcel_id = p.id "
                            "WHERE p.id = CAST(:p AS uuid)"
                        ),
                        {"p": case["parcel"]},
                    )
                ).one()
            assert (row.status, row.app) == ("REGISTERED", "REGISTERED")
            async with factory() as s:
                report = await anchoring.verify_parcel(s, cfg(), gw, OFFICER, UUID(case["parcel"]))
            assert report.result == "NOT_ANCHORED"
            print(f"outage classified as {anchor.last_error_class}")
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "outage-after", reason="phase")
async def test_outage_after() -> None:
    state = load()
    engine, factory = factory_for(url_for(state["db"]))
    gw = FabricAdapterGateway(cfg())
    try:
        deadline = time.monotonic() + 120
        while not (await gw.health()).ok:
            assert time.monotonic() < deadline, "ledger did not come back within 120 s"
            await asyncio.sleep(3)
        for case in state["cases"]:
            outcome = None
            for _ in range(10):  # peers may need a moment to reconnect to the chaincode
                outcome = await run_attempt(factory, gw, case["parcel"], "worker:recovery")
                if outcome is not None and outcome.status == "ANCHORED":
                    break
                await asyncio.sleep(3)
            assert outcome is not None and outcome.status == "ANCHORED", outcome
            anchor = await anchor_of(factory, case["parcel"])
            assert anchor.fabric_tx_id and anchor.attempt_count >= 2
            async with factory() as s:
                report = await anchoring.verify_parcel(s, cfg(), gw, OFFICER, UUID(case["parcel"]))
            assert report.result == "MATCH", report.detail
        async with factory() as s:
            report = await anchoring.verify_parcel(
                s, cfg(), gw, OFFICER, UUID(state["anchored"]["parcel"])
            )
        assert report.result == "MATCH", report.detail
    finally:
        await gw.aclose()
        await engine.dispose()
        await asyncio.to_thread(_drop, state["db"])


@pytest.mark.skipif(PHASE != "crash-before", reason="phase")
async def test_crash_before() -> None:
    name, cases = await new_db_with_cases("m7crash", 1)
    case = cases[0]
    engine, factory = factory_for(url_for(name))
    gw = FabricAdapterGateway(cfg())
    try:
        async with factory() as s:
            anchor = (
                await anchoring.request_anchor(s, cfg(), OFFICER, UUID(case["parcel"]))
            ).anchor
        # Exactly what process_claimed does up to the submit, with a SHORT lease...
        async with factory() as s, s.begin():
            claimed = await repo.claim(
                s, worker_id="worker:victim", lease_seconds=5, anchor_id=anchor.id
            )
            assert claimed is not None
            await repo.update_anchor(s, anchor.id, "worker:victim", attempt_count=1)
            await repo.insert_attempt(
                s,
                anchor=claimed,
                attempt_no=1,
                operation="RECONCILE",
                function="GetRegistrationAnchor",
                worker_id="worker:victim",
                correlation_id=None,
            )
        async with factory() as s, s.begin():
            await repo.update_anchor(s, anchor.id, "worker:victim", status="SUBMITTED")
            await repo.set_parcel_ledger_status(s, UUID(case["parcel"]), "SUBMITTED")
            await repo.insert_attempt(
                s,
                anchor=claimed,
                attempt_no=1,
                operation="SUBMIT",
                function="AnchorRegistration",
                worker_id="worker:victim",
                correlation_id=None,
            )
        # ...then the REAL submit commits on the ledger, and the process "dies"
        # before writing anything back.
        result = await gw.submit_anchor(json.dumps(claimed.ledger_input_dict))
        save({"db": name, "case": case, "tx": result.transaction_id, "block": result.block_number})
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "crash-after", reason="phase")
async def test_crash_after() -> None:
    state = load()
    await asyncio.sleep(6)  # let the dead worker's 5 s lease expire
    env = {
        **os.environ,
        "POSTGRES_DB": state["db"],
        "FABRIC_ENABLED": "true",
        "API_LOG_FORMAT": "console",
    }
    run = await asyncio.to_thread(
        subprocess.run,  # a NEW worker process: the restart
        [sys.executable, "-m", "app.workers.anchor_worker", "--once"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert run.returncode == 0, run.stderr[-2000:]
    engine, factory = factory_for(url_for(state["db"]))
    gw = FabricAdapterGateway(cfg())
    try:
        anchor = await anchor_of(factory, state["case"]["parcel"])
        assert anchor.status == "ANCHORED", (anchor.status, run.stdout[-2000:])
        assert anchor.fabric_tx_id == state["tx"] and anchor.block_number == state["block"]
        async with factory() as s, s.begin():
            attempts = await repo.list_attempts(s, anchor.id)
        outcomes = [(a.attempt_no, a.operation, a.outcome) for a in attempts]
        assert (1, "SUBMIT", "ABANDONED") in outcomes
        assert outcomes[-1][1:] == ("RECONCILE", "FOUND_ON_LEDGER")
        assert not any(op == "SUBMIT" and n > 1 for n, op, _ in outcomes)
        history = await gw.parcel_history(state["case"]["parcel"])
        assert len(history) == 1 and len(history[0]["keyHistory"]) == 1
    finally:
        await gw.aclose()
        await engine.dispose()
        await asyncio.to_thread(_drop, state["db"])


def _drop(name: str) -> None:
    db = ScratchDatabase.__new__(ScratchDatabase)
    db.name = name
    db.url = url_for(name)
    db.drop()
