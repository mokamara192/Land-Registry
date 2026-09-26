import time

import httpx
import pytest
from conftest import jwk, token_for

from app.core.errors import ServiceError
from app.modules.identity.tokens import TokenVerifier


@pytest.mark.parametrize("active,status", [(True, 200), (False, 401), ("true", 401)])
def test_session_introspection(settings, signing_key, tmp_path, active, status):
    secret = tmp_path / "client-secret"
    secret.write_text("synthetic-secret")
    configured = settings.model_copy(
        update={
            "oidc_introspection_required": True,
            "oidc_client_secret_file": secret,
            "oidc_allowed_clients": ["mobile"],
        }
    )
    now = int(time.time())
    calls = []

    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"keys": [jwk(signing_key)]})
        calls.append(request)
        return httpx.Response(
            200,
            json={"active": active, "sub": "synthetic", "client_id": "mobile", "exp": now + 120},
        )

    verifier = TokenVerifier(configured, httpx.Client(transport=httpx.MockTransport(handler)))
    token = token_for(
        signing_key,
        iat=now,
        exp=now + 120,
        azp="mobile",
        sid="session",
        amr=["pwd", "otp"],
        auth_time=now,
    )
    if status == 200:
        for _ in range(2):
            identity = verifier.verify(token)
            assert identity.methods == ("pwd", "otp") and identity.assurance_at >= now
        assert len(calls) == 2  # Positive session assurance is not cached.
    else:
        with pytest.raises(ServiceError) as error:
            verifier.verify(token)
        assert error.value.status == status
    verifier.close()


@pytest.mark.parametrize(
    "response",
    [httpx.Response(503), httpx.Response(200, json=[]), httpx.Response(200, content=b"x" * 70000)],
)
def test_introspection_fail_closed(settings, signing_key, tmp_path, response):
    secret = tmp_path / "client-secret"
    secret.write_text("synthetic-secret")
    configured = settings.model_copy(
        update={
            "oidc_introspection_required": True,
            "oidc_client_secret_file": secret,
            "oidc_allowed_clients": ["mobile"],
        }
    )
    verifier = TokenVerifier(
        configured,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: (
                    httpx.Response(200, json={"keys": [jwk(signing_key)]})
                    if request.method == "GET"
                    else response
                )
            )
        ),
    )
    with pytest.raises(ServiceError) as error:
        verifier.verify(token_for(signing_key, azp="mobile", sid="session"))
    assert error.value.status == 503
    verifier.close()
