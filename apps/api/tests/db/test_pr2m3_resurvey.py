"""PR2-M3 migration 0016: legacy QA exceptions, resurvey cases, field evidence, parcel
status history, boundary-correction proposals and geometry-version hardening.

Real PostGIS, real migrations, every `seeded` test rolled back. These prove the database
half of ADR-0022 C-2, C-4, C-5 and OI-9 independently of the service layer:

* the legacy QA route accepts only ACCEPTED surveys that fail L-1..L-4, computes the failed
  criteria itself, refuses the assigned surveyor (SoD-2) and is append-only; an APPROVED
  legacy review is a registration QA basis;
* a survey review has exactly one parent (an application or a resurvey case);
* a resurvey case is parcel-only, needs a REGISTERED parcel and never fabricates an
  application; a resurvey survey is never a registration basis;
* a boundary-correction proposal copies its geometry from a registry-accepted, QA-approved
  resurvey, has no approved or applied state, enforces reviewer separation, and leaves
  parcels.geometry and parcel_geometry_versions untouched;
* parcel_geometry_versions accepts rows only from the parcel trigger;
* parcel status history is append-only and written by the database;
* field evidence is frozen once its parent is submitted or closed and can only be
  superseded;
* the 0015 -> 0016 upgrade changes no existing row and back-fills one status row per
  parcel; downgrade is refused.

All data synthetic.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

from app.db.seed import seed
from app.ops.integrity_check import M3_RESURVEY_CHECKS, SURVEY_QA_CHECKS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic, expect_db_error, sqlstate
from tests.db.m6_helpers import (
    SIDE,
    insert_review,
    qa_approve,
    set_status,
    square,
    submitted_application,
    submitted_survey,
    transition_event,
)
from tests.db.m7_helpers import register_case
from tests.db.test_m6_upgrade import CRS
from tests.db.test_m7_anchoring import next_origin

PREREQUISITE = "55000"
CHECK_VIOLATION = "23514"
UNIQUE_VIOLATION = "23505"
INSUFFICIENT_PRIVILEGE = "42501"

SURVEYOR = "m6-surveyor"
OFFICER = "m3-case-officer"
REQUESTER = "m3-requester"
REVIEWER = "m3-proposal-reviewer"
LEGACY_REVIEWER = "m3-legacy-qa"


async def scalar(conn: AsyncConnection, sql: str, params: dict[str, Any] | None = None) -> Any:
    return (await conn.execute(text(sql), params or {})).scalar()


async def bypassed(
    conn: AsyncConnection,
    table: str,
    sql: str,
    params: dict[str, Any],
    *,
    trigger: str = "USER",
) -> None:
    """Run `sql` with `table`'s guard disabled, ONLY to recreate legacy state inside the
    rolled-back test transaction. Deferred checks are flushed first and re-deferred after."""
    await conn.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    await conn.execute(text(f"ALTER TABLE {table} DISABLE TRIGGER {trigger}"))
    await conn.execute(text(sql), params)
    await conn.execute(text(f"ALTER TABLE {table} ENABLE TRIGGER {trigger}"))
    await conn.execute(text("SET CONSTRAINTS ALL DEFERRED"))


async def geometry_sha(conn: AsyncConnection, parcel: str) -> str:
    return str(
        await scalar(
            conn,
            "SELECT encode(sha256(ST_AsEWKB(geometry, 'NDR')), 'hex') FROM parcels "
            "WHERE id = CAST(:p AS uuid)",
            {"p": parcel},
        )
    )


async def version_count(conn: AsyncConnection, parcel: str) -> int:
    return int(
        await scalar(
            conn,
            "SELECT count(*) FROM parcel_geometry_versions WHERE parcel_id = CAST(:p AS uuid)",
            {"p": parcel},
        )
    )


# ---------------------------------------------------------------------------
# Builders (every state reached through the guarded transitions the API uses)
# ---------------------------------------------------------------------------
async def open_case(conn: AsyncConnection, parcel: str, *, subject: str = OFFICER) -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO resurvey_cases
                (parcel_id, reason, created_by_subject, idempotency_key, request_sha256)
            VALUES (CAST(:p AS uuid), 'Synthetic boundary re-check.', :s, :k, repeat('d', 64))
            RETURNING id
            """,
            {"p": parcel, "s": subject, "k": f"case-{uuid4()}"},
        )
    )


async def new_resurvey(
    conn: AsyncConnection,
    parcel: str,
    *,
    surveyor: str = SURVEYOR,
    supersedes: str | None = None,
    version: int = 1,
) -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO surveys
                (parcel_id, survey_purpose, assigned_surveyor_subject, assigned_by_subject,
                 capture_method, supersedes_survey_id, version)
            VALUES (CAST(:p AS uuid), 'RESURVEY', :surveyor, :officer, 'GNSS_HANDHELD',
                    CAST(:sup AS uuid), :v)
            RETURNING id
            """,
            {
                "p": parcel,
                "surveyor": surveyor,
                "officer": OFFICER,
                "sup": supersedes,
                "v": version,
            },
        )
    )


async def link(conn: AsyncConnection, case: str, survey: str) -> None:
    await conn.execute(
        text(
            "INSERT INTO resurvey_case_surveys (survey_id, resurvey_case_id) "
            "VALUES (CAST(:s AS uuid), CAST(:c AS uuid))"
        ),
        {"s": survey, "c": case},
    )


async def capture(conn: AsyncConnection, survey: str, origin: tuple[float, float]) -> None:
    """ASSIGNED -> IN_PROGRESS with a four-point boundary."""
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
            {"s": survey, "u": str(uuid4()), "n": sequence, "lat": lat, "lon": lon},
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
        {"s": survey},
    )


async def submit(conn: AsyncConnection, survey: str) -> None:
    await conn.execute(
        text(
            """
            UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW', completed_at = now(),
                   submitted_at = now(), capture_version = capture_version + 1
             WHERE id = CAST(:s AS uuid)
            """
        ),
        {"s": survey},
    )


async def case_review(
    conn: AsyncConnection,
    case: str,
    survey: str,
    decision: str = "ACCEPTED",
    *,
    reviewer: str = OFFICER,
    successor: str | None = None,
) -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO survey_reviews
                (survey_id, resurvey_case_id, decision, survey_capture_version,
                 survey_revision, accepted_geometry, area_sqm, perimeter_m,
                 measurement_srid, validation_report, reason, successor_survey_id,
                 decided_by_subject, idempotency_key, request_sha256)
            SELECT s.id, CAST(:c AS uuid), :d, s.capture_version, s.version,
                   CASE WHEN :d = 'ACCEPTED' THEN s.draft_geometry END,
                   CASE WHEN :d = 'ACCEPTED' THEN 100.0 END,
                   CASE WHEN :d = 'ACCEPTED' THEN 40.0 END,
                   CASE WHEN :d = 'ACCEPTED' THEN 32628 END,
                   '{"geometryValid": true}'::jsonb,
                   CASE WHEN :d = 'ACCEPTED' THEN NULL ELSE 'Synthetic reason.' END,
                   CAST(:successor AS uuid), :reviewer, :k, repeat('a', 64)
              FROM surveys s WHERE s.id = CAST(:s AS uuid)
            RETURNING id
            """,
            {
                "c": case,
                "s": survey,
                "d": decision,
                "successor": successor,
                "reviewer": reviewer,
                "k": f"case-review-{uuid4()}",
            },
        )
    )


async def submitted_resurvey(conn: AsyncConnection) -> dict[str, str]:
    """A REGISTERED parcel, an OPEN case and its submitted resurvey (shifted boundary)."""
    origin = next_origin()
    registered = await register_case(conn, origin)
    parcel = registered["parcel"]
    case = await open_case(conn, parcel)
    survey = await new_resurvey(conn, parcel)
    await link(conn, case, survey)
    await capture(conn, survey, (origin[0] + SIDE / 4, origin[1]))
    await submit(conn, survey)
    return {"parcel": parcel, "case": case, "survey": survey}


async def accepted_resurvey(conn: AsyncConnection) -> dict[str, str]:
    """... QA-approved, registry-accepted; the case is SURVEY_ACCEPTED."""
    out = await submitted_resurvey(conn)
    qa = await qa_approve(conn, out["survey"])
    assert qa is not None
    review = await case_review(conn, out["case"], out["survey"])
    await conn.execute(
        text("UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)"),
        {"s": out["survey"]},
    )
    await conn.execute(
        text(
            "UPDATE resurvey_cases SET status = 'SURVEY_ACCEPTED', version = version + 1, "
            "accepted_survey_review_id = CAST(:r AS uuid) WHERE id = CAST(:c AS uuid)"
        ),
        {"r": review, "c": out["case"]},
    )
    return {**out, "review": review, "qa": qa}


async def propose(
    conn: AsyncConnection, scenario: dict[str, str], *, requester: str = REQUESTER
) -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO boundary_correction_proposals
                (parcel_id, resurvey_case_id, source_survey_id, source_survey_review_id,
                 source_qa_review_id, validation_report, reason, requested_by_subject,
                 idempotency_key, request_sha256)
            VALUES (CAST(:p AS uuid), CAST(:c AS uuid), CAST(:s AS uuid), CAST(:r AS uuid),
                    CAST(:q AS uuid), '{}'::jsonb, 'Synthetic proposed correction.', :who,
                    :k, repeat('e', 64))
            RETURNING id
            """,
            {
                "p": scenario["parcel"],
                "c": scenario["case"],
                "s": scenario["survey"],
                "r": scenario["review"],
                "q": scenario["qa"],
                "who": requester,
                "k": f"proposal-{uuid4()}",
            },
        )
    )


def _transition(status: str, field: str, who: str, extra: str = "") -> str:
    return (
        f"UPDATE boundary_correction_proposals SET status = '{status}', "  # noqa: S608
        f"version = version + 1, {field} = '{who}'{extra} WHERE id = CAST(:b AS uuid)"
    )


START_REVIEW = "review_started_by_subject"


async def check_counts(conn: AsyncConnection) -> dict[str, int]:
    out: dict[str, int] = {}
    for name, _invariant, sql in (*SURVEY_QA_CHECKS, *M3_RESURVEY_CHECKS):
        out[name] = len((await conn.execute(text(sql))).all())
    return out


# ---------------------------------------------------------------------------
# Legacy QA exception route (C-4)
# ---------------------------------------------------------------------------
class TestLegacyQa:
    async def _accepted_without_qa(
        self, conn: AsyncConnection, *, before_cutover: bool
    ) -> tuple[str, str, str]:
        """An ACCEPTED survey with no QA review, as PR1 left it. The QA guard is bypassed
        only to recreate pre-0015 state inside the rolled-back test transaction."""
        app = await submitted_application(conn)
        await set_status(conn, app, "UNDER_REVIEW")
        await transition_event(conn, app, "SUBMITTED", "UNDER_REVIEW", "REVIEW_STARTED")
        survey = await submitted_survey(conn, app, next_origin())
        review = await insert_review(conn, survey, app, "ACCEPTED", reason=None)
        if before_cutover:
            await bypassed(
                conn,
                "survey_reviews",
                "UPDATE survey_reviews SET decided_at = "
                "(SELECT cutover_at - interval '1 day' FROM survey_qa_gate_cutovers) "
                "WHERE id = CAST(:r AS uuid)",
                {"r": review},
            )
        await self._force_accepted(conn, survey)
        return app, survey, review

    @staticmethod
    async def _force_accepted(conn: AsyncConnection, survey: str) -> None:
        await bypassed(
            conn,
            "surveys",
            "UPDATE surveys SET status = 'ACCEPTED' WHERE id = CAST(:s AS uuid)",
            {"s": survey},
            trigger="surveys_m5_guard",
        )

    @staticmethod
    def _legacy_sql(decision: str = "APPROVED", reviewer: str = LEGACY_REVIEWER) -> str:
        reason = "NULL" if decision == "APPROVED" else "'Synthetic: boundary not acceptable.'"
        return f"""
            INSERT INTO survey_legacy_qa_reviews
                (survey_id, survey_capture_version, survey_revision, decision,
                 failed_criteria, checks, reviewed_geometry_sha256, reason,
                 reviewed_by_subject, idempotency_key, request_sha256)
            SELECT s.id, s.capture_version, s.version, '{decision}',
                   ARRAY['L-1']::text[], '{{}}'::jsonb, repeat('0', 64), {reason},
                   '{reviewer}', 'legacy-' || gen_random_uuid(), repeat('f', 64)
              FROM surveys s WHERE s.id = CAST(:s AS uuid)
            RETURNING id
        """  # noqa: S608 - test-only literals

    async def _failed(self, conn: AsyncConnection, legacy: str) -> list[str]:
        return list(
            await scalar(
                conn,
                "SELECT failed_criteria FROM survey_legacy_qa_reviews WHERE id = CAST(:g AS uuid)",
                {"g": legacy},
            )
        )

    async def test_post_cutover_acceptance_fails_l4_and_is_reviewable(
        self, seeded: AsyncConnection
    ) -> None:
        _app, survey, _review = await self._accepted_without_qa(seeded, before_cutover=False)
        legacy = await scalar(seeded, self._legacy_sql(), {"s": survey})
        # The guard computes the criteria; the caller's ARRAY['L-1'] is overwritten.
        assert await self._failed(seeded, str(legacy)) == ["L-4"]
        sha = await scalar(
            seeded,
            "SELECT reviewed_geometry_sha256 = encode(sha256(ST_AsEWKB(s.draft_geometry, "
            "'NDR')), 'hex') FROM survey_legacy_qa_reviews g JOIN surveys s ON s.id = "
            "g.survey_id WHERE g.id = CAST(:g AS uuid)",
            {"g": str(legacy)},
        )
        assert sha is True
        # Append-only, and one review per capture version.
        for sql in (
            "UPDATE survey_legacy_qa_reviews SET decision = 'NOT_APPROVED' "
            "WHERE id = CAST(:g AS uuid)",
            "DELETE FROM survey_legacy_qa_reviews WHERE id = CAST(:g AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"g": str(legacy)})
            assert sqlstate(exc) == PREREQUISITE, sql
        again = await expect_db_error(seeded, self._legacy_sql(), {"s": survey})
        # survey_legacy_qa_reviews_one_per_capture: one legacy decision per capture version.
        assert sqlstate(again) == UNIQUE_VIOLATION
        # The survey row is untouched by the legacy route.
        assert (
            await scalar(
                seeded, "SELECT status FROM surveys WHERE id = CAST(:s AS uuid)", {"s": survey}
            )
            == "ACCEPTED"
        )

    async def test_assigned_surveyor_cannot_legacy_review(self, seeded: AsyncConnection) -> None:
        _app, survey, _review = await self._accepted_without_qa(seeded, before_cutover=False)
        exc = await expect_db_error(seeded, self._legacy_sql(reviewer=SURVEYOR), {"s": survey})
        assert sqlstate(exc) == INSUFFICIENT_PRIVILEGE

    async def test_not_approved_needs_reason(self, seeded: AsyncConnection) -> None:
        _app, survey, _review = await self._accepted_without_qa(seeded, before_cutover=False)
        legacy = await scalar(seeded, self._legacy_sql("NOT_APPROVED"), {"s": survey})
        assert legacy is not None
        missing = self._legacy_sql("NOT_APPROVED").replace(
            "'Synthetic: boundary not acceptable.'", "NULL"
        )
        _a2, other, _r2 = await self._accepted_without_qa(seeded, before_cutover=False)
        exc = await expect_db_error(seeded, missing, {"s": other})
        assert sqlstate(exc) == CHECK_VIOLATION

    async def test_combined_l2_and_l4_failures_are_recorded(self, seeded: AsyncConnection) -> None:
        _app, survey, review = await self._accepted_without_qa(seeded, before_cutover=False)
        await bypassed(
            seeded,
            "survey_reviews",
            "UPDATE survey_reviews SET survey_capture_version = survey_capture_version + 1 "
            "WHERE id = CAST(:r AS uuid)",
            {"r": review},
        )
        legacy = await scalar(seeded, self._legacy_sql(), {"s": survey})
        assert await self._failed(seeded, str(legacy)) == ["L-2", "L-4"]

    async def test_l3_and_l1_are_detected(self, seeded: AsyncConnection) -> None:
        # L-3: CHECK survey_reviews_accepted_geometry makes this impossible; it is dropped
        # inside the rolled-back transaction so the guard is shown to detect it alone.
        _app, survey, review = await self._accepted_without_qa(seeded, before_cutover=True)
        await seeded.execute(
            text("ALTER TABLE survey_reviews DROP CONSTRAINT survey_reviews_accepted_geometry")
        )
        await bypassed(
            seeded,
            "survey_reviews",
            "UPDATE survey_reviews SET accepted_geometry = NULL WHERE id = CAST(:r AS uuid)",
            {"r": review},
        )
        legacy = await scalar(seeded, self._legacy_sql(), {"s": survey})
        assert await self._failed(seeded, str(legacy)) == ["L-3"]

        # L-1: ACCEPTED without any ACCEPTED review row.
        app = await submitted_application(seeded)
        await set_status(seeded, app, "UNDER_REVIEW")
        await transition_event(seeded, app, "SUBMITTED", "UNDER_REVIEW", "REVIEW_STARTED")
        orphan = await submitted_survey(seeded, app, next_origin())
        await self._force_accepted(seeded, orphan)
        legacy_l1 = await scalar(seeded, self._legacy_sql(), {"s": orphan})
        assert await self._failed(seeded, str(legacy_l1)) == ["L-1"]

    async def test_pr1_pre_qa_qa_approved_and_pending_surveys_are_refused(
        self, seeded: AsyncConnection
    ) -> None:
        # PR1_PRE_QA (passes L-1..L-4): the marker is the basis; no legacy review applies.
        _app, marked, review = await self._accepted_without_qa(seeded, before_cutover=True)
        await seeded.execute(
            text(
                """
                INSERT INTO survey_legacy_qa_classifications
                    (survey_id, classification, survey_review_id, cutover_revision)
                SELECT r.survey_id, 'PR1_PRE_QA', r.id, '0015_pr2m3_survey_qa'
                  FROM survey_reviews r WHERE r.id = CAST(:r AS uuid)
                """
            ),
            {"r": review},
        )
        exc = await expect_db_error(seeded, self._legacy_sql(), {"s": marked})
        assert sqlstate(exc) == PREREQUISITE
        # QA-approved and registered through the gate: no legacy review applies.
        registered = await register_case(seeded, next_origin())
        exc = await expect_db_error(seeded, self._legacy_sql(), {"s": registered["survey"]})
        assert sqlstate(exc) == PREREQUISITE
        # A survey still pending review is not ACCEPTED.
        app = await submitted_application(seeded)
        pending = await submitted_survey(seeded, app, next_origin())
        exc = await expect_db_error(seeded, self._legacy_sql(), {"s": pending})
        assert sqlstate(exc) == PREREQUISITE

    async def test_approved_legacy_review_is_a_registration_basis(
        self, seeded: AsyncConnection
    ) -> None:
        app, survey, review = await self._accepted_without_qa(seeded, before_cutover=False)
        await set_status(seeded, app, "SURVEY_ACCEPTED")
        await transition_event(seeded, app, "UNDER_REVIEW", "SURVEY_ACCEPTED", "SURVEY_ACCEPTED")
        parcel = await scalar(
            seeded,
            """
            INSERT INTO parcels (parcel_ref, district_id, geometry, measurement_srid, status,
                                 land_use, tenure_type, source_survey_id,
                                 registration_application_id, data_origin, created_by_subject,
                                 registered_at, registered_by_subject)
            SELECT 'SL-WAU-' || lpad(nextval('parcel_ref_seq')::text, 6, '0'), a.district_id,
                   ST_Multi(r.accepted_geometry), 32628, 'REGISTERED', 'RESIDENTIAL',
                   'FREEHOLD', r.survey_id, a.id, 'SYNTHETIC_TEST', 'm3-officer', now(),
                   'm3-officer'
              FROM survey_reviews r JOIN registration_applications a ON a.id = r.application_id
             WHERE r.id = CAST(:r AS uuid)
            RETURNING id
            """,
            {"r": review},
        )
        decision_sql = """
            INSERT INTO registration_decisions
                (application_id, decision, application_version, survey_review_id, survey_id,
                 parcel_id, interest_type, final_validation_report, decided_by_subject,
                 idempotency_key, request_sha256)
            VALUES (CAST(:a AS uuid), 'APPROVED', 5, CAST(:r AS uuid), CAST(:s AS uuid),
                    CAST(:p AS uuid), 'FREEHOLD_SOLE', '{}'::jsonb, 'm3-officer',
                    'approve-' || gen_random_uuid(), repeat('b', 64))
            RETURNING id
        """
        params = {"a": app, "r": review, "s": survey, "p": str(parcel)}
        exc = await expect_db_error(seeded, decision_sql, params)
        assert sqlstate(exc) == PREREQUISITE
        await seeded.execute(text(self._legacy_sql()), {"s": survey})
        assert await scalar(seeded, decision_sql, params) is not None


# ---------------------------------------------------------------------------
# Survey reviews: exactly one parent (OI-9)
# ---------------------------------------------------------------------------
class TestReviewParent:
    async def test_existing_reviews_keep_their_application_parent(
        self, seeded: AsyncConnection
    ) -> None:
        assert (
            await scalar(
                seeded,
                "SELECT count(*) FROM survey_reviews WHERE application_id IS NULL "
                "OR resurvey_case_id IS NOT NULL",
            )
            == 0
        )

    async def test_parent_must_be_exactly_one_and_must_match(self, seeded: AsyncConnection) -> None:
        resurvey = await submitted_resurvey(seeded)
        app = await submitted_application(seeded)
        app_survey = await submitted_survey(seeded, app, next_origin())
        base = """
            INSERT INTO survey_reviews
                (survey_id, application_id, resurvey_case_id, decision, survey_capture_version,
                 survey_revision, validation_report, reason, decided_by_subject,
                 idempotency_key, request_sha256)
            SELECT s.id, CAST(:a AS uuid), CAST(:c AS uuid), 'REJECTED', s.capture_version,
                   s.version, '{}'::jsonb, 'Synthetic.', 'm3-officer',
                   'parent-' || gen_random_uuid(), repeat('a', 64)
              FROM surveys s WHERE s.id = CAST(:s AS uuid)
        """
        cases = [
            # Both parents.
            {"s": resurvey["survey"], "a": app, "c": resurvey["case"]},
            # Neither parent.
            {"s": resurvey["survey"], "a": None, "c": None},
            # Case parent for an application survey.
            {"s": app_survey, "a": None, "c": resurvey["case"]},
            # Application parent for a resurvey survey.
            {"s": resurvey["survey"], "a": app, "c": None},
        ]
        for params in cases:
            exc = await expect_db_error(seeded, base, params)
            assert sqlstate(exc) == CHECK_VIOLATION, params
        # The valid parent is accepted.
        await seeded.execute(
            text(base), {"s": resurvey["survey"], "a": None, "c": resurvey["case"]}
        )


# ---------------------------------------------------------------------------
# Resurvey cases (OI-9)
# ---------------------------------------------------------------------------
class TestResurveyCase:
    async def test_case_needs_a_registered_parcel_and_one_open_case(
        self, seeded: AsyncConnection
    ) -> None:
        provisional = str(
            await scalar(seeded, "SELECT id FROM parcels WHERE parcel_ref = 'SL-WAU-900005'")
        )
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO resurvey_cases
                (parcel_id, reason, created_by_subject, idempotency_key, request_sha256)
            VALUES (CAST(:p AS uuid), 'x', 'o', 'k-prov', repeat('d', 64))
            """,
            {"p": provisional},
        )
        assert sqlstate(exc) == PREREQUISITE
        registered = await register_case(seeded, next_origin())
        case = await open_case(seeded, registered["parcel"])
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO resurvey_cases
                (parcel_id, reason, created_by_subject, idempotency_key, request_sha256)
            VALUES (CAST(:p AS uuid), 'x', 'o', 'k-dup', repeat('d', 64))
            """,
            {"p": registered["parcel"]},
        )
        assert sqlstate(exc) == UNIQUE_VIOLATION
        events = await scalar(
            seeded,
            "SELECT array_agg(event_type ORDER BY recorded_at) FROM resurvey_case_events "
            "WHERE resurvey_case_id = CAST(:c AS uuid)",
            {"c": case},
        )
        assert events == ["CREATED"]
        # No application was created for the case.
        assert (
            await scalar(
                seeded,
                "SELECT count(*) FROM registration_applications "
                "WHERE registered_parcel_id = CAST(:p AS uuid)",
                {"p": registered["parcel"]},
            )
            == 1
        )

    async def test_link_shape_and_one_open_survey(self, seeded: AsyncConnection) -> None:
        registered = await register_case(seeded, next_origin())
        parcel = registered["parcel"]
        case = await open_case(seeded, parcel)
        # An application survey cannot join a case.
        app = await submitted_application(seeded)
        app_survey = str(
            await scalar(
                seeded,
                """
                INSERT INTO surveys (registration_application_id, survey_purpose,
                                     assigned_surveyor_subject, assigned_by_subject,
                                     capture_method)
                VALUES (CAST(:a AS uuid), 'NEW_REGISTRATION', 'm6-surveyor', 'o', 'GNSS_HANDHELD')
                RETURNING id
                """,
                {"a": app},
            )
        )
        sql = (
            "INSERT INTO resurvey_case_surveys (survey_id, resurvey_case_id) "
            "VALUES (CAST(:s AS uuid), CAST(:c AS uuid))"
        )
        exc = await expect_db_error(seeded, sql, {"s": app_survey, "c": case})
        assert sqlstate(exc) == CHECK_VIOLATION
        # A resurvey of another parcel cannot join.
        other = await register_case(seeded, next_origin())
        foreign = await new_resurvey(seeded, other["parcel"])
        exc = await expect_db_error(seeded, sql, {"s": foreign, "c": case})
        assert sqlstate(exc) == CHECK_VIOLATION
        # One open survey per case.
        first = await new_resurvey(seeded, parcel)
        await link(seeded, case, first)
        second = await new_resurvey(seeded, parcel)
        exc = await expect_db_error(seeded, sql, {"s": second, "c": case})
        assert sqlstate(exc) == UNIQUE_VIOLATION
        # Links are append-only.
        exc = await expect_db_error(
            seeded,
            "DELETE FROM resurvey_case_surveys WHERE survey_id = CAST(:s AS uuid)",
            {"s": first},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_successor_revision_stays_in_the_case(self, seeded: AsyncConnection) -> None:
        scenario = await submitted_resurvey(seeded)
        successor = await new_resurvey(
            seeded, scenario["parcel"], supersedes=scenario["survey"], version=2
        )
        assert (
            str(
                await scalar(
                    seeded,
                    "SELECT resurvey_case_id FROM resurvey_case_surveys "
                    "WHERE survey_id = CAST(:s AS uuid)",
                    {"s": successor},
                )
            )
            == scenario["case"]
        )

    async def test_transitions_and_close_rules(self, seeded: AsyncConnection) -> None:
        scenario = await submitted_resurvey(seeded)
        case = scenario["case"]
        # SURVEY_ACCEPTED needs an ACCEPTED review of a case survey.
        exc = await expect_db_error(
            seeded,
            "UPDATE resurvey_cases SET status = 'SURVEY_ACCEPTED', version = version + 1, "
            "accepted_survey_review_id = (SELECT id FROM survey_reviews LIMIT 1) "
            "WHERE id = CAST(:c AS uuid)",
            {"c": case},
        )
        assert sqlstate(exc) == PREREQUISITE
        close = (
            "UPDATE resurvey_cases SET status = 'CLOSED', version = version + 1, "
            "closed_by_subject = 'm3-case-officer', close_reason = 'Synthetic close.', "
            "closed_at = now() WHERE id = CAST(:c AS uuid)"
        )
        # An open (submitted) survey blocks closing.
        exc = await expect_db_error(seeded, close, {"c": case})
        assert sqlstate(exc) == PREREQUISITE
        # Reject the survey through the registry review, then close.
        await case_review(seeded, case, scenario["survey"], "REJECTED")
        await seeded.execute(
            text("UPDATE surveys SET status = 'REJECTED' WHERE id = CAST(:s AS uuid)"),
            {"s": scenario["survey"]},
        )
        await seeded.execute(text(close), {"c": case})
        events = await scalar(
            seeded,
            "SELECT array_agg(event_type ORDER BY recorded_at, id) FROM resurvey_case_events "
            "WHERE resurvey_case_id = CAST(:c AS uuid)",
            {"c": case},
        )
        assert events[0] == "CREATED" and "SURVEY_ASSIGNED" in events
        assert "SURVEY_REVIEWED" in events and events[-1] == "CLOSED"
        # A closed case is final; surveys cannot be added; it is never deleted.
        for sql in (
            "UPDATE resurvey_cases SET reason = 'changed' WHERE id = CAST(:c AS uuid)",
            "UPDATE resurvey_cases SET status = 'OPEN', version = version + 1, "
            "closed_at = NULL, closed_by_subject = NULL, close_reason = NULL "
            "WHERE id = CAST(:c AS uuid)",
            "DELETE FROM resurvey_cases WHERE id = CAST(:c AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"c": case})
            assert sqlstate(exc) == PREREQUISITE, sql
        late = await new_resurvey(seeded, scenario["parcel"])
        exc = await expect_db_error(
            seeded,
            "INSERT INTO resurvey_case_surveys (survey_id, resurvey_case_id) "
            "VALUES (CAST(:s AS uuid), CAST(:c AS uuid))",
            {"s": late, "c": case},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_resurvey_never_registers_and_never_moves_the_parcel(
        self, seeded: AsyncConnection
    ) -> None:
        accepted = await accepted_resurvey(seeded)
        parcel = accepted["parcel"]
        # The parcel still has only its registration geometry version, and its live
        # geometry is that version (the accepted resurvey moved nothing).
        assert await version_count(seeded, parcel) == 1
        assert await geometry_sha(seeded, parcel) == str(
            await scalar(
                seeded,
                "SELECT encode(sha256(ST_AsEWKB(geometry, 'NDR')), 'hex') "
                "FROM parcel_geometry_versions WHERE parcel_id = CAST(:p AS uuid)",
                {"p": parcel},
            )
        )
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO registration_decisions
                (application_id, decision, application_version, survey_review_id, survey_id,
                 parcel_id, interest_type, final_validation_report, decided_by_subject,
                 idempotency_key, request_sha256)
            SELECT a.id, 'APPROVED', 5, CAST(:r AS uuid), CAST(:s AS uuid), CAST(:p AS uuid),
                   'FREEHOLD_SOLE', '{}'::jsonb, 'm3-officer', 'approve-' || gen_random_uuid(),
                   repeat('b', 64)
              FROM registration_applications a LIMIT 1
            """,
            {"r": accepted["review"], "s": accepted["survey"], "p": accepted["parcel"]},
        )
        assert sqlstate(exc) == PREREQUISITE
        assert "resurvey case survey" in str(exc)
        assert (
            await scalar(
                seeded,
                "SELECT status FROM parcels WHERE id = CAST(:p AS uuid)",
                {"p": accepted["parcel"]},
            )
            == "REGISTERED"
        )


# ---------------------------------------------------------------------------
# Boundary-correction proposals (C-2): proposed only, never applied
# ---------------------------------------------------------------------------
class TestBoundaryProposal:
    async def test_guard_copies_the_accepted_geometry_and_pins_the_current_version(
        self, seeded: AsyncConnection
    ) -> None:
        scenario = await accepted_resurvey(seeded)
        parcel = scenario["parcel"]
        before = (await geometry_sha(seeded, parcel), await version_count(seeded, parcel))
        proposal = await propose(seeded, scenario)
        row = (
            await seeded.execute(
                text(
                    """
                    SELECT b.status, b.version,
                           b.proposed_geometry_sha256 =
                               encode(sha256(ST_AsEWKB(ST_Multi(r.accepted_geometry), 'NDR')),
                                      'hex') AS proposed_ok,
                           b.current_geometry_version_id = (
                               SELECT v.id FROM parcel_geometry_versions v
                                WHERE v.parcel_id = b.parcel_id
                                ORDER BY v.version_no DESC LIMIT 1) AS version_ok,
                           b.current_geometry_sha256 =
                               encode(sha256(ST_AsEWKB(p.geometry, 'NDR')), 'hex') AS current_ok,
                           b.source_capture_version = r.survey_capture_version AS capture_ok,
                           b.proposed_area_sqm > 0 AS area_ok
                      FROM boundary_correction_proposals b
                      JOIN survey_reviews r ON r.id = b.source_survey_review_id
                      JOIN parcels p ON p.id = b.parcel_id
                     WHERE b.id = CAST(:b AS uuid)
                    """
                ),
                {"b": proposal},
            )
        ).one()
        assert row.status == "REQUESTED" and row.version == 1
        assert row.proposed_ok and row.version_ok and row.current_ok
        assert row.capture_ok and row.area_ok
        # The registered boundary and its version history are untouched.
        assert (await geometry_sha(seeded, parcel), await version_count(seeded, parcel)) == before
        assert await scalar(
            seeded,
            "SELECT array_agg(event_type) FROM boundary_correction_events "
            "WHERE proposal_id = CAST(:b AS uuid)",
            {"b": proposal},
        ) == ["REQUESTED"]
        # One open proposal per parcel.
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO boundary_correction_proposals
                (parcel_id, resurvey_case_id, source_survey_id, source_survey_review_id,
                 source_qa_review_id, validation_report, reason, requested_by_subject,
                 idempotency_key, request_sha256)
            SELECT parcel_id, resurvey_case_id, source_survey_id, source_survey_review_id,
                   source_qa_review_id, '{}'::jsonb, 'again', 'other', 'k2', repeat('e', 64)
              FROM boundary_correction_proposals WHERE id = CAST(:b AS uuid)
            """,
            {"b": proposal},
        )
        assert sqlstate(exc) == UNIQUE_VIOLATION

    async def test_source_must_be_the_accepted_qa_approved_resurvey(
        self, seeded: AsyncConnection
    ) -> None:
        # The case is still OPEN (not SURVEY_ACCEPTED).
        submitted = await submitted_resurvey(seeded)
        qa = await qa_approve(seeded, submitted["survey"])
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO boundary_correction_proposals
                (parcel_id, resurvey_case_id, source_survey_id, source_survey_review_id,
                 source_qa_review_id, validation_report, reason, requested_by_subject,
                 idempotency_key, request_sha256)
            VALUES (CAST(:p AS uuid), CAST(:c AS uuid), CAST(:s AS uuid),
                    (SELECT id FROM survey_reviews LIMIT 1), CAST(:q AS uuid), '{}'::jsonb,
                    'x', 'r', 'k-open', repeat('e', 64))
            """,
            {"p": submitted["parcel"], "c": submitted["case"], "s": submitted["survey"], "q": qa},
        )
        assert sqlstate(exc) == PREREQUISITE
        # A QA review of a different survey is refused.
        scenario = await accepted_resurvey(seeded)
        other_qa = {**scenario, "qa": str(qa)}
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO boundary_correction_proposals
                (parcel_id, resurvey_case_id, source_survey_id, source_survey_review_id,
                 source_qa_review_id, validation_report, reason, requested_by_subject,
                 idempotency_key, request_sha256)
            VALUES (CAST(:p AS uuid), CAST(:c AS uuid), CAST(:s AS uuid), CAST(:r AS uuid),
                    CAST(:q AS uuid), '{}'::jsonb, 'x', 'r', 'k-qa', repeat('e', 64))
            """,
            {
                "p": other_qa["parcel"],
                "c": other_qa["case"],
                "s": other_qa["survey"],
                "r": other_qa["review"],
                "q": other_qa["qa"],
            },
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_no_applied_state_and_immutable_geometry(self, seeded: AsyncConnection) -> None:
        scenario = await accepted_resurvey(seeded)
        proposal = await propose(seeded, scenario)
        for status in ("APPROVED", "APPLIED", "ACCEPTED", "REGISTERED"):
            exc = await expect_db_error(
                seeded,
                f"UPDATE boundary_correction_proposals SET status = '{status}', "  # noqa: S608
                "version = version + 1 WHERE id = CAST(:b AS uuid)",
                {"b": proposal},
            )
            assert sqlstate(exc) in (PREREQUISITE, CHECK_VIOLATION), status
        for sql in (
            "UPDATE boundary_correction_proposals SET proposed_geometry = "
            "ST_Multi(ST_Buffer(proposed_geometry, 0.00001)), version = version + 1 "
            "WHERE id = CAST(:b AS uuid)",
            "UPDATE boundary_correction_proposals SET current_geometry_sha256 = repeat('0', 64), "
            "version = version + 1 WHERE id = CAST(:b AS uuid)",
            "DELETE FROM boundary_correction_proposals WHERE id = CAST(:b AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"b": proposal})
            assert sqlstate(exc) == PREREQUISITE, sql
        # The database has no status value meaning approved or applied.
        definition = str(
            await scalar(
                seeded,
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'boundary_correction_proposals_status'",
            )
        )
        assert "APPLIED" not in definition and "APPROVED" not in definition

    async def test_review_separation_reject_and_events(self, seeded: AsyncConnection) -> None:
        scenario = await accepted_resurvey(seeded)
        proposal = await propose(seeded, scenario)
        for who in (REQUESTER, SURVEYOR):
            exc = await expect_db_error(
                seeded, _transition("UNDER_REVIEW", START_REVIEW, who), {"b": proposal}
            )
            assert sqlstate(exc) == INSUFFICIENT_PRIVILEGE, who
        await seeded.execute(
            text(_transition("UNDER_REVIEW", START_REVIEW, REVIEWER)), {"b": proposal}
        )
        await seeded.execute(
            text(
                "INSERT INTO boundary_correction_events (proposal_id, event_type, actor_subject, "
                "note) VALUES (CAST(:b AS uuid), 'REVIEW_NOTE', :who, 'Synthetic review note.')"
            ),
            {"b": proposal, "who": REVIEWER},
        )
        exc = await expect_db_error(
            seeded,
            _transition("REJECTED", "decided_by_subject", REQUESTER, ", decision_reason = 'no'"),
            {"b": proposal},
        )
        assert sqlstate(exc) == INSUFFICIENT_PRIVILEGE
        await seeded.execute(
            text(
                _transition(
                    "REJECTED", "decided_by_subject", REVIEWER, ", decision_reason = 'Synthetic.'"
                )
            ),
            {"b": proposal},
        )
        events = await scalar(
            seeded,
            "SELECT array_agg(event_type ORDER BY recorded_at, id) FROM boundary_correction_events "
            "WHERE proposal_id = CAST(:b AS uuid)",
            {"b": proposal},
        )
        assert events == ["REQUESTED", "REVIEW_STARTED", "REVIEW_NOTE", "REJECTED"]
        # Final: no further change, no notes, events append-only.
        for sql in (
            _transition("WITHDRAWN", "withdrawn_by_subject", REQUESTER, ", withdraw_reason = 'x'"),
            "INSERT INTO boundary_correction_events (proposal_id, event_type, actor_subject, "
            "note) VALUES (CAST(:b AS uuid), 'REVIEW_NOTE', 'm3-x', 'late')",
            "UPDATE boundary_correction_events SET note = 'x' WHERE proposal_id = CAST(:b AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"b": proposal})
            assert sqlstate(exc) == PREREQUISITE, sql

    async def test_open_proposal_blocks_close_until_withdrawn(
        self, seeded: AsyncConnection
    ) -> None:
        scenario = await accepted_resurvey(seeded)
        proposal = await propose(seeded, scenario)
        close = (
            "UPDATE resurvey_cases SET status = 'CLOSED', version = version + 1, "
            "closed_by_subject = 'm3-case-officer', close_reason = 'Synthetic close.', "
            "closed_at = now() WHERE id = CAST(:c AS uuid)"
        )
        exc = await expect_db_error(seeded, close, {"c": scenario["case"]})
        assert sqlstate(exc) == PREREQUISITE
        await seeded.execute(
            text(
                _transition(
                    "WITHDRAWN",
                    "withdrawn_by_subject",
                    REQUESTER,
                    ", withdraw_reason = 'Synthetic.'",
                )
            ),
            {"b": proposal},
        )
        await seeded.execute(text(close), {"c": scenario["case"]})
        counts = await check_counts(seeded)
        # Only the service-layer audit check fires (rows written directly in SQL here).
        assert {k: v for k, v in counts.items() if v} == {"m3_record_without_audit": 2}


# ---------------------------------------------------------------------------
# Geometry-version hardening (AC2-41) and parcel status history (C-5)
# ---------------------------------------------------------------------------
class TestParcelProtection:
    async def test_registered_geometry_and_versions_cannot_be_written_directly(
        self, seeded: AsyncConnection
    ) -> None:
        registered = await register_case(seeded, next_origin())
        parcel = registered["parcel"]
        before = (await geometry_sha(seeded, parcel), await version_count(seeded, parcel))
        exc = await expect_db_error(
            seeded,
            "UPDATE parcels SET geometry = ST_Multi(ST_Buffer(geometry, 0.00001)) "
            "WHERE id = CAST(:p AS uuid)",
            {"p": parcel},
        )
        assert sqlstate(exc) == PREREQUISITE
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO parcel_geometry_versions
                (parcel_id, version_no, geometry, area_sqm, perimeter_m, measurement_srid)
            SELECT p.id, 99, p.geometry, 1, 1, p.measurement_srid
              FROM parcels p WHERE p.id = CAST(:p AS uuid)
            """,
            {"p": parcel},
        )
        assert sqlstate(exc) == INSUFFICIENT_PRIVILEGE
        assert (await geometry_sha(seeded, parcel), await version_count(seeded, parcel)) == before

    async def test_status_history_written_by_the_database_and_append_only(
        self, seeded: AsyncConnection
    ) -> None:
        registered = await register_case(seeded, next_origin())
        rows = (
            await seeded.execute(
                text(
                    "SELECT from_status, to_status, origin, effective_at IS NOT NULL "
                    "FROM parcel_status_history WHERE parcel_id = CAST(:p AS uuid)"
                ),
                {"p": registered["parcel"]},
            )
        ).all()
        assert [tuple(r) for r in rows] == [(None, "REGISTERED", "PARCEL_TRIGGER", True)]
        await seeded.execute(
            text("UPDATE parcels SET status = 'RETIRED' WHERE parcel_ref = 'SL-WAU-900005'")
        )
        latest = (
            await seeded.execute(
                text(
                    "SELECT h.from_status, h.to_status FROM parcel_status_history h "
                    "JOIN parcels p ON p.id = h.parcel_id WHERE p.parcel_ref = 'SL-WAU-900005' "
                    "ORDER BY h.recorded_at DESC, h.id DESC LIMIT 1"
                )
            )
        ).one()
        assert tuple(latest) == ("PROVISIONAL", "RETIRED")
        for sql in (
            "UPDATE parcel_status_history SET to_status = 'RETIRED' "
            "WHERE parcel_id = CAST(:p AS uuid)",
            "DELETE FROM parcel_status_history WHERE parcel_id = CAST(:p AS uuid)",
        ):
            exc = await expect_db_error(seeded, sql, {"p": registered["parcel"]})
            assert sqlstate(exc) == PREREQUISITE, sql


# ---------------------------------------------------------------------------
# Field evidence
# ---------------------------------------------------------------------------
EVIDENCE = """
    INSERT INTO field_evidence_records
        (survey_id, survey_capture_version, resurvey_case_id, kind, description,
         party_role, acknowledgement, object_key, storage_bucket, content_type, size_bytes,
         sha256, storage_etag, recorded_by_subject, idempotency_key, request_sha256)
    VALUES (CAST(:s AS uuid), :cv, CAST(:c AS uuid), :kind, 'Synthetic marker found.',
            :role, :ack, :key, :bucket, :ctype, :size, :sha, :etag, 'm6-surveyor',
            'evidence-' || gen_random_uuid(), repeat('9', 64))
    RETURNING id
"""


def evidence_params(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "s": None,
        "cv": None,
        "c": None,
        "kind": "BOUNDARY_MARKER",
        "role": None,
        "ack": None,
        "key": None,
        "bucket": None,
        "ctype": None,
        "size": None,
        "sha": None,
        "etag": None,
    }
    return {**base, **overrides}


def file_params(**overrides: Any) -> dict[str, Any]:
    return {
        "key": f"field_evidence/{uuid4()}.pdf",
        "bucket": "SURVEY_PHOTOS",
        "ctype": "application/pdf",
        "size": 1234,
        "sha": "a" * 64,
        "etag": "etag-1",
        **overrides,
    }


class TestFieldEvidence:
    async def test_survey_evidence_is_frozen_once_submitted(self, seeded: AsyncConnection) -> None:
        registered = await register_case(seeded, next_origin())
        case = await open_case(seeded, registered["parcel"])
        survey = await new_resurvey(seeded, registered["parcel"])
        await link(seeded, case, survey)
        cv = int(
            await scalar(
                seeded,
                "SELECT capture_version FROM surveys WHERE id = CAST(:s AS uuid)",
                {"s": survey},
            )
        )
        evidence = await scalar(seeded, EVIDENCE, evidence_params(s=survey, cv=cv, **file_params()))
        # A stale capture version is refused.
        exc = await expect_db_error(seeded, EVIDENCE, evidence_params(s=survey, cv=cv + 5))
        assert sqlstate(exc) == PREREQUISITE
        # Editing is refused; superseding works.
        exc = await expect_db_error(
            seeded,
            "UPDATE field_evidence_records SET description = 'edited' WHERE id = CAST(:e AS uuid)",
            {"e": str(evidence)},
        )
        assert sqlstate(exc) == PREREQUISITE
        await seeded.execute(
            text(
                "UPDATE field_evidence_records SET status = 'SUPERSEDED', "
                "superseded_by_subject = 'm6-surveyor', supersede_reason = 'Wrong marker.', "
                "superseded_at = now() WHERE id = CAST(:e AS uuid)"
            ),
            {"e": str(evidence)},
        )
        exc = await expect_db_error(
            seeded,
            "UPDATE field_evidence_records SET status = 'ACTIVE', superseded_by_subject = NULL, "
            "supersede_reason = NULL, superseded_at = NULL WHERE id = CAST(:e AS uuid)",
            {"e": str(evidence)},
        )
        assert sqlstate(exc) == PREREQUISITE
        await capture(seeded, survey, next_origin())
        await submit(seeded, survey)
        cv = int(
            await scalar(
                seeded,
                "SELECT capture_version FROM surveys WHERE id = CAST(:s AS uuid)",
                {"s": survey},
            )
        )
        exc = await expect_db_error(seeded, EVIDENCE, evidence_params(s=survey, cv=cv))
        assert sqlstate(exc) == PREREQUISITE
        exc = await expect_db_error(
            seeded,
            "DELETE FROM field_evidence_records WHERE id = CAST(:e AS uuid)",
            {"e": str(evidence)},
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_parent_and_file_shape(self, seeded: AsyncConnection) -> None:
        registered = await register_case(seeded, next_origin())
        case = await open_case(seeded, registered["parcel"])
        survey = await new_resurvey(seeded, registered["parcel"])
        await link(seeded, case, survey)
        cv = int(
            await scalar(
                seeded,
                "SELECT capture_version FROM surveys WHERE id = CAST(:s AS uuid)",
                {"s": survey},
            )
        )
        bad = [
            # Two parents.
            evidence_params(s=survey, cv=cv, c=case),
            # No parent.
            evidence_params(),
            # Another bucket.
            evidence_params(c=case, **file_params(bucket="DOCUMENTS")),
            # A content type outside the allow-list.
            evidence_params(c=case, **file_params(ctype="text/html")),
            # A partial file reference.
            evidence_params(c=case, key="field_evidence/x.pdf"),
            # An unknown kind.
            evidence_params(c=case, kind="SELFIE"),
        ]
        for params in bad:
            exc = await expect_db_error(seeded, EVIDENCE, params)
            assert sqlstate(exc) == CHECK_VIOLATION, params
        ok = await scalar(
            seeded,
            EVIDENCE,
            evidence_params(
                c=case,
                kind="NEIGHBOUR_ACKNOWLEDGEMENT",
                role="neighbour, north",
                ack="ACKNOWLEDGED",
            ),
        )
        assert ok is not None

    async def test_closed_case_evidence_is_refused(self, seeded: AsyncConnection) -> None:
        registered = await register_case(seeded, next_origin())
        case = await open_case(seeded, registered["parcel"])
        await seeded.execute(
            text(
                "UPDATE resurvey_cases SET status = 'CLOSED', version = version + 1, "
                "closed_by_subject = 'o', close_reason = 'Synthetic.', closed_at = now() "
                "WHERE id = CAST(:c AS uuid)"
            ),
            {"c": case},
        )
        exc = await expect_db_error(seeded, EVIDENCE, evidence_params(c=case))
        assert sqlstate(exc) == PREREQUISITE


# ---------------------------------------------------------------------------
# Upgrade 0015 -> 0016 and downgrade refusal
# ---------------------------------------------------------------------------
#: Tables whose existing rows migration 0016 must never change.
UNCHANGED_TABLES = (
    "parcels",
    "parcel_geometry_versions",
    "surveys",
    "survey_reviews",
    "survey_qa_reviews",
    "survey_legacy_qa_classifications",
    "registration_decisions",
    "registration_applications",
    "ownership_interests",
    "land_rights",
    "registration_anchors",
)
ROW_TEXT = {"survey_reviews": "(to_jsonb(x) - 'resurvey_case_id')::text"}


class TestUpgrade:
    def test_0016_refuses_downgrade(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0
        refused = alembic(url, "downgrade", "0015_pr2m3_survey_qa")
        assert refused.returncode != 0
        assert "PR2-M3 intentionally refuses downgrade" in (refused.stderr + refused.stdout)

    def test_seeded_0015_upgrade_changes_no_row_and_backfills_status(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0015_pr2m3_survey_qa").returncode == 0

        async def populate() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
                    await register_case(c, next_origin())
            finally:
                await engine.dispose()

        async def fingerprints() -> dict[str, tuple[int, str]]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    out: dict[str, tuple[int, str]] = {}
                    for t in UNCHANGED_TABLES:
                        # Table names come from the fixed tuple above, never from input.
                        row_text = ROW_TEXT.get(t, "x::text")
                        row = (
                            await c.execute(
                                text(
                                    f"SELECT count(*), md5(COALESCE(string_agg(h, '' ORDER BY h), "  # noqa: S608
                                    f"'')) FROM (SELECT md5({row_text}) AS h FROM {t} x) q"
                                )
                            )
                        ).one()
                        out[t] = (int(row[0]), str(row[1]))
                    return out
            finally:
                await engine.dispose()

        async def history() -> tuple[int, int, int]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    parcels = int(await scalar(c, "SELECT count(*) FROM parcels"))
                    rows = int(
                        await scalar(
                            c,
                            "SELECT count(*) FROM parcel_status_history h JOIN parcels p "
                            "ON p.id = h.parcel_id WHERE h.origin = 'BACKFILL_0016' "
                            "AND h.from_status IS NULL AND h.to_status = p.status",
                        )
                    )
                    others = int(
                        await scalar(
                            c,
                            "SELECT count(*) FROM parcel_status_history "
                            "WHERE origin <> 'BACKFILL_0016'",
                        )
                    )
                    return parcels, rows, others
            finally:
                await engine.dispose()

        asyncio.run(populate())
        before = asyncio.run(fingerprints())
        assert before["parcels"][0] > 0 and before["survey_reviews"][0] > 0
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]
        assert asyncio.run(fingerprints()) == before
        parcels, backfilled, others = asyncio.run(history())
        assert parcels == backfilled and others == 0


# ---------------------------------------------------------------------------
# Invariants on a seeded database
# ---------------------------------------------------------------------------
class TestInvariants:
    async def test_seeded_and_scenario_data_hold_every_m3_invariant(
        self, seeded: AsyncConnection
    ) -> None:
        assert all(v == 0 for v in (await check_counts(seeded)).values())
        scenario = await accepted_resurvey(seeded)
        await propose(seeded, scenario)
        counts = await check_counts(seeded)
        # The case and proposal were written straight to SQL (no service, so no audit
        # event): the audit check must flag exactly those two rows and nothing else.
        # Audited creation through the API is proven by the integration tests.
        assert {k: v for k, v in counts.items() if v} == {"m3_record_without_audit": 2}
