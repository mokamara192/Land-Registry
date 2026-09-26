"""Fixed-origin RS256 access tokens; claims never become database permissions."""

import json
import threading
import time
from dataclasses import dataclass

import httpx
import jwt

from app.core.config import Settings
from app.core.errors import unauthenticated, unavailable


@dataclass(frozen=True)
class Identity:
    issuer: str
    subject: str
    session_id: str = ""
    auth_time: int = 0
    methods: tuple[str, ...] = ()
    assurance_at: int = 0


class TokenVerifier:
    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self.client = client or httpx.Client(timeout=5, follow_redirects=False, trust_env=False)
        self.keys: dict = {}
        self.expires = 0.0
        self.next_refresh = 0.0
        self.lock = threading.Lock()
        self.introspection_secret = (
            settings.oidc_client_secret_file.read_text(encoding="utf-8").strip()
            if settings.oidc_introspection_required
            else None
        )

    def close(self):
        self.client.close()

    def _introspect(self, token: str, claims: dict) -> Identity:
        if claims.get("azp") not in self.settings.oidc_allowed_clients:
            raise unauthenticated()
        if not isinstance(claims.get("sid"), str) or not claims["sid"]:
            raise unauthenticated()
        try:
            with self.client.stream(
                "POST",
                self.settings.oidc_issuer.rstrip("/") + "/protocol/openid-connect/token/introspect",
                auth=(self.settings.oidc_client_id, self.introspection_secret),
                data={"token": token, "token_type_hint": "access_token"},
            ) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes(chunk_size=16384):
                    body.extend(chunk)
                    if len(body) > 65536:
                        raise ValueError("Introspection size limit")
            result = json.loads(body)
            if not isinstance(result, dict):
                raise ValueError("Malformed introspection")
        except (httpx.HTTPError, ValueError, TypeError) as error:
            raise unavailable() from error
        if (
            result.get("active") is not True
            or result.get("sub") != claims["sub"]
            or result.get("client_id") != claims["azp"]
            or result.get("exp") != claims["exp"]
        ):
            raise unauthenticated()
        methods = claims.get("amr", [])
        auth_time = claims.get("auth_time", 0)
        if (
            not isinstance(methods, list)
            or len(methods) > 8
            or any(not isinstance(method, str) or len(method) > 64 for method in methods)
            or type(auth_time) is not int
            or auth_time > int(time.time())
        ):
            raise unauthenticated()
        return Identity(
            claims["iss"], claims["sub"], claims["sid"], auth_time, tuple(methods), int(time.time())
        )

    def _key(self, kid: str):
        with self.lock:
            now = time.monotonic()
            if now < self.expires and kid in self.keys:
                return self.keys[kid]
            if now < self.next_refresh:
                if now >= self.expires:
                    raise unavailable()
                raise unauthenticated()
            self.next_refresh = now + 5
            try:
                with self.client.stream("GET", self.settings.oidc_jwks_url) as response:
                    response.raise_for_status()
                    body = bytearray()
                    for chunk in response.iter_bytes(chunk_size=16384):
                        body.extend(chunk)
                        if len(body) > 65536:
                            raise ValueError("JWKS size limit")
                entries = json.loads(body)["keys"]
                if not isinstance(entries, list) or not 1 <= len(entries) <= 32:
                    raise ValueError("JWKS key count")
                keys = {}
                for entry in entries:
                    if not isinstance(entry, dict):
                        raise ValueError("Malformed JWKS entry")
                    if (
                        entry.get("kty") != "RSA"
                        or entry.get("use", "sig") != "sig"
                        or entry.get("alg", "RS256") != "RS256"
                        or "verify" not in entry.get("key_ops", ["verify"])
                    ):
                        continue
                    key_id = entry.get("kid")
                    if not isinstance(key_id, str) or not 1 <= len(key_id) <= 128 or key_id in keys:
                        raise ValueError("Ambiguous key ID")
                    key = jwt.PyJWK.from_dict(entry, algorithm="RS256").key
                    if key.key_size < 2048:
                        raise ValueError("RSA key too small")
                    keys[key_id] = key
                if not keys:
                    raise ValueError("No supported signing keys")
                self.keys, self.expires = keys, now + self.settings.jwks_ttl_seconds
            except (httpx.HTTPError, ValueError, KeyError, TypeError, jwt.PyJWTError) as error:
                raise unavailable() from error
            if kid not in self.keys:
                raise unauthenticated()
            return self.keys[kid]

    def verify(self, token: str) -> Identity:
        if len(token) > 16384:
            raise unauthenticated()
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (
                header.get("alg") != "RS256"
                or header.get("typ") not in {"JWT", "at+jwt"}
                or not isinstance(kid, str)
                or not 1 <= len(kid) <= 128
                or any(name in header for name in ("jku", "jwk", "x5u", "crit"))
            ):
                raise unauthenticated()
            claims = jwt.decode(
                token,
                self._key(kid),
                algorithms=["RS256"],
                issuer=self.settings.oidc_issuer,
                audience=self.settings.oidc_audience,
                options={"require": ["iss", "sub", "aud", "exp", "iat", "typ"]},
            )
            if (
                claims["typ"] != "Bearer"
                or not isinstance(claims["sub"], str)
                or not 1 <= len(claims["sub"]) <= 255
                or type(claims["exp"]) is not int
                or type(claims["iat"]) is not int
                or claims["exp"] <= claims["iat"]
            ):
                raise unauthenticated()
            if self.settings.oidc_introspection_required:
                return self._introspect(token, claims)
            return Identity(claims["iss"], claims["sub"])
        except (jwt.PyJWTError, ValueError, TypeError) as error:
            raise unauthenticated() from error
