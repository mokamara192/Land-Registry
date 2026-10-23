"""The database protects its own integrity (PR1-M3 §15, §17).

Every test issues SQL directly, bypassing the API, to prove the rule lives in
the database and not only in Python.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from app.db.errors import translate_db_error
from app.db.seed import assert_prototype_database
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db.conftest import constraint, expect_db_error, sqlstate
from tests.db.gis_helpers import WAU_ORIGIN, insert_parcel, polygon, square, utm_square

EASTING, NORTHING = 698_000.0, 935_000.0


async def _parcel_id(conn: AsyncConnection, ref: str) -> str:
    return str(
        (
            await conn.execute(text("SELECT id FROM parcels WHERE parcel_ref = :r"), {"r": ref})
        ).scalar_one()
    )


def _ins(
    geometry: dict | str, *, ref: str = "SL-WAU-000901", msrid: int = 32628, district: str = "WAU"
) -> tuple:
    g = geometry if isinstance(geometry, str) else json.dumps(geometry)
    return (
        """
        INSERT INTO parcels (parcel_ref, district_id, geometry, measurement_srid,
                             data_origin, created_by_subject)
        SELECT :ref, d.id, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326)),
               :msrid, 'SYNTHETIC_TEST', 'test'
          FROM districts d WHERE d.code = :district
        """,
        {"ref": ref, "g": g, "msrid": msrid, "district": district},
    )


class TestParcelGeometryConstraints:
    async def test_area_and_perimeter_are_computed_by_the_database(
        self, seeded: AsyncConnection
    ) -> None:
        """A client value is overwritten: the trigger is the only source of measurement."""
        geometry = await utm_square(seeded, EASTING, NORTHING, 100)
        await seeded.execute(
            text(
                """
                INSERT INTO parcels (parcel_ref, district_id, geometry, area_sqm, perimeter_m,
                                     measurement_srid, measured_at, data_origin, created_by_subject)
                SELECT 'SL-WAU-000900', id, ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326)),
                       1, 1, 32628, '2000-01-01', 'SYNTHETIC_TEST', 'test'
                  FROM districts WHERE code = 'WAU'
                """
            ),
            {"g": json.dumps(geometry)},
        )
        row = (
            await seeded.execute(
                text(
                    "SELECT area_sqm, perimeter_m, ST_SRID(geometry) AS srid, "
                    "measured_at > now() - interval '1 minute' AS fresh "
                    "FROM parcels WHERE parcel_ref = 'SL-WAU-000900'"
                )
            )
        ).one()
        assert (row.area_sqm, row.perimeter_m, row.srid, row.fresh) == (
            Decimal("10000.00"),
            Decimal("400.00"),
            4326,
            True,
        )

    async def test_wrong_geometry_type_is_rejected(self, seeded: AsyncConnection) -> None:
        line = {"type": "LineString", "coordinates": [[-13.2, 8.4], [-13.19, 8.41]]}
        exc = await expect_db_error(seeded, *_ins(line))
        assert sqlstate(exc) == "22023"  # geometry type does not match column type

    async def test_wrong_srid_is_rejected(self, seeded: AsyncConnection) -> None:
        sql, params = _ins(polygon(square(-13.2, 8.4)))
        sql = sql.replace(
            "ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326))",
            "ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 3857))",
        )
        exc = await expect_db_error(seeded, sql, params)
        assert sqlstate(exc) == "22023"  # SRID does not match column SRID

    async def test_invalid_geometry_is_rejected(self, seeded: AsyncConnection) -> None:
        bowtie = polygon(
            [[-13.2, 8.4], [-13.199, 8.401], [-13.199, 8.4], [-13.2, 8.401], [-13.2, 8.4]]
        )
        exc = await expect_db_error(seeded, *_ins(bowtie))
        assert (sqlstate(exc), constraint(exc)) == ("23514", "parcels_geometry_valid")

    async def test_out_of_zone_parcel_is_refused_by_the_database(
        self, seeded: AsyncConnection
    ) -> None:
        exc = await expect_db_error(seeded, *_ins(polygon(square(-11.0, 8.4))))
        assert (sqlstate(exc), constraint(exc)) == ("23514", "parcels_within_measurement_zone")
        translated = translate_db_error(exc)
        assert translated is not None and translated.code == "geometry_outside_measurement_zone"

    async def test_non_utm_measurement_srid_is_refused(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(seeded, *_ins(polygon(square(-13.2, 8.4)), msrid=4326))
        assert sqlstate(exc) == "23514"

    async def test_interior_overlap_with_an_active_parcel_is_refused(
        self, seeded: AsyncConnection
    ) -> None:
        x, y = WAU_ORIGIN
        exc = await expect_db_error(seeded, *_ins(polygon(square(x + 0.00015, y))))
        assert (sqlstate(exc), constraint(exc)) == ("23P01", "parcels_no_interior_overlap")

    async def test_touching_parcels_are_allowed(self, seeded: AsyncConnection) -> None:
        x, y = WAU_ORIGIN
        await insert_parcel(seeded, "SL-WAU-000902", polygon(square(x - 0.0003, y)))

    async def test_overlap_with_a_retired_parcel_is_allowed(self, seeded: AsyncConnection) -> None:
        await seeded.execute(
            text("UPDATE parcels SET status = 'RETIRED' WHERE parcel_ref = 'SL-WAU-900005'")
        )
        await insert_parcel(seeded, "SL-WAU-000903", polygon(square(-13.2300, 8.4700)))


class TestParcelIdentityAndHistory:
    async def test_duplicate_parcel_ref_is_rejected(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded, *_ins(polygon(square(-13.2100, 8.4100)), ref="SL-WAU-900001")
        )
        assert (sqlstate(exc), constraint(exc)) == ("23505", "parcels_parcel_ref_key")

    async def test_parcel_ref_format_is_enforced(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded, *_ins(polygon(square(-13.2100, 8.4100)), ref="parcel-1")
        )
        assert (sqlstate(exc), constraint(exc)) == ("23514", "parcels_parcel_ref_format")

    async def test_unknown_district_fk_is_rejected(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO parcels (parcel_ref, district_id, geometry, measurement_srid, data_origin, created_by_subject)
            VALUES ('SL-WAU-000904', gen_random_uuid(),
                    ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326)), 32628, 'SYNTHETIC_TEST', 'test')
            """,
            {"g": json.dumps(polygon(square(-13.2100, 8.4100)))},
        )
        assert sqlstate(exc) == "23503"

    async def test_community_must_belong_to_the_parcels_district(
        self, seeded: AsyncConnection
    ) -> None:
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO parcels (parcel_ref, district_id, community_id, geometry, measurement_srid,
                                 data_origin, created_by_subject)
            SELECT 'SL-WAU-000905', d.id, c.id,
                   ST_Multi(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326)),
                   32628, 'SYNTHETIC_TEST', 't'
              FROM districts d, communities c WHERE d.code = 'WAU' AND c.code = 'SYN-WAR-01'
            """,
            {"g": json.dumps(polygon(square(-13.2100, 8.4100)))},
        )
        assert (sqlstate(exc), constraint(exc)) == ("23503", "parcels_community_same_district")

    async def test_land_use_domain_is_enforced(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded, "UPDATE parcels SET land_use = 'CASTLE' WHERE parcel_ref = 'SL-WAU-900001'"
        )
        assert (sqlstate(exc), constraint(exc)) == ("23514", "parcels_land_use")

    async def test_parcel_ref_is_immutable(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded,
            "UPDATE parcels SET parcel_ref = 'SL-WAU-000999' WHERE parcel_ref = 'SL-WAU-900001'",
        )
        assert sqlstate(exc) == "55000"

    async def test_parcels_are_never_deleted(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded, "DELETE FROM parcels WHERE parcel_ref = 'SL-WAU-900001'"
        )
        assert sqlstate(exc) == "55000"

    async def test_registered_geometry_cannot_be_overwritten(self, seeded: AsyncConnection) -> None:
        await seeded.execute(
            text("UPDATE parcels SET status = 'REGISTERED' WHERE parcel_ref = 'SL-WAU-900005'")
        )
        exc = await expect_db_error(
            seeded,
            "UPDATE parcels SET geometry = ST_Translate(geometry, 0.00001, 0) WHERE parcel_ref = 'SL-WAU-900005'",
        )
        assert sqlstate(exc) == "55000"

    async def test_registered_cannot_return_to_provisional(self, seeded: AsyncConnection) -> None:
        await seeded.execute(
            text("UPDATE parcels SET status = 'REGISTERED' WHERE parcel_ref = 'SL-WAU-900005'")
        )
        exc = await expect_db_error(
            seeded, "UPDATE parcels SET status = 'PROVISIONAL' WHERE parcel_ref = 'SL-WAU-900005'"
        )
        assert sqlstate(exc) == "55000"

    async def test_every_geometry_version_is_kept(self, seeded: AsyncConnection) -> None:
        pid = await _parcel_id(seeded, "SL-WAU-900005")
        await seeded.execute(
            text(
                "UPDATE parcels SET geometry = ST_Translate(geometry, 0.00001, 0) WHERE id = CAST(:p AS uuid)"
            ),
            {"p": pid},
        )
        versions = (
            await seeded.execute(
                text(
                    "SELECT version_no, area_sqm FROM parcel_geometry_versions WHERE parcel_id = CAST(:p AS uuid) "
                    "ORDER BY version_no"
                ),
                {"p": pid},
            )
        ).all()
        assert [v.version_no for v in versions] == [1, 2]

    async def test_geometry_history_is_append_only(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(seeded, "DELETE FROM parcel_geometry_versions")
        assert sqlstate(exc) == "55000"
        exc = await expect_db_error(
            seeded, "UPDATE parcel_geometry_versions SET version_no = version_no + 10"
        )
        assert sqlstate(exc) == "55000"


class TestSurveys:
    async def _survey(self, conn: AsyncConnection) -> str:
        pid = await _parcel_id(conn, "SL-WAU-900005")
        return str(
            (
                await conn.execute(
                    text(
                        """
                        INSERT INTO surveys (parcel_id, survey_purpose, assigned_surveyor_subject,
                                             assigned_by_subject, capture_method)
                        VALUES (CAST(:p AS uuid), 'RESURVEY', 'surveyor-sub', 'officer-sub', 'GNSS_HANDHELD')
                        RETURNING id
                        """
                    ),
                    {"p": pid},
                )
            ).scalar_one()
        )

    async def _point(
        self, conn: AsyncConnection, survey: str, seq: int, lat: float, lon: float
    ) -> None:
        await conn.execute(
            text(
                """
                INSERT INTO survey_points (survey_id, sequence, latitude, longitude, captured_at)
                VALUES (CAST(:s AS uuid), :q, :lat, :lon, now())
                """
            ),
            {"s": survey, "q": seq, "lat": lat, "lon": lon},
        )

    async def test_survey_requires_a_subject(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded,
            """
            INSERT INTO surveys (survey_purpose, assigned_surveyor_subject, assigned_by_subject, capture_method)
            VALUES ('RESURVEY', 's', 'o', 'GNSS_HANDHELD')
            """,
        )
        assert (sqlstate(exc), constraint(exc)) == ("23514", "surveys_has_subject")

    async def test_altitude_and_accuracy_are_optional_and_point_is_derived(
        self, seeded: AsyncConnection
    ) -> None:
        survey = await self._survey(seeded)
        await self._point(seeded, survey, 1, 8.47, -13.23)
        row = (
            await seeded.execute(
                text(
                    "SELECT ST_X(point) AS x, ST_Y(point) AS y, ST_SRID(point) AS srid, altitude_m "
                    "FROM survey_points WHERE survey_id = CAST(:s AS uuid)"
                ),
                {"s": survey},
            )
        ).one()
        assert (row.x, row.y, row.srid, row.altitude_m) == (-13.23, 8.47, 4326, None)

    async def test_point_sequence_is_unique_per_survey(self, seeded: AsyncConnection) -> None:
        survey = await self._survey(seeded)
        await self._point(seeded, survey, 1, 8.47, -13.23)
        exc = await expect_db_error(
            seeded,
            "INSERT INTO survey_points (survey_id, sequence, latitude, longitude, captured_at) "
            "VALUES (CAST(:s AS uuid), 1, 8.471, -13.231, now())",
            {"s": survey},
        )
        assert (sqlstate(exc), constraint(exc)) == ("23505", "survey_points_survey_sequence_key")

    async def test_latitude_range_is_enforced(self, seeded: AsyncConnection) -> None:
        survey = await self._survey(seeded)
        exc = await expect_db_error(
            seeded,
            "INSERT INTO survey_points (survey_id, sequence, latitude, longitude, captured_at) "
            "VALUES (CAST(:s AS uuid), 1, 91, -13.2, now())",
            {"s": survey},
        )
        assert sqlstate(exc) == "23514"

    async def test_points_are_immutable_and_never_deleted(self, seeded: AsyncConnection) -> None:
        survey = await self._survey(seeded)
        await self._point(seeded, survey, 1, 8.47, -13.23)
        exc = await expect_db_error(seeded, "UPDATE survey_points SET latitude = 8.5")
        assert sqlstate(exc) == "55000"
        exc = await expect_db_error(seeded, "DELETE FROM survey_points")
        assert sqlstate(exc) == "55000"

    async def test_points_are_frozen_once_the_survey_is_submitted(
        self, seeded: AsyncConnection
    ) -> None:
        survey = await self._survey(seeded)
        await seeded.execute(
            text(
                "UPDATE surveys SET status = 'SUBMITTED', started_at = now(), completed_at = now(), "
                "submitted_at = now() WHERE id = CAST(:s AS uuid)"
            ),
            {"s": survey},
        )
        exc = await expect_db_error(
            seeded,
            "INSERT INTO survey_points (survey_id, sequence, latitude, longitude, captured_at) "
            "VALUES (CAST(:s AS uuid), 1, 8.47, -13.23, now())",
            {"s": survey},
        )
        assert sqlstate(exc) == "55000"

    async def test_submitted_for_review_requires_timestamps(self, seeded: AsyncConnection) -> None:
        survey = await self._survey(seeded)
        exc = await expect_db_error(
            seeded,
            "UPDATE surveys SET status = 'SUBMITTED_FOR_REVIEW' WHERE id = CAST(:s AS uuid)",
            {"s": survey},
        )
        assert sqlstate(exc) == "23514"

    async def test_draft_polygon_follows_point_sequence(self, seeded: AsyncConnection) -> None:
        survey = await self._survey(seeded)
        ring = square(-13.2100, 8.4100)[:-1]
        # Inserted out of order: the draft must follow `sequence`, not insertion order.
        for seq in (3, 1, 4, 2):
            lon, lat = ring[seq - 1]
            await self._point(seeded, survey, seq, lat, lon)
        equal = (
            await seeded.execute(
                text(
                    "SELECT ST_Equals(sl_survey_draft_polygon(CAST(:s AS uuid)), "
                    "ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326))"
                ),
                {"s": survey, "g": json.dumps(polygon(square(-13.2100, 8.4100)))},
            )
        ).scalar_one()
        assert equal is True

    async def test_survey_does_not_change_the_parcel(self, seeded: AsyncConnection) -> None:
        """Points and drafts never touch the register's geometry."""
        before = (
            await seeded.execute(
                text("SELECT ST_AsEWKB(geometry) FROM parcels WHERE parcel_ref = 'SL-WAU-900005'")
            )
        ).scalar_one()
        survey = await self._survey(seeded)
        for seq, (lon, lat) in enumerate(square(-13.2300, 8.4700, 0.0004)[:-1], start=1):
            await self._point(seeded, survey, seq, lat, lon)
        await seeded.execute(
            text(
                "UPDATE surveys SET draft_geometry = sl_survey_draft_polygon(id) WHERE id = CAST(:s AS uuid)"
            ),
            {"s": survey},
        )
        after = (
            await seeded.execute(
                text("SELECT ST_AsEWKB(geometry) FROM parcels WHERE parcel_ref = 'SL-WAU-900005'")
            )
        ).scalar_one()
        assert bytes(before) == bytes(after)


class TestOwnership:
    async def _interest(
        self,
        conn: AsyncConnection,
        ref: str,
        *,
        kind: str = "FREEHOLD_SOLE",
        num: int = 1,
        den: int = 1,
        person: bool = True,
        institution: bool = False,
    ) -> str:
        sql = """
            INSERT INTO ownership_interests (parcel_id, person_id, institution_id, interest_type,
                                             share_numerator, share_denominator, start_date,
                                             source_event, created_by_subject)
            SELECT p.id,
                   CASE WHEN :person THEN (SELECT id FROM persons ORDER BY display_name LIMIT 1) END,
                   CASE WHEN :inst THEN (SELECT id FROM institutions LIMIT 1) END,
                   :kind, :num, :den, DATE '2026-06-01', 'CORRECTION', 'test'
              FROM parcels p WHERE p.parcel_ref = :ref
            RETURNING id
        """
        return str(
            (
                await conn.execute(
                    text(sql),
                    {
                        "ref": ref,
                        "kind": kind,
                        "num": num,
                        "den": den,
                        "person": person,
                        "inst": institution,
                    },
                )
            ).scalar_one()
        )

    async def test_seeded_history_shows_closed_and_current_interests(
        self, seeded: AsyncConnection
    ) -> None:
        rows = (
            await seeded.execute(
                text(
                    """
                    SELECT h.event_type, h.effective_on::text AS effective
                      FROM ownership_history h JOIN parcels p ON p.id = h.parcel_id
                     WHERE p.parcel_ref = 'SL-WAU-900004' ORDER BY h.recorded_at
                    """
                )
            )
        ).all()
        assert [(r.event_type, r.effective) for r in rows] == [
            ("INTEREST_OPENED", "2025-03-01"),
            ("INTEREST_CLOSED", "2026-02-01"),
            ("INTEREST_OPENED", "2026-02-01"),
        ]

    async def test_multiple_owners_with_fractional_shares(self, seeded: AsyncConnection) -> None:
        rows = (
            await seeded.execute(
                text(
                    """
                    SELECT count(*) AS owners, sum(share_numerator::numeric / share_denominator) AS total
                      FROM ownership_interests i JOIN parcels p ON p.id = i.parcel_id
                     WHERE p.parcel_ref = 'SL-WAU-900002' AND i.is_current
                    """
                )
            )
        ).one()
        assert (rows.owners, rows.total) == (2, Decimal(1))

    async def test_exactly_one_party_is_required(self, seeded: AsyncConnection) -> None:
        savepoint = await seeded.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            await self._interest(seeded, "SL-WAU-900005", person=True, institution=True)
        await savepoint.rollback()
        assert sqlstate(caught.value) == "23514"

    async def test_share_bounds_are_enforced(self, seeded: AsyncConnection) -> None:
        savepoint = await seeded.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            await self._interest(seeded, "SL-WAU-900005", kind="FREEHOLD_IN_COMMON", num=3, den=2)
        await savepoint.rollback()
        assert sqlstate(caught.value) == "23514"

    async def test_sole_interest_must_be_whole(self, seeded: AsyncConnection) -> None:
        savepoint = await seeded.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            await self._interest(seeded, "SL-WAU-900005", num=1, den=2)
        await savepoint.rollback()
        assert sqlstate(caught.value) == "23514"

    async def test_two_current_sole_owners_are_refused(self, seeded: AsyncConnection) -> None:
        savepoint = await seeded.begin_nested()
        with pytest.raises(DBAPIError) as caught:
            await self._interest(seeded, "SL-WAU-900001", person=False, institution=True)
        await savepoint.rollback()
        assert sqlstate(caught.value) == "23505"

    async def test_current_shares_may_not_exceed_the_whole(self, seeded: AsyncConnection) -> None:
        """Deferred to commit; forced IMMEDIATE here to observe it inside the test transaction."""
        savepoint = await seeded.begin_nested()
        await self._interest(
            seeded,
            "SL-WAU-900002",
            kind="FREEHOLD_IN_COMMON",
            num=1,
            den=4,
            person=False,
            institution=True,
        )
        with pytest.raises(DBAPIError) as caught:
            await seeded.execute(text("SET CONSTRAINTS ownership_interests_share_total IMMEDIATE"))
        await savepoint.rollback()
        assert (sqlstate(caught.value), constraint(caught.value)) == (
            "23514",
            "ownership_interests_share_total",
        )

    async def test_an_interest_can_be_closed_and_history_records_it(
        self, seeded: AsyncConnection
    ) -> None:
        interest = (
            await seeded.execute(
                text(
                    "SELECT i.id FROM ownership_interests i JOIN parcels p ON p.id = i.parcel_id "
                    "WHERE p.parcel_ref = 'SL-WAU-900001' AND i.is_current"
                )
            )
        ).scalar_one()
        await seeded.execute(
            text(
                "UPDATE ownership_interests SET is_current = false, end_date = DATE '2026-09-01', "
                "closed_by_subject = 'closer' WHERE id = :i"
            ),
            {"i": interest},
        )
        row = (
            await seeded.execute(
                text(
                    "SELECT event_type, recorded_by_subject FROM ownership_history "
                    "WHERE ownership_interest_id = :i ORDER BY recorded_at DESC LIMIT 1"
                ),
                {"i": interest},
            )
        ).one()
        assert (row.event_type, row.recorded_by_subject) == ("INTEREST_CLOSED", "closer")

    async def test_interests_are_never_edited_reopened_or_deleted(
        self, seeded: AsyncConnection
    ) -> None:
        exc = await expect_db_error(
            seeded, "UPDATE ownership_interests SET start_date = DATE '2020-01-01'"
        )
        assert sqlstate(exc) == "55000"
        exc = await expect_db_error(seeded, "DELETE FROM ownership_interests")
        assert sqlstate(exc) == "55000"
        exc = await expect_db_error(
            seeded,
            "UPDATE ownership_interests SET is_current = true, end_date = NULL, closed_at = NULL, "
            "closed_by_subject = NULL WHERE NOT is_current",
        )
        assert sqlstate(exc) == "55000"

    async def test_ownership_history_is_append_only(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(seeded, "DELETE FROM ownership_history")
        assert sqlstate(exc) == "55000"

    async def test_parcels_have_no_owner_column(self, seeded: AsyncConnection) -> None:
        columns = {
            r.column_name
            for r in await seeded.execute(
                text(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'parcels'"
                )
            )
        }
        assert not {c for c in columns if "owner" in c}


class TestPrototypeDataRule:
    async def test_real_persons_cannot_be_stored(self, seeded: AsyncConnection) -> None:
        exc = await expect_db_error(
            seeded,
            "INSERT INTO persons (display_name, is_synthetic) VALUES ('Someone Real', false)",
        )
        assert (sqlstate(exc), constraint(exc)) == ("23514", "persons_prototype_synthetic_only")

    async def test_seed_refuses_a_database_without_the_prototype_marker(
        self, seeded: AsyncConnection
    ) -> None:
        await seeded.execute(text("ALTER TABLE prototype_marker RENAME TO prototype_marker_hidden"))
        with pytest.raises(SystemExit):
            await assert_prototype_database(seeded)
