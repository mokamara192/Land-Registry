"""Install only explicitly allowed files from a SHA-256-pinned official archive."""
import hashlib
import json
import os
from pathlib import Path
import re
import tarfile
import tempfile
import urllib.request


def install(manifest, target):
    version = manifest["fabric"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid release version")
    filename = f"hyperledger-fabric-linux-amd64-{version}.tar.gz"
    if manifest["fabric_archive"] != filename:
        raise ValueError("Only the reviewed Linux amd64 archive is supported")
    expected = manifest["fabric_archive_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("A reviewed SHA-256 digest is required")
    url = f"https://github.com/hyperledger/fabric/releases/download/v{version}/{filename}"
    with tempfile.TemporaryFile() as archive:
        digest = hashlib.sha256()
        with urllib.request.urlopen(url, timeout=60) as response:
            while chunk := response.read(1024 * 1024):
                archive.write(chunk)
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError("Fabric archive checksum mismatch; nothing extracted")
        archive.seek(0)
        allowed = ["bin/peer", "bin/configtxgen", "bin/configtxlator", "bin/osnadmin",
                   "config/core.yaml", "config/orderer.yaml"]
        with tarfile.open(fileobj=archive, mode="r:gz") as bundle:
            for name in allowed:
                member = bundle.getmember(name)
                if not member.isfile():
                    raise ValueError(f"Not a regular archive member: {name}")
                destination = target / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.extractfile(member) as source:
                    destination.write_bytes(source.read())
                os.chmod(destination, 0o755 if name.startswith("bin/") else 0o644)


if __name__ == "__main__":
    install(json.loads(Path("/opt/dlrbvp/versions.json").read_text()), Path("/opt/fabric"))
