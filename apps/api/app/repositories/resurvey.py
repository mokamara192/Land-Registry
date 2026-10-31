"""PR2-M3 resurvey cases (ADR-0022 OI-9): SQL only.

A resurvey case is a parcel-only case for a REGISTERED parcel. Its surveys are linked in
`resurvey_case_surveys`; its registry review decisions are `survey_reviews` rows whose
parent is the case (`resurvey_case_id`). History is written by the database
(`resurvey_case_events`). Lists are filtered by jurisdiction in SQL. Callers own the
transaction and the authorization.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz.context import ScopeSet, scope_sql
from app.repositories import review as review_repo

CASE_STATUSES: tuple[str, ...] = ("OPEN", "SURVEY_ACCEPTED", "CLOSED")
OPEN_SURVEY_STATUSES: tuple[str, ...] = (
    "ASSIGNED",
    "IN_PROGRESS",
    "SUBMITTED_FOR_REVIEW",
    "QA_IN_REVIEW",
    "QA_APPROVED",
)


@dataclass(frozen=True, slots=True)
class CaseRow:
    id: UUID
    case_ref: str
    parcel_id: UUID
    parcel_ref: str
    parcel_status: str
    district_code: str
    district_id: UUID
    community_id: UUID | None
    administrative_area_id: UUID | None
    status: str
    reason: str
    accepted_survey_review_id: UUID | None
    created_by_subject: str
    created_at: datetime
    closed_at: datetime | None
    closed_by_subject: str | None
    close_reason: str | None
    version: int
    idempotency_key: str
    request_sha256: str
    open_surveys: int


@dataclass(frozen=True, slots=True)
class CaseEventRow:
    id: UUID
    event_type: str
    survey_id: UUID | None
    actor_subject: str
    detail: str | None
    recorded_at: datetime


_CASE_SELECT = """
    SELECT rc.id, rc.case_ref, rc.parcel_id, p.parcel_ref, p.status AS parcel_status,
           d.code AS district_code, p.district_id, p.community_id, c.administrative_area_id,
           rc.status, rc.reason, rc.accepted_survey_review_id, rc.created_by_subject,
           rc.created_at, rc.closed_at, rc.closed_by_subject, rc.close_reason, rc.version,
           rc.idempotency_key, rc.request_sha256,
           (SELECT count(*) FROM resurvey_case_surveys l JOIN surveys s ON s.id = l.survey_id
             WHERE l.resurvey_case_id = rc.id
               AND s.status = ANY(CAST(:open_statuses AS text[]))) AS open_surveys
      FROM resurvey_cases rc
      JOIN parcels p ON p.id = rc.parcel_id
      JOIN districts d ON d.id = p.district_id
      LEFT JOIN communities c ON c.id = p.community_id
"""
_OPEN = {"open_statuses": list(OPEN_SURVEY_STATUSES)}
_CASE_SCOPE = scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")


def _case(r: Any) -> CaseRow:
    return CaseRow(**{f: getattr(r, f) for f in CaseRow.__dataclass_fields__})


async def insert_case(
    session: AsyncSession,
    *,
    parcel_id: UUID,
    reason: str,
    subject: str,
    key: str,
    request_sha256: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO resurvey_cases
                    (parcel_id, reason, created_by_subject, idempotency_key, request_sha256)
                VALUES (CAST(:p AS uuid), :reason, :subject, :key, :sha)
                RETURNING id
                """
            ),
            {
                "p": str(parcel_id),
                "reason": reason,
                "subject": subject,
                "key": key,
                "sha": request_sha256,
            },
        )
    ).scalar_one()


async def get_case(
    session: AsyncSession, case_id: UUID, *, for_update: bool = False
) -> CaseRow | None:
    if for_update:
        await session.execute(
            text("SELECT 1 FROM resurvey_cases WHERE id = CAST(:c AS uuid) FOR UPDATE"),
            {"c": str(case_id)},
        )
    row = (
        await session.execute(
            text(_CASE_SELECT + " WHERE rc.id = CAST(:c AS uuid)"), {"c": str(case_id), **_OPEN}
        )
    ).one_or_none()
    return _case(row) if row else None


async def find_case_by_key(session: AsyncSession, subject: str, key: str) -> CaseRow | None:
    row = (
        await session.execute(
            text(_CASE_SELECT + " WHERE rc.created_by_subject = :s AND rc.idempotency_key = :k"),
            {"s": subject, "k": key, **_OPEN},
        )
    ).one_or_none()
    return _case(row) if row else None


async def list_cases(
    session: AsyncSession,
    scope: ScopeSet,
    *,
    status: str | None,
    parcel_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[CaseRow], int]:
    """Cases inside `scope` (an empty scope matches none), newest first."""
    where = f" WHERE {_CASE_SCOPE}"
    params: dict[str, Any] = {**scope.sql_params(), **_OPEN, "limit": limit, "offset": offset}
    if status is not None:
        where += " AND rc.status = :status"
        params["status"] = status
    if parcel_id is not None:
        where += " AND rc.parcel_id = CAST(:parcel AS uuid)"
        params["parcel"] = str(parcel_id)
    total = (
        await session.execute(
            text(
                "SELECT count(*) FROM resurvey_cases rc "  # noqa: S608 - static fragments
                "JOIN parcels p ON p.id = rc.parcel_id"
                " LEFT JOIN communities c ON c.id = p.community_id" + where
            ),
            params,
        )
    ).scalar_one()
    rows = await session.execute(
        text(
            _CASE_SELECT + where + " ORDER BY rc.created_at DESC, rc.id LIMIT :limit OFFSET :offset"
        ),
        params,
    )
    return [_case(r) for r in rows], total


async def find_open_case_for_parcel(session: AsyncSession, parcel_id: UUID) -> UUID | None:
    found: UUID | None = (
        await session.execute(
            text(
                "SELECT id FROM resurvey_cases WHERE parcel_id = CAST(:p AS uuid) "
                "AND status <> 'CLOSED'"
            ),
            {"p": str(parcel_id)},
        )
    ).scalar_one_or_none()
    return found


async def insert_case_survey(
    session: AsyncSession,
    *,
    case: CaseRow,
    surveyor: str,
    assigned_by: str,
    capture_method: str,
    accuracy_target: Decimal | None,
    instructions: str | None,
) -> UUID:
    """A new parcel-only RESURVEY of the case parcel, linked to the case."""
    survey_id: UUID = (
        await session.execute(
            text(
                """
                INSERT INTO surveys
                    (parcel_id, survey_purpose, assigned_surveyor_subject, assigned_by_subject,
                     capture_method, horizontal_accuracy_target_m, assignment_instructions)
                VALUES (CAST(:p AS uuid), 'RESURVEY', :surveyor, :by, :method,
                        CAST(:accuracy AS numeric), :instructions)
                RETURNING id
                """
            ),
            {
                "p": str(case.parcel_id),
                "surveyor": surveyor,
                "by": assigned_by,
                "method": capture_method,
                "accuracy": str(accuracy_target) if accuracy_target is not None else None,
                "instructions": instructions,
            },
        )
    ).scalar_one()
    await session.execute(
        text(
            "INSERT INTO resurvey_case_surveys (survey_id, resurvey_case_id) "
            "VALUES (CAST(:s AS uuid), CAST(:c AS uuid))"
        ),
        {"s": str(survey_id), "c": str(case.id)},
    )
    return survey_id


async def case_survey_ids(session: AsyncSession, case_id: UUID) -> list[UUID]:
    rows = await session.execute(
        text(
            """
            SELECT l.survey_id FROM resurvey_case_surveys l JOIN surveys s ON s.id = l.survey_id
             WHERE l.resurvey_case_id = CAST(:c AS uuid) ORDER BY s.version, s.created_at
            """
        ),
        {"c": str(case_id)},
    )
    return [r[0] for r in rows]


async def case_of_survey(session: AsyncSession, survey_id: UUID) -> UUID | None:
    found: UUID | None = (
        await session.execute(
            text(
                "SELECT resurvey_case_id FROM resurvey_case_surveys "
                "WHERE survey_id = CAST(:s AS uuid)"
            ),
            {"s": str(survey_id)},
        )
    ).scalar_one_or_none()
    return found


async def case_events(session: AsyncSession, case_id: UUID) -> list[CaseEventRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, event_type, survey_id, actor_subject, detail, recorded_at
              FROM resurvey_case_events WHERE resurvey_case_id = CAST(:c AS uuid)
             ORDER BY recorded_at, id
            """
        ),
        {"c": str(case_id)},
    )
    return [CaseEventRow(*r) for r in rows]


async def insert_case_survey_review(
    session: AsyncSession,
    *,
    survey_id: UUID,
    case_id: UUID,
    decision: str,
    area_sqm: Decimal | None,
    perimeter_m: Decimal | None,
    measurement_srid: int | None,
    validation_report: dict[str, Any],
    reason: str | None,
    internal_note: str | None,
    successor_survey_id: UUID | None,
    decided_by_subject: str,
    idempotency_key: str,
    request_sha256: str,
) -> UUID:
    """A registry review decision whose parent is the resurvey case (no application).
    ACCEPTED copies the survey's own stored geometry, exactly."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO survey_reviews
                    (survey_id, resurvey_case_id, decision, survey_capture_version,
                     survey_revision, accepted_geometry, area_sqm, perimeter_m,
                     measurement_srid, validation_report, reason, internal_note,
                     successor_survey_id, decided_by_subject, idempotency_key, request_sha256)
                SELECT s.id, CAST(:case AS uuid), :decision, s.capture_version, s.version,
                       CASE WHEN :decision = 'ACCEPTED' THEN s.draft_geometry END,
                       CAST(:area AS numeric), CAST(:perimeter AS numeric),
                       CAST(:msrid AS integer), CAST(:report AS jsonb),
                       :reason, :note, CAST(:successor AS uuid), :subject, :key, :sha
                  FROM surveys s
                 WHERE s.id = CAST(:survey AS uuid)
                RETURNING id
                """
            ),
            {
                "survey": str(survey_id),
                "case": str(case_id),
                "decision": decision,
                "area": str(area_sqm) if area_sqm is not None else None,
                "perimeter": str(perimeter_m) if perimeter_m is not None else None,
                "msrid": measurement_srid,
                "report": json.dumps(validation_report, default=str),
                "reason": reason,
                "note": internal_note,
                "successor": str(successor_survey_id) if successor_survey_id else None,
                "subject": decided_by_subject,
                "key": idempotency_key,
                "sha": request_sha256,
            },
        )
    ).scalar_one()


async def mark_survey_accepted(
    session: AsyncSession, case_id: UUID, review_id: UUID, expected_version: int
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE resurvey_cases
               SET status = 'SURVEY_ACCEPTED', accepted_survey_review_id = CAST(:r AS uuid),
                   version = version + 1
             WHERE id = CAST(:c AS uuid) AND status = 'OPEN' AND version = :v
            """
        ),
        {"c": str(case_id), "r": str(review_id), "v": expected_version},
    )
    return result.rowcount == 1


async def bump_case_version(session: AsyncSession, case_id: UUID, expected_version: int) -> bool:
    """Record that a case changed (a survey was assigned or decided) for optimistic locking."""
    result = await session.execute(
        text(
            "UPDATE resurvey_cases SET version = version + 1 "
            "WHERE id = CAST(:c AS uuid) AND version = :v AND status <> 'CLOSED'"
        ),
        {"c": str(case_id), "v": expected_version},
    )
    return result.rowcount == 1


async def close_case(
    session: AsyncSession, case_id: UUID, subject: str, reason: str, expected_version: int
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE resurvey_cases
               SET status = 'CLOSED', closed_by_subject = :s, close_reason = :r,
                   closed_at = clock_timestamp(), version = version + 1
             WHERE id = CAST(:c AS uuid) AND status <> 'CLOSED' AND version = :v
            """
        ),
        {"c": str(case_id), "s": subject, "r": reason, "v": expected_version},
    )
    return result.rowcount == 1


async def case_reviews(session: AsyncSession, case_id: UUID) -> list[review_repo.SurveyReviewRow]:
    rows = await session.execute(
        text(
            review_repo.REVIEW_SELECT
            + " WHERE resurvey_case_id = CAST(:c AS uuid) ORDER BY decided_at, id"
        ),
        {"c": str(case_id)},
    )
    return [review_repo.survey_review_row(r) for r in rows]
