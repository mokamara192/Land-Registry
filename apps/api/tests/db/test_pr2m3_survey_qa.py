"""PR2-M3 migration 0015: survey QA gate, PR1_PRE_QA legacy marker, parcel status guard.

Real PostGIS, real migrations, every `seeded` test rolled back. These prove the database
half of ADR-0022 C-3, C-4 and C-5 independently of the service layer:

* a survey cannot be ACCEPTED without an APPROVED QA review of its capture revision;
* the assigned surveyor cannot QA their own survey (SoD-2, persistence boundary);
* QA history and the PR1_PRE_QA marker are append-only; the marker is refused unless the
  survey passes L-1..L-4 against the recorded cut-over;
* an APPROVED registration needs a QA basis;
* a REGISTERED parcel cannot change stored status;
* the 0014 -> 0015 upgrade marks only pre-cut-over accepted surveys, changes no PR1 row
  and leaves SUBMITTED_FOR_REVIEW surveys pending.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

import pytest
from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.db.seed import seed
from app.ops.integrity_check import SURVEY_QA_CHECKS
from app.ops.survey_qa_report import build_report
from app.repositories import cadastre as cadastre_repo
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic, expect_db_error, sqlstate
from tests.db.m6_helpers import (
    QA_REVIEWER,
    accept_case,
    insert_qa_review,
    insert_review,
    qa_approve,
    set_status,
    submitted_application,
    submitted_survey,
    transition_event,
)
from tests.db.m7_helpers import register_case
from tests.db.test_m6_upgrade import CRS
from tests.db.test_m7_anchoring import next_origin

PREREQUISITE = "55000"
CHECK_VIOLATION = "23514"
INSUFFICIENT_PRIVILEGE = "42501"
SURVEYOR = "m6-surveyor"  # the default assigned surveyor of `submitted_survey`

#: PR1 / PR2-M2 tables whose rows migration 0015 must never change.
UNCHANGED_TABLES = (
    "parcels",
    "parcel_geometry_versions",
    "surveys",
    "survey_reviews",
    "registration_decisions",
    "registration_applications",
    "ownership_interests",
    "land_rights",
)

#: Row text for tables that a later migration widens. Migration 0016 adds the nullable
#: survey_reviews.resurvey_case_id column; excluding it keeps the comparison on the
#: values that existed before the upgrade.
ROW_TEXT = {"survey_reviews": "(to_jsonb(x) - 'resurvey_case_id')::text"}


async def scalar(conn: AsyncConnection, sql: str, params: dict[str, Any] | None = None) -> Any:
    return (await conn.execute(text(sql), params or {})).scalar()


async def status_of(conn: AsyncConnection, survey: str) -> str:
    return str(
        await scalar(conn, "SELECT status FROM surveys WHERE id = CAST(:s AS uuid)", {"s": survey})
    )


async def submitted_case(conn: AsyncConnection) -> tuple[str, str]:
    """An UNDER_REVIEW application (with its workflow event) and a submitted survey."""
    app = await submitted_application(conn)
    await set_status(conn, app, "UNDER_REVIEW")
    await transition_event(conn, app, "SUBMITTED", "UNDER_REVIEW", "REVIEW_STARTED")
    survey = await submitted_survey(conn, app, next_origin())
    return app, survey


async def check_counts(conn: AsyncConnection) -> dict[str, int]:
    out: dict[str, int] = {}
    for name, _invariant, sql in SURVEY_QA_CHECKS:
        out[name] = len((await conn.execute(text(sql))).all())
    return out


# ---------------------------------------------------------------------------
# Clean install
# ---------------------------------------------------------------------------
class TestCleanInstall:
    async def test_head_cutover_and_tables(self, conn: AsyncConnection) -> None:
        # Head is 0016 (PR2-M3 increment 2); the 0015 cutover row is still exactly one.
        assert EXPECTED_SCHEMA_REVISION == "0016_pr2m3_resurvey_boundary"
        assert len(EXPECTED_SCHEMA_REVISION) <= 32
        assert await scalar(conn, "SELECT version_num FROM alembic_version") == (
            EXPECTED_SCHEMA_REVISION
        )
        assert await scalar(conn, "SELECT count(*) FROM survey_qa_gate_cutovers") == 1
        for table in (
            "survey_qa_reviews",
            "survey_legacy_qa_classifications",
            "survey_qa_gate_cutovers",
        ):
            assert await scalar(conn, f"SELECT to_regclass('public.{table}')") is not None
        # parcel_geometry_versions is unchanged by 0015 (ADR-0022 C-8): no new column.
        columns = {
            r[0]
            for r in (
                await conn.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_name = 'parcel_geometry_versions'"
                    )
                )
            ).all()
        }
        assert columns == {
            "id",
            "parcel_id",
            "version_no",
            "geometry",
            "area_sqm",
            "perimeter_m",
            "measurement_srid",
            "source_survey_id",
            "recorded_at",
        }

    async def test_seeded_database_satisfies_every_qa_invariant(
        self, seeded: AsyncConnection
    ) -> None:
        assert all(v == 0 for v in (await check_counts(seeded)).values())
        # The seed's accepted cases went through QA by a distinct synthetic reviewer.
        assert (
            await scalar(
                seeded,
                "SELECT count(*) FROM surveys s WHERE s.status = 'ACCEPTED' AND NOT EXISTS "
                "(SELECT 1 FROM survey_qa_reviews q WHERE q.survey_id = s.id "
                "AND q.decision = 'APPROVED')",
            )
            == 0
        )


# ---------------------------------------------------------------------------
# The QA gate (C-4)
# ---------------------------------------------------------------------------
class TestQaGate:
    async def test_submitted_survey_cannot_be_accepted_without_qa(
        self, seeded: AsyncConnection
    ) -> None:
        app, survey = await submitted_case(seeded)
        await insert_review(seeded, survey, app, "ACCEPTED", reason=None)
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
            {"s": survey},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_qa_in_review_cannot_jump_to_accepted(self, seeded: AsyncConnection) -> None:
        app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        await insert_review(seeded, survey, app, "ACCEPTED", reason=None)
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
            {"s": survey},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_qa_approval_needs_a_matching_qa_review(self, seeded: AsyncConnection) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'QA_APPROVED' WHERE id = CAST(:s AS uuid)",
            {"s": survey},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_qa_approved_then_accepted(self, seeded: AsyncConnection) -> None:
        app, survey = await submitted_case(seeded)
        await qa_approve(seeded, survey)
        assert await status_of(seeded, survey) == "QA_APPROVED"
        await insert_review(seeded, survey, app, "ACCEPTED", reason=None)
        await seeded.execute(
            text("UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        assert await status_of(seeded, survey) == "ACCEPTED"

    async def test_qa_review_only_while_in_qa_review(self, seeded: AsyncConnection) -> None:
        _app, survey = await submitted_case(seeded)
        savepoint = await seeded.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            await insert_qa_review(seeded, survey)
        await savepoint.rollback()
        assert sqlstate(caught.value) == PREREQUISITE

    async def test_assigned_surveyor_cannot_qa_their_own_survey(
        self, seeded: AsyncConnection
    ) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO survey_qa_reviews
                (survey_id, survey_capture_version, survey_revision, decision, checks,
                 reviewed_geometry_sha256, reviewed_by_subject, idempotency_key, request_sha256)
            SELECT id, capture_version, version, 'APPROVED', '{}'::jsonb, repeat('0', 64),
                   :subject, 'k', repeat('c', 64)
              FROM surveys WHERE id = CAST(:s AS uuid)
            """,
            {"s": survey, "subject": SURVEYOR},
        )
        assert sqlstate(exc) == INSUFFICIENT_PRIVILEGE

    async def test_qa_review_hashes_the_reviewed_geometry(self, seeded: AsyncConnection) -> None:
        _app, survey = await submitted_case(seeded)
        review = await qa_approve(seeded, survey)
        stored, expected = (
            await seeded.execute(
                text(
                    """
                    SELECT q.reviewed_geometry_sha256,
                           encode(sha256(ST_AsEWKB(s.draft_geometry, 'NDR')), 'hex')
                      FROM survey_qa_reviews q JOIN surveys s ON s.id = q.survey_id
                     WHERE q.id = CAST(:q AS uuid)
                    """
                ),
                {"q": review},
            )
        ).one()
        assert stored == expected and stored != "0" * 64

    async def test_returned_survey_is_final_and_reviews_are_append_only(
        self, seeded: AsyncConnection
    ) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        successor = await scalar(
            seeded,
            """
            INSERT INTO surveys (registration_application_id, survey_purpose,
                assigned_surveyor_subject, assigned_by_subject, capture_method, version,
                supersedes_survey_id)
            SELECT registration_application_id, survey_purpose, assigned_surveyor_subject,
                   :qa, capture_method, version + 1, id
              FROM surveys WHERE id = CAST(:s AS uuid)
            RETURNING id
            """,
            {"s": survey, "qa": QA_REVIEWER},
        )
        review = await insert_qa_review(
            seeded, survey, decision="RETURNED", successor=str(successor), reason="Re-capture."
        )
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_RETURNED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        for sql in (
            "UPDATE surveys SET status = 'QA_APPROVED' WHERE id = CAST(:s AS uuid)",
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"s": survey})
            assert sqlstate(exc) == PREREQUISITE, sql
        for sql in (
            "UPDATE survey_qa_reviews SET reason = 'x' WHERE id = CAST(:q AS uuid)",
            "DELETE FROM survey_qa_reviews WHERE id = CAST(:q AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"q": review})
            assert sqlstate(exc) == PREREQUISITE, sql
        assert all(v == 0 for v in (await check_counts(seeded)).values())

    async def test_return_needs_a_reason_and_a_successor(self, seeded: AsyncConnection) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO survey_qa_reviews
                (survey_id, survey_capture_version, survey_revision, decision, checks,
                 reviewed_geometry_sha256, reviewed_by_subject, idempotency_key, request_sha256)
            SELECT id, capture_version, version, 'RETURNED', '{}'::jsonb, repeat('0', 64),
                   :qa, 'k', repeat('c', 64)
              FROM surveys WHERE id = CAST(:s AS uuid)
            """,
            {"s": survey, "qa": QA_REVIEWER},
        )
        assert sqlstate(exc) == CHECK_VIOLATION

    async def test_evidence_is_frozen_during_qa(self, seeded: AsyncConnection) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        for sql in (
            "UPDATE surveys SET notes = 'edited' WHERE id = CAST(:s AS uuid)",
            "UPDATE surveys SET draft_geometry = ST_Translate(draft_geometry, 0.001, 0) "
            "WHERE id = CAST(:s AS uuid)",
            "INSERT INTO survey_points (survey_id, sequence, latitude, longitude, captured_at) "
            "VALUES (CAST(:s AS uuid), 99, 8.42, -13.2, now())",
            "INSERT INTO survey_photos (survey_id, object_key, content_type, size_bytes, sha256, "
            "storage_etag, uploaded_by_subject) VALUES (CAST(:s AS uuid), 'survey_photos/t/y.jpg', "
            "'image/jpeg', 10, repeat('a', 64), 'e', 'm6-surveyor')",
        ):
            exc = await expect_db_error(seeded, sql, {"s": survey})
            assert sqlstate(exc) == PREREQUISITE, sql


# ---------------------------------------------------------------------------
# C-7 follow-up: the surveyor's assigned list carries the authoritative QA return
# ---------------------------------------------------------------------------
#: Exactly the columns `list_assigned_surveys` may return: no reviewer subject, comment,
#: review time or checks.
ASSIGNED_COLUMNS = {
    "id",
    "survey_purpose",
    "status",
    "capture_method",
    "capture_version",
    "horizontal_accuracy_target_m",
    "assignment_instructions",
    "updated_at",
    "point_count",
    "qa_returned_revision",
    "qa_return_reason",
}


class TestAssignedQaFeedback:
    async def _successor(self, conn: AsyncConnection, survey: str, instructions: str) -> str:
        return str(
            await scalar(
                conn,
                """
                INSERT INTO surveys (registration_application_id, survey_purpose,
                    assigned_surveyor_subject, assigned_by_subject, capture_method, version,
                    supersedes_survey_id, assignment_instructions)
                SELECT registration_application_id, survey_purpose, assigned_surveyor_subject,
                       :qa, capture_method, version + 1, id, :i
                  FROM surveys WHERE id = CAST(:s AS uuid)
                RETURNING id
                """,
                {"s": survey, "qa": QA_REVIEWER, "i": instructions},
            )
        )

    async def _listed(self, conn: AsyncConnection, subject: str) -> dict[str, Any]:
        rows = await cadastre_repo.list_assigned_surveys(conn, subject, None)  # type: ignore[arg-type]
        return {str(r.id): r for r in rows}

    async def test_genuine_return_is_structured_and_minimised(
        self, seeded: AsyncConnection
    ) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        successor = await self._successor(seeded, survey, "Synthetic staff instructions.")
        await insert_qa_review(
            seeded, survey, decision="RETURNED", successor=successor, reason="Re-observe c2."
        )
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_RETURNED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        listed = await self._listed(seeded, SURVEYOR)
        assert survey not in listed
        row = listed[successor]
        assert set(row._mapping) == ASSIGNED_COLUMNS
        assert (row.qa_returned_revision, row.qa_return_reason) == (1, "Re-observe c2.")
        assert row.assignment_instructions == "Synthetic staff instructions."
        # Another surveyor never receives it.
        assert successor not in await self._listed(seeded, "another-surveyor")

    async def test_text_imitating_a_return_is_not_feedback(self, seeded: AsyncConnection) -> None:
        _app, survey = await submitted_case(seeded)
        await seeded.execute(
            text("UPDATE surveys SET status = 'QA_IN_REVIEW' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        imitation = "QA RETURNED (revision 1): Synthetic imitation, no QA decision."
        successor = await self._successor(seeded, survey, imitation)
        row = (await self._listed(seeded, SURVEYOR))[successor]
        assert row.assignment_instructions == imitation
        assert row.qa_returned_revision is None and row.qa_return_reason is None


# ---------------------------------------------------------------------------
# Registration needs a QA basis; registered parcels keep their status (C-4, C-5)
# ---------------------------------------------------------------------------
class TestRegistrationAndParcelGuards:
    async def test_registration_through_the_qa_path_succeeds(self, seeded: AsyncConnection) -> None:
        case = await register_case(seeded, next_origin())
        assert (
            await scalar(
                seeded,
                "SELECT status FROM parcels WHERE id = CAST(:p AS uuid)",
                {"p": case["parcel"]},
            )
            == "REGISTERED"
        )
        assert all(v == 0 for v in (await check_counts(seeded)).values())

    async def test_approved_registration_without_qa_basis_is_refused(
        self, seeded: AsyncConnection
    ) -> None:
        app = await submitted_application(seeded)
        survey = await submitted_survey(seeded, app, next_origin())
        review = await accept_case(seeded, app, survey)
        # A decision naming a survey that has no QA basis is refused by the database.
        other_app, other = await submitted_case(seeded)
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO registration_decisions
                (application_id, decision, application_version, survey_review_id, survey_id,
                 parcel_id, interest_type, final_validation_report, decided_by_subject,
                 idempotency_key, request_sha256)
            SELECT CAST(:a AS uuid), 'APPROVED', 5, CAST(:r AS uuid), CAST(:s AS uuid),
                   (SELECT id FROM parcels LIMIT 1), 'FREEHOLD_SOLE', '{}'::jsonb, 'officer',
                   :k, repeat('b', 64)
            """,
            {"a": other_app, "r": review, "s": other, "k": f"approve-{uuid4()}"},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_registered_parcel_cannot_change_status(self, seeded: AsyncConnection) -> None:
        case = await register_case(seeded, next_origin())
        for target in ("RETIRED", "SUPERSEDED", "PROVISIONAL"):
            exc = await expect_db_error(
                seeded,
                "UPDATE parcels SET status = :t WHERE id = CAST(:p AS uuid)",
                {"t": target, "p": case["parcel"]},
            )
            assert sqlstate(exc) == PREREQUISITE, target
        versions = await scalar(
            seeded,
            "SELECT count(*) FROM parcel_geometry_versions WHERE parcel_id = CAST(:p AS uuid)",
            {"p": case["parcel"]},
        )
        assert versions == 1

    async def test_non_registered_parcel_status_changes_still_work(
        self, seeded: AsyncConnection
    ) -> None:
        # PR1 behaviour kept: a provisional fixture parcel may still be retired.
        await seeded.execute(
            text("UPDATE parcels SET status = 'RETIRED' WHERE parcel_ref = 'SL-WAU-900005'")
        )
        assert (
            await scalar(seeded, "SELECT status FROM parcels WHERE parcel_ref = 'SL-WAU-900005'")
            == "RETIRED"
        )


# ---------------------------------------------------------------------------
# PR1_PRE_QA (OI-4, OI-5)
# ---------------------------------------------------------------------------
class TestLegacyMarker:
    async def _legacy_accepted(self, conn: AsyncConnection, *, before_cutover: bool) -> str:
        """An ACCEPTED survey without QA, as PR1 left it (the QA guard is bypassed here
        only to recreate pre-0015 state inside the rolled-back test transaction)."""
        app, survey = await submitted_case(conn)
        review = await insert_review(conn, survey, app, "ACCEPTED", reason=None)
        if before_cutover:
            # survey_reviews is append-only; the test row is inserted with an old time.
            await conn.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            await conn.execute(text("ALTER TABLE survey_reviews DISABLE TRIGGER USER"))
            await conn.execute(
                text(
                    "UPDATE survey_reviews SET decided_at = "
                    "(SELECT cutover_at - interval '1 day' FROM survey_qa_gate_cutovers) "
                    "WHERE id = CAST(:r AS uuid)"
                ),
                {"r": review},
            )
            await conn.execute(text("ALTER TABLE survey_reviews ENABLE TRIGGER USER"))
        await conn.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        await conn.execute(text("ALTER TABLE surveys DISABLE TRIGGER surveys_m5_guard"))
        await conn.execute(
            text("UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)"),
            {"s": survey},
        )
        await conn.execute(text("ALTER TABLE surveys ENABLE TRIGGER surveys_m5_guard"))
        return review

    async def _mark(self, conn: AsyncConnection, review: str) -> str:
        return """
            INSERT INTO survey_legacy_qa_classifications
                (survey_id, classification, survey_review_id, cutover_revision)
            SELECT r.survey_id, 'PR1_PRE_QA', r.id, '0015_pr2m3_survey_qa'
              FROM survey_reviews r WHERE r.id = CAST(:r AS uuid)
        """

    async def test_marker_passes_l1_to_l4_and_is_append_only(self, seeded: AsyncConnection) -> None:
        review = await self._legacy_accepted(seeded, before_cutover=True)
        await seeded.execute(text(await self._mark(seeded, review)), {"r": review})
        survey = await scalar(
            seeded,
            "SELECT survey_id FROM survey_reviews WHERE id = CAST(:r AS uuid)",
            {"r": review},
        )
        for sql in (
            "UPDATE survey_legacy_qa_classifications SET classification = 'PR1_PRE_QA' "
            "WHERE survey_id = CAST(:s AS uuid)",
            "DELETE FROM survey_legacy_qa_classifications WHERE survey_id = CAST(:s AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"s": str(survey)})
            assert sqlstate(exc) == PREREQUISITE, sql
        # A PR1_PRE_QA survey is never shown as QA-approved: no QA review row exists.
        assert (
            await scalar(
                seeded,
                "SELECT count(*) FROM survey_qa_reviews WHERE survey_id = CAST(:s AS uuid)",
                {"s": str(survey)},
            )
            == 0
        )
        assert all(v == 0 for v in (await check_counts(seeded)).values())

    async def test_marker_refused_after_cutover_l4(self, seeded: AsyncConnection) -> None:
        review = await self._legacy_accepted(seeded, before_cutover=False)
        exc = await expect_db_error(seeded, await self._mark(seeded, review), {"r": review})
        assert sqlstate(exc) == CHECK_VIOLATION
        # Without a QA basis the invariant reports it, and registration would be refused.
        assert (await check_counts(seeded))["accepted_survey_without_qa_basis"] == 1

    async def test_marker_refused_for_a_non_accepted_review_l1(
        self, seeded: AsyncConnection
    ) -> None:
        app, survey = await submitted_case(seeded)
        review = await insert_review(seeded, survey, app, "REJECTED")
        exc = await expect_db_error(seeded, await self._mark(seeded, review), {"r": review})
        assert sqlstate(exc) == CHECK_VIOLATION

    async def _tampered(
        self, conn: AsyncConnection, sql: str, *, drop_constraint: str | None = None
    ) -> str:
        """A pre-cut-over PR1 acceptance (L-1 and L-4 pass) with one fact then broken.

        The append-only guard of survey_reviews (and, if named, one CHECK) is bypassed
        only inside the rolled-back test transaction, to recreate a legacy row that fails
        exactly one criterion.
        """
        review = await self._legacy_accepted(conn, before_cutover=True)
        await conn.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        if drop_constraint is not None:
            await conn.execute(
                text(f"ALTER TABLE survey_reviews DROP CONSTRAINT {drop_constraint}")
            )
        await conn.execute(text("ALTER TABLE survey_reviews DISABLE TRIGGER USER"))
        await conn.execute(text(sql), {"r": review})
        await conn.execute(text("ALTER TABLE survey_reviews ENABLE TRIGGER USER"))
        return review

    async def test_marker_refused_for_another_capture_version_l2(
        self, seeded: AsyncConnection
    ) -> None:
        review = await self._tampered(
            seeded,
            "UPDATE survey_reviews SET survey_capture_version = survey_capture_version + 1 "
            "WHERE id = CAST(:r AS uuid)",
        )
        exc = await expect_db_error(seeded, await self._mark(seeded, review), {"r": review})
        assert sqlstate(exc) == CHECK_VIOLATION

    async def test_marker_refused_without_accepted_geometry_l3(
        self, seeded: AsyncConnection
    ) -> None:
        # The CHECK survey_reviews_accepted_geometry already makes this state impossible.
        # It is dropped inside the rolled-back test transaction so that the marker guard is
        # shown to refuse L-3 on its own.
        review = await self._tampered(
            seeded,
            "UPDATE survey_reviews SET accepted_geometry = NULL WHERE id = CAST(:r AS uuid)",
            drop_constraint="survey_reviews_accepted_geometry",
        )
        exc = await expect_db_error(seeded, await self._mark(seeded, review), {"r": review})
        assert sqlstate(exc) == CHECK_VIOLATION


# ---------------------------------------------------------------------------
# Upgrade 0014 -> 0015 and downgrade refusal
# ---------------------------------------------------------------------------
class TestUpgrade:
    def test_0015_refuses_downgrade(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0
        refused = alembic(url, "downgrade", "0014_pr2m2_land_rights")
        assert refused.returncode != 0
        assert "PR2-M3 intentionally refuses downgrade" in refused.stderr

    def test_seeded_0014_upgrade_marks_pre_cutover_acceptances_only(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0014_pr2m2_land_rights").returncode == 0

        async def populate() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)  # M6 cases: accepted, rejected, correction, pending
                    await register_case(c, next_origin())  # PR1-path registration
            finally:
                await engine.dispose()

        async def fingerprints() -> dict[str, tuple[int, str]]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    out: dict[str, tuple[int, str]] = {}
                    for t in UNCHANGED_TABLES:
                        # Table names come from the fixed tuple above, never from input.
                        # 0016 adds survey_reviews.resurvey_case_id (NULL on every existing
                        # row); the fingerprint compares every other column's value.
                        row_text = ROW_TEXT.get(t, "x::text")
                        row = (
                            await c.execute(
                                text(
                                    f"SELECT count(*), md5(COALESCE(string_agg(md5({row_text}), '' "  # noqa: S608
                                    f"ORDER BY x.id), '')) FROM {t} x"
                                )
                            )
                        ).one()
                        out[t] = (int(row[0]), str(row[1]))
                    return out
            finally:
                await engine.dispose()

        async def counts() -> dict[str, int]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    return {
                        "accepted": int(
                            await scalar(
                                c, "SELECT count(*) FROM surveys WHERE status = 'ACCEPTED'"
                            )
                        ),
                        "pending": int(
                            await scalar(
                                c,
                                "SELECT count(*) FROM surveys WHERE status = 'SUBMITTED_FOR_REVIEW'",
                            )
                        ),
                    }
            finally:
                await engine.dispose()

        asyncio.run(populate())
        before = asyncio.run(fingerprints())
        before_counts = asyncio.run(counts())
        assert before_counts["accepted"] >= 4 and before_counts["pending"] >= 1
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]
        assert asyncio.run(fingerprints()) == before
        assert asyncio.run(counts()) == before_counts

        async def after() -> dict[str, Any]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    marked = int(
                        await scalar(c, "SELECT count(*) FROM survey_legacy_qa_classifications")
                    )
                    qa_rows = int(await scalar(c, "SELECT count(*) FROM survey_qa_reviews"))
                    checks = await check_counts(c)
                    report = await build_report(c)
                    head = await scalar(c, "SELECT version_num FROM alembic_version")
                    await c.rollback()
                    return {
                        "marked": marked,
                        "qa_rows": qa_rows,
                        "checks": checks,
                        "report": report,
                        "head": head,
                    }
            finally:
                await engine.dispose()

        result = asyncio.run(after())
        assert result["head"] == EXPECTED_SCHEMA_REVISION
        # Every PR1 acceptance passes L-1..L-4 and is marked; nothing is a QA review.
        assert result["marked"] == before_counts["accepted"]
        assert result["qa_rows"] == 0
        assert all(v == 0 for v in result["checks"].values()), result["checks"]
        report = result["report"]
        assert report["pr1PreQaPassing"] == before_counts["accepted"]
        assert report["pr1PreQaFailing"] == 0 and report["exceptions"] == []
        assert report["submittedForReviewNeedingQa"] == before_counts["pending"]
