#!/usr/bin/env python3
"""SL-DLRBVP canonical stack health check (cross-platform).

Verifies the development stack against the PR1-M1 foundation exit criterion,
PR1-M2 identity-usability gate, and PR1-M3 schema gate: every core service
starts, the services communicate as designed, the database is migrated to the
revision the API expects, and every defined health/readiness check passes.

This is deliberately an end-to-end check rather than a container-status read. A
container reporting "healthy" does not prove the API can reach PostGIS, or that
the web app can reach the API, or that Keycloak issues tokens that authorise
anyone.

Runs on Windows, Linux, WSL and macOS with only the Python 3.10+ standard
library and the Docker CLI. PowerShell is NOT required. Canonical entry point:

    pnpm health
    # or directly
    python3 infrastructure/scripts/health_check.py      (python on Windows)

`infrastructure/scripts/health-check.ps1` is a thin Windows convenience wrapper
that delegates to this file; the checks themselves live only here.

Exit codes: 0 all checks passed, 1 one or more checks failed, 2 usage error.

PROTOTYPE: operates against a synthetic-data development environment.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

REQUIRED_SERVICES = ("postgis", "keycloak", "objectstore", "api", "web")
#: One-shot services that must have exited 0. db-migrate applies the Alembic
#: schema (PR1-M3); db-seed loads the synthetic fixtures.
ONE_SHOT_SERVICES = ("keycloak-db-init", "db-migrate", "db-seed")

# ANSI colour only on an interactive terminal; plain text when captured.
_COLOUR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
if _COLOUR and os.name == "nt":
    os.system("")  # noqa: S605,S607 - enables VT processing on Windows consoles


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOUR else text


#: PR1-M7..M9 Fabric development network plus the anchor worker. Checked when
#: the API reports fabricEnabled=true (or --fabric is given).
FABRIC_SERVICES = (
    "fabric-orderer",
    "fabric-couchdb-nla",
    "fabric-couchdb-dla",
    "fabric-peer-nla",
    "fabric-peer-dla",
    "fabric-chaincode",
    "fabric-gateway",
    "anchor-worker",
)


@dataclass
class Probe:
    status: int
    raw: str
    body: Any
    error: str = ""
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


@dataclass
class Report:
    checks: int = 0
    failures: list[str] = field(default_factory=list)

    def check(self, name: str, condition: bool, detail: str = "") -> None:
        self.checks += 1
        if condition:
            print("  " + _c("32", "PASS") + "  " + name)
        else:
            print("  " + _c("31", "FAIL") + "  " + name)
            self.failures.append(name)
        if detail:
            print("        " + _c("90", detail))

    @staticmethod
    def info(name: str, detail: str = "") -> None:
        print("  " + _c("90", "INFO") + "  " + name)
        if detail:
            print("        " + _c("90", detail))


def heading(text: str) -> None:
    print()
    print(_c("36", text))
    print(_c("90", "-" * len(text)))


def probe(url: str, timeout: float) -> Probe:
    """GET a URL and return status + body, including for non-2xx responses.

    A non-2xx response is often the answer under inspection: /health/ready
    returns 503 naming the failing dependency, and unknown routes return the
    error envelope with 404.
    """
    request = urllib.request.Request(url, headers={"Accept": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            status, raw_bytes = response.status, response.read()
            headers = {k.lower(): v for k, v in response.headers.items()}
    except urllib.error.HTTPError as exc:
        status, raw_bytes = exc.code, exc.read()
        headers = {k.lower(): v for k, v in exc.headers.items()}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        return Probe(status=0, raw="", body=None, error=str(reason))

    raw = raw_bytes.decode("utf-8", errors="replace")
    try:
        body: Any = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        body = None
    return Probe(status=status, raw=raw, body=body, headers=headers)


def compose_services(project_dir: str, profile: str = "core") -> dict[str, str] | None:
    """Return {service: status} from `docker compose ps`, or None if unreachable."""
    try:
        result = subprocess.run(
            [  # noqa: S607 - docker is resolved from PATH by design
                "docker",
                "compose",
                "--profile",
                profile,
                "ps",
                "-a",
                "--format",
                "{{.Service}}|{{.Status}}",
            ],
            cwd=project_dir,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    services: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "|" in line:
            name, status = line.strip().split("|", 1)
            services[name] = status
    return services


def _get(body: Any, key: str) -> Any:
    return body.get(key) if isinstance(body, dict) else None


def run(args: argparse.Namespace) -> int:
    report = Report()
    project_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    timeout = float(args.timeout)

    print()
    print("SL-DLRBVP - stack health check (PR1-M1 foundation + PR1-M2 identity + PR1-M3 schema)")
    print(_c("33", "PROTOTYPE environment. Synthetic data only."))

    # ------------------------------------------------------------------
    heading("1. Container state")
    services = compose_services(project_dir)
    if services is None:
        report.check(
            "docker compose reachable", False, "Could not query compose state. Is Docker running?"
        )
    else:
        for name in REQUIRED_SERVICES:
            status = services.get(name)
            up = status is not None and status.startswith("Up") and "unhealthy" not in status
            report.check(f"service '{name}' is up", up, status or "not found")
        for one_shot in ONE_SHOT_SERVICES:
            state = services.get(one_shot, "")
            report.check(f"{one_shot} completed", state.startswith("Exited (0)"), state or "not found")

    # ------------------------------------------------------------------
    heading("2. API liveness")
    live = probe(f"{args.api}/health", timeout)
    report.check(
        "API /health returns 200", live.status == 200, f"status={live.status} {live.error}".strip()
    )
    if live.body is not None:
        report.check("API reports status alive", _get(live.body, "status") == "alive")
        report.check("API self-identifies as prototype", _get(live.body, "prototype") is True)

    # ------------------------------------------------------------------
    heading("3. API readiness (probes every dependency for real)")
    ready = probe(f"{args.api}/health/ready", timeout)
    checks = _get(ready.body, "checks")
    if not isinstance(checks, list):
        report.check(
            "API /health/ready returned a readiness report", False, f"status={ready.status}"
        )
    else:
        report.check(
            "overall readiness is ready",
            _get(ready.body, "status") == "ready",
            f"status={_get(ready.body, 'status')}",
        )
        report.check(
            "readiness endpoint returned 200", ready.status == 200, f"status={ready.status}"
        )

        by_name: dict[str, dict[str, Any]] = {}
        for check in checks:
            if not isinstance(check, dict):
                continue
            by_name[str(check.get("name"))] = check
            latency = check.get("latencyMs")
            latency_text = "n/a" if latency is None else f"{latency} ms"
            detail = f"{check.get('status')}, {latency_text} - {check.get('detail')}"
            if check.get("required"):
                report.check(
                    f"required dependency '{check.get('name')}'",
                    check.get("status") in ("up", "degraded"),
                    detail,
                )
            else:
                report.info(f"optional dependency '{check.get('name')}'", detail)

        db = by_name.get("database")
        if db:
            db_detail = str(db.get("detail", ""))
            report.check(
                "PostGIS extension present and SRIDs available",
                "PostGIS" in db_detail and "2/2" in db_detail,
                db_detail,
            )
        schema = by_name.get("database_schema")
        report.check(
            "database schema is at the revision the API expects (PR1-M3)",
            schema is not None and schema.get("status") == "up" and schema.get("required") is True,
            str(schema.get("detail", "")) if schema else "No database_schema check reported.",
        )
        store = by_name.get("object_storage")
        if store:
            store_detail = str(store.get("detail", ""))
            report.check(
                "all three prototype buckets provisioned", "3/3" in store_detail, store_detail
            )

        # PR1-M2: the identity provider must be functionally usable, not merely
        # running. A healthy Keycloak with unlinked client scopes issues tokens
        # that authorise nobody.
        identity = by_name.get("identity_usable")
        if identity:
            report.check(
                "identity provider is functionally usable (real token verified)",
                identity.get("status") == "up",
                str(identity.get("detail", "")),
            )
            report.check(
                "identity usability is a required readiness dependency",
                identity.get("required") is True,
            )
        else:
            report.check(
                "readiness reports an identity_usable check",
                False,
                "Deep identity verification is missing from the readiness report.",
            )

    # ------------------------------------------------------------------
    heading("4. Prototype configuration and policy")
    info = probe(f"{args.api}/api/v1/prototype-info", timeout)
    if isinstance(info.body, dict):
        b = info.body
        report.check("geometry storage CRS is EPSG:4326", b.get("gisStorageSrid") == 4326)
        report.check(
            "PR1 measurement CRS is EPSG:32628 (UTM 28N)",
            b.get("gisMeasurementSrid") == 32628,
            f"reported EPSG:{b.get('gisMeasurementSrid')}",
        )
        report.check(
            "public owner name is masked by default",
            b.get("publicOwnerNameDisclosure") == "MASKED",
            str(b.get("publicOwnerNameDisclosure")),
        )
        report.check(
            "issuing authority is the prototype label",
            b.get("issuingAuthority") == "SL-DLRBVP Prototype Registry Authority",
            str(b.get("issuingAuthority")),
        )
        report.check(
            "disclaimer states the prototype has no legal effect",
            "NOT A LEGALLY BINDING LAND TITLE" in str(b.get("disclaimer", "")),
        )
        # PR1-M7: Fabric may be enabled or not, but the ledger is never a required
        # readiness dependency, and when enabled it must actually answer.
        fabric = next(
            (
                c
                for c in (_get(ready.body, "checks") or [])
                if isinstance(c, dict) and c.get("name") == "blockchain_fabric"
            ),
            None,
        )
        fabric_status = fabric.get("status") if isinstance(fabric, dict) else None
        expected = "up" if b.get("fabricEnabled") is True else "skipped"
        report.check(
            "Fabric ledger state matches FABRIC_ENABLED and is optional (PR1-M7)",
            isinstance(fabric, dict)
            and fabric.get("required") is False
            and fabric_status == expected,
            f"fabricEnabled={b.get('fabricEnabled')}, blockchain_fabric={fabric_status}",
        )
        # PR1-M8: public verification answers an unknown (well-formed) reference
        # with the generic INVALID result, discloses nothing, and keeps the
        # prototype disclaimer (ADR-0010, ADR-0016). Writes one hashed
        # verification-log row per run; nothing else changes.
        unknown = probe(f"{args.api}/api/v1/public/certificates/{'H' * 32}", timeout)
        ub = unknown.body if isinstance(unknown.body, dict) else {}
        report.check(
            "public verification of an unknown reference is a generic INVALID (PR1-M8)",
            unknown.status == 200
            and ub.get("result") == "INVALID"
            and ub.get("certificateNumber") is None
            and ub.get("ownerName") is None
            and ub.get("parcelRef") is None
            and "NOT A LEGALLY BINDING LAND TITLE" in str(ub.get("disclaimer", "")),
            f"status={unknown.status}, result={ub.get('result')}",
        )
    else:
        report.check("prototype-info endpoint responded", False, f"status={info.status}")

    # ------------------------------------------------------------------
    heading("5. Service-to-service communication")
    web = probe(f"{args.web}/api/health", timeout)
    report.check("web app responds", web.status == 200, f"status={web.status}")

    status_page = probe(f"{args.web}/status", timeout)
    reached = (
        status_page.status == 200
        and "Cannot reach the API" not in status_page.raw
        and "PostgreSQL + PostGIS" in status_page.raw
    )
    report.check(
        "web app reached the API server-side",
        reached,
        "The /status page rendered the API readiness report.",
    )

    verify_page = probe(f"{args.web}/verify", timeout)
    report.check(
        "public certificate verification page renders (PR1-M8)",
        verify_page.status == 200 and "NOT A LEGALLY BINDING LAND TITLE" in verify_page.raw,
        f"status={verify_page.status}",
    )

    kc = probe(f"{args.keycloak_mgmt}/health/ready", timeout)
    report.check("Keycloak management health is UP", kc.status == 200, f"status={kc.status}")

    cluster = probe(f"{args.objectstore_admin}/cluster/status", timeout)
    report.check(
        "object store cluster has a leader",
        cluster.status == 200 and _get(cluster.body, "IsLeader") is True,
    )

    # ------------------------------------------------------------------
    heading("6. Error handling")
    missing = probe(f"{args.api}/api/v1/no-such-endpoint", timeout)
    error = _get(missing.body, "error")
    report.check(
        "unknown route returns the sanitised error envelope",
        missing.status == 404
        and isinstance(error, dict)
        and error.get("correlationId") is not None,
    )

    # ------------------------------------------------------------------
    heading("7. Security headers (PR1-M10)")
    report.check(
        "API responses carry nosniff, DENY framing and a CSP",
        live.headers.get("x-content-type-options") == "nosniff"
        and live.headers.get("x-frame-options") == "DENY"
        and "default-src 'none'" in live.headers.get("content-security-policy", ""),
        live.headers.get("content-security-policy", "no CSP"),
    )
    home = probe(f"{args.web}/", timeout)
    web_csp = home.headers.get("content-security-policy", "")
    report.check(
        "web pages carry a CSP with frame-ancestors 'none' and nosniff",
        "frame-ancestors 'none'" in web_csp
        and "object-src 'none'" in web_csp
        and home.headers.get("x-content-type-options") == "nosniff",
        web_csp or "no CSP",
    )

    # ------------------------------------------------------------------
    fabric_enabled = isinstance(info.body, dict) and info.body.get("fabricEnabled") is True
    heading("8. Fabric network and anchor worker (PR1-M7..M9)")
    if not (fabric_enabled or args.fabric):
        report.info("Fabric is disabled (FABRIC_ENABLED=false); network checks skipped")
    else:
        fabric_state = compose_services(project_dir, profile="fabric")
        if fabric_state is None:
            report.check("docker compose (fabric profile) reachable", False)
        else:
            for name in FABRIC_SERVICES:
                state = fabric_state.get(name)
                up = state is not None and state.startswith("Up") and "unhealthy" not in state
                report.check(f"service '{name}' is up", up, state or "not found")
            crypto = fabric_state.get("fabric-crypto-init", "")
            report.check(
                "fabric-crypto-init completed", crypto.startswith("Exited (0)"), crypto or "missing"
            )
        fabric = next(
            (
                c
                for c in (_get(ready.body, "checks") or [])
                if isinstance(c, dict) and c.get("name") == "blockchain_fabric"
            ),
            None,
        )
        detail = str(fabric.get("detail", "")) if isinstance(fabric, dict) else ""
        report.check(
            "the gateway adapter reads the deployed landregistry contract",
            isinstance(fabric, dict) and fabric.get("status") == "up",
            detail or "no blockchain_fabric check",
        )

    # ------------------------------------------------------------------
    print()
    print(_c("90", "=" * 60))
    if not report.failures:
        print(_c("32", f"HEALTH CHECK PASSED - all {report.checks} checks passed."))
        print(
            _c(
                "32",
                "All core services start, communicate as designed, and pass their health checks.",
            )
        )
        return 0
    print(
        _c(
            "31",
            f"HEALTH CHECK FAILED - {len(report.failures)} of {report.checks} checks did not pass:",
        )
    )
    for failure in report.failures:
        print(_c("31", f"  - {failure}"))
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SL-DLRBVP stack health check (cross-platform).")
    parser.add_argument("--api", default="http://localhost:8000", help="API base URL")
    parser.add_argument("--web", default="http://localhost:3000", help="web portal base URL")
    parser.add_argument(
        "--keycloak-mgmt", default="http://localhost:9000", help="Keycloak management URL"
    )
    parser.add_argument(
        "--objectstore-admin", default="http://localhost:9333", help="object store master URL"
    )
    parser.add_argument("--timeout", default=30, type=float, help="per-request timeout in seconds")
    parser.add_argument(
        "--fabric",
        action="store_true",
        help="check the Fabric network and anchor worker even if the API reports Fabric disabled",
    )
    args = parser.parse_args(argv)
    for name in ("api", "web", "keycloak_mgmt", "objectstore_admin"):
        setattr(args, name, getattr(args, name).rstrip("/"))
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
