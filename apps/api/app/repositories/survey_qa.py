"""PR2-M3 survey QA: SQL only (ADR-0022 C-3, C-4).

The QA queue filters by the caller's jurisdiction IN SQL (`scope_sql`). Values are always
bound; the only formatted fragment is the static scope predicate. Callers own the
transaction.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet, scope_sql

#: Survey states a QA reviewer can see in the queue.
QA_QUEUE_STATUSES: tuple[str, ...] = ("SUBMITTED_FOR_REVIEW", "QA_IN_REVIEW", "QA_APPROVED")


@dataclass(frozen=True, slots=True)
class QaReviewRow:
    id: UUID
    survey_id: UUID
    survey_capture_version: int
    survey_revision: int
    decision: str
    certified: bool
    checks: dict[str, Any]
    reviewed_geometry_sha256: str
    reason: str | None
    reviewer_comment: str | None
    successor_survey_id: UUID | None
    reviewed_by_subject: str
    reviewed_at: datetime
    idempotency_key: str
    request_sha256: str


@dataclass(frozen=True, slots=True)
class QaQueueRow:
    survey_id: UUID
    revision: int
    capture_version: int
    status: str
    survey_purpose: str
    assigned_surveyor_subject: str
    submitted_at: datetime | None
    application_id: UUID | None
    application_reference: str | None
    parcel_id: UUID | None
    district_code: str | None


_QA_SELECT = """
    SELECT id, survey_id, survey_capture_version, survey_revision, decision, certified,
           checks, reviewed_geometry_sha256, reason, reviewer_comment, successor_survey_id,
           reviewed_by_subject, reviewed_at, idempotency_key, request_sha256
      FROM survey_qa_reviews
"""


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _qa(r: Any) -> QaReviewRow:
    return QaReviewRow(
        id=r.id,
        survey_id=r.survey_id,
        survey_capture_version=r.survey_capture_version,
        survey_revision=r.survey_revision,
        decision=r.decision,
        certified=r.certified,
        checks=_json(r.checks) or {},
        reviewed_geometry_sha256=r.reviewed_geometry_sha256,
        reason=r.reason,
        reviewer_comment=r.reviewer_comment,
        successor_survey_id=r.successor_survey_id,
        reviewed_by_subject=r.reviewed_by_subject,
        reviewed_at=r.reviewed_at,
        idempotency_key=r.idempotency_key,
        request_sha256=r.request_sha256,
    )


async def find_qa_review(
    session: AsyncSession, survey_id: UUID, capture_version: int
) -> QaReviewRow | None:
    row = (
        await session.execute(
            text(
                _QA_SELECT + " WHERE survey_id = CAST(:s AS uuid) AND survey_capture_version = :v"
            ),
            {"s": str(survey_id), "v": capture_version},
        )
    ).one_or_none()
    return _qa(row) if row else None


async def list_qa_reviews(session: AsyncSession, survey_id: UUID) -> list[QaReviewRow]:
    rows = await session.execute(
        text(_QA_SELECT + " WHERE survey_id = CAST(:s AS uuid) ORDER BY reviewed_at, id"),
        {"s": str(survey_id)},
    )
    return [_qa(r) for r in rows]


async def qa_basis(session: AsyncSession, survey_id: UUID) -> str | None:
    """`QA_APPROVED` (current capture version), `PR1_PRE_QA`, or None.

    `PR1_PRE_QA` means "Accepted under PR1 (pre-QA)"; it is never a QA approval.
    """
    return (
        await session.execute(
            text(
                """
                SELECT CASE
                         WHEN EXISTS (SELECT 1 FROM survey_qa_reviews q
                                       WHERE q.survey_id = s.id AND q.decision = 'APPROVED'
                                         AND q.survey_capture_version = s.capture_version)
                           THEN 'QA_APPROVED'
                         WHEN EXISTS (SELECT 1 FROM survey_legacy_qa_classifications l
                                       WHERE l.survey_id = s.id)
                           THEN 'PR1_PRE_QA'
                       END
                  FROM surveys s WHERE s.id = CAST(:s AS uuid)
                """
            ),
            {"s": str(survey_id)},
        )
    ).scalar_one_or_none()


async def set_survey_status(
    session: AsyncSession, survey_id: UUID, from_status: str, to_status: str
) -> bool:
    """One guarded status move (the survey guard re-checks the QA record)."""
    result = await session.execute(
        text(
            """
            UPDATE surveys SET status = :to
             WHERE id = CAST(:id AS uuid) AND status = :from
            """
        ),
        {"id": str(survey_id), "from": from_status, "to": to_status},
    )
    return result.rowcount == 1


async def insert_qa_review(
    session: AsyncSession,
    *,
    survey_id: UUID,
    capture_version: int,
    revision: int,
    decision: str,
    certified: bool,
    checks: dict[str, Any],
    reason: str | None,
    reviewer_comment: str | None,
    successor_survey_id: UUID | None,
    reviewed_by_subject: str,
    idempotency_key: str,
    request_sha256: str,
) -> UUID:
    """Insert one QA decision. The database guard computes the geometry hash and
    refuses the assigned surveyor (SoD-2) and any survey not in QA review."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO survey_qa_reviews
                    (survey_id, survey_capture_version, survey_revision, decision, certified,
                     checks, reviewed_geometry_sha256, reason, reviewer_comment,
                     successor_survey_id, reviewed_by_subject, idempotency_key,
                     request_sha256)
                VALUES (CAST(:s AS uuid), :cv, :rev, :decision, :certified,
                        CAST(:checks AS jsonb), repeat('0', 64), :reason, :comment,
                        CAST(:successor AS uuid), :subject, :key, :sha)
                RETURNING id
                """
            ),
            {
                "s": str(survey_id),
                "cv": capture_version,
                "rev": revision,
                "decision": decision,
                "certified": certified,
                "checks": json.dumps(checks, default=str),
                "reason": reason,
                "comment": reviewer_comment,
                "successor": str(successor_survey_id) if successor_survey_id else None,
                "subject": reviewed_by_subject,
                "key": idempotency_key,
                "sha": request_sha256,
            },
        )
    ).scalar_one()


async def find_by_key(session: AsyncSession, survey_id: UUID, key: str) -> QaReviewRow | None:
    row = (
        await session.execute(
            text(_QA_SELECT + " WHERE survey_id = CAST(:s AS uuid) AND idempotency_key = :k"),
            {"s": str(survey_id), "k": key},
        )
    ).one_or_none()
    return _qa(row) if row else None


_QUEUE_SCOPE = scope_sql(
    "COALESCE(a.district_id, p.district_id)",
    "COALESCE(a.community_id, p.community_id)",
    "c.administrative_area_id",
)
_QUEUE_FROM = f"""
      FROM surveys s
      LEFT JOIN registration_applications a ON a.id = s.registration_application_id
      LEFT JOIN parcels p ON p.id = s.parcel_id
      LEFT JOIN communities c ON c.id = COALESCE(a.community_id, p.community_id)
      LEFT JOIN districts d ON d.id = COALESCE(a.district_id, p.district_id)
     WHERE s.status = ANY(CAST(:statuses AS text[]))
       AND {_QUEUE_SCOPE}
"""


async def qa_queue(
    session: AsyncSession, scope: ScopeSet, statuses: list[str], limit: int, offset: int
) -> tuple[list[QaQueueRow], int]:
    """Surveys awaiting or under QA inside `scope` (an empty scope matches none)."""
    params: dict[str, Any] = {
        "statuses": statuses,
        "limit": limit,
        "offset": offset,
        **scope.sql_params(),
    }
    total = (await session.execute(text("SELECT count(*)" + _QUEUE_FROM), params)).scalar_one()
    rows = await session.execute(
        text(
            """
            SELECT s.id AS survey_id, s.version AS revision, s.capture_version, s.status,
                   s.survey_purpose, s.assigned_surveyor_subject, s.submitted_at,
                   a.id AS application_id, a.reference_no AS application_reference,
                   s.parcel_id, d.code AS district_code
            """
            + _QUEUE_FROM
            + " ORDER BY s.submitted_at NULLS LAST, s.id LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return [
        QaQueueRow(
            survey_id=r.survey_id,
            revision=r.revision,
            capture_version=r.capture_version,
            status=r.status,
            survey_purpose=r.survey_purpose,
            assigned_surveyor_subject=r.assigned_surveyor_subject,
            submitted_at=r.submitted_at,
            application_id=r.application_id,
            application_reference=r.application_reference,
            parcel_id=r.parcel_id,
            district_code=r.district_code,
        )
        for r in rows
    ], total
