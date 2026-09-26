import time

import httpx
import jwt
import pytest
from conftest import jwk, token_for

from app.core.errors import ServiceError
from app.modules.identity.tokens import TokenVerifier


def test_valid_token_ignores_role_claims(verifier, signing_key):
    identity = verifier.verify(token_for(signing_key, realm_access={"roles": ["administrator"]}))
    assert identity.subject == "synthetic"
    assert not hasattr(identity, "roles")


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "https://evil.example"},
        {"aud": "another-api"},
        {"typ": "ID"},
        {"sub": ""},
        {"exp": 1},
        {"iat": int(time.time()) + 3600},
        {"exp": "9999999999"},
        {"nbf": int(time.time()) + 3600},
    ],
)
def test_invalid_claims(verifier, signing_key, changes):
    with pytest.raises(ServiceError) as error:
        verifier.verify(token_for(signing_key, **changes))
    assert error.value.status == 401


@pytest.mark.parametrize(
    "token",
    [
        "invalid",
        "a" * 17000,
        jwt.encode({"sub": "synthetic"}, "s" * 32, algorithm="HS256", headers={"kid": "test-key"}),
    ],
)
def test_malformed_or_wrong_algorithm(verifier, token):
    with pytest.raises(ServiceError) as error:
        verifier.verify(token)
    assert error.value.status == 401


def test_wrong_signature(verifier):
    from cryptography.hazmat.primitives.asymmetric import rsa

    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(ServiceError) as error:
        verifier.verify(token_for(other))
    assert error.value.status == 401


def test_jwks_outage_is_safe_and_throttled(settings, signing_key):
    calls = []

    def failure(request):
        calls.append(request)
        return httpx.Response(503)

    verifier = TokenVerifier(settings, httpx.Client(transport=httpx.MockTransport(failure)))
    for _ in range(2):
        with pytest.raises(ServiceError) as error:
            verifier.verify(token_for(signing_key))
        assert error.value.status == 503
    assert len(calls) == 1


def test_rotation_and_removed_keys(settings, signing_key):
    current = [jwk(signing_key)]
    verifier = TokenVerifier(
        settings,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={"keys": current})
            )
        ),
    )
    verifier.verify(token_for(signing_key))
    current[:] = [jwk(signing_key, "rotated")]
    verifier.expires = verifier.next_refresh = 0
    token = jwt.encode(
        dict(
            iss=settings.oidc_issuer,
            sub="synthetic",
            aud="api",
            typ="Bearer",
            iat=int(time.time()),
            exp=int(time.time()) + 120,
        ),
        signing_key,
        algorithm="RS256",
        headers={"kid": "rotated"},
    )
    assert verifier.verify(token).subject == "synthetic"
    with pytest.raises(ServiceError) as error:
        verifier.verify(token_for(signing_key))
    assert error.value.status == 401


def test_rejects_token_supplied_jwks(verifier, signing_key):
    token = jwt.encode(
        {},
        signing_key,
        algorithm="RS256",
        headers={"kid": "test-key", "jku": "https://evil.example"},
    )
    with pytest.raises(ServiceError):
        verifier.verify(token)
