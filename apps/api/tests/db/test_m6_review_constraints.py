"""PR1-M6 database backstops: review states, decisions, provenance and history.

These prove the 0009 guards independently of the service layer: even a buggy or
bypassed service cannot move a case along a path the database refuses.
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic, constraint, expect_db_error, sqlstate
from tests.db.m6_helpers import (
    accept_case,
    insert_review,
    qa_approve,
    scalar,
    set_status,
    submitted_application,
    submitted_survey,
    transition_event,
)


# ---------------------------------------------------------------------------
# Application review state machine
# ---------------------------------------------------------------------------
class TestApplicationReviewGuard:
    async def test_submitted_case_follows_the_matrix(self, seeded: AsyncConnection) -> None:
        app = await submitted_application(seeded)
        for illegal in ("SURVEY_ACCEPTED", "REGISTERED", "SURVEY_CORRECTION_REQUESTED", "DRAFT"):
            exc = await expect_db_error(
                seeded,
                "UPDATE registration_applications SET status = :s WHERE id = CAST(:a AS uuid)",
                {"a": app, "s": illegal},
            )
            assert sqlstate(exc) == "55000", illegal
        await set_status(seeded, app, "UNDER_REVIEW")
        assert (
            await scalar(
                seeded,
                "SELECT status FROM registration_applications WHERE id = CAST(:a AS uuid)",
                {"a": app},
            )
            == "UNDER_REVIEW"
        )

    async def test_citizen_fields_and_snapshot_are_frozen_after_submission(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        await set_status(seeded, app, "UNDER_REVIEW")
        for column, value in (
            ("property_description", "'changed'"),
            ("submitted_applicant_name", "'changed'"),
            ("proposed_tenure_type", "'LEASEHOLD'"),
        ):
            exc = await expect_db_error(
                seeded,
                f"UPDATE registration_applications SET {column} = {value} "  # noqa: S608
                "WHERE id = CAST(:a AS uuid)",
                {"a": app},
            )
            assert sqlstate(exc) == "55000", column

    async def test_registered_and_rejected_are_terminal(self, seeded: AsyncConnection) -> None:
        app = await submitted_application(seeded)
        await set_status(seeded, app, "REJECTED")
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET status = 'UNDER_REVIEW' "
            "WHERE id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert sqlstate(exc) == "55000"

    async def test_registered_requires_a_parcel_link_and_vice_versa(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app)
        await accept_case(seeded, app, survey)
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_applications SET status = 'REGISTERED' "
            "WHERE id = CAST(:a AS uuid)",
            {"a": app},
        )
        assert (sqlstate(exc), constraint(exc)) == (
            "23514",
            "registration_applications_registered_parcel",
        )

    async def test_documents_are_immutable_in_every_review_state(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        await set_status(seeded, app, "UNDER_REVIEW")
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO application_documents
                (application_id, document_type, version_no, original_filename, object_key,
                 content_type, size_bytes, sha256, storage_etag, uploaded_by_subject)
            VALUES (CAST(:a AS uuid), 'PROOF_OF_CLAIM', 9, 'late.pdf', :k, 'application/pdf',
                    10, repeat('a', 64), 'etag', 'm6-citizen')
            """,
            {"a": app, "k": f"documents/test/{uuid4()}.pdf"},
        )
        assert sqlstate(exc) == "55000"


# ---------------------------------------------------------------------------
# Survey decisions
# ---------------------------------------------------------------------------
class TestSurveyDecisionGuard:
    async def test_decision_requires_a_matching_review_record(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app)
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
            {"s": survey},
        )
        assert sqlstate(exc) == "55000"
        # PR2-M3: acceptance also needs an approved technical QA review (ADR-0022 C-4).
        await qa_approve(seeded, survey)
        await insert_review(seeded, survey, app, "ACCEPTED", reason=None)
        await seeded.execute(
            text("UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )

    async def test_only_submitted_surveys_can_be_decided(self, seeded: AsyncConnection) -> None:
        app = await submitted_application(seeded)
        survey = (
            await seeded.execute(
                text(
                    """
                    INSERT INTO surveys (registration_application_id, survey_purpose,
                        assigned_surveyor_subject, assigned_by_subject, capture_method)
                    VALUES (CAST(:a AS uuid), 'NEW_REGISTRATION', 's', 'o', 'GNSS_HANDHELD')
                    RETURNING id
                    """
                ),
                {"a": app},
            )
        ).scalar_one()
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'REJECTED' WHERE id = CAST(:s AS uuid)",
            {"s": str(survey)},
        )
        assert sqlstate(exc) in ("55000", "23514")

    async def test_decided_survey_geometry_points_and_photos_are_final(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app)
        await insert_review(seeded, survey, app, "REJECTED")
        await seeded.execute(
            text("UPDATE surveys SET status = 'REJECTED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        for sql in (
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
            "UPDATE surveys SET notes = 'edited' WHERE id = CAST(:s AS uuid)",
            "INSERT INTO survey_points (survey_id, sequence, latitude, longitude, captured_at) "
            "VALUES (CAST(:s AS uuid), 99, 8.42, -13.2, now())",
            "INSERT INTO survey_photos (survey_id, object_key, content_type, size_bytes, sha256, "
            "storage_etag, uploaded_by_subject) VALUES (CAST(:s AS uuid), 'survey_photos/t/x.jpg', "
            "'image/jpeg', 10, repeat('a', 64), 'e', 'm6-surveyor')",
        ):
            exc = await expect_db_error(seeded, sql, {"s": survey})
            assert sqlstate(exc) == "55000", sql

    async def test_submitted_geometry_cannot_be_rewritten_by_a_decision(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app)
        await insert_review(seeded, survey, app, "ACCEPTED", reason=None)
        exc = await expect_db_error(
            seeded,
            """
            UPDATE surveys SET status = 'ACCEPTED',
                   draft_geometry = ST_Translate(draft_geometry, 0.001, 0)
             WHERE id = CAST(:s AS uuid)
            """,
            {"s": survey},
        )
        assert sqlstate(exc) == "55000"

    async def test_one_review_per_survey_and_reviews_are_append_only(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app)
        review = await insert_review(seeded, survey, app, "REJECTED")
        savepoint = await seeded.begin_nested()
        with pytest.raises(Exception) as caught:
            await insert_review(seeded, survey, app, "ACCEPTED", reason=None)
        await savepoint.rollback()
        assert "survey_reviews_survey_key" in str(caught.value)
        for sql in (
            "UPDATE survey_reviews SET reason = 'x' WHERE id = CAST(:r AS uuid)",
            "DELETE FROM survey_reviews WHERE id = CAST(:r AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"r": review})
            assert sqlstate(exc) == "55000"

    async def test_rejection_and_correction_require_a_reason(self, seeded: AsyncConnection) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app)
        savepoint = await seeded.begin_nested()
        with pytest.raises(Exception) as caught:
            await insert_review(seeded, survey, app, "REJECTED", reason="  ")
        await savepoint.rollback()
        assert "survey_reviews_reason_required" in str(caught.value)

    async def test_only_one_accepted_survey_per_application(self, seeded: AsyncConnection) -> None:
        app = await submitted_application(seeded)
        first = await submitted_survey(seeded, app)
        second = await submitted_survey(seeded, app, (-13.1990, 8.4210))
        await qa_approve(seeded, first)
        await qa_approve(seeded, second)
        await insert_review(seeded, first, app, "ACCEPTED", reason=None)
        await seeded.execute(
            text("UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)"),
            {"s": first},
        )
        await insert_review(seeded, second, app, "ACCEPTED", reason=None)
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
            {"s": second},
        )
        assert (sqlstate(exc), constraint(exc)) == ("23505", "surveys_one_accepted_per_application")


# ---------------------------------------------------------------------------
# Registration, parcel provenance, ownership and ledger state
# ---------------------------------------------------------------------------
async def _register(conn: AsyncConnection) -> dict[str, str]:
    """Drive a case to REGISTERED through the guarded path, as the service does."""
    app = await submitted_application(conn)
    survey = await submitted_survey(conn, app)
    review = await accept_case(conn, app, survey)
    parcel = await scalar(
        conn,
        """
        INSERT INTO parcels (parcel_ref, district_id, geometry, measurement_srid, status,
                             source_survey_id, registration_application_id, data_origin,
                             created_by_subject, registered_at, registered_by_subject)
        SELECT 'SL-WAU-' || lpad(nextval('parcel_ref_seq')::text, 6, '0'), a.district_id,
               ST_Multi(r.accepted_geometry), 32628, 'REGISTERED', r.survey_id, a.id,
               'SYNTHETIC_TEST', 'm6-officer', now(), 'm6-officer'
          FROM survey_reviews r JOIN registration_applications a ON a.id = r.application_id
         WHERE r.id = CAST(:r AS uuid)
        RETURNING id
        """,
        {"r": review},
    )
    decision = await scalar(
        conn,
        """
        INSERT INTO registration_decisions
            (application_id, decision, application_version, survey_review_id, survey_id,
             parcel_id, interest_type, final_validation_report, decided_by_subject,
             idempotency_key, request_sha256)
        SELECT CAST(:a AS uuid), 'APPROVED', 5, CAST(:r AS uuid), CAST(:s AS uuid),
               CAST(:p AS uuid), 'FREEHOLD_SOLE', '{}'::jsonb, 'm6-officer', :k, repeat('b', 64)
        RETURNING id
        """,
        {"a": app, "r": review, "s": survey, "p": str(parcel), "k": f"approve-{uuid4()}"},
    )
    person = await scalar(
        conn,
        "SELECT applicant_person_id FROM registration_applications WHERE id = CAST(:a AS uuid)",
        {"a": app},
    )
    interest = await scalar(
        conn,
        """
        INSERT INTO ownership_interests
            (parcel_id, person_id, interest_type, start_date, source_event, created_by_subject,
             registration_decision_id)
        VALUES (CAST(:p AS uuid), CAST(:person AS uuid), 'FREEHOLD_SOLE', current_date,
                'INITIAL_REGISTRATION', 'm6-officer', CAST(:d AS uuid))
        RETURNING id
        """,
        {"p": str(parcel), "person": str(person), "d": str(decision)},
    )
    await conn.execute(
        text(
            "UPDATE registration_applications SET status = 'REGISTERED', "
            "registered_parcel_id = CAST(:p AS uuid) WHERE id = CAST(:a AS uuid)"
        ),
        {"a": app, "p": str(parcel)},
    )
    await transition_event(conn, app, "SURVEY_ACCEPTED", "REGISTERED", "REGISTRATION_APPROVED")
    return {
        "app": app,
        "survey": survey,
        "review": review,
        "parcel": str(parcel),
        "decision": str(decision),
        "interest": str(interest),
    }


class TestRegistrationIntegrity:
    async def test_registered_case_links_application_parcel_and_ownership(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await _register(seeded)
        row = (
            await seeded.execute(
                text(
                    """
                    SELECT p.status, p.ledger_status, p.registration_application_id,
                           p.source_survey_id, a.registered_parcel_id, a.status AS app_status,
                           (SELECT count(*) FROM ownership_history h
                             WHERE h.parcel_id = p.id AND h.event_type = 'INTEREST_OPENED')
                               AS opened
                      FROM parcels p JOIN registration_applications a
                        ON a.registered_parcel_id = p.id
                     WHERE p.id = CAST(:p AS uuid)
                    """
                ),
                {"p": ids["parcel"]},
            )
        ).one()
        assert row.status == "REGISTERED" and row.app_status == "REGISTERED"
        assert row.ledger_status == "NOT_ANCHORED"
        assert str(row.registration_application_id) == ids["app"]
        assert str(row.source_survey_id) == ids["survey"]
        assert row.opened == 1

    async def test_one_decision_and_one_parcel_per_application(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await _register(seeded)
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO registration_decisions
                (application_id, decision, application_version, reason, decided_by_subject,
                 idempotency_key, request_sha256)
            VALUES (CAST(:a AS uuid), 'REJECTED', 9, 'late', 'm6-officer', 'k2', repeat('c', 64))
            """,
            {"a": ids["app"]},
        )
        assert (sqlstate(exc), constraint(exc)) == (
            "23505",
            "registration_decisions_application_key",
        )
        exc = await expect_db_error(
            seeded,
            "UPDATE registration_decisions SET reason = 'x' WHERE id = CAST(:d AS uuid)",
            {"d": ids["decision"]},
        )
        assert sqlstate(exc) == "55000"

    async def test_rejected_decision_cannot_carry_a_parcel(self, seeded: AsyncConnection) -> None:
        ids = await _register(seeded)
        app = await submitted_application(seeded, "m6-citizen-2")
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO registration_decisions
                (application_id, decision, application_version, parcel_id, reason,
                 decided_by_subject, idempotency_key, request_sha256)
            VALUES (CAST(:a AS uuid), 'REJECTED', 3, CAST(:p AS uuid), 'no', 'o', 'k',
                    repeat('c', 64))
            """,
            {"a": app, "p": ids["parcel"]},
        )
        assert sqlstate(exc) in ("23514", "23505")

    async def test_ledger_status_cannot_be_set_without_an_anchor_record(
        self, seeded: AsyncConnection
    ) -> None:
        # Updated in PR1-M7: the domain widened to six states (0010), but a parcel
        # can still never claim a ledger state that no anchor record backs.
        ids = await _register(seeded)
        exc = await expect_db_error(
            seeded,
            "UPDATE parcels SET ledger_status = 'ANCHORED' WHERE id = CAST(:p AS uuid)",
            {"p": ids["parcel"]},
        )
        assert sqlstate(exc) == "55000"
        # An unknown value is refused too (by the mirror trigger, which runs
        # before the CHECK); the CHECK itself names exactly the six M7 states.
        exc = await expect_db_error(
            seeded,
            "UPDATE parcels SET ledger_status = 'CONFIRMED' WHERE id = CAST(:p AS uuid)",
            {"p": ids["parcel"]},
        )
        assert sqlstate(exc) in ("55000", "23514")
        definition = await scalar(
            seeded,
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'parcels_ledger_status'",
        )
        for state in (
            "NOT_ANCHORED",
            "PENDING",
            "SUBMITTED",
            "ANCHORED",
            "FAILED_RETRYABLE",
            "FAILED_PERMANENT",
        ):
            assert f"'{state}'" in definition, state

    async def test_registration_provenance_is_immutable(self, seeded: AsyncConnection) -> None:
        ids = await _register(seeded)
        for sql in (
            "UPDATE parcels SET registered_by_subject = 'someone' WHERE id = CAST(:p AS uuid)",
            "UPDATE parcels SET source_survey_id = NULL WHERE id = CAST(:p AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"p": ids["parcel"]})
            assert sqlstate(exc) == "55000", sql

    async def test_initial_interest_decision_link_is_immutable(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await _register(seeded)
        exc = await expect_db_error(
            seeded,
            """
            UPDATE ownership_interests SET registration_decision_id = NULL, is_current = false,
                   end_date = current_date, closed_by_subject = 'x'
             WHERE id = CAST(:i AS uuid)
            """,
            {"i": ids["interest"]},
        )
        assert sqlstate(exc) == "55000"

    async def test_decision_link_only_for_initial_registration(
        self, seeded: AsyncConnection
    ) -> None:
        ids = await _register(seeded)
        person = await scalar(seeded, "SELECT id FROM persons LIMIT 1")
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO ownership_interests
                (parcel_id, person_id, interest_type, start_date, source_event,
                 created_by_subject, registration_decision_id)
            VALUES (CAST(:p AS uuid), CAST(:person AS uuid), 'LEASEHOLD', current_date,
                    'TRANSFER', 'o', CAST(:d AS uuid))
            """,
            {"p": ids["parcel"], "person": str(person), "d": ids["decision"]},
        )
        assert (sqlstate(exc), constraint(exc)) == (
            "23514",
            "ownership_interests_initial_registration_decision",
        )

    async def test_no_transfer_tables_exist_before_m9(self, conn: AsyncConnection) -> None:
        # Updated in PR1-M7 (anchoring tables) and PR1-M8 (certificate tables): those now
        # exist by design. Transfer (M9) tables still must not, and M8 keeps no separate QR
        # table (the QR is rendered from the certificate's public reference).
        for table in ("transfers", "qr_codes"):
            assert await scalar(conn, "SELECT to_regclass(:t)", {"t": table}) is None, table
        for table in (
            "registration_anchors",
            "blockchain_transactions",
            "certificates",
            "certificate_ledger_events",
            "certificate_events",
            "certificate_verifications",
        ):
            assert await scalar(conn, "SELECT to_regclass(:t)", {"t": table}) is not None, table

    async def test_audit_events_are_append_only(self, seeded: AsyncConnection) -> None:
        audit = await scalar(
            seeded,
            """
            INSERT INTO audit_events (actor_subject, action, outcome, resource_type)
            VALUES ('m6-officer', 'REVIEW_OPENED', 'SUCCESS', 'APPLICATION') RETURNING id
            """,
        )
        for sql in (
            "UPDATE audit_events SET outcome = 'DENIED' WHERE id = CAST(:i AS uuid)",
            "DELETE FROM audit_events WHERE id = CAST(:i AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"i": str(audit)})
            assert sqlstate(exc) == "55000"


# ---------------------------------------------------------------------------
# Committed-transaction rules (deferred workflow-history requirement)
# ---------------------------------------------------------------------------
async def _committed(url: str, statements: list[tuple[str, dict[str, str]]]) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.begin() as c:
            for sql, params in statements:
                await c.execute(text(sql), params)
    finally:
        await engine.dispose()


class TestWorkflowHistoryRequired:
    def test_status_change_without_history_event_cannot_commit(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0

        async def scenario() -> tuple[str, str]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                from app.db.seed import seed
                from app.gis.crs import MeasurementCrs

                async with engine.begin() as c:
                    await seed(c, MeasurementCrs(4326, 32628, -18.0, -12.0))
                    app = await submitted_application(c)
                    state = await scalar(
                        c,
                        "SELECT status FROM registration_applications WHERE id = CAST(:a AS uuid)",
                        {"a": app},
                    )
                    return app, state
            finally:
                await engine.dispose()

        app, state = asyncio.run(scenario())
        assert state == "SUBMITTED"  # with its history event, the submission committed

        with pytest.raises(Exception) as caught:
            asyncio.run(
                _committed(
                    url,
                    [
                        (
                            "UPDATE registration_applications SET status = 'UNDER_REVIEW' "
                            "WHERE id = CAST(:a AS uuid)",
                            {"a": app},
                        )
                    ],
                )
            )
        assert constraint(caught.value) == "application_status_history_required"
        assert "has no workflow history event" in str(caught.value)

        asyncio.run(
            _committed(
                url,
                [
                    (
                        "UPDATE registration_applications SET status = 'UNDER_REVIEW' "
                        "WHERE id = CAST(:a AS uuid)",
                        {"a": app},
                    ),
                    (
                        "INSERT INTO application_events (application_id, event_type, "
                        "actor_subject, from_status, to_status, actor_capability) VALUES "
                        "(CAST(:a AS uuid), 'REVIEW_STARTED', 'm6-test', 'SUBMITTED', "
                        "'UNDER_REVIEW', 'application:review')",
                        {"a": app},
                    ),
                ],
            )
        )


class TestM6MigrationPolicy:
    def test_m6_downgrade_is_refused(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0
        refused = alembic(url, "downgrade", "0008_m5_photo_idempotency")
        assert refused.returncode != 0
        assert "intentionally" in refused.stderr
