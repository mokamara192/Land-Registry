"""Release blockchain consistency scan (PR1-M10 §55).

    python -m app.ops.ledger_scan [--json PATH] [--limit N]

Verifies every anchored record in PostgreSQL against the live Fabric ledger,
using the same service-level verifiers as the API (no duplicated logic):

* registrations  - `anchoring.verify_parcel`
* certificates   - `certificates.verify_certificate` (stored PDF bytes too)
* transfers      - `transfers.verify_transfer`

All with ``record_audit=False``, so a clean scan writes nothing. A MISMATCH is
still recorded in the record's own history by those verifiers, by design: a
real integrity failure must never go unrecorded.

Totals are reported per type as MATCH / MISMATCH / LEDGER_UNAVAILABLE /
ANCHOR_NOT_FOUND / NOT_ANCHORED (plus REVOKED and SUPERSEDED for certificates,
whose individual integrity checks must still all hold). Exit code 0 when no
record is MISMATCH or ANCHOR_NOT_FOUND and the ledger was reachable, 1
otherwise, 2 on a usage or connection error.

PROTOTYPE: development Fabric network, synthetic data, hash-only anchors.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text

from app.blockchain.gateway import get_gateway
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db import session as db
from app.repositories import certificates as cert_repo
from app.services import anchoring, certificates, transfers
from app.services.storage import init_object_storage

SYSTEM = anchoring.SYSTEM_WORKER
#: Results that make the release candidate fail the scan.
FAILING = {
    "MISMATCH",
    "ANCHOR_NOT_FOUND",
    "LEDGER_UNAVAILABLE",
    "ARTEFACT_UNAVAILABLE",
    "CHECKS_FAILED",
}


@dataclass
class Section:
    totals: Counter[str] = field(default_factory=Counter)
    problems: list[dict[str, Any]] = field(default_factory=list)

    def add(self, result: str, ref: str, detail: str = "") -> None:
        self.totals[result] += 1
        if result in FAILING and len(self.problems) < 20:
            self.problems.append({"ref": ref, "result": result, "detail": detail[:200]})


async def _ids(sql: str, limit: int | None) -> list[UUID]:
    async with db.session_factory()() as session, session.begin():
        rows = await session.execute(text(sql + (f" LIMIT {int(limit)}" if limit else "")))
        return [r[0] for r in rows.all()]


async def scan(limit: int | None) -> dict[str, Section]:
    settings = get_settings()
    gateway = get_gateway(settings)
    storage = init_object_storage(settings)
    out = {"registrations": Section(), "certificates": Section(), "transfers": Section()}

    parcels = await _ids(
        "SELECT p.id FROM parcels p WHERE p.status = 'REGISTERED' ORDER BY p.registered_at, p.id",
        limit,
    )
    for parcel_id in parcels:
        async with db.session_factory()() as s:
            report = await anchoring.verify_parcel(
                s, settings, gateway, SYSTEM, parcel_id, record_audit=False
            )
        out["registrations"].add(report.result, report.parcel_ref, report.detail)

    certs = await _ids(
        "SELECT c.id FROM certificates c WHERE c.status IN "
        "('ISSUED', 'REVOKED', 'SUPERSEDED', 'PENDING_ANCHOR') ORDER BY c.created_at, c.id",
        limit,
    )
    for certificate_id in certs:
        async with db.session_factory()() as s:
            async with s.begin():
                row = await cert_repo.get_certificate(s, certificate_id)
            assert row is not None
            v = await certificates.verify_certificate(
                s, settings, gateway, storage, row, principal=None, record_audit=False
            )
        result = v.result
        # REVOKED / SUPERSEDED are lifecycle answers; their stored artefact and ledger
        # commitment must still be intact.
        if result in ("REVOKED", "SUPERSEDED") and any(x is False for x in v.checks.values()):
            result = "CHECKS_FAILED"
        detail = v.detail
        if result == "CHECKS_FAILED":
            detail = "failed: " + ", ".join(sorted(k for k, x in v.checks.items() if x is False))
        out["certificates"].add(result, row.certificate_number, detail)

    transfer_ids = await _ids(
        "SELECT t.id FROM ownership_transfers t WHERE t.status = 'APPROVED' "
        "ORDER BY t.approved_at, t.id",
        limit,
    )
    for transfer_id in transfer_ids:
        async with db.session_factory()() as s:
            report = await transfers.verify_transfer(
                s, settings, gateway, SYSTEM, transfer_id, record_audit=False
            )
        out["transfers"].add(report.result, str(report.anchor_key or transfer_id), report.detail)
    close = getattr(gateway, "aclose", None)
    if close is not None:
        await close()
    return out


async def _main(json_path: str | None, limit: int | None) -> int:
    settings = get_settings()
    configure_logging(level="WARNING", log_format=settings.api_log_format)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    db.init_engine(settings)
    started = datetime.now(UTC)
    try:
        sections = await scan(limit)
    finally:
        await db.dispose_engine()
    elapsed = (datetime.now(UTC) - started).total_seconds()

    print("SL-DLRBVP release ledger consistency scan (PR1-M10). PROTOTYPE, synthetic data.")
    print(
        f"fabric_enabled={settings.fabric_enabled} channel={settings.fabric_channel} "
        f"chaincode={settings.fabric_chaincode} elapsed_s={elapsed:.1f}"
    )
    failed = 0
    for name, section in sections.items():
        totals = ", ".join(f"{k}={v}" for k, v in sorted(section.totals.items())) or "none"
        bad = sum(v for k, v in section.totals.items() if k in FAILING)
        failed += bad
        print(f"  {'PASS' if bad == 0 else 'FAIL'}  {name}: {totals}")
        for problem in section.problems:
            print(f"        {problem['result']} {problem['ref']}: {problem['detail']}")
    print(f"LEDGER SCAN {'PASSED' if failed == 0 else 'FAILED'} - {failed} failing record(s)")
    if json_path:
        payload = {
            "checkedAt": started.isoformat(timespec="seconds"),
            "elapsedSeconds": round(elapsed, 1),
            "sections": {
                k: {"totals": dict(v.totals), "problems": v.problems} for k, v in sections.items()
            },
            "failing": failed,
        }
        await asyncio.to_thread(_write_json, json_path, payload)
    return 0 if failed == 0 else 1


def _write_json(json_path: str, payload: dict[str, Any]) -> None:
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", help="also write the totals as JSON to this path")
    parser.add_argument("--limit", type=int, help="at most N records of each type (smoke runs)")
    args = parser.parse_args(argv)
    if not get_settings().fabric_enabled:
        print("LEDGER SCAN ERROR - FABRIC_ENABLED is false; nothing can be verified.")
        return 2
    try:
        return asyncio.run(_main(args.json, args.limit))
    except Exception as exc:
        print(f"LEDGER SCAN ERROR - {type(exc).__name__}: {str(exc)[:200]}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
