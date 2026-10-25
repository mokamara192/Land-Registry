#!/usr/bin/env python3
"""PR1-M10 one-command release verification (non-destructive).

    python infrastructure/scripts/release_verify.py --results <dir outside the repo>
    python infrastructure/scripts/release_verify.py --results <dir> --skip audits --with-tests

Runs the major non-destructive release checks in order and STOPS at the first
failure. Every step's full output is kept in <results>/<nn>-<step>.log and the
exit code in <results>/summary.txt; nothing is hidden or summarised away.

Steps
  01 health          infrastructure/scripts/health_check.py --fabric
  02 fabric-status   blockchain/scripts/fabric_network.py status (read-only)
  03 integrity       python -m app.ops.integrity_check   (read-only SQL, in the api container)
  04 ledger-scan     python -m app.ops.ledger_scan       (verifies every anchor; writes nothing
                                                          unless a record MISMATCHes)
  05 web-checks      infrastructure/scripts/web_release_checks.py all
  06 keycloak-1/2    keycloak-init reconcile twice (idempotent; it only re-applies the
                     configured state); the second run must apply 0 changes
  07 ruff-format     ruff format --check (api container)
  08 ruff-check      ruff check (api container)
  09 secret-audit    infrastructure/scripts/secret-audit.ps1 (needs PowerShell)
  10 git-ignore      infrastructure/scripts/git-ignore-audit.ps1 (needs PowerShell and Git)
  11 api-tests       (only with --with-tests) pytest without the live-stack integration tests

Mutating suites (integration tests, web-officer-e2e.ps1, Fabric outage scenarios)
are deliberately NOT part of this command: they add synthetic records or stop
containers. Run them separately (docs/development/SETUP.md §5d).

Exit code: 0 when every executed step passed, 1 at the first failing step,
2 on a usage error. PROTOTYPE: synthetic-data development environment.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
PY = sys.executable
EXEC_API = ["docker", "compose", "--profile", "core", "exec", "-T", "api"]
#: `run` (not `up`) so the exit code is the provisioner's own.
KC_RECONCILE = ["docker", "compose", "--profile", "core", "run", "--rm", "--no-deps", "-T",
                "keycloak-init"]


def powershell() -> list[str] | None:
    for exe in ("pwsh", "powershell"):
        if shutil.which(exe):
            return [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
    return None


def steps(args: argparse.Namespace) -> list[tuple[str, list[str], str | None]]:
    """(name, command, text that must appear in the output or None)."""
    ps = powershell()
    plan: list[tuple[str, list[str], str | None]] = [
        ("health", [PY, "infrastructure/scripts/health_check.py", "--fabric"], "HEALTH CHECK PASSED"),
        ("fabric-status", [PY, "blockchain/scripts/fabric_network.py", "status"],
         "Approvals: [DLAMSP: true, NLAMSP: true]"),
        ("integrity", [*EXEC_API, "python", "-m", "app.ops.integrity_check"], "INTEGRITY CHECK PASSED"),
        ("ledger-scan", [*EXEC_API, "python", "-m", "app.ops.ledger_scan"], "LEDGER SCAN PASSED"),
        ("web-checks", [PY, "infrastructure/scripts/web_release_checks.py", "all"],
         "WEB RELEASE CHECKS PASSED"),
        ("keycloak-1", [*KC_RECONCILE], "Identity provider is ready"),
        ("keycloak-2", [*KC_RECONCILE], "changes applied: 0"),
        ("ruff-format", [*EXEC_API, "python", "-m", "ruff", "format", "--check", "."], None),
        ("ruff-check", [*EXEC_API, "python", "-m", "ruff", "check", "."], None),
    ]
    if "audits" not in args.skip:
        if ps is None:
            print("NOTE: PowerShell not found; secret and git-ignore audits skipped", flush=True)
        else:
            plan += [
                ("secret-audit", [*ps, "infrastructure/scripts/secret-audit.ps1"], None),
                ("git-ignore", [*ps, "infrastructure/scripts/git-ignore-audit.ps1"],
                 "GIT IGNORE AUDIT PASSED"),
            ]
    if args.with_tests:
        plan.append(
            ("api-tests", [*EXEC_API, "python", "-m", "pytest", "-q", "--ignore=tests/integration"],
             None)
        )
    return [s for s in plan if s[0] not in args.skip]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", required=True, help="directory OUTSIDE the repository")
    parser.add_argument("--skip", nargs="*", default=[], help="step names (or 'audits') to skip")
    parser.add_argument("--with-tests", action="store_true", help="also run the API test suite")
    args = parser.parse_args(argv)
    results = pathlib.Path(args.results).resolve()
    try:
        results.relative_to(ROOT)
    except ValueError:
        pass
    else:
        print("refusing to write results inside the repository (they can contain diagnostics)")
        return 2
    results.mkdir(parents=True, exist_ok=True)
    summary = results / "summary.txt"
    summary.write_text("", encoding="utf-8")
    print("SL-DLRBVP PR1 release verification (non-destructive). PROTOTYPE, synthetic data.")
    for index, (name, cmd, expect) in enumerate(steps(args), 1):
        log = results / f"{index:02d}-{name}.log"
        started = time.monotonic()
        print(f"[{index:02d}] {name}: {' '.join(cmd[:6])}{' ...' if len(cmd) > 6 else ''}", flush=True)
        with log.open("w", encoding="utf-8", errors="replace") as handle:
            proc = subprocess.run(cmd, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT, text=True)
        output = log.read_text(encoding="utf-8", errors="replace")
        passed = proc.returncode == 0 and (expect is None or expect in output)
        line = (f"{index:02d} {name} exit={proc.returncode} "
                f"{'PASS' if passed else 'FAIL'} {time.monotonic() - started:.0f}s log={log.name}")
        with summary.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        print("     " + line, flush=True)
        if not passed:
            if expect is not None and expect not in output:
                print(f"     expected output not found: {expect!r}")
            print("\n".join("     | " + x for x in output.splitlines()[-25:]))
            print(f"RELEASE VERIFICATION FAILED at step {index:02d} ({name}). See {log}")
            return 1
    print(f"RELEASE VERIFICATION PASSED - see {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
