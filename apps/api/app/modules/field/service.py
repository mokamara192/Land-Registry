"""Provider checks precede guarded transactions; exact observations are HMAC-bound."""

import base64
import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

import jwt
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.errors import ServiceError, unavailable
from app.infrastructure.database import sign_context
from app.modules.field.models import binary, exact_manifest


def encoded(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class RetryState(Exception):
    pass


class FieldService:
    def __init__(self, database, evidence):
        self.database, self.evidence = database, evidence

    def execute(self, identity, action: str, data: dict, *, observed=False):
        raw = encoded(data)
        attestation = (
            {"action": action, "payloadSha256": hashlib.sha256(raw.encode()).hexdigest()}
            if observed
            else None
        )
        try:
            with self.database.engine.begin() as connection:
                payload, mac = sign_context(
                    connection,
                    identity,
                    self.database.key_id,
                    self.database.key,
                    field_observation=attestation,
                )
                connection.execute(
                    text("SELECT foundation.bind_context(:payload,:mac)"),
                    dict(payload=payload, mac=mac),
                )
                return connection.execute(
                    text("SELECT field.mobile(:action,:raw)"), dict(action=action, raw=raw)
                ).scalar_one()
        except DBAPIError as error:
            code = getattr(error.orig, "sqlstate", "") or ""
            if code in {"42501", "28000"}:
                raise ServiceError(
                    403,
                    "FIELD_ACCESS_DENIED",
                    "Current survey access is required. Saved work is retained.",
                ) from error
            if code in {"40001", "40P01", "55P03"}:
                raise RetryState from error
            if code in {"23505", "23514"}:
                raise ServiceError(
                    409,
                    "FIELD_REVIEW_REQUIRED",
                    "Evidence or current survey state requires review.",
                ) from error
            if code.startswith("22") or code in {"23502", "23503"}:
                raise ServiceError(
                    422, "INVALID_FIELD_REQUEST", "The field request is invalid."
                ) from error
            raise unavailable() from error

    def challenge(self, identity, body):
        binary(body.publicKey, 32)
        value = self.execute(identity, "CHALLENGE", body.model_dump(mode="json"))
        return {key: value[key] for key in ("challengeId", "bytes", "expiresAt")}

    def enroll(self, identity, body, correlation):
        value = self.execute(identity, "CHALLENGE_READ", {"challengeId": str(body.challengeId)})
        public = binary(body.publicKey, 32)
        if body.publicKey != value["publicKey"]:
            raise InvalidSignature
        Ed25519PublicKey.from_public_bytes(public).verify(
            binary(body.signature, 64), value["bytes"].encode()
        )
        evidence = self.evidence.generated(
            {
                "schema": "SL-DLRBVP_DEVICE_ENROLLMENT_V1",
                "publicKey": body.publicKey,
                "challenge": value["bytes"],
                "signature": body.signature,
            },
            "device-enrollment",
        )
        return self.execute(
            identity,
            "ENROLL",
            {
                "challengeId": str(body.challengeId),
                "publicKey": body.publicKey,
                "object": evidence.wire(),
                "correlationId": correlation,
            },
            observed=True,
        )

    def grant(self, identity, survey, body, correlation):
        scope = {"surveyId": str(survey), **body.model_dump(mode="json")}
        prepared = self.execute(identity, "PREPARE", scope)
        claims = {
            "iss": "sl-dlrbvp-offline",
            "aud": "sl-dlrbvp-mobile-offline",
            "sub": prepared["principalId"],
            "deviceId": scope["deviceId"],
            "surveyId": str(survey),
            "assignmentVersion": body.assignmentVersion,
            "policyVersionId": prepared["policyVersionId"],
            "iat": prepared["issuedAt"],
            "exp": prepared["issuedAt"] + prepared["offlineSeconds"],
            "jti": str(uuid4()),
        }
        token = jwt.encode(claims, self.evidence.signing, algorithm="EdDSA", headers={"typ": "JWT"})
        stored = self.evidence.generated(
            {"schema": "SL-DLRBVP_OFFLINE_GRANT_V1", "token": token}, "offline-grant"
        )
        self.execute(
            identity,
            "GRANT",
            {**scope, "claims": claims, "object": stored.wire(), "correlationId": correlation},
            observed=True,
        )
        return {
            "token": token,
            "publicKey": base64.b64encode(
                self.evidence.signing.public_key().public_bytes_raw()
            ).decode(),
        }

    def chunk(self, identity, upload_id, offset: int, content: bytes, expected: str):
        self.execute(identity, "UPLOAD_READ", {"uploadId": str(upload_id)})
        if not 1 <= len(content) <= 262144 or hashlib.sha256(content).hexdigest() != expected:
            raise ValueError("Chunk content differs")
        stored = self.evidence.put(content, "application/octet-stream", "quarantined-chunk:1")
        return self.execute(
            identity,
            "CHUNK",
            {"uploadId": str(upload_id), "offset": str(offset), "object": stored.wire()},
            observed=True,
        )

    def complete_upload(self, identity, upload_id, correlation):
        data = self.execute(identity, "UPLOAD_READ", {"uploadId": str(upload_id)})
        if data["state"] != "FINALIZED":
            content = bytearray()
            for chunk in data["chunks"]:
                if int(chunk["offset"]) != len(content):
                    raise ValueError("Chunk sequence differs")
                content.extend(self.evidence.read(chunk["object"]))
                if len(content) > 10 * 1024 * 1024:
                    raise ValueError("Upload exceeds bound")
            raw = bytes(content)
            if (
                str(len(raw)) != data["byteLength"]
                or hashlib.sha256(raw).hexdigest() != data["sha256"]
            ):
                raise ValueError("Evidence length or digest differs")
            checker = self.evidence.validate(raw, data["mediaType"])
            stored = self.evidence.put(raw, data["mediaType"], checker)
            return self.execute(
                identity,
                "UPLOAD_COMPLETE",
                {"uploadId": str(upload_id), "object": stored.wire(), "correlationId": correlation},
                observed=True,
            )
        return {key: data[key] for key in ("uploadId", "completedLength", "state")}

    def submit(self, identity, body, correlation):
        manifest, raw, _ = exact_manifest(body.manifest)
        signature = binary(body.signature, 64)
        basic = {
            "manifest": body.manifest,
            "signatureSha256": hashlib.sha256(signature).hexdigest(),
        }
        for attempt in range(3):
            try:
                prepared = self.execute(identity, "SUBMIT_PREPARE", basic)
                if prepared["receipt"] is not None:
                    return prepared["receipt"]
                public = binary(prepared["publicKey"], 32)
                Ed25519PublicKey.from_public_bytes(public).verify(
                    signature, b"SL-DLRBVP:SURVEY:v1\n" + raw
                )
                attachments = []
                for item in prepared["attachments"]:
                    content = self.evidence.read(item["object"])
                    checker = self.evidence.validate(content, item["object"]["mediaType"])
                    attachments.append(
                        {
                            "documentVersionId": item["documentVersionId"],
                            "sha256": hashlib.sha256(content).hexdigest(),
                            "checker": checker,
                            "checkedAt": datetime.now(UTC).isoformat(),
                        }
                    )
                version = str(uuid4()) if prepared["state"] == "ACCEPTED" else None
                receipt = {
                    "operationId": str(manifest.operationId),
                    "surveyId": str(manifest.surveyId),
                    "state": prepared["state"],
                    "versionId": version,
                    "serverVersionId": version or prepared["serverVersionId"],
                    "sequence": prepared["sequence"],
                    "reason": prepared["reason"],
                }
                receipt_bytes = encoded(receipt)
                objects = {
                    "manifest": self.evidence.put(
                        raw, "application/json", "closed-json:survey-manifest:1"
                    ).wire(),
                    "signature": self.evidence.generated(
                        {
                            "schema": "SL-DLRBVP_SIGNATURE_V1",
                            "signature": body.signature,
                            "publicKey": prepared["publicKey"],
                            "domain": "SL-DLRBVP:SURVEY:v1\n",
                            "manifestSha256": hashlib.sha256(raw).hexdigest(),
                        },
                        "survey-signature",
                    ).wire(),
                    "receipt": self.evidence.put(
                        receipt_bytes.encode(), "application/json", "closed-json:survey-receipt:1"
                    ).wire(),
                }
                result = self.execute(
                    identity,
                    "SUBMIT",
                    {
                        **basic,
                        "keySha256": hashlib.sha256(public).hexdigest(),
                        "objects": objects,
                        "attachments": attachments,
                        "receiptBytes": receipt_bytes,
                        "receipt": receipt,
                        "correlationId": correlation,
                    },
                    observed=True,
                )
                return result["receipt"]
            except RetryState:
                if attempt == 2:
                    raise unavailable() from None
        raise unavailable()
