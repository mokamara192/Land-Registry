"""PR2-M3 QA-gate migration report (ADR-0022 C-4, OI-5).

    python -m app.ops.survey_qa_report [--json PATH] [--database-url URL]

Read-only. Reports, against the cut-over that migration 0015 recorded:

* how many ACCEPTED surveys pass the PR1_PRE_QA legacy test L-1..L-4, and how many fail
  (each failure with its survey id, application reference and the first failed criterion);
* how many surveys are SUBMITTED_FOR_REVIEW (they keep that state and need QA by a
  reviewer other than the assigned surveyor);
* how each exception is handled:
  - unregistered: needs an explicit QA review before registration can rely on it
    (registration is refused until then; the survey's stored status is never remapped).
    From 0016 that review is the separate legacy QA route, and the report counts the
    failing surveys that already have an APPROVED legacy QA review;
  - registered: listed for review only; its parcel, geometry and anchor are untouched;
* every SURVEY_QA_CHECKS invariant of `app.ops.integrity_check`.

Exit code 0 when every invariant holds, 1 otherwise, 2 on a usage or connection error.
Output: counts and identifiers only, never names.

PROTOTYPE: synthetic data. PR1_PRE_QA means "Accepted under PR1 (pre-QA)"; it is never a
QA approval.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.ops.integrity_check import SURVEY_QA_CHECKS

LEGACY_SQL = """
SELECT s.id::text AS survey_id, a.reference_no,
       l.survey_id IS NOT NULL AS passes,
       CASE
         WHEN l.survey_id IS NOT NULL THEN NULL
         WHEN r.id IS NULL THEN 'L-1'
         WHEN r.survey_capture_version <> s.capture_version THEN 'L-2'
         WHEN r.accepted_geometry IS NULL THEN 'L-3'
         WHEN r.decided_at >= c.cutover_at THEN 'L-4'
         ELSE 'UNEXPLAINED'
       END AS failed_criterion,
       EXISTS (SELECT 1 FROM registration_decisions d
                WHERE d.survey_id = s.id AND d.decision = 'APPROVED') AS registered,
       EXISTS (SELECT 1 FROM survey_qa_reviews q
                WHERE q.survey_id = s.id AND q.decision = 'APPROVED'
                  AND q.survey_capture_version = s.capture_version) AS qa_approved,
       EXISTS (SELECT 1 FROM survey_legacy_qa_reviews g
                WHERE g.survey_id = s.id AND g.decision = 'APPROVED'
                  AND g.survey_capture_version = s.capture_version) AS legacy_approved
  FROM surveys s
  LEFT JOIN registration_applications a ON a.id = s.registration_application_id
  LEFT JOIN survey_reviews r ON r.survey_id = s.id AND r.decision = 'ACCEPTED'
  LEFT JOIN survey_legacy_qa_classifications l ON l.survey_id = s.id
  CROSS JOIN survey_qa_gate_cutovers c
 WHERE s.status = 'ACCEPTED' AND c.revision = '0015_pr2m3_survey_qa'
 ORDER BY a.reference_no NULLS LAST, s.id
"""


async def build_report(conn: AsyncConnection) -> dict[str, Any]:
    cutover = (
        await conn.execute(
            text(
                "SELECT cutover_at FROM survey_qa_gate_cutovers "
                "WHERE revision = '0015_pr2m3_survey_qa'"
            )
        )
    ).scalar_one()
    rows = (await conn.execute(text(LEGACY_SQL))).all()
    legacy = [r for r in rows if not r.qa_approved]
    passing = [r for r in legacy if r.passes]
    failing = [r for r in legacy if not r.passes]
    pending = int(
        (
            await conn.execute(
                text("SELECT count(*) FROM surveys WHERE status = 'SUBMITTED_FOR_REVIEW'")
            )
        ).scalar_one()
    )
    checks = []
    for name, invariant, sql in SURVEY_QA_CHECKS:
        refs = sorted(str(r[0]) for r in (await conn.execute(text(sql))).all())
        checks.append(
            {"name": name, "invariant": invariant, "violations": len(refs), "samples": refs[:5]}
        )
    return {
        "cutoverAt": cutover.isoformat(),
        "acceptedSurveys": len(rows),
        "acceptedQaApproved": len(rows) - len(legacy),
        "pr1PreQaPassing": len(passing),
        "pr1PreQaFailing": len(failing),
        "failingWithLegacyQaApproval": sum(1 for r in failing if r.legacy_approved),
        "submittedForReviewNeedingQa": pending,
        "exceptions": [
            {
                "surveyId": r.survey_id,
                "applicationReference": r.reference_no,
                "failedCriterion": r.failed_criterion,
                "registered": r.registered,
                "handling": (
                    "listed for review only; parcel, geometry and anchor untouched"
                    if r.registered
                    else "explicit legacy QA (POST /api/v1/survey-qa/surveys/{id}/legacy-review) "
                    "by a reviewer other than the assigned surveyor before registration; "
                    "registration refused until then"
                ),
                "legacyQaApproved": r.legacy_approved,
            }
            for r in failing
        ],
        "checks": checks,
    }


async def _main(database_url: str, json_path: str | None) -> int:
    engine = create_async_engine(database_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SET TRANSACTION READ ONLY"))
            report = await build_report(conn)
            await conn.rollback()
    finally:
        await engine.dispose()
    print("SL-DLRBVP PR2-M3 QA-gate migration report. PROTOTYPE, synthetic data.")
    print(f"  cut-over (recorded by 0015): {report['cutoverAt']}")
    print(f"  ACCEPTED surveys: {report['acceptedSurveys']}")
    print(f"    QA-approved: {report['acceptedQaApproved']}")
    print(f"    PR1_PRE_QA (Accepted under PR1, pre-QA): {report['pr1PreQaPassing']}")
    print(f"    failing L-1..L-4: {report['pr1PreQaFailing']}")
    print(f"      of which legacy-QA-approved: {report['failingWithLegacyQaApproval']}")
    for e in report["exceptions"]:
        print(
            f"      {e['surveyId']} {e['applicationReference'] or '-'} "
            f"fails {e['failedCriterion']}: {e['handling']}"
        )
    print(f"  SUBMITTED_FOR_REVIEW surveys needing QA: {report['submittedForReviewNeedingQa']}")
    failed = 0
    for c in report["checks"]:
        mark = "PASS" if c["violations"] == 0 else "FAIL"
        failed += 1 if c["violations"] else 0
        print(f"  {mark}  {c['name']}: {c['violations']} violation(s)")
    total = len(report["checks"])
    print(f"SURVEY QA REPORT {'PASSED' if failed == 0 else 'FAILED'} - {total - failed}/{total}")
    if json_path:
        await asyncio.to_thread(_write_json, json_path, report)
    return 0 if failed == 0 else 1


def _write_json(path: str, payload: dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=str)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", help="also write the report as JSON to this path")
    parser.add_argument("--database-url", help="override DATABASE_URL")
    args = parser.parse_args(argv)
    url = args.database_url or get_settings().database_url
    try:
        return asyncio.run(_main(url, args.json))
    except Exception as exc:  # connection or SQL failure: never report PASS
        print(f"SURVEY QA REPORT ERROR - {type(exc).__name__}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
