"""PR1-M10 public UNAVAILABLE semantics during a REAL ledger outage (§48).

Driven by `blockchain/scripts/fabric_scenarios.py public-unavailable` (or `m10`): the
host stops the orderer and both peers between phases. Skipped unless `M10_PHASE`
is set. Synthetic data in a scratch database; the PDF goes to the real private bucket.

Phases
  unavail-prep    Fabric UP: one registration anchored and its certificate ISSUED;
                  public verification VALID / MATCH; genuine PDF check MATCH.
  unavail-during  Fabric DOWN: a genuine, ISSUED certificate is reported UNAVAILABLE,
                  never INVALID or VALID; its PDF check is UNAVAILABLE, never MISMATCH;
                  the certificate, its commitment and the registration are unchanged;
                  nothing was written to the certificate history.
  unavail-after   Fabric back: the same certificate is VALID / MATCH again and the
                  genuine PDF matches; a tampered copy is MISMATCH.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from app.blockchain.gateway import FabricAdapterGateway
from app.core.config import get_settings
from app.repositories import certificates as repo
from app.services import anchoring, certificates, public_verification
from app.services.storage import ObjectStorageService, StorageBucket
from sqlalchemy import text

from tests.integration.test_m7_fabric_scenarios import (
    _drop,
    factory_for,
    new_db_with_cases,
    url_for,
)
from tests.integration.test_m8_fabric_scenarios import OFFICER, anchor, deliver, issue

PHASE = os.environ.get("M10_PHASE", "")
STATE = Path(os.environ.get("M10_STATE_FILE", "/test-results/m10-scenario-state.json"))

pytestmark = pytest.mark.skipif(
    not PHASE, reason="driven by blockchain/scripts/fabric_scenarios.py"
)


def cfg():  # type: ignore[no-untyped-def]
    return get_settings().model_copy(
        update={
            "fabric_enabled": True,
            "public_verify_rate_per_minute": 10_000,
            "public_verify_lookup_rate_per_minute": 10_000,
            "public_pdf_check_rate_per_minute": 10_000,
        }
    )


def load() -> dict[str, Any]:
    return json.loads(STATE.read_text())


async def views(factory, gw, storage, state: dict[str, Any], payload: bytes):  # type: ignore[no-untyped-def]
    async with factory() as s:
        view = await public_verification.verify_public(
            s,
            cfg(),
            gw,
            storage,
            lookup_type="PUBLIC_REFERENCE",
            value=state["public"],
            client="127.0.0.1",
        )
    async with factory() as s:
        checked = await public_verification.check_pdf(
            s, cfg(), gw, storage, public_id=state["public"], payload=payload, client="127.0.0.1"
        )
    return view, checked


async def stored_pdf(factory, storage, certificate_id: str) -> bytes:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        row = await repo.get_certificate(s, UUID(certificate_id))
    assert row is not None and row.pdf_object_key is not None
    return await storage.get_object(StorageBucket.CERTIFICATES, row.pdf_object_key)


async def history_count(factory, certificate_id: str) -> int:  # type: ignore[no-untyped-def]
    async with factory() as s, s.begin():
        return int(
            (
                await s.execute(
                    text("SELECT count(*) FROM certificate_events WHERE certificate_id = :c"),
                    {"c": certificate_id},
                )
            ).scalar()
        )


@pytest.mark.skipif(PHASE != "unavail-prep", reason="phase")
async def test_unavail_prep() -> None:
    name, cases = await new_db_with_cases("m10unv", 1)
    engine, factory = factory_for(url_for(name))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        parcel = cases[0]["parcel"]
        await anchor(factory, gw, parcel)
        c = (await issue(factory, gw, storage, parcel, "m10-unavailable")).certificate
        assert (await deliver(factory, gw, str(c.id), "worker:m10-prep")).status == "ANCHORED"
        state = {"db": name, "parcel": parcel, "certificate": str(c.id), "public": ""}
        async with factory() as s, s.begin():
            row = await repo.get_certificate(s, c.id)
        assert row is not None and row.status == "ISSUED"
        state["public"] = row.public_verification_id
        pdf = await stored_pdf(factory, storage, state["certificate"])
        view, checked = await views(factory, gw, storage, state, pdf)
        assert view.result == "VALID" and view.integrity == "MATCH"
        assert checked.result == "MATCH"
        state["historyBefore"] = await history_count(factory, state["certificate"])
        await asyncio.to_thread(STATE.write_text, json.dumps(state, indent=2))
        print(f"M10 unavailable prep: certificate={row.certificate_number} VALID/MATCH")
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "unavail-during", reason="phase")
async def test_unavail_during() -> None:
    state = load()
    engine, factory = factory_for(url_for(state["db"]))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        assert not (await gw.health()).ok
        pdf = await stored_pdf(factory, storage, state["certificate"])
        view, checked = await views(factory, gw, storage, state, pdf)
        # A genuine certificate that cannot be confirmed is never called INVALID.
        assert view.result == "UNAVAILABLE", view.result
        assert view.integrity == "UNAVAILABLE"
        assert "cannot be confirmed" in view.message
        assert view.certificate_number is not None and "*" in (view.owner_name or "*")
        assert checked.result == "UNAVAILABLE", checked.result
        tampered = pdf[:-2] + b"\n\n"
        _, tamper_check = await views(factory, gw, storage, state, tampered)
        assert tamper_check.result == "UNAVAILABLE", tamper_check.result
        async with factory() as s:
            report = await anchoring.verify_parcel(
                s, cfg(), gw, OFFICER, UUID(state["parcel"]), record_audit=False
            )
        assert report.result == "LEDGER_UNAVAILABLE"
        async with factory() as s, s.begin():
            row = await repo.get_certificate(s, UUID(state["certificate"]))
            event = await repo.find_ledger_event(s, UUID(state["certificate"]), "ISSUE")
        assert row is not None and row.status == "ISSUED"
        assert event is not None and event.status == "ANCHORED"
        assert await history_count(factory, state["certificate"]) == state["historyBefore"]
        async with factory() as s:
            internal = await certificates.verify_certificate(
                s, cfg(), gw, storage, row, principal=None, record_audit=False
            )
        assert internal.result == "LEDGER_UNAVAILABLE" and internal.public_status == "UNAVAILABLE"
        print("M10 unavailable during outage: public=UNAVAILABLE pdf=UNAVAILABLE status=ISSUED")
    finally:
        await gw.aclose()
        await engine.dispose()


@pytest.mark.skipif(PHASE != "unavail-after", reason="phase")
async def test_unavail_after() -> None:
    state = load()
    engine, factory = factory_for(url_for(state["db"]))
    gw, storage = FabricAdapterGateway(cfg()), ObjectStorageService(cfg())
    try:
        assert (await gw.health()).ok
        pdf = await stored_pdf(factory, storage, state["certificate"])
        view, checked = await views(factory, gw, storage, state, pdf)
        assert view.result == "VALID" and view.integrity == "MATCH"
        assert checked.result == "MATCH"
        _, tamper_check = await views(factory, gw, storage, state, pdf[:-2] + b"\n\n")
        assert tamper_check.result == "MISMATCH"
        assert await history_count(factory, state["certificate"]) == state["historyBefore"]
        print("M10 unavailable after recovery: public=VALID/MATCH pdf=MATCH tampered=MISMATCH")
    finally:
        await gw.aclose()
        await engine.dispose()
    # The scratch database is disposable; the ledger anchors it created stay (append-only).
    await asyncio.to_thread(_drop, state["db"])
