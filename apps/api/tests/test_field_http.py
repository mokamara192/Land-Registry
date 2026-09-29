"""HTTP bounds and dependency failure disclosure, independent of database fixtures."""

from conftest import token_for
from fastapi.testclient import TestClient
from test_api import TestDatabase

from app.main import create_app


def test_field_bounds_and_anonymous_access(settings, verifier):
    with TestClient(create_app(settings, database=TestDatabase(), verifier=verifier)) as client:
        assert client.get("/api/v1/field/assignments").status_code == 401
        upload = "/api/v1/field/uploads/00000000-0000-0000-0000-000000000001/chunks/0"
        assert client.put(upload, content=b"x" * 262145).status_code == 413
        assert client.post("/api/v1/field/submissions", content=b"x" * 2097153).status_code == 413
        assert client.post("/api/v1/field/devices/enroll", content=b"x" * 16385).status_code == 413


def test_provider_failure_is_retryable_without_private_disclosure(settings, verifier, signing_key):
    class UnavailableStorage:
        def execute(self, *args):
            raise OSError("private-bucket-credential-and-path")

    app = create_app(settings, database=TestDatabase(), verifier=verifier)
    with TestClient(app) as client:
        app.state.field = UnavailableStorage()
        response = client.get(
            "/api/v1/field/assignments",
            headers={"Authorization": "Bearer " + token_for(signing_key)},
        )
        assert response.status_code == 503
        assert "private-bucket" not in response.text
        assert response.headers["cache-control"] == "no-store"
