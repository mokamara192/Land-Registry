"""PR2-M3 field evidence: SQL only.

Evidence metadata lives in `field_evidence_records` (append-only except
ACTIVE -> SUPERSEDED, enforced by the database guard). File contents stay in private
object storage; only the key, type, size and SHA-256 are stored here. Callers own the
transaction and the authorization.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

#: Evidence kinds (descriptive, synthetic). LEGAL VALIDATION REQUIRED for any real use.
EVIDENCE_KINDS: tuple[str, ...] = (
    "BOUNDARY_MARKER",
    "WITNESS_STATEMENT",
    "NEIGHBOUR_ACKNOWLEDGEMENT",
    "SITE_PHOTO",
    "SURVEY_DOCUMENT",
    "OTHER",
)
ACKNOWLEDGEMENTS: tuple[str, ...] = ("ACKNOWLEDGED", "OBJECTED", "NOT_AVAILABLE")


@dataclass(frozen=True, slots=True)
class EvidenceItem:
    id: UUID
    parent_kind: str  # SURVEY | RESURVEY_CASE | BOUNDARY_CORRECTION
    parent_id: UUID
    survey_id: UUID | None
    survey_revision: int | None
    survey_capture_version: int | None
    kind: str
    description: str
    party_role: str | None
    acknowledgement: str | None
    location: dict[str, Any] | None
    object_key: str | None
    content_type: str | None
    size_bytes: int | None
    sha256: str | None
    status: str
    superseded_by_subject: str | None
    superseded_at: datetime | None
    supersede_reason: str | None
    recorded_by_subject: str
    recorded_at: datetime
    idempotency_key: str
    request_sha256: str
    #: Why the item should not be relied on for the record being viewed, if at all:
    #: SUPERSEDED (replaced), EARLIER_REVISION (belongs to an older survey revision) or
    #: REVISION_SUPERSEDED (its survey revision was itself replaced).
    stale_reason: str | None = None

    @property
    def has_file(self) -> bool:
        return self.object_key is not None


_SELECT = """
    SELECT e.id, e.survey_id, e.resurvey_case_id, e.boundary_correction_id,
           s.version AS survey_revision, e.survey_capture_version, e.kind, e.description,
           e.party_role, e.acknowledgement, ST_AsGeoJSON(e.location, 9) AS location,
           e.object_key, e.content_type, e.size_bytes, e.sha256, e.status,
           e.superseded_by_subject, e.superseded_at, e.supersede_reason,
           e.recorded_by_subject, e.recorded_at, e.idempotency_key, e.request_sha256,
           EXISTS (SELECT 1 FROM surveys n WHERE n.supersedes_survey_id = e.survey_id)
               AS revision_superseded
      FROM field_evidence_records e
      LEFT JOIN surveys s ON s.id = e.survey_id
"""


def _item(r: Any, *, viewed_survey: UUID | None = None) -> EvidenceItem:
    if r.survey_id is not None:
        parent_kind, parent_id = "SURVEY", r.survey_id
    elif r.resurvey_case_id is not None:
        parent_kind, parent_id = "RESURVEY_CASE", r.resurvey_case_id
    else:
        parent_kind, parent_id = "BOUNDARY_CORRECTION", r.boundary_correction_id
    stale: str | None = None
    if r.status == "SUPERSEDED":
        stale = "SUPERSEDED"
    elif viewed_survey is not None and r.survey_id != viewed_survey:
        stale = "EARLIER_REVISION"
    elif r.survey_id is not None and r.revision_superseded:
        stale = "REVISION_SUPERSEDED"
    return EvidenceItem(
        id=r.id,
        parent_kind=parent_kind,
        parent_id=parent_id,
        survey_id=r.survey_id,
        survey_revision=r.survey_revision,
        survey_capture_version=r.survey_capture_version,
        kind=r.kind,
        description=r.description,
        party_role=r.party_role,
        acknowledgement=r.acknowledgement,
        location=json.loads(r.location) if r.location else None,
        object_key=r.object_key,
        content_type=r.content_type,
        size_bytes=r.size_bytes,
        sha256=r.sha256,
        status=r.status,
        superseded_by_subject=r.superseded_by_subject,
        superseded_at=r.superseded_at,
        supersede_reason=r.supersede_reason,
        recorded_by_subject=r.recorded_by_subject,
        recorded_at=r.recorded_at,
        idempotency_key=r.idempotency_key,
        request_sha256=r.request_sha256,
        stale_reason=stale,
    )


async def insert_evidence(
    session: AsyncSession,
    *,
    survey_id: UUID | None,
    survey_capture_version: int | None,
    resurvey_case_id: UUID | None,
    boundary_correction_id: UUID | None,
    kind: str,
    description: str,
    party_role: str | None,
    acknowledgement: str | None,
    longitude: float | None,
    latitude: float | None,
    object_key: str | None,
    content_type: str | None,
    size_bytes: int | None,
    sha256: str | None,
    storage_etag: str | None,
    recorded_by_subject: str,
    idempotency_key: str,
    request_sha256: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO field_evidence_records
                    (survey_id, survey_capture_version, resurvey_case_id,
                     boundary_correction_id, kind, description, party_role, acknowledgement,
                     location, object_key, storage_bucket, content_type, size_bytes, sha256,
                     storage_etag, recorded_by_subject, idempotency_key, request_sha256)
                VALUES (CAST(:survey AS uuid), :cv, CAST(:case AS uuid), CAST(:proposal AS uuid),
                        :kind, :description, :role, :ack,
                        CASE WHEN CAST(:lon AS double precision) IS NULL THEN NULL
                             ELSE ST_SetSRID(ST_MakePoint(CAST(:lon AS double precision),
                                                          CAST(:lat AS double precision)), 4326)
                        END,
                        CAST(:key_obj AS text),
                        CASE WHEN CAST(:key_obj AS text) IS NULL THEN NULL
                             ELSE 'SURVEY_PHOTOS' END,
                        :ctype, :size, :sha, :etag, :subject, :key, :rsha)
                RETURNING id
                """
            ),
            {
                "survey": str(survey_id) if survey_id else None,
                "cv": survey_capture_version,
                "case": str(resurvey_case_id) if resurvey_case_id else None,
                "proposal": str(boundary_correction_id) if boundary_correction_id else None,
                "kind": kind,
                "description": description,
                "role": party_role,
                "ack": acknowledgement,
                "lon": longitude,
                "lat": latitude,
                "key_obj": object_key,
                "ctype": content_type,
                "size": size_bytes,
                "sha": sha256,
                "etag": storage_etag,
                "subject": recorded_by_subject,
                "key": idempotency_key,
                "rsha": request_sha256,
            },
        )
    ).scalar_one()


async def find_by_key(session: AsyncSession, subject: str, key: str) -> EvidenceItem | None:
    row = (
        await session.execute(
            text(_SELECT + " WHERE e.recorded_by_subject = :s AND e.idempotency_key = :k"),
            {"s": subject, "k": key},
        )
    ).one_or_none()
    return _item(row) if row else None


async def get_evidence(
    session: AsyncSession, evidence_id: UUID, *, for_update: bool = False
) -> EvidenceItem | None:
    if for_update:
        await session.execute(
            text("SELECT 1 FROM field_evidence_records WHERE id = CAST(:e AS uuid) FOR UPDATE"),
            {"e": str(evidence_id)},
        )
    row = (
        await session.execute(
            text(_SELECT + " WHERE e.id = CAST(:e AS uuid)"), {"e": str(evidence_id)}
        )
    ).one_or_none()
    return _item(row) if row else None


async def supersede(session: AsyncSession, evidence_id: UUID, subject: str, reason: str) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE field_evidence_records
               SET status = 'SUPERSEDED', superseded_by_subject = :s, supersede_reason = :r,
                   superseded_at = clock_timestamp()
             WHERE id = CAST(:e AS uuid) AND status = 'ACTIVE'
            """
        ),
        {"e": str(evidence_id), "s": subject, "r": reason},
    )
    return result.rowcount == 1


async def list_for_survey_lineage(session: AsyncSession, survey_id: UUID) -> list[EvidenceItem]:
    """Evidence of a survey and of every earlier revision it supersedes (oldest first)."""
    rows = await session.execute(
        text(
            """
            WITH RECURSIVE lineage(id) AS (
                SELECT CAST(:s AS uuid)
                UNION ALL
                SELECT p.supersedes_survey_id FROM surveys p JOIN lineage l ON p.id = l.id
                 WHERE p.supersedes_survey_id IS NOT NULL
            )
            """  # noqa: S608 - _SELECT is a constant fragment; values are bound
            + _SELECT
            + " WHERE e.survey_id IN (SELECT id FROM lineage) ORDER BY s.version, e.recorded_at, e.id"
        ),
        {"s": str(survey_id)},
    )
    return [_item(r, viewed_survey=survey_id) for r in rows]


async def list_for_case(session: AsyncSession, case_id: UUID) -> list[EvidenceItem]:
    """Evidence recorded on a resurvey case itself."""
    rows = await session.execute(
        text(_SELECT + " WHERE e.resurvey_case_id = CAST(:c AS uuid) ORDER BY e.recorded_at, e.id"),
        {"c": str(case_id)},
    )
    return [_item(r) for r in rows]


async def list_for_proposal(session: AsyncSession, proposal_id: UUID) -> list[EvidenceItem]:
    rows = await session.execute(
        text(
            _SELECT
            + " WHERE e.boundary_correction_id = CAST(:p AS uuid) ORDER BY e.recorded_at, e.id"
        ),
        {"p": str(proposal_id)},
    )
    return [_item(r) for r in rows]
