import importlib.util
import json
import os
import time
from pathlib import Path
from uuid import uuid4

import httpx
import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from psycopg import sql

from app.core.config import Settings
from app.modules.identity.tokens import TokenVerifier

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def settings(tmp_path):
    key = tmp_path / "context-key"
    key.write_text("ab" * 32)
    return Settings(
        oidc_introspection_required=False,
        environment="test",
        database_url="postgresql+psycopg://dlrbvp_api:unused@localhost/test",
        context_key_id="test",
        context_key_file=key,
        oidc_issuer="https://issuer.example/realm",
        oidc_jwks_url="https://issuer.example/realm/certs",
        oidc_audience="api",
    )


@pytest.fixture
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def token_for(key, **overrides):
    now = int(time.time())
    claims = dict(
        iss="https://issuer.example/realm",
        sub="synthetic",
        aud="api",
        iat=now,
        exp=now + 120,
        typ="Bearer",
    )
    claims.update(overrides)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key", "typ": "JWT"})


def jwk(key, kid="test-key"):
    return dict(
        json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key())),
        kid=kid,
        use="sig",
        alg="RS256",
    )


@pytest.fixture
def verifier(settings, signing_key):
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"keys": [jwk(signing_key)]})
    )
    value = TokenVerifier(settings, httpx.Client(transport=transport))
    yield value
    value.close()


@pytest.fixture(scope="session")
def dev():
    if not os.environ.get("DLRBVP_TEST_DATABASE"):
        pytest.skip("Use database/dev.py test for isolated PostgreSQL integration tests")
    spec = importlib.util.spec_from_file_location(
        "database_dev", ROOT / "infrastructure/development/database/dev.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def admin(dev):
    with psycopg.connect(
        **dev.connection_options(os.environ["DLRBVP_TEST_DATABASE"])
    ) as connection:
        yield connection


@pytest.fixture
def runtime_settings(dev, settings):
    return settings.model_copy(
        update=dict(
            database_url=type(settings.database_url)(
                dev.database_url(os.environ["DLRBVP_TEST_DATABASE"], "dlrbvp_api")
            ),
            context_key_id="dev-v1",
            context_key_file=dev.RUNTIME / "context-key",
        )
    )


def insert(connection, table, **values):
    connection.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(*table.split(".")),
            sql.SQL(",").join(map(sql.Identifier, values)),
            sql.SQL(",").join(sql.Placeholder() for _ in values),
        ),
        list(values.values()),
    )


@pytest.fixture
def seeded(admin):
    ids = {
        name: uuid4()
        for name in (
            "user",
            "other",
            "document",
            "version",
            "manifest",
            "policy",
            "permission",
            "grant",
            "grant_version",
        )
    }
    for name in ("user", "other"):
        insert(
            admin,
            "iam.users",
            id=ids[name],
            issuer="https://issuer.example/realm",
            subject=str(ids[name]),
            principal_kind="SERVICE",
            state="ACTIVE",
            authorization_version=1,
        )
    insert(
        admin,
        "evidence.documents",
        id=ids["document"],
        classification="PRIVATE",
        created_by=ids["user"],
    )
    insert(
        admin,
        "evidence.document_versions",
        id=ids["version"],
        document_id=ids["document"],
        revision=1,
        provider_code="synthetic",
        bucket_ref="synthetic",
        object_key=str(ids["version"]),
        object_version="1",
        byte_length=1,
        media_type="application/json",
        sha256=b"x" * 32,
        encryption_key_ref="synthetic",
        finalized_by=ids["user"],
    )
    insert(
        admin,
        "evidence.manifests",
        id=ids["manifest"],
        manifest_document_version_id=ids["version"],
        schema_code="synthetic",
        canonicalization_code="synthetic",
        sha256=b"x" * 32,
        created_by=ids["user"],
    )
    insert(
        admin,
        "evidence.manifest_items",
        manifest_id=ids["manifest"],
        ordinal=1,
        document_version_id=ids["version"],
        purpose_code="synthetic",
    )
    admin.execute("SELECT foundation.seal_collection('manifest_items',%s)", (ids["manifest"],))
    insert(
        admin,
        "workflow.policy_versions",
        id=ids["policy"],
        code=str(ids["policy"]),
        revision=1,
        private_manifest_id=ids["manifest"],
        validation_status="SYNTHETIC_ONLY",
        recorded_by=ids["user"],
    )
    admin.execute(
        "INSERT INTO workflow.policy_activations(id,policy_version_id,state,effective_at,"
        "approved_by,approval_manifest_id,sequence) "
        "VALUES(%s,%s,'ENABLED',clock_timestamp()-interval '1 hour',%s,%s,1)",
        (uuid4(), ids["policy"], ids["user"], ids["manifest"]),
    )
    # A shared technical permission definition, never a legal power.
    row = admin.execute("SELECT id FROM iam.permissions WHERE code='system.health.read'").fetchone()
    if row:
        ids["permission"] = row[0]
    else:
        insert(
            admin,
            "iam.permissions",
            id=ids["permission"],
            code="system.health.read",
            description="Synthetic technical health",
        )
    insert(admin, "iam.grants", id=ids["grant"], user_id=ids["user"], lock_version=1)
    admin.execute(
        "INSERT INTO iam.grant_versions(id,grant_id,revision,permission_id,scope_kind,state,"
        "valid_from,valid_until,approved_by,policy_version_id) "
        "VALUES(%s,%s,1,%s,'ADMINISTRATION','ACTIVE',clock_timestamp()-interval '1 hour',"
        "clock_timestamp()+interval '1 hour',%s,%s)",
        (ids["grant_version"], ids["grant"], ids["permission"], ids["user"], ids["policy"]),
    )
    admin.execute(
        "UPDATE iam.grants SET current_version_id=%s WHERE id=%s",
        (ids["grant_version"], ids["grant"]),
    )
    admin.commit()
    return ids
