import json
import os
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import psycopg
import pytest
from conftest import insert
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.infrastructure.database import Database, sign_context
from app.modules.identity.reconciliation import SessionRevoker
from app.modules.identity.tokens import Identity

pytestmark = pytest.mark.database


@pytest.fixture
def identity_data(admin, seeded):
    actors = [seeded["user"], seeded["other"], uuid4()]
    people = [uuid4(), uuid4(), uuid4()]
    for person in people:
        insert(admin, "party.parties", id=person, kind="PERSON", lock_version=1)
        insert(admin, "party.persons", party_id=person)
    for index, actor in enumerate(actors):
        if index < 2:
            admin.execute(
                "UPDATE iam.users SET principal_kind='HUMAN',person_id=%s WHERE id=%s",
                (people[index], actor),
            )
        else:
            insert(
                admin,
                "iam.users",
                id=actor,
                issuer="https://issuer.example/realm",
                subject=str(actor),
                principal_kind="HUMAN",
                person_id=people[index],
                state="ACTIVE",
                authorization_version=1,
            )
        if index < 2:
            for code in ("iam.users.manage", "iam.grants.manage"):
                permission = admin.execute(
                    "SELECT id FROM iam.permissions WHERE code=%s", (code,)
                ).fetchone()[0]
                grant, version = uuid4(), uuid4()
                insert(admin, "iam.grants", id=grant, user_id=actor, lock_version=1)
                admin.execute(
                    "INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,scope_kind,"
                    "state,valid_from,valid_until,approved_by,policy_version_id) "
                    "VALUES(%s,%s,1,%s,'ADMINISTRATION','ACTIVE',"
                    "clock_timestamp()-interval '1 hour',"
                    "clock_timestamp()+interval '1 hour',%s,%s)",
                    (version, grant, permission, actor, seeded["policy"]),
                )
                admin.execute(
                    "UPDATE iam.grants SET current_version_id=%s WHERE id=%s", (version, grant)
                )
    jurisdiction = uuid4()
    insert(
        admin,
        "ref.administrative_units",
        id=jurisdiction,
        kind="DISTRICT",
        code=str(jurisdiction),
        name="Synthetic",
        revision=1,
    )
    role = admin.execute(
        "SELECT id FROM iam.roles WHERE code='SURVEYOR' AND revision=1"
    ).fetchone()[0]
    admin.commit()
    return dict(seeded, actors=actors, people=people, jurisdiction=jurisdiction, role=role)


@pytest.fixture
def database(runtime_settings):
    database = Database(runtime_settings)
    yield database
    database.close()


def caller(actor, **overrides):
    values = dict(
        issuer="https://issuer.example/realm",
        subject=str(actor),
        session_id="synthetic",
        auth_time=int(time.time()),
        methods=("pwd", "otp"),
        assurance_at=int(time.time()),
    )
    return Identity(**(values | overrides))


def execute(database, identity, statement, params):
    with database.engine.begin() as connection:
        payload, mac = sign_context(connection, identity, database.key_id, database.key)
        connection.execute(text("SELECT foundation.bind_context(:p,:m)"), dict(p=payload, m=mac))
        return connection.execute(text(statement), params).scalar_one()


def request(
    database, data, action="GRANT_ROLE", payload=None, actor=None, target=None, operation=None
):
    operation = operation or uuid4()
    payload = (
        payload
        if payload is not None
        else dict(
            roleId=str(data["role"]),
            scope="JURISDICTION",
            jurisdictionId=str(data["jurisdiction"]),
            validUntil=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
            mandateManifestId=str(data["manifest"]),
            expectedVersion="1",
        )
    )
    result = execute(
        database,
        actor or caller(data["actors"][0]),
        "SELECT iam.identity_request_change(:operation,:action,:target,"
        "CAST(:payload AS jsonb),:policy,:manifest,:correlation)",
        dict(
            operation=operation,
            action=action,
            target=target or data["actors"][2],
            payload=json.dumps(payload),
            policy=data["policy"],
            manifest=data["manifest"],
            correlation=uuid4(),
        ),
    )
    return operation, payload, result


def approve(database, data, operation, actor=None):
    return execute(
        database,
        actor or caller(data["actors"][1]),
        "SELECT iam.identity_approve_change(:operation,:correlation)",
        dict(operation=operation, correlation=uuid4()),
    )


def test_independent_review_grants_audits_and_idempotency(database, identity_data, admin):
    data = identity_data
    operation, payload, _ = request(database, data)
    assert request(database, data, payload=payload, operation=operation)[2]["status"] == "RECORDED"
    result = approve(database, data, operation)
    assert result["authorizationVersion"] == "2"
    assert approve(database, data, operation) == result
    assert (
        admin.execute(
            "SELECT count(*) FROM iam.grants WHERE user_id=%s", (data["actors"][2],)
        ).fetchone()[0]
        == 2
    )
    assert (
        admin.execute(
            "SELECT count(*) FROM iam.access_change_decisions WHERE request_id=%s", (operation,)
        ).fetchone()[0]
        == 1
    )
    with pytest.raises(psycopg.errors.CheckViolation):
        admin.execute(
            "UPDATE iam.access_change_requests SET payload='{}' WHERE id=%s", (operation,)
        )
    admin.rollback()


@pytest.mark.parametrize(
    "overrides", [{"methods": ()}, {"auth_time": 1}, {"assurance_at": 1}, {"session_id": ""}]
)
def test_missing_or_stale_assurance(database, identity_data, overrides):
    with pytest.raises(DBAPIError) as error:
        request(database, identity_data, actor=caller(identity_data["actors"][0], **overrides))
    assert error.value.orig.sqlstate == "42501"


def test_same_person_review_and_self_grant_rejected(database, identity_data, admin):
    data = identity_data
    operation, _, _ = request(database, data)
    admin.execute(
        "UPDATE iam.users SET person_id=%s WHERE id=%s", (data["people"][0], data["actors"][1])
    )
    admin.commit()
    with pytest.raises(DBAPIError) as error:
        approve(database, data, operation)
    assert error.value.orig.sqlstate == "42501"
    with pytest.raises(DBAPIError):
        request(database, data, target=data["actors"][0])


def test_changed_replay_and_stale_target_rejected(database, identity_data, admin):
    data = identity_data
    operation, payload, _ = request(database, data)
    with pytest.raises(DBAPIError) as error:
        request(database, data, operation=operation, payload=payload | {"expectedVersion": "2"})
    assert error.value.orig.sqlstate == "23505"
    admin.execute("UPDATE iam.users SET authorization_version=2 WHERE id=%s", (data["actors"][2],))
    admin.commit()
    with pytest.raises(DBAPIError) as error:
        approve(database, data, operation)
    assert error.value.orig.sqlstate == "40001"


def test_requester_revocation_rechecked(database, identity_data, admin):
    operation, _, _ = request(database, identity_data)
    admin.execute(
        "UPDATE iam.users SET state='DISABLED' WHERE id=%s", (identity_data["actors"][0],)
    )
    admin.commit()
    with pytest.raises(DBAPIError):
        approve(database, identity_data, operation)
    assert (
        admin.execute(
            "SELECT count(*) FROM iam.access_change_decisions WHERE request_id=%s", (operation,)
        ).fetchone()[0]
        == 0
    )


def test_new_human_provisioning_has_no_implicit_grants(database, identity_data, admin):
    person, target, subject = uuid4(), uuid4(), uuid4()
    insert(admin, "party.parties", id=person, kind="PERSON", lock_version=1)
    insert(admin, "party.persons", party_id=person)
    admin.commit()
    operation, _, _ = request(
        database,
        identity_data,
        action="PROVISION_USER",
        target=target,
        payload=dict(
            issuer="https://issuer.example/realm",
            subject=str(subject),
            personId=str(person),
            expectedVersion="0",
        ),
    )
    approve(database, identity_data, operation)
    assert admin.execute(
        "SELECT person_id,state FROM iam.users WHERE id=%s", (target,)
    ).fetchone() == (person, "ACTIVE")
    assert (
        admin.execute("SELECT count(*) FROM iam.grants WHERE user_id=%s", (target,)).fetchone()[0]
        == 0
    )


def test_local_disable_and_external_reconciliation(database, identity_data, admin, dev):
    data = identity_data
    operation, _, _ = request(
        database, data, action="DISABLE_USER", payload={"expectedVersion": "1"}
    )
    approve(database, data, operation)
    assert (
        admin.execute("SELECT state FROM iam.users WHERE id=%s", (data["actors"][2],)).fetchone()[0]
        == "DISABLED"
    )
    with pytest.raises(DBAPIError) as error:
        request(database, data, action="ENABLE_USER", payload={"expectedVersion": "2"})
    assert error.value.orig.sqlstate == "40001"
    transport = httpx.MockTransport(
        lambda req: (
            httpx.Response(200, json={"access_token": "synthetic"})
            if req.url.path.endswith("/token")
            else httpx.Response(204)
        )
    )
    worker = SessionRevoker(
        dev.database_url(os.environ["DLRBVP_TEST_DATABASE"], "dlrbvp_worker"),
        "https://issuer.example/realm",
        "worker",
        "synthetic",
        httpx.Client(transport=transport),
    )
    assert worker.run_once() == "SUCCEEDED"
    worker.close()
    operation, _, _ = request(
        database, data, action="ENABLE_USER", payload={"expectedVersion": "2"}
    )
    assert approve(database, data, operation)["authorizationVersion"] == "3"


def test_api_cannot_call_internal_mutators(database):
    with database.engine.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(
            text(
                "SELECT iam.identity_principal_can(gen_random_uuid(),"
                "'iam.users.manage','ADMINISTRATION',NULL)"
            )
        )
    with database.engine.begin() as connection, pytest.raises(DBAPIError):
        connection.execute(text("SET ROLE dlrbvp_identity"))


def test_review_requires_current_scope(database, identity_data, admin):
    data = identity_data
    operation, payload, _ = request(database, data)
    statement = "SELECT iam.identity_review_change(:operation)"
    result = execute(database, caller(data["actors"][1]), statement, dict(operation=operation))
    assert result["payload"] == payload and result["result"] is None
    with pytest.raises(DBAPIError):
        execute(database, caller(data["actors"][2]), statement, dict(operation=operation))
    admin.execute(
        "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s", (data["actors"][1],)
    )
    admin.commit()
    with pytest.raises(DBAPIError):
        execute(database, caller(data["actors"][1]), statement, dict(operation=operation))


def test_reenable_never_revives_old_authentication(database, identity_data, admin, dev):
    data = identity_data
    old = caller(data["actors"][2])
    operation, _, _ = request(
        database, data, action="DISABLE_USER", payload={"expectedVersion": "1"}
    )
    approve(database, data, operation)
    # Simulate a completed external revocation; actual IAM behavior is exercised by live harness.
    admin.execute(
        "UPDATE ops.jobs SET state='SUCCEEDED' WHERE domain_event_id IN "
        "(SELECT id FROM ops.domain_events WHERE aggregate_id=%s)",
        (data["actors"][2],),
    )
    admin.commit()
    operation, _, _ = request(
        database, data, action="ENABLE_USER", payload={"expectedVersion": "2"}
    )
    approve(database, data, operation)
    with pytest.raises(DBAPIError):
        execute(database, old, "SELECT iam.identity_capabilities()", {})
    time.sleep(1.05)
    assert (
        execute(database, caller(data["actors"][2]), "SELECT iam.identity_capabilities()", {}) == []
    )


def test_concurrent_changes_cannot_both_use_same_target_version(database, identity_data):
    from concurrent.futures import ThreadPoolExecutor

    operations = [request(database, identity_data)[0] for _ in range(2)]

    def apply(operation):
        try:
            return approve(database, identity_data, operation)["status"]
        except DBAPIError as error:
            return error.orig.sqlstate

    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(apply, operations))
    assert sorted(outcomes) == ["40001", "APPLIED"]


def test_revocation_preserves_history_and_replay(database, identity_data, admin):
    data = identity_data
    operation, _, _ = request(database, data)
    approve(database, data, operation)
    grant = admin.execute(
        "SELECT id FROM iam.grants WHERE user_id=%s LIMIT 1", (data["actors"][2],)
    ).fetchone()[0]
    operation, payload, _ = request(
        database, data, action="REVOKE_GRANT", payload=dict(grantId=str(grant), expectedVersion="2")
    )
    result = approve(database, data, operation)
    assert approve(database, data, operation) == result
    assert (
        request(database, data, action="REVOKE_GRANT", payload=payload, operation=operation)[2][
            "status"
        ]
        == "RECORDED"
    )
    assert admin.execute(
        "SELECT state FROM iam.grant_versions WHERE grant_id=%s ORDER BY revision", (grant,)
    ).fetchall() == [("ACTIVE",), ("REVOKED",)]


def test_stale_revocation_worker_cannot_finish_new_lease(database, identity_data, admin, dev):
    operation, _, _ = request(
        database, identity_data, action="DISABLE_USER", payload={"expectedVersion": "1"}
    )
    approve(database, identity_data, operation)
    worker1, worker2 = uuid4(), uuid4()
    with psycopg.connect(
        **dev.connection_options(os.environ["DLRBVP_TEST_DATABASE"], "dlrbvp_worker")
    ) as connection:
        first = connection.execute(
            "SELECT iam.identity_claim_revocation(%s)", (worker1,)
        ).fetchone()[0]
        connection.commit()
        admin.execute(
            "UPDATE ops.jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id=%s",
            (first["jobId"],),
        )
        admin.commit()
        second = connection.execute(
            "SELECT iam.identity_claim_revocation(%s)", (worker2,)
        ).fetchone()[0]
        assert first["jobId"] == second["jobId"] and int(second["generation"]) > int(
            first["generation"]
        )
        assert (
            connection.execute(
                "SELECT iam.identity_finish_revocation(%s,%s,%s,'SUCCEEDED')",
                (first["jobId"], first["generation"], worker1),
            ).fetchone()[0]
            is False
        )
        assert (
            connection.execute(
                "SELECT iam.identity_finish_revocation(%s,%s,%s,'SUCCEEDED')",
                (second["jobId"], second["generation"], worker2),
            ).fetchone()[0]
            is True
        )


def test_jurisdiction_delegation_and_revocation_replay(database, identity_data, admin):
    data = identity_data
    for actor in data["actors"][:2]:
        rows = admin.execute(
            "SELECT g.id,g.current_version_id,p.code FROM iam.grants g "
            "JOIN iam.grant_versions v ON v.id=g.current_version_id "
            "JOIN iam.permissions p ON p.id=v.permission_id WHERE g.user_id=%s",
            (actor,),
        ).fetchall()
        for grant, old, code in rows:
            if code != "iam.grants.manage":
                admin.execute("UPDATE iam.grants SET current_version_id=NULL WHERE id=%s", (grant,))
                continue
            version = uuid4()
            admin.execute(
                "INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,scope_kind,"
                "jurisdiction_id,state,valid_from,valid_until,approved_by,policy_version_id) "
                "SELECT %s,grant_id,revision+1,permission_id,'JURISDICTION',%s,state,valid_from,"
                "valid_until,approved_by,policy_version_id FROM iam.grant_versions WHERE id=%s",
                (version, data["jurisdiction"], old),
            )
            admin.execute(
                "UPDATE iam.grants SET current_version_id=%s WHERE id=%s", (version, grant)
            )
    admin.commit()
    operation, payload, _ = request(database, data)
    with pytest.raises(DBAPIError):
        request(database, data, payload=payload | {"jurisdictionId": str(uuid4())})
    national = admin.execute(
        "SELECT id FROM iam.roles WHERE code='NATIONAL_ADMINISTRATOR'"
    ).fetchone()[0]
    with pytest.raises(DBAPIError):
        request(
            database,
            data,
            payload=payload
            | {"roleId": str(national), "scope": "ADMINISTRATION", "jurisdictionId": None},
        )
    approve(database, data, operation)
    grant = admin.execute(
        "SELECT id FROM iam.grants WHERE user_id=%s LIMIT 1", (data["actors"][2],)
    ).fetchone()[0]
    operation, payload, _ = request(
        database,
        data,
        action="REVOKE_GRANT",
        payload={"grantId": str(grant), "expectedVersion": "2"},
    )
    result = approve(database, data, operation)
    assert approve(database, data, operation) == result
    assert (
        request(database, data, action="REVOKE_GRANT", payload=payload, operation=operation)[2][
            "status"
        ]
        == "RECORDED"
    )


def test_identity_mutation_cannot_use_production_context_key(database, identity_data, admin):
    admin.execute(
        "UPDATE foundation.context_keys SET environment_code='production' WHERE key_id='dev-v1'"
    )
    admin.commit()
    try:
        with pytest.raises(DBAPIError) as error:
            request(database, identity_data)
        assert error.value.orig.sqlstate == "42501"
    finally:
        admin.execute(
            "UPDATE foundation.context_keys SET environment_code='development' "
            "WHERE key_id='dev-v1'"
        )
        admin.commit()


def test_revocation_outage_keeps_local_deny_and_retry(database, identity_data, admin, dev):
    operation, _, _ = request(
        database, identity_data, action="DISABLE_USER", payload={"expectedVersion": "1"}
    )
    approve(database, identity_data, operation)
    worker = SessionRevoker(
        dev.database_url(os.environ["DLRBVP_TEST_DATABASE"], "dlrbvp_worker"),
        "https://issuer.example/realm",
        "worker",
        "synthetic",
        httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(503))),
    )
    try:
        assert worker.run_once() == "RETRY_REQUIRED"
    finally:
        worker.close()
    assert (
        admin.execute(
            "SELECT state FROM iam.users WHERE id=%s", (identity_data["actors"][2],)
        ).fetchone()[0]
        == "DISABLED"
    )
    with pytest.raises(DBAPIError):
        request(database, identity_data, action="ENABLE_USER", payload={"expectedVersion": "2"})
