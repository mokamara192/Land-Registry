"""PR1-M9 transfer outage and restart scenarios against the REAL Fabric network.

Driven by `blockchain/scripts/fabric_scenarios.py transfer-outage|transfer-restart|m9`
(the host stops and starts containers between phases); skipped unless `M9_PHASE`
is set. State passes between phases in a JSON file under /test-results. All data
is synthetic, in a scratch database; certificate PDFs go to the real private bucket.

Phases
  xfer-outage-prep    Fabric UP: two parcels anchored, each with an ISSUED certificate
                      and an owner profile; case 1's transfer is approved (anchor
                      PENDING, certificate SUPERSEDED).
  xfer-outage-before  Fabric DOWN: delivering case 1 fails retryably; PostgreSQL keeps
                      the new owner, no transaction id is invented, verification is
                      NOT_ANCHORED and no replacement is issued. Case 2's transfer is
                      requested AND approved while the ledger is down: the database
                      transaction never waits for Fabric (registration check recorded
                      as LEDGER_UNAVAILABLE).
  xfer-outage-after   Fabric back: both transfers anchor, both replacement certificates
                      are issued, VALID publicly; the previous ones SUPERSEDED with a
                      successor. A replacement-certificate outage is covered by case 2:
                      its replacement was prepared only after the ledger returned.
  xfer-crash-before   a worker records SUBMITTED, really submits AnchorOwnershipTransfer,
                      and "dies" before recording the outcome.
  xfer-crash-after    a NEW worker process (`python -m app.workers.anchor_worker --once`)
                      reconciles from the ledger (same tx, no second write) and then
                      issues the replacement certificate in the same pass.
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
from uuid import UUID, uuid4

import pytest
from app.blockchain.gateway import FabricAdapterGateway
from app.core.config import get_settings
from app.core.security import Principal
from app.repositories import anchoring as anchor_repo
from app.repositories import certificates as cert_repo
from app.repositories import transfers as repo
from app.services import anchoring, certificates, public_verification, transfers
from app.services.storage import ObjectStorageService

from tests.db.m9_helpers import add_citizen, link_owner
from tests.integration.test_m7_fabric_scenarios import (
    _drop,
    factory_for,
    new_db_with_cases,
    url_for,
)

PHASE = os.environ.get("M9_PHASE", "")
STATE = Path(os.environ.get("M9_STATE_FILE", "/test-results/m9-scenario-state.json"))
OFFICER = Principal(
    subject="m9-scenario-officer",
    username="m9-scenario-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m9-scenario",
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
            "public_verify_rate_per_minute": 10_000,
            "public_verify_lookup_rate_per_minute": 10_000,
            **extra,
        }
    )


def citizen(subject: str) -> Principal:
    return Principal(
        subject=subject,
        username=subject,
        email=None,
        roles=frozenset({"citizen"}),
        client_id="m9-scenario",
    )


def load() -> dict[str, Any]:
    return json.loads(STATE.read_text())


def save(data: dict[str, Any]) -> None:
    STATE.write_text(json.dumps(data, indent=2))


async def anchor_registration(factory, gw, parcel: str) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s:
        await anchoring.request_anchor(s, cfg(), OFFICER, UUID(parcel))
    async with factory() as s:
        async with s.begin():
            current = await anchor_repo.find_anchor_for_parcel(s, UUID(parcel))
            claimed = await anchor_repo.claim(
                s, worker_id="worker:m9-prep", lease_seconds=120, anchor_id=current.id
            )  # type: ignore[union-attr]
        outcome = await anchoring.process_claimed(s, cfg(), gw, claimed, "worker:m9-prep")  # type: ignore[arg-type]
    assert outcome.status == "ANCHORED", outcome


async def deliver_certificate(factory, gw, certificate_id: str, worker: str):  # type: ignore[no-untyped-def]
    async with factory() as s:
        async with s.begin():
            event = await cert_repo.find_ledger_event(s, UUID(certificate_id), "ISSUE")
            claimed = await cert_repo.claim_ledger_event(
                s, worker_id=worker, lease_seconds=120, event_id=event.id
            )  # type: ignore[union-attr]
        if claimed is None:
            return None
        return await certificates.process_claimed_event(s, cfg(), gw, claimed, worker)


async def certified(factory, gw, storage, case: dict[str, str], tag: str) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """Anchor the registration, issue a certificate, give owner and recipient profiles."""
    await anchor_registration(factory, gw, case["parcel"])
    async with factory() as s:
        issued = await certificates.issue_certificate(
            s,
            cfg(),
            gw,
            storage,
            OFFICER,
            UUID(case["parcel"]),
            key=f"m9-scn-{tag}",
            process_now=False,
        )
    delivered = await deliver_certificate(factory, gw, str(issued.certificate.id), "worker:m9-prep")
    assert delivered is not None and delivered.status == "ANCHORED", delivered
    async with factory() as s, s.begin():
        conn = await s.connection()
        owner = await link_owner(conn, case["app"], f"m9-scn-owner-{tag}-{uuid4().hex[:6]}")
        recipient = await add_citizen(
            conn, f"m9-scn-recipient-{tag}-{uuid4().hex[:6]}", "Synthetic Scenario Recipient"
        )
    return {
        "parcel": case["parcel"],
        "owner": owner,
        "recipient": recipient,
        "certificate": str(issued.certificate.id),
        "public": issued.certificate.public_verification_id,
    }


async def request_and_review(factory, case: dict[str, Any]) -> repo.TransferRow:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        ownership = await repo.parcel_ownership(s, UUID(case["parcel"]))
    async with factory() as s:
        requested = await transfers.request_transfer(
            s,
            cfg(),
            citizen(case["owner"]["subject"]),
            parcel_id=UUID(case["parcel"]),
            recipient_code=case["recipient"]["code"],
            expected_ownership_state_ref=ownership.current_state_ref,  # type: ignore[union-attr,arg-type]
            notes=None,
            key=f"m9-scn-req-{uuid4().hex}",
        )
    async with factory() as s:
        return await transfers.start_review(
            s, OFFICER, requested.transfer.id, expected_version=requested.transfer.version
        )


async def approve(factory, gw, storage, t: repo.TransferRow) -> transfers.DecisionResult:  # type: ignore[no-untyped-def]
    async with factory() as s:
        return await transfers.approve_transfer(
            s,
            cfg(),
            gw,
            storage,
            OFFICER,
            t.id,
            expected_version=t.version,
            approval_note=None,
            internal_note=None,
            key=f"m9-scn-apr-{uuid4().hex}",
            process_now=False,
        )


async def deliver_transfer(factory, gw, transfer_id: str, worker: str):  # type: ignore[no-untyped-def]
    async with factory() as s:
        async with s.begin():
            anchor = await repo.find_anchor(s, UUID(transfer_id))
            claimed = await repo.claim_anchor(
                s, worker_id=worker, lease_seconds=120, anchor_id=anchor.id
            )  # type: ignore[union-attr]
        if claimed is None:
            return None
        return await transfers.process_claimed_anchor(s, cfg(), gw, claimed, worker)


async def anchor_of(factory, transfer_id: str) -> repo.TransferAnchorRow:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        return await repo.find_anchor(s, UUID(transfer_id))  # type: ignore[return-value]


async def cert_status(factory, certificate_id: str) -> cert_repo.CertificateRow:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        return await cert_repo.get_certificate(s, UUID(certificate_id))  # type: ignore[return-value]


async def public(factory, gw, storage, public_id: str):  # type: ignore[no-untyped-def]
    async with factory() as s:
        return await public_verification.verify_public(
            s,
            cfg(),
            gw,
            storage,
            lookup_type="PUBLIC_REFERENCE",
            value=public_id,
            client="127.0.0.1",
        )


async def current_owner(factory, parcel: str) -> list[str]:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        ownership = await repo.parcel_ownership(s, UUID(parcel))
    return [str(i.person_id) for i in ownership.current]  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
@pytest.mark.skipif(PHASE != "xfer-outage-prep", reason="phase")
async def test_xfer_outage_prep() -> None:
    name, cases = await new_db_with_cases("m9out", 2)
    engine, factory = factory_for(url_for(name))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        prepared = [
            await certified(factory, gw, storage, c, f"out{i}") for i, c in enumerate(cases)
        ]
        t = await request_and_review(factory, prepared[0])
        decided = await approve(factory, gw, storage, t)
        assert decided.transfer.status == "APPROVED"
        assert decided.decision.registration_check == "MATCH"
        assert (await cert_status(factory, prepared[0]["certificate"])).status == "SUPERSEDED"
        save({"db": name, "cases": prepared, "transfer": str(t.id)})
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "xfer-outage-before", reason="phase")
async def test_xfer_outage_before() -> None:
    state = load()
    case1, case2 = state["cases"]
    engine, factory = factory_for(url_for(state["db"]))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        assert not (await gw.health()).ok
        outcome = await deliver_transfer(factory, gw, state["transfer"], "worker:m9-outage")
        assert outcome is not None and outcome.status == "FAILED_RETRYABLE", outcome
        anchor = await anchor_of(factory, state["transfer"])
        assert anchor.fabric_tx_id is None and anchor.last_error_class is not None
        # PostgreSQL is authoritative: the new owner stays; nothing is rolled back or faked.
        assert await current_owner(factory, case1["parcel"]) == [case1["recipient"]["person"]]
        assert (await cert_status(factory, case1["certificate"])).status == "SUPERSEDED"
        async with factory() as s:
            report = await transfers.verify_transfer(s, cfg(), gw, OFFICER, UUID(state["transfer"]))
        assert report.result == "NOT_ANCHORED"
        async with factory() as s:
            waiting = await transfers.complete_transfer(
                s, cfg(), gw, storage, OFFICER, UUID(state["transfer"])
            )
        assert waiting.status == "WAITING_FOR_TRANSFER_ANCHOR" and waiting.certificate is None
        # A second transfer is requested and approved while the ledger is DOWN.
        t2 = await request_and_review(factory, case2)
        decided = await approve(factory, gw, storage, t2)
        assert decided.transfer.status == "APPROVED"
        assert decided.decision.registration_check == "LEDGER_UNAVAILABLE"
        assert await current_owner(factory, case2["parcel"]) == [case2["recipient"]["person"]]
        save({**state, "transfer2": str(t2.id)})
        print(f"transfer outage classified as {anchor.last_error_class}")
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "xfer-outage-after", reason="phase")
async def test_xfer_outage_after() -> None:
    state = load()
    engine, factory = factory_for(url_for(state["db"]))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        deadline = time.monotonic() + 120
        while not (await gw.health()).ok:
            assert time.monotonic() < deadline, "ledger did not come back within 120 s"
            await asyncio.sleep(3)
        for case, key in zip(state["cases"], ("transfer", "transfer2"), strict=True):
            outcome = None
            for _ in range(10):
                outcome = await deliver_transfer(factory, gw, state[key], "worker:m9-recovery")
                if outcome is not None and outcome.status == "ANCHORED":
                    break
                await asyncio.sleep(3)
            assert outcome is not None and outcome.status == "ANCHORED", outcome
            anchor = await anchor_of(factory, state[key])
            on_ledger = await gw.get_transfer(anchor.anchor_key)
            assert on_ledger is not None and on_ledger.tx_id == anchor.fabric_tx_id
            async with factory() as s:
                done = await transfers.complete_transfer(
                    s, cfg(), gw, storage, OFFICER, UUID(state[key]), process_now=True
                )
            assert done.certificate is not None, done.status
            if done.status != "ISSUED":
                delivered = await deliver_certificate(
                    factory, gw, str(done.certificate.id), "worker:m9-recovery"
                )
                assert delivered is not None and delivered.status == "ANCHORED", delivered
            new = await cert_status(factory, str(done.certificate.id))
            old = await cert_status(factory, case["certificate"])
            assert new.status == "ISSUED" and old.superseded_by_certificate_id == new.id
            assert (
                await public(factory, gw, storage, new.public_verification_id)
            ).result == "VALID"
            old_view = await public(factory, gw, storage, case["public"])
            assert old_view.result == "SUPERSEDED"
            assert old_view.superseded_by == new.certificate_number
            print(f"recovered {key}: tx={anchor.fabric_tx_id} replacement={new.certificate_number}")
    finally:
        await gw.aclose()
        await engine.dispose()
        await asyncio.to_thread(_drop, state["db"])


@pytest.mark.skipif(PHASE != "xfer-crash-before", reason="phase")
async def test_xfer_crash_before() -> None:
    name, cases = await new_db_with_cases("m9crash", 1)
    engine, factory = factory_for(url_for(name))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        case = await certified(factory, gw, storage, cases[0], "crash")
        t = await request_and_review(factory, case)
        assert (await approve(factory, gw, storage, t)).transfer.status == "APPROVED"
        async with factory() as s, s.begin():
            anchor = await repo.find_anchor(s, t.id)
            claimed = await repo.claim_anchor(
                s, worker_id="worker:victim", lease_seconds=5, anchor_id=anchor.id
            )  # type: ignore[union-attr]
            assert claimed is not None
            await repo.update_anchor(
                s, claimed.id, "worker:victim", attempt_count=1, status="SUBMITTED"
            )
            await repo.insert_attempt(
                s,
                anchor=claimed,
                attempt_no=1,
                operation="SUBMIT",
                function="AnchorOwnershipTransfer",
                worker_id="worker:victim",
                correlation_id=None,
            )
        # The REAL submit commits; the process "dies" before writing anything back.
        result = await gw.submit_transfer(claimed.ledger_input)
        save(
            {
                "db": name,
                "case": case,
                "transfer": str(t.id),
                "tx": result.transaction_id,
                "block": result.block_number,
                "key": claimed.anchor_key,
            }
        )
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "xfer-crash-after", reason="phase")
async def test_xfer_crash_after() -> None:
    state = load()
    await asyncio.sleep(6)  # let the dead worker's 5 s lease expire
    env = {
        **os.environ,
        "POSTGRES_DB": state["db"],
        "FABRIC_ENABLED": "true",
        "API_LOG_FORMAT": "console",
    }
    run = await asyncio.to_thread(
        subprocess.run,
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
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        anchor = await anchor_of(factory, state["transfer"])
        assert anchor.status == "ANCHORED", run.stdout[-2000:]
        assert anchor.fabric_tx_id == state["tx"] and anchor.block_number == state["block"]
        async with factory() as s, s.begin():
            attempts = await repo.list_attempts(s, anchor.id)
        outcomes = [(a.attempt_no, a.operation, a.outcome) for a in attempts]
        assert (1, "SUBMIT", "ABANDONED") in outcomes
        assert outcomes[-1][1:] == ("RECONCILE", "FOUND_ON_LEDGER"), outcomes
        assert not any(op == "SUBMIT" and n > 1 for n, op, _ in outcomes)
        on_ledger = await gw.get_transfer(state["key"])
        assert on_ledger is not None and on_ledger.tx_id == state["tx"]
        # The same worker pass then issued the replacement certificate.
        async with factory() as s, s.begin():
            replacements = await cert_repo.find_for_transfer(s, UUID(state["transfer"]))
        assert [c.status for c in replacements] == ["ISSUED"], run.stdout[-2000:]
        view = await public(factory, gw, storage, replacements[0].public_verification_id)
        assert view.result == "VALID"
        old = await public(factory, gw, storage, state["case"]["public"])
        assert old.result == "SUPERSEDED"
        assert old.superseded_by == replacements[0].certificate_number
    finally:
        await gw.aclose()
        await engine.dispose()
        await asyncio.to_thread(_drop, state["db"])
