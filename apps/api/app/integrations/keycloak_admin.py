"""Least-privilege Keycloak user administration for the API (PR2-M1, ADR-0018).

The API authenticates to Keycloak as the confidential service-account client
`sl-dlrbvp-admin-service` (client-credentials grant). The provisioner gives that
service account only the `realm-management` roles needed to view and manage users.
Its secret is an environment variable; it is never logged, returned or sent to a
browser or mobile client.

Only the operations the administration endpoints need exist here, and role changes
are limited to the six application roles: this client cannot touch realm-management
roles, clients or realm settings, whatever it is asked.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.errors import DependencyUnavailableError
from app.core.logging import get_logger
from app.services.authorization import APPLICATION_ROLES

logger = get_logger(__name__)

TIMEOUT_SECONDS = 8.0


class KeycloakAdminUnavailable(DependencyUnavailableError):
    """Keycloak administration is not configured or did not answer."""

    code = "identity_admin_unavailable"
    safe_message = "Identity administration is unavailable right now."


@dataclass(frozen=True, slots=True)
class KeycloakUser:
    id: str
    username: str
    first_name: str | None
    last_name: str | None
    enabled: bool

    @property
    def display_name(self) -> str | None:
        name = " ".join(p for p in (self.first_name, self.last_name) if p)
        return name or None


class KeycloakAdminClient:
    """Async client for the subset of the Keycloak admin REST API the API needs."""

    def __init__(self, settings: Settings) -> None:
        self._base = settings.keycloak_internal_url.rstrip("/")
        self._realm = settings.keycloak_realm
        self._client_id = settings.keycloak_admin_service_client_id
        self._secret = settings.keycloak_admin_service_client_secret.get_secret_value()
        self._token: str | None = None
        self._token_expires = 0.0

    @property
    def configured(self) -> bool:
        return bool(self._client_id and self._secret)

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        if self._token is not None and time.monotonic() < self._token_expires:
            return self._token
        response = await client.post(
            f"{self._base}/realms/{self._realm}/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._secret,
            },
        )
        if response.status_code != 200:
            # Status only: a failed token response can echo parameters.
            logger.warning("keycloak_admin_token_failed", status=response.status_code)
            raise KeycloakAdminUnavailable()
        payload = response.json()
        self._token = str(payload["access_token"])
        self._token_expires = time.monotonic() + max(30, int(payload.get("expires_in", 60)) - 30)
        return self._token

    async def _call(
        self, method: str, path: str, *, json: Any = None, params: dict[str, str] | None = None
    ) -> httpx.Response:
        if not self.configured:
            raise KeycloakAdminUnavailable("Identity administration is not configured.")
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                token = await self._access_token(client)
                return await client.request(
                    method,
                    f"{self._base}/admin/realms/{self._realm}{path}",
                    headers={"Authorization": f"Bearer {token}"},
                    json=json,
                    params=params,
                )
        except httpx.HTTPError as exc:
            logger.warning("keycloak_admin_unreachable", exception_type=type(exc).__name__)
            raise KeycloakAdminUnavailable() from None

    @staticmethod
    def _expect(response: httpx.Response, *ok: int) -> None:
        if response.status_code not in ok:
            logger.warning("keycloak_admin_refused", status=response.status_code)
            raise KeycloakAdminUnavailable()

    @staticmethod
    def _user(payload: dict[str, Any]) -> KeycloakUser:
        return KeycloakUser(
            id=str(payload["id"]),
            username=str(payload.get("username") or ""),
            first_name=payload.get("firstName"),
            last_name=payload.get("lastName"),
            enabled=bool(payload.get("enabled")),
        )

    async def find_user(self, username: str) -> KeycloakUser | None:
        response = await self._call("GET", "/users", params={"username": username, "exact": "true"})
        self._expect(response, 200)
        for candidate in response.json():
            if candidate.get("username") == username:
                return self._user(candidate)
        return None

    async def get_user(self, user_id: str) -> KeycloakUser | None:
        response = await self._call("GET", f"/users/{quote(user_id, safe='')}")
        if response.status_code == 404:
            return None
        self._expect(response, 200)
        return self._user(response.json())

    async def application_roles(self, user_id: str) -> set[str]:
        """The user's directly assigned realm roles, limited to the six application roles."""
        response = await self._call("GET", f"/users/{quote(user_id, safe='')}/role-mappings/realm")
        self._expect(response, 200)
        return {str(r["name"]) for r in response.json() if r.get("name") in APPLICATION_ROLES}

    async def _role_representation(self, role: str) -> dict[str, Any]:
        if role not in APPLICATION_ROLES:
            raise ValueError("only the six application roles can be administered")
        response = await self._call("GET", f"/roles/{quote(role, safe='')}")
        self._expect(response, 200)
        body = response.json()
        return {"id": body["id"], "name": body["name"]}

    async def assign_role(self, user_id: str, role: str) -> None:
        representation = await self._role_representation(role)
        response = await self._call(
            "POST", f"/users/{quote(user_id, safe='')}/role-mappings/realm", json=[representation]
        )
        self._expect(response, 200, 204)

    async def remove_role(self, user_id: str, role: str) -> None:
        representation = await self._role_representation(role)
        response = await self._call(
            "DELETE", f"/users/{quote(user_id, safe='')}/role-mappings/realm", json=[representation]
        )
        self._expect(response, 200, 204)

    async def set_enabled(self, user_id: str, enabled: bool) -> None:
        # Read-modify-write of the full representation: a partial PUT can be rejected
        # or drop attributes under Keycloak's declarative user profile.
        current = await self._call("GET", f"/users/{quote(user_id, safe='')}")
        self._expect(current, 200)
        representation = current.json()
        representation["enabled"] = enabled
        response = await self._call("PUT", f"/users/{quote(user_id, safe='')}", json=representation)
        self._expect(response, 200, 204)

    async def logout(self, user_id: str) -> None:
        """End the user's Keycloak sessions (refresh tokens stop working)."""
        response = await self._call("POST", f"/users/{quote(user_id, safe='')}/logout")
        self._expect(response, 200, 204)


_client: KeycloakAdminClient | None = None


def get_keycloak_admin(settings: Settings) -> KeycloakAdminClient:
    """Process-wide client (it caches its service-account token)."""
    global _client
    if _client is None:
        _client = KeycloakAdminClient(settings)
    return _client
