import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from uuid import uuid4

import psycopg
import pytest
from conftest import insert, token_for
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import ServiceError
from app.infrastructure.database import Database, sign_context
from app.main import create_app
from app.modules.identity.tokens import Identity

pytestmark = pytest.mark.database


def test_postgis_native_predicates(admin):
    row = admin.execute(
        "SELECT public.ST_IsValid(g), public.ST_SRID(g), "
        "public.ST_Contains(g, public.ST_SetSRID(public.ST_Point(0.5,0.5),4326)) "
        "FROM (SELECT public.ST_GeomFromText('POLYGON((0 0,1 0,1 1,0 1,0 0))',4326) g) s"
    ).fetchone()
    assert row == (True, 4326, True)


@pytest.fixture
def database(runtime_settings):
    value = Database(runtime_settings)
    yield value
    value.close()


def identity(seeded, name="user"):
    return Identity("https://issuer.example/realm", str(seeded[name]))


def bind(connection, database, who):
    payload, mac = sign_context(connection, who, database.key_id, database.key)
    connection.execute(text("SELECT foundation.bind_context(:p,:m)"), dict(p=payload, m=mac))
    return payload, mac


def test_migrated_structure_and_forced_rls(admin):
    model = json.loads(
        (Path(__file__).parents[1] / "migrations/assets/phase3-catalog-v1.json").read_text()
    )
    tables = admin.execute(
        "SELECT n.nspname||'.'||c.relname,c.relrowsecurity,c.relforcerowsecurity "
        "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind='r'"
    ).fetchall()
    protected = {name for name, enabled, forced in tables if enabled and forced}
    assert {t["name"] for t in model["tables"]} <= protected
    assert {
        "foundation.context_keys",
        "foundation.collection_seals",
        "foundation.alembic_version",
    } <= protected
    assert (
        admin.execute(
            "SELECT count(*) FROM pg_constraint WHERE contype='f' AND conname ~ '^fk_[0-9]{3}$'"
        ).fetchone()[0]
        == 276
    )
    for table in model["tables"]:
        if table["mode"] in ("immutable", "versioned-reference"):
            triggers = admin.execute(
                "SELECT tgname FROM pg_trigger WHERE tgrelid=%s::regclass AND NOT tgisinternal",
                (table["name"],),
            ).fetchall()
            assert {"protect_history", "protect_history_truncate"} <= {t[0] for t in triggers}


def test_current_identity_grants_and_scope(database, seeded, admin):
    database.ready()
    assert database.principal(identity(seeded), "system.health.read")["id"] == str(seeded["user"])
    with pytest.raises(ServiceError) as error:
        database.principal(identity(seeded, "other"), "system.health.read")
    assert error.value.status == 403
    with database.engine.begin() as connection:
        bind(connection, database, identity(seeded))
        assert not connection.execute(
            text("SELECT foundation.has_permission('system.health.read','PARCEL',:id)"),
            dict(id=uuid4()),
        ).scalar_one()
    admin.execute(
        "UPDATE iam.users SET state='DISABLED',authorization_version=authorization_version+1 "
        "WHERE id=%s",
        (seeded["user"],),
    )
    admin.commit()
    with pytest.raises(ServiceError) as error:
        database.principal(identity(seeded))
    assert error.value.status == 403


def test_policy_revocation_observed(database, seeded, admin):
    database.principal(identity(seeded), "system.health.read")
    admin.execute(
        "INSERT INTO workflow.policy_activations(id,policy_version_id,state,effective_at,"
        "approved_by,approval_manifest_id,sequence) "
        "VALUES(%s,%s,'DISABLED',clock_timestamp(),%s,%s,2)",
        (uuid4(), seeded["policy"], seeded["user"], seeded["manifest"]),
    )
    admin.commit()
    with pytest.raises(ServiceError) as error:
        database.principal(identity(seeded), "system.health.read")
    assert error.value.status == 403


def test_context_isolation_spoofing_and_transaction_replay(database, seeded):
    with database.engine.begin() as connection:
        assert connection.execute(text("SELECT id FROM iam.users")).all() == []
        payload, mac = bind(connection, database, identity(seeded))
        assert connection.execute(text("SELECT id FROM iam.users")).scalars().all() == [
            seeded["user"]
        ]
        forged = json.dumps(json.loads(payload) | {"subject": str(seeded["other"])})
        connection.execute(text("SELECT set_config('dlrbvp.context',:p,true)"), dict(p=forged))
        assert (
            connection.execute(text("SELECT foundation.current_principal()")).scalar_one() is None
        )
    with database.engine.begin() as connection:
        assert connection.execute(text("SELECT id FROM iam.users")).all() == []
        with pytest.raises(DBAPIError):
            connection.execute(
                text("SELECT foundation.bind_context(:p,:m)"), dict(p=payload, m=mac)
            )


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT secret FROM foundation.context_keys",
        "SELECT * FROM evidence.document_versions",
        "SELECT person_id FROM iam.users",
        "SET ROLE dlrbvp_owner",
        "SET ROLE dlrbvp_guard",
        "INSERT INTO iam.permissions(id,code,description) "
        "VALUES(gen_random_uuid(),'bypass','bypass')",
        "TRUNCATE iam.users",
        "CREATE TABLE public.bypass(id integer)",
        "SELECT foundation.seal_collection('role_permissions',gen_random_uuid())",
    ],
)
def test_runtime_cannot_escape_boundary(database, statement):
    with database.engine.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(text(statement))


@pytest.mark.parametrize("suffix", ["worker", "session", "audit"])
def test_other_runtime_roles_have_no_domain_access(dev, suffix):
    with psycopg.connect(
        **dev.connection_options(os.environ["DLRBVP_TEST_DATABASE"], "dlrbvp_" + suffix)
    ) as connection:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            connection.execute("SELECT * FROM iam.users")


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE evidence.manifests SET schema_code='tampered' WHERE id=%s",
        "DELETE FROM evidence.manifests WHERE id=%s",
        "INSERT INTO evidence.manifest_items(manifest_id,ordinal,document_version_id,purpose_code) "
        "VALUES(%s,2,%s,'late')",
    ],
)
def test_immutable_sealed_manifest_even_for_fixture_admin(admin, seeded, statement):
    args = (
        (seeded["manifest"], seeded["version"])
        if statement.startswith("INSERT")
        else (seeded["manifest"],)
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        admin.execute(statement, args)
    admin.rollback()


def test_seal_serializes_concurrent_append(admin, seeded, dev):
    role = uuid4()
    insert(admin, "iam.roles", id=role, code=str(role), revision=1, label="Synthetic")
    admin.commit()
    admin.execute("SELECT foundation.seal_collection('role_permissions',%s)", (role,))
    started = Event()

    def append():
        with psycopg.connect(
            **dev.connection_options(os.environ["DLRBVP_TEST_DATABASE"])
        ) as second:
            second.execute("SET statement_timeout='5s'")
            started.set()
            try:
                insert(
                    second, "iam.role_permissions", role_id=role, permission_id=seeded["permission"]
                )
            except psycopg.errors.CheckViolation:
                return "sealed"
            return "inserted"

    with ThreadPoolExecutor(max_workers=1) as pool:
        attempt = pool.submit(append)
        assert started.wait(3)
        admin.commit()
        assert attempt.result(timeout=6) == "sealed"


def test_parent_version_mismatch_rejected(admin, seeded):
    document = uuid4()
    insert(
        admin,
        "evidence.documents",
        id=document,
        classification="PRIVATE",
        created_by=seeded["user"],
    )
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        admin.execute(
            "UPDATE evidence.documents SET current_version_id=%s WHERE id=%s",
            (seeded["version"], document),
        )
        admin.execute("SET CONSTRAINTS ALL IMMEDIATE")
    admin.rollback()


def test_service_accounts_cannot_approve_decisions(admin, seeded):
    with pytest.raises(psycopg.errors.CheckViolation):
        insert(
            admin,
            "workflow.decisions",
            id=uuid4(),
            case_id=uuid4(),
            decision_kind="synthetic",
            outcome="APPROVE",
            preparer_id=seeded["user"],
            approver_id=seeded["other"],
            policy_version_id=seeded["policy"],
            manifest_id=seeded["manifest"],
            authority_manifest_id=seeded["manifest"],
            assurance_observed_at="2026-09-24T00:00:00Z",
            reason_document_version_id=seeded["version"],
        )
    admin.rollback()


def test_real_database_api(runtime_settings, database, seeded, verifier, signing_key):
    with TestClient(create_app(runtime_settings, database=database, verifier=verifier)) as client:
        assert client.get("/health/ready").status_code == 200
        headers = {"Authorization": "Bearer " + token_for(signing_key, sub=str(seeded["user"]))}
        response = client.get("/api/v1/auth/me", headers=headers)
        assert response.status_code == 200
        assert set(response.json()["data"]) == {"id", "principalKind", "authorizationVersion"}
        assert client.get("/api/v1/admin/health", headers=headers).status_code == 200
        headers = {
            "Authorization": "Bearer "
            + token_for(
                signing_key, sub=str(seeded["other"]), realm_access={"roles": ["administrator"]}
            )
        }
        assert client.get("/api/v1/admin/health", headers=headers).status_code == 403


@pytest.mark.parametrize("same_person", [True, False])
def test_canonical_human_separation(admin, seeded, same_person):
    people = [uuid4(), uuid4()]
    for person in people:
        insert(admin, "party.parties", id=person, kind="PERSON", lock_version=1)
        insert(admin, "party.persons", party_id=person)
    for account, person in (
        (seeded["user"], people[0]),
        (seeded["other"], people[0] if same_person else people[1]),
    ):
        admin.execute(
            "UPDATE iam.users SET principal_kind='HUMAN',person_id=%s WHERE id=%s",
            (person, account),
        )
    jurisdiction, case = uuid4(), uuid4()
    insert(
        admin,
        "ref.administrative_units",
        id=jurisdiction,
        kind="DISTRICT",
        code=str(jurisdiction),
        name="Synthetic test only",
        revision=1,
    )
    insert(
        admin,
        "workflow.cases",
        id=case,
        kind="ADMINISTRATION",
        jurisdiction_id=jurisdiction,
        policy_version_id=seeded["policy"],
        state_code="SYNTHETIC",
        lock_version=1,
        prepared_by=seeded["user"],
    )
    values = dict(
        id=uuid4(),
        case_id=case,
        decision_kind="synthetic",
        outcome="APPROVE",
        preparer_id=seeded["user"],
        approver_id=seeded["other"],
        policy_version_id=seeded["policy"],
        manifest_id=seeded["manifest"],
        authority_manifest_id=seeded["manifest"],
        assurance_observed_at="2026-09-24T00:00:00Z",
        reason_document_version_id=seeded["version"],
    )
    if same_person:
        with pytest.raises(psycopg.errors.CheckViolation):
            insert(admin, "workflow.decisions", **values)
        admin.rollback()
    else:
        insert(admin, "workflow.decisions", **values)
        admin.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_context_cannot_cross_connections(database, seeded):
    with database.engine.begin() as first, database.engine.begin() as second:
        payload, mac = bind(first, database, identity(seeded))
        with pytest.raises(DBAPIError):
            second.execute(text("SELECT foundation.bind_context(:p,:m)"), dict(p=payload, m=mac))


def test_malformed_context_fails_closed(database):
    with database.engine.begin() as connection:
        connection.execute(text("SELECT set_config('dlrbvp.context','{malformed',true)"))
        connection.execute(text("SELECT set_config('dlrbvp.context_mac',repeat('0',64),true)"))
        assert (
            connection.execute(text("SELECT foundation.current_principal()")).scalar_one() is None
        )


def test_no_runtime_mutation_grants_or_ownership(admin):
    rows = admin.execute(
        "SELECT n.nspname||'.'||c.relname FROM pg_class c "
        "JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE c.relkind='r' AND n.nspname IN "
        "('iam','ref','party','evidence','workflow','registry','field','gis','proof','ops','foundation')"
    ).fetchall()
    for role in ("dlrbvp_api", "dlrbvp_worker", "dlrbvp_session", "dlrbvp_audit"):
        for (table,) in rows:
            assert not admin.execute(
                "SELECT has_table_privilege(%s,%s,'INSERT,UPDATE,DELETE,TRUNCATE')", (role, table)
            ).fetchone()[0]
        assert not admin.execute(
            "SELECT pg_has_role(%s,'dlrbvp_owner','MEMBER') OR "
            "pg_has_role(%s,'dlrbvp_guard','MEMBER')",
            (role, role),
        ).fetchone()[0]
