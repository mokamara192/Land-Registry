#!/usr/bin/env python3
"""Lifecycle of the SL-DLRBVP DEVELOPMENT Hyperledger Fabric network (PR1-M7..M9).

PROTOTYPE ONLY. Synthetic organisations, development identities, synthetic data.
Cross-platform: Python standard library + Docker Compose; no PowerShell or bash
needed on the host (the Fabric CLI runs inside the pinned fabric-tools image).

    python blockchain/scripts/fabric_network.py up          start orderer, peers, CouchDB, chaincode, adapter
    python blockchain/scripts/fabric_network.py channel     create landchannel and join both peers
    python blockchain/scripts/fabric_network.py deploy      package/install/approve/commit landregistry
    python blockchain/scripts/fabric_network.py self-test   prove the contract answers and refuses a DLA writer
    python blockchain/scripts/fabric_network.py bootstrap   up + channel + deploy + self-test (fresh ledger:
                                                            the tree's landregistry version at sequence 1)
    python blockchain/scripts/fabric_network.py upgrade     rebuild chaincode + adapter images, commit the new
                                                            definition (committed sequence + 1), run both new
                                                            images, wait for adapter health, then status.
                                                            Keeps the ledger: never touches volumes.
    python blockchain/scripts/fabric_network.py status      read-only inspection
    python blockchain/scripts/fabric_network.py stop        stop Fabric containers (ledger kept)
    python blockchain/scripts/fabric_network.py start       start stopped Fabric containers again
    python blockchain/scripts/fabric_network.py down        remove Fabric containers (ledger volumes kept)
    python blockchain/scripts/fabric_network.py reset --destroy-ledger
                                                            DESTROYS the development ledger and identities

Ordinary application startup (`docker compose --profile core up -d`) never
touches Fabric, and nothing here except `reset` deletes ledger data.
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]

NETWORK_SERVICES = [
    "fabric-orderer",
    "fabric-couchdb-nla",
    "fabric-couchdb-dla",
    "fabric-peer-nla",
    "fabric-peer-dla",
    "fabric-chaincode",
    "fabric-gateway",
]
ALL_SERVICES = ["fabric-crypto-init", *NETWORK_SERVICES, "anchor-worker"]
LEDGER_VOLUMES = [
    "sl-dlrbvp-fabric-crypto",
    "sl-dlrbvp-fabric-orderer-data",
    "sl-dlrbvp-fabric-peer-nla-data",
    "sl-dlrbvp-fabric-peer-dla-data",
    "sl-dlrbvp-fabric-couchdb-nla-data",
    "sl-dlrbvp-fabric-couchdb-dla-data",
]


def compose(*args: str, check: bool = True) -> int:
    cmd = ["docker", "compose", "--profile", "fabric", *args]
    print("+", " ".join(cmd), flush=True)
    code = subprocess.call(cmd, cwd=ROOT)
    if check and code != 0:
        sys.exit(f"command failed with exit code {code}")
    return code


def tools(script: str, check: bool = True) -> int:
    cmd = [
        "docker",
        "compose",
        "--profile",
        "fabric-tools",
        "run",
        "--rm",
        "--no-deps",
        "fabric-tools",
        f"/scripts/{script}",
    ]
    print("+", " ".join(cmd), flush=True)
    code = subprocess.call(cmd, cwd=ROOT)
    if check and code != 0:
        sys.exit(f"{script} failed with exit code {code}")
    return code


def container_of(service: str) -> str:
    """Container id of a compose service, resolved through Compose itself.

    Resolving rather than hard-coding the container name keeps every command
    valid under another project name or a compose override (PR1-M10 clean
    install rehearsal); on the default project it is the same container.
    """
    out = subprocess.run(
        ["docker", "compose", "--profile", "fabric", "ps", "-a", "-q", service],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    ids = out.stdout.split()
    if out.returncode != 0 or not ids:
        sys.exit(f"no container found for compose service {service!r}")
    return ids[0]


def wait_for_chaincode(since_epoch: int, timeout_s: float = 90) -> None:
    """Block until the restarted chaincode server reports it is serving its package ID.

    Only log lines written after `since_epoch` count, so a line from before the
    restart cannot satisfy the wait.
    """
    container = container_of("fabric-chaincode")
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        out = subprocess.run(
            ["docker", "logs", "--since", str(since_epoch), container],
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        if "starting landregistry chaincode server" in (out.stdout + out.stderr):
            print("chaincode server is running", flush=True)
            return
        time.sleep(2)
    sys.exit("chaincode server did not start; see `docker compose logs fabric-chaincode`")


def wait_for_healthy(container: str, timeout_s: float = 120) -> None:
    """Block until Docker reports `container` healthy (its image HEALTHCHECK)."""
    deadline = time.monotonic() + timeout_s
    status = "unknown"
    while time.monotonic() < deadline:
        out = subprocess.run(
            [
                "docker",
                "inspect",
                "--format",
                "{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}",
                container,
            ],
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        status = out.stdout.strip() or "missing"
        if status == "healthy":
            print(f"{container} is healthy", flush=True)
            return
        if status == "none":
            sys.exit(f"{container} has no healthcheck; cannot confirm it is serving")
        time.sleep(3)
    sys.exit(
        f"{container} did not become healthy within {int(timeout_s)} s (last: {status}); "
        f"see `docker logs {container}`"
    )


def print_running_images(*containers: str) -> None:
    for container in containers:
        out = subprocess.run(
            ["docker", "inspect", "--format", "{{.Config.Image}}", container],
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        print(f"{container}: {out.stdout.strip() or 'not running'}", flush=True)


def cmd_up(_: argparse.Namespace) -> None:
    compose("up", "-d", "--build", *NETWORK_SERVICES)


def cmd_channel(_: argparse.Namespace) -> None:
    tools("create-channel.sh")


def cmd_deploy(_: argparse.Namespace) -> None:
    tools("deploy-chaincode.sh")
    # The chaincode container waits for the package ID file; restart it so a
    # changed ID (new version) is picked up as well.
    since = int(time.time()) - 1
    compose("restart", "fabric-chaincode")
    wait_for_chaincode(since)


def cmd_upgrade(args: argparse.Namespace) -> None:
    """Move a running network to the chaincode/adapter versions in this tree.

    Non-destructive: no `down`, no volume removal, no channel change. The ledger,
    its anchors and the development identities are kept; deploy-chaincode.sh
    commits the new definition at the committed sequence + 1 (or does nothing if
    this version is already committed).
    """
    print(
        "Upgrading the development Fabric network in place (ledger volumes are KEPT).",
        flush=True,
    )
    # Order matters: run the NEW chaincode image first (each version is a superset
    # of the previous one - 1.1.0 of 1.0.0, 1.2.0 of 1.1.0 - so it can serve the
    # still-committed old definition), then commit the new definition.
    # cmd_deploy restarts the container so it picks up the new package ID. Old
    # code never serves the new definition.
    compose("build", "fabric-chaincode", "fabric-gateway")
    compose("up", "-d", "--no-deps", "fabric-chaincode", "fabric-gateway")
    cmd_deploy(args)
    wait_for_healthy(container_of("fabric-gateway"), timeout_s=120)
    print_running_images(container_of("fabric-chaincode"), container_of("fabric-gateway"))
    cmd_status(args)


def cmd_self_test(_: argparse.Namespace) -> None:
    tools("self-test.sh")


def cmd_bootstrap(args: argparse.Namespace) -> None:
    cmd_up(args)
    cmd_channel(args)
    cmd_deploy(args)
    cmd_self_test(args)
    print(
        "\nFabric development network ready. Set FABRIC_ENABLED=true in .env, then start "
        "the API and worker:\n  docker compose --profile core --profile fabric up -d "
        "api anchor-worker",
        flush=True,
    )


def cmd_status(_: argparse.Namespace) -> None:
    compose("ps", *ALL_SERVICES, check=False)
    tools("status.sh", check=False)


def cmd_stop(_: argparse.Namespace) -> None:
    compose("stop", "anchor-worker", *reversed(NETWORK_SERVICES), check=False)


def cmd_start(_: argparse.Namespace) -> None:
    compose("start", *NETWORK_SERVICES)


def cmd_down(_: argparse.Namespace) -> None:
    compose("stop", *ALL_SERVICES, check=False)
    compose("rm", "-f", *ALL_SERVICES, check=False)
    print("Fabric containers removed. Ledger volumes are KEPT.", flush=True)


def cmd_reset(args: argparse.Namespace) -> None:
    print(
        "\n*** WARNING: reset DESTROYS the development Fabric ledger. ***\n"
        "It deletes the channel, every anchor transaction, the CouchDB state and the\n"
        "development identities. PostgreSQL anchoring records that point at the old\n"
        "ledger will then verify as ANCHOR_NOT_FOUND. This cannot be undone.\n",
        flush=True,
    )
    if not args.destroy_ledger:
        sys.exit("Refusing to reset without --destroy-ledger.")
    cmd_down(args)
    for volume in LEDGER_VOLUMES:
        subprocess.call(["docker", "volume", "rm", "-f", volume], cwd=ROOT)
    print("Development ledger destroyed. Run `bootstrap` to create a fresh one.", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, handler in (
        ("up", cmd_up),
        ("channel", cmd_channel),
        ("deploy", cmd_deploy),
        ("self-test", cmd_self_test),
        ("bootstrap", cmd_bootstrap),
        ("upgrade", cmd_upgrade),
        ("status", cmd_status),
        ("stop", cmd_stop),
        ("start", cmd_start),
        ("down", cmd_down),
    ):
        sub.add_parser(name).set_defaults(handler=handler)
    reset = sub.add_parser("reset", help="DESTROY the development ledger")
    reset.add_argument("--destroy-ledger", action="store_true")
    reset.set_defaults(handler=cmd_reset)
    args = parser.parse_args()
    args.handler(args)


if __name__ == "__main__":
    main()
