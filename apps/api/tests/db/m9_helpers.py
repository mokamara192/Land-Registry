"""Test-only doubles and builders for PR1-M9 ownership transfers.

`FakeTransferLedger` extends the M8 `FakeCertLedger` with the documented
semantics of chaincode 1.2.0: idempotent ``AnchorOwnershipTransfer`` on the
transfer key, conflict refusal, the current-ownership-state guard (a state has
at most one successor), certificate supersession, and IssueCertificate that
treats superseded certificates as inactive and requires the current state. It
is used ONLY by tests; the real ledger is exercised by
tests/integration/test_m9_fabric_transfers.py.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any
from uuid import UUID, uuid4

from app.blockchain.gateway import (
    CertificateSubmitResult,
    GatewayError,
    LedgerCertificate,
    LedgerTransfer,
    TransferSubmitResult,
)
from app.blockchain.transfer_canonical import TRANSFER_INPUT_FIELDS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from tests.db.m7_helpers import _err
from tests.db.m8_helpers import FakeCertLedger


class FakeTransferLedger(FakeCertLedger):
    def __init__(self) -> None:
        super().__init__()
        self.transfers: dict[str, dict[str, Any]] = {}
        self.successors: dict[tuple[str, str], str] = {}
        self.states: dict[tuple[str, str], str] = {}
        self.supersessions: dict[str, dict[str, Any]] = {}
        self.transfer_get_failures: list[GatewayError] = []
        self.transfer_submit_failures: list[GatewayError] = []
        self.transfer_submit_calls = 0
        self.transfer_write_count = 0
        self.lose_next_transfer_response = False

    # -- certificates (1.2.0 semantics) ----------------------------------------
    async def get_certificate(self, certificate_key: str) -> LedgerCertificate | None:
        found = await super().get_certificate(certificate_key)
        if found is None:
            return None
        return LedgerCertificate(
            certificate_key=found.certificate_key,
            issuance=found.issuance,
            revocation=found.revocation,
            supersession=self.supersessions.get(certificate_key),
        )

    async def submit_certificate(
        self, function: str, ledger_input_json: str
    ) -> CertificateSubmitResult:
        if function != "IssueCertificate":
            return await super().submit_certificate(function, ledger_input_json)
        data = json.loads(ledger_input_json)
        if not self.cert_submit_failures:
            parcel, state = data["parcelId"], data["ownershipStateRef"]
            existing = self.certificates.get(data["certificateKey"])
            if existing is None:
                if data["issuanceContext"] == "TRANSFER" and (parcel, state) not in self.states:
                    self.cert_submit_calls += 1
                    raise _err("CHAINCODE_VALIDATION", False)
                if (parcel, state) in self.successors:
                    self.cert_submit_calls += 1
                    raise _err("CHAINCODE_VALIDATION", False)
                # Superseded certificates are inactive (hide them from the M8 check).
                hidden = {
                    k: self.certificates.pop(k)
                    for k in list(self.certificates)
                    if k in self.supersessions
                }
                try:
                    return await super().submit_certificate(function, ledger_input_json)
                finally:
                    self.certificates.update(hidden)
        return await super().submit_certificate(function, ledger_input_json)

    # -- transfers ---------------------------------------------------------------
    async def get_transfer(self, transfer_key: str) -> LedgerTransfer | None:
        if self.transfer_get_failures:
            raise self.transfer_get_failures.pop(0)
        record = self.transfers.get(transfer_key)
        return LedgerTransfer.from_record(record) if record else None

    def plant_transfer(self, ledger_input: dict[str, str], **override: str) -> str:
        """Put a transfer on the fake ledger directly (e.g. a conflicting one)."""
        record = {**ledger_input, **override}
        tx = hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        self.transfers[record["transferKey"]] = {
            **record,
            "docType": "ownershipTransfer",
            "txId": tx,
            "txTimestamp": "2026-10-25T08:00:00.000Z",
            "submitterMspId": "NLAMSP",
        }
        self.tx_blocks[tx] = next(self.blocks)
        return tx

    async def submit_transfer(self, ledger_input_json: str) -> TransferSubmitResult:
        self.transfer_submit_calls += 1
        if self.transfer_submit_failures:
            raise self.transfer_submit_failures.pop(0)
        data = json.loads(ledger_input_json)
        assert set(data) == set(TRANSFER_INPUT_FIELDS)
        key = data["transferKey"]
        existing = self.transfers.get(key)
        if existing is not None:
            if all(existing[f] == data[f] for f in TRANSFER_INPUT_FIELDS):
                return TransferSubmitResult(
                    transaction_id=uuid4().hex + uuid4().hex,
                    block_number=next(self.blocks),
                    validation_code="VALID",
                    outcome="ALREADY_ANCHORED",
                    record=LedgerTransfer.from_record(existing),
                )
            raise _err("ANCHOR_CONFLICT", False)
        anchor = self.anchors.get(data["registrationAnchorKey"])
        if anchor is None or anchor["payloadHash"] != data["registrationPayloadHash"]:
            raise _err("CHAINCODE_VALIDATION", False)
        parcel, previous = data["parcelId"], data["previousOwnershipStateRef"]
        known = anchor["ownershipStateRef"] == previous or (parcel, previous) in self.states
        if not known or (parcel, previous) in self.successors:
            raise _err("ANCHOR_CONFLICT", False)  # SL_TRANSFER_STALE
        certificate_key = data["previousCertificateKey"]
        if certificate_key and (
            certificate_key not in self.certificates
            or certificate_key in self.revocations
            or certificate_key in self.supersessions
        ):
            raise _err("CHAINCODE_VALIDATION", False)
        tx = self.plant_transfer(data)
        self.successors[(parcel, previous)] = key
        self.states[(parcel, data["newOwnershipStateRef"])] = key
        if certificate_key:
            self.supersessions[certificate_key] = {
                "docType": "certificateSupersession",
                "certificateKey": certificate_key,
                "transferKey": key,
                "txId": tx,
            }
        self.transfer_write_count += 1
        if self.lose_next_transfer_response:
            self.lose_next_transfer_response = False
            raise _err("UNKNOWN_OUTCOME", True, "UNKNOWN")
        return TransferSubmitResult(
            transaction_id=tx,
            block_number=self.tx_blocks[tx],
            validation_code="VALID",
            outcome="ANCHORED",
            record=LedgerTransfer.from_record(self.transfers[key]),
        )

    async def ownership_chain(self, parcel_id: str) -> dict[str, Any]:
        return {
            "parcelId": parcel_id,
            "transfers": [t for t in self.transfers.values() if t["parcelId"] == parcel_id],
        }

    def dump(self) -> str:
        return json.dumps(
            {
                "anchors": self.anchors,
                "certificates": self.certificates,
                "revocations": self.revocations,
                "transfers": self.transfers,
                "supersessions": self.supersessions,
            },
            sort_keys=True,
            default=str,
        )


async def add_citizen(conn: AsyncConnection, subject: str, display_name: str) -> dict[str, str]:
    """A synthetic citizen with a profile (person + Keycloak subject + recipient code)."""
    person = (
        await conn.execute(
            text("INSERT INTO persons (display_name) VALUES (:n) RETURNING id"), {"n": display_name}
        )
    ).scalar_one()
    code = (
        await conn.execute(
            text(
                "INSERT INTO citizen_profiles (keycloak_subject, person_id) "
                "VALUES (:s, CAST(:p AS uuid)) RETURNING transfer_recipient_ref"
            ),
            {"s": subject, "p": str(person)},
        )
    ).scalar_one()
    return {"subject": subject, "person": str(person), "code": code}


async def link_owner(conn: AsyncConnection, application_id: str, subject: str) -> dict[str, str]:
    """Give the applicant (the registered owner) of a case a citizen profile."""
    person = (
        await conn.execute(
            text(
                "SELECT applicant_person_id FROM registration_applications "
                "WHERE id = CAST(:a AS uuid)"
            ),
            {"a": application_id},
        )
    ).scalar_one()
    code = (
        await conn.execute(
            text(
                "INSERT INTO citizen_profiles (keycloak_subject, person_id) "
                "VALUES (:s, CAST(:p AS uuid)) RETURNING transfer_recipient_ref"
            ),
            {"s": subject, "p": str(person)},
        )
    ).scalar_one()
    return {"subject": subject, "person": str(person), "code": code}


def certificate_key(certificate_id: UUID | str) -> str:
    return f"cert:v1:{certificate_id}"


__all__ = ["FakeTransferLedger", "add_citizen", "certificate_key", "link_owner"]
