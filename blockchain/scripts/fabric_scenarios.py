#!/usr/bin/env python3
"""PR1-M7 outage and restart scenarios on the REAL development Fabric network.

    python blockchain/scripts/fabric_scenarios.py outage
    python blockchain/scripts/fabric_scenarios.py restart
    python blockchain/scripts/fabric_scenarios.py all
    python blockchain/scripts/fabric_scenarios.py m8      # PR1-M8 certificate outage + restart
    python blockchain/scripts/fabric_scenarios.py m9      # PR1-M9 transfer outage + restart
    python blockchain/scripts/fabric_scenarios.py m10     # PR1-M10 public UNAVAILABLE in an outage

Requires the core and fabric profiles to be running (`fabric_network.py
bootstrap`, then `docker compose --profile core up -d`). Each phase runs
tests/integration/test_m7_fabric_scenarios.py inside a throw-away API container
on the compose network; between phases this script stops and starts real
Fabric containers. Data is synthetic and lives in scratch databases.

The outage phase stops BOTH peers and the orderer, i.e. the whole ledger,
while the adapter stays up (so the backend sees genuine Fabric errors rather
than a missing adapter). Nothing is reset; the ledger is kept.

Results: JUnit XML and logs under the directory given by --results
(default ./.m7-results, git-ignored).
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
LEDGER = ["fabric-orderer", "fabric-peer-nla", "fabric-peer-dla"]


def sh(*cmd: str, check: bool = True) -> int:
    print("+", " ".join(cmd), flush=True)
    code = subprocess.call(list(cmd), cwd=ROOT)
    if check and code != 0:
        sys.exit(f"command failed ({code})")
    return code


def phase(name: str, results: pathlib.Path, milestone: str = "m7") -> int:
    results.mkdir(parents=True, exist_ok=True)
    var = milestone.upper()
    inner = (
        f"{var}_PHASE={name} {var}_STATE_FILE=/test-results/{milestone}-scenario-state.json "
        f"python -m pytest tests/integration/test_{milestone}_fabric_scenarios.py -q -rfEs -s "
        f"-p no:cacheprovider --color=no --junitxml=/test-results/{milestone}-scenario-{name}.xml"
    )
    return sh(
        "docker", "compose", "--profile", "core", "run", "--rm", "--no-deps", "-T",
        "-v", f"{results.resolve().as_posix()}:/test-results",
        "-v", f"{(ROOT / 'apps' / 'api').resolve().as_posix()}:/src",
        "-w", "/src",
        "api", "sh", "-c", inner,
        check=False,
    )


def outage(results: pathlib.Path) -> bool:
    if phase("outage-prep", results) != 0:
        print("outage-prep failed; the ledger is NOT stopped", flush=True)
        return False
    sh("docker", "compose", "--profile", "fabric", "stop", *LEDGER)
    try:
        ok = phase("outage-before", results) == 0
    finally:
        sh("docker", "compose", "--profile", "fabric", "start", *LEDGER)
    time.sleep(10)
    return phase("outage-after", results) == 0 and ok


def restart(results: pathlib.Path) -> bool:
    if phase("crash-before", results) != 0:
        return False
    return phase("crash-after", results) == 0


def certificate_outage(results: pathlib.Path) -> bool:
    """PR1-M8: a prepared certificate survives a ledger outage and becomes VALID after it."""
    if phase("cert-outage-prep", results, "m8") != 0:
        print("cert-outage-prep failed; the ledger is NOT stopped", flush=True)
        return False
    sh("docker", "compose", "--profile", "fabric", "stop", *LEDGER)
    try:
        ok = phase("cert-outage-before", results, "m8") == 0
    finally:
        sh("docker", "compose", "--profile", "fabric", "start", *LEDGER)
    time.sleep(10)
    return phase("cert-outage-after", results, "m8") == 0 and ok


def certificate_restart(results: pathlib.Path) -> bool:
    """PR1-M8: a worker crash after a real IssueCertificate commit is reconciled."""
    if phase("cert-crash-before", results, "m8") != 0:
        return False
    return phase("cert-crash-after", results, "m8") == 0


def transfer_outage(results: pathlib.Path) -> bool:
    """PR1-M9: an approved transfer survives a ledger outage; a second is approved during it."""
    if phase("xfer-outage-prep", results, "m9") != 0:
        print("xfer-outage-prep failed; the ledger is NOT stopped", flush=True)
        return False
    sh("docker", "compose", "--profile", "fabric", "stop", *LEDGER)
    try:
        ok = phase("xfer-outage-before", results, "m9") == 0
    finally:
        sh("docker", "compose", "--profile", "fabric", "start", *LEDGER)
    time.sleep(10)
    return phase("xfer-outage-after", results, "m9") == 0 and ok


def transfer_restart(results: pathlib.Path) -> bool:
    """PR1-M9: a worker crash after a real AnchorOwnershipTransfer commit is reconciled."""
    if phase("xfer-crash-before", results, "m9") != 0:
        return False
    return phase("xfer-crash-after", results, "m9") == 0


def public_unavailable(results: pathlib.Path) -> bool:
    """PR1-M10: a genuine certificate is UNAVAILABLE (never INVALID) while the ledger is down."""
    if phase("unavail-prep", results, "m10") != 0:
        print("unavail-prep failed; the ledger is NOT stopped", flush=True)
        return False
    sh("docker", "compose", "--profile", "fabric", "stop", *LEDGER)
    try:
        ok = phase("unavail-during", results, "m10") == 0
    finally:
        sh("docker", "compose", "--profile", "fabric", "start", *LEDGER)
    time.sleep(10)
    return phase("unavail-after", results, "m10") == 0 and ok


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument(
        "scenario",
        choices=[
            "outage",
            "restart",
            "all",
            "certificate-outage",
            "certificate-restart",
            "m8",
            "transfer-outage",
            "transfer-restart",
            "m9",
            "public-unavailable",
            "m10",
        ],
    )
    parser.add_argument("--results", default=str(ROOT / ".m7-results"))
    args = parser.parse_args()
    results = pathlib.Path(args.results)
    outcomes = {}
    if args.scenario in ("outage", "all"):
        outcomes["outage"] = outage(results)
    if args.scenario in ("restart", "all"):
        outcomes["restart"] = restart(results)
    if args.scenario in ("certificate-outage", "m8"):
        outcomes["certificate-outage"] = certificate_outage(results)
    if args.scenario in ("certificate-restart", "m8"):
        outcomes["certificate-restart"] = certificate_restart(results)
    if args.scenario in ("transfer-outage", "m9"):
        outcomes["transfer-outage"] = transfer_outage(results)
    if args.scenario in ("transfer-restart", "m9"):
        outcomes["transfer-restart"] = transfer_restart(results)
    if args.scenario in ("public-unavailable", "m10"):
        outcomes["public-unavailable"] = public_unavailable(results)
    for name, ok in outcomes.items():
        print(f"SCENARIO {name}: {'PASSED' if ok else 'FAILED'}", flush=True)
    sys.exit(0 if all(outcomes.values()) else 1)


if __name__ == "__main__":
    main()
