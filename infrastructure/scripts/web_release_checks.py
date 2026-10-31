#!/usr/bin/env python3
"""PR1-M10 web release checks: HTTP security headers and an automated accessibility pass.

    python infrastructure/scripts/web_release_checks.py headers
    python infrastructure/scripts/web_release_checks.py a11y [--public-id ID] [--certificate-number N]
    python infrastructure/scripts/web_release_checks.py all  [...]

Python 3.10+ standard library only; runs on the host against the running stack.

headers  Asserts the security headers of representative portal pages and API
         responses (CSP, frame and MIME-sniffing protection, referrer and
         permissions policy) and that HSTS is NOT claimed over plain HTTP.
a11y     Signs in through the REAL OIDC flow (portal -> Keycloak -> portal, own
         cookie jar, as web-auth-e2e.ps1 does) and fetches the server-rendered
         public, officer and administrator pages. For each page it checks:
         document language, one <h1>, no skipped heading levels, a <main>
         landmark, labelled <nav>, every form control labelled, image alt text,
         link and button text, no positive tabindex, unique ids, every form has
         a submit control, error notices announced (role=alert), tables with
         header cells, labelled SVG images; plus visible focus styles in the CSS.

AUTOMATED STATIC CHECKS ONLY. They do not establish WCAG conformance: no
keyboard-only walkthrough, screen reader or expert review is performed by this
script (SCREEN-READER VALIDATION NOT PERFORMED).

The synthetic user password comes from KEYCLOAK_DEMO_USER_PASSWORD or .env and
is never printed. Exit codes: 0 all checks passed, 1 a check failed, 2 usage
or connectivity error.
"""

from __future__ import annotations

import argparse
import html
import http.client
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from html.parser import HTMLParser

ROOT = pathlib.Path(__file__).resolve().parents[2]
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source",
        "track", "wbr"}


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
@dataclass
class Report:
    checks: int = 0
    failures: list[str] = field(default_factory=list)

    def check(self, name: str, condition: bool, detail: str = "") -> None:
        self.checks += 1
        print(f"  {'PASS' if condition else 'FAIL'}  {name}")
        if detail and (not condition or os.environ.get("VERBOSE")):
            print(f"        {detail[:300]}")
        if not condition:
            self.failures.append(name)


def heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


# ---------------------------------------------------------------------------
# HTTP with a manual, origin-keyed cookie jar and no automatic redirects
# ---------------------------------------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


@dataclass
class Response:
    status: int
    headers: http.client.HTTPMessage
    body: str

    def header(self, name: str) -> str:
        return self.headers.get(name, "") or ""


class Session:
    def __init__(self) -> None:
        self.jar: dict[str, dict[str, str]] = {}
        self.opener = urllib.request.build_opener(_NoRedirect)

    @staticmethod
    def origin(url: str) -> str:
        p = urllib.parse.urlsplit(url)
        return f"{p.scheme}://{p.netloc}"

    def request(self, url: str, data: dict[str, str] | None = None) -> Response:
        body = urllib.parse.urlencode(data).encode() if data is not None else None
        req = urllib.request.Request(url, data=body, method="POST" if body else "GET")  # noqa: S310
        cookies = self.jar.get(self.origin(url), {})
        if cookies:
            req.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()))
        if body:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with self.opener.open(req, timeout=60) as resp:  # noqa: S310
                status, headers, raw = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            status, headers, raw = exc.code, exc.headers, exc.read()
        for value in headers.get_all("Set-Cookie") or []:
            pair = value.split(";", 1)[0]
            if "=" in pair:
                name, val = pair.split("=", 1)
                expired = re.search(r"(?i)max-age=0|expires=thu, 01 jan 1970", value)
                bucket = self.jar.setdefault(self.origin(url), {})
                if expired or val == "":
                    bucket.pop(name.strip(), None)
                else:
                    bucket[name.strip()] = val.strip()
        return Response(status, headers, raw.decode("utf-8", errors="replace"))

    def follow(self, url: str, limit: int = 8) -> Response:
        for _ in range(limit):
            r = self.request(url)
            if r.status in (301, 302, 303, 307, 308) and r.header("Location"):
                url = urllib.parse.urljoin(url, r.header("Location"))
                continue
            return r
        raise RuntimeError(f"too many redirects from {url}")


def demo_password() -> str:
    value = os.environ.get("KEYCLOAK_DEMO_USER_PASSWORD", "")
    env = ROOT / ".env"
    if not value and env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("KEYCLOAK_DEMO_USER_PASSWORD="):
                value = line.split("=", 1)[1].strip()
    if not value:
        sys.exit("no synthetic user password (KEYCLOAK_DEMO_USER_PASSWORD or .env)")
    return value


def sign_in(web: str, username: str, password: str) -> Session:
    s = Session()
    begin = s.request(f"{web}/api/auth/login?redirectTo=/officer")
    if begin.status not in (302, 303, 307):
        raise RuntimeError(f"login did not redirect (HTTP {begin.status})")
    page = s.request(begin.header("Location"))
    match = re.search(r'<form[^>]*id="kc-form-login"[^>]*action="([^"]+)"', page.body) or re.search(
        r'<form[^>]*action="([^"]+)"[^>]*id="kc-form-login"', page.body
    )
    if match is None:
        raise RuntimeError("Keycloak login form not found")
    action = html.unescape(match.group(1))
    posted = s.request(action, {"username": username, "password": password, "credentialId": ""})
    if posted.status not in (302, 303) or "code=" not in posted.header("Location"):
        raise RuntimeError(f"Keycloak did not issue a code for {username} (HTTP {posted.status})")
    landed = s.follow(posted.header("Location"))
    if landed.status != 200:
        raise RuntimeError(f"portal callback ended in HTTP {landed.status}")
    return s


# ---------------------------------------------------------------------------
# A tiny DOM, enough for structural accessibility checks
# ---------------------------------------------------------------------------
@dataclass
class Node:
    tag: str
    attrs: dict[str, str]
    parent: Node | None = None
    children: list[Node] = field(default_factory=list)
    text: list[str] = field(default_factory=list)

    def all_text(self) -> str:
        parts = list(self.text)
        for child in self.children:
            parts.append(child.all_text())
            if child.tag == "img" and child.attrs.get("alt"):
                parts.append(child.attrs["alt"])
        return " ".join(p for p in parts if p).strip()

    def walk(self):  # type: ignore[no-untyped-def]
        yield self
        for child in self.children:
            yield from child.walk()

    def ancestors(self):  # type: ignore[no-untyped-def]
        node = self.parent
        while node is not None:
            yield node
            node = node.parent


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#document", {})
        self.current = self.root

    def handle_starttag(self, tag, attrs):  # type: ignore[no-untyped-def]
        node = Node(tag, {k: (v or "") for k, v in attrs}, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):  # type: ignore[no-untyped-def]
        self.current.children.append(Node(tag, {k: (v or "") for k, v in attrs}, self.current))

    def handle_endtag(self, tag):  # type: ignore[no-untyped-def]
        node = self.current
        while node is not None and node.tag != tag:
            node = node.parent
        if node is not None and node.parent is not None:
            self.current = node.parent

    def handle_data(self, data):  # type: ignore[no-untyped-def]
        if data.strip() and self.current.tag not in ("script", "style"):
            self.current.text.append(data.strip())


def parse(markup: str) -> Node:
    builder = _Builder()
    builder.feed(markup)
    return builder.root


def a11y_problems(markup: str) -> list[str]:
    doc = parse(markup)
    nodes = list(doc.walk())
    problems: list[str] = []
    html_el = next((n for n in nodes if n.tag == "html"), None)
    if html_el is None or not html_el.attrs.get("lang"):
        problems.append("document has no lang attribute")
    title = next((n for n in nodes if n.tag == "title"), None)
    if title is None or not title.all_text():
        problems.append("document has no <title>")
    h1 = [n for n in nodes if n.tag == "h1"]
    if len(h1) != 1:
        problems.append(f"expected exactly one <h1>, found {len(h1)}")
    last = 0
    for n in nodes:
        if re.fullmatch(r"h[1-6]", n.tag):
            level = int(n.tag[1])
            if last and level > last + 1:
                problems.append(f"heading level skips from h{last} to h{level}: {n.all_text()[:40]!r}")
            last = level
            if not n.all_text():
                problems.append(f"empty <{n.tag}>")
    if sum(1 for n in nodes if n.tag == "main") != 1:
        problems.append("expected exactly one <main> landmark")
    for n in nodes:
        if n.tag == "nav" and not (n.attrs.get("aria-label") or n.attrs.get("aria-labelledby")):
            problems.append("<nav> without an accessible name")
    ids = [n.attrs["id"] for n in nodes if n.attrs.get("id")]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        problems.append(f"duplicate ids: {', '.join(dupes[:5])}")
    labelled_for = {n.attrs.get("for") for n in nodes if n.tag == "label"}
    for n in nodes:
        if n.tag in ("input", "select", "textarea"):
            kind = n.attrs.get("type", "text").lower()
            if kind in ("hidden", "submit", "button", "reset", "image"):
                continue
            named = (
                n.attrs.get("aria-label")
                or n.attrs.get("aria-labelledby")
                or (n.attrs.get("id") and n.attrs["id"] in labelled_for)
                or any(a.tag == "label" for a in n.ancestors())
            )
            if not named:
                problems.append(f"unlabelled <{n.tag} name={n.attrs.get('name')!r}>")
        if n.tag == "img":
            hidden = n.attrs.get("aria-hidden") == "true" or n.attrs.get("role") == "presentation"
            if "alt" not in n.attrs or (not n.attrs["alt"].strip() and not hidden):
                problems.append(f"<img> without alt text (src={n.attrs.get('src', '')[:40]!r})")
        if n.tag == "a" and "href" in n.attrs:
            if not (n.all_text() or n.attrs.get("aria-label")):
                problems.append(f"link without text (href={n.attrs['href'][:60]!r})")
            if n.attrs["href"] in ("#", "javascript:void(0)"):
                problems.append("link with a placeholder href")
        if n.tag == "button" and not (n.all_text() or n.attrs.get("aria-label")):
            problems.append("button without text")
        tabindex = n.attrs.get("tabindex")
        if tabindex and tabindex.lstrip("-").isdigit() and int(tabindex) > 0:
            problems.append(f"positive tabindex on <{n.tag}>")
        if n.tag in ("div", "span") and any(k.startswith("on") for k in n.attrs):
            problems.append(f"<{n.tag}> with an event handler (not keyboard accessible)")
        if n.tag == "form":
            controls = [
                c for c in n.walk()
                if (c.tag == "button" and c.attrs.get("type", "submit") == "submit")
                or (c.tag == "input" and c.attrs.get("type") in ("submit", "image"))
            ]
            if not controls:
                problems.append(f"<form action={n.attrs.get('action', '')[:50]!r}> has no submit control")
        if n.tag == "table" and not any(c.tag == "th" for c in n.walk()):
            problems.append("<table> without header cells")
        if n.tag == "svg" and n.attrs.get("role") == "img" and not (
            n.attrs.get("aria-label") or n.attrs.get("aria-labelledby")
        ):
            problems.append("<svg role=img> without an accessible name")
        classes = n.attrs.get("class", "").split()
        # An error shown after an action must be announced (alert/status); a static
        # explanatory notice on a record page is marked as a note.
        if "notice--error" in classes and n.attrs.get("role") not in ("alert", "status", "note"):
            problems.append(f"error notice without a role (alert/status/note): {n.all_text()[:50]!r}")
    return problems


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------
def run_headers(report: Report, web: str, api: str) -> None:
    heading("Security headers: web portal")
    anon = Session()
    for path in ("/", "/verify", "/sign-in", "/status", "/verify/number?certificateNumber=X"):
        r = anon.request(f"{web}{path}")
        csp = r.header("Content-Security-Policy")
        report.check(
            f"{path}: CSP restricts framing, objects, base URI and form targets",
            all(d in csp for d in ("frame-ancestors 'none'", "object-src 'none'",
                                   "base-uri 'self'", "form-action 'self'", "default-src 'self'")),
            csp or "no CSP",
        )
        report.check(
            f"{path}: nosniff, DENY framing, referrer and permissions policy",
            r.header("X-Content-Type-Options") == "nosniff"
            and r.header("X-Frame-Options") == "DENY"
            and r.header("Referrer-Policy") == "strict-origin-when-cross-origin"
            and "camera=()" in r.header("Permissions-Policy"),
        )
        report.check(f"{path}: no 'unsafe-eval' in production", "unsafe-eval" not in csp)
        report.check(f"{path}: no HSTS claimed over plain HTTP",
                     not r.header("Strict-Transport-Security"))
        report.check(f"{path}: no X-Powered-By", not r.header("X-Powered-By"))
    heading("Security headers: API")
    for path, expected in (
        ("/health", 200),
        ("/api/v1/me", 401),
        ("/api/v1/no-such-route", 404),
        (f"/api/v1/public/certificates/{'H' * 32}", 200),
    ):
        r = anon.request(f"{api}{path}")
        report.check(
            f"API {path}: HTTP {expected} with nosniff, DENY, no-referrer and a deny-all CSP",
            r.status == expected
            and r.header("X-Content-Type-Options") == "nosniff"
            and r.header("X-Frame-Options") == "DENY"
            and r.header("Referrer-Policy") == "no-referrer"
            and "default-src 'none'" in r.header("Content-Security-Policy"),
            f"status={r.status} csp={r.header('Content-Security-Policy')}",
        )
        report.check(f"API {path}: no HSTS over plain HTTP", not r.header("Strict-Transport-Security"))


def check_page(report: Report, label: str, response: Response) -> None:
    if response.status != 200:
        report.check(f"{label}: page renders (HTTP 200)", False, f"HTTP {response.status}")
        return
    problems = a11y_problems(response.body)
    report.check(f"{label}: no structural accessibility problem", not problems, "; ".join(problems))


#: Officer listing pages. The default transfer queue lists only open transfers, so the
#: decided ones are listed through the status filter; together they reach every kind.
OFFICER_LISTING_PAGES: tuple[str, ...] = (
    "/officer",
    "/officer/queue",
    "/officer/transfers",
)
_DISCOVERY_PAGES: tuple[str, ...] = (
    "/officer",
    "/officer/queue",
    "/officer/transfers",
    "/officer/transfers?status=APPROVED",
    "/officer/transfers?status=REJECTED",
)
NATIONAL_PAGES: tuple[str, ...] = (
    "/admin",
    "/admin/blockchain",
    "/access/users",
    "/access/organizations",
)
COMPLIANCE_PAGES: tuple[str, ...] = (
    "/compliance",
    "/compliance/audit",
    "/compliance/reports",
)
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
#: How many application detail pages may be opened to find survey and parcel links.
_APPLICATION_SCAN_LIMIT = 40


def _links(body: str, kind: str) -> list[str]:
    """Distinct `/officer/<kind>/<uuid>` links in document order."""
    return list(dict.fromkeys(re.findall(rf'href="(/officer/{kind}/{_UUID})"', body)))


def discover_officer_detail_pages(session: Session, web: str) -> list[tuple[str, str | None]]:
    """One detail page of every kind, chosen deterministically.

    PR1-M10 took the first link found on each listing, so the pages checked depended
    on listing order and data, and after the PR1 UI redesign survey and parcel pages
    silently dropped out. Here every kind is always attempted: applications and
    transfers come from the listings (document order), surveys and parcels from the
    first applications that carry them, certificates from the parcel page, then from
    transfer pages. A kind that cannot be found is reported, not skipped.
    """
    listing = "".join(session.request(f"{web}{p}").body for p in _DISCOVERY_PAGES)
    applications = _links(listing, "applications")
    transfers = _links(listing, "transfers")
    found: dict[str, str | None] = {"surveys": None, "parcels": None, "certificates": None}
    for path in applications[:_APPLICATION_SCAN_LIMIT]:
        body = session.request(f"{web}{path}").body
        for kind in ("surveys", "parcels"):
            if found[kind] is None:
                hits = _links(body, kind)
                found[kind] = hits[0] if hits else None
        if found["surveys"] and found["parcels"]:
            break
    sources = ([found["parcels"]] if found["parcels"] else []) + transfers[:20]
    for path in sources:
        hits = _links(session.request(f"{web}{path}").body, "certificates")
        if hits:
            found["certificates"] = hits[0]
            break
    return [
        ("/officer/applications/<id>", applications[0] if applications else None),
        ("/officer/transfers/<id>", transfers[0] if transfers else None),
        ("/officer/surveys/<id>", found["surveys"]),
        ("/officer/parcels/<id>", found["parcels"]),
        ("/officer/certificates/<id>", found["certificates"]),
    ]


def discover_access_detail_pages(session: Session, web: str) -> list[str]:
    """The first user detail page listed in the access directory, if any."""
    body = session.request(f"{web}/access/users").body
    hits = list(dict.fromkeys(re.findall(rf'href="(/access/users/{_UUID})"', body)))
    return hits[:1]


#: PR2-M2 rights-register pages (officer with group:view / right:view).
REGISTER_PAGES: tuple[str, ...] = ("/register", "/register/groups")


def discover_register_detail_pages(session: Session, web: str) -> list[tuple[str, str | None]]:
    """The first group detail page, and the parcel register reached from a parcel page."""
    groups = re.findall(rf'href="(/register/groups/{_UUID})"', session.request(f"{web}/register/groups").body)
    parcel = None
    for label, path in discover_officer_detail_pages(session, web):
        if label == "/officer/parcels/<id>" and path is not None:
            hits = re.findall(rf'href="(/register/parcels/{_UUID})"', session.request(f"{web}{path}").body)
            parcel = hits[0] if hits else None
    return [
        ("/register/groups/<id>", groups[0] if groups else None),
        ("/register/parcels/<id>", parcel),
    ]


#: PR2-M3 cadastral-quality listings (land officer: survey:assign / correction:*).
CADASTRE_PAGES: tuple[str, ...] = ("/officer/resurvey-cases", "/officer/boundary-proposals")


def discover_cadastre_detail_pages(session: Session, web: str) -> list[tuple[str, str | None]]:
    """The first resurvey case, the first boundary proposal and the GIS workspace of the
    first case's parcel (all created by the PR2-M3 integration suite)."""
    cases = re.findall(
        rf'href="(/officer/resurvey-cases/{_UUID})"',
        session.request(f"{web}/officer/resurvey-cases").body,
    )
    proposals = re.findall(
        rf'href="(/officer/boundary-proposals/{_UUID})"',
        session.request(f"{web}/officer/boundary-proposals").body,
    )
    gis = None
    if cases:
        hits = re.findall(rf'href="(/officer/parcels/{_UUID}/gis)"', session.request(f"{web}{cases[0]}").body)
        gis = hits[0] if hits else None
    return [
        ("/officer/resurvey-cases/<id>", cases[0] if cases else None),
        ("/officer/boundary-proposals/<id>", proposals[0] if proposals else None),
        ("/officer/parcels/<id>/gis", gis),
    ]


def run_a11y(report: Report, web: str, public_id: str | None, number: str | None) -> None:
    heading("Accessibility (automated static checks): public pages")
    anon = Session()
    pages = ["/", "/verify", "/sign-in", "/status", "/sign-in?error=state_mismatch",
             "/verify/number?certificateNumber=", "/not-authorised"]
    if number:
        pages.append(f"/verify/number?certificateNumber={urllib.parse.quote(number)}")
    if public_id:
        pages.append(f"/verify/{public_id}")
    pages.append(f"/verify/{'H' * 32}")
    for path in pages:
        check_page(report, path, anon.request(f"{web}{path}"))

    heading("Accessibility (automated static checks): officer and administrator pages")
    password = demo_password()
    try:
        officer = sign_in(web, "fatmata.officer", password)
        national = sign_in(web, "admin.national", password)
    except RuntimeError as exc:
        report.check("sign in through the real OIDC flow", False, str(exc))
        return
    report.check("officer and national administrator signed in through the real OIDC flow", True)
    for path in OFFICER_LISTING_PAGES:
        check_page(report, path, officer.request(f"{web}{path}"))
    for label, path in discover_officer_detail_pages(officer, web):
        if path is None:
            # Deterministic coverage (PR2-M1): every detail-page kind must be checked.
            # A kind that cannot be reached is a failure, never a silent skip.
            report.check(f"{label}: a detail page is reachable for the check", False,
                         "no link of this kind was found in the officer listings")
        else:
            check_page(report, label, officer.request(f"{web}{path}"))
    for path in REGISTER_PAGES:
        check_page(report, path, officer.request(f"{web}{path}"))
    for label, path in discover_register_detail_pages(officer, web):
        if path is None:
            report.check(f"{label}: a register page is reachable for the check", False,
                         "no link of this kind was found")
        else:
            check_page(report, label, officer.request(f"{web}{path}"))
    for path in NATIONAL_PAGES:
        check_page(report, path, national.request(f"{web}{path}"))
    for path in discover_access_detail_pages(national, web):
        check_page(report, "/access/users/<id>", national.request(f"{web}{path}"))
    try:
        compliance = sign_in(web, "lfc.audit", password)
    except RuntimeError as exc:
        report.check("compliance officer signed in through the real OIDC flow", False, str(exc))
        compliance = None
    if compliance is not None:
        for path in COMPLIANCE_PAGES:
            check_page(report, path, compliance.request(f"{web}{path}"))
    # PR2-M3 cadastral-quality pages: the officer's resurvey / proposal / GIS pages, and the
    # QA surveyor's QA queue and QA detail page. Every kind must be reached.
    for path in CADASTRE_PAGES:
        check_page(report, path, officer.request(f"{web}{path}"))
    for label, path in discover_cadastre_detail_pages(officer, web):
        if path is None:
            report.check(f"{label}: a cadastral-quality page is reachable for the check", False,
                         "no link of this kind was found")
        else:
            check_page(report, label, officer.request(f"{web}{path}"))
    try:
        qa = sign_in(web, "surveyor.wau", password)
    except RuntimeError as exc:
        report.check("QA surveyor signed in through the real OIDC flow", False, str(exc))
        qa = None
    if qa is not None:
        queue = qa.request(f"{web}/survey-qa")
        check_page(report, "/survey-qa", queue)
        surveys = re.findall(rf'href="(/survey-qa/surveys/{_UUID})"', queue.body)
        if surveys:
            check_page(report, "/survey-qa/surveys/<id>", qa.request(f"{web}{surveys[0]}"))
        else:
            report.check("/survey-qa/surveys/<id>: a QA page is reachable for the check", False,
                         "no survey link in the QA queue")

    heading("Accessibility: focus visibility in the stylesheet")
    css = (ROOT / "apps" / "web" / "src" / "app" / "globals.css").read_text(encoding="utf-8")
    report.check(
        "links, buttons and form controls have a visible :focus-visible outline",
        all(sel in css for sel in ("a:focus-visible", "button:focus-visible",
                                   "input:focus-visible", "select:focus-visible",
                                   "textarea:focus-visible")),
    )
    report.check("no rule removes the focus outline", not re.search(r"outline\s*:\s*(none|0)\b", css))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("mode", choices=["headers", "a11y", "all"])
    parser.add_argument("--web", default="http://localhost:3000")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--public-id", help="a known certificate public verification id")
    parser.add_argument("--certificate-number", help="a known certificate number")
    args = parser.parse_args(argv)
    report = Report()
    print("SL-DLRBVP web release checks (PR1-M10). PROTOTYPE, synthetic data.")
    try:
        if args.mode in ("headers", "all"):
            run_headers(report, args.web.rstrip("/"), args.api.rstrip("/"))
        if args.mode in ("a11y", "all"):
            run_a11y(report, args.web.rstrip("/"), args.public_id, args.certificate_number)
    except (OSError, urllib.error.URLError) as exc:
        print(f"WEB RELEASE CHECKS ERROR - {type(exc).__name__}: {exc}")
        return 2
    print()
    if report.failures:
        print(f"WEB RELEASE CHECKS FAILED - {len(report.failures)} of {report.checks} checks failed")
        return 1
    print(f"WEB RELEASE CHECKS PASSED - all {report.checks} checks")
    print("Automated static checks only: not a WCAG conformance claim. "
          "SCREEN-READER VALIDATION NOT PERFORMED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
