"""Minimal Keycloak Admin REST client.

Standard library only, deliberately: the provisioner must run in a plain
`python:*-slim` container with no dependency installation, so provisioning never
depends on a working package registry.

Security notes:
  - Nothing in this module ever logs a secret, a password or a token.
  - `redact()` is used on any value that could carry one.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class KeycloakError(RuntimeError):
    """An admin API call failed."""


def redact(value: str | None) -> str:
    """Render a secret as a non-reversible fingerprint for logs.

    Length plus a short hash is enough to tell "configured" from "changed"
    without ever writing the value down.
    """
    if not value:
        return "<empty>"
    import hashlib

    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]
    return f"<set len={len(value)} sha256:{digest}>"


class KeycloakAdmin:
    """Thin wrapper over the Keycloak Admin REST API."""

    def __init__(self, base_url: str, realm: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.realm = realm
        self._token: str | None = None

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------
    def _request(
        self,
        method: str,
        path: str,
        *,
        body: Any = None,
        form: dict[str, str] | None = None,
        authenticated: bool = True,
        timeout: int = 30,
    ) -> tuple[int, Any]:
        url = f"{self.base_url}{path}"
        data: bytes | None = None
        headers: dict[str, str] = {"Accept": "application/json"}

        if form is not None:
            data = urllib.parse.urlencode(form).encode("utf-8")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        if authenticated:
            if self._token is None:
                raise KeycloakError("Not authenticated. Call authenticate() first.")
            headers["Authorization"] = f"Bearer {self._token}"

        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
                raw = response.read()
                if not raw:
                    return response.status, None
                try:
                    return response.status, json.loads(raw)
                except json.JSONDecodeError:
                    return response.status, raw.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                parsed = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                parsed = raw.decode("utf-8", errors="replace")
            return exc.code, parsed
        except urllib.error.URLError as exc:
            raise KeycloakError(f"Cannot reach Keycloak at {self.base_url}: {exc.reason}") from exc

    # ------------------------------------------------------------------
    # Authentication
    # ------------------------------------------------------------------
    def authenticate(self, username: str, password: str, *, attempts: int = 60) -> None:
        """Obtain an admin token from the master realm, waiting for startup."""
        last_detail = ""
        for attempt in range(1, attempts + 1):
            try:
                status, payload = self._request(
                    "POST",
                    "/realms/master/protocol/openid-connect/token",
                    form={
                        "grant_type": "password",
                        "client_id": "admin-cli",
                        "username": username,
                        "password": password,
                    },
                    authenticated=False,
                    timeout=15,
                )
            except KeycloakError as exc:
                last_detail = str(exc)
                status, payload = 0, None

            if status == 200 and isinstance(payload, dict):
                self._token = str(payload["access_token"])
                return

            # Report only the status, never the response body: a failed token
            # request can echo back parameters.
            last_detail = last_detail or f"HTTP {status}"
            if attempt < attempts:
                time.sleep(3)

        raise KeycloakError(
            f"Could not authenticate to the Keycloak admin API after {attempts} attempts "
            f"({last_detail})."
        )

    # ------------------------------------------------------------------
    # Realm
    # ------------------------------------------------------------------
    def realm_exists(self) -> bool:
        status, _ = self._request("GET", f"/admin/realms/{self.realm}")
        return status == 200

    def get_realm(self) -> dict[str, Any]:
        status, payload = self._request("GET", f"/admin/realms/{self.realm}")
        if status != 200 or not isinstance(payload, dict):
            raise KeycloakError(f"Realm '{self.realm}' not found (HTTP {status}).")
        return payload

    def update_realm(self, changes: dict[str, Any]) -> None:
        """Partial realm update. Keycloak ignores absent fields on a realm PUT."""
        status, payload = self._request(
            "PUT", f"/admin/realms/{self.realm}", body={"realm": self.realm, **changes}
        )
        if status not in (200, 204):
            raise KeycloakError(f"Could not update realm '{self.realm}' (HTTP {status}): {payload}")

    def server_login_themes(self) -> set[str]:
        """Names of the login themes this Keycloak server has loaded."""
        status, payload = self._request("GET", "/admin/serverinfo")
        if status != 200 or not isinstance(payload, dict):
            raise KeycloakError(f"Could not read server info (HTTP {status}).")
        themes = (payload.get("themes") or {}).get("login") or []
        return {str(theme.get("name")) for theme in themes if isinstance(theme, dict)}

    def realm_default_client_scopes(self) -> list[dict[str, Any]]:
        """Scopes attached to NEWLY CREATED clients.

        Distinct from the scopes attached to an existing client. M2 acceptance
        depends on the latter; this is read only to report the difference.
        """
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/default-default-client-scopes"
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    # ------------------------------------------------------------------
    # Roles
    # ------------------------------------------------------------------
    def realm_roles(self) -> list[dict[str, Any]]:
        status, payload = self._request("GET", f"/admin/realms/{self.realm}/roles?max=200")
        if status != 200 or not isinstance(payload, list):
            raise KeycloakError(f"Could not list realm roles (HTTP {status}).")
        return payload

    def realm_role(self, name: str) -> dict[str, Any] | None:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/roles/{urllib.parse.quote(name)}"
        )
        if status == 200 and isinstance(payload, dict):
            return payload
        return None

    # ------------------------------------------------------------------
    # Client scopes
    # ------------------------------------------------------------------
    def client_scopes(self) -> list[dict[str, Any]]:
        status, payload = self._request("GET", f"/admin/realms/{self.realm}/client-scopes")
        if status != 200 or not isinstance(payload, list):
            raise KeycloakError(f"Could not list client scopes (HTTP {status}).")
        return payload

    # ------------------------------------------------------------------
    # Clients
    # ------------------------------------------------------------------
    def find_client(self, client_id: str) -> dict[str, Any] | None:
        query = urllib.parse.urlencode({"clientId": client_id})
        status, payload = self._request("GET", f"/admin/realms/{self.realm}/clients?{query}")
        if status != 200 or not isinstance(payload, list):
            raise KeycloakError(f"Could not query client '{client_id}' (HTTP {status}).")
        for candidate in payload:
            if candidate.get("clientId") == client_id:
                return candidate
        return None

    def client_uuid(self, client_id: str) -> str:
        client = self.find_client(client_id)
        if client is None:
            raise KeycloakError(f"Client '{client_id}' does not exist in realm '{self.realm}'.")
        return str(client["id"])

    def update_client(self, uuid: str, changes: dict[str, Any]) -> None:
        """Partial update. Keycloak requires the full representation on PUT, so
        the current state is read, merged and written back."""
        status, current = self._request("GET", f"/admin/realms/{self.realm}/clients/{uuid}")
        if status != 200 or not isinstance(current, dict):
            raise KeycloakError(f"Could not read client {uuid} (HTTP {status}).")
        merged = {**current, **changes}
        status, payload = self._request(
            "PUT", f"/admin/realms/{self.realm}/clients/{uuid}", body=merged
        )
        if status not in (200, 204):
            raise KeycloakError(f"Could not update client {uuid} (HTTP {status}): {payload}")

    def client_default_scopes(self, uuid: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/clients/{uuid}/default-client-scopes"
        )
        if status != 200 or not isinstance(payload, list):
            raise KeycloakError(f"Could not read default client scopes for {uuid} (HTTP {status}).")
        return payload

    def client_optional_scopes(self, uuid: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/clients/{uuid}/optional-client-scopes"
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    def attach_default_scope(self, uuid: str, scope_id: str) -> None:
        status, payload = self._request(
            "PUT",
            f"/admin/realms/{self.realm}/clients/{uuid}/default-client-scopes/{scope_id}",
        )
        if status not in (200, 204):
            raise KeycloakError(
                f"Could not attach client scope {scope_id} to client {uuid} "
                f"(HTTP {status}): {payload}"
            )

    def detach_optional_scope(self, uuid: str, scope_id: str) -> None:
        self._request(
            "DELETE",
            f"/admin/realms/{self.realm}/clients/{uuid}/optional-client-scopes/{scope_id}",
        )

    # ------------------------------------------------------------------
    # Role scope mappings (least privilege, instead of fullScopeAllowed)
    # ------------------------------------------------------------------
    def client_realm_scope_mappings(self, uuid: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/clients/{uuid}/scope-mappings/realm"
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    def add_client_realm_scope_mappings(self, uuid: str, roles: list[dict[str, Any]]) -> None:
        if not roles:
            return
        status, payload = self._request(
            "POST",
            f"/admin/realms/{self.realm}/clients/{uuid}/scope-mappings/realm",
            body=roles,
        )
        if status not in (200, 204):
            raise KeycloakError(
                f"Could not add realm role scope mappings to client {uuid} "
                f"(HTTP {status}): {payload}"
            )

    def remove_client_realm_scope_mappings(self, uuid: str, roles: list[dict[str, Any]]) -> None:
        if not roles:
            return
        self._request(
            "DELETE",
            f"/admin/realms/{self.realm}/clients/{uuid}/scope-mappings/realm",
            body=roles,
        )

    # ------------------------------------------------------------------
    # PR2-M1: realm role creation, service-account clients, client roles
    # ------------------------------------------------------------------
    def create_realm_role(self, name: str, description: str) -> None:
        status, payload = self._request(
            "POST",
            f"/admin/realms/{self.realm}/roles",
            body={"name": name, "description": description, "composite": False},
        )
        if status not in (201, 204):
            raise KeycloakError(f"Could not create realm role '{name}' (HTTP {status}): {payload}")

    def create_client(self, representation: dict[str, Any]) -> str:
        status, payload = self._request(
            "POST", f"/admin/realms/{self.realm}/clients", body=representation
        )
        if status not in (201, 204):
            # Never echo the payload: it may carry the representation we sent.
            raise KeycloakError(
                f"Could not create client '{representation.get('clientId')}' (HTTP {status})."
            )
        return self.client_uuid(str(representation["clientId"]))

    def service_account_user(self, uuid: str) -> dict[str, Any]:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/clients/{uuid}/service-account-user"
        )
        if status != 200 or not isinstance(payload, dict):
            raise KeycloakError(f"Client {uuid} has no service-account user (HTTP {status}).")
        return payload

    def client_roles(self, uuid: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/clients/{uuid}/roles?max=500"
        )
        if status != 200 or not isinstance(payload, list):
            raise KeycloakError(f"Could not list roles of client {uuid} (HTTP {status}).")
        return payload

    def user_client_roles(self, user_id: str, client_uuid: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET",
            f"/admin/realms/{self.realm}/users/{user_id}/role-mappings/clients/{client_uuid}",
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    def add_user_client_roles(
        self, user_id: str, client_uuid: str, roles: list[dict[str, Any]]
    ) -> None:
        if not roles:
            return
        status, payload = self._request(
            "POST",
            f"/admin/realms/{self.realm}/users/{user_id}/role-mappings/clients/{client_uuid}",
            body=roles,
        )
        if status not in (200, 204):
            raise KeycloakError(
                f"Could not assign client roles to user {user_id} (HTTP {status}): {payload}"
            )

    def remove_user_client_roles(
        self, user_id: str, client_uuid: str, roles: list[dict[str, Any]]
    ) -> None:
        if not roles:
            return
        self._request(
            "DELETE",
            f"/admin/realms/{self.realm}/users/{user_id}/role-mappings/clients/{client_uuid}",
            body=roles,
        )

    def client_client_scope_mappings(self, uuid: str, other_uuid: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET",
            f"/admin/realms/{self.realm}/clients/{uuid}/scope-mappings/clients/{other_uuid}",
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    def add_client_client_scope_mappings(
        self, uuid: str, other_uuid: str, roles: list[dict[str, Any]]
    ) -> None:
        if not roles:
            return
        status, payload = self._request(
            "POST",
            f"/admin/realms/{self.realm}/clients/{uuid}/scope-mappings/clients/{other_uuid}",
            body=roles,
        )
        if status not in (200, 204):
            raise KeycloakError(
                f"Could not add client scope mappings to {uuid} (HTTP {status}): {payload}"
            )

    def remove_client_client_scope_mappings(
        self, uuid: str, other_uuid: str, roles: list[dict[str, Any]]
    ) -> None:
        if not roles:
            return
        self._request(
            "DELETE",
            f"/admin/realms/{self.realm}/clients/{uuid}/scope-mappings/clients/{other_uuid}",
            body=roles,
        )

    def client_credentials_grant(self, client_id: str, client_secret: str) -> tuple[int, Any]:
        """Obtain a service-account token. Used only to verify provisioning."""
        return self._request(
            "POST",
            f"/realms/{self.realm}/protocol/openid-connect/token",
            form={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            authenticated=False,
        )

    def get_as(self, token: str, path: str) -> int:
        """GET an admin path with another token; returns only the status (verification)."""
        saved = self._token
        self._token = token
        try:
            status, _ = self._request("GET", f"/admin/realms/{self.realm}{path}")
        finally:
            self._token = saved
        return status

    # ------------------------------------------------------------------
    # Scope evaluation (diagnostic)
    # ------------------------------------------------------------------
    def evaluate_granted_realm_roles(self, uuid: str, scope: str) -> list[dict[str, Any]]:
        """Realm roles Keycloak would actually grant for a given requested scope.

        Reports effective configuration rather than declared configuration,
        which is the more trustworthy signal.

        Note the path: the role container ID is part of the URL, and for realm
        roles the container is the realm itself. Omitting it returns an empty
        list rather than an error, which makes a correct configuration look
        broken.
        """
        query = urllib.parse.urlencode({"scope": scope})
        status, payload = self._request(
            "GET",
            f"/admin/realms/{self.realm}/clients/{uuid}"
            f"/evaluate-scopes/scope-mappings/{self.realm}/granted?{query}",
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    def evaluate_protocol_mappers(self, uuid: str, scope: str) -> list[dict[str, Any]]:
        """Protocol mappers that would be applied for a given requested scope.

        Each entry is a ProtocolMapperEvaluationRepresentation, whose name field
        is `mapperName` (not `name`).
        """
        query = urllib.parse.urlencode({"scope": scope})
        status, payload = self._request(
            "GET",
            f"/admin/realms/{self.realm}/clients/{uuid}/evaluate-scopes/protocol-mappers?{query}",
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    # ------------------------------------------------------------------
    # Users
    # ------------------------------------------------------------------
    def find_user(self, username: str) -> dict[str, Any] | None:
        query = urllib.parse.urlencode({"username": username, "exact": "true"})
        status, payload = self._request("GET", f"/admin/realms/{self.realm}/users?{query}")
        if status != 200 or not isinstance(payload, list):
            raise KeycloakError(f"Could not query user '{username}' (HTTP {status}).")
        for candidate in payload:
            if candidate.get("username") == username:
                return candidate
        return None

    def create_user(self, representation: dict[str, Any]) -> str:
        status, payload = self._request(
            "POST", f"/admin/realms/{self.realm}/users", body=representation
        )
        if status not in (201, 204):
            raise KeycloakError(
                f"Could not create user '{representation.get('username')}' "
                f"(HTTP {status}): {payload}"
            )
        user = self.find_user(str(representation["username"]))
        if user is None:
            raise KeycloakError("User was created but cannot be found.")
        return str(user["id"])

    def set_user_password(self, user_id: str, password: str) -> None:
        status, payload = self._request(
            "PUT",
            f"/admin/realms/{self.realm}/users/{user_id}/reset-password",
            body={"type": "password", "value": password, "temporary": False},
        )
        if status not in (200, 204):
            # Never echo the payload: it may contain the value we just sent.
            raise KeycloakError(f"Could not set a password for user {user_id} (HTTP {status}).")

    def user_realm_roles(self, user_id: str) -> list[dict[str, Any]]:
        status, payload = self._request(
            "GET", f"/admin/realms/{self.realm}/users/{user_id}/role-mappings/realm"
        )
        if status != 200 or not isinstance(payload, list):
            return []
        return payload

    def add_user_realm_roles(self, user_id: str, roles: list[dict[str, Any]]) -> None:
        if not roles:
            return
        status, payload = self._request(
            "POST",
            f"/admin/realms/{self.realm}/users/{user_id}/role-mappings/realm",
            body=roles,
        )
        if status not in (200, 204):
            raise KeycloakError(
                f"Could not assign realm roles to user {user_id} (HTTP {status}): {payload}"
            )

    def remove_user_realm_roles(self, user_id: str, roles: list[dict[str, Any]]) -> None:
        if not roles:
            return
        self._request(
            "DELETE",
            f"/admin/realms/{self.realm}/users/{user_id}/role-mappings/realm",
            body=roles,
        )

    # ------------------------------------------------------------------
    # Tokens (verification)
    # ------------------------------------------------------------------
    def password_grant(
        self,
        client_id: str,
        client_secret: str,
        username: str,
        password: str,
        scope: str = "openid profile email",
    ) -> tuple[int, Any]:
        """Obtain a real user token. Used only to verify provisioning."""
        return self._request(
            "POST",
            f"/realms/{self.realm}/protocol/openid-connect/token",
            form={
                "grant_type": "password",
                "client_id": client_id,
                "client_secret": client_secret,
                "username": username,
                "password": password,
                "scope": scope,
            },
            authenticated=False,
        )


def decode_jwt_claims(token: str) -> dict[str, Any]:
    """Read a JWT payload WITHOUT verifying it.

    Only for provisioning diagnostics, where the token was just obtained from
    Keycloak over the local network. Request-time verification is the API's job
    (app/core/security.py) and is always signature-checked.
    """
    import base64

    parts = token.split(".")
    if len(parts) != 3:
        raise KeycloakError("Token is not a JWT.")
    payload = parts[1]
    payload += "=" * (-len(payload) % 4)
    return dict(json.loads(base64.urlsafe_b64decode(payload)))
