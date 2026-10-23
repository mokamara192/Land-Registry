"""PR1-M5 database backstops for the survey capture/evidence lifecycle."""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db.conftest import expect_db_error, sqlstate


async def _survey(conn: AsyncConnection) -> str:
    parcel = (await conn.execute(text("SELECT id FROM parcels LIMIT 1"))).scalar_one()
    return str(
        (
            await conn.execute(
                text(
                    """
                    INSERT INTO surveys
                        (parcel_id, survey_purpose, assigned_surveyor_subject,
                         assigned_by_subject, capture_method)
                    VALUES (CAST(:parcel AS uuid), 'VERIFICATION', 'm5-surveyor',
                            'm5-officer', 'GNSS_HANDHELD')
                    RETURNING id
                    """
                ),
                {"parcel": str(parcel)},
            )
        ).scalar_one()
    )


async def test_m5_client_point_uuid_is_unique_and_submitted_survey_is_immutable(
    seeded: AsyncConnection,
) -> None:
    survey = await _survey(seeded)
    values = {"survey": survey, "point": str(uuid4())}
    await seeded.execute(
        text(
            """
            INSERT INTO survey_points
                (survey_id, client_point_uuid, sequence, latitude, longitude, captured_at)
            VALUES (CAST(:survey AS uuid), CAST(:point AS uuid), 1, 8.4, -13.2, now())
            """
        ),
        values,
    )
    exc = await expect_db_error(
        seeded,
        """
        INSERT INTO survey_points
            (survey_id, client_point_uuid, sequence, latitude, longitude, captured_at)
        VALUES (CAST(:survey AS uuid), CAST(:point AS uuid), 2, 8.401, -13.201, now())
        """,
        values,
    )
    assert sqlstate(exc) == "23505"
    # The real workflow sets started_at during point capture before submission.
    await seeded.execute(
        text(
            """
            UPDATE surveys SET status = 'IN_PROGRESS', started_at = now(),
                capture_version = capture_version + 1 WHERE id = CAST(:survey AS uuid)
            """
        ),
        {"survey": survey},
    )
    await seeded.execute(
        text(
            """
            UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW', completed_at = now(),
                submitted_at = now(), capture_version = capture_version + 1
             WHERE id = CAST(:survey AS uuid)
            """
        ),
        {"survey": survey},
    )
    exc = await expect_db_error(
        seeded,
        "UPDATE surveys SET capture_version = capture_version + 1 WHERE id = CAST(:survey AS uuid)",
        {"survey": survey},
    )
    assert sqlstate(exc) == "55000"


async def test_m5_submitted_survey_point_and_photo_are_immutable(seeded: AsyncConnection) -> None:
    survey = await _survey(seeded)
    await seeded.execute(
        text(
            """
            INSERT INTO survey_points
                (survey_id, client_point_uuid, sequence, latitude, longitude, captured_at)
            VALUES (CAST(:survey AS uuid), CAST(:point AS uuid), 1, 8.4, -13.2, now())
            """
        ),
        {"survey": survey, "point": str(uuid4())},
    )
    photo = (
        await seeded.execute(
            text(
                """
                INSERT INTO survey_photos
                    (survey_id, object_key, content_type, size_bytes, sha256,
                     storage_etag, uploaded_by_subject)
                VALUES (CAST(:survey AS uuid), :key, 'image/jpeg', 100, repeat('a', 64),
                        'etag', 'm5-surveyor')
                RETURNING id
                """
            ),
            {"survey": survey, "key": f"survey_photos/test/{uuid4()}.jpg"},
        )
    ).scalar_one()
    await seeded.execute(
        text(
            """
            UPDATE surveys SET status = 'IN_PROGRESS', started_at = now(),
                capture_version = capture_version + 1 WHERE id = CAST(:survey AS uuid)
            """
        ),
        {"survey": survey},
    )
    await seeded.execute(
        text(
            """
            UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW', completed_at = now(),
                submitted_at = now(), capture_version = capture_version + 1
             WHERE id = CAST(:survey AS uuid)
            """
        ),
        {"survey": survey},
    )
    # A point cannot be added after submission (parent no longer accepts capture).
    exc = await expect_db_error(
        seeded,
        """
        INSERT INTO survey_points
            (survey_id, client_point_uuid, sequence, latitude, longitude, captured_at)
        VALUES (CAST(:survey AS uuid), CAST(:point AS uuid), 2, 8.41, -13.21, now())
        """,
        {"survey": survey, "point": str(uuid4())},
    )
    assert sqlstate(exc) == "55000"
    # Submitted evidence metadata is immutable, and photo rows are never deleted.
    exc = await expect_db_error(
        seeded,
        "UPDATE survey_photos SET sha256 = repeat('b', 64) WHERE id = CAST(:photo AS uuid)",
        {"photo": str(photo)},
    )
    assert sqlstate(exc) == "55000"
    exc = await expect_db_error(
        seeded,
        "DELETE FROM survey_photos WHERE id = CAST(:photo AS uuid)",
        {"photo": str(photo)},
    )
    assert sqlstate(exc) == "55000"


async def test_m5_idempotency_records_and_point_ranges_are_enforced(
    seeded: AsyncConnection,
) -> None:
    survey = await _survey(seeded)
    await seeded.execute(
        text(
            """
            INSERT INTO survey_idempotency_records
                (survey_id, operation, idempotency_key, request_sha256, result_capture_version)
            VALUES (CAST(:survey AS uuid), 'POINT_SYNC', 'sync-key', repeat('a', 64), 1)
            """
        ),
        {"survey": survey},
    )
    exc = await expect_db_error(seeded, "DELETE FROM survey_idempotency_records")
    assert sqlstate(exc) == "55000"
    # Out-of-range coordinates are refused by the database, not merely the app.
    exc = await expect_db_error(
        seeded,
        """
        INSERT INTO survey_points
            (survey_id, client_point_uuid, sequence, latitude, longitude, captured_at)
        VALUES (CAST(:survey AS uuid), CAST(:point AS uuid), 1, 999, -13.2, now())
        """,
        {"survey": survey, "point": str(uuid4())},
    )
    assert sqlstate(exc) == "23514"
