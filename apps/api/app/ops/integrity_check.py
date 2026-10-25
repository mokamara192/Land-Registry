"""Release data-integrity check: impossible states in the registry (PR1-M10 §54).

    python -m app.ops.integrity_check [--json PATH] [--database-url URL]

Every check is one read-only SQL query that returns the rows violating an
invariant. The database already enforces most of these with constraints and
triggers; this tool proves the *combined* state is coherent across tables,
which no single constraint can (for example "an ISSUED certificate represents
the parcel's current ownership state").

Exit code 0 when no check finds a violation, 1 otherwise, 2 on a usage or
connection error. Output lists counts and at most five sample ids per check:
ids and references only, never personal data.

PROTOTYPE: synthetic data. A clean run proves internal consistency of the
prototype records, not legal validity of anything. LEGAL VALIDATION REQUIRED.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings

#: (name, invariant, query). Each query selects one text column `ref` per
#: violating row; an empty result means the invariant holds.
CHECKS: tuple[tuple[str, str, str], ...] = (
    (
        "registered_parcel_without_current_owner",
        "Every REGISTERED parcel has at least one current ownership interest.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
         WHERE p.status = 'REGISTERED'
           AND NOT EXISTS (SELECT 1 FROM ownership_interests o
                            WHERE o.parcel_id = p.id AND o.is_current)
        """,
    ),
    (
        "registered_parcel_without_approved_decision",
        "Every REGISTERED parcel was registered by exactly one APPROVED registration decision.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
         WHERE p.status = 'REGISTERED'
           AND (SELECT count(*) FROM registration_decisions d
                 WHERE d.parcel_id = p.id AND d.decision = 'APPROVED') <> 1
        """,
    ),
    (
        "more_than_one_current_sole_owner",
        "A parcel has at most one current FREEHOLD_SOLE interest.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          JOIN ownership_interests o ON o.parcel_id = p.id
                                    AND o.is_current AND o.interest_type = 'FREEHOLD_SOLE'
         GROUP BY p.parcel_ref HAVING count(*) > 1
        """,
    ),
    (
        "current_shares_exceed_whole",
        "Current ownership shares of a parcel never add up to more than the whole.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          JOIN ownership_interests o ON o.parcel_id = p.id AND o.is_current
         GROUP BY p.parcel_ref
        HAVING sum(o.share_numerator::numeric / o.share_denominator) > 1.000001
        """,
    ),
    (
        "ended_interest_marked_current",
        "A current interest carries no end date, close time or closing transfer.",
        """
        SELECT o.id::text AS ref FROM ownership_interests o
         WHERE o.is_current
           AND (o.end_date IS NOT NULL OR o.closed_at IS NOT NULL
                OR o.closed_by_transfer_id IS NOT NULL)
        """,
    ),
    (
        "interest_without_history",
        "Every ownership interest has at least one ownership_history row.",
        """
        SELECT o.id::text AS ref FROM ownership_interests o
         WHERE NOT EXISTS (SELECT 1 FROM ownership_history h
                            WHERE h.ownership_interest_id = o.id)
        """,
    ),
    (
        "certificate_without_artefact_hash",
        "Every certificate past PREPARING has a stored PDF object and its SHA-256.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status IN ('PENDING_ANCHOR', 'ISSUED', 'REVOKED', 'SUPERSEDED')
           AND (c.pdf_sha256 IS NULL OR c.pdf_object_key IS NULL OR c.pdf_size_bytes IS NULL)
        """,
    ),
    (
        "issued_certificate_without_anchored_commitment",
        "An ISSUED (VALID) certificate has an ANCHORED ledger ISSUE commitment.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED')
           AND NOT EXISTS (SELECT 1 FROM certificate_ledger_events e
                            WHERE e.certificate_id = c.id AND e.event_kind = 'ISSUE'
                              AND e.status = 'ANCHORED')
        """,
    ),
    (
        "issued_certificate_on_unanchored_registration",
        "A certificate is only ever issued on an ANCHORED registration.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
          JOIN registration_anchors a ON a.id = c.registration_anchor_id
         WHERE c.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED') AND a.status <> 'ANCHORED'
        """,
    ),
    (
        "certificate_on_unregistered_parcel",
        "Certificates exist only for REGISTERED parcels.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
          JOIN parcels p ON p.id = c.parcel_id
         WHERE p.status <> 'REGISTERED'
        """,
    ),
    (
        "more_than_one_live_certificate",
        "A parcel has at most one live (PREPARING/PENDING_ANCHOR/ISSUED) certificate.",
        """
        SELECT p.parcel_ref AS ref FROM certificates c JOIN parcels p ON p.id = c.parcel_id
         WHERE c.status IN ('PREPARING', 'PENDING_ANCHOR', 'ISSUED')
         GROUP BY p.parcel_ref HAVING count(*) > 1
        """,
    ),
    (
        "issued_certificate_not_current_ownership",
        "An ISSUED certificate represents the parcel's CURRENT ownership state.",
        """
        WITH state AS (
            SELECT p.id AS parcel_id,
                   COALESCE(
                       (SELECT t.to_ownership_state_ref FROM ownership_transfers t
                         WHERE t.parcel_id = p.id AND t.status = 'APPROVED'
                         ORDER BY t.approved_at DESC, t.id DESC LIMIT 1),
                       (SELECT 'osr:v1:' || d.id::text FROM registration_decisions d
                         WHERE d.parcel_id = p.id AND d.decision = 'APPROVED')
                   ) AS current_ref
              FROM parcels p WHERE p.status = 'REGISTERED'
        )
        SELECT c.certificate_number AS ref FROM certificates c
          JOIN state s ON s.parcel_id = c.parcel_id
         WHERE c.status = 'ISSUED' AND c.ownership_state_ref IS DISTINCT FROM s.current_ref
        """,
    ),
    (
        "superseded_certificate_without_approved_transfer",
        "A SUPERSEDED certificate was superseded by an APPROVED transfer naming it.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status = 'SUPERSEDED'
           AND NOT EXISTS (SELECT 1 FROM ownership_transfers t
                            WHERE t.superseded_certificate_id = c.id AND t.status = 'APPROVED')
        """,
    ),
    (
        "transfer_left_previous_certificate_live",
        "An APPROVED transfer leaves the certificate it superseded SUPERSEDED.",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
          JOIN certificates c ON c.id = t.superseded_certificate_id
         WHERE t.status = 'APPROVED' AND c.status <> 'SUPERSEDED'
        """,
    ),
    (
        "replacement_link_inconsistent",
        "A replacement certificate and the certificate it supersedes point at each other.",
        """
        SELECT n.certificate_number AS ref FROM certificates n
          JOIN certificates o ON o.id = n.supersedes_certificate_id
         WHERE n.status IN ('ISSUED', 'REVOKED', 'SUPERSEDED')
           AND o.superseded_by_certificate_id IS DISTINCT FROM n.id
        """,
    ),
    (
        "approved_transfer_without_new_ownership",
        "An APPROVED transfer opened the transferee's interest, sourced from that transfer.",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
          LEFT JOIN ownership_interests n ON n.id = t.to_interest_id
         WHERE t.status = 'APPROVED'
           AND (n.id IS NULL OR n.transfer_id IS DISTINCT FROM t.id
                OR n.person_id IS DISTINCT FROM t.to_person_id OR n.parcel_id <> t.parcel_id)
        """,
    ),
    (
        "approved_transfer_previous_interest_still_open",
        "An APPROVED transfer closed the transferor's interest historically (closed by it).",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
          JOIN ownership_interests f ON f.id = t.from_interest_id
         WHERE t.status = 'APPROVED'
           AND (f.is_current OR f.closed_by_transfer_id IS DISTINCT FROM t.id
                OR f.end_reason IS DISTINCT FROM 'TRANSFER')
        """,
    ),
    (
        "current_owner_differs_from_latest_transfer",
        "After the latest APPROVED transfer of a parcel, its transferee interest is current.",
        """
        SELECT t.transfer_ref AS ref
          FROM (SELECT DISTINCT ON (parcel_id) * FROM ownership_transfers
                 WHERE status = 'APPROVED' ORDER BY parcel_id, approved_at DESC, id DESC) t
          JOIN ownership_interests n ON n.id = t.to_interest_id
         WHERE NOT n.is_current
        """,
    ),
    (
        "approved_transfer_without_anchor_record",
        "Every APPROVED transfer has a transfer anchor (its ledger delivery record).",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
         WHERE t.status = 'APPROVED'
           AND NOT EXISTS (SELECT 1 FROM transfer_anchors a WHERE a.transfer_id = t.id)
        """,
    ),
    (
        "parcel_ledger_status_disagrees_with_anchor",
        "parcels.ledger_status mirrors its registration anchor status.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
          JOIN registration_anchors a ON a.parcel_id = p.id
         WHERE p.ledger_status IS DISTINCT FROM a.status
        """,
    ),
    (
        "anchored_registration_without_attempt",
        "An ANCHORED registration has at least one recorded ledger attempt.",
        """
        SELECT a.anchor_key AS ref FROM registration_anchors a
         WHERE a.status = 'ANCHORED'
           AND NOT EXISTS (SELECT 1 FROM blockchain_transactions b WHERE b.anchor_id = a.id)
        """,
    ),
    (
        "anchored_certificate_commitment_without_attempt",
        "An ANCHORED certificate commitment has at least one recorded ledger attempt.",
        """
        SELECT e.ledger_key || ':' || e.event_kind AS ref FROM certificate_ledger_events e
         WHERE e.status = 'ANCHORED'
           AND NOT EXISTS (SELECT 1 FROM blockchain_transactions b
                            WHERE b.certificate_event_id = e.id)
        """,
    ),
    (
        "anchored_transfer_without_attempt",
        "An ANCHORED transfer anchor has at least one recorded ledger attempt.",
        """
        SELECT a.anchor_key AS ref FROM transfer_anchors a
         WHERE a.status = 'ANCHORED'
           AND NOT EXISTS (SELECT 1 FROM blockchain_transactions b
                            WHERE b.transfer_anchor_id = a.id)
        """,
    ),
    (
        "attempt_with_wrong_subject_count",
        "Every ledger attempt belongs to exactly one subject.",
        """
        SELECT b.id::text AS ref FROM blockchain_transactions b
         WHERE num_nonnulls(b.anchor_id, b.certificate_event_id, b.transfer_anchor_id) <> 1
        """,
    ),
    (
        "registered_application_without_parcel",
        "A REGISTERED application links the parcel its approved decision created.",
        """
        SELECT a.reference_no AS ref FROM registration_applications a
          LEFT JOIN registration_decisions d ON d.application_id = a.id AND d.decision = 'APPROVED'
         WHERE a.status = 'REGISTERED'
           AND (d.id IS NULL OR a.registered_parcel_id IS DISTINCT FROM d.parcel_id)
        """,
    ),
    (
        "invalid_or_empty_registered_geometry",
        "Every REGISTERED parcel geometry is valid, non-empty EPSG:4326.",
        """
        SELECT p.parcel_ref AS ref FROM parcels p
         WHERE p.status = 'REGISTERED'
           AND (NOT ST_IsValid(p.geometry) OR ST_IsEmpty(p.geometry) OR ST_SRID(p.geometry) <> 4326)
        """,
    ),
    (
        "overlapping_registered_parcels",
        "No two REGISTERED parcels share interior area (touching is allowed).",
        """
        SELECT a.parcel_ref || ' x ' || b.parcel_ref AS ref
          FROM parcels a JOIN parcels b
            ON a.id < b.id AND a.geometry && b.geometry
         WHERE a.status = 'REGISTERED' AND b.status = 'REGISTERED'
           AND ST_Relate(a.geometry, b.geometry, 'T********')
        """,
    ),
    (
        "api_registration_without_audit",
        "Every API-made registration has its REGISTRATION_APPROVED audit event.",
        """
        SELECT a.reference_no AS ref FROM registration_applications a
          JOIN parcels p ON p.id = a.registered_parcel_id
         WHERE a.status = 'REGISTERED' AND p.data_origin <> 'SYNTHETIC_SEED'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.action = 'REGISTRATION_APPROVED'
                              AND e.application_id = a.id AND e.outcome = 'SUCCESS')
        """,
    ),
    (
        "approved_transfer_without_audit",
        "Every APPROVED transfer has its TRANSFER_APPROVED audit event.",
        """
        SELECT t.transfer_ref AS ref FROM ownership_transfers t
         WHERE t.status = 'APPROVED'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.action = 'TRANSFER_APPROVED' AND e.resource_id = t.id
                              AND e.outcome = 'SUCCESS')
        """,
    ),
    (
        "revoked_certificate_without_audit",
        "Every REVOKED certificate has its CERTIFICATE_REVOKED audit event.",
        """
        SELECT c.certificate_number AS ref FROM certificates c
         WHERE c.status = 'REVOKED'
           AND NOT EXISTS (SELECT 1 FROM audit_events e
                            WHERE e.action = 'CERTIFICATE_REVOKED' AND e.resource_id = c.id)
        """,
    ),
)

#: Counts reported for context (not checks).
SUMMARY_QUERIES: dict[str, str] = {
    "parcels_registered": "SELECT count(*) FROM parcels WHERE status = 'REGISTERED'",
    "ownership_interests_current": "SELECT count(*) FROM ownership_interests WHERE is_current",
    "ownership_interests_closed": "SELECT count(*) FROM ownership_interests WHERE NOT is_current",
    "ownership_history_rows": "SELECT count(*) FROM ownership_history",
    "registration_anchors_anchored": (
        "SELECT count(*) FROM registration_anchors WHERE status = 'ANCHORED'"
    ),
    "certificates_issued": "SELECT count(*) FROM certificates WHERE status = 'ISSUED'",
    "certificates_revoked": "SELECT count(*) FROM certificates WHERE status = 'REVOKED'",
    "certificates_superseded": "SELECT count(*) FROM certificates WHERE status = 'SUPERSEDED'",
    "transfers_approved": "SELECT count(*) FROM ownership_transfers WHERE status = 'APPROVED'",
    "transfer_anchors_anchored": "SELECT count(*) FROM transfer_anchors WHERE status = 'ANCHORED'",
    "blockchain_attempts": "SELECT count(*) FROM blockchain_transactions",
    "audit_events": "SELECT count(*) FROM audit_events",
}


@dataclass
class CheckResult:
    name: str
    invariant: str
    violations: int
    samples: list[str] = field(default_factory=list)


@dataclass
class Report:
    checked_at: str
    schema_revision: str | None
    checks: list[CheckResult]
    summary: dict[str, int]

    @property
    def violations(self) -> int:
        return sum(c.violations for c in self.checks)


async def run_checks(conn: AsyncConnection) -> Report:
    revision = (await conn.execute(text("SELECT version_num FROM alembic_version"))).scalar()
    results: list[CheckResult] = []
    for name, invariant, sql in CHECKS:
        rows = [str(r[0]) for r in (await conn.execute(text(sql))).all()]
        results.append(CheckResult(name, invariant, len(rows), sorted(rows)[:5]))
    summary = {
        k: int((await conn.execute(text(q))).scalar() or 0) for k, q in SUMMARY_QUERIES.items()
    }
    return Report(
        checked_at=datetime.now(UTC).isoformat(timespec="seconds"),
        schema_revision=revision,
        checks=results,
        summary=summary,
    )


def _write_json(json_path: str, report: Report) -> None:
    with open(json_path, "w", encoding="utf-8") as handle:
        json.dump(
            {**asdict(report), "violations": report.violations}, handle, indent=2, default=str
        )


async def _main(database_url: str, json_path: str | None) -> int:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            # Read-only by construction: refuse writes even if a query were wrong.
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            report = await run_checks(conn)
            await conn.rollback()
    finally:
        await engine.dispose()

    print("SL-DLRBVP release data-integrity check (PR1-M10). PROTOTYPE, synthetic data.")
    print(f"schema revision: {report.schema_revision}   checked at: {report.checked_at}")
    for key, value in report.summary.items():
        print(f"  INFO  {key} = {value}")
    for check in report.checks:
        mark = "PASS" if check.violations == 0 else "FAIL"
        print(f"  {mark}  {check.name}: {check.violations} violation(s)")
        if check.violations:
            print(f"        {check.invariant} samples: {', '.join(check.samples)}")
    total = len(report.checks)
    failed = sum(1 for c in report.checks if c.violations)
    print(f"INTEGRITY CHECK {'PASSED' if failed == 0 else 'FAILED'} - {total - failed}/{total}")
    if json_path:
        await asyncio.to_thread(_write_json, json_path, report)
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", help="also write the report as JSON to this path")
    parser.add_argument(
        "--database-url",
        help="SQLAlchemy async URL; defaults to the API's configured database",
    )
    args = parser.parse_args(argv)
    url = args.database_url or get_settings().database_url
    try:
        return asyncio.run(_main(url, args.json))
    except Exception as exc:  # connection or SQL failure: never report PASS
        print(f"INTEGRITY CHECK ERROR - {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
