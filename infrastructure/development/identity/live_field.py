"""Live MFA/HTTP/PostGIS/S3/ClamAV survey intake in a retained synthetic database."""

import base64
import hashlib
import io
import json
import logging
import secrets
import sys
import threading
import time
from uuid import uuid4

import dev
import httpx
import jwt
import psycopg
import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from PIL import Image
from validation import create_user, login, require, validated_tokens

sys.path.insert(0, str(dev.ROOT / "apps/api"))
sys.path.insert(0, str(dev.ROOT / "apps/api/tests"))
from conftest import insert, seeded
from test_field import submission
from test_registration import Case, fixture_data

from app.core.config import Settings
from app.infrastructure.database import Database
from app.main import create_app
from app.modules.identity.tokens import TokenVerifier


def main(*, prepare_demo=False):
    db = dev.database_helper()
    name = "dlrbvp_test_" + uuid4().hex[:16]
    db.create_database(name)
    db.migrate(name)
    settings = Settings(_env_file=dev.RUNTIME / "api.env")
    settings = settings.model_copy(
        update={
            "database_url": type(settings.database_url)(db.database_url(name, "dlrbvp_api")),
            "field_credentials_file": dev.BASE.parent / "evidence/.runtime/credentials.json",
        }
    )
    verifier, admin = TokenVerifier(settings), dev.Admin()
    users, server, thread = [], None, None
    try:
        with psycopg.connect(**db.connection_options(name)) as connection:
            data = fixture_data(connection, seeded.__wrapped__(connection))
            insert(
                connection,
                "field.mobile_profiles",
                policy_version_id=data["policy"],
                validation_status="SYNTHETIC_ONLY",
                offline_seconds=3600,
            )
        database = Database(settings)
        try:
            case = Case(database, data)
            case.step("SUBMIT")
            case.step("ASSIGN_REVIEWER", reviewerId=str(data["actors"][1]))
            case.step("ASSIGN_SURVEY", surveyorId=str(data["actors"][3]))
        finally:
            database.close()
        with httpx.Client(timeout=15, trust_env=False) as oidc:
            for _ in range(2):
                user = create_user(admin)
                users.append(user)
                validated_tokens(oidc, verifier, login(user))
            tokens = [
                validated_tokens(oidc, verifier, login(user))[0]["access_token"] for user in users
            ]
        with psycopg.connect(**db.connection_options(name)) as connection:
            for actor, user in zip((data["actors"][3], data["actors"][5]), users, strict=True):
                connection.execute(
                    "UPDATE iam.users SET issuer=%s,subject=%s WHERE id=%s",
                    (dev.ISSUER, user["id"], actor),
                )
        if prepare_demo:
            # A separate synthetic database remains available for native device acceptance.
            # Do not add fabricated policies or grants to the normal development database.
            prefix = "field-demo-" + name.removeprefix("dlrbvp_test_")
            environment = dev.RUNTIME / (prefix + ".env")
            private_users = dev.RUNTIME / (prefix + "-users.json")
            original = (dev.RUNTIME / "api.env").read_text(encoding="utf-8")
            lines = [
                line
                for line in original.splitlines()
                if not line.startswith(("DLRBVP_DATABASE_URL=", "DLRBVP_FIELD_CREDENTIALS_FILE="))
            ]
            lines += [
                "DLRBVP_DATABASE_URL=" + json.dumps(settings.database_url.get_secret_value()),
                "DLRBVP_FIELD_CREDENTIALS_FILE="
                + json.dumps(settings.field_credentials_file.as_posix()),
            ]
            db.private_file(environment, "\n".join(lines) + "\n")
            db.private_file(
                private_users, json.dumps({"surveyor": users[0], "applicant": users[1]})
            )
            dev.protect_runtime()
            print(
                json.dumps(
                    {
                        "database": name,
                        "environmentFile": str(environment),
                        "privateUsersFile": str(private_users),
                        "surveyId": case.result["surveyId"],
                        "scope": "SYNTHETIC_ONLY native acceptance; no API server left running",
                    }
                )
            )
            return
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(settings),
                host="127.0.0.1",
                port=58009,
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
        require(server.started, "field API startup")
        with httpx.Client(base_url="http://127.0.0.1:58009", timeout=45, trust_env=False) as client:

            def call(method, path, expected=200, actor=0, **kwargs):
                headers = kwargs.pop("headers", {}) | {"Authorization": "Bearer " + tokens[actor]}
                response = client.request(method, "/api/v1/field" + path, headers=headers, **kwargs)
                require(
                    response.status_code == expected,
                    f"Field {method} status {response.status_code}, expected {expected}",
                )
                return response.json().get("data")

            assignment = call("GET", "/assignments")["assignments"][0]
            private = Ed25519PrivateKey.generate()
            public = base64.b64encode(private.public_key().public_bytes_raw()).decode()
            challenge = call("POST", "/devices/challenge", json={"publicKey": public})
            device = call(
                "POST",
                "/devices/enroll",
                json={
                    "publicKey": public,
                    "challengeId": challenge["challengeId"],
                    "signature": base64.b64encode(
                        private.sign(challenge["bytes"].encode())
                    ).decode(),
                },
            )
            grant_body = {
                "deviceId": device["deviceId"],
                "assignmentVersion": assignment["assignmentVersion"],
            }
            grant_route = "/surveys/" + assignment["surveyId"] + "/grant"
            call("POST", grant_route, 403, actor=1, json=grant_body)
            granted = call("POST", grant_route, json=grant_body)
            claims = jwt.decode(
                granted["token"],
                Ed25519PublicKey.from_public_bytes(base64.b64decode(granted["publicKey"])),
                algorithms=["EdDSA"],
                audience="sl-dlrbvp-mobile-offline",
                issuer="sl-dlrbvp-offline",
            )
            picture = io.BytesIO()
            Image.new("RGB", (8, 8), "green").save(picture, format="JPEG")
            raw = picture.getvalue()
            attachment = {
                "fileId": str(uuid4()),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "byteLength": str(len(raw)),
                "mediaType": "image/jpeg",
                "purpose": "PHOTO",
            }
            upload = call(
                "POST",
                "/uploads",
                json=attachment | grant_body | {"surveyId": assignment["surveyId"]},
            )
            upload_route = "/uploads/" + upload["uploadId"]
            chunk_headers = {
                "Content-Type": "application/octet-stream",
                "X-Content-SHA256": attachment["sha256"],
            }
            call("PUT", upload_route + "/chunks/0", content=raw, headers=chunk_headers)
            call("PUT", upload_route + "/chunks/0", content=raw, headers=chunk_headers)
            call("POST", upload_route + "/complete", json={})
            fixture = {
                "data": data,
                "assignment": assignment,
                "device": device,
                "grant": claims,
                "private": private,
            }
            payload = submission(fixture, [attachment]).model_dump()
            receipt = call("POST", "/submissions", json=payload)
            require(receipt["state"] == "ACCEPTED", "transport intake")
            require(call("POST", "/submissions", json=payload) == receipt, "exact replay")
            operation_route = "/operations/" + receipt["operationId"]
            require(call("GET", operation_route) == receipt, "lost acknowledgement recovery")
            require(
                call("GET", operation_route, actor=1) is None,
                "other principal cannot observe receipt",
            )
            conflict = call(
                "POST",
                "/submissions",
                json=submission(fixture, [attachment]).model_dump(),
            )
            require(conflict["state"] == "CONFLICT", "preserved material conflict")
            delta = call(
                "POST",
                "/surveys/" + assignment["surveyId"] + "/changes",
                json=grant_body,
            )
            require(len(delta["changes"]) == 2, "ordered receipt and conflict delta")
            with psycopg.connect(**db.connection_options(name)) as connection:
                require(
                    connection.execute(
                        "SELECT accepted_version_id FROM field.surveys WHERE id=%s",
                        (assignment["surveyId"],),
                    ).fetchone()[0]
                    is None,
                    "no professional acceptance",
                )
                # Synthetic administrator fixture models withdrawal of the current registry grant.
                connection.execute(
                    "UPDATE iam.grants SET current_version_id=NULL WHERE user_id=%s",
                    (data["actors"][3],),
                )
            call("GET", operation_route, 403)
            call("POST", "/submissions", 403, json=payload)
        report = {
            "database": name,
            "passed": True,
            "checks": "live MFA/introspection, scoped HTTP, actual Ed25519, "
            "encrypted versioned S3, real ClamAV, chunk replay, durable receipts, "
            "conflicts, deltas and current grant denial",
            "limitation": "synthetic institutional profile; no native/device or legal acceptance",
        }
        db.private_file(
            dev.RUNTIME / ("field-validation-" + secrets.token_hex(8) + ".json"),
            json.dumps(report),
        )
        print(json.dumps(report))
    finally:
        if server:
            server.should_exit = True
        if thread:
            thread.join(timeout=10)
            require(not thread.is_alive(), "field API stopped")
        if users:
            db.private_file(
                dev.RUNTIME / ("field-users-" + secrets.token_hex(8) + ".json"),
                json.dumps(users),
            )
        admin.close()
        verifier.close()
