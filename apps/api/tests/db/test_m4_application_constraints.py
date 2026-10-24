"""PR1-M4 application/database integrity tests against live Postgres/PostGIS."""

from __future__ import annotations

import asyncio
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import alembic, constraint, expect_db_error, sqlstate


async def _person_and_application(
    conn: AsyncConnection, subject: str = "citizen-sub"
) -> tuple[str, str]:
    person = (
        await conn.execute(
            text("INSERT INTO persons (display_name) VALUES ('Synthetic M4 Citizen') RETURNING id")
        )
    ).scalar_one()
    await conn.execute(
        text("INSERT INTO citizen_profiles (keycloak_subject, person_id) VALUES (:s, :p)"),
        {"s": subject, "p": str(person)},
    )
    district = (
        await conn.execute(text("SELECT id FROM districts WHERE code = 'WAU'"))
    ).scalar_one()
    app = (
        await conn.execute(
            text(
                """
                INSERT INTO registration_applications
                    (reference_no, applicant_person_id, applicant_subject, district_id, created_by_subject)
                VALUES (:ref, CAST(:p AS uuid), :s, CAST(:d AS uuid), :s)
                RETURNING id
                """
            ),
            {
                "ref": f"APP-2026-{uuid4().int % 1_000_000:06d}",
                "p": str(person),
                "s": subject,
                "d": str(district),
            },
        )
    ).scalar_one()
    return str(person), str(app)


class TestCitizenIdentityAndDraftConstraints:
    async def test_keycloak_subject_is_unique_and_immutable(self, seeded: AsyncConnection) -> None:
        person, _application = await _person_and_application(seeded, "subject-one")
        second = (
            await seeded.execute(
                text("INSERT INTO persons (display_name) VALUES ('Synthetic Other') RETURNING id")
            )
        ).scalar_one()
        exc = await expect_db_error(
            seeded,
            "INSERT INTO citizen_profiles (keycloak_subject, person_id) VALUES ('subject-one', CAST(:p AS uuid))",
            {"p": str(second)},
        )
        assert (sqlstate(exc), constraint(exc)) == ("23505", "citizen_profiles_subject_key")
        exc = await expect_db_error(
            seeded,
            "UPDATE citizen_profiles SET keycloak_subject = 'changed' WHERE person_id = CAST(:p AS uuid)",
            {"p": person},
        )
        assert sqlstate(exc) == "55000"

    async def test_draft_can_have_no_district_but_community_requires_district(
        self, seeded: AsyncConnection
    ) -> None:
        person = (
            await seeded.execute(
                text("INSERT INTO persons (display_name) VALUES ('Synthetic Draft') RETURNING id")
            )
        ).scalar_one()
        app = (
            await seeded.execute(
                text(
                    """
                    INSERT INTO registration_applications
                        (reference_no, applicant_person_id, applicant_subject, created_by_subject)
                    VALUES ('APP-2026-777001', CAST(:p AS uuid), 'draft-sub', 'draft-sub')
                    RETURNING id
                    """
                ),
                {"p": str(person)},
            )
        ).scalar_one()
        assert app is not None
        community = (
            await seeded.execute(text("SELECT id FROM communities WHERE code = 'SYN-WAU-01'"))
        ).scalar_one()
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET community_id = CAST(:c AS uuid) WHERE id = CAST(:a AS uuid)",
            {"c": str(community), "a": str(app)},
        )
        assert (sqlstate(exc), constraint(exc)) == (
            "23514",
            "registration_applications_community_requires_district",
        )

    async def test_reference_and_owner_are_immutable_and_version_increments(
        self, seeded: AsyncConnection
    ) -> None:
        person, app = await _person_and_application(seeded)
        before = (
            await seeded.execute(
                text("SELECT version FROM registration_applications WHERE id = CAST(:a AS uuid)"),
                {"a": app},
            )
        ).scalar_one()
        await seeded.execute(
            text(
                "UPDATE registration_applications SET property_description = 'updated' "
                "WHERE id = CAST(:a AS uuid)"
            ),
            {"a": app},
        )
        after = (
            await seeded.execute(
                text("SELECT version FROM registration_applications WHERE id = CAST(:a AS uuid)"),
                {"a": app},
            )
        ).scalar_one()
        assert after == before + 1
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET applicant_subject = 'other' WHERE id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert sqlstate(exc) == "55000"
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET reference_no = 'APP-2026-000000' WHERE id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert sqlstate(exc) == "55000"
        assert person

    async def test_submitted_requires_snapshot_and_is_immutable(
        self, seeded: AsyncConnection
    ) -> None:
        _person, app = await _person_and_application(seeded)
        draft_to_submitted = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET status = 'SUBMITTED' WHERE id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert sqlstate(draft_to_submitted) == "55000"
        await seeded.execute(
            text(
                """
                UPDATE registration_applications SET status = 'READY_FOR_SUBMISSION' WHERE id = CAST(:a AS uuid)
                """
            ),
            {"a": app},
        )
        version = (
            await seeded.execute(
                text("SELECT version FROM registration_applications WHERE id = CAST(:a AS uuid)"),
                {"a": app},
            )
        ).scalar_one()
        await seeded.execute(
            text(
                """
                UPDATE registration_applications
                   SET status = 'SUBMITTED', submission_idempotency_key = 'test-key',
                       submitted_applicant_name = 'Synthetic', submitted_contact_email = 'synthetic@example.invalid',
                       submitted_contact_phone = '+232 77 000', submitted_at = now()
                 WHERE id = CAST(:a AS uuid) AND version = :v
                """
            ),
            {"a": app, "v": version},
        )
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET property_description = 'mutate' WHERE id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert sqlstate(exc) == "55000"


class TestDocumentAndEventIntegrity:
    async def test_document_metadata_and_events_are_immutable(
        self, seeded: AsyncConnection
    ) -> None:
        _person, app = await _person_and_application(seeded)
        document = (
            await seeded.execute(
                text(
                    """
                    INSERT INTO application_documents
                        (application_id, document_type, version_no, original_filename, object_key,
                         content_type, size_bytes, sha256, storage_etag, uploaded_by_subject)
                    VALUES (CAST(:a AS uuid), 'PROOF_OF_CLAIM', 1, 'synthetic.pdf', :key,
                            'application/pdf', 10, repeat('a', 64), 'etag', 'citizen-sub') RETURNING id
                    """
                ),
                {"a": app, "key": f"documents/test/{uuid4()}.pdf"},
            )
        ).scalar_one()
        exc = await expect_db_error(
            seeded,
            "UPDATE application_documents SET sha256 = repeat('b', 64) WHERE id = CAST(:d AS uuid)",
            {"d": str(document)},
        )
        assert sqlstate(exc) == "55000"
        await seeded.execute(
            text(
                "UPDATE application_documents SET status = 'REMOVE_PENDING', "
                "remove_requested_at = now() WHERE id = CAST(:d AS uuid)"
            ),
            {"d": str(document)},
        )
        await seeded.execute(
            text(
                "UPDATE application_documents SET status = 'REMOVED', removed_at = now(), "
                "removed_by_subject = 'citizen-sub' WHERE id = CAST(:d AS uuid)"
            ),
            {"d": str(document)},
        )
        exc = await expect_db_error(
            seeded,
            "DELETE FROM application_documents WHERE id = CAST(:d AS uuid)",
            {"d": str(document)},
        )
        assert sqlstate(exc) == "55000"

        await seeded.execute(
            text(
                "INSERT INTO application_events (application_id, event_type, actor_subject) "
                "VALUES (CAST(:a AS uuid), 'DRAFT_CREATED', 'citizen-sub')"
            ),
            {"a": app},
        )
        exc = await expect_db_error(
            seeded,
            "DELETE FROM application_events WHERE application_id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert sqlstate(exc) == "55000"

    async def test_database_refuses_document_change_after_submission(
        self, seeded: AsyncConnection
    ) -> None:
        _person, app = await _person_and_application(seeded)
        await seeded.execute(
            text(
                """
                UPDATE registration_applications SET status = 'READY_FOR_SUBMISSION' WHERE id = CAST(:a AS uuid)
                """
            ),
            {"a": app},
        )
        version = (
            await seeded.execute(
                text("SELECT version FROM registration_applications WHERE id = CAST(:a AS uuid)"),
                {"a": app},
            )
        ).scalar_one()
        await seeded.execute(
            text(
                """
                UPDATE registration_applications SET status = 'SUBMITTED', submission_idempotency_key = 'submit-key',
                    submitted_applicant_name = 'Synthetic', submitted_contact_email = 'synthetic@example.invalid',
                    submitted_contact_phone = '+232 77 000', submitted_at = now()
                WHERE id = CAST(:a AS uuid) AND version = :v
                """
            ),
            {"a": app, "v": version},
        )
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO application_documents
                (application_id, document_type, version_no, original_filename, object_key,
                 content_type, size_bytes, sha256, storage_etag, uploaded_by_subject)
            VALUES (CAST(:a AS uuid), 'PROOF_OF_CLAIM', 1, 'synthetic.pdf', :key,
                    'application/pdf', 10, repeat('a', 64), 'etag', 'citizen-sub')
            """,
            {"a": app, "key": f"documents/test/{uuid4()}.pdf"},
        )
        assert sqlstate(exc) == "55000"


class TestM4MigrationPolicy:
    def test_m4_downgrade_refuses_to_destroy_historical_application_schema(
        self, fresh_database
    ) -> None:  # type: ignore[no-untyped-def]
        from tests.db.conftest import alembic

        assert alembic(fresh_database.url, "upgrade", "head").returncode == 0
        refused = alembic(fresh_database.url, "downgrade", "0002_adr0002_multipolygon")
        assert refused.returncode != 0
        assert "intentionally" in refused.stderr


class TestM4Schema:
    async def test_m4_tables_and_indexes_exist(self, conn: AsyncConnection) -> None:
        tables = {
            row.table_name
            for row in await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
                )
            )
        }
        assert {
            "citizen_profiles",
            "application_documents",
            "application_events",
            "application_notifications",
        } <= tables
        for index in (
            "registration_applications_subject_status_idx",
            "application_documents_application_active_idx",
            "application_events_application_idx",
        ):
            assert (
                await conn.execute(text("SELECT to_regclass(:index)"), {"index": index})
            ).scalar_one() is not None

    async def test_m4_head_schema_is_reported_by_alembic(self, conn: AsyncConnection) -> None:
        from app.db.schema import EXPECTED_SCHEMA_REVISION

        revision = (
            await conn.execute(text("SELECT version_num FROM alembic_version"))
        ).scalar_one()
        assert revision == EXPECTED_SCHEMA_REVISION


class TestM4UpgradeFromM3:
    def test_legacy_submitted_application_and_reference_namespace_upgrade_safely(
        self, fresh_database
    ) -> None:  # type: ignore[no-untyped-def]
        """M4 must migrate any valid M3 SUBMITTED row, not only the seed fixture."""

        url = fresh_database.url
        assert alembic(url, "upgrade", "0002_adr0002_multipolygon").returncode == 0

        async def insert_m3_state() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as conn:
                    person = (
                        await conn.execute(
                            text(
                                "INSERT INTO persons (display_name) VALUES ('Legacy Synthetic M3') RETURNING id"
                            )
                        )
                    ).scalar_one()
                    district = (
                        await conn.execute(
                            text(
                                "INSERT INTO districts (code, name, boundary_source) "
                                "VALUES ('LGC', 'Legacy synthetic district', 'SYNTHETIC') RETURNING id"
                            )
                        )
                    ).scalar_one()
                    await conn.execute(
                        text(
                            """
                            INSERT INTO registration_applications
                                (reference_no, applicant_person_id, district_id, status, created_by_subject)
                            VALUES ('APP-' || to_char(current_date, 'YYYY') || '-000123',
                                    CAST(:person AS uuid), CAST(:district AS uuid), 'SUBMITTED', 'legacy:m3')
                            """
                        ),
                        {"person": str(person), "district": str(district)},
                    )
            finally:
                await engine.dispose()

        asyncio.run(insert_m3_state())
        assert alembic(url, "upgrade", "head").returncode == 0

        async def assert_m4_state() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as conn:
                    row = (
                        await conn.execute(
                            text(
                                """
                                SELECT status, submitted_at IS NOT NULL AS submitted_at,
                                       submitted_applicant_name, submitted_contact_email,
                                       submitted_contact_phone, submission_idempotency_key
                                  FROM registration_applications
                                 WHERE created_by_subject = 'legacy:m3'
                                """
                            )
                        )
                    ).one()
                    assert row.status == "SUBMITTED"
                    assert row.submitted_at and row.submitted_applicant_name
                    assert row.submitted_contact_email == "legacy-m3@example.invalid"
                    assert row.submitted_contact_phone == "+000 000 000"
                    assert str(row.submission_idempotency_key).startswith("legacy-m3-")
                    next_reference = (
                        await conn.execute(
                            text(
                                "SELECT 'APP-' || to_char(current_date, 'YYYY') || '-' || "
                                "lpad(nextval('application_ref_seq')::text, 6, '0')"
                            )
                        )
                    ).scalar_one()
                    assert next_reference.endswith("000124")
            finally:
                await engine.dispose()

        asyncio.run(assert_m4_state())


class TestSubmissionSnapshotConstraint:
    async def test_ready_application_without_snapshot_is_refused(
        self, seeded: AsyncConnection
    ) -> None:
        _person, app = await _person_and_application(seeded, "snapshot-test")
        await seeded.execute(
            text(
                "UPDATE registration_applications SET status = 'READY_FOR_SUBMISSION' WHERE id = CAST(:a AS uuid)"
            ),
            {"a": app},
        )
        version = (
            await seeded.execute(
                text("SELECT version FROM registration_applications WHERE id = CAST(:a AS uuid)"),
                {"a": app},
            )
        ).scalar_one()
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET status = 'SUBMITTED' "
            "WHERE id = CAST(:a AS uuid) AND version = :v",
            {"a": app, "v": version},
        )
        assert (sqlstate(exc), constraint(exc)) == (
            "23514",
            "registration_applications_submitted_fields",
        )
