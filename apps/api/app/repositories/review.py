"""Bound SQL for PR1-M6 officer review, survey decisions and registration.

No authorisation lives here: the review service checks capabilities, state,
versions and separation of duties before calling any write. Every write relies
on the 0009 database guards as an independent backstop.

Geometry is never taken from a caller. The accepted survey geometry is copied
inside the database from the submitted survey, and the registered parcel
geometry is copied from that accepted copy.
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

#: Advisory lock key shared with the `sl_parcels_no_interior_overlap` trigger.
PARCEL_SPATIAL_LOCK = "sl_dlrbvp.parcels.spatial"

#: Sort keys the review queue accepts (also enforced by the router schema).
QUEUE_SORT_KEYS: frozenset[str] = frozenset({"submittedAt", "updatedAt"})

# PR2-M1: the caller's jurisdiction is part of the query, never a post-filter.
_QUEUE_SCOPE = scope_sql("a.district_id", "a.community_id", "c.administrative_area_id")

_QUEUE_COUNT_SQL = text(
    f"""
    SELECT count(*)
      FROM registration_applications a
      LEFT JOIN districts d ON d.id = a.district_id
      LEFT JOIN communities c ON c.id = a.community_id
     WHERE a.status = ANY(CAST(:statuses AS text[]))
       AND (CAST(:district AS text) IS NULL OR d.code = CAST(:district AS text))
       AND (CAST(:community AS text) IS NULL OR c.code = CAST(:community AS text))
       AND (CAST(:reference AS text) IS NULL
            OR a.reference_no LIKE CAST(:reference AS text) || '%')
       AND {_QUEUE_SCOPE}
    """  # noqa: S608 - _QUEUE_SCOPE is a constant fragment; values are bound
)

_QUEUE_PAGE_SQL = text(
    f"""
    SELECT a.id, a.reference_no, a.status, a.version, d.code AS district_code,
           c.code AS community_code, a.submitted_at, a.updated_at,
           (SELECT count(*) FROM surveys s WHERE s.registration_application_id = a.id)
               AS survey_count,
           ls.id AS latest_survey_id, ls.status AS latest_survey_status
      FROM registration_applications a
      LEFT JOIN districts d ON d.id = a.district_id
      LEFT JOIN communities c ON c.id = a.community_id
      LEFT JOIN LATERAL (
          SELECT s.id, s.status FROM surveys s
           WHERE s.registration_application_id = a.id
           ORDER BY s.created_at DESC, s.version DESC
           LIMIT 1
      ) ls ON true
     WHERE a.status = ANY(CAST(:statuses AS text[]))
       AND (CAST(:district AS text) IS NULL OR d.code = CAST(:district AS text))
       AND (CAST(:community AS text) IS NULL OR c.code = CAST(:community AS text))
       AND (CAST(:reference AS text) IS NULL
            OR a.reference_no LIKE CAST(:reference AS text) || '%')
       AND {_QUEUE_SCOPE}
     ORDER BY
           CASE WHEN CAST(:sort AS text) = 'submittedAt' AND CAST(:descending AS boolean)
                THEN a.submitted_at END DESC NULLS LAST,
           CASE WHEN CAST(:sort AS text) = 'submittedAt' AND NOT CAST(:descending AS boolean)
                THEN a.submitted_at END ASC NULLS LAST,
           CASE WHEN CAST(:sort AS text) = 'updatedAt' AND CAST(:descending AS boolean)
                THEN a.updated_at END DESC NULLS LAST,
           CASE WHEN CAST(:sort AS text) = 'updatedAt' AND NOT CAST(:descending AS boolean)
                THEN a.updated_at END ASC NULLS LAST,
           a.id
     LIMIT :limit OFFSET :offset
    """  # noqa: S608 - _QUEUE_SCOPE is a constant fragment; values are bound
)


@dataclass(frozen=True, slots=True)
class QueueRow:
    id: UUID
    reference_no: str
    status: str
    version: int
    district_code: str | None
    community_code: str | None
    submitted_at: datetime | None
    updated_at: datetime
    survey_count: int
    latest_survey_id: UUID | None
    latest_survey_status: str | None


@dataclass(frozen=True, slots=True)
class ReviewSurveyRow:
    id: UUID
    registration_application_id: UUID | None
    parcel_id: UUID | None
    revision: int
    capture_version: int
    status: str
    survey_purpose: str
    capture_method: str
    assigned_surveyor_subject: str
    assigned_by_subject: str
    supersedes_survey_id: UUID | None
    notes: str | None
    assignment_instructions: str | None
    horizontal_accuracy_target_m: Decimal | None
    draft_geometry: dict[str, Any] | None
    started_at: datetime | None
    completed_at: datetime | None
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    point_count: int
    photo_count: int


@dataclass(frozen=True, slots=True)
class SurveyReviewRow:
    id: UUID
    survey_id: UUID
    #: Exactly one parent (PR2-M3 `survey_reviews_one_parent`): an application, or a
    #: resurvey case (`resurvey_case_id`).
    application_id: UUID | None
    decision: str
    survey_capture_version: int
    survey_revision: int
    accepted_geometry: dict[str, Any] | None
    area_sqm: Decimal | None
    perimeter_m: Decimal | None
    measurement_srid: int | None
    validation_report: dict[str, Any]
    reason: str | None
    internal_note: str | None
    successor_survey_id: UUID | None
    decided_by_subject: str
    decided_at: datetime
    idempotency_key: str
    request_sha256: str
    resurvey_case_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class RegistrationDecisionRow:
    id: UUID
    application_id: UUID
    decision: str
    application_version: int
    survey_review_id: UUID | None
    survey_id: UUID | None
    parcel_id: UUID | None
    interest_type: str | None
    final_validation_report: dict[str, Any] | None
    reason: str | None
    internal_note: str | None
    decided_by_subject: str
    decided_at: datetime
    idempotency_key: str
    request_sha256: str


@dataclass(frozen=True, slots=True)
class StatusHistoryRow:
    from_status: str
    to_status: str
    action: str
    actor_subject: str
    actor_capability: str
    reason: str | None
    survey_id: UUID | None
    parcel_id: UUID | None
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class PhotoRow:
    id: UUID
    survey_id: UUID
    object_key: str
    content_type: str
    size_bytes: int
    sha256: str
    status: str
    uploaded_at: datetime


@dataclass(frozen=True, slots=True)
class NearbyParcelRow:
    id: UUID
    parcel_ref: str
    status: str
    geometry: dict[str, Any]


@dataclass(frozen=True, slots=True)
class InterestRow:
    id: UUID
    party_type: str
    party_name: str
    interest_type: str
    share_numerator: int
    share_denominator: int
    start_date: Any
    end_date: Any
    is_current: bool
    source_event: str
    registration_decision_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class OwnershipHistoryRow:
    ownership_interest_id: UUID
    event_type: str
    effective_on: Any
    recorded_by_subject: str
    recorded_at: datetime


def _json(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
async def application_status(session: AsyncSession, application_id: UUID) -> str | None:
    return (
        await session.execute(
            text("SELECT status FROM registration_applications WHERE id = CAST(:id AS uuid)"),
            {"id": str(application_id)},
        )
    ).scalar_one_or_none()


@dataclass(frozen=True, slots=True)
class AssignmentTarget:
    status: str
    version: int
    open_survey_count: int


async def lock_application_for_assignment(
    session: AsyncSession, application_id: UUID
) -> AssignmentTarget | None:
    """Lock the application row and count its surveys still open for field work."""
    row = (
        await session.execute(
            text(
                """
                SELECT a.status, a.version,
                       (SELECT count(*) FROM surveys s
                         WHERE s.registration_application_id = a.id
                           AND s.status IN ('ASSIGNED', 'IN_PROGRESS', 'SUBMITTED_FOR_REVIEW',
                                            'QA_IN_REVIEW', 'QA_APPROVED'))
                           AS open_surveys
                  FROM registration_applications a
                 WHERE a.id = CAST(:id AS uuid)
                   FOR UPDATE OF a
                """
            ),
            {"id": str(application_id)},
        )
    ).one_or_none()
    if row is None:
        return None
    return AssignmentTarget(row.status, row.version, row.open_surveys)


async def application_geography(
    session: AsyncSession, application_id: UUID
) -> tuple[UUID | None, UUID | None, str | None]:
    row = (
        await session.execute(
            text(
                """
                SELECT a.district_id, a.community_id, d.code AS district_code
                  FROM registration_applications a
                  LEFT JOIN districts d ON d.id = a.district_id
                 WHERE a.id = CAST(:id AS uuid)
                """
            ),
            {"id": str(application_id)},
        )
    ).one()
    return row.district_id, row.community_id, row.district_code


async def review_queue(
    session: AsyncSession,
    *,
    statuses: list[str],
    district_code: str | None,
    community_code: str | None,
    reference_prefix: str | None,
    sort: str,
    descending: bool,
    page: int,
    page_size: int,
    scope: ScopeSet,
) -> tuple[list[QueueRow], int]:
    if sort not in QUEUE_SORT_KEYS:
        raise ValueError(f"unsupported queue sort: {sort}")
    # Fully static SQL: sort key and direction are bound parameters selecting
    # one CASE branch, so nothing caller-influenced is ever spliced into text.
    params: dict[str, Any] = {
        "statuses": statuses,
        "district": district_code,
        "community": community_code,
        "reference": reference_prefix,
        "sort": sort,
        "descending": descending,
        **scope.sql_params(),
    }
    total = (await session.execute(_QUEUE_COUNT_SQL, params)).scalar_one()
    rows = await session.execute(
        _QUEUE_PAGE_SQL, {**params, "limit": page_size, "offset": (page - 1) * page_size}
    )
    return [
        QueueRow(
            id=r.id,
            reference_no=r.reference_no,
            status=r.status,
            version=r.version,
            district_code=r.district_code,
            community_code=r.community_code,
            submitted_at=r.submitted_at,
            updated_at=r.updated_at,
            survey_count=r.survey_count,
            latest_survey_id=r.latest_survey_id,
            latest_survey_status=r.latest_survey_status,
        )
        for r in rows
    ], total


async def update_review_status(
    session: AsyncSession,
    application_id: UUID,
    expected_version: int,
    status: str,
    *,
    registered_parcel_id: UUID | None = None,
) -> bool:
    """Optimistic-concurrency status change. The 0009 guard re-checks the matrix."""
    result = await session.execute(
        text(
            """
            UPDATE registration_applications
               SET status = :status,
                   registered_parcel_id = COALESCE(CAST(:parcel AS uuid), registered_parcel_id)
             WHERE id = CAST(:id AS uuid) AND version = :version
            """
        ),
        {
            "id": str(application_id),
            "version": expected_version,
            "status": status,
            "parcel": str(registered_parcel_id) if registered_parcel_id else None,
        },
    )
    return result.rowcount == 1


async def insert_status_history(
    session: AsyncSession,
    *,
    application_id: UUID,
    from_status: str,
    to_status: str,
    action: str,
    actor_subject: str,
    actor_capability: str,
    reason: str | None = None,
    survey_id: UUID | None = None,
    parcel_id: UUID | None = None,
) -> None:
    """Append a workflow transition to the existing M4 `application_events` log.

    The event type is the action itself, so one row is both the lifecycle event
    and the history record the 0009 deferred trigger requires.
    """
    await session.execute(
        text(
            """
            INSERT INTO application_events
                (application_id, event_type, actor_subject, event_data, from_status,
                 to_status, actor_capability, reason, survey_id, parcel_id)
            VALUES (CAST(:app AS uuid), :action, :actor, CAST(:data AS jsonb), :from_status,
                    :to_status, :capability, :reason, CAST(:survey AS uuid),
                    CAST(:parcel AS uuid))
            """
        ),
        {
            "app": str(application_id),
            "from_status": from_status,
            "to_status": to_status,
            "action": action,
            "actor": actor_subject,
            "data": json.dumps(
                {
                    "surveyId": str(survey_id) if survey_id else None,
                    "parcelId": str(parcel_id) if parcel_id else None,
                }
            ),
            "capability": actor_capability,
            "reason": reason,
            "survey": str(survey_id) if survey_id else None,
            "parcel": str(parcel_id) if parcel_id else None,
        },
    )


async def list_status_history(
    session: AsyncSession, application_id: UUID
) -> list[StatusHistoryRow]:
    rows = await session.execute(
        text(
            """
            SELECT from_status, to_status, event_type AS action, actor_subject,
                   actor_capability, reason, survey_id, parcel_id, occurred_at
              FROM application_events
             WHERE application_id = CAST(:app AS uuid) AND to_status IS NOT NULL
             ORDER BY occurred_at, id
            """
        ),
        {"app": str(application_id)},
    )
    return [
        StatusHistoryRow(
            from_status=r.from_status,
            to_status=r.to_status,
            action=r.action,
            actor_subject=r.actor_subject,
            actor_capability=r.actor_capability,
            reason=r.reason,
            survey_id=r.survey_id,
            parcel_id=r.parcel_id,
            occurred_at=r.occurred_at,
        )
        for r in rows
    ]


async def insert_notification(
    session: AsyncSession, application_id: UUID, recipient_subject: str, notification_type: str
) -> None:
    """Persist an internal notification record. Delivery channels are out of PR1 scope."""
    await session.execute(
        text(
            """
            INSERT INTO application_notifications
                (application_id, recipient_subject, notification_type)
            VALUES (CAST(:app AS uuid), :subject, :type)
            ON CONFLICT (application_id, recipient_subject, notification_type) DO NOTHING
            """
        ),
        {"app": str(application_id), "subject": recipient_subject, "type": notification_type},
    )


# ---------------------------------------------------------------------------
# Surveys
# ---------------------------------------------------------------------------
_REVIEW_SURVEY_SELECT = """
    SELECT s.id, s.registration_application_id, s.parcel_id, s.version AS revision,
           s.capture_version, s.status, s.survey_purpose, s.capture_method,
           s.assigned_surveyor_subject, s.assigned_by_subject, s.supersedes_survey_id,
           s.notes, s.assignment_instructions, s.horizontal_accuracy_target_m,
           ST_AsGeoJSON(s.draft_geometry, 9) AS draft_geometry,
           s.started_at, s.completed_at, s.submitted_at, s.created_at, s.updated_at,
           (SELECT count(*) FROM survey_points p WHERE p.survey_id = s.id) AS point_count,
           (SELECT count(*) FROM survey_photos ph
             WHERE ph.survey_id = s.id AND ph.status = 'ACTIVE') AS photo_count
      FROM surveys s
"""


def _review_survey(r: Any) -> ReviewSurveyRow:
    return ReviewSurveyRow(
        id=r.id,
        registration_application_id=r.registration_application_id,
        parcel_id=r.parcel_id,
        revision=r.revision,
        capture_version=r.capture_version,
        status=r.status,
        survey_purpose=r.survey_purpose,
        capture_method=r.capture_method,
        assigned_surveyor_subject=r.assigned_surveyor_subject,
        assigned_by_subject=r.assigned_by_subject,
        supersedes_survey_id=r.supersedes_survey_id,
        notes=r.notes,
        assignment_instructions=r.assignment_instructions,
        horizontal_accuracy_target_m=r.horizontal_accuracy_target_m,
        draft_geometry=_json(r.draft_geometry),
        started_at=r.started_at,
        completed_at=r.completed_at,
        submitted_at=r.submitted_at,
        created_at=r.created_at,
        updated_at=r.updated_at,
        point_count=r.point_count,
        photo_count=r.photo_count,
    )


async def get_review_survey(
    session: AsyncSession, survey_id: UUID, *, for_update: bool = False
) -> ReviewSurveyRow | None:
    sql = _REVIEW_SURVEY_SELECT + " WHERE s.id = CAST(:id AS uuid)"
    if for_update:
        sql += " FOR UPDATE OF s"
    row = (await session.execute(text(sql), {"id": str(survey_id)})).one_or_none()
    return _review_survey(row) if row else None


async def list_application_surveys(
    session: AsyncSession, application_id: UUID
) -> list[ReviewSurveyRow]:
    rows = await session.execute(
        text(
            _REVIEW_SURVEY_SELECT + " WHERE s.registration_application_id = CAST(:app AS uuid)"
            " ORDER BY s.created_at, s.version"
        ),
        {"app": str(application_id)},
    )
    return [_review_survey(r) for r in rows]


async def insert_successor_survey(
    session: AsyncSession, survey: ReviewSurveyRow, assigned_by_subject: str, instructions: str
) -> UUID:
    """Open the next survey revision. The submitted revision is never reopened."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO surveys
                    (registration_application_id, parcel_id, survey_purpose,
                     assigned_surveyor_subject, assigned_by_subject, capture_method, version,
                     supersedes_survey_id, horizontal_accuracy_target_m, assignment_instructions)
                SELECT s.registration_application_id, s.parcel_id, s.survey_purpose,
                       s.assigned_surveyor_subject, :assigned_by, s.capture_method, s.version + 1,
                       s.id, s.horizontal_accuracy_target_m, :instructions
                  FROM surveys s
                 WHERE s.id = CAST(:id AS uuid)
                RETURNING id
                """
            ),
            {
                "id": str(survey.id),
                "assigned_by": assigned_by_subject,
                "instructions": instructions[:2000],
            },
        )
    ).scalar_one()


async def set_survey_decision(session: AsyncSession, survey_id: UUID, status: str) -> bool:
    result = await session.execute(
        text(
            """
            UPDATE surveys SET status = :status
             WHERE id = CAST(:id AS uuid) AND status IN ('SUBMITTED_FOR_REVIEW', 'QA_APPROVED')
            """
        ),
        {"id": str(survey_id), "status": status},
    )
    return result.rowcount == 1


async def list_survey_photos(session: AsyncSession, survey_id: UUID) -> list[PhotoRow]:
    rows = await session.execute(
        text(
            """
            SELECT id, survey_id, object_key, content_type, size_bytes, sha256, status, uploaded_at
              FROM survey_photos
             WHERE survey_id = CAST(:id AS uuid)
             ORDER BY uploaded_at, id
            """
        ),
        {"id": str(survey_id)},
    )
    return [
        PhotoRow(
            r.id,
            r.survey_id,
            r.object_key,
            r.content_type,
            r.size_bytes,
            r.sha256,
            r.status,
            r.uploaded_at,
        )
        for r in rows
    ]


async def find_survey_photo(session: AsyncSession, photo_id: UUID) -> PhotoRow | None:
    r = (
        await session.execute(
            text(
                """
                SELECT id, survey_id, object_key, content_type, size_bytes, sha256, status,
                       uploaded_at
                  FROM survey_photos WHERE id = CAST(:id AS uuid)
                """
            ),
            {"id": str(photo_id)},
        )
    ).one_or_none()
    if r is None:
        return None
    return PhotoRow(
        r.id,
        r.survey_id,
        r.object_key,
        r.content_type,
        r.size_bytes,
        r.sha256,
        r.status,
        r.uploaded_at,
    )


async def nearby_parcels(
    session: AsyncSession, geometry: dict[str, Any], *, margin_deg: float = 0.002, limit: int = 50
) -> list[NearbyParcelRow]:
    """Active parcels near a geometry, for the officer comparison map only."""
    rows = await session.execute(
        text(
            """
            WITH area AS (
                SELECT ST_Expand(ST_Envelope(
                    ST_SetSRID(ST_GeomFromGeoJSON(CAST(:gj AS text)), 4326)),
                    CAST(:margin AS double precision)) AS g
            )
            SELECT p.id, p.parcel_ref, p.status, ST_AsGeoJSON(p.geometry, 9) AS geometry
              FROM parcels p, area
             WHERE p.status IN ('PROVISIONAL', 'REGISTERED')
               AND p.geometry && area.g
             ORDER BY p.parcel_ref
             LIMIT :limit
            """
        ),
        {"gj": json.dumps(geometry), "margin": margin_deg, "limit": limit},
    )
    return [NearbyParcelRow(r.id, r.parcel_ref, r.status, json.loads(r.geometry)) for r in rows]


# ---------------------------------------------------------------------------
# Survey review decisions
# ---------------------------------------------------------------------------
_REVIEW_SELECT = """
    SELECT id, survey_id, application_id, decision, survey_capture_version, survey_revision,
           ST_AsGeoJSON(accepted_geometry, 9) AS accepted_geometry, area_sqm, perimeter_m,
           measurement_srid, validation_report, reason, internal_note, successor_survey_id,
           decided_by_subject, decided_at, idempotency_key, request_sha256, resurvey_case_id
      FROM survey_reviews
"""


#: Shared with the PR2-M3 resurvey repository (same columns, case-parented rows).
REVIEW_SELECT = _REVIEW_SELECT


def survey_review_row(r: Any) -> SurveyReviewRow:
    return _survey_review(r)


def _survey_review(r: Any) -> SurveyReviewRow:
    return SurveyReviewRow(
        id=r.id,
        survey_id=r.survey_id,
        application_id=r.application_id,
        decision=r.decision,
        survey_capture_version=r.survey_capture_version,
        survey_revision=r.survey_revision,
        accepted_geometry=_json(r.accepted_geometry),
        area_sqm=r.area_sqm,
        perimeter_m=r.perimeter_m,
        measurement_srid=r.measurement_srid,
        validation_report=_json(r.validation_report) or {},
        reason=r.reason,
        internal_note=r.internal_note,
        successor_survey_id=r.successor_survey_id,
        decided_by_subject=r.decided_by_subject,
        decided_at=r.decided_at,
        idempotency_key=r.idempotency_key,
        request_sha256=r.request_sha256,
        resurvey_case_id=r.resurvey_case_id,
    )


async def find_survey_review(session: AsyncSession, survey_id: UUID) -> SurveyReviewRow | None:
    row = (
        await session.execute(
            text(_REVIEW_SELECT + " WHERE survey_id = CAST(:id AS uuid)"), {"id": str(survey_id)}
        )
    ).one_or_none()
    return _survey_review(row) if row else None


async def find_accepted_review(
    session: AsyncSession, application_id: UUID
) -> SurveyReviewRow | None:
    row = (
        await session.execute(
            text(
                _REVIEW_SELECT
                + " WHERE application_id = CAST(:app AS uuid) AND decision = 'ACCEPTED'"
            ),
            {"app": str(application_id)},
        )
    ).one_or_none()
    return _survey_review(row) if row else None


async def list_survey_reviews(session: AsyncSession, application_id: UUID) -> list[SurveyReviewRow]:
    rows = await session.execute(
        text(_REVIEW_SELECT + " WHERE application_id = CAST(:app AS uuid) ORDER BY decided_at"),
        {"app": str(application_id)},
    )
    return [_survey_review(r) for r in rows]


async def insert_survey_review(
    session: AsyncSession,
    *,
    survey: ReviewSurveyRow,
    application_id: UUID,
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
    """Record a decision. ACCEPTED copies the survey's own stored geometry, exactly."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO survey_reviews
                    (survey_id, application_id, decision, survey_capture_version, survey_revision,
                     accepted_geometry, area_sqm, perimeter_m, measurement_srid, validation_report,
                     reason, internal_note, successor_survey_id, decided_by_subject,
                     idempotency_key, request_sha256)
                SELECT s.id, CAST(:app AS uuid), :decision, s.capture_version, s.version,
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
                "survey": str(survey.id),
                "app": str(application_id),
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


# ---------------------------------------------------------------------------
# Registration decisions, parcel and ownership
# ---------------------------------------------------------------------------
_DECISION_SELECT = """
    SELECT id, application_id, decision, application_version, survey_review_id, survey_id,
           parcel_id, interest_type, final_validation_report, reason, internal_note,
           decided_by_subject, decided_at, idempotency_key, request_sha256
      FROM registration_decisions
"""


def _decision(r: Any) -> RegistrationDecisionRow:
    return RegistrationDecisionRow(
        id=r.id,
        application_id=r.application_id,
        decision=r.decision,
        application_version=r.application_version,
        survey_review_id=r.survey_review_id,
        survey_id=r.survey_id,
        parcel_id=r.parcel_id,
        interest_type=r.interest_type,
        final_validation_report=_json(r.final_validation_report),
        reason=r.reason,
        internal_note=r.internal_note,
        decided_by_subject=r.decided_by_subject,
        decided_at=r.decided_at,
        idempotency_key=r.idempotency_key,
        request_sha256=r.request_sha256,
    )


async def find_registration_decision(
    session: AsyncSession, application_id: UUID
) -> RegistrationDecisionRow | None:
    row = (
        await session.execute(
            text(_DECISION_SELECT + " WHERE application_id = CAST(:app AS uuid)"),
            {"app": str(application_id)},
        )
    ).one_or_none()
    return _decision(row) if row else None


async def lock_parcel_register(session: AsyncSession) -> None:
    """Serialise the final conflict check with every other parcel writer.

    The same advisory key is taken by the overlap trigger, so a concurrent
    registration or parcel insert cannot slip in between this transaction's
    PostGIS check and its insert.
    """
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": PARCEL_SPATIAL_LOCK}
    )


async def ownership_share_rule_immediate(session: AsyncSession) -> None:
    """Evaluate the share-total rule at statement time so a breach is translatable."""
    await session.execute(text("SET CONSTRAINTS ownership_interests_share_total IMMEDIATE"))


async def insert_registered_parcel(
    session: AsyncSession,
    *,
    survey_review_id: UUID,
    district_id: UUID,
    community_id: UUID | None,
    district_code: str,
    measurement_srid: int,
    land_use: str | None,
    tenure_type: str | None,
    application_id: UUID,
    survey_id: UUID,
    subject: str,
) -> UUID:
    """Insert the authoritative REGISTERED parcel from the accepted geometry copy.

    Area, perimeter and the zone guard are computed by the parcels trigger; the
    overlap trigger is the final integrity backstop.
    """
    return (
        await session.execute(
            text(
                """
                INSERT INTO parcels
                    (parcel_ref, district_id, community_id, geometry, measurement_srid, status,
                     land_use, tenure_type, source_survey_id, registration_application_id,
                     data_origin, created_by_subject, registered_at, registered_by_subject)
                SELECT 'SL-' || :district_code || '-' ||
                           lpad(nextval('parcel_ref_seq')::text, 6, '0'),
                       CAST(:district AS uuid), CAST(:community AS uuid),
                       ST_Multi(r.accepted_geometry), CAST(:msrid AS integer), 'REGISTERED',
                       :land_use, :tenure, CAST(:survey AS uuid), CAST(:app AS uuid),
                       'PROTOTYPE_API', :subject, now(), :subject
                  FROM survey_reviews r
                 WHERE r.id = CAST(:review AS uuid) AND r.decision = 'ACCEPTED'
                RETURNING id
                """
            ),
            {
                "district_code": district_code,
                "district": str(district_id),
                "community": str(community_id) if community_id else None,
                "msrid": measurement_srid,
                "land_use": land_use,
                "tenure": tenure_type,
                "survey": str(survey_id),
                "app": str(application_id),
                "subject": subject,
                "review": str(survey_review_id),
            },
        )
    ).scalar_one()


async def insert_registration_decision(
    session: AsyncSession,
    *,
    application_id: UUID,
    decision: str,
    application_version: int,
    survey_review_id: UUID | None,
    survey_id: UUID | None,
    parcel_id: UUID | None,
    interest_type: str | None,
    final_validation_report: dict[str, Any] | None,
    reason: str | None,
    internal_note: str | None,
    decided_by_subject: str,
    idempotency_key: str,
    request_sha256: str,
) -> UUID:
    return (
        await session.execute(
            text(
                """
                INSERT INTO registration_decisions
                    (application_id, decision, application_version, survey_review_id, survey_id,
                     parcel_id, interest_type, final_validation_report, reason, internal_note,
                     decided_by_subject, idempotency_key, request_sha256)
                VALUES (CAST(:app AS uuid), :decision, :version, CAST(:review AS uuid),
                        CAST(:survey AS uuid), CAST(:parcel AS uuid), :interest,
                        CAST(:report AS jsonb), :reason, :note, :subject, :key, :sha)
                RETURNING id
                """
            ),
            {
                "app": str(application_id),
                "decision": decision,
                "version": application_version,
                "review": str(survey_review_id) if survey_review_id else None,
                "survey": str(survey_id) if survey_id else None,
                "parcel": str(parcel_id) if parcel_id else None,
                "interest": interest_type,
                "report": json.dumps(final_validation_report, default=str)
                if final_validation_report is not None
                else None,
                "reason": reason,
                "note": internal_note,
                "subject": decided_by_subject,
                "key": idempotency_key,
                "sha": request_sha256,
            },
        )
    ).scalar_one()


async def insert_initial_interest(
    session: AsyncSession,
    *,
    parcel_id: UUID,
    person_id: UUID,
    interest_type: str,
    subject: str,
    registration_decision_id: UUID,
) -> UUID:
    """One whole-share interest for the applicant. History is written by trigger."""
    return (
        await session.execute(
            text(
                """
                INSERT INTO ownership_interests
                    (parcel_id, person_id, interest_type, share_numerator, share_denominator,
                     start_date, source_event, created_by_subject, registration_decision_id)
                VALUES (CAST(:parcel AS uuid), CAST(:person AS uuid), :type, 1, 1,
                        current_date, 'INITIAL_REGISTRATION', :subject, CAST(:decision AS uuid))
                RETURNING id
                """
            ),
            {
                "parcel": str(parcel_id),
                "person": str(person_id),
                "type": interest_type,
                "subject": subject,
                "decision": str(registration_decision_id),
            },
        )
    ).scalar_one()


async def list_interests(session: AsyncSession, parcel_id: UUID) -> list[InterestRow]:
    rows = await session.execute(
        text(
            """
            SELECT oi.id,
                   CASE WHEN oi.person_id IS NOT NULL THEN 'PERSON' ELSE 'INSTITUTION' END
                       AS party_type,
                   COALESCE(p.display_name, i.name) AS party_name,
                   oi.interest_type, oi.share_numerator, oi.share_denominator, oi.start_date,
                   oi.end_date, oi.is_current, oi.source_event, oi.registration_decision_id,
                   oi.created_at
              FROM ownership_interests oi
              LEFT JOIN persons p ON p.id = oi.person_id
              LEFT JOIN institutions i ON i.id = oi.institution_id
             WHERE oi.parcel_id = CAST(:parcel AS uuid)
             ORDER BY oi.is_current DESC, oi.start_date, oi.created_at
            """
        ),
        {"parcel": str(parcel_id)},
    )
    return [
        InterestRow(
            id=r.id,
            party_type=r.party_type,
            party_name=r.party_name,
            interest_type=r.interest_type,
            share_numerator=r.share_numerator,
            share_denominator=r.share_denominator,
            start_date=r.start_date,
            end_date=r.end_date,
            is_current=r.is_current,
            source_event=r.source_event,
            registration_decision_id=r.registration_decision_id,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def list_ownership_history(
    session: AsyncSession, parcel_id: UUID
) -> list[OwnershipHistoryRow]:
    rows = await session.execute(
        text(
            """
            SELECT ownership_interest_id, event_type, effective_on, recorded_by_subject,
                   recorded_at
              FROM ownership_history
             WHERE parcel_id = CAST(:parcel AS uuid)
             ORDER BY recorded_at, id
            """
        ),
        {"parcel": str(parcel_id)},
    )
    return [
        OwnershipHistoryRow(
            r.ownership_interest_id,
            r.event_type,
            r.effective_on,
            r.recorded_by_subject,
            r.recorded_at,
        )
        for r in rows
    ]
