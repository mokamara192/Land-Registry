"""PR2-M1 portal access checks: permission-based page guards agree with the API.

    python infrastructure/scripts/web_m1_access_checks.py [--web URL] [--api URL] [--keycloak URL]

Python 3.10+ standard library only; runs on the host against the running stack.

For every synthetic user below this script:

1. signs in to the portal through the REAL OIDC flow (own cookie jar);
2. checks where `/portal` sends them (the workspace their CURRENT permissions open);
3. opens every protected portal page and records whether the page admitted them
   (HTTP 200) or redirected them to /not-authorised;
4. obtains a real token for the same user (test-harness client, PROTOTYPE ONLY) and
   calls the API endpoint behind that page, and asserts the page decision and the API
   decision AGREE (admitted <=> 2xx);
5. proves a direct form POST to an administration route by an unpermitted user is
   refused by the API (the portal only forwards; it cannot grant).

The synthetic password and the test-harness secret come from the environment or .env
and are never printed; no token is printed. Exit codes: 0 all passed, 1 a check failed,
2 usage or connectivity error.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
from datetime import datetime, timezone
import urllib.parse
import urllib.request

from web_release_checks import ROOT, Report, Session, demo_password, heading, sign_in

#: page -> the API call whose guard the page guard mirrors (None: page-only check).
PAGES: dict[str, str | None] = {
    "/officer": "/api/v1/officer/review-queue?page=1&pageSize=1",
    "/officer/queue": "/api/v1/officer/review-queue?page=1&pageSize=1",
    "/officer/transfers": "/api/v1/officer/transfers?page=1&pageSize=1",
    "/admin": "/api/v1/blockchain/status",
    "/admin/blockchain": "/api/v1/blockchain/status",
    "/access/users": "/api/v1/admin/users?page=1&pageSize=1",
    "/access/organizations": "/api/v1/admin/organizations",
    "/compliance": None,
    "/compliance/audit": "/api/v1/compliance/audit-events?page=1&pageSize=1",
    "/compliance/reports": "/api/v1/compliance/registry-summary",
    # PR2-M2 rights register
    "/register": "/api/v1/land-register/reference",
    "/register/groups": "/api/v1/landholding-groups?page=1&pageSize=1",
    # PR2-M3 technical QA, resurvey cases, boundary-correction proposals
    "/survey-qa": "/api/v1/survey-qa/queue?page=1&pageSize=1",
    "/officer/resurvey-cases": "/api/v1/resurvey-cases?page=1&pageSize=1",
    "/officer/boundary-proposals": "/api/v1/boundary-corrections?page=1&pageSize=1",
}

#: PR2-M2 register pages (admitted together with /register and /register/groups).
REGISTER_PAGES = {"/register", "/register/groups"}
#: PR2-M3 resurvey and proposal pages (survey:assign / survey:review / correction:*).
CADASTRE_PAGES = {"/officer/resurvey-cases", "/officer/boundary-proposals"}

#: username -> (expected /portal destination, pages that must admit the user).
USERS: dict[str, tuple[str, set[str]]] = {
    "admin.national": (
        "/admin",
        {
            "/admin",
            "/admin/blockchain",
            "/officer/transfers",
            "/access/users",
            "/access/organizations",
            "/compliance",
            "/compliance/audit",
            "/compliance/reports",
            *REGISTER_PAGES,
        },
    ),
    "fatmata.officer": (
        "/officer",
        {
            "/officer",
            "/officer/queue",
            "/officer/transfers",
            "/access/organizations",
            *REGISTER_PAGES,
            *CADASTRE_PAGES,
        },
    ),
    "officer.wau": (
        "/officer",
        {
            "/officer",
            "/officer/queue",
            "/officer/transfers",
            "/access/organizations",
            *REGISTER_PAGES,
            *CADASTRE_PAGES,
        },
    ),
    "saidu.district": (
        "/officer",
        {
            "/officer",
            "/officer/queue",
            "/access/users",
            "/access/organizations",
            "/compliance",
            "/compliance/audit",
            "/compliance/reports",
            *REGISTER_PAGES,
            # PR2-M3: survey:assign and correction:request (district officers)
            *CADASTRE_PAGES,
        },
    ),
    "lfc.audit": (
        "/compliance",
        {"/compliance", "/compliance/audit", "/compliance/reports", "/access/organizations", *REGISTER_PAGES},
    ),
    "lfc.finance": ("/compliance", {"/compliance", "/access/organizations"}),
    "aminata.citizen": ("/not-authorised", set()),
    "musa.surveyor": ("/not-authorised", set()),
    # PR2-M3: the WAU QA surveyor (QA grants through an active surveyor membership).
    "surveyor.wau": ("/survey-qa", {"/survey-qa"}),
    "noroles.test": ("/not-authorised", set()),
}


def env_value(name: str, default: str = "") -> str:
    import os

    value = os.environ.get(name, "")
    env = ROOT / ".env"
    if not value and env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                value = line.split("=", 1)[1].strip()
    return value or default


def token_for(keycloak: str, username: str, password: str) -> str:
    realm = env_value("KEYCLOAK_REALM", "sl-dlrbvp")
    data = urllib.parse.urlencode(
        {
            "grant_type": "password",
            "client_id": env_value("KEYCLOAK_TEST_CLIENT_ID", "sl-dlrbvp-test-harness"),
            "client_secret": env_value("KEYCLOAK_TEST_CLIENT_SECRET"),
            "username": username,
            "password": password,
            "scope": "openid profile email",
        }
    ).encode()
    url = f"{keycloak}/realms/{realm}/protocol/openid-connect/token"
    request = urllib.request.Request(url, data=data, method="POST")  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as resp:  # noqa: S310
        return str(json.loads(resp.read())["access_token"])


def api_status(api: str, path: str, token: str) -> tuple[int, dict]:  # type: ignore[type-arg]
    request = urllib.request.Request(f"{api}{path}", headers={"Authorization": f"Bearer {token}"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, json.loads(exc.read() or b"{}")
        except ValueError:
            return exc.code, {}


def post_form(session: Session, web: str, path: str, fields: dict[str, str]) -> tuple[int, str]:
    """A same-origin form POST, as a browser would send it (Origin header set)."""
    body = urllib.parse.urlencode(fields).encode()
    request = urllib.request.Request(f"{web}{path}", data=body, method="POST")  # noqa: S310
    cookies = session.jar.get(Session.origin(web), {})
    request.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()))
    request.add_header("Content-Type", "application/x-www-form-urlencoded")
    request.add_header("Origin", Session.origin(web))
    try:
        with session.opener.open(request, timeout=60) as resp:  # noqa: S310
            return resp.status, resp.headers.get("Location", "") or ""
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Location", "") or ""


def page_admits(session: Session, web: str, path: str) -> tuple[bool, str]:
    response = session.request(f"{web}{path}")
    if response.status == 200:
        return True, "200"
    location = response.header("Location")
    return False, f"HTTP {response.status} -> {location}"


def run(report: Report, web: str, api: str, keycloak: str) -> None:
    password = demo_password()
    tokens: dict[str, str] = {}
    for username, (landing, admitted) in USERS.items():
        heading(f"{username}")
        session = sign_in(web, username, password)
        report.check(f"{username}: signed in through the real OIDC flow", True)
        portal = session.request(f"{web}/portal")
        location = portal.header("Location")
        report.check(
            f"{username}: /portal sends to {landing}",
            portal.status in (302, 303, 307, 308) and urllib.parse.urlsplit(location).path == landing,
            f"HTTP {portal.status} -> {location}",
        )
        tokens[username] = token_for(keycloak, username, password)
        for page, api_path in PAGES.items():
            admits, detail = page_admits(session, web, page)
            expected = page in admitted
            report.check(
                f"{username}: {page} {'admits' if expected else 'refuses'}",
                admits == expected,
                detail,
            )
            if not admits:
                report.check(
                    f"{username}: {page} refusal goes to /not-authorised",
                    "/not-authorised" in detail,
                    detail,
                )
            if api_path is not None:
                status, _ = api_status(api, api_path, tokens[username])
                report.check(
                    f"{username}: {page} agrees with API {api_path.split('?')[0]} (HTTP {status})",
                    (200 <= status < 300) == admits,
                    f"page admits={admits}, api={status}",
                )

    heading("Direct POST bypass attempts")
    admin_token = tokens["admin.national"]
    _, listed = api_status(api, "/api/v1/admin/users?q=officer.war", admin_token)
    target = next((i["id"] for i in listed.get("items", []) if i["username"] == "officer.war"), None)
    report.check("officer.war has a registry account", target is not None)
    if target is None:
        return
    _, account = api_status(api, f"/api/v1/admin/users/{target}", admin_token)
    for username in ("officer.wau", "lfc.audit", "saidu.district"):
        session = sign_in(web, username, password)
        status, location = post_form(
            session,
            web,
            f"/access/users/{target}/actions",
            {
                "action": "SET_STATUS",
                "status": "DISABLED",
                "reason": "PR2-M1 web bypass probe",
                "expectedVersion": str(account.get("version", 1)),
            },
        )
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
        report.check(
            f"{username}: direct POST to disable officer.war is refused by the API",
            status == 303 and "error" in query and "result" not in query,
            f"HTTP {status} -> {location}",
        )
    _, after = api_status(api, f"/api/v1/admin/users/{target}", admin_token)
    report.check(
        "officer.war is still ACTIVE after the bypass attempts",
        after.get("accountStatus") == "ACTIVE",
        str(after.get("accountStatus")),
    )
    cross = sign_in(web, "officer.wau", password)
    status, location = post_form(
        cross, web, "/access/users/not-a-uuid/actions", {"action": "SET_STATUS", "reason": "probe"}
    )
    report.check("a malformed id is a 404 from the portal", status == 404, f"HTTP {status}")
    foreign = urllib.request.Request(  # noqa: S310
        f"{web}/access/users/{target}/actions",
        data=b"action=SET_STATUS&status=DISABLED&reason=csrf+probe&expectedVersion=1",
        method="POST",
        headers={"Origin": "http://attacker.invalid", "Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with cross.opener.open(foreign, timeout=30) as resp:  # noqa: S310
            code = resp.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    report.check("a cross-site form POST is refused (403)", code == 403, f"HTTP {code}")
    run_register(report, web, api, password, tokens)
    run_cadastre(report, web, api, password, tokens)


def run_cadastre(
    report: Report, web: str, api: str, password: str, tokens: dict[str, str]
) -> None:
    """PR2-M3: a direct QA form POST by a user without a QA grant, and WAR access to a WAU
    resurvey case or proposal, are refused by the API; nothing changes."""
    heading("PR2-M3 survey QA, resurvey cases, proposals: direct POST and cross-district")
    qa = tokens["surveyor.wau"]
    _, queue = api_status(api, "/api/v1/survey-qa/queue?pageSize=1", qa)
    items = queue.get("items") or []
    report.check("the WAU QA queue has a survey to probe", bool(items), str(queue.get("total")))
    if items:
        survey = items[0]
        officer = sign_in(web, "fatmata.officer", password)
        status, location = post_form(
            officer,
            web,
            f"/survey-qa/surveys/{survey['surveyId']}/actions",
            {"action": "START_QA", "expectedSurveyVersion": str(survey["captureVersion"])},
        )
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
        report.check(
            "fatmata.officer (no QA grant): a direct QA form POST is refused by the API",
            status == 303 and query.get("error") == ["forbidden"],
            f"HTTP {status} -> {location}",
        )
        _, after = api_status(api, f"/api/v1/survey-qa/surveys/{survey['surveyId']}", qa)
        report.check(
            "the probed survey's QA state is unchanged",
            after.get("status") == survey["status"],
            f"{survey['status']} -> {after.get('status')}",
        )
    war = sign_in(web, "officer.war", password)
    wau = tokens["officer.wau"]
    _, cases = api_status(api, "/api/v1/resurvey-cases?pageSize=1", wau)
    _, proposals = api_status(api, "/api/v1/boundary-corrections?pageSize=1", wau)
    for kind, listing, path in (
        ("resurvey case", cases, "/officer/resurvey-cases/{}"),
        ("boundary proposal", proposals, "/officer/boundary-proposals/{}"),
    ):
        records = listing.get("items") or []
        report.check(f"a WAU {kind} exists to probe", bool(records), str(listing.get("total")))
        if not records:
            continue
        record = records[0]
        reference = record.get("caseRef") or record.get("proposalRef") or ""
        page = war.request(f"{web}{path.format(record['id'])}")
        report.check(
            f"officer.war: the WAU {kind} page shows no record data",
            reference not in page.body and "403" in page.body,
            f"HTTP {page.status}",
        )
    status, _ = post_form(war, web, "/officer/resurvey-cases/not-a-uuid/actions", {"action": "CLOSE_CASE"})
    report.check("a malformed resurvey case id is a 404 from the portal", status == 404, f"HTTP {status}")
    foreign = urllib.request.Request(  # noqa: S310
        f"{web}/officer/resurvey-cases/create",
        data=b"parcelRef=SL-WAU-000001&reason=csrf+probe",
        method="POST",
        headers={"Origin": "http://attacker.invalid", "Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with war.opener.open(foreign, timeout=30) as resp:  # noqa: S310
            code = resp.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    report.check("a cross-site resurvey-case form POST is refused (403)", code == 403, f"HTTP {code}")


def run_register(
    report: Report, web: str, api: str, password: str, tokens: dict[str, str]
) -> None:
    """PR2-M2: direct POSTs to the register forms cannot bypass the API, and a group page
    for another district renders no group data."""
    heading("PR2-M2 rights register: direct POST and cross-district attempts")
    wau = tokens["officer.wau"]
    _, groups = api_status(api, "/api/v1/landholding-groups?pageSize=1&status=ACTIVE", wau)
    items = groups.get("items", [])
    report.check("a WAU landholding group exists (from the integration suite)", bool(items))
    if not items:
        return
    group = items[0]
    _, persons = api_status(api, "/api/v1/land-register/persons?q=Synthetic", wau)
    person = (persons.get("items") or [{"id": "00000000-0000-4000-8000-000000000000"}])[0]["id"]
    _, before = api_status(api, f"/api/v1/landholding-groups/{group['id']}", wau)
    today = datetime.now(timezone.utc).date().isoformat()  # noqa: UP017 - Python 3.10 host
    for username in ("officer.war", "lfc.finance", "aminata.citizen"):
        session = sign_in(web, username, password)
        status, location = post_form(
            session,
            web,
            f"/register/groups/{group['id']}/actions",
            {"action": "ADD_MEMBER", "personId": person, "category": "MEMBER", "startDate": today},
        )
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
        report.check(
            f"{username}: direct POST to add a member to a WAU group is refused by the API",
            status == 303 and "error" in query and "result" not in query,
            f"HTTP {status} -> {location}",
        )
        page = session.request(f"{web}/register/groups/{group['id']}")
        report.check(
            f"{username}: the WAU group page shows no group data",
            group["groupRef"] not in page.body and group["name"] not in page.body,
            f"HTTP {page.status}",
        )
    _, after = api_status(api, f"/api/v1/landholding-groups/{group['id']}", wau)
    report.check(
        "the WAU group's members are unchanged after the attempts",
        len(after.get("members", [])) == len(before.get("members", [])),
        f"{len(before.get('members', []))} -> {len(after.get('members', []))}",
    )
    officer = sign_in(web, "officer.wau", password)
    status, location = post_form(
        officer,
        web,
        "/register/parcels/00000000-0000-4000-8000-0000000000ac/actions",
        {"action": "END_RIGHT", "rightId": person, "effectiveTo": today, "reason": "probe"},
    )
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    report.check(
        "officer.wau (no right:end grant): a direct end-right POST is refused by the API",
        status == 303 and "error" in query,
        f"HTTP {status} -> {location}",
    )
    status, _ = post_form(officer, web, "/register/groups/not-a-uuid/actions", {"action": "ADD_MEMBER"})
    report.check("a malformed group id is a 404 from the portal", status == 404, f"HTTP {status}")
    foreign = urllib.request.Request(  # noqa: S310
        f"{web}/register/groups/create",
        data=b"name=csrf+probe&classificationCode=FAMILY",
        method="POST",
        headers={"Origin": "http://attacker.invalid", "Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with officer.opener.open(foreign, timeout=30) as resp:  # noqa: S310
            code = resp.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    report.check("a cross-site register form POST is refused (403)", code == 403, f"HTTP {code}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--web", default="http://localhost:3000")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--keycloak", default="http://localhost:8080")
    args = parser.parse_args(argv)
    report = Report()
    print("SL-DLRBVP PR2-M1 portal access checks. PROTOTYPE, synthetic data.")
    try:
        run(report, args.web.rstrip("/"), args.api.rstrip("/"), args.keycloak.rstrip("/"))
    except (OSError, urllib.error.URLError, RuntimeError) as exc:
        print(f"WEB M1 ACCESS CHECKS ERROR - {type(exc).__name__}: {exc}")
        return 2
    print()
    if report.failures:
        print(f"WEB M1 ACCESS CHECKS FAILED - {len(report.failures)} of {report.checks} checks failed")
        return 1
    print(f"WEB M1 ACCESS CHECKS PASSED - all {report.checks} checks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
