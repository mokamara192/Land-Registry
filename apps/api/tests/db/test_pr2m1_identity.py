"""PR2-M1 migration 0013: organizations, accounts, memberships, scopes, grants, audit v2.

Real PostGIS, real migrations, every test rolled back. These prove the database half of
the authorization model: shape, history and the structural jurisdiction rules hold even
if application code were wrong.
"""

from __future__ import annotations

import asyncio

import pytest
from app.db.schema import EXPECTED_SCHEMA_REVISION
from app.db.seed import seed
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from tests.db.conftest import ScratchDatabase, alembic, expect_db_error, sqlstate
from tests.db.test_m6_upgrade import CRS

CHECK_VIOLATION = "23514"
PREREQUISITE = "55000"


async def scalar(conn: AsyncConnection, sql: str, params: dict | None = None):  # type: ignore[no-untyped-def,type-arg]
    return (await conn.execute(text(sql), params or {})).scalar()


async def org(conn: AsyncConnection, code: str) -> str:
    return str(await scalar(conn, "SELECT id FROM organizations WHERE code = :c", {"c": code}))


async def district(conn: AsyncConnection, code: str) -> str:
    return str(await scalar(conn, "SELECT id FROM districts WHERE code = :c", {"c": code}))


async def account(conn: AsyncConnection, subject: str) -> str:
    return str(
        await scalar(
            conn,
            "INSERT INTO user_accounts (keycloak_subject, username) VALUES (:s, :s) RETURNING id",
            {"s": subject},
        )
    )


async def membership(conn: AsyncConnection, account_id: str, org_id: str, role: str) -> str:
    return str(
        await scalar(
            conn,
            """
            INSERT INTO user_memberships (user_account_id, organization_id, role, reason,
                                          created_by_subject)
            VALUES (CAST(:a AS uuid), CAST(:o AS uuid), :r, 'synthetic test', 'test')
            RETURNING id
            """,
            {"a": account_id, "o": org_id, "r": role},
        )
    )


SCOPE_SQL = """
INSERT INTO membership_scopes (membership_id, scope_level, district_id, administrative_area_id,
                               community_id, reason, created_by_subject)
VALUES (CAST(:m AS uuid), :level, CAST(:d AS uuid), CAST(:a AS uuid), CAST(:c AS uuid),
        'synthetic test', 'test')
RETURNING id
"""


def scope_params(m: str, level: str, d=None, a=None, c=None) -> dict:  # type: ignore[no-untyped-def,type-arg]
    return {"m": m, "level": level, "d": d, "a": a, "c": c}


class TestOrganizations:
    async def test_seed_creates_the_synthetic_registry_and_two_district_offices(
        self, seeded: AsyncConnection
    ) -> None:
        rows = (
            await seeded.execute(
                text(
                    "SELECT o.code, o.organization_type, d.code AS district FROM organizations o "
                    "LEFT JOIN districts d ON d.id = o.district_id ORDER BY o.code"
                )
            )
        ).all()
        assert [(r.code, r.organization_type, r.district) for r in rows] == [
            ("SLP-DLO-WAR", "DISTRICT_LAND_OFFICE", "WAR"),
            ("SLP-DLO-WAU", "DISTRICT_LAND_OFFICE", "WAU"),
            ("SLP-NR", "NATIONAL_REGISTRY", None),
        ]

    async def test_seed_is_idempotent(self, seeded: AsyncConnection) -> None:
        await seed(seeded, CRS)
        assert await scalar(seeded, "SELECT count(*) FROM organizations") == 3

    async def test_organizations_are_never_deleted_and_their_district_is_immutable(
        self, seeded: AsyncConnection
    ) -> None:
        wau = await org(seeded, "SLP-DLO-WAU")
        error = await expect_db_error(
            seeded, "DELETE FROM organizations WHERE id = CAST(:i AS uuid)", {"i": wau}
        )
        assert error is not None
        moved = await expect_db_error(
            seeded,
            "UPDATE organizations SET district_id = (SELECT id FROM districts WHERE code = 'WAR') "
            "WHERE id = CAST(:i AS uuid)",
            {"i": wau},
        )
        assert sqlstate(moved) == PREREQUISITE


class TestMembershipRules:
    @pytest.mark.parametrize(
        ("role", "organization"),
        [
            ("national_admin", "SLP-DLO-WAU"),
            ("land_officer", "SLP-NR"),
            ("district_admin", "SLP-NR"),
            ("surveyor", "SLP-NR"),
        ],
    )
    async def test_role_must_suit_the_organization_type(
        self, seeded: AsyncConnection, role: str, organization: str
    ) -> None:
        a = await account(seeded, f"t-{role}-{organization}")
        error = await expect_db_error(
            seeded,
            "INSERT INTO user_memberships (user_account_id, organization_id, role, reason, "
            "created_by_subject) VALUES (CAST(:a AS uuid), CAST(:o AS uuid), :r, 'synthetic', 't')",
            {"a": a, "o": await org(seeded, organization), "r": role},
        )
        assert sqlstate(error) == CHECK_VIOLATION

    async def test_citizens_hold_no_membership(self, seeded: AsyncConnection) -> None:
        a = await account(seeded, "t-citizen")
        error = await expect_db_error(
            seeded,
            "INSERT INTO user_memberships (user_account_id, organization_id, role, reason, "
            "created_by_subject) VALUES (CAST(:a AS uuid), CAST(:o AS uuid), 'citizen', "
            "'synthetic', 't')",
            {"a": a, "o": await org(seeded, "SLP-DLO-WAU")},
        )
        assert sqlstate(error) == CHECK_VIOLATION

    async def test_membership_can_only_be_ended_never_edited_reopened_or_deleted(
        self, seeded: AsyncConnection
    ) -> None:
        a = await account(seeded, "t-officer-history")
        m = await membership(seeded, a, await org(seeded, "SLP-DLO-WAU"), "land_officer")
        edited = await expect_db_error(
            seeded,
            "UPDATE user_memberships SET role = 'district_admin' WHERE id = CAST(:m AS uuid)",
            {"m": m},
        )
        assert sqlstate(edited) == PREREQUISITE
        deleted = await expect_db_error(
            seeded, "DELETE FROM user_memberships WHERE id = CAST(:m AS uuid)", {"m": m}
        )
        assert sqlstate(deleted) == PREREQUISITE
        await seeded.execute(
            text(
                "UPDATE user_memberships SET status = 'ENDED', ended_at = now(), "
                "ended_by_subject = 't', end_reason = 'synthetic end' WHERE id = CAST(:m AS uuid)"
            ),
            {"m": m},
        )
        reopened = await expect_db_error(
            seeded,
            "UPDATE user_memberships SET status = 'ACTIVE', ended_at = NULL, "
            "ended_by_subject = NULL, end_reason = NULL WHERE id = CAST(:m AS uuid)",
            {"m": m},
        )
        assert sqlstate(reopened) == PREREQUISITE

    async def test_one_active_membership_per_user_organization_and_role(
        self, seeded: AsyncConnection
    ) -> None:
        a = await account(seeded, "t-dup")
        o = await org(seeded, "SLP-DLO-WAU")
        await membership(seeded, a, o, "land_officer")
        error = await expect_db_error(
            seeded,
            "INSERT INTO user_memberships (user_account_id, organization_id, role, reason, "
            "created_by_subject) VALUES (CAST(:a AS uuid), CAST(:o AS uuid), 'land_officer', "
            "'synthetic', 't')",
            {"a": a, "o": o},
        )
        assert sqlstate(error) == "23505"


class TestScopeRules:
    async def test_district_office_cannot_hold_another_district_or_national_scope(
        self, seeded: AsyncConnection
    ) -> None:
        a = await account(seeded, "t-scope")
        m = await membership(seeded, a, await org(seeded, "SLP-DLO-WAU"), "land_officer")
        war = await district(seeded, "WAR")
        other = await expect_db_error(seeded, SCOPE_SQL, scope_params(m, "DISTRICT", d=war))
        assert sqlstate(other) == CHECK_VIOLATION
        national = await expect_db_error(seeded, SCOPE_SQL, scope_params(m, "NATIONAL"))
        assert sqlstate(national) == CHECK_VIOLATION
        own = await scalar(
            seeded, SCOPE_SQL, scope_params(m, "DISTRICT", d=await district(seeded, "WAU"))
        )
        assert own is not None

    async def test_scope_shape_must_match_its_level(self, seeded: AsyncConnection) -> None:
        a = await account(seeded, "t-shape")
        m = await membership(seeded, a, await org(seeded, "SLP-NR"), "national_admin")
        wau = await district(seeded, "WAU")
        named = await expect_db_error(seeded, SCOPE_SQL, scope_params(m, "NATIONAL", d=wau))
        assert sqlstate(named) == CHECK_VIOLATION
        missing = await expect_db_error(seeded, SCOPE_SQL, scope_params(m, "DISTRICT"))
        assert sqlstate(missing) == CHECK_VIOLATION

    async def test_community_must_lie_in_the_scope_district(self, seeded: AsyncConnection) -> None:
        a = await account(seeded, "t-community")
        m = await membership(seeded, a, await org(seeded, "SLP-NR"), "national_admin")
        community_war = await scalar(
            seeded,
            "SELECT c.id FROM communities c JOIN districts d ON d.id = c.district_id "
            "WHERE d.code = 'WAR' LIMIT 1",
        )
        if community_war is None:
            pytest.skip("seed has no WAR community")
        error = await expect_db_error(
            seeded,
            SCOPE_SQL,
            scope_params(m, "COMMUNITY", d=await district(seeded, "WAU"), c=str(community_war)),
        )
        assert sqlstate(error) == "23503"

    async def test_scope_needs_an_active_membership_and_is_revoked_never_deleted(
        self, seeded: AsyncConnection
    ) -> None:
        a = await account(seeded, "t-revoke")
        m = await membership(seeded, a, await org(seeded, "SLP-DLO-WAU"), "land_officer")
        s = await scalar(
            seeded, SCOPE_SQL, scope_params(m, "DISTRICT", d=await district(seeded, "WAU"))
        )
        deleted = await expect_db_error(
            seeded, "DELETE FROM membership_scopes WHERE id = CAST(:s AS uuid)", {"s": str(s)}
        )
        assert sqlstate(deleted) == PREREQUISITE
        await seeded.execute(
            text(
                "UPDATE user_memberships SET status = 'ENDED', ended_at = now(), "
                "ended_by_subject = 't', end_reason = 'synthetic end' WHERE id = CAST(:m AS uuid)"
            ),
            {"m": m},
        )
        late = await expect_db_error(
            seeded, SCOPE_SQL, scope_params(m, "DISTRICT", d=await district(seeded, "WAU"))
        )
        assert sqlstate(late) == PREREQUISITE


class TestGrantRules:
    async def test_grant_shape_history_and_active_membership(self, seeded: AsyncConnection) -> None:
        a = await account(seeded, "t-grant")
        m = await membership(seeded, a, await org(seeded, "SLP-DLO-WAU"), "land_officer")
        insert = (
            "INSERT INTO membership_permission_grants (membership_id, permission, reason, "
            "granted_by_subject) VALUES (CAST(:m AS uuid), :p, 'synthetic grant', 't') RETURNING id"
        )
        bad = await expect_db_error(seeded, insert, {"m": m, "p": "Approve Everything"})
        assert sqlstate(bad) == CHECK_VIOLATION
        g = await scalar(seeded, insert, {"m": m, "p": "application:approve"})
        deleted = await expect_db_error(
            seeded,
            "DELETE FROM membership_permission_grants WHERE id = CAST(:g AS uuid)",
            {"g": str(g)},
        )
        assert sqlstate(deleted) == PREREQUISITE
        edited = await expect_db_error(
            seeded,
            "UPDATE membership_permission_grants SET permission = 'transfer:approve' "
            "WHERE id = CAST(:g AS uuid)",
            {"g": str(g)},
        )
        assert sqlstate(edited) == PREREQUISITE


class TestAccounts:
    async def test_status_change_must_record_when_who_and_why(
        self, seeded: AsyncConnection
    ) -> None:
        a = await account(seeded, "t-disable")
        silent = await expect_db_error(
            seeded,
            "UPDATE user_accounts SET account_status = 'DISABLED' WHERE id = CAST(:a AS uuid)",
            {"a": a},
        )
        assert sqlstate(silent) in (CHECK_VIOLATION, PREREQUISITE)
        await seeded.execute(
            text(
                "UPDATE user_accounts SET account_status = 'DISABLED', status_changed_at = now(), "
                "status_changed_by_subject = 't', status_reason = 'synthetic test' "
                "WHERE id = CAST(:a AS uuid)"
            ),
            {"a": a},
        )
        deleted = await expect_db_error(
            seeded, "DELETE FROM user_accounts WHERE id = CAST(:a AS uuid)", {"a": a}
        )
        assert deleted is not None

    async def test_subject_is_immutable(self, seeded: AsyncConnection) -> None:
        a = await account(seeded, "t-subject")
        error = await expect_db_error(
            seeded,
            "UPDATE user_accounts SET keycloak_subject = 'someone-else' WHERE id = CAST(:a AS uuid)",
            {"a": a},
        )
        assert sqlstate(error) == PREREQUISITE


class TestAuditV2:
    async def test_new_context_columns_and_resource_types(self, seeded: AsyncConnection) -> None:
        columns = {
            r[0]
            for r in await seeded.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'audit_events'"
                )
            )
        }
        assert {
            "actor_user_id",
            "actor_organization_id",
            "actor_permission",
            "jurisdiction_district_id",
            "previous_state",
            "new_state",
        } <= columns
        for index in ("audit_events_occurred_idx", "audit_events_district_idx"):
            assert await scalar(seeded, "SELECT to_regclass(:i)", {"i": index}) is not None
        definition = await scalar(
            seeded,
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname = 'audit_events_resource_type'",
        )
        for kind in (
            "USER_ACCOUNT",
            "USER_MEMBERSHIP",
            "MEMBERSHIP_SCOPE",
            "PERMISSION_GRANT",
            "ORGANIZATION",
            "AUDIT_LOG",
            "REPORT",
            "OWNERSHIP_TRANSFER",
        ):
            assert kind in str(definition), kind


class TestMigrationPolicy:
    def test_head_is_0013_and_downgrade_is_refused(self, fresh_database: ScratchDatabase) -> None:
        assert EXPECTED_SCHEMA_REVISION == "0013_pr2m1_identity_access"
        url = fresh_database.url
        assert alembic(url, "upgrade", "head").returncode == 0
        refused = alembic(url, "downgrade", "0012_m9_ownership_transfers")
        assert refused.returncode != 0
        assert "intentionally refuses downgrade" in refused.stderr

    def test_populated_m9_database_upgrades_without_touching_pr1_rows(
        self, fresh_database: ScratchDatabase
    ) -> None:
        url = fresh_database.url
        assert alembic(url, "upgrade", "0012_m9_ownership_transfers").returncode == 0
        tables = (
            "districts",
            "communities",
            "parcels",
            "registration_applications",
            "audit_events",
        )

        async def counts(populate: bool) -> dict[str, int]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                if populate:
                    async with engine.begin() as c:
                        await seed(c, CRS)
                async with engine.connect() as c:
                    return {
                        # Table names come from the fixed tuple above, never from input.
                        t: int((await c.execute(text(f"SELECT count(*) FROM {t}"))).scalar() or 0)  # noqa: S608
                        for t in tables
                    }
            finally:
                await engine.dispose()

        before = asyncio.run(counts(populate=True))
        assert before["parcels"] > 0
        upgraded = alembic(url, "upgrade", "head")
        assert upgraded.returncode == 0, upgraded.stderr[-2000:]
        assert asyncio.run(counts(populate=False)) == before

        async def after() -> tuple[str, int]:
            engine = create_async_engine(url, poolclass=NullPool)
            try:
                async with engine.connect() as c:
                    head = str(
                        (await c.execute(text("SELECT version_num FROM alembic_version"))).scalar()
                    )
                    # Organizations come from the seed, not the migration.
                    orgs = int(
                        (await c.execute(text("SELECT count(*) FROM organizations"))).scalar() or 0
                    )
                    return head, orgs
            finally:
                await engine.dispose()

        assert asyncio.run(after()) == (EXPECTED_SCHEMA_REVISION, 0)
