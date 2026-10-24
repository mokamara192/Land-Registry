"""Bound SQL access for PR1-M4 citizen applications and documents.

No authorisation belongs here; callers always pass the verified subject and the
service enforces ownership before every read/write. No SQL accepts a caller
bucket or object key. Geometry is a provisional Polygon separate from M3
parcel geometry and is never promoted by this repository.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True, slots=True)
class ApplicationRow:
    id: UUID
    reference_no: str
    applicant_subject: str | None
    applicant_person_id: UUID
    status: str
    version: int
    district_code: str | None
    community_code: str | None
    applicant_name: str | None
    contact_email: str | None
    contact_phone: str | None
    property_description: str | None
    approximate_location: str | None
    proposed_land_use: str | None
    proposed_tenure_type: str | None
    acquisition_basis: str | None
    neighbour_descriptions: str | None
    supporting_notes: str | None
    provisional_geometry: dict[str, Any] | None
    provisional_geometry_report: dict[str, Any] | None
    submitted_at: datetime | None
    submission_idempotency_key: str | None
    created_at: datetime
    updated_at: datetime
    # Submission snapshot (frozen at submission; the officer review view).
    submitted_applicant_name: str | None = None
    submitted_contact_email: str | None = None
    submitted_contact_phone: str | None = None
    # PR1-M6 outcome references. Never internal notes.
    registered_parcel_id: UUID | None = None
    registered_parcel_ref: str | None = None
    # PR1-M7: drives the citizen's plain-language integrity label only.
    registered_parcel_ledger_status: str | None = None
    rejection_reason: str | None = None


@dataclass(frozen=True, slots=True)
class DocumentRow:
    id: UUID
    application_id: UUID
    document_type: str
    version_no: int
    original_filename: str
    object_key: str
    storage_bucket: str
    content_type: str
    size_bytes: int
    sha256: str
    storage_etag: str
    status: str
    uploaded_by_subject: str
    uploaded_at: datetime
    remove_requested_at: datetime | None
    removed_at: datetime | None


@dataclass(frozen=True, slots=True)
class EventRow:
    event_type: str
    occurred_at: datetime


_APPLICATION_SELECT = """
SELECT a.id, a.reference_no, a.applicant_subject, a.applicant_person_id, a.status, a.version,
       d.code AS district_code, c.code AS community_code,
       a.applicant_name, a.contact_email, a.contact_phone, a.property_description,
       a.approximate_location, a.proposed_land_use, a.proposed_tenure_type,
       a.acquisition_basis, a.neighbour_descriptions, a.supporting_notes,
       ST_AsGeoJSON(a.provisional_geometry, 9) AS provisional_geometry,
       a.provisional_geometry_report, a.submitted_at, a.submission_idempotency_key,
       a.created_at, a.updated_at,
       a.submitted_applicant_name, a.submitted_contact_email, a.submitted_contact_phone,
       a.registered_parcel_id, rp.parcel_ref AS registered_parcel_ref,
       rp.ledger_status AS registered_parcel_ledger_status,
       rd.reason AS rejection_reason
  FROM registration_applications a
  LEFT JOIN districts d ON d.id = a.district_id
  LEFT JOIN communities c ON c.id = a.community_id
  LEFT JOIN parcels rp ON rp.id = a.registered_parcel_id
  LEFT JOIN registration_decisions rd ON rd.application_id = a.id AND rd.decision = 'REJECTED'
"""


def _application(row: Any) -> ApplicationRow:
    return ApplicationRow(
        id=row.id,
        reference_no=row.reference_no,
        applicant_subject=row.applicant_subject,
        applicant_person_id=row.applicant_person_id,
        status=row.status,
        version=row.version,
        district_code=row.district_code,
        community_code=row.community_code,
        applicant_name=row.applicant_name,
        contact_email=row.contact_email,
        contact_phone=row.contact_phone,
        property_description=row.property_description,
        approximate_location=row.approximate_location,
        proposed_land_use=row.proposed_land_use,
        proposed_tenure_type=row.proposed_tenure_type,
        acquisition_basis=row.acquisition_basis,
        neighbour_descriptions=row.neighbour_descriptions,
        supporting_notes=row.supporting_notes,
        provisional_geometry=json.loads(row.provisional_geometry)
        if row.provisional_geometry
        else None,
        provisional_geometry_report=row.provisional_geometry_report,
        submitted_at=row.submitted_at,
        submission_idempotency_key=row.submission_idempotency_key,
        created_at=row.created_at,
        updated_at=row.updated_at,
        submitted_applicant_name=row.submitted_applicant_name,
        submitted_contact_email=row.submitted_contact_email,
        submitted_contact_phone=row.submitted_contact_phone,
        registered_parcel_id=row.registered_parcel_id,
        registered_parcel_ref=row.registered_parcel_ref,
        registered_parcel_ledger_status=row.registered_parcel_ledger_status,
        rejection_reason=row.rejection_reason,
    )


def _document(row: Any) -> DocumentRow:
    return DocumentRow(
        id=row.id,
        application_id=row.application_id,
        document_type=row.document_type,
        version_no=row.version_no,
        original_filename=row.original_filename,
        object_key=row.object_key,
        storage_bucket=row.storage_bucket,
        content_type=row.content_type,
        size_bytes=row.size_bytes,
        sha256=row.sha256,
        storage_etag=row.storage_etag,
        status=row.status,
        uploaded_by_subject=row.uploaded_by_subject,
        uploaded_at=row.uploaded_at,
        remove_requested_at=row.remove_requested_at,
        removed_at=row.removed_at,
    )


async def ensure_citizen_profile(session: AsyncSession, subject: str, display_name: str) -> UUID:
    """Return the subject's person ID, creating an immutable synthetic profile once."""
    # Serialise only concurrent first-seen creation of this subject. The lock is
    # deterministic and stays inside the surrounding transaction.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:subject))"), {"subject": subject}
    )
    existing = (
        await session.execute(
            text("SELECT person_id FROM citizen_profiles WHERE keycloak_subject = :subject"),
            {"subject": subject},
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    person_id = (
        await session.execute(
            text("INSERT INTO persons (display_name) VALUES (:name) RETURNING id"),
            {"name": display_name[:200] or "Synthetic citizen"},
        )
    ).scalar_one()
    await session.execute(
        text(
            "INSERT INTO citizen_profiles (keycloak_subject, person_id) "
            "VALUES (:subject, CAST(:person AS uuid))"
        ),
        {"subject": subject, "person": str(person_id)},
    )
    return person_id


async def find_application(
    session: AsyncSession, application_id: UUID, *, for_update: bool = False
) -> ApplicationRow | None:
    sql = _APPLICATION_SELECT + " WHERE a.id = CAST(:id AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF a"
    row = (await session.execute(text(sql), {"id": str(application_id)})).one_or_none()
    return _application(row) if row else None


async def list_applications(
    session: AsyncSession, subject: str, *, page: int, page_size: int
) -> tuple[list[ApplicationRow], int]:
    total = (
        await session.execute(
            text(
                "SELECT count(*) FROM registration_applications WHERE applicant_subject = :subject"
            ),
            {"subject": subject},
        )
    ).scalar_one()
    rows = await session.execute(
        text(
            _APPLICATION_SELECT
            + " WHERE a.applicant_subject = :subject ORDER BY a.updated_at DESC, a.id DESC "
            "LIMIT :limit OFFSET :offset"
        ),
        {"subject": subject, "limit": page_size, "offset": (page - 1) * page_size},
    )
    return [_application(row) for row in rows], total


async def create_application(
    session: AsyncSession, *, person_id: UUID, subject: str
) -> UUID | None:
    """Allocate a six-digit application reference or return None when exhausted."""
    return (
        await session.execute(
            text(
                """
                WITH allocated AS (SELECT nextval('application_ref_seq') AS sequence_no)
                INSERT INTO registration_applications
                    (reference_no, applicant_person_id, applicant_subject, created_by_subject)
                SELECT
                    'APP-' || to_char(current_date, 'YYYY') || '-' ||
                    lpad(allocated.sequence_no::text, 6, '0'),
                    CAST(:person AS uuid), :subject, :subject
                  FROM allocated
                 WHERE allocated.sequence_no <= 999999
                RETURNING id
                """
            ),
            {"person": str(person_id), "subject": subject},
        )
    ).scalar_one_or_none()


async def resolve_geography(
    session: AsyncSession, district_code: str | None, community_code: str | None
) -> tuple[UUID | None, UUID | None]:
    if district_code is None:
        if community_code is not None:
            raise ValueError("community_requires_district")
        return None, None
    district_id = (
        await session.execute(
            text("SELECT id FROM districts WHERE code = :code AND is_active"),
            {"code": district_code},
        )
    ).scalar_one_or_none()
    if district_id is None:
        raise LookupError("district")
    if community_code is None:
        return district_id, None
    community_id = (
        await session.execute(
            text(
                """
                SELECT id FROM communities
                 WHERE district_id = CAST(:district AS uuid) AND code = :code AND is_active
                """
            ),
            {"district": str(district_id), "code": community_code},
        )
    ).scalar_one_or_none()
    if community_id is None:
        raise LookupError("community")
    return district_id, community_id


async def update_draft(
    session: AsyncSession,
    *,
    application_id: UUID,
    expected_version: int,
    values: dict[str, Any],
    district_id: UUID | None,
    community_id: UUID | None,
    provisional_geometry_json: str | None,
    provisional_geometry_report: dict[str, Any] | None,
    geometry_set: bool,
    next_status: str,
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE registration_applications
               SET applicant_name = :applicant_name,
                   contact_email = :contact_email,
                   contact_phone = :contact_phone,
                   district_id = CAST(:district_id AS uuid),
                   community_id = CAST(:community_id AS uuid),
                   property_description = :property_description,
                   approximate_location = :approximate_location,
                   proposed_land_use = :proposed_land_use,
                   proposed_tenure_type = :proposed_tenure_type,
                   acquisition_basis = :acquisition_basis,
                   neighbour_descriptions = :neighbour_descriptions,
                   supporting_notes = :supporting_notes,
                   provisional_geometry = CASE WHEN :geometry_set THEN
                       CASE WHEN CAST(:geometry_json AS text) IS NULL THEN NULL
                            ELSE ST_SetSRID(ST_GeomFromGeoJSON(CAST(:geometry_json AS text)), 4326) END
                   ELSE provisional_geometry END,
                   provisional_geometry_report = CASE WHEN :geometry_set THEN
                       CAST(:geometry_report AS jsonb) ELSE provisional_geometry_report END,
                   status = :status
             WHERE id = CAST(:id AS uuid) AND version = :expected_version
            """
        ),
        {
            "id": str(application_id),
            "expected_version": expected_version,
            "district_id": str(district_id) if district_id else None,
            "community_id": str(community_id) if community_id else None,
            "geometry_json": provisional_geometry_json,
            "geometry_report": json.dumps(provisional_geometry_report)
            if provisional_geometry_report is not None
            else None,
            "geometry_set": geometry_set,
            "status": next_status,
            **values,
        },
    )
    return result.rowcount == 1


async def list_documents(session: AsyncSession, application_id: UUID) -> list[DocumentRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, application_id, document_type, version_no, original_filename, object_key,
                   storage_bucket, content_type, size_bytes, sha256, storage_etag, status,
                   uploaded_by_subject, uploaded_at, remove_requested_at, removed_at
              FROM application_documents
             WHERE application_id = CAST(:id AS uuid)
             ORDER BY uploaded_at, version_no
            """
        ),
        {"id": str(application_id)},
    )
    return [_document(row) for row in rows]


async def list_events(session: AsyncSession, application_id: UUID) -> list[EventRow]:
    rows = await session.execute(
        text(
            """
            SELECT event_type, occurred_at FROM application_events
             WHERE application_id = CAST(:id AS uuid)
             ORDER BY occurred_at, id
            """
        ),
        {"id": str(application_id)},
    )
    return [EventRow(row.event_type, row.occurred_at) for row in rows]


async def add_event(
    session: AsyncSession,
    application_id: UUID,
    event_type: str,
    actor_subject: str,
    data: dict[str, Any],
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO application_events (application_id, event_type, actor_subject, event_data)
            VALUES (CAST(:app AS uuid), :type, :actor, CAST(:data AS jsonb))
            """
        ),
        {
            "app": str(application_id),
            "type": event_type,
            "actor": actor_subject,
            "data": json.dumps(data),
        },
    )


async def insert_document(
    session: AsyncSession,
    *,
    application_id: UUID,
    document_type: str,
    original_filename: str,
    object_key: str,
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
                INSERT INTO application_documents
                    (application_id, document_type, version_no, original_filename, object_key,
                     content_type, size_bytes, sha256, storage_etag, uploaded_by_subject)
                VALUES (
                    CAST(:app AS uuid), :type,
                    COALESCE((SELECT max(version_no) + 1 FROM application_documents
                              WHERE application_id = CAST(:app AS uuid) AND document_type = :type), 1),
                    :filename, :key, :content_type, :size, :sha256, :etag, :subject
                ) RETURNING id
                """
            ),
            {
                "app": str(application_id),
                "type": document_type,
                "filename": original_filename,
                "key": object_key,
                "content_type": content_type,
                "size": size_bytes,
                "sha256": sha256,
                "etag": etag,
                "subject": subject,
            },
        )
    ).scalar_one()


async def find_document(
    session: AsyncSession, document_id: UUID, *, for_update: bool = False
) -> DocumentRow | None:
    sql = (
        "SELECT id, application_id, document_type, version_no, original_filename, object_key, "
        "storage_bucket, content_type, size_bytes, sha256, storage_etag, status, uploaded_by_subject, "
        "uploaded_at, remove_requested_at, removed_at FROM application_documents "
        "WHERE id = CAST(:id AS uuid)"
    )
    if for_update:
        sql += " FOR UPDATE"
    row = (await session.execute(text(sql), {"id": str(document_id)})).one_or_none()
    return _document(row) if row else None


async def request_document_removal(session: AsyncSession, document_id: UUID) -> None:
    await session.execute(
        text(
            """
            UPDATE application_documents
               SET status = 'REMOVE_PENDING', remove_requested_at = now()
             WHERE id = CAST(:id AS uuid) AND status = 'ACTIVE'
            """
        ),
        {"id": str(document_id)},
    )


async def complete_document_removal(session: AsyncSession, document_id: UUID, subject: str) -> None:
    await session.execute(
        text(
            """
            UPDATE application_documents
               SET status = 'REMOVED', removed_at = now(), removed_by_subject = :subject
             WHERE id = CAST(:id AS uuid) AND status = 'REMOVE_PENDING'
            """
        ),
        {"id": str(document_id), "subject": subject},
    )


async def update_application_status(
    session: AsyncSession,
    application_id: UUID,
    expected_version: int,
    status: str,
    *,
    submission_key: str | None = None,
    submitted_snapshot: dict[str, str] | None = None,
) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE registration_applications
               SET status = :status,
                   submission_idempotency_key = COALESCE(:submission_key, submission_idempotency_key),
                   submitted_at = CASE WHEN :status = 'SUBMITTED' THEN now() ELSE submitted_at END,
                   submitted_applicant_name = CASE WHEN :status = 'SUBMITTED' THEN :snapshot_name
                       ELSE submitted_applicant_name END,
                   submitted_contact_email = CASE WHEN :status = 'SUBMITTED' THEN :snapshot_email
                       ELSE submitted_contact_email END,
                   submitted_contact_phone = CASE WHEN :status = 'SUBMITTED' THEN :snapshot_phone
                       ELSE submitted_contact_phone END
             WHERE id = CAST(:id AS uuid) AND version = :expected_version
            """
        ),
        {
            "id": str(application_id),
            "expected_version": expected_version,
            "status": status,
            "submission_key": submission_key,
            "snapshot_name": submitted_snapshot.get("name") if submitted_snapshot else None,
            "snapshot_email": submitted_snapshot.get("email") if submitted_snapshot else None,
            "snapshot_phone": submitted_snapshot.get("phone") if submitted_snapshot else None,
        },
    )
    return result.rowcount == 1


async def insert_submission_notification(
    session: AsyncSession, application_id: UUID, subject: str
) -> None:
    await session.execute(
        text(
            """
            INSERT INTO application_notifications (application_id, recipient_subject, notification_type)
            VALUES (CAST(:app AS uuid), :subject, 'APPLICATION_SUBMITTED')
            ON CONFLICT (application_id, recipient_subject, notification_type) DO NOTHING
            """
        ),
        {"app": str(application_id), "subject": subject},
    )


async def list_documents_for_applications(
    session: AsyncSession, application_ids: list[UUID]
) -> dict[UUID, list[DocumentRow]]:
    """Fetch document metadata for a page of applications in one query."""
    if not application_ids:
        return {}
    rows = await session.execute(
        text(
            """
            SELECT id, application_id, document_type, version_no, original_filename, object_key,
                   storage_bucket, content_type, size_bytes, sha256, storage_etag, status,
                   uploaded_by_subject, uploaded_at, remove_requested_at, removed_at
              FROM application_documents
             WHERE application_id = ANY(CAST(:ids AS uuid[]))
             ORDER BY application_id, uploaded_at, version_no
            """
        ),
        {"ids": [str(application_id) for application_id in application_ids]},
    )
    grouped: dict[UUID, list[DocumentRow]] = {
        application_id: [] for application_id in application_ids
    }
    for row in rows:
        document = _document(row)
        grouped.setdefault(document.application_id, []).append(document)
    return grouped


async def list_events_for_applications(
    session: AsyncSession, application_ids: list[UUID]
) -> dict[UUID, list[EventRow]]:
    """Fetch safe event projections for a page of applications in one query."""
    if not application_ids:
        return {}
    rows = await session.execute(
        text(
            """
            SELECT application_id, event_type, occurred_at FROM application_events
             WHERE application_id = ANY(CAST(:ids AS uuid[]))
             ORDER BY application_id, occurred_at, id
            """
        ),
        {"ids": [str(application_id) for application_id in application_ids]},
    )
    grouped: dict[UUID, list[EventRow]] = {application_id: [] for application_id in application_ids}
    for row in rows:
        grouped.setdefault(row.application_id, []).append(EventRow(row.event_type, row.occurred_at))
    return grouped
