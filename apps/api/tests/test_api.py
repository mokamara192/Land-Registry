import logging

import pytest
from conftest import token_for
from fastapi.testclient import TestClient

from app.core.errors import unavailable
from app.core.observability import logger
from app.main import create_app


class TestDatabase:
    __test__ = False
    failure = False

    def ready(self):
        if self.failure:
            raise unavailable()

    def principal(self, identity, permission=None):
        raise RuntimeError("private-password-and-case-data")

    def close(self):
        pass


def test_health_openapi_errors_and_no_private_logging(settings, verifier, signing_key, caplog):
    database = TestDatabase()
    caplog.set_level(logging.INFO, logger="dlrbvp.requests")
    logger.addHandler(caplog.handler)
    with TestClient(create_app(settings, database=database, verifier=verifier)) as client:
        response = client.get("/health/live", headers={"x-correlation-id": "bad-private-input"})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-correlation-id"] == response.json()["correlationId"]
        assert client.get("/health/ready").status_code == 200
        database.failure = True
        assert client.get("/health/ready").status_code == 503
        assert client.get("/api/v1/auth/me").status_code == 401
        spec = client.get("/openapi.json").json()
        assert spec["paths"]["/api/v1/auth/me"]["get"]["security"]
        assert client.get("/api/v1/transfers/private-case").status_code == 404
        response = client.get(
            "/api/v1/auth/me?secret=private-query",
            headers={"Authorization": "Bearer " + token_for(signing_key)},
        )
        assert response.status_code == 500
        assert "private-password" not in response.text
    own_logs = " ".join(r.getMessage() for r in caplog.records if r.name == "dlrbvp.requests")
    logger.removeHandler(caplog.handler)
    assert '"route": "/api/v1/auth/me"' in own_logs
    for private in (
        "private-password",
        "private-query",
        "private-case",
        "bad-private-input",
        "Bearer",
    ):
        assert private not in own_logs


@pytest.mark.parametrize(
    "changes",
    [
        {"environment": "production"},
        {"database_url": "postgresql+psycopg://postgres@localhost/db"},
        {"oidc_jwks_url": "https://evil.example/certs"},
        {"oidc_issuer": "http://external.example"},
        {"allowed_hosts": ["*"]},
    ],
)
def test_unsafe_configuration_rejected(settings, changes):
    with pytest.raises(ValueError):
        type(settings)(**(settings.model_dump() | changes))


def test_identity_body_limit_before_authentication(settings, verifier):
    with TestClient(create_app(settings, database=TestDatabase(), verifier=verifier)) as client:
        response = client.post("/api/v1/identity/change-requests", content=b"x" * 16385)
        assert response.status_code == 413
        assert response.json()["correlationId"] == response.headers["x-correlation-id"]
        assert "x" * 100 not in response.text
