"""Real Keycloak -> HTTP API -> restricted PostgreSQL -> revocation worker acceptance."""

import json
import logging
import secrets
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import dev
import httpx
import psycopg
import uvicorn
from validation import create_user, login, require, validated_tokens

sys.path.insert(0, str(dev.ROOT / "apps/api"))
sys.path.insert(0, str(dev.ROOT / "apps/api/tests"))
from conftest import insert, seeded  # noqa: E402
from test_identity_changes import identity_data  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.identity.reconciliation import SessionRevoker  # noqa: E402
from app.modules.identity.tokens import TokenVerifier  # noqa: E402


def main(parcel_checks=False):
    db = dev.database_helper()
    name = "dlrbvp_test_" + uuid4().hex[:16]
    db.create_database(name)
    db.migrate(name)
    settings = Settings(_env_file=dev.RUNTIME / "api.env")
    settings = settings.model_copy(
        update={"database_url": type(settings.database_url)(db.database_url(name, "dlrbvp_api"))}
    )
    verifier, admin = TokenVerifier(settings), dev.Admin()
    users, server, thread = [], None, None
    try:
        with httpx.Client(timeout=15, trust_env=False) as oidc:
            for _ in range(3):
                user = create_user(admin)
                users.append(user)
                validated_tokens(oidc, verifier, login(user))
            tokens = [
                validated_tokens(oidc, verifier, login(user))[0]["access_token"] for user in users
            ]
        with psycopg.connect(**db.connection_options(name)) as connection:
            fixture = identity_data.__wrapped__(connection, seeded.__wrapped__(connection))
            for index in range(2):
                connection.execute(
                    "UPDATE iam.users SET issuer=%s,subject=%s WHERE id=%s",
                    (dev.ISSUER, users[index]["id"], fixture["actors"][index]),
                )
            person, target = uuid4(), uuid4()
            insert(connection, "party.parties", id=person, kind="PERSON", lock_version=1)
            insert(connection, "party.persons", party_id=person)
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings),
                host="127.0.0.1",
                port=58006,
                access_log=False,
                proxy_headers=False,
                log_level="warning",
            )
        )
        # Production request logging is separately tested. Keep this acceptance report concise.
        logging.getLogger("dlrbvp.requests").setLevel(logging.WARNING)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        require(server.started, "real API startup")
        with httpx.Client(base_url="http://127.0.0.1:58006", timeout=15, trust_env=False) as client:

            def call(index, method, route, expected=200, **kwargs):
                response = client.request(
                    method, route, headers={"Authorization": "Bearer " + tokens[index]}, **kwargs
                )
                require(
                    response.status_code == expected,
                    "HTTP "
                    + method
                    + " "
                    + route.split("/")[-1]
                    + " status "
                    + str(response.status_code),
                )
                return response.json()

            def change(action, payload):
                operation = str(uuid4())
                body = dict(
                    operationId=operation,
                    action=action,
                    targetId=str(target),
                    payload=payload,
                    policyVersionId=str(fixture["policy"]),
                    manifestId=str(fixture["manifest"]),
                )
                call(0, "POST", "/api/v1/identity/change-requests", 201, json=body)
                route = "/api/v1/identity/change-requests/" + operation
                require(
                    call(1, "GET", route)["data"]["payload"] == payload,
                    "immutable request reviewed",
                )
                call(0, "POST", route + "/approve", 403)
                return call(1, "POST", route + "/approve")["data"]

            call(2, "GET", "/api/v1/auth/me", 403)
            change(
                "PROVISION_USER",
                dict(
                    issuer=dev.ISSUER,
                    subject=users[2]["id"],
                    personId=str(person),
                    expectedVersion="0",
                ),
            )
            require(
                call(2, "GET", "/api/v1/auth/me")["data"]["id"] == str(target),
                "approved identity mapping",
            )
            require(
                call(2, "GET", "/api/v1/auth/grants")["data"]["grants"] == [],
                "provision grants no implicit power",
            )
            if parcel_checks:
                from live_parcels import exercise

                exercise(call, change, fixture, db, name)
            else:
                change(
                    "GRANT_ROLE",
                    dict(
                        roleId=str(fixture["role"]),
                        scope="JURISDICTION",
                        jurisdictionId=str(fixture["jurisdiction"]),
                        validUntil=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                        mandateManifestId=str(fixture["manifest"]),
                        expectedVersion="1",
                    ),
                )
                grants = call(2, "GET", "/api/v1/auth/grants")["data"]["grants"]
                require(
                    len(grants) == 2
                    and all(g["jurisdictionId"] == str(fixture["jurisdiction"]) for g in grants),
                    "exact surveyor scope",
                )
                change("REVOKE_GRANT", dict(grantId=grants[0]["grantId"], expectedVersion="2"))
                require(
                    len(call(2, "GET", "/api/v1/auth/grants")["data"]["grants"]) == 1,
                    "current grant revocation",
                )
                change("DISABLE_USER", dict(expectedVersion="3"))
                call(2, "GET", "/api/v1/auth/me", 403)
                worker = SessionRevoker(
                    db.database_url(name, "dlrbvp_worker"),
                    dev.ISSUER,
                    "sl-dlrbvp-session-revoker",
                    dev.credentials()["revoker_secret"],
                )
                try:
                    require(worker.run_once() == "SUCCEEDED", "real Keycloak logout reconciliation")
                finally:
                    worker.close()
                call(2, "GET", "/api/v1/auth/me", 401)
                change("ENABLE_USER", dict(expectedVersion="4"))
                call(2, "GET", "/api/v1/auth/me", 401)
                with httpx.Client(timeout=15, trust_env=False) as oidc:
                    tokens[2] = validated_tokens(oidc, verifier, login(users[2]))[0]["access_token"]
                call(2, "GET", "/api/v1/auth/me")
        report = dict(
            database=name,
            checks=(
                "live parcel preparation, role revisions, GIS, history, scope and revocation"
                if parcel_checks
                else "live provisioning, review, scope, grant revocation, "
                "local disable, IAM logout, reactivation"
            ),
            passed=True,
        )
        db.private_file(
            dev.RUNTIME
            / (
                ("parcel-validation-" if parcel_checks else "registry-validation-")
                + secrets.token_hex(8)
                + ".json"
            ),
            json.dumps(report),
        )
        print(json.dumps(report))
    finally:
        if server:
            server.should_exit = True
        if thread:
            thread.join(timeout=10)
            require(not thread.is_alive(), "API stopped cleanly")
        if users:
            db.private_file(
                dev.RUNTIME / ("registry-users-" + secrets.token_hex(8) + ".json"),
                json.dumps(users),
            )
        admin.close()
        verifier.close()
