"""Deterministic, idempotent Keycloak provisioner for SL-DLRBVP (PR1-M2).

WHY THIS EXISTS
---------------
Realm import creates the realm, roles and clients. It does **not** reliably
produce the client-scope links this platform needs. Rather than compensate in
FastAPI, Next.js or React Native — which would mean inventing role claims the
identity provider never issued — the identity provider is fixed at the source
here.

Treat realm import as *creation*, and this as the explicit *provisioning* step
that follows it. Keycloak is not considered ready until this succeeds.

HOW IT BEHAVES
--------------
Reconciles desired versus actual state. It does not blindly append:

  - reads actual state before every change
  - applies only the differences
  - re-reads and asserts afterwards
  - re-running makes no changes and reports no errors

It fails loudly and non-zero if the end state is wrong, so a structurally
healthy but functionally unusable realm cannot pass as provisioned.

SECRETS
-------
Nothing here prints a secret, a password or a token. Secret values are rendered
as `<set len=.. sha256:..>` so a log can show *that* a value is configured and
whether it changed, without disclosing it.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from desired_state import REALM, REQUIRED_DEFAULT_SCOPES, ClientSpec, UserSpec
from kc_admin import KeycloakAdmin, KeycloakError, decode_jwt_claims, redact

BASE_URL = os.environ.get("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080")
REALM_NAME = os.environ.get("KEYCLOAK_REALM", REALM.name)

changes_applied: list[str] = []
problems: list[str] = []


def log(message: str) -> None:
    print(f"provision: {message}", flush=True)


def changed(message: str) -> None:
    changes_applied.append(message)
    log(f"CHANGED  {message}")


def ok(message: str) -> None:
    log(f"ok       {message}")


def problem(message: str) -> None:
    problems.append(message)
    print(f"provision: PROBLEM  {message}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
def reconcile_roles(admin: KeycloakAdmin) -> dict[str, dict[str, Any]]:
    """Confirm the five application roles exist. The import creates them."""
    existing = {role["name"]: role for role in admin.realm_roles()}
    for role_name in REALM.roles:
        if role_name in existing:
            ok(f"realm role '{role_name}' exists")
        else:
            problem(f"realm role '{role_name}' is missing from the realm import")

    if "public" in existing:
        problem(
            "a realm role named 'public' exists. Public access must be the ABSENCE of "
            "authentication, never a role."
        )
    return existing


# ---------------------------------------------------------------------------
# Client scopes
# ---------------------------------------------------------------------------
def reconcile_client_scopes(admin: KeycloakAdmin, spec: ClientSpec) -> None:
    """Attach the required built-in scopes as DEFAULT scopes to a client.

    Steps follow the admin API exactly: resolve scope IDs, resolve the client
    UUID, read the client's actual default scopes, compute the difference, PUT
    only what is missing, then re-read and assert.
    """
    scopes_by_name = {scope["name"]: scope for scope in admin.client_scopes()}

    missing_from_realm = [
        name for name in REQUIRED_DEFAULT_SCOPES if name not in scopes_by_name
    ]
    if missing_from_realm:
        problem(
            f"built-in client scopes do not exist in the realm: "
            f"{', '.join(missing_from_realm)}. "
            "This happens when the realm import declares an empty \"clientScopes\": [] "
            "array, which suppresses Keycloak's built-in scopes."
        )
        return

    uuid = admin.client_uuid(spec.client_id)
    attached = {scope["name"] for scope in admin.client_default_scopes(uuid)}

    to_attach = [name for name in REQUIRED_DEFAULT_SCOPES if name not in attached]
    if not to_attach:
        ok(f"{spec.client_id}: default scopes already correct ({', '.join(sorted(attached))})")
        return

    for name in to_attach:
        admin.attach_default_scope(uuid, str(scopes_by_name[name]["id"]))
        changed(f"{spec.client_id}: attached default client scope '{name}'")

    # Assert, rather than assume the PUT worked.
    attached_after = {scope["name"] for scope in admin.client_default_scopes(uuid)}
    still_missing = [name for name in REQUIRED_DEFAULT_SCOPES if name not in attached_after]
    if still_missing:
        problem(
            f"{spec.client_id}: scopes still not attached after PUT: {', '.join(still_missing)}"
        )
    else:
        ok(f"{spec.client_id}: verified default scopes ({', '.join(sorted(attached_after))})")


def verify_resource_server_client(admin: KeycloakAdmin, spec: ClientSpec) -> None:
    """A bearer-only client needs no interactive scope configuration.

    Checked rather than configured: it must be bearer-only and must not have
    been granted full scope.
    """
    client = admin.find_client(spec.client_id)
    if client is None:
        problem(f"client '{spec.client_id}' is missing")
        return

    uuid = str(client["id"])
    if not client.get("bearerOnly"):
        problem(f"{spec.client_id}: expected a bearer-only resource server client")
    else:
        ok(f"{spec.client_id}: bearer-only resource server, no interactive scopes needed")

    if client.get("fullScopeAllowed"):
        admin.update_client(uuid, {"fullScopeAllowed": False})
        changed(f"{spec.client_id}: disabled Full Scope Allowed")


# ---------------------------------------------------------------------------
# Least-privilege role scope mappings
# ---------------------------------------------------------------------------
def reconcile_role_scope_mappings(
    admin: KeycloakAdmin,
    spec: ClientSpec,
    roles_by_name: dict[str, dict[str, Any]],
) -> None:
    """Grant each interactive client exactly the realm roles it legitimately needs.

    Full Scope Allowed is switched OFF deliberately. With it on, a client's
    tokens can carry every realm role that exists, including any added later —
    the opposite of least privilege. Instead each client gets an explicit scope
    mapping for the five authenticated PR1 roles.

    This does not widen any individual's access: a token still only carries the
    roles that user actually holds. It bounds what the client is *able* to
    represent.
    """
    client = admin.find_client(spec.client_id)
    if client is None:
        problem(f"client '{spec.client_id}' is missing")
        return
    uuid = str(client["id"])

    if client.get("fullScopeAllowed"):
        admin.update_client(uuid, {"fullScopeAllowed": False})
        changed(f"{spec.client_id}: disabled Full Scope Allowed (least privilege)")

    desired = set(spec.permitted_realm_roles)
    actual = {role["name"] for role in admin.client_realm_scope_mappings(uuid)}

    to_add = sorted(desired - actual)
    to_remove = sorted(actual - desired)

    if to_add:
        payload = [
            {"id": roles_by_name[name]["id"], "name": name}
            for name in to_add
            if name in roles_by_name
        ]
        admin.add_client_realm_scope_mappings(uuid, payload)
        changed(f"{spec.client_id}: granted role scope mappings {', '.join(to_add)}")

    if to_remove:
        # Removing an unexpected mapping is reconciliation, not destruction:
        # it narrows the client back to its declared least privilege.
        payload = [
            {"id": roles_by_name[name]["id"], "name": name}
            for name in to_remove
            if name in roles_by_name
        ]
        admin.remove_client_realm_scope_mappings(uuid, payload)
        changed(f"{spec.client_id}: removed role scope mappings {', '.join(to_remove)}")

    final = {role["name"] for role in admin.client_realm_scope_mappings(uuid)}
    if final != desired:
        problem(
            f"{spec.client_id}: role scope mappings are {sorted(final)}, expected {sorted(desired)}"
        )
    else:
        ok(f"{spec.client_id}: role scope mappings exactly {sorted(final)}")


# ---------------------------------------------------------------------------
# Client secrets
# ---------------------------------------------------------------------------
def reconcile_client_secret(admin: KeycloakAdmin, spec: ClientSpec) -> None:
    if spec.secret_env is None:
        return
    secret = os.environ.get(spec.secret_env, "")
    if not secret:
        problem(f"{spec.secret_env} is not set, so '{spec.client_id}' has no usable secret")
        return

    uuid = admin.client_uuid(spec.client_id)
    admin.update_client(uuid, {"secret": secret})
    ok(f"{spec.client_id}: secret applied {redact(secret)}")


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
def reconcile_user(
    admin: KeycloakAdmin,
    spec: UserSpec,
    roles_by_name: dict[str, dict[str, Any]],
    password: str,
) -> None:
    user = admin.find_user(spec.username)
    if user is None:
        user_id = admin.create_user(
            {
                "username": spec.username,
                "firstName": spec.first_name,
                "lastName": spec.last_name,
                "email": spec.email_address,
                "emailVerified": True,
                "enabled": True,
            }
        )
        changed(f"user '{spec.username}' created")
    else:
        user_id = str(user["id"])
        ok(f"user '{spec.username}' exists")

    # The password is written on every run. A password hash cannot be read back,
    # so there is nothing to compare against and no way to detect drift. Writing
    # it unconditionally is idempotent in outcome, which is why it is not
    # reported as a change — the real-token verification later in this run is
    # what proves the credential actually works.
    admin.set_user_password(user_id, password)

    assigned = {role["name"]: role for role in admin.user_realm_roles(user_id)}
    desired = set(spec.roles)

    to_add = sorted(desired - set(assigned))
    if to_add:
        admin.add_user_realm_roles(
            user_id,
            [
                {"id": roles_by_name[name]["id"], "name": name}
                for name in to_add
                if name in roles_by_name
            ],
        )
        changed(f"user '{spec.username}': assigned {', '.join(to_add)}")

    if not desired:
        # This user must hold NO application role. The default-roles composite
        # includes `citizen`, so it has to be removed explicitly.
        composite = f"default-roles-{REALM_NAME}"
        if composite in assigned:
            admin.remove_user_realm_roles(user_id, [assigned[composite]])
            changed(f"user '{spec.username}': removed '{composite}' so it holds no role")

    # Assert the end state.
    final = {role["name"] for role in admin.user_realm_roles(user_id)}
    application_roles = final & set(REALM.roles)
    if application_roles != desired:
        problem(
            f"user '{spec.username}' holds application roles {sorted(application_roles)}, "
            f"expected {sorted(desired)}"
        )
    else:
        ok(
            f"user '{spec.username}': application roles exactly "
            f"{sorted(application_roles) if application_roles else '[]'}"
        )


# ---------------------------------------------------------------------------
# Login theme and portal link (presentation only)
# ---------------------------------------------------------------------------
def reconcile_login_theme(admin: KeycloakAdmin) -> None:
    """Point the realm at the SL-DLRBVP login theme.

    The realm import sets it on creation; this brings an already-imported realm
    into line. The theme only restyles Keycloak's own pages: the credential form
    is still Keycloak's (ADR-0005), so no authentication behaviour changes.
    """
    desired = REALM.login_theme
    available = admin.server_login_themes()
    if desired not in available:
        problem(
            f"login theme '{desired}' is not loaded by Keycloak (available: "
            f"{', '.join(sorted(available))}). Check the themes volume mount on the "
            "keycloak service, then restart it."
        )
        return

    actual = admin.get_realm().get("loginTheme") or ""
    if actual == desired:
        ok(f"realm login theme is '{desired}'")
        return

    admin.update_realm({"loginTheme": desired})
    after = admin.get_realm().get("loginTheme") or ""
    if after != desired:
        problem(f"realm login theme is '{after}' after update, expected '{desired}'")
    else:
        changed(f"realm login theme set to '{desired}' (was '{actual or 'default'}')")


def reconcile_client_base_url(admin: KeycloakAdmin, spec: ClientSpec) -> None:
    """The login theme's "Back to the portal" link uses the client's base URL."""
    if spec.base_url is None:
        return
    client = admin.find_client(spec.client_id)
    if client is None:
        problem(f"client '{spec.client_id}' is missing")
        return
    if client.get("baseUrl") == spec.base_url:
        ok(f"{spec.client_id}: base URL is {spec.base_url}")
        return
    admin.update_client(str(client["id"]), {"baseUrl": spec.base_url})
    changed(f"{spec.client_id}: base URL set to {spec.base_url}")


# ---------------------------------------------------------------------------
# Realm-level defaults (reported, not relied upon)
# ---------------------------------------------------------------------------
def report_realm_default_scopes(admin: KeycloakAdmin) -> None:
    """Realm defaults apply to NEWLY CREATED clients only.

    Reported for completeness and to catch a realm that would mis-provision a
    future client. M2 acceptance rests on what is attached to the EXISTING
    clients, which is handled above.
    """
    names = sorted(scope["name"] for scope in admin.realm_default_client_scopes())
    missing = [s for s in REALM.expected_realm_default_scopes if s not in names]
    if missing:
        log(
            f"note     realm default-default-client-scopes lack {', '.join(missing)}; "
            "newly created clients would need explicit scope attachment. "
            "This does not affect the existing clients, which are reconciled above."
        )
    else:
        ok(f"realm default-default-client-scopes: {', '.join(names)}")


# ---------------------------------------------------------------------------
# Effective-configuration diagnostics
# ---------------------------------------------------------------------------
def report_scope_evaluation(admin: KeycloakAdmin, spec: ClientSpec) -> None:
    """Ask Keycloak what it would ACTUALLY grant, not what config claims."""
    uuid = admin.client_uuid(spec.client_id)
    granted = sorted(
        role["name"] for role in admin.evaluate_granted_realm_roles(uuid, "openid profile email")
    )
    # ProtocolMapperEvaluationRepresentation uses `mapperName`.
    mapper_names = {
        str(mapper.get("mapperName", ""))
        for mapper in admin.evaluate_protocol_mappers(uuid, "openid profile email")
    }

    expected = sorted(spec.permitted_realm_roles)
    if granted != expected:
        problem(
            f"{spec.client_id}: scope evaluation grants {granted}, expected {expected}"
        )
    else:
        ok(f"{spec.client_id}: scope evaluation grants exactly {granted}")

    # This mapper is what writes realm_access.roles into the token. It lives in
    # the built-in `roles` client scope, so its presence here is independent
    # confirmation that the scope link took effect.
    if not any("realm roles" in name.lower() for name in mapper_names if name):
        problem(
            f"{spec.client_id}: no 'realm roles' protocol mapper is effective, so "
            f"realm_access.roles would be absent from tokens. "
            f"Effective mappers: {sorted(n for n in mapper_names if n)}"
        )
    else:
        ok(f"{spec.client_id}: 'realm roles' protocol mapper is effective")


# ---------------------------------------------------------------------------
# Real-token verification
# ---------------------------------------------------------------------------
REQUIRED_CLAIMS = ("sub", "preferred_username", "iss", "aud", "azp", "exp")


def verify_real_tokens(admin: KeycloakAdmin, password: str) -> None:
    """Issue REAL tokens and assert their claims.

    This is the only verification that actually proves the chain works:
    scope links, protocol mappers, role assignments and token issuance all have
    to be right for these assertions to hold.
    """
    client_id = os.environ.get("KEYCLOAK_TEST_CLIENT_ID", "sl-dlrbvp-test-harness")
    client_secret = os.environ.get("KEYCLOAK_TEST_CLIENT_SECRET", "")
    if not client_secret:
        problem("KEYCLOAK_TEST_CLIENT_SECRET is not set; cannot verify real tokens")
        return

    privileged = {"land_officer", "district_admin", "national_admin"}

    for user in REALM.users:
        status, payload = admin.password_grant(
            client_id, client_secret, user.username, password
        )
        if status != 200 or not isinstance(payload, dict):
            # Report the status and the OAuth error code only — never the body,
            # which echoes request parameters.
            error_code = (
                payload.get("error") if isinstance(payload, dict) else "unknown"
            )
            problem(
                f"token request for '{user.username}' failed (HTTP {status}, error={error_code})"
            )
            continue

        claims = decode_jwt_claims(str(payload["access_token"]))

        for claim in REQUIRED_CLAIMS:
            if claim not in claims:
                problem(f"token for '{user.username}' is missing the '{claim}' claim")

        if claims.get("preferred_username") != user.username:
            problem(
                f"token preferred_username is '{claims.get('preferred_username')}', "
                f"expected '{user.username}'"
            )

        if user.email_address and claims.get("email") != user.email_address:
            problem(
                f"token for '{user.username}' has email '{claims.get('email')}', "
                f"expected '{user.email_address}'"
            )

        audiences = claims.get("aud")
        audiences = audiences if isinstance(audiences, list) else [audiences]
        if "sl-dlrbvp-api" not in audiences:
            problem(f"token for '{user.username}' is not addressed to sl-dlrbvp-api: {audiences}")

        token_roles = set((claims.get("realm_access") or {}).get("roles") or [])
        application_roles = token_roles & set(REALM.roles)
        expected = set(user.roles)

        if application_roles != expected:
            problem(
                f"token for '{user.username}' carries roles {sorted(application_roles)}, "
                f"expected {sorted(expected)}"
            )
            continue

        # Negative assertion: no unexpected privileged role rode along.
        unexpected = (application_roles & privileged) - expected
        if unexpected:
            problem(
                f"token for '{user.username}' unexpectedly carries privileged roles "
                f"{sorted(unexpected)}"
            )
            continue

        ok(
            f"real token for '{user.username}': roles "
            f"{sorted(application_roles) if application_roles else '[]'}, "
            f"claims present, aud correct"
        )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> int:
    for required_env in ("KEYCLOAK_ADMIN", "KEYCLOAK_ADMIN_PASSWORD", "KEYCLOAK_DEMO_USER_PASSWORD"):
        if not os.environ.get(required_env):
            print(f"provision: FATAL {required_env} is required", file=sys.stderr)
            return 2

    demo_password = os.environ["KEYCLOAK_DEMO_USER_PASSWORD"]

    log(f"target realm '{REALM_NAME}' at {BASE_URL}")
    admin = KeycloakAdmin(BASE_URL, REALM_NAME)
    admin.authenticate(os.environ["KEYCLOAK_ADMIN"], os.environ["KEYCLOAK_ADMIN_PASSWORD"])
    log("authenticated to the admin API")

    if not admin.realm_exists():
        print(
            f"provision: FATAL realm '{REALM_NAME}' does not exist. The realm import "
            "should have created it; check the keycloak container logs.",
            file=sys.stderr,
        )
        return 2
    ok(f"realm '{REALM_NAME}' exists")

    roles_by_name = reconcile_roles(admin)
    report_realm_default_scopes(admin)
    reconcile_login_theme(admin)

    log("--- clients ---")
    for spec in REALM.clients:
        if spec.interactive:
            reconcile_client_scopes(admin, spec)
            reconcile_role_scope_mappings(admin, spec, roles_by_name)
            # Before the secret: update_client writes back the representation it
            # read, so the secret is (re)applied afterwards regardless.
            reconcile_client_base_url(admin, spec)
            reconcile_client_secret(admin, spec)
        else:
            verify_resource_server_client(admin, spec)

    log("--- effective configuration (Keycloak scope evaluation) ---")
    for spec in REALM.clients:
        if spec.interactive:
            report_scope_evaluation(admin, spec)

    log("--- synthetic users (PROTOTYPE: all data is synthetic) ---")
    for user in REALM.users:
        reconcile_user(admin, user, roles_by_name, demo_password)

    log("--- real token verification ---")
    verify_real_tokens(admin, demo_password)

    print("", flush=True)
    log(f"changes applied: {len(changes_applied)}")
    for entry in changes_applied:
        log(f"  - {entry}")

    if problems:
        print("", file=sys.stderr)
        print(
            f"provision: FAILED with {len(problems)} problem(s). Keycloak is NOT ready.",
            file=sys.stderr,
        )
        for entry in problems:
            print(f"provision:   - {entry}", file=sys.stderr)
        return 1

    log("Keycloak provisioning verified. Identity provider is ready.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeycloakError as exc:
        print(f"provision: FATAL {exc}", file=sys.stderr)
        sys.exit(2)
