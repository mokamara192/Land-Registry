"""Test-only doubles for PR1-M8: a certificate-aware ledger and in-memory storage.

`FakeCertLedger` extends the M7 `FakeLedger` with the documented semantics of
chaincode 1.1.0 (IssueCertificate idempotency and conflict refusal, the
registration-anchor cross-check, one unrevoked certificate per parcel,
write-once revocation). `MemoryStorage` mimics the S3 operations the
certificate service uses. Neither is used by the product; the real ledger and
SeaweedFS are exercised by tests/integration/test_m8_fabric_certificates.py.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from app.blockchain.certificate_canonical import ISSUE_INPUT_FIELDS, REVOKE_INPUT_FIELDS
from app.blockchain.gateway import (
    CertificateSubmitResult,
    GatewayError,
    LedgerCertificate,
    LedgerCertificateRecord,
)
from app.services.storage import ObjectMetadata, ObjectNotFoundError, StorageBucket

from tests.db.m7_helpers import FakeLedger, _err


class FakeCertLedger(FakeLedger):
    def __init__(self) -> None:
        super().__init__()
        self.certificates: dict[str, dict[str, Any]] = {}
        self.revocations: dict[str, dict[str, Any]] = {}
        self.cert_get_failures: list[GatewayError] = []
        self.cert_submit_failures: list[GatewayError] = []
        self.cert_submit_calls = 0
        self.cert_write_count = 0
        self.lose_next_certificate_response = False

    def _record(self, data: dict[str, str], doc_type: str) -> dict[str, Any]:
        tx = hashlib.sha256((json.dumps(data, sort_keys=True) + doc_type).encode()).hexdigest()
        self.tx_blocks[tx] = next(self.blocks)
        return {
            **data,
            "docType": doc_type,
            "txId": tx,
            "txTimestamp": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "submitterMspId": "NLAMSP",
        }

    async def get_certificate(self, certificate_key: str) -> LedgerCertificate | None:
        if self.cert_get_failures:
            raise self.cert_get_failures.pop(0)
        issuance = self.certificates.get(certificate_key)
        if issuance is None:
            return None
        revocation = self.revocations.get(certificate_key)
        return LedgerCertificate(
            certificate_key=certificate_key,
            issuance=LedgerCertificateRecord.from_record(issuance),
            revocation=LedgerCertificateRecord.from_record(revocation) if revocation else None,
        )

    async def submit_certificate(
        self, function: str, ledger_input_json: str
    ) -> CertificateSubmitResult:
        self.cert_submit_calls += 1
        if self.cert_submit_failures:
            raise self.cert_submit_failures.pop(0)
        data = json.loads(ledger_input_json)
        key = data["certificateKey"]
        if function == "IssueCertificate":
            assert set(data) == set(ISSUE_INPUT_FIELDS)
            existing = self.certificates.get(key)
            if existing is not None:
                if all(existing[f] == data[f] for f in ISSUE_INPUT_FIELDS):
                    return self._result(existing, "ALREADY_ISSUED", fresh=False)
                raise _err("ANCHOR_CONFLICT", False)
            anchor = self.anchors.get(data["registrationAnchorKey"])
            if anchor is None:
                raise _err("CHAINCODE_VALIDATION", False)
            if anchor["payloadHash"] != data["registrationPayloadHash"]:
                raise _err("CHAINCODE_VALIDATION", False)
            for other_key, other in self.certificates.items():
                if other["parcelId"] == data["parcelId"] and other_key not in self.revocations:
                    raise _err("ANCHOR_CONFLICT", False)
            record = self._record(data, "certificateIssuance")
            self.certificates[key] = record
        else:
            assert function == "RevokeCertificate" and set(data) == set(REVOKE_INPUT_FIELDS)
            if key not in self.certificates:
                raise _err("CHAINCODE_VALIDATION", False)
            existing = self.revocations.get(key)
            if existing is not None:
                if all(existing[f] == data[f] for f in REVOKE_INPUT_FIELDS):
                    return self._result(existing, "ALREADY_REVOKED", fresh=False)
                raise _err("ANCHOR_CONFLICT", False)
            record = self._record(data, "certificateRevocation")
            self.revocations[key] = record
        self.cert_write_count += 1
        if self.lose_next_certificate_response:
            self.lose_next_certificate_response = False
            raise _err("UNKNOWN_OUTCOME", True, "UNKNOWN")
        return self._result(
            record, "ISSUED" if function == "IssueCertificate" else "REVOKED", fresh=True
        )

    def _result(
        self, record: dict[str, Any], outcome: str, *, fresh: bool
    ) -> CertificateSubmitResult:
        tx = (
            record["txId"]
            if fresh
            else hashlib.sha256(outcome.encode() + record["txId"].encode()).hexdigest()
        )
        return CertificateSubmitResult(
            transaction_id=tx,
            block_number=self.tx_blocks.get(tx, next(self.blocks)),
            validation_code="VALID",
            outcome=outcome,
            record=LedgerCertificateRecord.from_record(record),
        )

    async def certificate_history(self, certificate_key: str) -> list[dict[str, Any]]:
        events = []
        if certificate_key in self.certificates:
            events.append({"type": "ISSUANCE", "record": self.certificates[certificate_key]})
        if certificate_key in self.revocations:
            events.append({"type": "REVOCATION", "record": self.revocations[certificate_key]})
        return events

    async def list_certificates(
        self, page_size: int, bookmark: str = ""
    ) -> tuple[list[dict[str, Any]], str]:
        return list(self.certificates.values())[:page_size], ""


class MemoryStorage:
    """In-memory stand-in for the S3 operations the certificate service uses."""

    def __init__(self) -> None:
        self.objects: dict[tuple[StorageBucket, str], tuple[bytes, dict[str, str]]] = {}
        self.deleted: list[str] = []

    async def put_object(
        self,
        bucket: StorageBucket,
        key: str,
        body: bytes,
        *,
        content_type: str,
        metadata: dict[str, str] | None,
    ) -> str:
        assert content_type == "application/pdf"
        self.objects[(bucket, key)] = (bytes(body), dict(metadata or {}))
        return hashlib.md5(body, usedforsecurity=False).hexdigest()

    async def head_object(self, bucket: StorageBucket, key: str) -> ObjectMetadata:
        if (bucket, key) not in self.objects:
            raise ObjectNotFoundError(key)
        body, meta = self.objects[(bucket, key)]
        return ObjectMetadata(key, len(body), "application/pdf", "etag", datetime.now(UTC), meta)

    async def get_object(self, bucket: StorageBucket, key: str) -> bytes:
        if (bucket, key) not in self.objects:
            raise ObjectNotFoundError(key)
        return self.objects[(bucket, key)][0]

    async def delete_object(self, bucket: StorageBucket, key: str) -> None:
        self.deleted.append(key)
        self.objects.pop((bucket, key), None)

    def only_pdf(self) -> bytes:
        assert len(self.objects) == 1
        return next(iter(self.objects.values()))[0]

    def tamper(self, key: str, data: bytes) -> None:
        bucket = StorageBucket.CERTIFICATES
        _, meta = self.objects[(bucket, key)]
        self.objects[(bucket, key)] = (data, meta)
