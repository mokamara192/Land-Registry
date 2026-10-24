"""PR1-M8 certificate outage and restart scenarios against the REAL Fabric network.

Driven by `blockchain/scripts/fabric_scenarios.py certificate-outage|certificate-restart|m8`
(the host stops and starts containers between phases); skipped unless `M8_PHASE`
is set. State passes between phases in a JSON file under /test-results. All data
is synthetic, in a scratch database; certificate PDFs go to the real private bucket.

Phases
  cert-outage-prep    Fabric UP: two registrations anchored; case 1's certificate is
                      prepared (PDF stored, PENDING_ANCHOR).
  cert-outage-before  Fabric DOWN: delivering case 1 fails retryably, it stays
                      PENDING_ANCHOR, is publicly INVALID, the registration is intact;
                      a new issuance request for case 2 is refused (its registration
                      cannot be verified) and creates nothing.
  cert-outage-after   Fabric back: case 1 is delivered -> ISSUED -> public VALID; case 2
                      is now issued and VALID.
  cert-crash-before   a worker records SUBMITTED, really submits IssueCertificate, and
                      "dies" before recording the outcome.
  cert-crash-after    a NEW worker process (`python -m app.workers.anchor_worker --once`)
                      reconciles from the ledger: ISSUED with the same tx, no second write.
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
from app.repositories import anchoring as anchor_repo
from app.repositories import certificates as repo
from app.services import anchoring, certificates, public_verification
from app.services.storage import ObjectStorageService
from sqlalchemy import text

from tests.integration.test_m7_fabric_scenarios import (
    _drop,
    factory_for,
    new_db_with_cases,
    url_for,
)

PHASE = os.environ.get("M8_PHASE", "")
STATE = Path(os.environ.get("M8_STATE_FILE", "/test-results/m8-scenario-state.json"))
OFFICER = Principal(
    subject="m8-scenario-officer",
    username="m8-scenario-officer",
    email=None,
    roles=frozenset({"land_officer"}),
    client_id="m8-scenario",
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


def load() -> dict[str, Any]:
    return json.loads(STATE.read_text())


def save(data: dict[str, Any]) -> None:
    STATE.write_text(json.dumps(data, indent=2))


async def anchor(factory, gw, parcel: str) -> None:  # type: ignore[no-untyped-def]
    async with factory() as s:
        await anchoring.request_anchor(s, cfg(), OFFICER, UUID(parcel))
    async with factory() as s:
        async with s.begin():
            current = await anchor_repo.find_anchor_for_parcel(s, UUID(parcel))
            claimed = await anchor_repo.claim(
                s, worker_id="worker:m8-prep", lease_seconds=120, anchor_id=current.id
            )  # type: ignore[union-attr]
        outcome = await anchoring.process_claimed(s, cfg(), gw, claimed, "worker:m8-prep")  # type: ignore[arg-type]
    assert outcome.status == "ANCHORED", outcome


async def issue(factory, gw, storage, parcel: str, key: str) -> certificates.IssueResult:  # type: ignore[no-untyped-def]
    async with factory() as s:
        return await certificates.issue_certificate(
            s, cfg(), gw, storage, OFFICER, UUID(parcel), key=key, process_now=False
        )


async def deliver(factory, gw, certificate_id: str, worker: str):  # type: ignore[no-untyped-def]
    async with factory() as s:
        async with s.begin():
            event = await repo.find_ledger_event(s, UUID(certificate_id), "ISSUE")
            claimed = await repo.claim_ledger_event(
                s, worker_id=worker, lease_seconds=120, event_id=event.id
            )  # type: ignore[union-attr]
        if claimed is None:
            return None
        return await certificates.process_claimed_event(s, cfg(), gw, claimed, worker)


async def public(factory, gw, storage, public_id: str) -> str:  # type: ignore[no-untyped-def]
    async with factory() as s:
        view = await public_verification.verify_public(
            s,
            cfg(),
            gw,
            storage,
            lookup_type="PUBLIC_REFERENCE",
            value=public_id,
            client="127.0.0.1",
        )
    return view.result


async def status_of(factory, certificate_id: str) -> str:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        c = await repo.get_certificate(s, UUID(certificate_id))
    return c.status  # type: ignore[union-attr]


# ---------------------------------------------------------------------------
@pytest.mark.skipif(PHASE != "cert-outage-prep", reason="phase")
async def test_cert_outage_prep() -> None:
    name, cases = await new_db_with_cases("m8out", 2)
    engine, factory = factory_for(url_for(name))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        for case in cases:
            await anchor(factory, gw, case["parcel"])
        c = (await issue(factory, gw, storage, cases[0]["parcel"], "m8-outage-key-1")).certificate
        assert c.status == "PENDING_ANCHOR"
        save(
            {
                "db": name,
                "cases": cases,
                "certificate": str(c.id),
                "public": c.public_verification_id,
            }
        )
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "cert-outage-before", reason="phase")
async def test_cert_outage_before() -> None:
    state = load()
    engine, factory = factory_for(url_for(state["db"]))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        assert not (await gw.health()).ok
        outcome = await deliver(factory, gw, state["certificate"], "worker:m8-outage")
        assert outcome is not None and outcome.status == "FAILED_RETRYABLE", outcome
        assert await status_of(factory, state["certificate"]) == "PENDING_ANCHOR"
        assert await public(factory, gw, storage, state["public"]) == "INVALID"
        async with factory() as s, s.begin():
            event = await repo.find_ledger_event(s, UUID(state["certificate"]), "ISSUE")
            parcels = (
                await s.execute(
                    text(
                        "SELECT status, ledger_status FROM parcels WHERE id IN (CAST(:a AS uuid), CAST(:b AS uuid))"
                    ),
                    {"a": state["cases"][0]["parcel"], "b": state["cases"][1]["parcel"]},
                )
            ).all()
        assert (
            event is not None and event.fabric_tx_id is None and event.last_error_class is not None
        )
        assert all(tuple(p) == ("REGISTERED", "ANCHORED") for p in parcels)
        with pytest.raises(certificates.CertificateError) as exc:
            await issue(factory, gw, storage, state["cases"][1]["parcel"], "m8-outage-key-2")
        assert "registration_verification_ledger_unavailable" in exc.value.details["problems"]
        async with factory() as s, s.begin():
            assert await repo.list_for_parcel(s, UUID(state["cases"][1]["parcel"])) == []
        print(f"certificate outage classified as {event.last_error_class}")
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "cert-outage-after", reason="phase")
async def test_cert_outage_after() -> None:
    state = load()
    engine, factory = factory_for(url_for(state["db"]))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        deadline = time.monotonic() + 120
        while not (await gw.health()).ok:
            assert time.monotonic() < deadline, "ledger did not come back within 120 s"
            await asyncio.sleep(3)
        outcome = None
        for _ in range(10):
            outcome = await deliver(factory, gw, state["certificate"], "worker:m8-recovery")
            if outcome is not None and outcome.status == "ANCHORED":
                break
            await asyncio.sleep(3)
        assert outcome is not None and outcome.status == "ANCHORED", outcome
        assert await status_of(factory, state["certificate"]) == "ISSUED"
        assert await public(factory, gw, storage, state["public"]) == "VALID"
        second = (
            await issue(factory, gw, storage, state["cases"][1]["parcel"], "m8-outage-key-3")
        ).certificate
        assert (
            await deliver(factory, gw, str(second.id), "worker:m8-recovery")
        ).status == "ANCHORED"  # type: ignore[union-attr]
        assert await public(factory, gw, storage, second.public_verification_id) == "VALID"
    finally:
        await gw.aclose()
        await engine.dispose()
        await asyncio.to_thread(_drop, state["db"])


@pytest.mark.skipif(PHASE != "cert-crash-before", reason="phase")
async def test_cert_crash_before() -> None:
    name, cases = await new_db_with_cases("m8crash", 1)
    engine, factory = factory_for(url_for(name))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        await anchor(factory, gw, cases[0]["parcel"])
        c = (await issue(factory, gw, storage, cases[0]["parcel"], "m8-crash-key-1")).certificate
        async with factory() as s, s.begin():
            event = await repo.find_ledger_event(s, c.id, "ISSUE")
            claimed = await repo.claim_ledger_event(
                s, worker_id="worker:victim", lease_seconds=5, event_id=event.id
            )  # type: ignore[union-attr]
            assert claimed is not None
            await repo.update_ledger_event(
                s, claimed.id, "worker:victim", attempt_count=1, status="SUBMITTED"
            )
            await repo.insert_attempt(
                s,
                event=claimed,
                attempt_no=1,
                operation="SUBMIT",
                function="IssueCertificate",
                worker_id="worker:victim",
                correlation_id=None,
            )
        # The REAL submit commits; the process "dies" before writing anything back.
        result = await gw.submit_certificate("IssueCertificate", claimed.ledger_input)
        save(
            {
                "db": name,
                "certificate": str(c.id),
                "public": c.public_verification_id,
                "tx": result.transaction_id,
                "block": result.block_number,
                "key": claimed.ledger_key,
            }
        )
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "cert-crash-after", reason="phase")
async def test_cert_crash_after() -> None:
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
        assert await status_of(factory, state["certificate"]) == "ISSUED", run.stdout[-2000:]
        async with factory() as s, s.begin():
            event = await repo.find_ledger_event(s, UUID(state["certificate"]), "ISSUE")
            attempts = await repo.list_attempts(s, event.id)  # type: ignore[union-attr]
        assert (
            event is not None
            and event.fabric_tx_id == state["tx"]
            and event.block_number == state["block"]
        )
        outcomes = [(a.attempt_no, a.operation, a.outcome) for a in attempts]
        assert (1, "SUBMIT", "ABANDONED") in outcomes and outcomes[-1][1:] == (
            "RECONCILE",
            "FOUND_ON_LEDGER",
        )
        assert not any(op == "SUBMIT" and n > 1 for n, op, _ in outcomes)
        hist = await gw.certificate_history(state["key"])
        assert len(hist) == 1 and len(hist[0]["keyHistory"]) == 1
        assert await public(factory, gw, storage, state["public"]) == "VALID"
    finally:
        await gw.aclose()
        await engine.dispose()
        await asyncio.to_thread(_drop, state["db"])
