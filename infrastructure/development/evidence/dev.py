"""Preserving synthetic private S3/scanner bootstrap; no reset or deletion command."""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
ROOT = BASE.parents[2]
RUNTIME = BASE / ".runtime"
COMPOSE = ["docker", "compose", "-f", str(BASE / "compose.yaml")]
sys.path.insert(0, str(ROOT / "apps/api"))


def run(args, **options):
    return subprocess.run(args, check=True, **options)


def helper():
    spec = importlib.util.spec_from_file_location(
        "evidence_database", BASE.parent / "database/dev.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def protect():
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "nt":
        result = run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True)
        sid = next(csv.reader(result.stdout.strip().splitlines()))[1]
        if not sid.startswith("S-1-"):
            raise ValueError("Local credential custodian unavailable")
        run(
            [
                "icacls",
                str(RUNTIME),
                "/inheritance:r",
                "/grant:r",
                f"*{sid}:F",
                "*S-1-5-18:F",
                "/T",
                "/Q",
            ],
            capture_output=True,
        )
        run(
            [
                "icacls",
                str(RUNTIME),
                "/grant:r",
                f"*{sid}:(OI)(CI)F",
                "*S-1-5-18:(OI)(CI)F",
                "/Q",
            ],
            capture_output=True,
        )
    else:
        RUNTIME.chmod(0o700)


def prepare():
    protect()
    fingerprint = hashlib.sha256((BASE / "compose.yaml").read_bytes()).hexdigest()
    target = RUNTIME / "credentials.json"
    if target.exists():
        data = json.loads(target.read_text())
        if data["configurationSha256"] != fingerprint:
            raise ValueError("Evidence configuration changed: review preservation before starting")
        return
    existing = run(
        [
            "docker",
            "volume",
            "ls",
            "--filter",
            "label=com.docker.compose.project=sl-dlrbvp-evidence-dev",
            "-q",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    if existing or (RUNTIME.exists() and any(RUNTIME.iterdir())):
        raise ValueError(
            "Existing evidence state requires recovery; refusing to regenerate credentials"
        )
    protect()
    data = {
        "configurationSha256": fingerprint,
        "endpoint": "http://127.0.0.1:58333",
        "bucket": "field-evidence-dev",
        "accessKey": secrets.token_hex(16),
        "secretKey": secrets.token_hex(32),
        "encryptionKey": secrets.token_hex(32),
        "signingSeed": secrets.token_hex(32),
        "scannerPort": 53310,
    }
    database = helper()
    database.private_file(target, json.dumps(data, indent=2))
    database.private_file(
        RUNTIME / "s3.json",
        json.dumps(
            {
                "identities": [
                    {
                        "name": "field-development",
                        "credentials": [
                            {
                                "accessKey": data["accessKey"],
                                "secretKey": data["secretKey"],
                            }
                        ],
                        "actions": ["Admin", "Read", "Write", "List", "Tagging"],
                    }
                ]
            }
        ),
    )


def provider():
    from app.modules.field.evidence import Evidence

    return Evidence(RUNTIME / "credentials.json")


def initialize():
    from botocore.exceptions import ClientError

    evidence = provider()
    for attempt in range(30):
        try:
            evidence.s3.list_buckets()
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(2)
    try:
        evidence.s3.head_bucket(Bucket=evidence.bucket)
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        evidence.s3.create_bucket(Bucket=evidence.bucket)
    if evidence.s3.get_bucket_versioning(Bucket=evidence.bucket).get("Status") != "Enabled":
        evidence.s3.put_bucket_versioning(
            Bucket=evidence.bucket, VersioningConfiguration={"Status": "Enabled"}
        )
    print("Authenticated development bucket ready with versioning enabled.", flush=True)


def verify():
    import io
    import urllib.error
    import urllib.request

    from PIL import Image

    from app.core.errors import ServiceError

    evidence = provider()
    try:
        urllib.request.urlopen("http://127.0.0.1:58333/field-evidence-dev", timeout=5)
    except urllib.error.HTTPError as error:
        if error.code not in {401, 403}:
            raise
    else:
        raise ValueError("Anonymous bucket access must be denied")
    content = io.BytesIO()
    Image.new("RGB", (8, 8), "green").save(content, format="JPEG")
    raw = content.getvalue()
    checker = evidence.validate(raw, "image/jpeg")
    stored = evidence.put(raw, "image/jpeg", checker)
    if evidence.read(stored.wire()) != raw:
        raise ValueError("Exact encrypted object version did not round-trip")
    try:
        urllib.request.urlopen(
            "http://127.0.0.1:58333/field-evidence-dev/" + stored.objectKey, timeout=5
        )
    except urllib.error.HTTPError as error:
        if error.code not in {401, 403}:
            raise
    else:
        raise ValueError("Anonymous object access must be denied")
    response = evidence.s3.get_object(
        Bucket=evidence.bucket, Key=stored.objectKey, VersionId=stored.objectVersion
    )
    try:
        ciphertext = response["Body"].read()
        if not ciphertext.startswith(b"DLRF1") or raw in ciphertext:
            raise ValueError("Stored object is not the encrypted envelope")
    finally:
        response["Body"].close()
    # Standard harmless EICAR scanner test string; no malware sample is stored.
    eicar = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    try:
        evidence.scan(eicar)
    except ServiceError:
        pass
    else:
        raise ValueError("Scanner did not quarantine the harmless EICAR test string")
    record = {
        "object": stored.wire(),
        "scanner": checker,
        "anonymousDenied": True,
        "eicarQuarantined": True,
    }
    name = "validation-" + str(time.time_ns()) + ".json"
    helper().private_file(RUNTIME / name, json.dumps(record, indent=2))
    print(
        "Private versioned/encrypted object round-trip, "
        "real image scan and EICAR quarantine passed."
    )
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("up", "verify", "stop", "verify-preservation", "upgrade-capacity", "api-env"),
    )
    action = parser.parse_args().command
    if action == "upgrade-capacity":
        protect()
        target = RUNTIME / "credentials.json"
        data = json.loads(target.read_text())
        current = (BASE / "compose.yaml").read_bytes()
        previous = current.replace(b"-volume.max=16", b"-volume.max=4")
        new_hash = hashlib.sha256(current).hexdigest()
        if data["configurationSha256"] == new_hash:
            print("Reviewed volume capacity already recorded.")
            return
        if (
            current == previous
            or data["configurationSha256"] != hashlib.sha256(previous).hexdigest()
        ):
            raise ValueError("Unexpected configuration change; refusing capacity upgrade")
        helper().private_file(
            RUNTIME / ("capacity-review-" + str(time.time_ns()) + ".json"),
            json.dumps({"previous": data["configurationSha256"], "current": new_hash}),
        )
        data["configurationSha256"] = new_hash
        staged = RUNTIME / "credentials.capacity.json"
        helper().private_file(staged, json.dumps(data, indent=2))
        staged.replace(target)
        protect()
        print("Capacity increased to 16 logical volumes; existing volumes and keys retained.")
        return
    if action == "stop":
        run(COMPOSE + ["stop"])
        print("Evidence services stopped; volumes, versions and credentials retained.")
        return
    prepare()
    if action == "api-env":
        source = (BASE.parent / "identity/.runtime/api.env").read_text(encoding="utf-8")
        content = (
            source.rstrip()
            + "\nDLRBVP_FIELD_CREDENTIALS_FILE="
            + json.dumps((RUNTIME / "credentials.json").as_posix())
            + "\n"
        )
        target = RUNTIME / "api.env"
        if target.exists():
            if target.read_text(encoding="utf-8") != content:
                raise ValueError("Existing Phase 9 environment differs; review before replacing")
        else:
            helper().private_file(target, content)
        protect()
        print("Phase 9 API environment prepared with live introspection; secrets withheld.")
        return
    if action == "up":
        run(COMPOSE + ["up", "-d"])
        initialize()
    elif action == "verify-preservation":
        record = verify()
        before = {p.name: p.read_bytes() for p in RUNTIME.iterdir() if p.is_file()}
        run(COMPOSE + ["stop"])
        run(COMPOSE + ["up", "-d"])
        initialize()
        if before != {p.name: p.read_bytes() for p in RUNTIME.iterdir() if p.is_file()}:
            raise ValueError("Private evidence state changed")
        raw = provider().read(record["object"])
        if hashlib.sha256(raw).hexdigest() != record["object"]["sha256"]:
            raise ValueError("Evidence version was not preserved")
        print(
            "Stop/resume preserved exact evidence version, signing/encryption keys and credentials."
        )
    else:
        verify()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001 - redact third-party errors containing secrets
        print(
            f"Evidence operation failed ({type(error).__name__}); private state retained.",
            file=sys.stderr,
        )
        sys.exit(1)
