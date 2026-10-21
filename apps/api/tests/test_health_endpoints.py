"""Health endpoint tests.

These exercise the endpoints that do not require live infrastructure. The
TestClient is deliberately NOT used as a context manager, so the application
lifespan (which connects to the database and object storage) does not run.
Readiness against real dependencies is verified by the stack health check in
infrastructure/scripts/health-check.ps1.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

# Settings are read at import time, so provide placeholders before importing.
os.environ.setdefault("POSTGRES_PASSWORD", "test-only")
os.environ.setdefault("S3_ACCESS_KEY", "test-only")
os.environ.setdefault("S3_SECRET_KEY", "test-only-secret")

from app import __version__
from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestLiveness:
    def test_returns_200_and_alive(self, client: TestClient) -> None:
        response = client.get("/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "alive"
        assert body["version"] == __version__

    def test_declares_prototype_status(self, client: TestClient) -> None:
        """Every surface must self-identify as a prototype."""
        assert client.get("/health").json()["prototype"] is True

    def test_echoes_a_correlation_id(self, client: TestClient) -> None:
        response = client.get("/health")
        assert response.headers.get("X-Correlation-Id")

    def test_reuses_a_safe_client_correlation_id(self, client: TestClient) -> None:
        response = client.get("/health", headers={"X-Correlation-Id": "demo-run-01"})
        assert response.headers["X-Correlation-Id"] == "demo-run-01"

    def test_rejects_an_unsafe_client_correlation_id(self, client: TestClient) -> None:
        """A header value reaching the logs must not carry injected content."""
        response = client.get("/health", headers={"X-Correlation-Id": "bad value; drop table"})
        assert response.headers["X-Correlation-Id"] != "bad value; drop table"


class TestPrototypeInfo:
    def test_reports_the_disclaimer(self, client: TestClient) -> None:
        body = client.get("/api/v1/prototype-info").json()
        assert "NOT A LEGALLY BINDING LAND TITLE" in body["disclaimer"]

    def test_reports_the_prototype_issuing_authority(self, client: TestClient) -> None:
        body = client.get("/api/v1/prototype-info").json()
        assert body["issuingAuthority"] == "SL-DLRBVP Prototype Registry Authority"

    def test_reports_the_corrected_measurement_crs(self, client: TestClient) -> None:
        """PR1 measures in EPSG:32628 (UTM 28N), not 32629."""
        body = client.get("/api/v1/prototype-info").json()
        assert body["gisStorageSrid"] == 4326
        assert body["gisMeasurementSrid"] == 32628
        assert "ADR-0009" in body["gisMeasurementNote"]

    def test_reports_masked_owner_name_policy(self, client: TestClient) -> None:
        body = client.get("/api/v1/prototype-info").json()
        assert body["publicOwnerNameDisclosure"] == "MASKED"

    def test_does_not_leak_credentials(self, client: TestClient) -> None:
        raw = client.get("/api/v1/prototype-info").text.lower()
        for forbidden in ("password", "secret", "postgresql://", "access_key"):
            assert forbidden not in raw


class TestErrorEnvelope:
    def test_unknown_route_uses_the_error_envelope(self, client: TestClient) -> None:
        response = client.get("/api/v1/does-not-exist")
        assert response.status_code == 404
        error = response.json()["error"]
        assert error["code"] == "not_found"
        assert error["correlationId"]

    def test_method_not_allowed_is_sanitised(self, client: TestClient) -> None:
        response = client.post("/health")
        assert response.status_code == 405
        assert response.json()["error"]["code"] == "method_not_allowed"


class TestOpenApi:
    def test_schema_is_generated(self, client: TestClient) -> None:
        schema = client.get("/openapi.json").json()
        assert "/health" in schema["paths"]
        assert "/health/ready" in schema["paths"]

    def test_description_carries_the_prototype_warning(self, client: TestClient) -> None:
        schema = client.get("/openapi.json").json()
        assert "PROTOTYPE" in schema["info"]["description"]
