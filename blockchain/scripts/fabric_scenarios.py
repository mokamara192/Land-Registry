#!/usr/bin/env python3
"""PR1-M7 outage and restart scenarios on the REAL development Fabric network.

    python blockchain/scripts/fabric_scenarios.py outage
    python blockchain/scripts/fabric_scenarios.py restart
    python blockchain/scripts/fabric_scenarios.py all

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


def phase(name: str, results: pathlib.Path) -> int:
    results.mkdir(parents=True, exist_ok=True)
    inner = (
        f"M7_PHASE={name} M7_STATE_FILE=/test-results/m7-scenario-state.json "
        f"python -m pytest tests/integration/test_m7_fabric_scenarios.py -q -rfEs -s "
        f"-p no:cacheprovider --color=no --junitxml=/test-results/m7-scenario-{name}.xml"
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("scenario", choices=["outage", "restart", "all"])
    parser.add_argument("--results", default=str(ROOT / ".m7-results"))
    args = parser.parse_args()
    results = pathlib.Path(args.results)
    outcomes = {}
    if args.scenario in ("outage", "all"):
        outcomes["outage"] = outage(results)
    if args.scenario in ("restart", "all"):
        outcomes["restart"] = restart(results)
    for name, ok in outcomes.items():
        print(f"SCENARIO {name}: {'PASSED' if ok else 'FAILED'}", flush=True)
    sys.exit(0 if all(outcomes.values()) else 1)


if __name__ == "__main__":
    main()
