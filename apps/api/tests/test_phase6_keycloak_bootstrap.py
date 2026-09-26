import importlib.util
from pathlib import Path


def load_dev_module():
    current = Path(__file__).resolve()
    for candidate in (current, *current.parents):
        module_path = candidate / "infrastructure" / "development" / "identity" / "dev.py"
        if module_path.exists():
            spec = importlib.util.spec_from_file_location("phase6_dev", module_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise FileNotFoundError("Could not find Phase 6 keycloak bootstrap module")


def test_ensure_browser_flow_is_idempotent_when_flow_exists():
    dev = load_dev_module()

    class AdminStub:
        def __init__(self):
            self.calls = []

        def request(self, method, path, **kwargs):
            self.calls.append((method, path, kwargs))
            if method == "GET" and path == "authentication/flows":
                return [{"alias": "sl-dlrbvp-mfa-browser"}]
            raise AssertionError(f"Unexpected call: {method} {path} {kwargs}")

    admin = AdminStub()
    result = dev.ensure_browser_flow(admin)

    assert result == "sl-dlrbvp-mfa-browser"
    assert admin.calls == [("GET", "authentication/flows", {})]


def test_service_account_clients_have_full_scope_for_admin_roles():
    dev = load_dev_module()
    data = {"web_secret": "a", "api_secret": "b", "operator_secret": "c", "revoker_secret": "d"}

    clients = dev.profile(data)["clients"]
    service_accounts = {client["clientId"]: client for client in clients}

    assert service_accounts["sl-dlrbvp-dev-operator"]["fullScopeAllowed"] is True
    assert service_accounts["sl-dlrbvp-session-revoker"]["fullScopeAllowed"] is True


def test_mfa_browser_flow_requires_password_and_otp_steps():
    dev = load_dev_module()

    class AdminStub:
        def __init__(self):
            self.calls = []

        def request(self, method, path, **kwargs):
            self.calls.append((method, path, kwargs))
            if method == "GET" and path == "authentication/flows/sl-dlrbvp-mfa-browser/executions":
                return [
                    {"id": "pwd-id", "providerId": "auth-username-password-form"},
                    {"id": "cond-id", "providerId": "conditional-user-configured"},
                    {"id": "otp-id", "providerId": "auth-otp-form"},
                    {
                        "id": "conditional-otp-id",
                        "authenticationFlow": True,
                        "displayName": "Conditional OTP",
                    },
                ]
            return None

    admin = AdminStub()
    dev.apply_browser_flow_requirements(admin, "sl-dlrbvp-mfa-browser")

    assert (
        "PUT",
        "authentication/flows/sl-dlrbvp-mfa-browser/executions",
        {"json": {"id": "pwd-id", "requirement": "REQUIRED"}},
    ) in admin.calls
    assert (
        "PUT",
        "authentication/flows/sl-dlrbvp-mfa-browser/executions",
        {"json": {"id": "otp-id", "requirement": "REQUIRED"}},
    ) in admin.calls
    assert (
        "PUT",
        "authentication/flows/sl-dlrbvp-mfa-browser/executions",
        {"json": {"id": "cond-id", "requirement": "DISABLED"}},
    ) in admin.calls
    assert (
        "PUT",
        "authentication/flows/sl-dlrbvp-mfa-browser/executions",
        {"json": {"id": "conditional-otp-id", "requirement": "REQUIRED"}},
    ) in admin.calls
