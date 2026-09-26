"""Cross-platform, non-destructive development-network command entry point."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys

BASE = Path(__file__).resolve().parent
RUNTIME = BASE / ".runtime"
MANIFEST = json.loads((BASE / "versions.json").read_text(encoding="utf-8"))
COMPOSE = ["docker", "compose", "-f", str(BASE / "compose.yaml")]
CAS = ["ca." + org["slug"] for org in MANIFEST["organizations"]]
NODES = [org["node"] for org in MANIFEST["organizations"] if org["node"]]


def write_private(path, content):
    """Exclusive creation prevents overwriting a persisted enrollment secret."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
        output.write(content)


def config_fingerprint():
    digest = hashlib.sha256()
    for name in ("versions.json", "compose.yaml", "configtx.yaml", "ca-template.json"):
        digest.update(name.encode())
        digest.update((BASE / name).read_bytes())
    return digest.hexdigest()


def run(args, capture=False):
    return subprocess.run(args, cwd=BASE, check=True, text=True,
                          capture_output=capture)


def doctor():
    run(COMPOSE + ["config", "--quiet"])
    result = run(["docker", "info", "--format", "{{json .}}"], capture=True)
    info = json.loads(result.stdout)
    if info.get("OSType") != "linux" or info.get("Architecture") not in ("x86_64", "amd64"):
        raise ValueError("This reviewed profile requires a Linux amd64 Docker engine")
    print("Linux amd64 Docker engine and Compose available; runtime tests still required.")


def prepare():
    """Called only after Docker preflight. No cryptographic keys are generated here."""
    state = RUNTIME / "state.json"
    if state.exists():
        if json.loads(state.read_text())["configuration_sha256"] != config_fingerprint():
            raise ValueError("Existing network configuration differs. Review an upgrade; do not reset keys/volumes.")
    elif RUNTIME.exists() and any(RUNTIME.iterdir()):
        raise ValueError("Unrecognized .runtime contents; inspect and recover without overwriting them")
    else:
        write_private(state, json.dumps({"configuration_sha256": config_fingerprint(),
                                        "environment": "synthetic-development-only"}, indent=2))
    for org in MANIFEST["organizations"]:
        folder = RUNTIME / "ca" / org["slug"]
        config = folder / "fabric-ca-server-config.yaml"
        if config.exists():
            continue
        if folder.exists() and any(folder.iterdir()):
            raise ValueError(f"CA configuration missing beside existing state: {folder}. Recover the original configuration.")
        template = json.loads((BASE / "ca-template.json").read_text())
        name = "ca." + org["slug"]
        template["ca"]["name"] = name
        template["csr"]["cn"] = name
        template["csr"]["hosts"] = [name, "localhost", "127.0.0.1"]
        template["registry"]["identities"] = [{
            "name": "bootstrap", "pass": secrets.token_hex(32), "type": "client",
            "affiliation": "", "attrs": {
                "hf.Registrar.Roles": "client,peer,orderer,admin",
                "hf.Registrar.Attributes": "dlrbvp.submit",
                "hf.Revoker": True, "hf.GenCRL": True,
                "hf.IntermediateCA": False, "hf.AffiliationMgr": False}}]
        write_private(config, json.dumps(template, indent=2) + "\n")


def tools(command):
    run(COMPOSE + ["run", "--rm", "--no-deps", "tools", command])


def ensure_tools():
    image = json.loads((BASE / "compose.yaml").read_text())["services"]["tools"]["image"]
    try:
        run(["docker", "image", "inspect", image], capture=True)
    except subprocess.CalledProcessError as error:
        if "no such image" not in (error.stderr or "").lower():
            raise
        run(COMPOSE + ["build", "--builder", "default", "tools"])


def logs():
    result = run(COMPOSE + ["logs", "--no-color", "--tail", "60"], capture=True)
    output = re.sub(r"(https://)[^\s/@]+:[^\s/@]+@", r"\1[redacted]@", result.stdout + result.stderr)
    for file in RUNTIME.glob("ca/*/fabric-ca-server-config.yaml"):
        secret = json.loads(file.read_text())["registry"]["identities"][0]["pass"]
        output = output.replace(secret, "[redacted]")
    for file in RUNTIME.glob("registrations/*/*.json"):
        output = output.replace(json.loads(file.read_text())["secret"], "[redacted]")
    print(output)


def check_materials():
    seal = RUNTIME / "materials.json"
    if not (RUNTIME / "state.json").exists():
        volumes = run(["docker", "volume", "ls", "--filter",
                       "label=com.docker.compose.project=sl-dlrbvp-fabric-dev",
                       "--format", "{{.Name}}"], capture=True).stdout.strip()
        containers = run(COMPOSE + ["ps", "--all", "--quiet"], capture=True).stdout.strip()
        if volumes or containers:
            raise ValueError("Existing project volumes/containers without local state. Recover the matching .runtime backup.")
    if seal.exists():
        for relative, expected in json.loads(seal.read_text()).items():
            file = RUNTIME / relative
            if not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Missing/changed persisted credential or genesis: {relative}. Use the recovery runbook.")


def seal_materials():
    seal = RUNTIME / "materials.json"
    if seal.exists():
        check_materials()
        return
    files = set()
    for directory in ("identities", "organizations", "admin-trust"):
        files.update(file for file in (RUNTIME / directory).rglob("*") if file.is_file())
    for org in MANIFEST["organizations"]:
        ca = RUNTIME / "ca" / org["slug"]
        files.update(ca.glob("*.pem"))
        files.add(ca / "fabric-ca-server-config.yaml")
        files.update(file for file in (ca / "msp").rglob("*") if file.is_file())
    files.add(RUNTIME / "artifacts" / "registry-proof.block")
    write_private(seal, json.dumps({file.relative_to(RUNTIME).as_posix():
                  hashlib.sha256(file.read_bytes()).hexdigest() for file in sorted(files)}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "doctor", "build", "up", "status", "audit", "logs", "stop"])
    action = parser.parse_args().command
    if action == "check":
        for name in ("versions.json", "compose.yaml", "configtx.yaml", "ca-template.json"):
            json.loads((BASE / name).read_text(encoding="utf-8"))
        run(COMPOSE + ["config", "--quiet"])
        print("Configuration syntax passed; no Docker engine, keys or network needed.")
    elif action == "doctor":
        doctor()
    elif action == "build":
        doctor()
        run(COMPOSE + ["build", "--builder", "default", "tools"])
    elif action == "up":
        doctor()
        check_materials()
        prepare()
        ensure_tools()
        tools("versions")
        run(COMPOSE + ["up", "-d", "--quiet-pull"] + CAS)
        tools("enroll")
        tools("generate")
        seal_materials()
        run(COMPOSE + ["up", "-d", "--quiet-pull"] + NODES)
        tools("join")
        tools("verify")
    elif action == "status":
        run(COMPOSE + ["ps", "--all"])
        tools("verify")
    elif action == "audit":
        check_materials()
        tools("audit")
    elif action == "logs":
        logs()
    elif action == "stop":
        run(COMPOSE + ["stop"])
        print("Stopped. Containers, CA state, keys, blocks and volumes retained.")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        # docker info errors contain no enrollment credentials; CA commands run inside tools.
        print(error.stderr or "Docker command failed; inspect its output and the runbook.", file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
