"""PR1-M10 baseline HTTP security headers on API responses.

No live infrastructure: the TestClient is not used as a context manager, so the
application lifespan (database, object storage, JWKS) does not run.
"""

from __future__ import annotations

import os

import pytest
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

os.environ.setdefault("POSTGRES_PASSWORD", "test-only")
os.environ.setdefault("S3_ACCESS_KEY", "test-only")
os.environ.setdefault("S3_SECRET_KEY", "test-only-secret")

from app.core.middleware import SecurityHeadersMiddleware
from app.main import app

BASELINE = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "cross-origin-opener-policy": "same-origin",
}


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


class TestApiResponses:
    def test_liveness_carries_the_baseline_headers(self, client: TestClient) -> None:
        response = client.get("/health")
        assert response.status_code == 200
        for name, value in BASELINE.items():
            assert response.headers[name] == value, name
        csp = response.headers["content-security-policy"]
        assert "default-src 'none'" in csp and "frame-ancestors 'none'" in csp
        assert "camera=()" in response.headers["permissions-policy"]

    def test_error_envelopes_carry_them_too(self, client: TestClient) -> None:
        response = client.get("/api/v1/me")
        assert response.status_code == 401
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "default-src 'none'" in response.headers["content-security-policy"]
        # The envelope still carries a correlation id and no internals.
        body = response.json()
        assert body["error"]["correlationId"]
        assert "Traceback" not in response.text and "sqlalchemy" not in response.text.lower()

    def test_unknown_routes_are_covered(self, client: TestClient) -> None:
        response = client.get("/api/v1/no-such-route")
        assert response.status_code == 404
        assert response.headers["x-frame-options"] == "DENY"

    def test_authenticated_requests_are_not_cacheable(self, client: TestClient) -> None:
        response = client.get("/api/v1/me", headers={"Authorization": "Bearer not-a-real-token"})
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"

    def test_anonymous_liveness_is_not_forced_to_no_store(self, client: TestClient) -> None:
        assert "cache-control" not in client.get("/health").headers

    def test_docs_get_a_csp_that_lets_swagger_render(self, client: TestClient) -> None:
        csp = client.get("/docs").headers["content-security-policy"]
        assert "https://cdn.jsdelivr.net" in csp and "frame-ancestors 'none'" in csp
        # ...and only the docs: the JSON API keeps the strict policy.
        assert "cdn.jsdelivr.net" not in client.get("/health").headers["content-security-policy"]

    def test_no_hsts_over_plain_http(self, client: TestClient) -> None:
        """PR1 runs plain HTTP locally; HSTS there would be a false claim."""
        assert "strict-transport-security" not in client.get("/health").headers

    def test_hsts_is_sent_when_the_request_is_https(self) -> None:
        https = TestClient(app, base_url="https://testserver")
        assert "max-age=" in https.get("/health").headers["strict-transport-security"]


class TestErrorSanitisation:
    """PR1-M10 §51: an unexpected failure never reaches the client verbatim."""

    def test_unhandled_exception_returns_only_the_envelope(self) -> None:
        from app.core.errors import register_exception_handlers
        from app.core.middleware import CorrelationIdMiddleware

        mini = FastAPI()
        mini.add_middleware(SecurityHeadersMiddleware)
        mini.add_middleware(CorrelationIdMiddleware)
        register_exception_handlers(mini)

        @mini.get("/boom")
        def boom() -> None:
            raise RuntimeError(
                "SELECT password FROM users; /app/app/services/x.py postgresql://u:p@db/x"
            )

        response = TestClient(mini, raise_server_exceptions=False).get("/boom")
        assert response.status_code == 500
        assert response.json() == {
            "error": {
                "code": "internal_error",
                "message": "An unexpected error occurred.",
                "correlationId": response.json()["error"]["correlationId"],
            }
        }
        for leaked in ("SELECT", "password", "/app/", "postgresql://", "Traceback"):
            assert leaked not in response.text, leaked


class TestDoesNotOverride:
    def test_route_headers_win(self) -> None:
        mini = FastAPI()
        mini.add_middleware(SecurityHeadersMiddleware)

        @mini.get("/pdf")
        def pdf() -> JSONResponse:
            return JSONResponse(
                {"ok": True},
                headers={"Cache-Control": "private, max-age=5", "Referrer-Policy": "same-origin"},
            )

        response = TestClient(mini).get("/pdf", headers={"Authorization": "Bearer x"})
        assert response.headers["cache-control"] == "private, max-age=5"
        assert response.headers["referrer-policy"] == "same-origin"
        assert response.headers["x-content-type-options"] == "nosniff"


class TestConcurrentCertificateRendering:
    """PR1-M10 defect: concurrent WeasyPrint renders segfaulted the interpreter.

    Rendering is serialised per process (`certificate_render._RENDER_LOCK`); several
    threads rendering at once must all get valid, identical PDFs and never overlap
    inside the native renderer.
    """

    def test_parallel_renders_are_serialised_and_valid(self, monkeypatch) -> None:  # type: ignore[no-untyped-def]
        import threading
        from concurrent.futures import ThreadPoolExecutor

        from app.blockchain import certificate_canonical as cc
        from app.services import certificate_render as render

        from tests.test_m8_certificate_unit import facts

        snapshot = cc.build_snapshot(facts()).snapshot
        real_render_html = render.render_html
        active = 0
        overlaps = 0
        guard = threading.Lock()

        def counting_render_html(s):  # type: ignore[no-untyped-def]
            nonlocal active, overlaps
            with guard:
                active += 1
                overlaps += active > 1
            try:
                return real_render_html(s)
            finally:
                with guard:
                    active -= 1

        # render_html runs inside the lock, so it observes any overlap of renders.
        monkeypatch.setattr(render, "render_html", counting_render_html)
        with ThreadPoolExecutor(max_workers=4) as pool:
            pdfs = list(pool.map(lambda _: render.render_pdf(snapshot), range(6)))
        assert overlaps == 0
        assert all(p.startswith(b"%PDF-") for p in pdfs)
        assert isinstance(render._RENDER_LOCK, type(threading.Lock()))
