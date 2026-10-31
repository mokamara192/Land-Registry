"""PR2-M3 boundary-correction PROPOSALS (ADR-0022 C-2): SQL only.

A proposal stores its own geometry and hash, copied by the database guard from the
registry-accepted, QA-approved resurvey. Nothing here (or anywhere in PR2-M3) writes
`parcels.geometry` or `parcel_geometry_versions`: no approved or applied state exists.
Lists are filtered by jurisdiction in SQL. Callers own the transaction and authorization.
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

PROPOSAL_STATUSES: tuple[str, ...] = ("REQUESTED", "UNDER_REVIEW", "REJECTED", "WITHDRAWN")
OPEN_PROPOSAL_STATUSES: tuple[str, ...] = ("REQUESTED", "UNDER_REVIEW")


@dataclass(frozen=True, slots=True)
class ProposalRow:
    id: UUID
    proposal_ref: str
    parcel_id: UUID
    parcel_ref: str
    parcel_status: str
    district_code: str
    district_id: UUID
    community_id: UUID | None
    administrative_area_id: UUID | None
    resurvey_case_id: UUID
    case_ref: str
    source_survey_id: UUID
    source_survey_revision: int
    source_surveyor_subject: str
    source_survey_review_id: UUID
    source_qa_review_id: UUID
    source_capture_version: int
    current_geometry_version_id: UUID
    current_version_no: int
    current_geometry_sha256: str
    current_geometry: dict[str, Any]
    live_geometry_sha256: str
    proposed_geometry: dict[str, Any]
    proposed_geometry_sha256: str
    proposed_area_sqm: Decimal
    proposed_perimeter_m: Decimal
    current_area_sqm: Decimal
    current_perimeter_m: Decimal
    measurement_srid: int
    validation_report: dict[str, Any]
    reason: str
    status: str
    requested_by_subject: str
    requested_at: datetime
    review_started_by_subject: str | None
    review_started_at: datetime | None
    decided_by_subject: str | None
    decided_at: datetime | None
    decision_reason: str | None
    withdrawn_by_subject: str | None
    withdrawn_at: datetime | None
    withdraw_reason: str | None
    version: int
    idempotency_key: str
    request_sha256: str


@dataclass(frozen=True, slots=True)
class ProposalEventRow:
    id: UUID
    event_type: str
    actor_subject: str
    note: str | None
    recorded_at: datetime


_SELECT = """
    SELECT b.id, b.proposal_ref, b.parcel_id, p.parcel_ref, p.status AS parcel_status,
           d.code AS district_code, p.district_id, p.community_id, c.administrative_area_id,
           b.resurvey_case_id, rc.case_ref, b.source_survey_id,
           s.version AS source_survey_revision, s.assigned_surveyor_subject AS source_surveyor_subject,
           b.source_survey_review_id, b.source_qa_review_id, b.source_capture_version,
           b.current_geometry_version_id, v.version_no AS current_version_no,
           b.current_geometry_sha256, ST_AsGeoJSON(v.geometry, 9) AS current_geometry,
           encode(sha256(ST_AsEWKB(p.geometry, 'NDR')), 'hex') AS live_geometry_sha256,
           ST_AsGeoJSON(b.proposed_geometry, 9) AS proposed_geometry,
           b.proposed_geometry_sha256, b.proposed_area_sqm, b.proposed_perimeter_m,
           p.area_sqm AS current_area_sqm, p.perimeter_m AS current_perimeter_m,
           b.measurement_srid, b.validation_report, b.reason, b.status,
           b.requested_by_subject, b.requested_at, b.review_started_by_subject,
           b.review_started_at, b.decided_by_subject, b.decided_at, b.decision_reason,
           b.withdrawn_by_subject, b.withdrawn_at, b.withdraw_reason, b.version,
           b.idempotency_key, b.request_sha256
      FROM boundary_correction_proposals b
      JOIN parcels p ON p.id = b.parcel_id
      JOIN districts d ON d.id = p.district_id
      LEFT JOIN communities c ON c.id = p.community_id
      JOIN resurvey_cases rc ON rc.id = b.resurvey_case_id
      JOIN surveys s ON s.id = b.source_survey_id
      JOIN parcel_geometry_versions v ON v.id = b.current_geometry_version_id
"""
_SCOPE = scope_sql("p.district_id", "p.community_id", "c.administrative_area_id")


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def _proposal(r: Any) -> ProposalRow:
    values = {f: getattr(r, f) for f in ProposalRow.__dataclass_fields__}
    for name in ("current_geometry", "proposed_geometry", "validation_report"):
        values[name] = _json(values[name]) or {}
    return ProposalRow(**values)


async def insert_proposal(
    session: AsyncSession,
    *,
    parcel_id: UUID,
    case_id: UUID,
    source_survey_id: UUID,
    source_survey_review_id: UUID,
    source_qa_review_id: UUID,
    validation_report: dict[str, Any],
    reason: str,
    subject: str,
    key: str,
    request_sha256: str,
) -> UUID:
    """The database guard copies the geometry, hashes and measurements and refuses any
    source that is not the accepted, QA-approved resurvey of the case."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO boundary_correction_proposals
                    (parcel_id, resurvey_case_id, source_survey_id, source_survey_review_id,
                     source_qa_review_id, validation_report, reason, requested_by_subject,
                     idempotency_key, request_sha256)
                VALUES (CAST(:p AS uuid), CAST(:c AS uuid), CAST(:s AS uuid), CAST(:r AS uuid),
                        CAST(:q AS uuid), CAST(:report AS jsonb), :reason, :subject, :key, :sha)
                RETURNING id
                """
            ),
            {
                "p": str(parcel_id),
                "c": str(case_id),
                "s": str(source_survey_id),
                "r": str(source_survey_review_id),
                "q": str(source_qa_review_id),
                "report": json.dumps(validation_report, default=str),
                "reason": reason,
                "subject": subject,
                "key": key,
                "sha": request_sha256,
            },
        )
    ).scalar_one()


async def get_proposal(
    session: AsyncSession, proposal_id: UUID, *, for_update: bool = False
) -> ProposalRow | None:
    if for_update:
        await session.execute(
            text(
                "SELECT 1 FROM boundary_correction_proposals WHERE id = CAST(:b AS uuid) FOR UPDATE"
            ),
            {"b": str(proposal_id)},
        )
    row = (
        await session.execute(
            text(_SELECT + " WHERE b.id = CAST(:b AS uuid)"), {"b": str(proposal_id)}
        )
    ).one_or_none()
    return _proposal(row) if row else None


async def find_by_key(session: AsyncSession, subject: str, key: str) -> ProposalRow | None:
    row = (
        await session.execute(
            text(_SELECT + " WHERE b.requested_by_subject = :s AND b.idempotency_key = :k"),
            {"s": subject, "k": key},
        )
    ).one_or_none()
    return _proposal(row) if row else None


async def list_proposals(
    session: AsyncSession,
    scope: ScopeSet,
    *,
    status: str | None,
    parcel_id: UUID | None,
    case_id: UUID | None,
    limit: int,
    offset: int,
) -> tuple[list[ProposalRow], int]:
    where = f" WHERE {_SCOPE}"
    params: dict[str, Any] = {**scope.sql_params(), "limit": limit, "offset": offset}
    if status is not None:
        where += " AND b.status = :status"
        params["status"] = status
    if parcel_id is not None:
        where += " AND b.parcel_id = CAST(:parcel AS uuid)"
        params["parcel"] = str(parcel_id)
    if case_id is not None:
        where += " AND b.resurvey_case_id = CAST(:case AS uuid)"
        params["case"] = str(case_id)
    total = (
        await session.execute(
            text(
                "SELECT count(*) FROM boundary_correction_proposals b"  # noqa: S608 - static fragments
                " JOIN parcels p ON p.id = b.parcel_id"
                " LEFT JOIN communities c ON c.id = p.community_id" + where
            ),
            params,
        )
    ).scalar_one()
    rows = await session.execute(
        text(_SELECT + where + " ORDER BY b.requested_at DESC, b.id LIMIT :limit OFFSET :offset"),
        params,
    )
    return [_proposal(r) for r in rows], total


async def proposal_events(session: AsyncSession, proposal_id: UUID) -> list[ProposalEventRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, event_type, actor_subject, note, recorded_at
              FROM boundary_correction_events WHERE proposal_id = CAST(:b AS uuid)
             ORDER BY recorded_at, id
            """
        ),
        {"b": str(proposal_id)},
    )
    return [ProposalEventRow(*r) for r in rows]


async def add_note(session: AsyncSession, proposal_id: UUID, subject: str, note: str) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO boundary_correction_events (proposal_id, event_type, actor_subject, note)
                VALUES (CAST(:b AS uuid), 'REVIEW_NOTE', :s, :n)
                RETURNING id
                """
            ),
            {"b": str(proposal_id), "s": subject, "n": note},
        )
    ).scalar_one()


async def start_review(
    session: AsyncSession, proposal_id: UUID, subject: str, expected_version: int
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE boundary_correction_proposals
               SET status = 'UNDER_REVIEW', review_started_by_subject = :s,
                   review_started_at = clock_timestamp(), version = version + 1
             WHERE id = CAST(:b AS uuid) AND status = 'REQUESTED' AND version = :v
            """
        ),
        {"b": str(proposal_id), "s": subject, "v": expected_version},
    )
    return result.rowcount == 1


async def reject(
    session: AsyncSession, proposal_id: UUID, subject: str, reason: str, expected_version: int
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE boundary_correction_proposals
               SET status = 'REJECTED', decided_by_subject = :s, decision_reason = :r,
                   decided_at = clock_timestamp(), version = version + 1
             WHERE id = CAST(:b AS uuid) AND status = 'UNDER_REVIEW' AND version = :v
            """
        ),
        {"b": str(proposal_id), "s": subject, "r": reason, "v": expected_version},
    )
    return result.rowcount == 1


async def withdraw(
    session: AsyncSession, proposal_id: UUID, subject: str, reason: str, expected_version: int
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE boundary_correction_proposals
               SET status = 'WITHDRAWN', withdrawn_by_subject = :s, withdraw_reason = :r,
                   withdrawn_at = clock_timestamp(), version = version + 1
             WHERE id = CAST(:b AS uuid) AND status IN ('REQUESTED', 'UNDER_REVIEW')
               AND version = :v
            """
        ),
        {"b": str(proposal_id), "s": subject, "r": reason, "v": expected_version},
    )
    return result.rowcount == 1
