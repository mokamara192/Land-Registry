"""SQL builders for PR1-M6 database tests.

Every state is reached through the same guarded transitions the API uses, so
the triggers under test are exercised rather than bypassed. All data synthetic.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

#: A clear location inside the synthetic WAU boundary, away from seed parcels
#: and the API integration-test strip.
M6_ORIGIN = (-13.2000, 8.4200)
SIDE = 0.0002


def square(lon: float, lat: float, size: float = SIDE) -> list[list[float]]:
    return [
        [round(lon, 7), round(lat, 7)],
        [round(lon + size, 7), round(lat, 7)],
        [round(lon + size, 7), round(lat + size, 7)],
        [round(lon, 7), round(lat + size, 7)],
    ]


async def submitted_application(conn: AsyncConnection, subject: str = "m6-citizen") -> str:
    person = (
        await conn.execute(
            text("INSERT INTO persons (display_name) VALUES ('Synthetic M6 Citizen') RETURNING id")
        )
    ).scalar_one()
    district = (
        await conn.execute(text("SELECT id FROM districts WHERE code = 'WAU'"))
    ).scalar_one()
    app = (
        await conn.execute(
            text(
                """
                INSERT INTO registration_applications
                    (reference_no, applicant_person_id, applicant_subject, district_id,
                     created_by_subject, proposed_land_use, proposed_tenure_type)
                VALUES (:ref, CAST(:p AS uuid), :s, CAST(:d AS uuid), :s, 'RESIDENTIAL', 'FREEHOLD')
                RETURNING id
                """
            ),
            {
                "ref": f"APP-2098-{uuid4().int % 1_000_000:06d}",
                "p": str(person),
                "s": subject,
                "d": str(district),
            },
        )
    ).scalar_one()
    await conn.execute(
        text(
            "UPDATE registration_applications SET status = 'READY_FOR_SUBMISSION' "
            "WHERE id = CAST(:a AS uuid)"
        ),
        {"a": str(app)},
    )
    await conn.execute(
        text(
            """
            UPDATE registration_applications
               SET status = 'SUBMITTED', submission_idempotency_key = :k,
                   submitted_applicant_name = 'Synthetic M6 Citizen',
                   submitted_contact_email = 'm6@example.invalid',
                   submitted_contact_phone = '+232 77 000 000', submitted_at = now()
             WHERE id = CAST(:a AS uuid)
            """
        ),
        {"a": str(app), "k": f"submit-{uuid4()}"},
    )
    await transition_event(conn, str(app), "READY_FOR_SUBMISSION", "SUBMITTED")
    return str(app)


async def transition_event(
    conn: AsyncConnection, app: str, from_status: str, to_status: str, action: str | None = None
) -> None:
    """The workflow-history event the 0009 deferred trigger requires."""
    await conn.execute(
        text(
            """
            INSERT INTO application_events
                (application_id, event_type, actor_subject, from_status, to_status,
                 actor_capability)
            VALUES (CAST(:a AS uuid), :type, 'm6-test', :f, :t, 'test:capability')
            """
        ),
        {
            "a": app,
            "type": action or "APPLICATION_SUBMITTED",
            "f": from_status,
            "t": to_status,
        },
    )


async def set_status(conn: AsyncConnection, app: str, status: str) -> None:
    await conn.execute(
        text("UPDATE registration_applications SET status = :s WHERE id = CAST(:a AS uuid)"),
        {"a": app, "s": status},
    )


async def submitted_survey(
    conn: AsyncConnection,
    app: str,
    origin: tuple[float, float] = M6_ORIGIN,
    *,
    surveyor: str = "m6-surveyor",
) -> str:
    survey = (
        await conn.execute(
            text(
                """
                INSERT INTO surveys
                    (registration_application_id, survey_purpose, assigned_surveyor_subject,
                     assigned_by_subject, capture_method)
                VALUES (CAST(:a AS uuid), 'NEW_REGISTRATION', :surveyor, 'm6-officer',
                        'GNSS_HANDHELD')
                RETURNING id
                """
            ),
            {"a": app, "surveyor": surveyor},
        )
    ).scalar_one()
    for sequence, (lon, lat) in enumerate(square(*origin), 1):
        await conn.execute(
            text(
                """
                INSERT INTO survey_points
                    (survey_id, client_point_uuid, sequence, latitude, longitude,
                     horizontal_accuracy_m, captured_at)
                VALUES (CAST(:s AS uuid), CAST(:u AS uuid), :n, :lat, :lon, 3.0, now())
                """
            ),
            {"s": str(survey), "u": str(uuid4()), "n": sequence, "lat": lat, "lon": lon},
        )
    await conn.execute(
        text(
            """
            UPDATE surveys SET status = 'IN_PROGRESS', started_at = now(),
                   draft_geometry = sl_survey_draft_polygon(id),
                   capture_version = capture_version + 1
             WHERE id = CAST(:s AS uuid)
            """
        ),
        {"s": str(survey)},
    )
    await conn.execute(
        text(
            """
            UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW', completed_at = now(),
                   submitted_at = now(), capture_version = capture_version + 1
             WHERE id = CAST(:s AS uuid)
            """
        ),
        {"s": str(survey)},
    )
    return str(survey)


async def insert_review(
    conn: AsyncConnection,
    survey: str,
    app: str,
    decision: str,
    *,
    reason: str | None = "Synthetic review reason.",
    successor: str | None = None,
) -> str:
    return str(
        (
            await conn.execute(
                text(
                    """
                    INSERT INTO survey_reviews
                        (survey_id, application_id, decision, survey_capture_version,
                         survey_revision, accepted_geometry, area_sqm, perimeter_m,
                         measurement_srid, validation_report, reason, successor_survey_id,
                         decided_by_subject, idempotency_key, request_sha256)
                    SELECT s.id, CAST(:a AS uuid), :d, s.capture_version, s.version,
                           CASE WHEN :d = 'ACCEPTED' THEN s.draft_geometry END,
                           CASE WHEN :d = 'ACCEPTED' THEN 100.0 END,
                           CASE WHEN :d = 'ACCEPTED' THEN 40.0 END,
                           CASE WHEN :d = 'ACCEPTED' THEN 32628 END,
                           CAST(:report AS jsonb), :reason, CAST(:successor AS uuid),
                           'm6-officer', :key, repeat('a', 64)
                      FROM surveys s WHERE s.id = CAST(:s AS uuid)
                    RETURNING id
                    """
                ),
                {
                    "s": survey,
                    "a": app,
                    "d": decision,
                    "reason": reason,
                    "successor": successor,
                    "report": json.dumps({"geometryValid": True}),
                    "key": f"review-{uuid4()}",
                },
            )
        ).scalar_one()
    )


#: PR2-M3 test QA reviewer; never the test surveyor (SoD-2).
QA_REVIEWER = "m6-qa-surveyor"


async def has_qa_gate(conn: AsyncConnection) -> bool:
    """True on a schema at or after 0015 (upgrade tests also run older revisions)."""
    return (
        await conn.execute(text("SELECT to_regclass('public.survey_qa_reviews')"))
    ).scalar_one_or_none() is not None


async def qa_approve(
    conn: AsyncConnection, survey: str, *, reviewer: str = QA_REVIEWER, decision: str = "APPROVED"
) -> str | None:
    """SUBMITTED_FOR_REVIEW -> QA_IN_REVIEW -> QA_APPROVED, as the QA service does.

    No-op (returns None) on a schema without the QA gate.
    """
    if not await has_qa_gate(conn):
        return None
    await conn.execute(
        text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
        {"s": survey},
    )
    review = await insert_qa_review(conn, survey, reviewer=reviewer, decision=decision)
    if decision == "APPROVED":
        await conn.execute(
            text("UPDATE surveys SET status = 'QA_APPROVED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
    return review


async def insert_qa_review(
    conn: AsyncConnection,
    survey: str,
    *,
    reviewer: str = QA_REVIEWER,
    decision: str = "APPROVED",
    successor: str | None = None,
    reason: str | None = None,
) -> str:
    return str(
        (
            await conn.execute(
                text(
                    """
                    INSERT INTO survey_qa_reviews
                        (survey_id, survey_capture_version, survey_revision, decision, checks,
                         reviewed_geometry_sha256, reason, successor_survey_id,
                         reviewed_by_subject, idempotency_key, request_sha256)
                    SELECT s.id, s.capture_version, s.version, :d, '{}'::jsonb, repeat('0', 64),
                           :reason, CAST(:successor AS uuid), :reviewer, :key, repeat('c', 64)
                      FROM surveys s WHERE s.id = CAST(:s AS uuid)
                    RETURNING id
                    """
                ),
                {
                    "s": survey,
                    "d": decision,
                    "reason": reason,
                    "successor": successor,
                    "reviewer": reviewer,
                    "key": f"qa-{uuid4()}",
                },
            )
        ).scalar_one()
    )


async def accept_case(conn: AsyncConnection, app: str, survey: str) -> str:
    """UNDER_REVIEW -> SURVEY_ACCEPTED with an accepted survey review.

    From 0015 the survey first passes technical QA (ADR-0022 C-4).
    """
    await set_status(conn, app, "UNDER_REVIEW")
    await transition_event(conn, app, "SUBMITTED", "UNDER_REVIEW", "REVIEW_STARTED")
    await qa_approve(conn, survey)
    review = await insert_review(conn, survey, app, "ACCEPTED", reason=None)
    await conn.execute(
        text("UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)"), {"s": survey}
    )
    await set_status(conn, app, "SURVEY_ACCEPTED")
    await transition_event(conn, app, "UNDER_REVIEW", "SURVEY_ACCEPTED", "SURVEY_ACCEPTED")
    return review


async def scalar(conn: AsyncConnection, sql: str, params: dict[str, Any] | None = None) -> Any:
    return (await conn.execute(text(sql), params or {})).scalar()
