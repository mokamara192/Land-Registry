"""PR2-M2 migration 0014: landholding groups and the land-rights register.

Real PostGIS, real migrations, every `seeded` test rolled back. These prove the database
half of PR2-M2: the PR1 link (backfill, sync, consistency), holder exclusivity, the
register lifecycle, historised membership and representation, append-only evidence and
history, restrictions recorded but not enforced, and the integrity invariants.
"""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import uuid4

from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.db.seed import seed
from app.ops.integrity_check import LAND_RIGHTS_CHECKS
from app.ops.land_rights_reconcile import reconcile
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic, constraint, expect_db_error, sqlstate
from tests.db.m7_helpers import register_case
from tests.db.test_m6_upgrade import CRS
from tests.db.test_m7_anchoring import next_origin

CHECK_VIOLATION = "23514"
UNIQUE_VIOLATION = "23505"
FK_VIOLATION = "23503"
PREREQUISITE = "55000"

#: PR1 tables whose rows PR2-M2 must never change (fingerprinted across the upgrade).
PR1_TABLES = (
    "districts",
    "communities",
    "persons",
    "institutions",
    "parcels",
    "ownership_interests",
    "ownership_history",
    "registration_applications",
    "registration_decisions",
    "surveys",
)


async def scalar(conn: AsyncConnection, sql: str, params: dict[str, Any] | None = None) -> Any:
    return (await conn.execute(text(sql), params or {})).scalar()


async def rows(conn: AsyncConnection, sql: str, params: dict[str, Any] | None = None) -> list[Any]:
    return list((await conn.execute(text(sql), params or {})).all())


async def parcel_id(conn: AsyncConnection, ref: str) -> str:
    return str(await scalar(conn, "SELECT id FROM parcels WHERE parcel_ref = :r", {"r": ref}))


async def person(conn: AsyncConnection, name: str | None = None) -> str:
    return str(
        await scalar(
            conn,
            "INSERT INTO persons (display_name) VALUES (:n) RETURNING id",
            {"n": name or f"Synthetic M2 Person {uuid4().hex[:6]}"},
        )
    )


async def district(conn: AsyncConnection, code: str) -> str:
    return str(await scalar(conn, "SELECT id FROM districts WHERE code = :c", {"c": code}))


async def community(conn: AsyncConnection, code: str) -> str:
    return str(await scalar(conn, "SELECT id FROM communities WHERE code = :c", {"c": code}))


async def group(conn: AsyncConnection, classification: str = "FAMILY", dcode: str = "WAU") -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO landholding_groups (name, classification_code, district_id,
                                            created_by_subject)
            VALUES ('Synthetic Family Group', :c, CAST(:d AS uuid), 'test') RETURNING id
            """,
            {"c": classification, "d": await district(conn, dcode)},
        )
    )


async def member(conn: AsyncConnection, g: str, p: str, category: str = "MEMBER") -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO landholding_group_members (group_id, person_id, member_category,
                                                   start_date, created_by_subject)
            VALUES (CAST(:g AS uuid), CAST(:p AS uuid), :c, DATE '2026-10-01', 'test')
            RETURNING id
            """,
            {"g": g, "p": p, "c": category},
        )
    )


async def representative(conn: AsyncConnection, g: str, p: str, category: str = "PRIMARY") -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO landholding_group_representatives
                (group_id, person_id, representative_category, start_date, created_by_subject)
            VALUES (CAST(:g AS uuid), CAST(:p AS uuid), :c, DATE '2026-10-01', 'test')
            RETURNING id
            """,
            {"g": g, "p": p, "c": category},
        )
    )


RIGHT_SQL = """
INSERT INTO land_rights (parcel_id, right_type_code, holder_type, person_id, institution_id,
                         landholding_group_id, effective_from, share_numerator,
                         share_denominator, origin, created_by_subject)
VALUES (CAST(:parcel AS uuid), :type, :holder_type, CAST(:person AS uuid),
        CAST(:inst AS uuid), CAST(:grp AS uuid), DATE '2026-10-20', :num, :den,
        'RIGHTS_REGISTER', 'test')
RETURNING id
"""


def right_params(parcel: str, type_code: str, **kw: Any) -> dict[str, Any]:
    return {
        "parcel": parcel,
        "type": type_code,
        "holder_type": kw.get("holder_type"),
        "person": kw.get("person"),
        "inst": kw.get("inst"),
        "grp": kw.get("grp"),
        "num": kw.get("num"),
        "den": kw.get("den"),
    }


async def registered_parcel(conn: AsyncConnection) -> dict[str, str]:
    """A REGISTERED parcel with a PR1 sole owner, through the guarded PR1 path."""
    return await register_case(conn, next_origin())


async def restriction(
    conn: AsyncConnection,
    parcel: str,
    *,
    affected: str | None = None,
    type_code: str = "RESTRICTION",
) -> str:
    rid = str(await scalar(conn, RIGHT_SQL, right_params(parcel, type_code)))
    await conn.execute(
        text(
            """
            INSERT INTO restriction_details (land_right_id, parcel_id, basis, source_authority,
                                             source_reference, affected_right_id)
            VALUES (CAST(:r AS uuid), CAST(:p AS uuid), 'ADMINISTRATIVE',
                    'SL-DLRBVP Prototype Registry Authority', 'SYN-ORDER-0001',
                    CAST(:a AS uuid))
            """
        ),
        {"r": rid, "p": parcel, "a": affected},
    )
    return rid


async def check_counts(conn: AsyncConnection) -> dict[str, int]:
    return {name: len(await rows(conn, sql)) for name, _i, sql in LAND_RIGHTS_CHECKS}


# ---------------------------------------------------------------------------
# Clean install
# ---------------------------------------------------------------------------
class TestCleanInstall:
    async def test_head_and_reference_data(self, conn: AsyncConnection) -> None:
        # The head moves on with later milestones (PR2-M3: 0015); 0014's objects stay.
        assert len(EXPECTED_SCHEMA_REVISION) <= 32
        assert (await scalar(conn, "SELECT version_num FROM alembic_version")) == (
            EXPECTED_SCHEMA_REVISION
        )
        classifications = {
            r.code: (r.applies_to_parcels, r.applies_to_groups, r.legal_effect_note)
            for r in await rows(conn, "SELECT * FROM landholding_classifications")
        }
        assert set(classifications) == {
            "INDIVIDUAL",
            "FAMILY",
            "COMMUNITY",
            "STATE_PUBLIC",
            "OTHER_GROUP",
        }
        assert all(v[2] == "LEGAL VALIDATION REQUIRED" for v in classifications.values())
        types = {r.code: r for r in await rows(conn, "SELECT * FROM right_types")}
        assert set(types) == {
            "OWNERSHIP",
            "FAMILY_COMMUNITY_OWNERSHIP",
            "OCCUPANCY_USE",
            "LEASEHOLD",
            "EASEMENT",
            "RESTRICTION",
            "COURT_RESTRICTION",
            "ADMINISTRATIVE_RESTRICTION",
            "ENCUMBRANCE",
            "MORTGAGE_LIEN",
        }
        assert [c for c, t in types.items() if t.is_pr1_mirror] == ["OWNERSHIP"]
        assert types["FAMILY_COMMUNITY_OWNERSHIP"].holder_rule == "GROUP"
        assert all(
            t.is_restriction == (t.category in ("RESTRICTION", "ENCUMBRANCE", "MORTGAGE_LIEN"))
            for t in types.values()
        )

    async def test_tables_and_triggers_exist(self, conn: AsyncConnection) -> None:
        for table in (
            "landholding_classifications",
            "landholding_groups",
            "landholding_group_members",
            "landholding_group_representatives",
            "group_consent_records",
            "right_types",
            "land_rights",
            "land_right_events",
            "restriction_details",
            "parcel_landholding_classifications",
        ):
            assert await scalar(conn, "SELECT to_regclass(:t)", {"t": table}) is not None, table
        triggers = {
            r[0] for r in await rows(conn, "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")
        }
        assert {
            "ownership_interests_sync_land_right",
            "land_rights_05_guard",
            "land_rights_record_event",
            "land_rights_ownership_share_total",
            "land_rights_restriction_details",
            "land_right_events_append_only",
            "restriction_details_append_only",
            "group_consent_records_append_only",
        } <= triggers
        definition = str(
            await scalar(
                conn,
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'audit_events_resource_type'",
            )
        )
        for kind in (
            "LANDHOLDING_GROUP",
            "GROUP_MEMBER",
            "GROUP_REPRESENTATIVE",
            "GROUP_CONSENT",
            "LAND_RIGHT",
            "RESTRICTION",
            "PARCEL_CLASSIFICATION",
            "USER_ACCOUNT",
            "OWNERSHIP_TRANSFER",
        ):
            assert kind in definition, kind

    async def test_no_column_was_added_to_parcels_or_ownership_interests(
        self, conn: AsyncConnection
    ) -> None:
        for table in ("parcels", "ownership_interests"):
            columns = {
                r[0]
                for r in await rows(
                    conn,
                    "SELECT column_name FROM information_schema.columns WHERE table_name = :t",
                    {"t": table},
                )
            }
            assert not any("landholding" in c or "right" in c for c in columns), columns


# ---------------------------------------------------------------------------
# Migration from a seeded PR2-M1 (0013) database
# ---------------------------------------------------------------------------
class TestUpgradeFrom0013:
    def test_0014_refuses_downgrade(self, fresh_database: ScratchDatabase) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0014_pr2m2_land_rights").returncode == 0
        refused = alembic(url, "downgrade", "0013_pr2m1_identity_access")
        assert refused.returncode != 0
        assert "PR2-M2 intentionally refuses downgrade" in refused.stderr

    def test_seeded_0013_upgrade_backfills_and_leaves_pr1_rows_identical(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0013_pr2m1_identity_access").returncode == 0

        async def populate() -> None:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.begin() as c:
                    await seed(c, CRS)
                    await registered_parcel(c)
            finally:
                await engine.dispose()

        async def fingerprints() -> dict[str, tuple[int, str]]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    out: dict[str, tuple[int, str]] = {}
                    for t in PR1_TABLES:
                        # Table names come from the fixed tuple above, never from input.
                        row = (
                            await c.execute(
                                text(
                                    f"SELECT count(*), md5(COALESCE(string_agg(md5(x::text), '' "  # noqa: S608
                                    f"ORDER BY x.id), '')) FROM {t} x"
                                )
                            )
                        ).one()
                        out[t] = (int(row[0]), str(row[1]))
                    return out
            finally:
                await engine.dispose()

        asyncio.run(populate())
        before = asyncio.run(fingerprints())
        assert before["ownership_interests"][0] >= 7
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]
        assert asyncio.run(fingerprints()) == before

        async def after() -> dict[str, Any]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    pairs = await rows(
                        c,
                        """
                        SELECT o.id, o.is_current, o.start_date, o.end_date, o.person_id,
                               o.institution_id, o.share_numerator, o.share_denominator,
                               o.interest_type, o.parcel_id,
                               r.status, r.effective_from, r.effective_to, r.person_id AS rp,
                               r.institution_id AS ri, r.share_numerator AS rn,
                               r.share_denominator AS rd, r.pr1_interest_type, r.parcel_id AS rparcel,
                               r.origin, r.right_type_code
                          FROM ownership_interests o
                          LEFT JOIN land_rights r ON r.source_ownership_interest_id = o.id
                        """,
                    )
                    events = await scalar(c, "SELECT count(*) FROM land_right_events")
                    closed = await scalar(
                        c, "SELECT count(*) FROM ownership_interests WHERE NOT is_current"
                    )
                    checks = await check_counts(c)
                    head = await scalar(c, "SELECT version_num FROM alembic_version")
                    await c.rollback()
                    async with c.begin():
                        verify = await reconcile(c, apply=False)
                    async with c.begin():
                        applied = await reconcile(c, apply=True)
                    async with c.begin():
                        again = await reconcile(c, apply=True)
                    return {
                        "pairs": pairs,
                        "events": events,
                        "closed": closed,
                        "checks": checks,
                        "verify": verify,
                        "applied": applied,
                        "again": again,
                        "head": head,
                    }
            finally:
                await engine.dispose()

        result = asyncio.run(after())
        assert result["head"] == EXPECTED_SCHEMA_REVISION
        pairs = result["pairs"]
        assert len(pairs) == before["ownership_interests"][0]
        for p in pairs:
            assert p.right_type_code == "OWNERSHIP" and p.origin == "PR1_BACKFILL"
            assert (p.status == "ACTIVE") == p.is_current
            assert p.effective_from == p.start_date and p.effective_to == p.end_date
            assert (p.rp, p.ri, p.rparcel) == (p.person_id, p.institution_id, p.parcel_id)
            assert (p.rn, p.rd, p.pr1_interest_type) == (
                p.share_numerator,
                p.share_denominator,
                p.interest_type,
            )
        assert result["closed"] >= 1
        assert result["events"] == len(pairs) + result["closed"]
        assert all(v == 0 for v in result["checks"].values()), result["checks"]
        assert result["verify"].violations == 0 and result["verify"].inserted == 0
        assert result["applied"].inserted == 0 and result["again"].inserted == 0
        assert result["verify"].counts["linked_from_backfill"] == len(pairs)


# ---------------------------------------------------------------------------
# PR1 link: sync, consistency, reconciliation
# ---------------------------------------------------------------------------
class TestPr1Link:
    async def test_every_seeded_interest_has_exactly_one_consistent_right(
        self, seeded: AsyncConnection
    ) -> None:
        missing = await scalar(
            seeded,
            "SELECT count(*) FROM ownership_interests o WHERE (SELECT count(*) FROM land_rights r "
            "WHERE r.source_ownership_interest_id = o.id) <> 1",
        )
        assert missing == 0
        closed = await rows(
            seeded,
            """
            SELECT r.status, r.effective_to, o.end_date, r.end_reason FROM land_rights r
              JOIN ownership_interests o ON o.id = r.source_ownership_interest_id
             WHERE NOT o.is_current
            """,
        )
        assert closed and all(c.status == "ENDED" and c.effective_to == c.end_date for c in closed)
        shares = await rows(
            seeded,
            """
            SELECT r.share_numerator, r.share_denominator, r.holder_type FROM land_rights r
              JOIN parcels p ON p.id = r.parcel_id
             WHERE p.parcel_ref IN ('SL-WAU-900002', 'SL-WAU-900003') ORDER BY r.holder_type
            """,
        )
        assert [(s.share_numerator, s.share_denominator) for s in shares] == [
            (1, 1),
            (1, 2),
            (1, 2),
        ]
        assert [s.holder_type for s in shares] == ["INSTITUTION", "PERSON", "PERSON"]
        assert all(v == 0 for v in (await check_counts(seeded)).values())

    async def test_closing_a_pr1_interest_ends_its_right_in_the_same_transaction(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        interest = str(
            await scalar(
                seeded,
                "SELECT id FROM ownership_interests WHERE parcel_id = CAST(:p AS uuid)",
                {"p": case["parcel"]},
            )
        )
        right = await rows(
            seeded,
            "SELECT status, origin FROM land_rights WHERE source_ownership_interest_id = "
            "CAST(:i AS uuid)",
            {"i": interest},
        )
        assert [(r.status, r.origin) for r in right] == [("ACTIVE", "PR1_SYNC")]
        await seeded.execute(
            text(
                "UPDATE ownership_interests SET is_current = false, end_date = current_date, "
                "closed_by_subject = 'test', end_reason = 'CORRECTION' WHERE id = CAST(:i AS uuid)"
            ),
            {"i": interest},
        )
        ended = (
            await rows(
                seeded,
                "SELECT r.status, r.effective_to, r.end_reason, "
                "(SELECT array_agg(e.event_type ORDER BY e.recorded_at) FROM land_right_events e "
                "WHERE e.land_right_id = r.id) AS events FROM land_rights r "
                "WHERE r.source_ownership_interest_id = CAST(:i AS uuid)",
                {"i": interest},
            )
        )[0]
        assert ended.status == "ENDED" and ended.effective_to is not None
        assert ended.end_reason == "PR1 ownership interest closed (CORRECTION)"
        assert ended.events == ["CREATED", "ENDED"]

    async def test_a_linked_right_cannot_be_ended_alone_edited_or_deleted(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        right = str(
            await scalar(
                seeded,
                "SELECT id FROM land_rights WHERE parcel_id = CAST(:p AS uuid)",
                {"p": case["parcel"]},
            )
        )
        for sql in (
            "UPDATE land_rights SET status = 'ENDED', effective_to = current_date, "
            "ended_at = now(), ended_by_subject = 'x', end_reason = 'not alone' "
            "WHERE id = CAST(:r AS uuid)",
            "UPDATE land_rights SET share_numerator = 1 WHERE id = CAST(:r AS uuid)",
            "DELETE FROM land_rights WHERE id = CAST(:r AS uuid)",
        ):
            assert sqlstate(await expect_db_error(seeded, sql, {"r": right})) == PREREQUISITE, sql

    async def test_an_inconsistent_or_unlinked_ownership_right_is_refused(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        interest = await rows(
            seeded,
            "SELECT id, person_id FROM ownership_interests WHERE parcel_id = CAST(:p AS uuid)",
            {"p": case["parcel"]},
        )
        unlinked = await expect_db_error(
            seeded,
            RIGHT_SQL,
            right_params(
                case["parcel"],
                "OWNERSHIP",
                holder_type="PERSON",
                person=str(interest[0].person_id),
                num=1,
                den=1,
            ),
        )
        assert sqlstate(unlinked) == CHECK_VIOLATION
        # A second link to the same interest, with a wrong share.
        wrong = await expect_db_error(
            seeded,
            """
            INSERT INTO land_rights (parcel_id, right_type_code, holder_type, person_id,
                effective_from, share_numerator, share_denominator, pr1_interest_type,
                source_ownership_interest_id, origin, created_by_subject)
            SELECT o.parcel_id, 'OWNERSHIP', 'PERSON', o.person_id, o.start_date, 1, 2,
                   o.interest_type, o.id, 'PR1_SYNC', 'test'
              FROM ownership_interests o WHERE o.id = CAST(:i AS uuid)
            """,
            {"i": str(interest[0].id)},
        )
        assert sqlstate(wrong) in (CHECK_VIOLATION, UNIQUE_VIOLATION)

    async def test_reconciliation_adds_a_missing_link_once_and_reports_it_first(
        self, seeded: AsyncConnection
    ) -> None:
        # Simulate a pre-0014 interest: insert it with the sync trigger disabled (DDL is
        # transactional, and the test transaction is rolled back). Pending deferred trigger
        # events from the seed are fired first: ALTER TABLE refuses to run while any exist.
        await seeded.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        await seeded.execute(
            text(
                "ALTER TABLE ownership_interests DISABLE TRIGGER ownership_interests_sync_land_right"
            )
        )
        case_parcel = await parcel_id(seeded, "SL-WAU-900005")
        await seeded.execute(
            text(
                "INSERT INTO ownership_interests (parcel_id, person_id, interest_type, start_date, "
                "source_event, created_by_subject) VALUES (CAST(:p AS uuid), CAST(:x AS uuid), "
                "'FREEHOLD_SOLE', DATE '2026-01-15', 'SEED', 'test')"
            ),
            {"p": case_parcel, "x": await person(seeded)},
        )
        await seeded.execute(
            text(
                "ALTER TABLE ownership_interests ENABLE TRIGGER ownership_interests_sync_land_right"
            )
        )
        assert (await check_counts(seeded))["ownership_interest_without_land_right"] == 1
        verify = await reconcile(seeded, apply=False)
        assert verify.inserted == 0 and verify.violations == 1
        first = await reconcile(seeded, apply=True)
        second = await reconcile(seeded, apply=True)
        assert (first.inserted, first.violations) == (1, 0)
        assert (second.inserted, second.violations) == (0, 0)


# ---------------------------------------------------------------------------
# The register: holders, types, lifecycle
# ---------------------------------------------------------------------------
class TestRegister:
    async def test_exactly_one_holder_matching_the_holder_type(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        p, g = await person(seeded), await group(seeded)
        for kw in (
            {"holder_type": "PERSON", "person": p, "grp": g},
            {"holder_type": "PERSON"},
            {"holder_type": "LANDHOLDING_GROUP", "person": p},
            {"holder_type": None, "person": p},
            {"holder_type": "ROBOT", "person": p},
        ):
            exc = await expect_db_error(
                seeded, RIGHT_SQL, right_params(case["parcel"], "OCCUPANCY_USE", **kw)
            )
            assert sqlstate(exc) == CHECK_VIOLATION, kw

    async def test_holder_rule_and_share_rule_follow_the_right_type(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        p, g = await person(seeded), await group(seeded)
        refused = {
            "group ownership held by a person": right_params(
                case["parcel"],
                "FAMILY_COMMUNITY_OWNERSHIP",
                holder_type="PERSON",
                person=p,
                num=1,
                den=1,
            ),
            "occupancy without a holder": right_params(case["parcel"], "OCCUPANCY_USE"),
            "occupancy with a share": right_params(
                case["parcel"], "OCCUPANCY_USE", holder_type="PERSON", person=p, num=1, den=2
            ),
            "group ownership without a share": right_params(
                case["parcel"], "FAMILY_COMMUNITY_OWNERSHIP", holder_type="LANDHOLDING_GROUP", grp=g
            ),
        }
        for label, params in refused.items():
            exc = await expect_db_error(seeded, RIGHT_SQL, params)
            assert sqlstate(exc) == CHECK_VIOLATION, label
            assert constraint(exc) in ("land_rights_holder_rule", "land_rights_share_rule"), label

    async def test_rights_are_registered_only_on_registered_parcels_and_active_groups(
        self, seeded: AsyncConnection
    ) -> None:
        provisional = await parcel_id(seeded, "SL-WAU-900001")
        p = await person(seeded)
        exc = await expect_db_error(
            seeded,
            RIGHT_SQL,
            right_params(provisional, "OCCUPANCY_USE", holder_type="PERSON", person=p),
        )
        assert sqlstate(exc) == PREREQUISITE
        case = await registered_parcel(seeded)
        g = await group(seeded)
        await seeded.execute(
            text(
                "UPDATE landholding_groups SET status = 'INACTIVE', status_changed_at = now(), "
                "status_changed_by_subject = 'test', status_reason = 'synthetic' "
                "WHERE id = CAST(:g AS uuid)"
            ),
            {"g": g},
        )
        exc = await expect_db_error(
            seeded,
            RIGHT_SQL,
            right_params(case["parcel"], "OCCUPANCY_USE", holder_type="LANDHOLDING_GROUP", grp=g),
        )
        assert sqlstate(exc) == PREREQUISITE

    async def test_group_ownership_cannot_exceed_the_whole_with_the_pr1_owner(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        g = await group(seeded)
        await seeded.execute(text("SET CONSTRAINTS land_rights_ownership_share_total IMMEDIATE"))
        exc = await expect_db_error(
            seeded,
            RIGHT_SQL,
            right_params(
                case["parcel"],
                "FAMILY_COMMUNITY_OWNERSHIP",
                holder_type="LANDHOLDING_GROUP",
                grp=g,
                num=1,
                den=1,
            ),
        )
        assert sqlstate(exc) == CHECK_VIOLATION
        assert constraint(exc) == "land_rights_ownership_share_total"

    async def test_group_ownership_is_representable_where_shares_allow(
        self, seeded: AsyncConnection
    ) -> None:
        # A registered parcel whose PR1 owner holds one half (test-only state).
        case = await registered_parcel(seeded)
        await seeded.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        await seeded.execute(
            text(
                "UPDATE ownership_interests SET is_current = false, end_date = current_date, "
                "closed_by_subject = 'test', end_reason = 'CORRECTION' "
                "WHERE parcel_id = CAST(:p AS uuid)"
            ),
            {"p": case["parcel"]},
        )
        await seeded.execute(
            text(
                "INSERT INTO ownership_interests (parcel_id, person_id, interest_type, "
                "share_numerator, share_denominator, start_date, source_event, created_by_subject) "
                "VALUES (CAST(:p AS uuid), CAST(:x AS uuid), 'FREEHOLD_IN_COMMON', 1, 2, "
                "current_date, 'CORRECTION', 'test')"
            ),
            {"p": case["parcel"], "x": await person(seeded)},
        )
        g = await group(seeded, "COMMUNITY")
        right = await scalar(
            seeded,
            RIGHT_SQL,
            right_params(
                case["parcel"],
                "FAMILY_COMMUNITY_OWNERSHIP",
                holder_type="LANDHOLDING_GROUP",
                grp=g,
                num=1,
                den=2,
            ),
        )
        events = await rows(
            seeded,
            "SELECT event_type, origin FROM land_right_events WHERE land_right_id = CAST(:r AS uuid)",
            {"r": str(right)},
        )
        assert [(e.event_type, e.origin) for e in events] == [("CREATED", "RIGHTS_REGISTER")]

    async def test_a_right_is_ended_never_edited_reopened_or_deleted(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        right = str(
            await scalar(
                seeded,
                RIGHT_SQL,
                right_params(
                    case["parcel"],
                    "OCCUPANCY_USE",
                    holder_type="PERSON",
                    person=await person(seeded),
                ),
            )
        )
        released = await expect_db_error(
            seeded,
            "UPDATE land_rights SET status = 'RELEASED', effective_to = DATE '2026-10-25', "
            "ended_at = now(), ended_by_subject = 'test', end_reason = 'wrong status' "
            "WHERE id = CAST(:r AS uuid)",
            {"r": right},
        )
        assert sqlstate(released) == PREREQUISITE
        await seeded.execute(
            text(
                "UPDATE land_rights SET status = 'ENDED', effective_to = DATE '2026-10-25', "
                "ended_at = now(), ended_by_subject = 'test', end_reason = 'synthetic end' "
                "WHERE id = CAST(:r AS uuid)"
            ),
            {"r": right},
        )
        for sql in (
            "UPDATE land_rights SET status = 'ACTIVE', effective_to = NULL, ended_at = NULL, "
            "ended_by_subject = NULL, end_reason = NULL WHERE id = CAST(:r AS uuid)",
            "UPDATE land_rights SET note = 'rewrite' WHERE id = CAST(:r AS uuid)",
            "DELETE FROM land_rights WHERE id = CAST(:r AS uuid)",
            "UPDATE land_right_events SET reason = 'x' WHERE land_right_id = CAST(:r AS uuid)",
            "DELETE FROM land_right_events WHERE land_right_id = CAST(:r AS uuid)",
        ):
            assert sqlstate(await expect_db_error(seeded, sql, {"r": right})) == PREREQUISITE, sql
        events = await rows(
            seeded,
            "SELECT event_type, reason FROM land_right_events WHERE land_right_id = CAST(:r AS uuid) "
            "ORDER BY recorded_at",
            {"r": right},
        )
        assert [(e.event_type, e.reason) for e in events] == [
            ("CREATED", None),
            ("ENDED", "synthetic end"),
        ]
        counts = await check_counts(seeded)
        assert counts["land_right_without_created_event"] == 0
        assert counts["ended_right_without_end_event"] == 0


# ---------------------------------------------------------------------------
# Restrictions: recorded only
# ---------------------------------------------------------------------------
class TestRestrictions:
    async def test_a_restriction_is_stored_with_its_details_and_released_not_ended(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        owner_right = str(
            await scalar(
                seeded,
                "SELECT id FROM land_rights WHERE parcel_id = CAST(:p AS uuid)",
                {"p": case["parcel"]},
            )
        )
        rid = await restriction(seeded, case["parcel"], affected=owner_right)
        await seeded.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        detail = (
            await rows(
                seeded,
                "SELECT enforcement, affected_right_id FROM restriction_details "
                "WHERE land_right_id = CAST(:r AS uuid)",
                {"r": rid},
            )
        )[0]
        assert (
            detail.enforcement == "RECORDED_ONLY" and str(detail.affected_right_id) == owner_right
        )
        ended = await expect_db_error(
            seeded,
            "UPDATE land_rights SET status = 'ENDED', effective_to = DATE '2026-10-25', "
            "ended_at = now(), ended_by_subject = 'test', end_reason = 'not a release' "
            "WHERE id = CAST(:r AS uuid)",
            {"r": rid},
        )
        assert sqlstate(ended) == PREREQUISITE
        await seeded.execute(
            text(
                "UPDATE land_rights SET status = 'RELEASED', effective_to = DATE '2026-10-25', "
                "ended_at = now(), ended_by_subject = 'test', end_reason = 'synthetic release' "
                "WHERE id = CAST(:r AS uuid)"
            ),
            {"r": rid},
        )
        events = await rows(
            seeded,
            "SELECT event_type FROM land_right_events WHERE land_right_id = CAST(:r AS uuid) "
            "ORDER BY recorded_at",
            {"r": rid},
        )
        assert [e.event_type for e in events] == ["CREATED", "RELEASED"]
        for sql in (
            "UPDATE restriction_details SET source_reference = 'x' WHERE land_right_id = CAST(:r AS uuid)",
            "DELETE FROM restriction_details WHERE land_right_id = CAST(:r AS uuid)",
        ):
            assert sqlstate(await expect_db_error(seeded, sql, {"r": rid})) == PREREQUISITE

    async def test_restriction_relations_are_enforced(self, seeded: AsyncConnection) -> None:
        case = await registered_parcel(seeded)
        other = await registered_parcel(seeded)
        other_right = str(
            await scalar(
                seeded,
                "SELECT id FROM land_rights WHERE parcel_id = CAST(:p AS uuid)",
                {"p": other["parcel"]},
            )
        )
        # Affected right on another parcel: the composite foreign key refuses it.
        savepoint = await seeded.begin_nested()
        rid = str(await scalar(seeded, RIGHT_SQL, right_params(case["parcel"], "RESTRICTION")))
        exc = await expect_db_error(
            seeded,
            "INSERT INTO restriction_details (land_right_id, parcel_id, basis, source_authority, "
            "source_reference, affected_right_id) VALUES (CAST(:r AS uuid), CAST(:p AS uuid), "
            "'COURT', 'Synthetic Court', 'SYN-1', CAST(:a AS uuid))",
            {"r": rid, "p": case["parcel"], "a": other_right},
        )
        assert sqlstate(exc) == FK_VIOLATION
        await savepoint.rollback()
        # Details on a non-restriction right.
        occupancy = str(
            await scalar(
                seeded,
                RIGHT_SQL,
                right_params(
                    case["parcel"],
                    "OCCUPANCY_USE",
                    holder_type="PERSON",
                    person=await person(seeded),
                ),
            )
        )
        exc = await expect_db_error(
            seeded,
            "INSERT INTO restriction_details (land_right_id, parcel_id, basis, source_authority, "
            "source_reference) VALUES (CAST(:r AS uuid), CAST(:p AS uuid), 'COURT', "
            "'Synthetic Court', 'SYN-2')",
            {"r": occupancy, "p": case["parcel"]},
        )
        assert constraint(exc) == "restriction_details_is_restriction"
        # Enforcement other than RECORDED_ONLY.
        savepoint = await seeded.begin_nested()
        rid = str(
            await scalar(seeded, RIGHT_SQL, right_params(case["parcel"], "COURT_RESTRICTION"))
        )
        exc = await expect_db_error(
            seeded,
            "INSERT INTO restriction_details (land_right_id, parcel_id, basis, source_authority, "
            "source_reference, enforcement) VALUES (CAST(:r AS uuid), CAST(:p AS uuid), 'COURT', "
            "'Synthetic Court', 'SYN-3', 'BLOCKING')",
            {"r": rid, "p": case["parcel"]},
        )
        assert constraint(exc) == "restriction_details_recorded_only"
        await savepoint.rollback()

    async def test_a_restriction_without_details_fails_at_commit(
        self, seeded: AsyncConnection
    ) -> None:
        case = await registered_parcel(seeded)
        savepoint = await seeded.begin_nested()
        await seeded.execute(text(RIGHT_SQL), right_params(case["parcel"], "RESTRICTION"))
        exc = await expect_db_error(
            seeded, "SET CONSTRAINTS land_rights_restriction_details IMMEDIATE"
        )
        assert constraint(exc) == "land_rights_restriction_details"
        await savepoint.rollback()


# ---------------------------------------------------------------------------
# Groups, members, representatives, consent evidence, parcel classification
# ---------------------------------------------------------------------------
class TestGroups:
    async def test_group_identity_classification_and_jurisdiction(
        self, seeded: AsyncConnection
    ) -> None:
        g = await group(seeded)
        ref = await scalar(
            seeded, "SELECT group_ref FROM landholding_groups WHERE id = CAST(:g AS uuid)", {"g": g}
        )
        assert str(ref).startswith("LHG-") and len(str(ref)) == len("LHG-2026-000001")
        exc = await expect_db_error(
            seeded,
            "INSERT INTO landholding_groups (name, classification_code, district_id, "
            "created_by_subject) VALUES ('Synthetic', 'INDIVIDUAL', CAST(:d AS uuid), 'test')",
            {"d": await district(seeded, "WAU")},
        )
        assert constraint(exc) == "landholding_groups_classification"
        exc = await expect_db_error(
            seeded,
            "INSERT INTO landholding_groups (name, classification_code, district_id, community_id, "
            "created_by_subject) VALUES ('Synthetic', 'FAMILY', CAST(:d AS uuid), CAST(:c AS uuid), "
            "'test')",
            {"d": await district(seeded, "WAU"), "c": await community(seeded, "SYN-WAR-01")},
        )
        assert sqlstate(exc) == FK_VIOLATION
        for sql in (
            "UPDATE landholding_groups SET name = 'Renamed Synthetic' WHERE id = CAST(:g AS uuid)",
            "UPDATE landholding_groups SET classification_code = 'COMMUNITY' "
            "WHERE id = CAST(:g AS uuid)",
            "DELETE FROM landholding_groups WHERE id = CAST(:g AS uuid)",
        ):
            assert sqlstate(await expect_db_error(seeded, sql, {"g": g})) == PREREQUISITE, sql

    async def test_membership_is_historised_and_unique_while_active(
        self, seeded: AsyncConnection
    ) -> None:
        g, p = await group(seeded), await person(seeded)
        m = await member(seeded, g, p)
        exc = await expect_db_error(
            seeded,
            "INSERT INTO landholding_group_members (group_id, person_id, start_date, "
            "created_by_subject) VALUES (CAST(:g AS uuid), CAST(:p AS uuid), current_date, 'test')",
            {"g": g, "p": p},
        )
        assert sqlstate(exc) == UNIQUE_VIOLATION
        await seeded.execute(
            text(
                "UPDATE landholding_group_members SET status = 'ENDED', end_date = DATE '2026-10-20', "
                "ended_at = now(), ended_by_subject = 'test', end_reason = 'synthetic end' "
                "WHERE id = CAST(:m AS uuid)"
            ),
            {"m": m},
        )
        again = await member(seeded, g, p)
        history = await rows(
            seeded,
            "SELECT id, status FROM landholding_group_members WHERE group_id = CAST(:g AS uuid) "
            "ORDER BY created_at",
            {"g": g},
        )
        assert [(str(h.id), h.status) for h in history] == [(m, "ENDED"), (again, "ACTIVE")]
        for sql in (
            "UPDATE landholding_group_members SET status = 'ACTIVE', end_date = NULL, ended_at = NULL, "
            "ended_by_subject = NULL, end_reason = NULL WHERE id = CAST(:m AS uuid)",
            "UPDATE landholding_group_members SET person_id = person_id, note = 'edit' "
            "WHERE id = CAST(:m AS uuid)",
            "DELETE FROM landholding_group_members WHERE id = CAST(:m AS uuid)",
        ):
            assert sqlstate(await expect_db_error(seeded, sql, {"m": m})) == PREREQUISITE, sql

    async def test_representative_change_ends_a_and_keeps_it_in_history(
        self, seeded: AsyncConnection
    ) -> None:
        g = await group(seeded)
        a, b = await person(seeded), await person(seeded)
        rep_a = await representative(seeded, g, a)
        exc = await expect_db_error(
            seeded,
            "INSERT INTO landholding_group_representatives (group_id, person_id, start_date, "
            "created_by_subject) VALUES (CAST(:g AS uuid), CAST(:p AS uuid), current_date, 'test')",
            {"g": g, "p": b},
        )
        assert constraint(exc) == "landholding_group_representatives_one_primary"
        await seeded.execute(
            text(
                "UPDATE landholding_group_representatives SET status = 'ENDED', "
                "end_date = DATE '2026-10-21', ended_at = now(), ended_by_subject = 'test', "
                "end_reason = 'replaced' WHERE id = CAST(:r AS uuid)"
            ),
            {"r": rep_a},
        )
        rep_b = await representative(seeded, g, b)
        history = await rows(
            seeded,
            "SELECT id, person_id, status, end_date FROM landholding_group_representatives "
            "WHERE group_id = CAST(:g AS uuid) ORDER BY created_at",
            {"g": g},
        )
        assert [(str(h.id), str(h.person_id), h.status) for h in history] == [
            (rep_a, a, "ENDED"),
            (rep_b, b, "ACTIVE"),
        ]
        assert history[0].end_date is not None

    async def test_consent_evidence_is_append_only_and_bound_to_the_group(
        self, seeded: AsyncConnection
    ) -> None:
        g, other = await group(seeded), await group(seeded, "COMMUNITY")
        m = await member(seeded, g, await person(seeded))
        outsider = await member(seeded, other, await person(seeded))
        consent_sql = (
            "INSERT INTO group_consent_records (group_id, subject_kind, subject_reference, "
            "respondent_kind, member_id, response, responded_on, recorded_by_subject) "
            "VALUES (CAST(:g AS uuid), 'OTHER', 'SYN-CASE-0001', 'MEMBER', CAST(:m AS uuid), "
            "'ACKNOWLEDGED', current_date, 'test') RETURNING id"
        )
        record = str(await scalar(seeded, consent_sql, {"g": g, "m": m}))
        exc = await expect_db_error(seeded, consent_sql, {"g": g, "m": outsider})
        assert sqlstate(exc) == FK_VIOLATION
        for sql in (
            "UPDATE group_consent_records SET response = 'CONSENTED' WHERE id = CAST(:r AS uuid)",
            "DELETE FROM group_consent_records WHERE id = CAST(:r AS uuid)",
        ):
            assert sqlstate(await expect_db_error(seeded, sql, {"r": record})) == PREREQUISITE
        columns = {
            r[0]
            for r in await rows(
                seeded,
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'group_consent_records'",
            )
        }
        # Evidence only: no threshold, quorum or outcome column exists.
        assert not any(
            w in c for c in columns for w in ("threshold", "quorum", "approved", "percent")
        )

    async def test_parcel_classification_is_historised(self, seeded: AsyncConnection) -> None:
        parcel = await parcel_id(seeded, "SL-WAU-900001")
        insert = (
            "INSERT INTO parcel_landholding_classifications (parcel_id, classification_code, "
            "basis_note, created_by_subject) VALUES (CAST(:p AS uuid), :c, 'synthetic basis', "
            "'test') RETURNING id"
        )
        exc = await expect_db_error(seeded, insert, {"p": parcel, "c": "OTHER_GROUP"})
        assert constraint(exc) == "parcel_landholding_classifications_applies"
        first = str(await scalar(seeded, insert, {"p": parcel, "c": "FAMILY"}))
        exc = await expect_db_error(seeded, insert, {"p": parcel, "c": "COMMUNITY"})
        assert sqlstate(exc) == UNIQUE_VIOLATION
        await seeded.execute(
            text(
                "UPDATE parcel_landholding_classifications SET status = 'ENDED', ended_at = now(), "
                "ended_by_subject = 'test', end_reason = 'reclassified' WHERE id = CAST(:i AS uuid)"
            ),
            {"i": first},
        )
        await scalar(seeded, insert, {"p": parcel, "c": "COMMUNITY"})
        assert (
            await scalar(
                seeded,
                "SELECT count(*) FROM parcel_landholding_classifications WHERE parcel_id = "
                "CAST(:p AS uuid)",
                {"p": parcel},
            )
        ) == 2


# ---------------------------------------------------------------------------
# Integrity invariants detect divergence (they never repair it)
# ---------------------------------------------------------------------------
class TestIntegrityInvariants:
    async def test_seeded_database_is_clean_and_divergence_is_reported(
        self, seeded: AsyncConnection
    ) -> None:
        assert all(v == 0 for v in (await check_counts(seeded)).values())
        # A group created outside the API has no creation audit: reported, not repaired.
        await group(seeded)
        counts = await check_counts(seeded)
        assert counts["register_entry_without_audit"] == 1
        assert sum(counts.values()) == 1
        # A mirror forced out of step (guard and sync disabled inside the rolled-back test).
        case = await registered_parcel(seeded)
        await seeded.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
        await seeded.execute(text("ALTER TABLE land_rights DISABLE TRIGGER land_rights_05_guard"))
        await seeded.execute(
            text(
                "UPDATE land_rights SET effective_from = DATE '2000-01-01' "
                "WHERE parcel_id = CAST(:p AS uuid)"
            ),
            {"p": case["parcel"]},
        )
        await seeded.execute(text("ALTER TABLE land_rights ENABLE TRIGGER land_rights_05_guard"))
        counts = await check_counts(seeded)
        assert counts["ownership_right_status_mismatch"] == 1
        result = await reconcile(seeded, apply=True)
        assert result.inserted == 0 and result.violations == 2  # reported, never rewritten
