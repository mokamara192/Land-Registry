"""SQL for districts, parcels and surveys (PR1-M3).

Plain SQLAlchemy Core with bound parameters throughout. Geometry enters as
GeoJSON text parsed by PostGIS and leaves as GeoJSON produced by PostGIS.
Measured values are never written from here: the database computes them.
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


@dataclass(frozen=True, slots=True)
class DistrictRow:
    id: UUID
    code: str
    name: str
    boundary_source: str


@dataclass(frozen=True, slots=True)
class ParcelRow:
    id: UUID
    parcel_ref: str
    district_code: str
    community_code: str | None
    status: str
    land_use: str | None
    tenure_type: str | None
    geometry: dict[str, Any]
    area_sqm: Decimal
    perimeter_m: Decimal
    measurement_srid: int
    measured_at: datetime
    data_origin: str
    created_at: datetime
    updated_at: datetime
    # PR1-M6 registration provenance. `ledger_status` is NOT_ANCHORED until M7.
    registration_application_id: UUID | None = None
    source_survey_id: UUID | None = None
    registered_at: datetime | None = None
    ledger_status: str = "NOT_ANCHORED"


@dataclass(frozen=True, slots=True)
class SurveyRow:
    id: UUID
    parcel_id: UUID | None
    registration_application_id: UUID | None
    survey_purpose: str
    status: str
    capture_method: str
    version: int
    assigned_surveyor_subject: str
    horizontal_accuracy_target_m: Decimal | None
    draft_geometry: dict[str, Any] | None
    started_at: datetime | None
    completed_at: datetime | None
    submitted_at: datetime | None
    created_at: datetime


# ---------------------------------------------------------------------------
# Reference geography
# ---------------------------------------------------------------------------
async def list_districts(
    session: AsyncSession,
) -> list[tuple[DistrictRow, list[tuple[str, str, bool]]]]:
    districts = (
        await session.execute(
            text(
                "SELECT id, code, name, boundary_source FROM districts WHERE is_active ORDER BY code"
            )
        )
    ).all()
    communities = (
        await session.execute(
            text(
                """
                SELECT district_id, code, name, is_synthetic
                  FROM communities WHERE is_active ORDER BY code
                """
            )
        )
    ).all()
    by_district: dict[UUID, list[tuple[str, str, bool]]] = {}
    for c in communities:
        by_district.setdefault(c.district_id, []).append((c.code, c.name, c.is_synthetic))
    return [
        (DistrictRow(d.id, d.code, d.name, d.boundary_source), by_district.get(d.id, []))
        for d in districts
    ]


async def find_district_by_code(session: AsyncSession, code: str) -> DistrictRow | None:
    row = (
        await session.execute(
            text(
                "SELECT id, code, name, boundary_source FROM districts WHERE code = :code AND is_active"
            ),
            {"code": code},
        )
    ).one_or_none()
    return DistrictRow(row.id, row.code, row.name, row.boundary_source) if row else None


async def find_community_id(session: AsyncSession, district_id: UUID, code: str) -> UUID | None:
    return (
        await session.execute(
            text(
                """
                SELECT id FROM communities
                 WHERE district_id = CAST(:district_id AS uuid) AND code = :code AND is_active
                """
            ),
            {"district_id": str(district_id), "code": code},
        )
    ).scalar_one_or_none()


# ---------------------------------------------------------------------------
# Parcels
# ---------------------------------------------------------------------------
_PARCEL_SELECT = """
    SELECT p.id, p.parcel_ref, d.code AS district_code, c.code AS community_code, p.status,
           p.land_use, p.tenure_type, ST_AsGeoJSON(p.geometry, 9) AS geometry,
           p.area_sqm, p.perimeter_m, p.measurement_srid, p.measured_at, p.data_origin,
           p.created_at, p.updated_at, p.registration_application_id, p.source_survey_id,
           p.registered_at, p.ledger_status
      FROM parcels p
      JOIN districts d ON d.id = p.district_id
      LEFT JOIN communities c ON c.id = p.community_id
"""


def _parcel(row: Any) -> ParcelRow:
    return ParcelRow(
        id=row.id,
        parcel_ref=row.parcel_ref,
        district_code=row.district_code,
        community_code=row.community_code,
        status=row.status,
        land_use=row.land_use,
        tenure_type=row.tenure_type,
        geometry=json.loads(row.geometry),
        area_sqm=row.area_sqm,
        perimeter_m=row.perimeter_m,
        measurement_srid=row.measurement_srid,
        measured_at=row.measured_at,
        data_origin=row.data_origin,
        created_at=row.created_at,
        updated_at=row.updated_at,
        registration_application_id=row.registration_application_id,
        source_survey_id=row.source_survey_id,
        registered_at=row.registered_at,
        ledger_status=row.ledger_status,
    )


async def get_parcel(session: AsyncSession, parcel_id: UUID) -> ParcelRow | None:
    row = (
        await session.execute(
            text(_PARCEL_SELECT + " WHERE p.id = CAST(:id AS uuid)"), {"id": str(parcel_id)}
        )
    ).one_or_none()
    return _parcel(row) if row else None


async def insert_parcel(
    session: AsyncSession,
    *,
    district: DistrictRow,
    community_id: UUID | None,
    geojson: str,
    storage_srid: int,
    measurement_srid: int,
    land_use: str | None,
    tenure_type: str | None,
    data_origin: str,
    created_by_subject: str,
) -> UUID:
    """Insert a PROVISIONAL parcel. Area, perimeter and measured_at are set by trigger."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO parcels
                    (parcel_ref, district_id, community_id, geometry, measurement_srid,
                     land_use, tenure_type, data_origin, created_by_subject)
                VALUES (
                    'SL-' || :district_code || '-' || lpad(nextval('parcel_ref_seq')::text, 6, '0'),
                    CAST(:district_id AS uuid), CAST(:community_id AS uuid),
                    ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj AS text)), CAST(:srid AS integer))),
                    CAST(:msrid AS integer), :land_use, :tenure_type, :data_origin, :subject)
                RETURNING id
                """
            ),
            {
                "district_code": district.code,
                "district_id": str(district.id),
                "community_id": str(community_id) if community_id else None,
                "gj": geojson,
                "srid": storage_srid,
                "msrid": measurement_srid,
                "land_use": land_use,
                "tenure_type": tenure_type,
                "data_origin": data_origin,
                "subject": created_by_subject,
            },
        )
    ).scalar_one()


async def parcel_exists(session: AsyncSession, parcel_id: UUID) -> bool:
    return bool(
        (
            await session.execute(
                text("SELECT EXISTS (SELECT 1 FROM parcels WHERE id = CAST(:id AS uuid))"),
                {"id": str(parcel_id)},
            )
        ).scalar()
    )


# ---------------------------------------------------------------------------
# Surveys
# ---------------------------------------------------------------------------
_SURVEY_SELECT = """
    SELECT s.id, s.parcel_id, s.registration_application_id, s.survey_purpose, s.status,
           s.capture_method, s.capture_version AS version, s.assigned_surveyor_subject, s.horizontal_accuracy_target_m,
           ST_AsGeoJSON(s.draft_geometry, 9) AS draft_geometry,
           s.started_at, s.completed_at, s.submitted_at, s.created_at
      FROM surveys s
"""


def _survey(row: Any) -> SurveyRow:
    return SurveyRow(
        id=row.id,
        parcel_id=row.parcel_id,
        registration_application_id=row.registration_application_id,
        survey_purpose=row.survey_purpose,
        status=row.status,
        capture_method=row.capture_method,
        version=row.version,
        assigned_surveyor_subject=row.assigned_surveyor_subject,
        horizontal_accuracy_target_m=row.horizontal_accuracy_target_m,
        draft_geometry=json.loads(row.draft_geometry) if row.draft_geometry else None,
        started_at=row.started_at,
        completed_at=row.completed_at,
        submitted_at=row.submitted_at,
        created_at=row.created_at,
    )


async def get_survey(
    session: AsyncSession, survey_id: UUID, *, for_update: bool = False
) -> SurveyRow | None:
    sql = _SURVEY_SELECT + " WHERE s.id = CAST(:id AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF s"
    row = (await session.execute(text(sql), {"id": str(survey_id)})).one_or_none()
    return _survey(row) if row else None


async def insert_survey(session: AsyncSession, values: dict[str, Any]) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO surveys
                    (parcel_id, registration_application_id, survey_purpose,
                     assigned_surveyor_subject, assigned_by_subject, capture_method,
                     horizontal_accuracy_target_m, notes, client_survey_uuid)
                VALUES (CAST(:parcel_id AS uuid), CAST(:application_id AS uuid), :purpose,
                        :surveyor, :assigned_by, :capture_method,
                        :accuracy_target, :notes, CAST(:client_uuid AS uuid))
                RETURNING id
                """
            ),
            values,
        )
    ).scalar_one()


async def list_survey_points(session: AsyncSession, survey_id: UUID) -> list[Any]:
    return list(
        (
            await session.execute(
                text(
                    """
                    SELECT sequence, latitude, longitude, altitude_m, horizontal_accuracy_m,
                           vertical_accuracy_m, captured_at, source
                      FROM survey_points WHERE survey_id = CAST(:id AS uuid) ORDER BY sequence
                    """
                ),
                {"id": str(survey_id)},
            )
        ).all()
    )


async def insert_survey_points(
    session: AsyncSession, survey_id: UUID, points: list[dict[str, Any]]
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO survey_points
                (survey_id, sequence, latitude, longitude, altitude_m, horizontal_accuracy_m,
                 vertical_accuracy_m, captured_at, source)
            VALUES (CAST(:survey_id AS uuid), :sequence, :latitude, :longitude, :altitude_m,
                    :horizontal_accuracy_m, :vertical_accuracy_m, :captured_at, :source)
            """
        ),
        [{"survey_id": str(survey_id), **p} for p in points],
    )


async def refresh_survey_draft(session: AsyncSession, survey_id: UUID) -> None:
    """Rebuild the draft polygon from the points and move ASSIGNED -> IN_PROGRESS."""
    await session.execute(
        text(
            """
            UPDATE surveys
               SET draft_geometry = sl_survey_draft_polygon(id),
                   status = CASE WHEN status = 'ASSIGNED' THEN 'IN_PROGRESS' ELSE status END,
                   started_at = COALESCE(started_at, now()),
                   capture_version = capture_version + 1
             WHERE id = CAST(:id AS uuid)
            """
        ),
        {"id": str(survey_id)},
    )


# ---------------------------------------------------------------------------
# PR1-M5 surveyor workflow
# ---------------------------------------------------------------------------
async def list_assigned_surveys(
    session: AsyncSession, subject: str, updated_since: datetime | None
) -> list[Any]:
    # PR2-M3 C-7: `qa.*` is the authoritative QA return that opened this revision, read from
    # survey_qa_reviews (append-only; UNIQUE successor_survey_id), never from the free-text
    # instructions. It exists only if the predecessor of this revision is QA_RETURNED by a
    # RETURNED review naming this revision as its successor, and was assigned to the same
    # surveyor. Only the returned revision number and the shared reason are selected.
    rows = await session.execute(
        text(
            """
            SELECT s.id, s.survey_purpose, s.status, s.capture_method, s.capture_version,
                   s.horizontal_accuracy_target_m, s.assignment_instructions, s.updated_at,
                   (SELECT count(*) FROM survey_points p WHERE p.survey_id = s.id) AS point_count,
                   qa.survey_revision AS qa_returned_revision,
                   qa.reason AS qa_return_reason
              FROM surveys s
              LEFT JOIN LATERAL (
                   SELECT q.survey_revision, q.reason
                     FROM survey_qa_reviews q
                     JOIN surveys prev ON prev.id = q.survey_id
                    WHERE q.successor_survey_id = s.id
                      AND q.decision = 'RETURNED'
                      AND q.survey_id = s.supersedes_survey_id
                      AND prev.status = 'QA_RETURNED'
                      AND prev.assigned_surveyor_subject = s.assigned_surveyor_subject
              ) qa ON true
             WHERE s.assigned_surveyor_subject = :subject
               AND s.status IN ('ASSIGNED', 'IN_PROGRESS')
               AND (
                    CAST(:updated_since AS timestamptz) IS NULL
                    OR s.updated_at > CAST(:updated_since AS timestamptz)
               )
             ORDER BY s.updated_at DESC, s.id DESC
            """
        ),
        {"subject": subject, "updated_since": updated_since},
    )
    return list(rows)


async def get_m5_survey(
    session: AsyncSession, survey_id: UUID, *, for_update: bool = False
) -> Any | None:
    sql = """
        SELECT id, assigned_surveyor_subject, status, capture_version,
               ST_AsGeoJSON(draft_geometry, 9) AS draft_geometry,
               parcel_id, submitted_at, completed_at, updated_at
          FROM surveys WHERE id = CAST(:id AS uuid)
    """
    if for_update:
        sql += " FOR UPDATE"
    return (await session.execute(text(sql), {"id": str(survey_id)})).one_or_none()


async def list_m5_points(session: AsyncSession, survey_id: UUID) -> list[Any]:
    rows = await session.execute(
        text(
            """
            SELECT sequence, latitude, longitude, altitude_m, horizontal_accuracy_m,
                   vertical_accuracy_m, captured_at, source
              FROM survey_points WHERE survey_id = CAST(:id AS uuid) ORDER BY sequence
            """
        ),
        {"id": str(survey_id)},
    )
    return list(rows.all())


async def find_idempotency(
    session: AsyncSession, survey_id: UUID, operation: str, key: str
) -> Any | None:
    return (
        await session.execute(
            text(
                """
                SELECT request_sha256, result_capture_version, result_photo_id
                  FROM survey_idempotency_records
                 WHERE survey_id = CAST(:survey AS uuid)
                   AND operation = :operation AND idempotency_key = :key
                """
            ),
            {"survey": str(survey_id), "operation": operation, "key": key},
        )
    ).one_or_none()


async def get_photo_idempotency_result(
    session: AsyncSession, survey_id: UUID, key: str
) -> Any | None:
    return (
        await session.execute(
            text(
                """
                SELECT p.id, p.content_type, p.size_bytes, p.sha256, p.uploaded_at,
                       r.result_capture_version
                  FROM survey_idempotency_records r
                  JOIN survey_photos p ON p.id = r.result_photo_id
                 WHERE r.survey_id = CAST(:survey AS uuid)
                   AND r.operation = 'PHOTO_UPLOAD' AND r.idempotency_key = :key
                """
            ),
            {"survey": str(survey_id), "key": key},
        )
    ).one_or_none()


async def add_idempotency(
    session: AsyncSession,
    survey_id: UUID,
    operation: str,
    key: str,
    request_hash: str,
    result_version: int,
    *,
    result_photo_id: UUID | None = None,
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO survey_idempotency_records
                (survey_id, operation, idempotency_key, request_sha256, result_capture_version,
                 result_photo_id)
            VALUES (CAST(:survey AS uuid), :operation, :key, :hash, :version,
                    CAST(:photo AS uuid))
            """
        ),
        {
            "survey": str(survey_id),
            "operation": operation,
            "key": key,
            "hash": request_hash,
            "version": result_version,
            "photo": str(result_photo_id) if result_photo_id is not None else None,
        },
    )


async def append_sync_points(
    session: AsyncSession, survey_id: UUID, points: list[dict[str, Any]]
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO survey_points
                (survey_id, client_point_uuid, sequence, latitude, longitude, altitude_m,
                 horizontal_accuracy_m, vertical_accuracy_m, captured_at, source)
            VALUES (CAST(:survey_id AS uuid), CAST(:client_point_uuid AS uuid), :sequence,
                    :latitude, :longitude, :altitude_m, :horizontal_accuracy_m,
                    :vertical_accuracy_m, :captured_at, :source)
            """
        ),
        [{"survey_id": str(survey_id), **point} for point in points],
    )


async def advance_capture(session: AsyncSession, survey_id: UUID) -> None:
    await session.execute(
        text(
            """
            UPDATE surveys
               SET draft_geometry = sl_survey_draft_polygon(id),
                   status = CASE WHEN status = 'ASSIGNED' THEN 'IN_PROGRESS' ELSE status END,
                   started_at = COALESCE(started_at, now()),
                   capture_version = capture_version + 1
             WHERE id = CAST(:id AS uuid)
            """
        ),
        {"id": str(survey_id)},
    )


async def submit_for_review(session: AsyncSession, survey_id: UUID, key: str) -> None:
    await session.execute(
        text(
            """
            UPDATE surveys
               SET status = 'SUBMITTED_FOR_REVIEW',
                   completed_at = COALESCE(completed_at, now()),
                   submitted_at = now(),
                   submission_idempotency_key = :key,
                   capture_version = capture_version + 1
             WHERE id = CAST(:id AS uuid)
            """
        ),
        {"id": str(survey_id), "key": key},
    )


async def insert_survey_photo(
    session: AsyncSession,
    survey_id: UUID,
    key: str,
    content_type: str,
    size_bytes: int,
    sha256: str,
    etag: str,
    subject: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO survey_photos
                    (survey_id, object_key, content_type, size_bytes, sha256,
                     storage_etag, uploaded_by_subject)
                VALUES (CAST(:survey AS uuid), :key, :type, :size, :sha, :etag, :subject)
                RETURNING id
                """
            ),
            {
                "survey": str(survey_id),
                "key": key,
                "type": content_type,
                "size": size_bytes,
                "sha": sha256,
                "etag": etag,
                "subject": subject,
            },
        )
    ).scalar_one()
