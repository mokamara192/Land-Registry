"""Populated-data upgrade: a realistic M4/M5 dataset survives 0008 -> 0009 (head).

Closes the coverage gap recorded at PR1-M5 closure: previously only the live
development database had been upgraded with populated M4/M5 data, and no
automated test proved it.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic
from tests.db.m6_helpers import square

M5_REVISION = "0008_m5_photo_idempotency"
TABLES = (
    "persons",
    "citizen_profiles",
    "registration_applications",
    "application_documents",
    "application_events",
    "application_notifications",
    "parcels",
    "parcel_geometry_versions",
    "ownership_interests",
    "ownership_history",
    "surveys",
    "survey_points",
    "survey_photos",
    "survey_idempotency_records",
)
CRS = MeasurementCrs(
    storage_srid=4326, measurement_srid=32628, zone_min_lon=-18.0, zone_max_lon=-12.0
)


async def _exec(c: AsyncConnection, sql: str, **params: Any) -> Any:
    return (await c.execute(text(sql), params)).scalar()


async def _populate_m5(url: str) -> dict[str, Any]:
    """M4 citizen + document + submission and an M5 submitted survey with evidence."""
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as c:
            await seed(c, CRS)
            person = await _exec(
                c, "INSERT INTO persons (display_name) VALUES ('Legacy M5 Citizen') RETURNING id"
            )
            await c.execute(
                text(
                    "INSERT INTO citizen_profiles (keycloak_subject, person_id) "
                    "VALUES ('legacy:m5-citizen', CAST(:p AS uuid))"
                ),
                {"p": str(person)},
            )
            district = await _exec(c, "SELECT id FROM districts WHERE code = 'WAU'")
            app = await _exec(
                c,
                """
                INSERT INTO registration_applications
                    (reference_no, applicant_person_id, applicant_subject, district_id,
                     created_by_subject, applicant_name, property_description)
                VALUES (:ref, CAST(:p AS uuid), 'legacy:m5-citizen', CAST(:d AS uuid),
                        'legacy:m5-citizen', 'Legacy M5 Citizen', 'Legacy synthetic land')
                RETURNING id
                """,
                ref=f"APP-2097-{uuid4().int % 1_000_000:06d}",
                p=str(person),
                d=str(district),
            )
            await c.execute(
                text(
                    """
                    INSERT INTO application_documents
                        (application_id, document_type, version_no, original_filename,
                         object_key, content_type, size_bytes, sha256, storage_etag,
                         uploaded_by_subject)
                    VALUES (CAST(:a AS uuid), 'PROOF_OF_CLAIM', 1, 'claim.pdf', :k,
                            'application/pdf', 120, repeat('d', 64), 'etag', 'legacy:m5-citizen')
                    """
                ),
                {"a": str(app), "k": f"documents/legacy/{uuid4()}.pdf"},
            )
            await c.execute(
                text(
                    "INSERT INTO application_events (application_id, event_type, actor_subject) "
                    "VALUES (CAST(:a AS uuid), 'DRAFT_CREATED', 'legacy:m5-citizen')"
                ),
                {"a": str(app)},
            )
            await c.execute(
                text(
                    "UPDATE registration_applications SET status = 'READY_FOR_SUBMISSION' "
                    "WHERE id = CAST(:a AS uuid)"
                ),
                {"a": str(app)},
            )
            await c.execute(
                text(
                    """
                    UPDATE registration_applications
                       SET status = 'SUBMITTED', submission_idempotency_key = 'legacy-submit',
                           submitted_applicant_name = 'Legacy M5 Citizen',
                           submitted_contact_email = 'legacy@example.invalid',
                           submitted_contact_phone = '+232 77 000 000', submitted_at = now()
                     WHERE id = CAST(:a AS uuid)
                    """
                ),
                {"a": str(app)},
            )
            await c.execute(
                text(
                    "INSERT INTO application_events (application_id, event_type, actor_subject) "
                    "VALUES (CAST(:a AS uuid), 'APPLICATION_SUBMITTED', 'legacy:m5-citizen')"
                ),
                {"a": str(app)},
            )
            survey = await _exec(
                c,
                """
                INSERT INTO surveys
                    (registration_application_id, survey_purpose, assigned_surveyor_subject,
                     assigned_by_subject, capture_method, notes)
                VALUES (CAST(:a AS uuid), 'NEW_REGISTRATION', 'legacy:m5-surveyor',
                        'legacy:m5-officer', 'GNSS_HANDHELD', 'legacy field note')
                RETURNING id
                """,
                a=str(app),
            )
            for n, (lon, lat) in enumerate(square(-13.1800, 8.4300), 1):
                await c.execute(
                    text(
                        """
                        INSERT INTO survey_points (survey_id, client_point_uuid, sequence,
                            latitude, longitude, horizontal_accuracy_m, captured_at)
                        VALUES (CAST(:s AS uuid), CAST(:u AS uuid), :n, :lat, :lon, 2.5, now())
                        """
                    ),
                    {"s": str(survey), "u": str(uuid4()), "n": n, "lat": lat, "lon": lon},
                )
            await c.execute(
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
            photo = await _exec(
                c,
                """
                INSERT INTO survey_photos (survey_id, object_key, content_type, size_bytes,
                    sha256, storage_etag, uploaded_by_subject)
                VALUES (CAST(:s AS uuid), :k, 'image/jpeg', 64, repeat('e', 64), 'etag',
                        'legacy:m5-surveyor')
                RETURNING id
                """,
                s=str(survey),
                k=f"survey_photos/legacy/{uuid4()}.jpg",
            )
            await c.execute(
                text(
                    """
                    INSERT INTO survey_idempotency_records
                        (survey_id, operation, idempotency_key, request_sha256,
                         result_capture_version, result_photo_id)
                    VALUES (CAST(:s AS uuid), 'POINT_SYNC', 'legacy-sync', repeat('a', 64), 2,
                            NULL),
                           (CAST(:s AS uuid), 'PHOTO_UPLOAD', 'legacy-photo', repeat('b', 64), 2,
                            CAST(:ph AS uuid))
                    """
                ),
                {"s": str(survey), "ph": str(photo)},
            )
            await c.execute(
                text(
                    """
                    UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW', completed_at = now(),
                           submitted_at = now(), submission_idempotency_key = 'legacy-survey',
                           capture_version = capture_version + 1
                     WHERE id = CAST(:s AS uuid)
                    """
                ),
                {"s": str(survey)},
            )
            counts = {t: await _exec(c, f"SELECT count(*) FROM {t}") for t in TABLES}  # noqa: S608
            geometry = await _exec(
                c,
                "SELECT ST_AsText(draft_geometry) FROM surveys WHERE id = CAST(:s AS uuid)",
                s=str(survey),
            )
        return {"app": str(app), "survey": str(survey), "counts": counts, "geometry": geometry}
    finally:
        await engine.dispose()


class TestM5DatasetUpgradesToM6:
    def test_populated_m4_m5_data_survives_and_stays_guarded(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", M5_REVISION).returncode == 0
        before = asyncio.run(_populate_m5(url))
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]

        async def verify() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    assert await _exec(c, "SELECT version_num FROM alembic_version") == (
                        EXPECTED_SCHEMA_REVISION
                    )
                    for table, count in before["counts"].items():
                        assert await _exec(c, f"SELECT count(*) FROM {table}") == count, table  # noqa: S608
                    app = (
                        await c.execute(
                            text(
                                """
                                SELECT status, submitted_applicant_name, registered_parcel_id
                                  FROM registration_applications WHERE id = CAST(:a AS uuid)
                                """
                            ),
                            {"a": before["app"]},
                        )
                    ).one()
                    assert app.status == "SUBMITTED"
                    assert app.submitted_applicant_name == "Legacy M5 Citizen"
                    assert app.registered_parcel_id is None
                    survey = (
                        await c.execute(
                            text(
                                """
                                SELECT status, capture_version, ST_AsText(draft_geometry) AS g,
                                       (SELECT count(*) FROM survey_points
                                         WHERE survey_id = s.id) AS points
                                  FROM surveys s WHERE id = CAST(:s AS uuid)
                                """
                            ),
                            {"s": before["survey"]},
                        )
                    ).one()
                    assert survey.status == "SUBMITTED_FOR_REVIEW"
                    assert survey.capture_version == 3 and survey.points == 4
                    assert survey.g == before["geometry"]
                    # Legacy events carry no fabricated transition data.
                    assert (
                        await _exec(
                            c,
                            "SELECT count(*) FROM application_events "
                            "WHERE application_id = CAST(:a AS uuid) AND to_status IS NOT NULL",
                            a=before["app"],
                        )
                        == 0
                    )
                    assert (
                        await _exec(
                            c, "SELECT count(*) FROM parcels WHERE ledger_status <> 'NOT_ANCHORED'"
                        )
                        == 0
                    )
                    for table in ("survey_reviews", "registration_decisions", "audit_events"):
                        assert await _exec(c, f"SELECT count(*) FROM {table}") == 0  # noqa: S608
                # The upgraded submitted survey is still immutable...
                async with engine.connect() as c:
                    try:
                        await c.execute(
                            text("UPDATE surveys SET notes = 'x' WHERE id = CAST(:s AS uuid)"),
                            {"s": before["survey"]},
                        )
                    except Exception as exc:
                        assert "submitted survey is immutable" in str(exc)
                    else:
                        raise AssertionError("upgraded submitted survey accepted an edit")
                # ...and the legacy case can enter the M6 workflow.
                async with engine.begin() as c:
                    await c.execute(
                        text(
                            "UPDATE registration_applications SET status = 'UNDER_REVIEW' "
                            "WHERE id = CAST(:a AS uuid)"
                        ),
                        {"a": before["app"]},
                    )
                    await c.execute(
                        text(
                            """
                            INSERT INTO application_events (application_id, event_type,
                                actor_subject, from_status, to_status, actor_capability)
                            VALUES (CAST(:a AS uuid), 'REVIEW_STARTED', 'm6-test', 'SUBMITTED',
                                    'UNDER_REVIEW', 'application:review')
                            """
                        ),
                        {"a": before["app"]},
                    )
            finally:
                await engine.dispose()

        asyncio.run(verify())
