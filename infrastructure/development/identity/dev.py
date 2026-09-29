"""Preserving synthetic Keycloak bootstrap. No realm reset, delete or password grant."""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psycopg
from dotenv import dotenv_values
from psycopg import sql

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
RUNTIME = BASE / ".runtime"
REALM = "sl-dlrbvp-dev"
ORIGIN = "http://localhost:8080"
ISSUER = f"{ORIGIN}/realms/{REALM}"
COMPOSE = ["docker", "compose", "-f", str(BASE / "compose.yaml")]


def run(args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def database_helper():
    spec = importlib.util.spec_from_file_location("foundation_dev", BASE.parent / "database/dev.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def protect_runtime():
    RUNTIME.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "nt":
        result = run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True)
        sid = next(csv.reader(result.stdout.strip().splitlines()))[1]
        if not sid.startswith("S-1-"):
            raise ValueError("Unable to identify local credential custodian")
        run(
            [
                "icacls",
                str(RUNTIME),
                "/inheritance:r",
                "/grant:r",
                f"*{sid}:F",
                "*S-1-5-18:F",
                "/T",
                "/Q",
            ],
            capture_output=True,
        )
        run(
            [
                "icacls",
                str(RUNTIME),
                "/grant:r",
                f"*{sid}:(OI)(CI)F",
                "*S-1-5-18:(OI)(CI)F",
                "/Q",
            ],
            capture_output=True,
        )
    else:
        RUNTIME.chmod(0o700)


def credentials():
    return json.loads((RUNTIME / "credentials.json").read_text(encoding="utf-8"))


def profile(data):
    realm = json.loads((BASE / "realm-template.json").read_text(encoding="utf-8"))
    common = dict(
        protocol="openid-connect",
        enabled=True,
        implicitFlowEnabled=False,
        directAccessGrantsEnabled=False,
        fullScopeAllowed=False,
    )
    mappers = [
        dict(
            name="registry-audience",
            protocol="openid-connect",
            protocolMapper="oidc-audience-mapper",
            config={
                "included.client.audience": "sl-dlrbvp-api",
                "access.token.claim": "true",
                "id.token.claim": "false",
            },
        ),
        dict(
            name="authentication-methods",
            protocol="openid-connect",
            protocolMapper="oidc-amr-mapper",
            config={"access.token.claim": "true", "id.token.claim": "true"},
        ),
    ]
    realm["clients"] = [
        dict(
            common,
            clientId="sl-dlrbvp-web",
            publicClient=False,
            secret=data["web_secret"],
            standardFlowEnabled=True,
            serviceAccountsEnabled=False,
            redirectUris=["http://localhost:3000/api/auth/callback"],
            webOrigins=[],
            attributes={"pkce.code.challenge.method": "S256"},
            protocolMappers=mappers,
        ),
        dict(
            common,
            clientId="sl-dlrbvp-mobile",
            publicClient=True,
            standardFlowEnabled=True,
            serviceAccountsEnabled=False,
            redirectUris=["http://127.0.0.1:8765/callback", "sl-dlrbvp://oauth/callback"],
            webOrigins=[],
            attributes={"pkce.code.challenge.method": "S256"},
            protocolMappers=mappers,
        ),
        dict(
            common,
            clientId="sl-dlrbvp-api",
            publicClient=False,
            secret=data["api_secret"],
            standardFlowEnabled=False,
            serviceAccountsEnabled=False,
            redirectUris=[],
        ),
        dict(
            common,
            clientId="sl-dlrbvp-dev-operator",
            publicClient=False,
            secret=data["operator_secret"],
            standardFlowEnabled=False,
            serviceAccountsEnabled=True,
            fullScopeAllowed=True,
            redirectUris=[],
        ),
        dict(
            common,
            clientId="sl-dlrbvp-session-revoker",
            publicClient=False,
            secret=data["revoker_secret"],
            standardFlowEnabled=False,
            serviceAccountsEnabled=True,
            fullScopeAllowed=True,
            redirectUris=[],
        ),
    ]
    return realm


def prepare():
    fingerprint = hashlib.sha256(
        (BASE / "compose.yaml").read_bytes() + (BASE / "realm-template.json").read_bytes()
    ).hexdigest()
    if (RUNTIME / "credentials.json").exists():
        data = credentials()
        if data["configuration_sha256"] != fingerprint:
            raise ValueError(
                "Identity configuration changed; review migration without resetting realm"
            )
        protect_runtime()
        return
    db = database_helper()
    with psycopg.connect(**db.connection_options()) as connection:
        exists = connection.execute(
            "SELECT 1 FROM pg_database WHERE datname='dlrbvp_keycloak_dev'"
        ).fetchone()
    if exists or (RUNTIME.exists() and any(RUNTIME.iterdir())):
        raise ValueError("Existing IAM state without matching credentials; recover, never reset")
    protect_runtime()
    data = {
        name: secrets.token_hex(32)
        for name in (
            "db_password",
            "bootstrap_secret",
            "operator_secret",
            "api_secret",
            "web_secret",
            "revoker_secret",
        )
    }
    data["configuration_sha256"] = fingerprint
    data["environment"] = "synthetic-development-only"
    db.private_file(RUNTIME / "credentials.json", json.dumps(data, indent=2))
    db.private_file(RUNTIME / "realm.json", json.dumps(profile(data), indent=2))
    config = dict(
        db="postgres",
        **{
            "db-url": "jdbc:postgresql://database:5432/dlrbvp_keycloak_dev",
            "db-username": "dlrbvp_keycloak",
            "db-password": data["db_password"],
            "bootstrap-admin-client-id": "sl-dlrbvp-bootstrap",
            "bootstrap-admin-client-secret": data["bootstrap_secret"],
            "hostname": ORIGIN,
            "hostname-strict": "true",
            "health-enabled": "true",
            "http-enabled": "true",
            "log-level": "warn",
            "http-access-log-enabled": "false",
        },
    )
    db.private_file(
        RUNTIME / "keycloak.conf",
        "\n".join(f"{k}={v}" for k, v in config.items()) + "\n",
    )
    db.private_file(RUNTIME / "api-client-secret", data["api_secret"])


def provision_database():
    db, data = database_helper(), credentials()
    with psycopg.connect(**db.connection_options(), autocommit=True) as connection:
        role = connection.execute(
            "SELECT rolcanlogin,rolsuper,rolbypassrls,rolcreatedb,rolcreaterole "
            "FROM pg_roles WHERE rolname='dlrbvp_keycloak'"
        ).fetchone()
        if role and role != (True, False, False, False, False):
            raise ValueError("Unexpected existing IAM database role privileges")
        if not role:
            connection.execute(
                sql.SQL(
                    "CREATE ROLE dlrbvp_keycloak LOGIN NOINHERIT NOSUPERUSER "
                    "NOBYPASSRLS NOCREATEDB NOCREATEROLE PASSWORD {}"
                ).format(sql.Literal(data["db_password"]))
            )
        existing = connection.execute(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='dlrbvp_keycloak_dev'"
        ).fetchone()
        if existing and existing[0] != "dlrbvp_keycloak":
            raise ValueError("Existing IAM database owner differs")
        if not existing:
            connection.execute(
                "CREATE DATABASE dlrbvp_keycloak_dev OWNER dlrbvp_keycloak "
                "TEMPLATE template0 ENCODING 'UTF8'"
            )
        connection.execute("REVOKE ALL ON DATABASE dlrbvp_keycloak_dev FROM PUBLIC")
        connection.execute("GRANT CONNECT ON DATABASE dlrbvp_keycloak_dev TO dlrbvp_keycloak")


class Admin:
    def __init__(self, bootstrap=False):
        data = credentials()
        self.client = httpx.Client(timeout=15, follow_redirects=False, trust_env=False)
        realm = "master" if bootstrap else REALM
        client_id = "sl-dlrbvp-bootstrap" if bootstrap else "sl-dlrbvp-dev-operator"
        secret = data["bootstrap_secret" if bootstrap else "operator_secret"]
        response = self.client.post(
            f"{ORIGIN}/realms/{realm}/protocol/openid-connect/token",
            data={"grant_type": "client_credentials"},
            auth=(client_id, secret),
        )
        response.raise_for_status()
        self.client.headers["Authorization"] = "Bearer " + response.json()["access_token"]

    def request(self, method, path, **kwargs):
        response = self.client.request(method, f"{ORIGIN}/admin/realms/{REALM}/{path}", **kwargs)
        response.raise_for_status()
        return response.json() if response.content else None

    def close(self):
        self.client.close()


def wait_ready():
    with httpx.Client(timeout=3, trust_env=False) as client:
        for _ in range(90):
            try:
                if client.get(ISSUER + "/.well-known/openid-configuration").status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(1)
    raise ValueError("Keycloak startup timeout; retain database and credentials for inspection")


def ensure_browser_flow(admin):
    alias = "sl-dlrbvp-mfa-browser"
    flows = admin.request("GET", "authentication/flows")
    if any(flow.get("alias") == alias for flow in flows):
        return alias
    admin.request("POST", "authentication/flows/browser/copy", json={"newName": alias})
    return alias


def apply_browser_flow_requirements(admin, browser_flow):
    executions = admin.request("GET", f"authentication/flows/{browser_flow}/executions")
    for execution in executions:
        if execution.get("providerId") in {
            "conditional-user-configured",
            "conditional-credential",
            "identity-provider-redirector",
        } or (execution.get("level") == 0 and " Organization" in execution.get("displayName", "")):
            admin.request(
                "PUT",
                f"authentication/flows/{browser_flow}/executions",
                json={"id": execution["id"], "requirement": "DISABLED"},
            )
        if execution.get("authenticationFlow") and any(
            name in execution.get("displayName", "")
            for name in ("Conditional OTP", "Conditional 2FA")
        ):
            admin.request(
                "PUT",
                f"authentication/flows/{browser_flow}/executions",
                json={"id": execution["id"], "requirement": "REQUIRED"},
            )
        if execution.get("providerId") == "auth-username-password-form":
            admin.request(
                "PUT",
                f"authentication/flows/{browser_flow}/executions",
                json={"id": execution["id"], "requirement": "REQUIRED"},
            )
        if execution.get("providerId") == "auth-otp-form":
            admin.request(
                "PUT",
                f"authentication/flows/{browser_flow}/executions",
                json={"id": execution["id"], "requirement": "REQUIRED"},
            )
        method = {"auth-username-password-form": "pwd", "auth-otp-form": "otp"}.get(
            execution.get("providerId")
        )
        if method:
            config = {
                "alias": "dlrbvp-" + method,
                "config": {
                    "default.reference.value": method,
                    "default.reference.maxAge": "300",
                },
            }
            if execution.get("authenticationConfig"):
                admin.request(
                    "PUT",
                    f"authentication/config/{execution['authenticationConfig']}",
                    json=config,
                )
            else:
                admin.request(
                    "POST",
                    f"authentication/executions/{execution['id']}/config",
                    json=config,
                )


def configure_profile(admin):
    apply_browser_flow_requirements(admin, ensure_browser_flow(admin))
    mobile = admin.request("GET", "clients", params={"clientId": "sl-dlrbvp-mobile"})
    if len(mobile) != 1:
        raise ValueError("Expected one mobile identity client")
    expected_callbacks = ["http://127.0.0.1:8765/callback", "sl-dlrbvp://oauth/callback"]
    existing_callbacks = mobile[0].get("redirectUris", [])
    if existing_callbacks not in (expected_callbacks[:1], expected_callbacks):
        raise ValueError("Unexpected mobile callback configuration; review required")
    if existing_callbacks != expected_callbacks:
        admin.request(
            "PUT", "clients/" + mobile[0]["id"], json={"redirectUris": expected_callbacks}
        )
    for client_id in ("sl-dlrbvp-dev-operator", "sl-dlrbvp-session-revoker"):
        client = admin.request("GET", "clients", params={"clientId": client_id})[0]
        admin.request("PUT", "clients/" + client["id"], json={"fullScopeAllowed": True})
    templates = json.loads(
        (ROOT / "apps/api/migrations/assets/identity-role-templates.json").read_text()
    )
    roles = {role["name"] for role in admin.request("GET", "roles")}
    for role in templates["roles"]:
        if role["code"] not in roles:
            admin.request(
                "POST",
                "roles",
                json={
                    "name": role["code"],
                    "description": "Category label only; registry grants authorize.",
                },
            )


def configure():
    marker = RUNTIME / "configured.json"
    if marker.exists():
        verify()
        return
    admin = Admin(bootstrap=True)
    try:
        clients = admin.request("GET", "clients")
        operator = next(c for c in clients if c["clientId"] == "sl-dlrbvp-dev-operator")
        management = next(c for c in clients if c["clientId"] == "realm-management")
        service = admin.request("GET", f"clients/{operator['id']}/service-account-user")
        role = admin.request("GET", f"clients/{management['id']}/roles/realm-admin")
        admin.request(
            "POST",
            f"users/{service['id']}/role-mappings/clients/{management['id']}",
            json=[role],
        )
        revoker = next(c for c in clients if c["clientId"] == "sl-dlrbvp-session-revoker")
        revoker_user = admin.request("GET", f"clients/{revoker['id']}/service-account-user")
        revoker_role = admin.request("GET", f"clients/{management['id']}/roles/manage-users")
        admin.request(
            "POST",
            f"users/{revoker_user['id']}/role-mappings/clients/{management['id']}",
            json=[revoker_role],
        )
        # References reflect authenticator execution, never editable user attributes.
        browser_flow = ensure_browser_flow(admin)
        configure_profile(admin)
        admin.request("PUT", "", json={"browserFlow": browser_flow})
        verified = Admin()
        verified.request("GET", "")
        verified.close()
        # Disable the temporary master bootstrap only after permanent realm control works.
        response = admin.client.get(
            f"{ORIGIN}/admin/realms/master/clients",
            params={"clientId": "sl-dlrbvp-bootstrap"},
        )
        response.raise_for_status()
        bootstrap = response.json()[0]
        response = admin.client.put(
            f"{ORIGIN}/admin/realms/master/clients/{bootstrap['id']}",
            json={"enabled": False},
        )
        response.raise_for_status()
        database_helper().private_file(
            marker, json.dumps({"realm": REALM, "bootstrap_disabled": True})
        )
    finally:
        admin.close()
    verify()


def verify():
    admin = Admin()
    try:
        realm = admin.request("GET", "")
        for key in ("registrationAllowed", "resetPasswordAllowed", "rememberMe"):
            if realm.get(key) is not False:
                raise ValueError("Unsafe development realm setting: " + key)
        for key in (
            "accessTokenLifespan",
            "ssoSessionIdleTimeout",
            "ssoSessionMaxLifespan",
            "bruteForceProtected",
            "otpPolicyType",
            "otpPolicyAlgorithm",
            "otpPolicyDigits",
            "otpPolicyPeriod",
        ):
            if realm.get(key) != profile(credentials()).get(key):
                raise ValueError("Realm security policy drift: " + key)
        if realm.get("revokeRefreshToken") is not True or realm.get("refreshTokenMaxReuse") != 0:
            raise ValueError("Refresh rotation policy drift")
        if realm.get("browserFlow") != "sl-dlrbvp-mfa-browser":
            raise ValueError("MFA flow binding drift")
        executions = admin.request("GET", "authentication/flows/sl-dlrbvp-mfa-browser/executions")
        for provider, method in (
            ("auth-username-password-form", "pwd"),
            ("auth-otp-form", "otp"),
        ):
            matches = [e for e in executions if e.get("providerId") == provider]
            if len(matches) != 1 or matches[0]["requirement"] != "REQUIRED":
                raise ValueError("Required MFA authenticator drift")
            config = admin.request(
                "GET", "authentication/config/" + matches[0]["authenticationConfig"]
            )
            # Keycloak redacts these authenticator properties on Admin REST reads;
            # the live login harness independently verifies the resulting signed AMR.
            if config["config"].get("default.reference.value") not in {
                method,
                "**********",
            }:
                raise ValueError("Authenticator-derived assurance drift")
        factors = [e for e in executions if "Conditional 2FA" in e.get("displayName", "")]
        if len(factors) != 1 or factors[0]["requirement"] != "REQUIRED":
            raise ValueError("Required MFA subflow drift")
        for execution in executions:
            if (
                execution.get("providerId")
                in {
                    "conditional-user-configured",
                    "conditional-credential",
                    "identity-provider-redirector",
                    "webauthn-authenticator",
                    "auth-recovery-authn-code-form",
                }
                and execution["requirement"] != "DISABLED"
            ):
                raise ValueError("Unreviewed alternate authentication path")
        clients = admin.request("GET", "clients")
        management = next(c for c in clients if c["clientId"] == "realm-management")
        revoker = next(c for c in clients if c["clientId"] == "sl-dlrbvp-session-revoker")
        service = admin.request("GET", f"clients/{revoker['id']}/service-account-user")
        mappings = admin.request(
            "GET", f"users/{service['id']}/role-mappings/clients/{management['id']}"
        )
        if {r["name"] for r in mappings} != {"manage-users"}:
            raise ValueError("Revocation service role drift")
        expected = profile(credentials())["clients"]
        for definition in expected:
            current = next(c for c in clients if c["clientId"] == definition["clientId"])
            for key in (
                "publicClient",
                "standardFlowEnabled",
                "directAccessGrantsEnabled",
                "implicitFlowEnabled",
                "serviceAccountsEnabled",
                "fullScopeAllowed",
            ):
                if current.get(key) != definition[key]:
                    raise ValueError("Client flow drift")
            if current.get("redirectUris", []) != definition.get("redirectUris", []):
                raise ValueError("Callback allowlist drift")
            if definition.get("standardFlowEnabled"):
                if current.get("attributes", {}).get("pkce.code.challenge.method") != "S256":
                    raise ValueError("PKCE policy drift")
                actual = {m["name"]: m for m in current.get("protocolMappers", [])}
                for mapper in definition["protocolMappers"]:
                    if (
                        mapper["name"] not in actual
                        or any(
                            actual[mapper["name"]].get(k) != mapper[k]
                            for k in ("protocol", "protocolMapper")
                        )
                        or any(
                            actual[mapper["name"]].get("config", {}).get(k) != v
                            for k, v in mapper["config"].items()
                        )
                    ):
                        raise ValueError("Token mapper drift")
    finally:
        admin.close()
    with httpx.Client(timeout=5, trust_env=False, follow_redirects=False) as client:
        bootstrap = client.post(
            ORIGIN + "/realms/master/protocol/openid-connect/token",
            auth=("sl-dlrbvp-bootstrap", credentials()["bootstrap_secret"]),
            data={"grant_type": "client_credentials"},
        )
        if bootstrap.status_code != 401:
            raise ValueError("Temporary bootstrap credential has not been retired")
    db = database_helper()
    environment = dotenv_values(db.RUNTIME / "api.env")
    environment.update(
        DLRBVP_OIDC_INTROSPECTION_REQUIRED="true",
        DLRBVP_OIDC_CLIENT_ID="sl-dlrbvp-api",
        DLRBVP_OIDC_CLIENT_SECRET_FILE=(RUNTIME / "api-client-secret").as_posix(),
    )
    content = "\n".join(f"{k}={json.dumps(v)}" for k, v in environment.items()) + "\n"
    path = RUNTIME / "api.env"
    if path.exists() and path.read_text(encoding="utf-8") != content:
        raise ValueError("Preserved API identity configuration differs; review it")
    if not path.exists():
        db.private_file(path, content)
    print("Keycloak realm, exact callbacks and rotating-refresh policy verified; secrets withheld.")


def verify_preservation():
    def snapshot():
        admin = Admin()
        try:
            realm = admin.request("GET", "")
            clients = sorted((c["clientId"], c["id"]) for c in admin.request("GET", "clients"))
            keys = admin.client.get(ISSUER + "/protocol/openid-connect/certs")
            keys.raise_for_status()
            return (
                realm["id"],
                clients,
                keys.json(),
                admin.request("GET", "users/count"),
                {p.name: p.read_bytes() for p in RUNTIME.iterdir() if p.is_file()},
            )
        finally:
            admin.close()

    before = snapshot()
    run(COMPOSE + ["stop"])
    run(COMPOSE + ["up", "-d"])
    wait_ready()
    verify()
    if snapshot() != before:
        raise ValueError("IAM preservation check failed; retain state for inspection")
    print("Stop/resume preserved realm/client IDs, signing keys, user count and private files.")


def reconcile():
    sys.path.insert(0, str(ROOT / "apps/api"))
    from app.modules.identity.reconciliation import SessionRevoker

    db = database_helper()
    worker = SessionRevoker(
        db.database_url("dlrbvp_foundation_dev", "dlrbvp_worker"),
        ISSUER,
        "sl-dlrbvp-session-revoker",
        credentials()["revoker_secret"],
    )
    try:
        print("Session reconciliation: " + worker.run_once())
    finally:
        worker.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=(
            "up",
            "verify",
            "configure",
            "test",
            "test-registry",
            "test-parcels",
            "test-registration",
            "test-field",
            "prepare-field-demo",
            "verify-preservation",
            "reconcile",
            "stop",
        ),
    )
    action = parser.parse_args().command
    if action == "stop":
        run(COMPOSE + ["stop"])
        print("Keycloak stopped; realm database and all credentials retained.")
        return
    prepare()
    if action == "up":
        provision_database()
        run(COMPOSE + ["up", "-d"])
        wait_ready()
        configure()
    elif action == "configure":
        admin = Admin()
        try:
            configure_profile(admin)
        finally:
            admin.close()
        verify()
    elif action == "verify-preservation":
        verify_preservation()
    elif action == "reconcile":
        verify()
        reconcile()
    elif action in {
        "test",
        "test-registry",
        "test-parcels",
        "test-registration",
        "test-field",
        "prepare-field-demo",
    }:
        verify()
        if action == "test":
            from validation import main as validate
        elif action == "test-registration":
            from live_registration import main as validate
        elif action in {"test-field", "prepare-field-demo"}:
            from live_field import main as validate
        else:
            from live_registry import main as validate

        if action == "prepare-field-demo":
            validate(prepare_demo=True)
        elif action == "test-parcels":
            validate(parcel_checks=True)
        else:
            validate()
    else:
        verify()


if __name__ == "__main__":
    try:
        main()
    except (httpx.HTTPError, psycopg.Error, subprocess.CalledProcessError) as error:
        print(
            f"Identity operation failed ({type(error).__name__}); no credentials printed.",
            file=sys.stderr,
        )
        sys.exit(1)
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
