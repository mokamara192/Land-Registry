"""PR1-M6 synthetic seed cases (spec §39) against a real PostGIS database.

The seed must reach every officer-review state through the guarded transitions,
so these tests force the deferred workflow-history and share-total checks to run
before asserting on the result. All data synthetic.
"""

from __future__ import annotations

from app.db.seed import seed
from app.gis.crs import MeasurementCrs
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

EXPECTED = {
    "APP-2026-996001": ("UNDER_REVIEW", ["SUBMITTED_FOR_REVIEW"]),
    "APP-2026-996002": ("SURVEY_ACCEPTED", ["ACCEPTED"]),
    "APP-2026-996003": ("UNDER_REVIEW", ["REJECTED"]),
    "APP-2026-996004": ("SURVEY_CORRECTION_REQUESTED", ["CORRECTION_REQUESTED", "ASSIGNED"]),
    "APP-2026-996005": ("REGISTERED", ["ACCEPTED"]),
    "APP-2026-996006": ("SURVEY_ACCEPTED", ["ACCEPTED"]),
}


async def _seed_checked(conn: AsyncConnection, crs: MeasurementCrs) -> dict[str, int]:
    counts = await seed(conn, crs)
    # Fire the deferred history and ownership-share constraints now, not at a
    # commit that the rolled-back test connection never reaches.
    await conn.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    return counts


async def test_seed_reaches_every_review_state(conn: AsyncConnection, crs: MeasurementCrs) -> None:
    counts = await _seed_checked(conn, crs)
    assert counts["m6_applications"] == 6
    assert counts["m6_surveys"] == 7
    rows = (
        await conn.execute(
            text(
                """
                SELECT a.reference_no, a.status,
                       array_agg(s.status ORDER BY s.version) AS surveys
                  FROM registration_applications a
                  JOIN surveys s ON s.registration_application_id = a.id
                 WHERE a.reference_no LIKE 'APP-2026-9960%'
                 GROUP BY a.reference_no, a.status
                """
            )
        )
    ).all()
    assert {r.reference_no: (r.status, list(r.surveys)) for r in rows} == EXPECTED


async def test_every_seeded_transition_has_history(
    conn: AsyncConnection, crs: MeasurementCrs
) -> None:
    await _seed_checked(conn, crs)
    missing = (
        await conn.execute(
            text(
                """
                SELECT a.reference_no FROM registration_applications a
                 WHERE a.reference_no LIKE 'APP-2026-9960%'
                   AND NOT EXISTS (
                       SELECT 1 FROM application_events e
                        WHERE e.application_id = a.id AND e.to_status = a.status)
                """
            )
        )
    ).all()
    assert missing == []


async def test_registered_case_is_atomic_and_not_anchored(
    conn: AsyncConnection, crs: MeasurementCrs
) -> None:
    await _seed_checked(conn, crs)
    row = (
        await conn.execute(
            text(
                """
                SELECT p.parcel_ref, p.status, p.ledger_status, p.registered_at IS NOT NULL AS reg,
                       ST_Equals(ST_Multi(r.accepted_geometry), p.geometry) AS same_geometry,
                       d.decision, d.parcel_id = p.id AS decision_links,
                       oi.share_numerator, oi.share_denominator, oi.source_event,
                       oi.registration_decision_id = d.id AS interest_links,
                       oi.person_id = a.applicant_person_id AS owner_is_applicant,
                       a.registered_parcel_id = p.id AS app_links,
                       (SELECT count(*) FROM ownership_history h
                         WHERE h.parcel_id = p.id) AS history_rows
                  FROM registration_applications a
                  JOIN parcels p ON p.registration_application_id = a.id
                  JOIN survey_reviews r ON r.survey_id = p.source_survey_id
                  JOIN registration_decisions d ON d.application_id = a.id
                  JOIN ownership_interests oi ON oi.parcel_id = p.id
                 WHERE a.reference_no = 'APP-2026-996005'
                """
            )
        )
    ).one()
    assert row.parcel_ref == "SL-WAU-996005"
    assert row.status == "REGISTERED"
    assert row.ledger_status == "NOT_ANCHORED"
    assert row.reg and row.same_geometry and row.decision_links
    assert row.decision == "APPROVED"
    assert (row.share_numerator, row.share_denominator) == (1, 1)
    assert row.source_event == "INITIAL_REGISTRATION"
    assert row.interest_links and row.owner_is_applicant and row.app_links
    assert row.history_rows >= 1


async def test_case_f_overlaps_the_registered_parcel(
    conn: AsyncConnection, crs: MeasurementCrs
) -> None:
    await _seed_checked(conn, crs)
    overlaps = (
        await conn.execute(
            text(
                """
                SELECT ST_Relate(p.geometry, r.accepted_geometry, 'T********')
                  FROM survey_reviews r
                  JOIN registration_applications a ON a.id = r.application_id
                  CROSS JOIN parcels p
                 WHERE a.reference_no = 'APP-2026-996006' AND p.parcel_ref = 'SL-WAU-996005'
                """
            )
        )
    ).scalar_one()
    assert overlaps is True


async def test_seed_reports_do_not_claim_validation(
    conn: AsyncConnection, crs: MeasurementCrs
) -> None:
    await _seed_checked(conn, crs)
    statuses = (
        (
            await conn.execute(
                text(
                    """
                SELECT DISTINCT r.validation_report ->> 'spatialStatus'
                  FROM survey_reviews r
                  JOIN registration_applications a ON a.id = r.application_id
                 WHERE a.reference_no LIKE 'APP-2026-9960%'
                """
                )
            )
        )
        .scalars()
        .all()
    )
    assert statuses == ["NOT_EVALUATED"]


async def test_seed_is_idempotent(conn: AsyncConnection, crs: MeasurementCrs) -> None:
    await _seed_checked(conn, crs)
    again = await _seed_checked(conn, crs)
    assert "m6_applications" not in again
    total = (
        await conn.execute(
            text(
                "SELECT count(*) FROM registration_applications "
                "WHERE reference_no LIKE 'APP-2026-9960%'"
            )
        )
    ).scalar_one()
    assert total == 6
