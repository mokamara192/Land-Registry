"""Real synthetic OIDC validation. Never prints credentials, HTML or token material."""

import base64
import hashlib
import hmac
import json
import secrets
import struct
import sys
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

import dev
import httpx
import jwt

sys.path.insert(0, str(dev.ROOT / "apps/api"))
from app.core.config import Settings
from app.modules.identity.tokens import TokenVerifier

CALLBACKS = {
    "sl-dlrbvp-mobile": "http://127.0.0.1:8765/callback",
    "sl-dlrbvp-web": "http://localhost:3000/api/auth/callback",
}


def require(condition, label):
    if not condition:
        raise ValueError("Live validation failed: " + label)


class Forms(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.forms = []
        self.current = None
        self.feed(content)

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if tag == "form":
            self.current = dict(action=data.get("action", ""), inputs={})
            self.forms.append(self.current)
        if tag == "input" and self.current is not None and data.get("name"):
            self.current["inputs"][data["name"]] = data.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None


def form(response, field):
    require(
        response.status_code == 200,
        "login form " + field + " status " + str(response.status_code),
    )
    matches = [f for f in Forms(response.text).forms if field in f["inputs"]]
    require(len(matches) == 1, "expected login form " + field)
    selected = matches[0]
    action = urlsplit(selected["action"])
    require(
        (action.scheme, action.netloc) == ("http", "localhost:8080")
        and action.path.startswith("/realms/" + dev.REALM + "/"),
        "trusted form origin",
    )
    return selected


def totp(secret):
    # Keycloak's hidden enrollment field is the raw secret; its QR text is base32.
    key = secret.encode()
    digest = hmac.digest(key, struct.pack(">Q", int(time.time()) // 30), "sha1")
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1000000:06d}"


def submit(browser, action, values):
    require(urlsplit(action).netloc == "localhost:8080", "loopback browser destination")
    # Browsers treat localhost as trustworthy for Secure cookies. HTTPX does not.
    # Emulate that behavior only in this synthetic loopback form harness.
    for cookie in browser.cookies.jar:
        require(cookie.domain in {"localhost", "localhost.local"}, "loopback cookie domain")
        cookie.secure = False
    response = browser.post(action, data=values)
    for _ in range(5):
        location = response.headers.get("location", "")
        if response.status_code not in (302, 303) or urlsplit(location).netloc != "localhost:8080":
            return response
        require(
            urlsplit(location).path.startswith("/realms/" + dev.REALM + "/"),
            "realm action redirect",
        )
        response = browser.get(location)
    raise ValueError("Live validation failed: excessive realm redirects")


def create_user(admin):
    username = "synthetic-phase6-" + secrets.token_hex(8)
    data = dict(username=username, password=secrets.token_urlsafe(24) + "!Aa1")
    admin.request(
        "POST",
        "users",
        json=dict(
            username=username,
            enabled=True,
            firstName="Synthetic",
            lastName="Phase6",
            email=username + "@example.invalid",
            emailVerified=True,
            requiredActions=[],
            credentials=[dict(type="password", value=data["password"], temporary=False)],
        ),
    )
    users = admin.request("GET", "users", params={"username": username, "exact": "true"})
    require(len(users) == 1, "synthetic user created")
    data["id"] = users[0]["id"]
    return data


def login(user, client_id="sl-dlrbvp-mobile", wrong_otp=False):
    if user.get("last_otp_step") == int(time.time()) // 30:
        print("Waiting for a fresh OTP interval; previous codes remain single-use.", flush=True)
        time.sleep(30 - time.time() % 30 + 0.2)
    verifier, state, nonce = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as browser:
        response = browser.get(
            dev.ISSUER + "/protocol/openid-connect/auth",
            params=dict(
                client_id=client_id,
                redirect_uri=CALLBACKS[client_id],
                response_type="code",
                scope="openid",
                state=state,
                nonce=nonce,
                code_challenge=challenge,
                code_challenge_method="S256",
                prompt="login",
                max_age="0",
            ),
        )
        page = form(response, "username")
        page["inputs"].pop("cancel", None)
        response = submit(
            browser,
            page["action"],
            page["inputs"] | dict(username=user["username"], password=user["password"]),
        )
        # First login enrolls using the real Keycloak required-action form.
        fields = {key for f in Forms(response.text).forms for key in f["inputs"]}
        if "totpSecret" in fields:
            page = form(response, "totpSecret")
            user["otp_secret"] = page["inputs"]["totpSecret"]
            values = page["inputs"] | dict(
                totp=totp(user["otp_secret"]), userLabel="Synthetic validation"
            )
            values.pop("cancel", None)
            response = submit(browser, page["action"], values)
        else:
            page = form(response, "otp")
            if wrong_otp:
                bad = "000000" if totp(user["otp_secret"]) != "000000" else "999999"
                denied = submit(browser, page["action"], page["inputs"] | {"otp": bad})
                require(
                    denied.status_code == 200 and "code=" not in denied.headers.get("location", ""),
                    "wrong OTP denied",
                )
                page = form(denied, "otp")
                time.sleep(1.1)
            response = submit(
                browser,
                page["action"],
                page["inputs"] | {"otp": totp(user["otp_secret"])},
            )
        require(
            response.status_code in (302, 303),
            "MFA completion redirect status "
            + str(response.status_code)
            + (" enrollment" if "totpSecret" in fields else " OTP"),
        )
        user["last_otp_step"] = int(time.time()) // 30
        callback = urlsplit(response.headers["location"])
        require(
            callback._replace(query="", fragment="").geturl() == CALLBACKS[client_id],
            "exact callback",
        )
        query = parse_qs(callback.query)
        require(
            query.get("state") == [state] and len(query.get("code", [])) == 1,
            "state and code",
        )
        require(query.get("iss") == [dev.ISSUER], "authorization response issuer")
        return dict(code=query["code"][0], verifier=verifier, nonce=nonce, client_id=client_id)


def token_request(client, grant_type, client_id, **values):
    auth = (client_id, dev.credentials()["web_secret"]) if client_id == "sl-dlrbvp-web" else None
    return client.post(
        dev.ISSUER + "/protocol/openid-connect/token",
        auth=auth,
        data=dict(grant_type=grant_type, client_id=client_id, **values),
    )


def exchange(client, login_result, wrong_verifier=False):
    return token_request(
        client,
        "authorization_code",
        login_result["client_id"],
        code=login_result["code"],
        redirect_uri=CALLBACKS[login_result["client_id"]],
        code_verifier=secrets.token_urlsafe(32) if wrong_verifier else login_result["verifier"],
    )


def validated_tokens(client, verifier, login_result):
    response = exchange(client, login_result)
    require(response.status_code == 200, "code exchange")
    tokens = response.json()
    identity = verifier.verify(tokens["access_token"])
    # OTP enrollment establishes a factor for subsequent authentication; enrollment itself
    # must not be treated as an OTP authenticator execution by the registry boundary.
    require(identity.session_id and identity.auth_time > 0, "server session assurance")
    key = verifier._key(jwt.get_unverified_header(tokens["id_token"])["kid"])
    claims = jwt.decode(
        tokens["id_token"],
        key,
        algorithms=["RS256"],
        issuer=dev.ISSUER,
        audience=login_result["client_id"],
        options={"require": ["iss", "sub", "aud", "exp", "iat", "nonce"]},
    )
    require(
        claims["nonce"] == login_result["nonce"] and claims["sub"] == identity.subject,
        "ID token nonce",
    )
    return tokens, identity


def client_rejections():
    checks = 0
    with httpx.Client(timeout=10, trust_env=False, follow_redirects=False) as client:
        for client_id, callback in CALLBACKS.items():
            base = dict(
                client_id=client_id,
                redirect_uri=callback,
                response_type="code",
                scope="openid",
                state=secrets.token_urlsafe(32),
                code_challenge="a" * 43,
                code_challenge_method="S256",
            )
            for change in (
                {"redirect_uri": "https://untrusted.example.invalid/callback"},
                {"response_type": "token"},
                {"code_challenge_method": "plain"},
                {"code_challenge": None, "code_challenge_method": None},
            ):
                params = {k: v for k, v in (base | change).items() if v is not None}
                response = client.get(dev.ISSUER + "/protocol/openid-connect/auth", params=params)
                if response.status_code in (302, 303):
                    location = urlsplit(response.headers.get("location", ""))
                    require(
                        location._replace(query="", fragment="").geturl() == callback,
                        "rejection uses trusted callback",
                    )
                    result = parse_qs(location.query or location.fragment)
                    require(
                        "error" in result and "code" not in result and "access_token" not in result,
                        "invalid authorization request rejected",
                    )
                else:
                    require(
                        response.status_code in (400, 401), "invalid authorization request denied"
                    )
                checks += 1
    print(str(checks) + " live callback, implicit-grant and PKCE policy rejection checks passed.")


def main():
    client_rejections()
    admin = dev.Admin()
    settings = Settings(_env_file=dev.RUNTIME / "api.env")
    verifier = TokenVerifier(settings)
    records = []
    try:
        with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
            for client_id in CALLBACKS:
                user = create_user(admin)
                records.append(user)
                initial = login(user, client_id)
                validated_tokens(client, verifier, initial)
                attempt = login(user, client_id, wrong_otp=True)
                tokens, identity = validated_tokens(client, verifier, attempt)
                require(
                    set(identity.methods) >= {"pwd", "otp"},
                    "password and OTP assurance",
                )
                require(
                    exchange(client, attempt).status_code == 400,
                    "authorization code replay denied",
                )
                # Use a separate session after code-replay detection, which may revoke tokens.
                fresh = login(user, client_id)
                tokens, _ = validated_tokens(client, verifier, fresh)
                rotated = token_request(
                    client,
                    "refresh_token",
                    client_id,
                    refresh_token=tokens["refresh_token"],
                )
                require(rotated.status_code == 200, "refresh accepted")
                require(
                    rotated.json()["refresh_token"] != tokens["refresh_token"],
                    "refresh rotated",
                )
                reused = token_request(
                    client,
                    "refresh_token",
                    client_id,
                    refresh_token=tokens["refresh_token"],
                )
                require(reused.status_code == 400, "refresh reuse denied")
                bad_pkce = login(user, client_id)
                require(
                    exchange(client, bad_pkce, wrong_verifier=True).status_code == 400,
                    "wrong PKCE denied",
                )
                tokens, _ = validated_tokens(client, verifier, login(user, client_id))
                auth = (
                    (client_id, dev.credentials()["web_secret"])
                    if client_id == "sl-dlrbvp-web"
                    else None
                )
                logout = client.post(
                    dev.ISSUER + "/protocol/openid-connect/logout",
                    auth=auth,
                    data=dict(client_id=client_id, refresh_token=tokens["refresh_token"]),
                )
                require(logout.status_code == 204, "logout accepted")
                revoked = client.post(
                    dev.ISSUER + "/protocol/openid-connect/token/introspect",
                    auth=("sl-dlrbvp-api", dev.credentials()["api_secret"]),
                    data={"token": tokens["access_token"]},
                )
                require(
                    revoked.status_code == 200 and revoked.json().get("active") is False,
                    "logout invalidates session",
                )
                password = token_request(
                    client,
                    "password",
                    client_id,
                    username=user["username"],
                    password=user["password"],
                )
                require(password.status_code in (400, 401), "password grant disabled")
                print(
                    client_id
                    + ": login/enrollment, OTP, code/nonce/PKCE, refresh/reuse and logout passed."
                )
    finally:
        if records:
            dev.database_helper().private_file(
                dev.RUNTIME / ("validation-" + secrets.token_hex(8) + ".json"),
                json.dumps(records),
            )
        verifier.close()
        admin.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # HTTP bodies and exception strings can contain codes, tokens or user credentials.
        print("Live identity validation failed (" + type(error).__name__ + "); secrets withheld.")
        sys.exit(1)
