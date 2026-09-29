"""Actual byte checks and encrypted, versioned private objects; no DB locks here."""

import hashlib
import io
import json
import secrets
import socket
import struct
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.errors import ServiceError


@dataclass(frozen=True)
class StoredObject:
    objectKey: str
    objectVersion: str
    bucket: str
    sha256: str
    byteLength: str
    mediaType: str
    checkedAt: str
    checker: str

    def wire(self):
        return asdict(self)


class Evidence:
    def __init__(self, credential_file: Path):
        import boto3
        from botocore.config import Config

        data = json.loads(credential_file.read_text(encoding="utf-8"))
        endpoint = urlsplit(data["endpoint"])
        if endpoint.scheme != "http" or endpoint.hostname not in {"localhost", "127.0.0.1"}:
            raise ValueError("This synthetic provider requires an isolated loopback endpoint")
        self.bucket = data["bucket"]
        self.key = AESGCM(bytes.fromhex(data["encryptionKey"]))
        self.signing = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(data["signingSeed"]))
        self.scanner = ("127.0.0.1", int(data["scannerPort"]))
        self.s3 = boto3.client(
            "s3",
            endpoint_url=data["endpoint"],
            region_name="us-east-1",
            aws_access_key_id=data["accessKey"],
            aws_secret_access_key=data["secretKey"],
            config=Config(
                connect_timeout=5,
                read_timeout=20,
                retries={"max_attempts": 1},
                s3={"addressing_style": "path"},
            ),
        )

    def scan(self, content: bytes) -> str:
        # INSTREAM never gives ClamAV an arbitrary client path to open.
        with socket.create_connection(self.scanner, timeout=10) as stream:
            stream.settimeout(30)
            stream.sendall(b"zINSTREAM\0")
            for offset in range(0, len(content), 65536):
                chunk = content[offset : offset + 65536]
                stream.sendall(struct.pack("!I", len(chunk)) + chunk)
            stream.sendall(b"\0\0\0\0")
            result = bytearray()
            while len(result) < 4096 and not result.endswith(b"\0"):
                block = stream.recv(1024)
                if not block:
                    break
                result.extend(block)
        if bytes(result) != b"stream: OK\0":
            raise ServiceError(
                409, "EVIDENCE_QUARANTINED", "Evidence needs review or scanning is unavailable."
            )
        # Record the scanner's actual version/signature database, not a configured label.
        with socket.create_connection(self.scanner, timeout=5) as stream:
            stream.settimeout(5)
            stream.sendall(b"zVERSION\0")
            version = stream.recv(512).rstrip(b"\0").decode("ascii", errors="strict")
        if not version.startswith("ClamAV ") or len(version) > 200:
            raise ValueError("Scanner version observation unavailable")
        return version

    def validate(self, content: bytes, media_type: str) -> str:
        from PIL import Image

        if not 1 <= len(content) <= 10 * 1024 * 1024:
            raise ValueError("Evidence size is outside the intake bound")
        if media_type in {"image/jpeg", "image/png"}:
            with Image.open(io.BytesIO(content)) as image:
                if image.format != {"image/jpeg": "JPEG", "image/png": "PNG"}[media_type]:
                    raise ValueError("Declared image type differs")
                if image.width * image.height > 24_000_000:
                    raise ValueError("Image exceeds the decoded-pixel bound")
                image.verify()
            with Image.open(io.BytesIO(content)) as image:
                image.load()
        elif media_type == "application/pdf":
            if not content.startswith(b"%PDF-") or b"%%EOF" not in content[-1024:]:
                raise ValueError("Invalid PDF envelope")
        else:
            raise ValueError("Unsupported evidence type")
        return self.scan(content)

    def put(self, content: bytes, media_type: str, checker: str) -> StoredObject:
        if self.s3.get_bucket_versioning(Bucket=self.bucket).get("Status") != "Enabled":
            raise ValueError("Versioned evidence storage is unavailable")
        object_key = f"field/{uuid4()}"
        nonce = secrets.token_bytes(12)
        ciphertext = b"DLRF1" + nonce + self.key.encrypt(nonce, content, object_key.encode())
        response = self.s3.put_object(
            Bucket=self.bucket,
            Key=object_key,
            Body=ciphertext,
            ContentType="application/octet-stream",
        )
        version = response.get("VersionId")
        if not version or version == "null":
            raise ValueError("Immutable object version is unavailable")
        stored = StoredObject(
            object_key,
            version,
            self.bucket,
            hashlib.sha256(content).hexdigest(),
            str(len(content)),
            media_type,
            datetime.now(UTC).isoformat(),
            checker,
        )
        # A provider ACK alone is insufficient: read the exact version and authenticate its bytes.
        if self.read(stored.wire()) != content:
            raise ValueError("Stored evidence differs")
        return stored

    def read(self, stored: dict) -> bytes:
        if stored["bucket"] != self.bucket or not stored["objectKey"].startswith("field/"):
            raise ValueError("Evidence locator is outside this provider")
        response = self.s3.get_object(
            Bucket=self.bucket, Key=stored["objectKey"], VersionId=stored["objectVersion"]
        )
        try:
            sealed = response["Body"].read(10 * 1024 * 1024 + 34)
        finally:
            response["Body"].close()
        if not sealed.startswith(b"DLRF1") or len(sealed) != int(stored["byteLength"]) + 33:
            raise ValueError("Encrypted evidence length differs")
        raw = self.key.decrypt(sealed[5:17], sealed[17:], stored["objectKey"].encode())
        if hashlib.sha256(raw).hexdigest() != stored["sha256"]:
            raise ValueError("Evidence fingerprint differs")
        return raw

    def generated(self, value: dict, schema: str) -> StoredObject:
        raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        # Only closed, internally constructed JSON calls this path; untrusted files always scan.
        return self.put(raw, "application/json", f"closed-json:{schema}:1")
