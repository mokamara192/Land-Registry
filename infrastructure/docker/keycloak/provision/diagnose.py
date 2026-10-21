"""Report Keycloak's ACTUAL state, to compare against what the import declared.

Read-only. Written to answer one question: did Keycloak 26.8 honour the
`defaultClientScopes` field in the imported client representations?

Usage (from the repository root):
    docker compose --profile core run --rm keycloak-provision python /provision/diagnose.py
"""

from __future__ import annotations

import os
import sys

from kc_admin import KeycloakAdmin, KeycloakError

REALM = os.environ.get("KEYCLOAK_REALM", "sl-dlrbvp")
BASE_URL = os.environ.get("KEYCLOAK_INTERNAL_URL", "http://keycloak:8080")

INTERACTIVE_CLIENTS = ["sl-dlrbvp-web", "sl-dlrbvp-mobile", "sl-dlrbvp-test-harness"]
RESOURCE_SERVER_CLIENTS = ["sl-dlrbvp-api"]
REQUIRED_SCOPES = ["roles", "profile", "email"]


def main() -> int:
    admin = KeycloakAdmin(BASE_URL, REALM)
    admin.authenticate(
        os.environ["KEYCLOAK_ADMIN"],
        os.environ["KEYCLOAK_ADMIN_PASSWORD"],
    )

    print("=" * 78)
    print(f"Keycloak diagnostic — realm '{REALM}' at {BASE_URL}")
    print("=" * 78)

    if not admin.realm_exists():
        print(f"FAIL: realm '{REALM}' does not exist.")
        return 1
    print(f"realm '{REALM}': present")

    # ------------------------------------------------------------------
    print("\n--- realm roles ---")
    roles = sorted(r["name"] for r in admin.realm_roles())
    print(", ".join(roles))

    # ------------------------------------------------------------------
    print("\n--- client scopes that exist in the realm ---")
    scopes = admin.client_scopes()
    by_name = {s["name"]: s["id"] for s in scopes}
    print(", ".join(sorted(by_name)))
    for required in REQUIRED_SCOPES:
        marker = "present" if required in by_name else "MISSING"
        print(f"  {required}: {marker}")

    # ------------------------------------------------------------------
    # The realm-level default is what newly created clients inherit. It is NOT
    # the same thing as what an existing client has attached.
    print("\n--- realm default-default-client-scopes (applied to NEW clients) ---")
    realm_defaults = sorted(s["name"] for s in admin.realm_default_client_scopes())
    print(", ".join(realm_defaults) if realm_defaults else "(none)")

    # ------------------------------------------------------------------
    print("\n--- per-client ACTUAL attached scopes (this is what M2 depends on) ---")
    failures: list[str] = []
    for client_id in INTERACTIVE_CLIENTS + RESOURCE_SERVER_CLIENTS:
        try:
            client = admin.find_client(client_id)
        except KeycloakError as exc:
            print(f"\n{client_id}: ERROR {exc}")
            failures.append(client_id)
            continue

        if client is None:
            print(f"\n{client_id}: MISSING")
            failures.append(client_id)
            continue

        uuid = str(client["id"])
        defaults = sorted(s["name"] for s in admin.client_default_scopes(uuid))
        optionals = sorted(s["name"] for s in admin.client_optional_scopes(uuid))
        scope_mappings = sorted(r["name"] for r in admin.client_realm_scope_mappings(uuid))

        print(f"\n{client_id}")
        print(f"  uuid              : {uuid}")
        print(f"  publicClient      : {client.get('publicClient')}")
        print(f"  bearerOnly        : {client.get('bearerOnly')}")
        print(f"  fullScopeAllowed  : {client.get('fullScopeAllowed')}")
        print(f"  default scopes    : {', '.join(defaults) if defaults else '(NONE)'}")
        print(f"  optional scopes   : {', '.join(optionals) if optionals else '(none)'}")
        print(f"  realm role scope  : {', '.join(scope_mappings) if scope_mappings else '(none)'}")

        if client_id in INTERACTIVE_CLIENTS:
            missing = [s for s in REQUIRED_SCOPES if s not in defaults]
            if missing:
                print(f"  -> MISSING REQUIRED DEFAULT SCOPES: {', '.join(missing)}")
                failures.append(client_id)

            granted = sorted(
                r["name"] for r in admin.evaluate_granted_realm_roles(uuid, "openid profile email")
            )
            print(f"  evaluated granted realm roles: {', '.join(granted) if granted else '(none)'}")

    # ------------------------------------------------------------------
    print("\n" + "=" * 78)
    if failures:
        print("RESULT: configuration is INCOMPLETE for: " + ", ".join(sorted(set(failures))))
        print("The import did not produce the declared scope links.")
        return 1
    print("RESULT: all interactive clients have the required default scopes attached.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeycloakError as exc:
        print(f"FATAL: {exc}")
        sys.exit(2)
