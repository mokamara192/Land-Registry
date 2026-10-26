"""GIS validation pipeline against live PostGIS (PR1-M3 §24).

Spatial assertions use real PostGIS; nothing spatial is mocked.
"""

from __future__ import annotations

import json
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from app.authz.context import ScopeSet
from app.authz.loader import MembershipRow, ScopeRow, compute_context
from app.gis.crs import MeasurementCrs
from app.gis.validation import STEP_NAMES, GisValidationService, Relationship, StepStatus
from app.services.cadastre import PARCEL_READ_CAPABILITIES
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db.gis_helpers import (
    CELL,
    WAR_ORIGIN,
    WAU_ORIGIN,
    insert_parcel,
    polygon,
    square,
    utm_square,
)

# A point well inside the PR1 zone, east of Freetown: UTM 28N metres.
EASTING, NORTHING = 698_000.0, 935_000.0


class TestValidGeometry:
    async def test_valid_polygon_passes_every_step(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        geometry = await utm_square(conn, EASTING, NORTHING, 50)
        report = await gis.validate(conn, geometry)
        assert report.failure is None
        assert report.geometry_valid
        assert [s.name for s in report.steps] == list(STEP_NAMES)
        assert all(s.status is StepStatus.PASSED for s in report.steps)
        assert report.spatial_status is Relationship.CLEAR

    async def test_reports_canonical_storage_srid(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        report = await gis.validate(conn, await utm_square(conn, EASTING, NORTHING, 50))
        assert report.storage_srid == 4326
        assert report.measurement_srid == 32628

    async def test_holes_are_permitted(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        outer = square(-13.2000, 8.4000, 0.0010)
        hole = list(reversed(square(-13.1997, 8.4003, 0.0002)))
        report = await gis.validate(conn, polygon(outer, hole))
        assert report.geometry_valid, report.failure
        assert report.measurement is not None


class TestMeasurement:
    async def test_area_and_perimeter_match_an_independently_known_square(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        """A 100 m x 100 m square defined in UTM metres measures 10 000 m² and 400 m."""
        report = await gis.validate(conn, await utm_square(conn, EASTING, NORTHING, 100))
        assert report.measurement is not None
        assert report.measurement.area_sqm == Decimal("10000.00")
        assert report.measurement.perimeter_m == Decimal("400.00")
        assert report.measurement.measurement_srid == 32628

    async def test_measurement_is_deterministic(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        geometry = await utm_square(conn, EASTING + 500, NORTHING + 500, 37.5)
        first = await gis.validate(conn, geometry)
        second = await gis.validate(conn, geometry)
        assert first.measurement == second.measurement
        assert first.measurement is not None
        assert first.measurement.area_sqm == Decimal("1406.25")
        assert first.measurement.perimeter_m == Decimal("150.00")

    async def test_degrees_are_never_reported_as_metres(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        """EPSG:4326 area of the same shape is ~1e-6 'square degrees'; the report is metric."""
        geometry = await utm_square(conn, EASTING, NORTHING, 100)
        degree_area = (
            await conn.execute(
                text("SELECT ST_Area(ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326))"),
                {"g": json.dumps(geometry)},
            )
        ).scalar_one()
        report = await gis.validate(conn, geometry)
        assert report.measurement is not None
        assert degree_area < 1e-5
        assert report.measurement.area_sqm > Decimal(9999)

    async def test_measurement_uses_the_configured_srid(self, conn: AsyncConnection) -> None:
        """The service measures in whatever CRS it is given: the SRID is configuration."""
        geometry = await utm_square(conn, EASTING, NORTHING, 100)
        wide_zone = MeasurementCrs(4326, 32628, -18.0, -12.0)
        report = await GisValidationService(
            wide_zone, near_duplicate_iou=0.98, max_vertices=1000
        ).validate(conn, geometry)
        assert report.measurement is not None
        assert report.measurement.measurement_srid == 32628

    async def test_no_automatic_switch_to_zone_29n(self, conn: AsyncConnection) -> None:
        """Configured for 29N, a Western Area parcel is REFUSED, not silently re-zoned."""
        zone_29 = MeasurementCrs(4326, 32629, -12.0, -6.0)
        service = GisValidationService(zone_29, near_duplicate_iou=0.98, max_vertices=1000)
        report = await service.validate(conn, await utm_square(conn, EASTING, NORTHING, 100))
        assert report.failure is not None
        assert report.failure.code == "geometry_outside_measurement_zone"
        assert report.measurement is None


class TestInvalidGeometry:
    @pytest.mark.parametrize(
        ("geometry", "code", "step"),
        [
            (None, "geometry_missing", "geometry_present"),
            ({}, "geometry_missing", "geometry_present"),
            (
                {"type": "LineString", "coordinates": [[-13.2, 8.4], [-13.1, 8.4]]},
                "geometry_wrong_type",
                "geometry_type",
            ),
            (
                {"type": "Point", "coordinates": [-13.2, 8.4]},
                "geometry_wrong_type",
                "geometry_type",
            ),
            (
                {"type": "MultiPolygon", "coordinates": [[square(-13.2, 8.4)]]},
                "geometry_wrong_type",
                "geometry_type",
            ),
            (
                {
                    **polygon(square(-13.2, 8.4)),
                    "crs": {"type": "name", "properties": {"name": "EPSG:3857"}},
                },
                "geometry_wrong_srid",
                "storage_crs",
            ),
            ({"type": "Polygon", "coordinates": "not-a-list"}, "geometry_malformed", "structure"),
            ({"type": "Polygon", "coordinates": [[["a", "b"]]]}, "geometry_malformed", "structure"),
            (
                polygon([[-200.0, 8.4], [-13.1, 8.4], [-13.1, 8.5], [-200.0, 8.4]]),
                "geometry_malformed",
                "structure",
            ),
            (
                polygon([[-13.2, 8.4], [-13.1, 8.4], [-13.2, 8.4]]),
                "geometry_too_few_points",
                "minimum_points",
            ),
            (
                polygon([[-13.2, 8.4], [-13.1, 8.4], [-13.1, 8.5], [-13.2, 8.5]]),
                "geometry_ring_not_closed",
                "ring_closed",
            ),
        ],
    )
    async def test_structural_rejections(
        self,
        conn: AsyncConnection,
        gis: GisValidationService,
        geometry: object,
        code: str,
        step: str,
    ) -> None:
        report = await gis.validate(conn, geometry)
        assert report.failure is not None
        assert (report.failure.code, report.failure.step) == (code, step)
        assert report.measurement is None
        failed = [s for s in report.steps if s.status is StepStatus.FAILED]
        assert [s.name for s in failed] == [step]
        assert all(
            s.status is StepStatus.SKIPPED
            for s in report.steps[report.steps.index(failed[0]) + 1 :]
        )

    async def test_self_intersecting_bowtie_is_rejected(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        bowtie = polygon(
            [
                [-13.2000, 8.4000],
                [-13.1990, 8.4010],
                [-13.1990, 8.4000],
                [-13.2000, 8.4010],
                [-13.2000, 8.4000],
            ]
        )
        report = await gis.validate(conn, bowtie)
        assert report.failure is not None
        assert report.failure.code == "geometry_self_intersecting"
        assert report.failure.step == "no_self_intersection"
        assert report.failure.details["location"] is not None
        assert report.measurement is None

    async def test_zero_area_collinear_ring_is_rejected(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        collinear = polygon(
            [[-13.2000, 8.4000], [-13.1995, 8.4000], [-13.1990, 8.4000], [-13.2000, 8.4000]]
        )
        report = await gis.validate(conn, collinear)
        assert report.failure is not None
        assert report.failure.code == "geometry_zero_area"
        assert report.failure.step == "non_zero_area"

    async def test_out_of_zone_geometry_fails_explicitly(
        self, conn: AsyncConnection, gis: GisValidationService
    ) -> None:
        """Eastern Sierra Leone (about 11 W) lies in UTM 29N: refused, never mis-measured."""
        report = await gis.validate(conn, polygon(square(-11.0, 8.4)))
        assert report.failure is not None
        assert report.failure.code == "geometry_outside_measurement_zone"
        assert report.failure.details["measurementSrid"] == 32628
        assert report.measurement is None

    async def test_vertex_limit_is_enforced(
        self, conn: AsyncConnection, crs: MeasurementCrs
    ) -> None:
        service = GisValidationService(crs, near_duplicate_iou=0.98, max_vertices=10)
        ring = [[-13.2 + i * 1e-5, 8.4 + (i % 2) * 1e-5] for i in range(12)]
        ring.append(ring[0])
        report = await service.validate(conn, polygon(ring))
        assert report.failure is not None
        assert report.failure.code == "geometry_too_complex"


class TestSpatialRelationships:
    async def test_disjoint_is_clear(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        report = await gis.validate(seeded, polygon(square(-13.2100, 8.4100)))
        assert report.relations == []
        assert report.spatial_status is Relationship.CLEAR
        assert not report.has_conflicts

    async def test_edge_touch_is_touching_not_overlap(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        x, y = WAU_ORIGIN
        report = await gis.validate(
            seeded, polygon(square(x + 2 * CELL, y))
        )  # east of SL-WAU-900002
        # Shares an edge with 900002 and a single corner with 900004.
        assert {r.parcel_ref for r in report.relations} == {"SL-WAU-900002", "SL-WAU-900004"}
        assert all(r.relationship is Relationship.TOUCHING for r in report.relations)
        relation = next(r for r in report.relations if r.parcel_ref == "SL-WAU-900002")
        assert relation.shared_boundary_m is not None
        assert Decimal(30) < relation.shared_boundary_m < Decimal(36)  # one cell edge, ~33 m
        assert relation.overlap_area_sqm is None
        assert not report.has_conflicts

    async def test_corner_touch_is_touching_with_no_shared_length(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        x, y = WAU_ORIGIN
        report = await gis.validate(
            seeded, polygon(square(x - CELL, y - CELL))
        )  # SW corner of 900001
        [relation] = report.relations
        assert relation.relationship is Relationship.TOUCHING
        assert relation.shared_boundary_m == Decimal("0.00")

    async def test_partial_overlap_reports_area_and_share(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        x, y = WAU_ORIGIN
        report = await gis.validate(seeded, polygon(square(x + CELL + CELL / 2, y)))
        overlap = next(r for r in report.relations if r.parcel_ref == "SL-WAU-900002")
        assert overlap.relationship is Relationship.OVERLAP
        assert overlap.overlap_pct_of_existing is not None
        assert Decimal("49.5") < overlap.overlap_pct_of_existing < Decimal("50.5")
        assert report.has_conflicts
        assert report.spatial_status is Relationship.OVERLAP

    async def test_candidate_inside_existing_is_contained(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        x, y = WAU_ORIGIN
        report = await gis.validate(seeded, polygon(square(x + CELL / 4, y + CELL / 4, CELL / 2)))
        [relation] = report.relations
        assert (relation.parcel_ref, relation.relationship) == (
            "SL-WAU-900001",
            Relationship.CONTAINED,
        )

    async def test_candidate_covering_existing_contains_it(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        report = await gis.validate(seeded, polygon(square(-13.2301, 8.4699, CELL + 0.0002)))
        [relation] = report.relations
        assert (relation.parcel_ref, relation.relationship) == (
            "SL-WAU-900005",
            Relationship.CONTAINS,
        )

    async def test_exact_duplicate(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        rx, ry = WAR_ORIGIN
        report = await gis.validate(seeded, polygon(square(rx, ry)))
        [relation] = report.relations
        assert (relation.parcel_ref, relation.relationship) == (
            "SL-WAR-900006",
            Relationship.DUPLICATE,
        )
        assert report.spatial_status is Relationship.DUPLICATE

    async def test_duplicate_detection_ignores_vertex_order_and_start_point(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        """Topological equality: same shape, reversed and re-started, is still a duplicate."""
        rx, ry = WAR_ORIGIN
        ring = square(rx, ry)[:-1]
        rotated = list(reversed(ring[2:] + ring[:2]))
        rotated.append(rotated[0])
        report = await gis.validate(seeded, polygon(rotated))
        assert [r.relationship for r in report.relations] == [Relationship.DUPLICATE]

    async def test_materially_identical_is_near_duplicate(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        """A ~1 cm re-survey offset is not equal, but IoU >= 0.98 flags it."""
        rx, ry = WAR_ORIGIN
        report = await gis.validate(seeded, polygon(square(rx + 1e-7, ry + 1e-7)))
        [relation] = report.relations
        assert relation.relationship is Relationship.NEAR_DUPLICATE
        assert relation.intersection_over_union is not None
        assert relation.intersection_over_union >= Decimal("0.98")

    async def test_relationship_with_inactive_parcels_is_ignored(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        await seeded.execute(
            text("UPDATE parcels SET status = 'RETIRED' WHERE parcel_ref = 'SL-WAU-900005'")
        )
        report = await gis.validate(seeded, polygon(square(-13.2300, 8.4700)))
        assert report.relations == []

    async def test_exclude_parcel_is_honoured(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        parcel_id = (
            await seeded.execute(text("SELECT id FROM parcels WHERE parcel_ref = 'SL-WAU-900005'"))
        ).scalar_one()
        report = await gis.validate(
            seeded, polygon(square(-13.2300, 8.4700)), exclude_parcel_id=parcel_id
        )
        assert report.relations == []


NATIONAL = ScopeSet(national=True)


class TestAdjacency:
    async def test_block_neighbours_with_edge_and_corner_contacts(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        parcel_id = (
            await seeded.execute(text("SELECT id FROM parcels WHERE parcel_ref = 'SL-WAU-900001'"))
        ).scalar_one()
        neighbours = {
            n.parcel_ref: n.shared_boundary_m
            for n in await gis.adjacent_parcels(seeded, parcel_id, scope=NATIONAL)
        }
        assert set(neighbours) == {"SL-WAU-900002", "SL-WAU-900003", "SL-WAU-900004"}
        assert neighbours["SL-WAU-900004"] == Decimal("0.00")  # corner only
        assert all(
            Decimal(30) < neighbours[r] < Decimal(36) for r in ("SL-WAU-900002", "SL-WAU-900003")
        )

    async def test_isolated_parcel_has_no_neighbours(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        parcel_id = (
            await seeded.execute(text("SELECT id FROM parcels WHERE parcel_ref = 'SL-WAU-900005'"))
        ).scalar_one()
        assert await gis.adjacent_parcels(seeded, parcel_id, scope=NATIONAL) == []


class TestAdjacencyJurisdiction:
    """PR2-M1: adjacency AND visibility AND the caller's jurisdiction, in one query.

    SL-WAU-900001 has three WAU neighbours (900002 edge, 900003 edge, 900004 corner). The
    test adds one more neighbour on its free west edge, labelled WAR, to model a parcel
    across a district line, so every scope below sees a mixed result to filter.
    """

    async def _mixed(self, seeded: AsyncConnection) -> tuple[UUID, dict[str, UUID]]:
        x, y = WAU_ORIGIN
        await insert_parcel(seeded, "SL-WAR-990101", polygon(square(x - CELL, y)), district="WAR")
        anchor = (
            await seeded.execute(text("SELECT id FROM parcels WHERE parcel_ref = 'SL-WAU-900001'"))
        ).scalar_one()
        districts = {
            r.code: r.id for r in await seeded.execute(text("SELECT id, code FROM districts"))
        }
        return anchor, districts

    async def refs(
        self, seeded: AsyncConnection, gis: GisValidationService, anchor: UUID, scope: ScopeSet
    ) -> set[str]:
        return {n.parcel_ref for n in await gis.adjacent_parcels(seeded, anchor, scope=scope)}

    async def test_district_a_scope_returns_only_district_a_neighbours(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, d = await self._mixed(seeded)
        wau = ScopeSet(districts=frozenset({d["WAU"]}))
        assert await self.refs(seeded, gis, anchor, wau) == {
            "SL-WAU-900002",
            "SL-WAU-900003",
            "SL-WAU-900004",
        }

    async def test_district_b_neighbour_is_never_returned_to_district_a(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, d = await self._mixed(seeded)
        rows = await gis.adjacent_parcels(
            seeded, anchor, scope=ScopeSet(districts=frozenset({d["WAU"]}))
        )
        assert all(r.parcel_ref != "SL-WAR-990101" for r in rows)
        assert len(rows) == 3  # the count itself carries no trace of the WAR neighbour

    async def test_district_b_scope_sees_only_its_own_neighbour(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, d = await self._mixed(seeded)
        war = ScopeSet(districts=frozenset({d["WAR"]}))
        assert await self.refs(seeded, gis, anchor, war) == {"SL-WAR-990101"}

    async def test_national_scope_returns_both_districts(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, _ = await self._mixed(seeded)
        assert await self.refs(seeded, gis, anchor, NATIONAL) == {
            "SL-WAU-900002",
            "SL-WAU-900003",
            "SL-WAU-900004",
            "SL-WAR-990101",
        }

    async def test_community_scope_is_narrower_than_its_district(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, d = await self._mixed(seeded)
        other = (
            await seeded.execute(text("SELECT id FROM communities WHERE code = 'SYN-WAU-02'"))
        ).scalar_one()
        # The WAU block lies in SYN-WAU-01: a SYN-WAU-02 community scope sees none of it.
        scope = ScopeSet(communities=frozenset({(d["WAU"], other)}))
        assert await self.refs(seeded, gis, anchor, scope) == set()

    async def test_empty_scope_fails_closed(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, _ = await self._mixed(seeded)
        assert await self.refs(seeded, gis, anchor, ScopeSet()) == set()

    async def test_relation_only_scope_reads_nothing(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        """A citizen/surveyor relationship scope is not geographic: it admits no parcel."""
        anchor, _ = await self._mixed(seeded)
        assert await self.refs(seeded, gis, anchor, ScopeSet(relation=True)) == set()

    async def test_national_role_without_an_active_scope_reads_nothing(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        """Role alone grants nothing: national_admin with a membership but no ACTIVE scope
        (absent, inactive and malformed scope rows all look the same to the loader)."""
        anchor, d = await self._mixed(seeded)
        membership = MembershipRow(
            uuid4(), uuid4(), "SLP-NR", "NATIONAL_REGISTRY", None, "national_admin"
        )
        malformed = ScopeRow(membership.membership_id, "NATIONAL", d["WAU"], None, None)
        for scopes in ([], [malformed]):
            ctx = compute_context(
                user_account_id=uuid4(),
                account_status="ACTIVE",
                token_roles={"national_admin"},
                memberships=[membership],
                scopes=scopes,
                grants=[],
            )
            scope = ctx.scope_for(*PARCEL_READ_CAPABILITIES)
            assert scope.empty
            assert await self.refs(seeded, gis, anchor, scope) == set()

    async def test_disabled_account_reads_nothing(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, _ = await self._mixed(seeded)
        membership = MembershipRow(
            uuid4(), uuid4(), "SLP-NR", "NATIONAL_REGISTRY", None, "national_admin"
        )
        ctx = compute_context(
            user_account_id=uuid4(),
            account_status="DISABLED",
            token_roles={"national_admin"},
            memberships=[membership],
            scopes=[ScopeRow(membership.membership_id, "NATIONAL", None, None, None)],
            grants=[],
        )
        assert (
            await self.refs(seeded, gis, anchor, ctx.scope_for(*PARCEL_READ_CAPABILITIES)) == set()
        )

    async def test_national_scope_built_by_the_loader_reads_both(
        self, seeded: AsyncConnection, gis: GisValidationService
    ) -> None:
        anchor, _ = await self._mixed(seeded)
        membership = MembershipRow(
            uuid4(), uuid4(), "SLP-NR", "NATIONAL_REGISTRY", None, "national_admin"
        )
        ctx = compute_context(
            user_account_id=uuid4(),
            account_status="ACTIVE",
            token_roles={"national_admin"},
            memberships=[membership],
            scopes=[ScopeRow(membership.membership_id, "NATIONAL", None, None, None)],
            grants=[],
        )
        assert (
            len(await self.refs(seeded, gis, anchor, ctx.scope_for(*PARCEL_READ_CAPABILITIES))) == 4
        )


class TestSeededSurveys:
    """The seed's conflicting submissions are surveys, validated against the register."""

    @pytest.mark.parametrize(
        ("note", "expected"),
        [
            ("duplicate-of-900006", Relationship.DUPLICATE),
            ("overlaps-900002", Relationship.OVERLAP),
            ("touches-900007", Relationship.TOUCHING),
        ],
    )
    async def test_seed_survey_drafts_classify_as_documented(
        self, seeded: AsyncConnection, gis: GisValidationService, note: str, expected: Relationship
    ) -> None:
        draft = (
            await seeded.execute(
                text("SELECT ST_AsGeoJSON(draft_geometry, 15) FROM surveys WHERE notes = :n"),
                {"n": f"Synthetic seed survey: {note}"},
            )
        ).scalar_one()
        report = await gis.validate(seeded, json.loads(draft))
        assert report.geometry_valid, report.failure
        assert report.spatial_status is expected


class TestSpatialIndexPlan:
    async def test_overlap_query_can_use_the_parcel_gist_index(
        self, seeded: AsyncConnection
    ) -> None:
        """The `&&` prefilter makes the GiST index eligible before exact ST_Relate.

        Tiny synthetic data quite correctly favours a sequential scan. Disabling
        sequential scans for this EXPLAIN does not assert a production plan; it
        proves the query has the indexable bounding-box predicate required by
        ADR-0002 and that PostgreSQL can select `parcels_geometry_gix`.
        """
        geometry = json.dumps(polygon(square(-13.2100, 8.4100)))
        await seeded.execute(text("SET LOCAL enable_seqscan = off"))
        plan_rows = await seeded.execute(
            text(
                """
                EXPLAIN (COSTS OFF)
                WITH candidate AS (
                    SELECT ST_SetSRID(ST_GeomFromGeoJSON(CAST(:g AS text)), 4326) AS geometry
                )
                SELECT p.id
                  FROM parcels p, candidate c
                 WHERE p.status IN ('PROVISIONAL', 'REGISTERED')
                   AND p.geometry && c.geometry
                   AND ST_Relate(p.geometry, c.geometry, 'T********')
                """
            ),
            {"g": geometry},
        )
        plan = "\n".join(row[0] for row in plan_rows)
        assert "parcels_geometry_gix" in plan
