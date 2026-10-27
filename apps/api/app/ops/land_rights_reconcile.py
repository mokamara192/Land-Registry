"""PR1 ownership <-> PR2 land-rights reconciliation (PR2-M2, ADR-0021 Option A).

    python -m app.ops.land_rights_reconcile [--apply] [--json PATH] [--database-url URL]

Migration 0014 backfilled one OWNERSHIP land right per PR1 ownership interest, and a
trigger keeps the pair in step afterwards. Alembic revisions are not re-run, so this is
the repeatable check:

* default (read-only): counts PR1 interests and linked rights and runs every rights
  invariant of `app.ops.integrity_check.LAND_RIGHTS_CHECKS`. Nothing is written.
* ``--apply``: additionally inserts the linked right for any PR1 interest that has none
  (the same statement as the 0014 backfill, guarded by NOT EXISTS, so a second run adds
  nothing). It never edits, ends or deletes an existing right: a mismatch is reported
  and left for a person to investigate.

Exit code 0 when every invariant holds afterwards, 1 otherwise, 2 on a usage or
connection error. Output: counts and at most five sample references, never names.

PROTOTYPE: synthetic data. A clean run proves internal consistency, not legal validity.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, dataclass, field

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.ops.integrity_check import LAND_RIGHTS_CHECKS

#: Identical in effect to the 0014 backfill; NOT EXISTS makes it idempotent.
INSERT_MISSING_LINKS = """
INSERT INTO land_rights (
    parcel_id, right_type_code, holder_type, person_id, institution_id, status,
    effective_from, effective_to, share_numerator, share_denominator, pr1_interest_type,
    source_ownership_interest_id, origin, created_by_subject, created_at, ended_at,
    ended_by_subject, end_reason)
SELECT o.parcel_id, 'OWNERSHIP',
       CASE WHEN o.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END,
       o.person_id, o.institution_id,
       CASE WHEN o.is_current THEN 'ACTIVE' ELSE 'ENDED' END,
       o.start_date, o.end_date, o.share_numerator, o.share_denominator, o.interest_type,
       o.id, 'PR1_BACKFILL', o.created_by_subject, o.created_at, o.closed_at,
       o.closed_by_subject,
       CASE WHEN o.is_current THEN NULL
            ELSE 'PR1 ownership interest closed (' || COALESCE(o.end_reason, 'UNSPECIFIED') || ')'
       END
  FROM ownership_interests o
 WHERE NOT EXISTS (SELECT 1 FROM land_rights r WHERE r.source_ownership_interest_id = o.id)
 ORDER BY o.created_at, o.id
"""

COUNTS: dict[str, str] = {
    "ownership_interests": "SELECT count(*) FROM ownership_interests",
    "ownership_interests_current": "SELECT count(*) FROM ownership_interests WHERE is_current",
    "linked_ownership_rights": (
        "SELECT count(*) FROM land_rights WHERE source_ownership_interest_id IS NOT NULL"
    ),
    "linked_ownership_rights_active": (
        "SELECT count(*) FROM land_rights "
        "WHERE source_ownership_interest_id IS NOT NULL AND status = 'ACTIVE'"
    ),
    "linked_from_backfill": "SELECT count(*) FROM land_rights WHERE origin = 'PR1_BACKFILL'",
    "linked_from_sync": "SELECT count(*) FROM land_rights WHERE origin = 'PR1_SYNC'",
}


@dataclass
class Finding:
    name: str
    violations: int
    samples: list[str] = field(default_factory=list)


@dataclass
class Reconciliation:
    applied: bool
    inserted: int
    counts: dict[str, int]
    findings: list[Finding]

    @property
    def violations(self) -> int:
        return sum(f.violations for f in self.findings)


async def reconcile(conn: AsyncConnection, *, apply: bool) -> Reconciliation:
    """Run in the caller's transaction; the caller commits (apply) or rolls back."""
    inserted = 0
    if apply:
        inserted = (await conn.execute(text(INSERT_MISSING_LINKS))).rowcount or 0
    counts = {k: int((await conn.execute(text(q))).scalar() or 0) for k, q in COUNTS.items()}
    findings: list[Finding] = []
    for name, _invariant, sql in LAND_RIGHTS_CHECKS:
        rows = sorted(str(r[0]) for r in (await conn.execute(text(sql))).all())
        findings.append(Finding(name, len(rows), rows[:5]))
    return Reconciliation(applied=apply, inserted=inserted, counts=counts, findings=findings)


async def _main(database_url: str, apply: bool, json_path: str | None) -> int:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            if not apply:
                await conn.execute(text("SET TRANSACTION READ ONLY"))
            result = await reconcile(conn, apply=apply)
            if apply:
                await conn.commit()
            else:
                await conn.rollback()
    finally:
        await engine.dispose()

    mode = "apply" if apply else "verify (read-only)"
    print(f"SL-DLRBVP PR1 ownership / land-rights reconciliation - {mode}. PROTOTYPE.")
    for key, value in result.counts.items():
        print(f"  INFO  {key} = {value}")
    print(f"  INFO  missing_links_inserted = {result.inserted}")
    for f in result.findings:
        print(f"  {'PASS' if f.violations == 0 else 'FAIL'}  {f.name}: {f.violations}")
        if f.violations:
            print(f"        samples: {', '.join(f.samples)}")
    failed = sum(1 for f in result.findings if f.violations)
    total = len(result.findings)
    print(f"RECONCILIATION {'PASSED' if failed == 0 else 'FAILED'} - {total - failed}/{total}")
    if json_path:
        payload = {**asdict(result), "violations": result.violations}
        await asyncio.to_thread(_write_json, json_path, payload)
    return 0 if failed == 0 else 1


def _write_json(path: str, payload: dict[str, object]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="insert missing PR1 links")
    parser.add_argument("--json", help="also write the result as JSON to this path")
    parser.add_argument("--database-url", help="SQLAlchemy async URL; defaults to the API's")
    args = parser.parse_args(argv)
    url = args.database_url or get_settings().database_url
    try:
        return asyncio.run(_main(url, args.apply, args.json))
    except Exception as exc:  # connection or SQL failure: never report PASS
        print(f"RECONCILIATION ERROR - {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
