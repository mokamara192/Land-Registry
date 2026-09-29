"""Real OIDC/MFA and HTTP registration; synthetic provider metadata stays in a test DB."""

import json
import logging
import secrets
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import dev
import httpx
import psycopg
import uvicorn
from validation import create_user, login, require, validated_tokens

sys.path.insert(0, str(dev.ROOT / "apps/api"))
sys.path.insert(0, str(dev.ROOT / "apps/api/tests"))
from conftest import seeded  # noqa: E402
from test_registration import details, external_checks, fixture_data, seed_survey  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.identity.tokens import TokenVerifier  # noqa: E402


def main():
    db = dev.database_helper()
    name = "dlrbvp_test_" + uuid4().hex[:16]
    db.create_database(name)
    db.migrate(name)
    settings = Settings(_env_file=dev.RUNTIME / "api.env")
    settings = settings.model_copy(
        update={"database_url": type(settings.database_url)(db.database_url(name, "dlrbvp_api"))}
    )
    verifier, iam_admin = TokenVerifier(settings), dev.Admin()
    users, tokens, server, thread = [], [], None, None
    try:
        with httpx.Client(timeout=15, trust_env=False) as oidc:
            for _ in range(6):
                user = create_user(iam_admin)
                users.append(user)
                validated_tokens(oidc, verifier, login(user))
            # Enrollment tokens precede the step-up observation. Authenticate again for writes.
            for user in users:
                tokens.append(validated_tokens(oidc, verifier, login(user))[0]["access_token"])
        with psycopg.connect(**db.connection_options(name)) as connection:
            fixture = fixture_data(connection, seeded.__wrapped__(connection))
            for actor, user in zip(fixture["actors"], users, strict=True):
                connection.execute(
                    "UPDATE iam.users SET issuer=%s,subject=%s WHERE id=%s",
                    (dev.ISSUER, user["id"], actor),
                )
            # C must obtain powers through the actual independently reviewed role API.
            connection.execute(
                "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s",
                (fixture["actors"][2],),
            )
            roles = dict(
                connection.execute(
                    "SELECT revision,id FROM iam.roles "
                    "WHERE code='LAND_REGISTRATION_OFFICER' AND revision IN (2,3)"
                ).fetchall()
            )
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings),
                host="127.0.0.1",
                port=58008,
                access_log=False,
                proxy_headers=False,
                log_level="warning",
            )
        )
        logging.getLogger("dlrbvp.requests").setLevel(logging.WARNING)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.1)
        require(server.started, "registration API startup")
        with httpx.Client(base_url="http://127.0.0.1:58008", timeout=15, trust_env=False) as client:

            def call(actor, method, route, expected=200, **kwargs):
                response = client.request(
                    method, route, headers={"Authorization": "Bearer " + tokens[actor]}, **kwargs
                )
                require(
                    response.status_code == expected,
                    f"{method} {route.split('/')[-1]} status {response.status_code}",
                )
                return response.json()

            def change(action, payload):
                operation = str(uuid4())
                body = dict(
                    operationId=operation,
                    action=action,
                    targetId=str(fixture["actors"][2]),
                    payload=payload,
                    policyVersionId=str(fixture["policy"]),
                    manifestId=str(fixture["manifest"]),
                )
                call(0, "POST", "/api/v1/identity/change-requests", 201, json=body)
                route = "/api/v1/identity/change-requests/" + operation
                call(0, "POST", route + "/approve", 403)
                call(1, "POST", route + "/approve")

            def assign(revision, version):
                change(
                    "GRANT_ROLE",
                    dict(
                        roleId=str(roles[revision]),
                        scope="JURISDICTION",
                        jurisdictionId=str(fixture["jurisdiction"]),
                        expectedVersion=version,
                        validUntil=(datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                        mandateManifestId=str(fixture["manifest"]),
                    ),
                )

            assign(2, "1")
            parcel, case_id = uuid4(), uuid4()
            call(
                0,
                "POST",
                "/api/v1/parcels",
                201,
                json=dict(
                    parcelId=str(parcel),
                    operationId=str(uuid4()),
                    expectedVersion="0",
                    jurisdictionId=str(fixture["jurisdiction"]),
                    policyVersionId=str(fixture["policy"]),
                    manifestId=str(fixture["manifest"]),
                    geometry=dict(
                        type="Polygon",
                        coordinates=[
                            [[-13, 8], [-12.999, 8], [-12.999, 8.001], [-13, 8.001], [-13, 8]]
                        ],
                    ),
                ),
            )
            proposed = details(fixture, "FRACTIONAL")
            body = dict(
                caseId=str(case_id),
                parcelId=str(parcel),
                applicantUserId=str(fixture["actors"][5]),
                policyVersionId=str(fixture["policy"]),
                expectedVersion="0",
                expectedParcelVersion="1",
                details=proposed,
                operationId=str(uuid4()),
                manifestId=str(fixture["manifest"]),
            )
            state = call(0, "POST", "/api/v1/applications", 201, json=body)["data"]
            require(
                call(0, "POST", "/api/v1/applications", 201, json=body)["data"] == state,
                "HTTP retained receipt",
            )
            route = "/api/v1/applications/" + str(case_id)

            def step(actor, action, expected=200, **extra):
                nonlocal state
                payload = (
                    dict(
                        action=action,
                        operationId=str(uuid4()),
                        expectedVersion=state["version"],
                        manifestId=str(fixture["manifest"]),
                    )
                    | extra
                )
                result = call(actor, "POST", route + "/commands", expected, json=payload)
                if expected == 200:
                    state = result["data"]
                return payload

            call(3, "GET", route, 403)
            step(5, "SUBMIT")
            step(0, "ASSIGN_REVIEWER", reviewerId=str(fixture["actors"][1]))
            step(1, "ASSIGN_SURVEY", surveyorId=str(fixture["actors"][3]))
            case = SimpleNamespace(data=fixture, id=case_id, result=state)
            with psycopg.connect(**db.connection_options(name)) as connection:
                survey = seed_survey(connection, case)
                external_checks(connection, case)
            step(4, "ACCEPT_SURVEY", **survey)
            step(1, "VERIFY_DOCUMENTS")
            step(1, "READY_FOR_APPROVAL")
            step(2, "APPROVE", 403)  # Revision 2 did not gain registration authority.
            assign(3, "2")
            step(1, "APPROVE", 403)
            step(2, "APPROVE")
            command = step(2, "REGISTER")
            require(
                state["state"] == "REGISTERED"
                and state["legalEffect"] == "OPERATIVE"
                and state["proofStatus"] == "PENDING_PREPARATION"
                and state["certificateStatus"] == "NOT_PREPARED",
                "independent outcome states",
            )
            require(
                call(2, "POST", route + "/commands", json=command)["data"] == state,
                "final command receipt",
            )
            require(
                call(5, "GET", route)["data"]["submission"]["details"] == proposed,
                "applicant snapshot preserved",
            )
            require(
                len(call(5, "GET", route + "/history")["data"]["items"]) == int(state["version"]),
                "complete registration history",
            )
            grants = call(2, "GET", "/api/v1/auth/grants")["data"]["grants"]
            register_grant = next(
                g["grantId"] for g in grants if g["permission"] == "registration.register"
            )
            change("REVOKE_GRANT", dict(grantId=register_grant, expectedVersion="3"))
            call(2, "POST", route + "/commands", 403, json=command)
        report = dict(
            database=name,
            passed=True,
            checks="live MFA/introspection, reviewed role revisions, scoped registration, "
            "independent approval, recorded rights, history, idempotency and revoked replay",
            evidence="synthetic provider/survey metadata; cryptographic/legal gates remain open",
        )
        db.private_file(
            dev.RUNTIME / ("registration-validation-" + secrets.token_hex(8) + ".json"),
            json.dumps(report),
        )
        print(json.dumps(report))
    finally:
        if server:
            server.should_exit = True
        if thread:
            thread.join(timeout=10)
            require(not thread.is_alive(), "registration API stopped")
        if users:
            db.private_file(
                dev.RUNTIME / ("registration-users-" + secrets.token_hex(8) + ".json"),
                json.dumps(users),
            )
        iam_admin.close()
        verifier.close()
